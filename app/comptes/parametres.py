"""Paramètres, Mes imports, suppression du compte (connectés seulement).

Toutes les actions portent sur le compte de la session : aucune adresse ne contient
l'identifiant interne d'un utilisateur, et un import se retire seulement s'il appartient au
compte connecté.
"""

import re
from datetime import datetime

from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for

from app import services
from app.comptes import donnees, regles
from app.comptes.regles import ErreurCompte
from app.comptes.session import connexion_requise, deconnecter, limiteur, uid
from app.stats import filtres as filtres_stats
from app.stats.formats import date_courte

parametres = Blueprint("parametres", __name__, url_prefix="/parametres")

PLATEFORMES = {"deezer": "Deezer", "spotify": "Spotify", "youtube": "YouTube", "youtube_music": "YouTube Music"}
EN_COURS = ("en_attente", "en_cours")


def _date(texte: str | None, fuseau: str) -> str | None:
    return date_courte(datetime.fromisoformat(texte), fuseau) if texte else None


def etat_imports(utilisateur: dict) -> dict:
    """Imports du compte, prêts à afficher, et ce qu'ils permettent."""
    imports = services.base().imports_utilisateur(utilisateur["id"])
    fuseau = utilisateur["fuseau"]
    cartes = [{
        "id": i["id"],
        "plateforme": PLATEFORMES.get(i["plateforme"], i["plateforme"]),
        "fichier": i.get("nom_fichier") or "Fichier importé",
        "debut": _date(i.get("premiere_ecoute"), fuseau),
        "fin": _date(i.get("derniere_ecoute"), fuseau),
        "importe_le": _date(i.get("cree_le"), fuseau),
        "statut": i["statut"],
        "erreur": i.get("erreur"),
    } for i in imports]
    return {
        "cartes": cartes,
        "a_historique": any(i["statut"] == "termine" for i in imports),
        "mise_a_jour": any(i["statut"] in EN_COURS for i in imports) or bool(utilisateur.get("recalcul_demande")),
    }


def _formulaire(gabarit: str, erreur: ErreurCompte | None = None, **valeurs):
    return render_template(gabarit, erreur=erreur, valeurs=valeurs, fuseaux=regles.fuseaux()), (400 if erreur else 200)


def _verifier_mdp(mdp: str) -> None:
    if not limiteur("mdp_compte").essayer(uid()):
        raise ErreurCompte("trop_d_essais")
    services.comptes().verifier_mdp_de(uid(), mdp)


@parametres.route("")
@connexion_requise
def index():
    choix = filtres_stats.Filtres.depuis_json(g.utilisateur.get("filtres"))
    periode = "Dates choisies" if choix.periode == "dates" else filtres_stats.PERIODES[choix.periode]
    return render_template("parametres/index.html", email=services.comptes().email(uid()),
                           etat=etat_imports(g.utilisateur), periode_filtre=periode)


# Page d'où l'on vient (pastille ou rappel des filtres) : seulement une page de stats du site,
# pour qu'un lien piégé ne puisse pas renvoyer ailleurs. Rien de personnel dedans : les pages
# détail sont désignées par l'identifiant du catalogue commun.
# Les pages de stats d'un ami (lot 7) sont désignées par le numéro au hasard de l'amitié.
_RETOUR = re.compile(r"(/stats|/amis/[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12})(/[a-z0-9_-]+)*")


def _retour(adresse: str | None) -> str:
    return adresse if adresse and _RETOUR.fullmatch(adresse) else url_for("pages.stats")


@parametres.route("/filtres", methods=["GET", "POST"])
@connexion_requise
def filtres():
    """Période, unité, plateformes : pour tout le site (lot 5b). Rangés sur le compte,
    jamais dans l'adresse des pages."""
    from app.routes import filtres_choisis, plateformes_importees

    disponibles = plateformes_importees()
    choix = filtres_choisis()
    valeurs = {
        "periode": choix.periode,
        "debut": choix.debut.isoformat() if choix.debut else "",
        "fin": choix.fin.isoformat() if choix.fin else "",
        "unite": choix.unite,
        "plateformes": list(choix.plateformes or disponibles),
    }
    erreur = None
    retour = _retour(request.form.get("retour") if request.method == "POST" else request.args.get("retour"))
    if request.method == "POST":
        try:
            nouveaux = filtres_stats.verifier(request.form, disponibles,
                                              filtres_stats.aujourdhui(g.utilisateur["fuseau"]))
        except filtres_stats.ErreurFiltres as e:
            erreur = e
            valeurs = {
                "periode": request.form.get("periode", "tout"), "debut": request.form.get("debut", ""),
                "fin": request.form.get("fin", ""), "unite": request.form.get("unite", "temps"),
                "plateformes": request.form.getlist("plateformes"),
            }
        else:
            if nouveaux != choix:
                services.comptes().modifier(uid(), {"filtres": nouveaux.en_json()})
            return redirect(retour)
    return render_template("parametres/filtres.html", valeurs=valeurs, erreur=erreur, retour=retour,
                           periodes=filtres_stats.PERIODES, unites=filtres_stats.UNITES,
                           premier_jour=filtres_stats.PREMIER_JOUR.isoformat(),
                           aujourdhui=filtres_stats.aujourdhui(g.utilisateur["fuseau"]).isoformat(),
                           plateformes=[(p, filtres_stats.PLATEFORMES[p]) for p in disponibles]), (400 if erreur else 200)


