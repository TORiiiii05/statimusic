"""Importer, Traitement (lot 6) et envoi des exports, pour le compte connecté.

Envoi (décidé le 09/12/2026) : le serveur donne au navigateur une autorisation d'envoi
par fichier, rangé dans le dossier du compte (exports/<compte>/<nom au hasard>.<extension>),
sans droit d'écraser. Le navigateur envoie le fichier directement dans l'espace privé
« exports » : il ne passe pas par le serveur (limite des 30 secondes). Supabase fixe la
durée de l'autorisation à 2 heures. La clé secrète et le jeton de connexion Supabase ne
quittent jamais le serveur. Seul un fichier autorisé dans cette session peut être importé.

Plusieurs fichiers à la fois (lot 4) : une autorisation par fichier, 10 au plus par envoi,
puis un import par fichier, traités l'un après l'autre.

Plateforme (lot 4b) : un .zip ou un .json peut venir de Spotify ou de Google Takeout. Le
navigateur propose la plateforme qu'il a devinée, seulement pour l'affichage dans Mes
imports pendant l'attente, et seulement parmi celles possibles pour l'extension. C'est le
serveur qui tranche à la lecture, d'après le contenu (app/historique/detection.py), puis
le lecteur de la plateforme revérifie tout (un faux fichier finit en erreur, avec un message).
"""

import uuid

from flask import Blueprint, abort, current_app, jsonify, redirect, render_template, request, session, url_for

from app import services
from app.comptes.session import connexion_requise, limiteur, uid
from app.historique import deezer, regles, spotify, youtube
from app.imports.traitement import ESPACE_EXPORTS, ETAPES
from app.stats.formats import nombre

envoi = Blueprint("envoi", __name__)

# Artistes à virgule du faux export : ajoutés au catalogue avant son import (outils de dev).
ARTISTES_FAUX_EXPORT = ["Ciel, Mon Mari"]
NOM_FICHIER_MAX = 200
FICHIERS_MAX = 10   # par envoi
# Extension autorisée → plateforme notée par défaut, et celles possibles (corrigée à la lecture).
PLATEFORME_PAR_EXTENSION = {"xlsx": deezer.PLATEFORME, "zip": spotify.PLATEFORME, "json": spotify.PLATEFORME,
                            "html": youtube.PLATEFORME}
PLATEFORMES_POSSIBLES = {"zip": {spotify.PLATEFORME, youtube.PLATEFORME},
                         "json": {spotify.PLATEFORME, youtube.PLATEFORME}}

TEXTES_ETAPES = {
    "lecture": "Lecture du fichier",
    "youtube": "Tri entre musique et vidéos de chats",
    "dedoublonnage": "Chasse aux doublons",
    "catalogue": "Reconnaissance des sons",
    "historique": "Rangement de ton historique",
    "precalcul": "Calcul de tes stats",
    "nettoyage": "Petit coup de balai",
}


def preparer_faux_export(magasin) -> None:
    magasin.creer("artistes", [{"cle": regles.normaliser(nom), "nom": nom} for nom in ARTISTES_FAUX_EXPORT])


def _json_seulement() -> None:
    # Un formulaire d'un autre site ne peut pas envoyer de JSON : double protection avec le jeton CSRF.
    if not request.is_json:
        abort(415)


def etat_envoi(imports: list[dict]) -> dict:
    """Avancement de plusieurs imports lancés ensemble, en mots.

    En cours tant qu'un fichier attend ou tourne (« Fichier 2 sur 3 : … »). À la fin :
    « termine » si au moins un fichier est passé (l'erreur des autres est montrée à côté),
    « erreur » si aucun n'est passé.
    """
    if len(imports) == 1:
        return etat_import(imports[0])
    etats = [etat_import(imp) for imp in imports]
    part = round(sum(e["part"] if e["statut"] != "erreur" else 100 for e in etats) / len(etats))
    for numero, (imp, etat) in enumerate(zip(imports, etats), start=1):
        if etat["statut"] in ("en_attente", "en_cours"):
            return {"statut": "en_cours", "texte": f"Fichier {numero} sur {len(imports)} : {etat['texte']}",
                    "part": part, "erreur": None}
    erreurs = [f"« {imp.get('nom_fichier') or 'Fichier sans nom'} » : {etat['erreur']}"
               for imp, etat in zip(imports, etats) if etat["statut"] == "erreur"]
    if len(erreurs) == len(imports):
        return {"statut": "erreur", "texte": "", "part": 0, "erreur": " ".join(erreurs)}
    return {"statut": "termine", "texte": "C'est prêt !", "part": 100, "erreur": " ".join(erreurs) or None}


