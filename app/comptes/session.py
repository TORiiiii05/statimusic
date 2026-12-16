"""Session : qui est connecté.

Le cookie de session de Flask est signé avec FLASK_SECRET_KEY : impossible de le
modifier sans cette clé. Il contient seulement l'identifiant interne du compte et
la version de session ; aucun jeton Supabase, aucun e-mail.
À chaque page, la ligne utilisateurs est relue : un compte supprimé, ou dont le mot
de passe a changé ailleurs (version différente), est déconnecté.
"""

from functools import wraps

from flask import abort, current_app, g, redirect, request, session, url_for

from app import services


def limiteur(nom: str):
    return current_app.extensions["limiteurs"][nom]


def adresse_ip() -> str:
    return request.remote_addr or "?"


def charger_utilisateur() -> None:
    g.utilisateur = None
    if request.endpoint == "static":
        return
    uid = session.get("uid")
    if not uid:
        return
    utilisateur = services.comptes().utilisateur(uid)
    if utilisateur and utilisateur.get("version_session") == session.get("v"):
        g.utilisateur = utilisateur
    else:
        session.clear()


def connecter(uid: str) -> None:
    utilisateur = services.comptes().utilisateur(uid)
    if utilisateur is None:
        abort(409)
    # Session neuve : un cookie posé avant la connexion ne sert plus (fixation de session).
    session.clear()
    session.permanent = True
    session["uid"] = uid
    session["v"] = utilisateur["version_session"]
    g.utilisateur = utilisateur


def deconnecter() -> None:
    session.clear()
    g.utilisateur = None


def uid() -> str:
    return g.utilisateur["id"]


def connexion_requise(vue):
    """Page réservée aux connectés : sinon, connexion puis retour à cette page."""
    @wraps(vue)
    def protegee(*args, **kwargs):
        if g.get("utilisateur") is None:
            # Demandes faites par un script (images, suivi d'import, attente d'un calcul) : 401,
            # sans les retenir comme page de retour. La page d'attente se recharge et mène à la connexion.
            if (request.method == "GET" and not request.path.startswith(("/images", "/envoi/"))
                    and not request.path.endswith("/etat")):
                session["apres_connexion"] = request.full_path.rstrip("?")
                return redirect(url_for("comptes.connexion"))
            abort(401)
        return vue(*args, **kwargs)
    return protegee
