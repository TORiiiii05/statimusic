"""Pages lisibles sans compte (lot 6) : tutos d'export, règles de calcul, mentions légales,
confidentialité, et page 404. L'accueil public est dans app/routes.py."""

from flask import Blueprint, g, render_template, url_for

publiques = Blueprint("publiques", __name__)


def _a_historique() -> bool:
    if not g.get("utilisateur"):
        return False
    from app.comptes.parametres import etat_imports

    return etat_imports(g.utilisateur)["a_historique"]


def _page(gabarit: str):
    """Page d'information. Flèche retour vers Paramètres pour un compte, sinon vers l'accueil.

    Le menu et la barre du bas n'apparaissent que pour un compte qui a un historique."""
    retour = ((url_for("parametres.index"), "Paramètres") if g.get("utilisateur")
              else (url_for("pages.accueil"), "Accueil"))
    return render_template(gabarit, retour=retour, a_historique=_a_historique())


@publiques.route("/comment-obtenir-mon-historique")
def tutos():
    a_historique = _a_historique()
    if a_historique:
        contexte, retour = "imports", (url_for("parametres.imports"), "Mes imports")
    elif g.get("utilisateur"):
        contexte, retour = "site", (url_for("envoi.importer"), "Importer")
    else:
        contexte, retour = "site", (url_for("pages.accueil"), "Accueil")
    return render_template("infos/tutos.html", contexte=contexte, retour=retour, a_historique=a_historique)


@publiques.route("/comment-on-compte")
def comment_on_compte():
    return _page("infos/comment_on_compte.html")


@publiques.route("/mentions-legales")
def mentions_legales():
    return _page("infos/mentions_legales.html")


@publiques.route("/confidentialite")
def confidentialite():
    return _page("infos/confidentialite.html")


def page_introuvable(_erreur):
    """Sans historique : ni menu ni barre du bas, comme les autres pages."""
    try:
        a_historique = _a_historique()
    except Exception:   # base injoignable : la page 404 s'affiche quand même
        a_historique = False
    return render_template("404.html", a_historique=a_historique), 404