def etat_import(imp: dict) -> dict:
    """Avancement d'un import, en mots."""
    etape = imp.get("etape")
    if imp["statut"] == "en_attente":
        texte, part = "Dans la file d'attente", 0
    elif imp["statut"] == "termine":
        texte, part = "C'est prêt !", 100
    elif imp["statut"] == "erreur":
        texte, part = "", 0
    else:
        texte = TEXTES_ETAPES.get(etape, "")
        part = round(100 * ETAPES.index(etape) / len(ETAPES)) if etape in ETAPES else 0
        lues = (imp.get("avancement") or {}).get("lues")
        if etape == "lecture" and lues:
            texte += f" ({nombre(lues)} lignes lues)"
    return {"statut": imp["statut"], "texte": texte, "part": part, "erreur": imp.get("erreur")}


def plateforme_notee(extension: str, devinee) -> str:
    """Plateforme notée à la création de l'import (corrigée à la lecture si besoin)."""
    if isinstance(devinee, str) and devinee in PLATEFORMES_POSSIBLES.get(extension, ()):
        return devinee
    return PLATEFORME_PAR_EXTENSION[extension]


@envoi.route("/importer")
@connexion_requise
def importer():
    if import_en_cours():
        return redirect(url_for("envoi.traitement"))
    return render_template("importer.html")


@envoi.route("/importer/traitement")
@connexion_requise
def traitement():
    """Moment DVD et avancement de l'import lancé dans cette session."""
    if not _imports_suivis():
        return redirect(url_for("envoi.importer"))
    return render_template("traitement.html")


def _imports_suivis() -> list[dict]:
    """Imports du dernier envoi de cette session (ceux qui n'existent plus sont ignorés)."""
    base = services.base()
    imports = [base.import_de(uid(), i) for i in session.get("envoi_imports") or []]
    return [imp for imp in imports if imp]


def import_en_cours() -> bool:
    """Un import du dernier envoi de cette session tourne encore : la page reprend son suivi."""
    return any(imp["statut"] in ("en_attente", "en_cours") for imp in _imports_suivis())


@envoi.post("/envoi/autorisation")
@connexion_requise
def autorisation():
    """Autorisation d'envoi pour un fichier. Réponse : l'adresse d'envoi et le nom donné au fichier."""
    _json_seulement()
    donnees = request.get_json(silent=True)
    extension = donnees.get("extension") if isinstance(donnees, dict) else None
    if extension not in PLATEFORME_PAR_EXTENSION:
        abort(400)
    if not limiteur("envoi").essayer(uid()):
        abort(429)
    fichier = f"{uuid.uuid4()}.{extension}"
    signe = services.client_stockage().storage.from_(ESPACE_EXPORTS).create_signed_upload_url(f"{uid()}/{fichier}")
    # Les dernières autorisations seulement : un envoi compte 10 fichiers au plus.
    session["envoi_fichiers"] = (session.get("envoi_fichiers") or [])[-(FICHIERS_MAX - 1):] + [fichier]
    return jsonify(adresse=signe["signed_url"], fichier=fichier)


@envoi.post("/envoi/lancer")
@connexion_requise
def lancer():
    _json_seulement()
    donnees = request.get_json(silent=True)
    fichiers = donnees.get("fichiers") if isinstance(donnees, dict) else None
    if not isinstance(fichiers, list) or not 1 <= len(fichiers) <= FICHIERS_MAX:
        abort(400)
    autorises = list(session.get("envoi_fichiers") or [])
    choisis = []
    for element in fichiers:
        fichier = element.get("fichier") if isinstance(element, dict) else None
        # Seul un fichier autorisé dans cette session, et une seule fois.
        if not isinstance(fichier, str) or fichier not in autorises or fichier in (f for f, _, _ in choisis):
            abort(400)
        choisis.append((fichier, str(element.get("nom_fichier") or "")[:NOM_FICHIER_MAX] or None,
                        element.get("plateforme")))
    session["envoi_fichiers"] = [f for f in autorises if f not in {f for f, _, _ in choisis}]
    if donnees.get("faux_export") and current_app.config.get("OUTILS_DEV"):
        preparer_faux_export(services.magasin())
    base = services.base()
    ids = []
    for fichier, nom, devinee in choisis:
        plateforme = plateforme_notee(fichier.rsplit(".", 1)[1], devinee)
        ids.append(base.ajouter_import(uid(), plateforme, f"{uid()}/{fichier}", nom)["id"])
    session["envoi_imports"] = ids
    from app.imports import ouvrier

    ouvrier.signaler()
    return jsonify(ok=True)


@envoi.route("/envoi/suivi")
@connexion_requise
def suivi():
    imports = _imports_suivis()
    if not imports:
        abort(404)
    return jsonify(etat_envoi(imports))
