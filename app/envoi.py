"""Importer (page provisoire jusqu'au lot 6) et envoi d'un export, pour le compte connecté.

Envoi (décidé le 09/12/2026) : le serveur donne au navigateur une autorisation d'envoi
pour un seul fichier, rangé dans le dossier du compte (exports/<compte>/<nom au hasard>.xlsx),
sans droit d'écraser. Le navigateur envoie le fichier directement dans l'espace privé
« exports » : il ne passe pas par le serveur (limite des 30 secondes). Supabase fixe la
durée de l'autorisation à 2 heures. La clé secrète et le jeton de connexion Supabase ne
quittent jamais le serveur. Seul un fichier autorisé dans cette session peut être importé.
"""

import uuid

from flask import Blueprint, abort, current_app, jsonify, render_template, request, session

from app import services
from app.comptes.session import connexion_requise, limiteur, uid
from app.historique import deezer, regles
from app.imports.traitement import ESPACE_EXPORTS, ETAPES
from app.stats.formats import nombre

envoi = Blueprint("envoi", __name__)

# Artistes à virgule du faux export : ajoutés au catalogue avant son import (outils de dev).
ARTISTES_FAUX_EXPORT = ["Ciel, Mon Mari"]
NOM_FICHIER_MAX = 200

TEXTES_ETAPES = {
    "lecture": "Lecture du fichier",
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


@envoi.route("/importer")
@connexion_requise
def importer():
    return render_template("importer.html", reprendre=import_en_cours())


def import_en_cours() -> bool:
    """Le dernier import lancé dans cette session tourne encore : la page reprend son suivi."""
    import_id = session.get("envoi_import")
    imp = services.base().import_de(uid(), import_id) if import_id else None
    return bool(imp) and imp["statut"] in ("en_attente", "en_cours")


@envoi.post("/envoi/autorisation")
@connexion_requise
def autorisation():
    _json_seulement()
    if not limiteur("envoi").essayer(uid()):
        abort(429)
    chemin = f"{uid()}/{uuid.uuid4()}.xlsx"
    signe = services.client_stockage().storage.from_(ESPACE_EXPORTS).create_signed_upload_url(chemin)
    session["envoi_chemin"] = chemin
    return jsonify(adresse=signe["signed_url"])


@envoi.post("/envoi/lancer")
@connexion_requise
def lancer():
    _json_seulement()
    donnees = request.get_json(silent=True)
    if not isinstance(donnees, dict):
        abort(400)
    chemin = session.pop("envoi_chemin", None)
    if not chemin or not chemin.startswith(f"{uid()}/"):
        abort(400)
    nom = str(donnees.get("nom_fichier") or "")[:NOM_FICHIER_MAX] or None
    if donnees.get("faux_export") and current_app.config.get("OUTILS_DEV"):
        preparer_faux_export(services.magasin())
    imp = services.base().ajouter_import(uid(), deezer.PLATEFORME, chemin, nom)
    session["envoi_import"] = imp["id"]
    from app.imports import ouvrier

    ouvrier.signaler()
    return jsonify(ok=True)


@envoi.route("/envoi/suivi")
@connexion_requise
def suivi():
    import_id = session.get("envoi_import")
    imp = services.base().import_de(uid(), import_id) if import_id else None
    if imp is None:
        abort(404)
    return jsonify(etat_import(imp))
