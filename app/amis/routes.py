"""Page Amis, lien d'invitation, demandes (lot 7).

Ouvrir un lien d'invitation ne crée rien : il faut cliquer sur « Devenir amis » (les aperçus
des messageries ouvrent les liens tout seuls). Les pages de stats d'un ami sont dans
app/routes.py (« ami »), avec celles du compte connecté.
"""

import re
from datetime import datetime

from flask import Blueprint, abort, flash, g, make_response, redirect, render_template, request, session, url_for

from app import services
from app.amis import regles
from app.comptes.session import adresse_ip, connexion_requise, limiteur, uid
from app.stats.formats import date_courte

amis = Blueprint("amis", __name__)

_CODE = re.compile(r"[A-Za-z0-9_-]{20,64}")


def _limiter() -> None:
    if not limiteur("amis").essayer(uid()):
        abort(429)


def _amitie_id() -> str:
    """Numéro d'amitié d'un formulaire : un uuid, sinon 404."""
    import uuid

    try:
        return str(uuid.UUID(request.form.get("amitie", "")))
    except ValueError:
        abort(404)


@amis.route("/amis")
@connexion_requise
def index():
    from app.publiques import _a_historique

    cartes = [{
        "id": a["id"], "statut": a["statut"], "recue": a["recue"], "nom": a["ami"]["nom"],
        "partage": a["ami"]["partage_amis"], "couleur": regles.couleur(a["id"]),
        "depuis": (date_courte(datetime.fromisoformat(a["amis_depuis"]), g.utilisateur["fuseau"])
                   if a["amis_depuis"] else None),
    } for a in services.amis().amities(uid())]
    lien = url_for("amis.invitation", code=services.amis().code(uid()), _external=True)
    return render_template("amis/index.html", lien=lien, a_historique=_a_historique(),
                           amis=[c for c in cartes if c["statut"] == "ami"],
                           demandes=[c for c in cartes if c["statut"] == "demande" and c["recue"]])


@amis.post("/amis/accepter")
@connexion_requise
def accepter():
    _limiter()
    if not services.amis().accepter(uid(), _amitie_id()):
        abort(404)
    flash("Et un ami de plus.")
    return redirect(url_for("amis.index"))


@amis.post("/amis/refuser")
@connexion_requise
def refuser():
    _limiter()
    if not services.amis().refuser(uid(), _amitie_id()):
        abort(404)
    flash("Demande refusée.")
    return redirect(url_for("amis.index"))


@amis.post("/amis/retirer")
@connexion_requise
def retirer():
    """Retire un ami. Le lien d'invitation change aussi : sinon la personne retirée pourrait
    redevenir amie toute seule avec l'ancien (décidé le 15/12/2026)."""
    _limiter()
    amitie_id = _amitie_id()
    amitie = services.amis().amitie(uid(), amitie_id)
    if amitie is None or amitie["statut"] != "ami":
        abort(404)
    services.amis().changer_code(uid())   # d'abord : jamais d'ami retiré avec un lien qui marche
    services.amis().retirer(uid(), amitie_id)
    flash(f"{amitie['ami']['nom']} ne voit plus tes stats. Ton lien d'invitation a changé, l'ancien ne marche plus.")
    return redirect(url_for("amis.index"))


@amis.route("/invitation/<code>", methods=["GET", "POST"])
def invitation(code):
    if not limiteur("invitation_ip").essayer(adresse_ip()):
        abort(429)
    invitant = services.amis().invitant(code) if _CODE.fullmatch(code) else None
    if invitant is None:
        return _page_invitation(None, 404)
    if not g.get("utilisateur"):
        if request.method == "POST":
            abort(401)
        # Connexion ou inscription, puis retour ici (app/comptes/routes.py).
        session["apres_connexion"] = url_for("amis.invitation", code=code)
        return _page_invitation(invitant)
    if invitant["id"] == uid():
        return _page_invitation(invitant, soi=True)
    if request.method == "POST":
        _limiter()
        services.amis().devenir_amis(uid(), invitant["id"])
        flash(f"C'est fait : {invitant['nom']} et toi, vous êtes amis.")
        return redirect(url_for("amis.index"))
    amitie = services.amis().avec(uid(), invitant["id"])
    return _page_invitation(invitant, deja=amitie["id"] if amitie and amitie["statut"] == "ami" else None)


def _page_invitation(invitant: dict | None, code_http: int = 200, **valeurs):
    reponse = make_response(render_template("amis/invitation.html", nom=invitant["nom"] if invitant else None,
                                            **valeurs), code_http)
    reponse.headers["X-Robots-Tag"] = "noindex"
    return reponse
