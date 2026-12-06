"""Outils de développement (lot 2) : envoi d'un export depuis le navigateur.

Actifs seulement avec OUTILS_DEV=1 dans .env (jamais en ligne) : sinon ces
adresses n'existent pas (404). L'import est fait pour UTILISATEUR_TEST_ID.

Envoi : le serveur donne au navigateur une autorisation d'envoi pour un seul
fichier, à un emplacement au nom impossible à deviner, sans droit d'écraser.
Le navigateur envoie le fichier directement dans l'espace privé « exports » ;
la clé secrète ne quitte jamais le serveur.
"""

import uuid

from flask import Blueprint, abort, current_app, jsonify, render_template, request, session

from app.historique import deezer, regles
from app.imports.traitement import ESPACE_EXPORTS, ETAPES
from app.stats.formats import nombre

dev = Blueprint("dev", __name__, url_prefix="/dev")

# Artistes à virgule du faux export : ajoutés au catalogue avant son import,
# comme le fera le préchargement Deezer pour les vrais (sinon 6 artistes au lieu de 5).
ARTISTES_FAUX_EXPORT = ["Ciel, Mon Mari"]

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


def vider_utilisateur(client, uid: str) -> None:
    """Efface tout ce qui appartient à un utilisateur (développement) ; le catalogue commun reste.

    Exports envoyés, historique, fichiers de travail d'un import coupé, imports et résultats.
    """
    from app.imports.traitement import ESPACE_HISTORIQUES, chemin_historique

    imports = client.table("imports").select("chemin_export").eq("utilisateur_id", uid).execute().data
    exports = [i["chemin_export"] for i in imports if i["chemin_export"]]
    if exports:
        client.storage.from_(ESPACE_EXPORTS).remove(exports)
    historiques = client.storage.from_(ESPACE_HISTORIQUES)
    fichiers = [chemin_historique(uid)]
    for dossier in historiques.list(f"{uid}/imports", {"limit": 1000}):
        travail = f"{uid}/imports/{dossier['name']}"
        fichiers += [f"{travail}/{f['name']}" for f in historiques.list(travail, {"limit": 1000})]
    for debut in range(0, len(fichiers), 100):
        historiques.remove(fichiers[debut:debut + 100])
    for table in ("classements", "resumes", "imports"):
        client.table(table).delete().eq("utilisateur_id", uid).execute()


def _client():
    client = current_app.extensions.get("supabase_dev")
    if client is None:
        from app.supabase_client import client_serveur

        client = client_serveur()
    return client


def _utilisateur() -> str:
    uid = current_app.config.get("UTILISATEUR_TEST_ID")
    if not uid:
        abort(409, "UTILISATEUR_TEST_ID manque dans .env.")
    return uid


def _json_seulement() -> None:
    # Un formulaire d'un autre site ne peut pas envoyer de JSON : pas de requête forgée.
    if not request.is_json:
        abort(415)


@dev.route("/import")
def page_import():
    return render_template("dev_import.html", utilisateur_ok=bool(current_app.config.get("UTILISATEUR_TEST_ID")))


@dev.post("/import/autorisation")
def autorisation():
    _json_seulement()
    _utilisateur()
    chemin = f"{uuid.uuid4()}.xlsx"
    signe = _client().storage.from_(ESPACE_EXPORTS).create_signed_upload_url(chemin)
    session["dev_chemin"] = chemin
    return jsonify(adresse=signe["signed_url"])


@dev.post("/import/lancer")
def lancer():
    _json_seulement()
    uid = _utilisateur()
    donnees = request.get_json(silent=True)
    if not isinstance(donnees, dict):
        abort(400)
    chemin = session.pop("dev_chemin", None)
    if not chemin:
        abort(400)
    from app.imports import ouvrier
    from app.imports.supabase import MagasinSupabase

    client = _client()
    if donnees.get("faux_export"):
        preparer_faux_export(MagasinSupabase(client))
    imp = client.table("imports").insert({
        "utilisateur_id": uid, "plateforme": deezer.PLATEFORME, "chemin_export": chemin,
    }).execute().data[0]
    session["dev_import"] = imp["id"]
    ouvrier.signaler()
    return jsonify(ok=True)


@dev.route("/import/suivi")
def suivi():
    import_id = session.get("dev_import")
    if not import_id:
        abort(404)
    lignes = (_client().table("imports").select("statut,etape,avancement,erreur")
              .eq("id", import_id).limit(1).execute().data)
    if not lignes:
        abort(404)
    imp = lignes[0]
    etape = imp["etape"]
    if imp["statut"] == "en_attente":
        texte, part = "Dans la file d'attente", 0
    elif imp["statut"] == "termine":
        texte, part = "C'est prêt !", 100
    else:
        texte = TEXTES_ETAPES.get(etape, "")
        part = round(100 * ETAPES.index(etape) / len(ETAPES)) if etape in ETAPES else 0
        lues = (imp["avancement"] or {}).get("lues")
        if etape == "lecture" and lues:
            texte += f" ({nombre(lues)} lignes lues)"
    return jsonify(statut=imp["statut"], texte=texte, part=part, erreur=imp["erreur"])