@parametres.post("/partage")
@connexion_requise
def partage():
    """Partage des stats avec les amis : tout ou rien. Effet immédiat (vérifié à chaque page)."""
    actif = request.form.get("partage") == "1"
    services.comptes().modifier(uid(), {"partage_amis": actif})
    flash("Partage activé : tes amis voient toutes tes stats." if actif
          else "Partage coupé : tes amis ne voient plus tes stats.")
    return redirect(url_for("parametres.index"))


@parametres.route("/nom", methods=["GET", "POST"])
@connexion_requise
def nom():
    if request.method == "GET":
        return _formulaire("parametres/nom.html", nom=g.utilisateur["nom"])
    saisi = request.form.get("nom", "")
    try:
        nouveau = regles.verifier_nom(saisi)
    except ErreurCompte as erreur:
        return _formulaire("parametres/nom.html", erreur, nom=saisi)
    if nouveau != g.utilisateur["nom"]:
        services.comptes().modifier(uid(), {"nom": nouveau})
    flash("C'est noté.")
    return redirect(url_for("parametres.index"))


@parametres.route("/email", methods=["GET", "POST"])
@connexion_requise
def email():
    if request.method == "GET":
        return _formulaire("parametres/email.html")
    saisi = request.form.get("email", "")
    try:
        nouvel = regles.verifier_email(saisi)
        if not limiteur("mdp_compte").essayer(uid()):
            raise ErreurCompte("trop_d_essais")
        services.comptes().changer_email(uid(), request.form.get("mdp", ""), nouvel)
    except ErreurCompte as erreur:
        return _formulaire("parametres/email.html", erreur, email=saisi)
    flash("Presque fini : clique sur le lien envoyé à ta nouvelle adresse, et sur celui envoyé à l'ancienne.")
    return redirect(url_for("parametres.index"))


@parametres.route("/mot-de-passe", methods=["GET", "POST"])
@connexion_requise
def mot_de_passe():
    if request.method == "GET":
        return _formulaire("parametres/mot_de_passe.html")
    try:
        nouveau = regles.verifier_mdp(request.form.get("nouveau", ""), "nouveau")
        if not limiteur("mdp_compte").essayer(uid()):
            raise ErreurCompte("trop_d_essais")
        services.comptes().changer_mdp(uid(), request.form.get("mdp", ""), nouveau)
    except ErreurCompte as erreur:
        return _formulaire("parametres/mot_de_passe.html", erreur)
    # Les autres appareils sont déconnectés ; celui-ci reste connecté.
    session["v"] = services.comptes().deconnecter_partout(uid())
    flash("Mot de passe changé. Tes autres appareils sont déconnectés.")
    return redirect(url_for("parametres.index"))


@parametres.route("/fuseau", methods=["GET", "POST"])
@connexion_requise
def fuseau():
    if request.method == "GET":
        return _formulaire("parametres/fuseau.html", fuseau=g.utilisateur["fuseau"])
    try:
        nouveau = regles.verifier_fuseau(request.form.get("fuseau", ""))
    except ErreurCompte as erreur:
        return _formulaire("parametres/fuseau.html", erreur, fuseau=g.utilisateur["fuseau"])
    if nouveau != g.utilisateur["fuseau"]:
        services.comptes().modifier(uid(), {"fuseau": nouveau})
        services.base().demander_recalcul(uid())
        _reveiller_ouvrier()
        flash("Fuseau enregistré. Tes stats se recalculent, ça prend une minute ou deux.")
    return redirect(url_for("parametres.index"))


@parametres.route("/imports")
@connexion_requise
def imports():
    from app.envoi import import_en_cours

    return render_template("parametres/imports.html", etat=etat_imports(g.utilisateur),
                           reprendre=import_en_cours())


@parametres.post("/imports/retirer")
@connexion_requise
def retirer_import():
    import_id = request.form.get("import_id", "")
    if not import_id or not donnees.retirer_import(services.base(), services.stockage(), uid(), import_id):
        abort(404)
    _reveiller_ouvrier()
    flash("Import retiré. Tes stats se recalculent sans ces écoutes.")
    return redirect(url_for("parametres.imports"))


@parametres.route("/supprimer", methods=["GET", "POST"])
@connexion_requise
def supprimer():
    if request.method == "GET":
        return _formulaire("parametres/supprimer.html")
    try:
        _verifier_mdp(request.form.get("mdp", ""))
    except ErreurCompte as erreur:
        return _formulaire("parametres/supprimer.html", erreur)
    compte = uid()
    donnees.supprimer_donnees(services.base(), services.stockage(), compte)
    services.comptes().supprimer_compte(compte)
    deconnecter()
    flash("Ton compte et tes données sont effacés. Merci pour la musique, et à bientôt peut-être.")
    return redirect(url_for("pages.accueil"))


def _reveiller_ouvrier() -> None:
    from app.imports import ouvrier

    ouvrier.signaler()
