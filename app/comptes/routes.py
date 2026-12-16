"""Inscription, connexion, déconnexion, mot de passe oublié, liens reçus par mail.

Liens des mails (modèles à coller dans Supabase > Authentication > Emails) :
/confirmer?token_hash=…&type=email | recovery | email_change.
Le code du lien est rangé dans la session, puis l'adresse est nettoyée (redirection) :
il ne reste pas dans l'historique du navigateur. Il n'est utilisé qu'après un clic
sur un bouton : les logiciels qui ouvrent les liens des mails pour les analyser
ne le consomment pas à la place de l'utilisateur.
"""

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

from app import services
from app.comptes import regles
from app.comptes.regles import ErreurCompte
from app.comptes.session import adresse_ip, connecter, deconnecter, limiteur

comptes = Blueprint("comptes", __name__)

TYPES_LIENS = {"email", "signup", "recovery", "email_change"}


def _page(gabarit: str, erreur: ErreurCompte | None = None, **valeurs):
    return render_template(gabarit, erreur=erreur, valeurs=valeurs, fuseaux=regles.fuseaux(),
                           fuseau_defaut=regles.FUSEAU_DEFAUT), (400 if erreur else 200)


def _deja_connecte():
    return redirect(url_for("pages.stats")) if g.get("utilisateur") else None


@comptes.route("/inscription", methods=["GET", "POST"])
def inscription():
    if (retour := _deja_connecte()) is not None:
        return retour
    if request.method == "GET":
        return _page("comptes/inscription.html")
    formulaire = request.form
    valeurs = {"nom": formulaire.get("nom", ""), "email": formulaire.get("email", ""),
               "fuseau": formulaire.get("fuseau", regles.FUSEAU_DEFAUT)}
    try:
        nom = regles.verifier_nom(valeurs["nom"])
        email = regles.verifier_email(valeurs["email"])
        mdp = regles.verifier_mdp(formulaire.get("mdp", ""))
        fuseau = regles.verifier_fuseau(valeurs["fuseau"])
        if not limiteur("mail_ip").essayer(adresse_ip()):
            raise ErreurCompte("trop_d_essais")
        services.comptes().inscrire(nom, email, mdp, fuseau)
    except ErreurCompte as erreur:
        return _page("comptes/inscription.html", erreur, **valeurs)
    # Retenue dans le cookie de session (signé, illisible pour un autre site) jusqu'à
    # la confirmation : la page suivante peut renvoyer le lien sans la redemander.
    session["email_a_confirmer"] = email
    return redirect(url_for("comptes.verifie_tes_mails"))


@comptes.route("/inscription/mail", methods=["GET", "POST"])
def verifie_tes_mails():
    """« Vérifie tes mails », avec un bouton pour renvoyer le lien.

    L'adresse vient de l'inscription (session). Sans elle (cookie effacé, autre
    navigateur), la page demande l'adresse.
    """
    retenue = session.get("email_a_confirmer")
    invitation = (session.get("apres_connexion") or "").startswith("/invitation/")
    if request.method == "POST":
        try:
            email = regles.verifier_email(retenue or request.form.get("email", ""))
            if not limiteur("mail_ip").essayer(adresse_ip()):
                raise ErreurCompte("trop_d_essais")
            services.comptes().renvoyer_confirmation(email)
        except ErreurCompte as erreur:
            return _page("comptes/verifie_mails.html", erreur, retenue=retenue, invitation=invitation,
                         email=request.form.get("email", ""))
        flash("Si cette adresse attend sa confirmation, un nouveau lien vient de partir.")
        return redirect(url_for("comptes.verifie_tes_mails"))
    return _page("comptes/verifie_mails.html", retenue=retenue, invitation=invitation)


@comptes.route("/connexion", methods=["GET", "POST"])
def connexion():
    if (retour := _deja_connecte()) is not None:
        return retour
    if request.method == "GET":
        return _page("comptes/connexion.html")
    email = regles.nettoyer(request.form.get("email", "")).lower()
    mdp = request.form.get("mdp", "")
    try:
        if not (limiteur("connexion_ip").essayer(adresse_ip())
                and limiteur("connexion_compte").essayer(email)):
            raise ErreurCompte("trop_d_essais")
        if not email or not mdp:
            raise ErreurCompte("identifiants_incorrects")
        uid = services.comptes().verifier_mdp(email, mdp)
    except ErreurCompte as erreur:
        return _page("comptes/connexion.html", erreur, email=email)
    apres = regles.page_sure(session.get("apres_connexion"))
    connecter(uid)
    return redirect(apres or url_for("pages.stats"))


@comptes.post("/deconnexion")
def deconnexion():
    # Change aussi la version de session : une copie du cookie (volée, ou restée sur
    # un autre appareil) ne sert plus. Les autres appareils sont donc déconnectés aussi.
    if g.get("utilisateur"):
        services.comptes().deconnecter_partout(g.utilisateur["id"])
    deconnecter()
    return redirect(url_for("pages.accueil"))


@comptes.route("/mot-de-passe-oublie", methods=["GET", "POST"])
def mdp_oublie():
    if request.method == "GET":
        return _page("comptes/mdp_oublie.html")
    try:
        email = regles.verifier_email(request.form.get("email", ""))
        if not limiteur("mail_ip").essayer(adresse_ip()):
            raise ErreurCompte("trop_d_essais")
        services.comptes().envoyer_lien_mdp(email)
    except ErreurCompte as erreur:
        return _page("comptes/mdp_oublie.html", erreur, email=request.form.get("email", ""))
    # Même réponse que l'adresse ait un compte ou non : on ne révèle pas qui est inscrit.
    return _page("comptes/mdp_oublie.html", envoye=True)


@comptes.route("/confirmer", methods=["GET", "POST"])
def confirmer():
    jeton, type_ = request.args.get("token_hash"), request.args.get("type")
    if jeton and type_ in TYPES_LIENS:
        session["lien"] = {"jeton": jeton[:200], "type": type_}
        if type_ == "recovery":
            return redirect(url_for("comptes.nouveau_mdp"))
        return redirect(url_for("comptes.confirmer"))

    lien = session.get("lien")
    if not lien or lien.get("type") == "recovery":
        return _page("comptes/confirmer.html", ErreurCompte("lien_invalide"))
    if request.method == "GET":
        return _page("comptes/confirmer.html", type_lien=lien["type"])
    session.pop("lien", None)
    try:
        uid = services.comptes().confirmer(lien["jeton"], lien["type"])
    except ErreurCompte as erreur:
        return _page("comptes/confirmer.html", erreur)
    if lien["type"] == "email_change":
        if uid is None:
            return _page("comptes/confirmer.html", type_lien="email_change", attente=True)
        flash("C'est fait : ta nouvelle adresse e-mail est enregistrée.")
        return redirect(url_for("parametres.index") if g.get("utilisateur") else url_for("comptes.connexion"))
    if uid is None:
        return _page("comptes/confirmer.html", ErreurCompte("lien_invalide"))
    # Arrivé par un lien d'invitation (lot 7) : retour à l'invitation, sinon Importer.
    apres = regles.page_sure(session.get("apres_connexion"))
    connecter(uid)   # vide aussi la session, donc l'adresse retenue à l'inscription
    if apres and apres.startswith("/invitation/"):
        return redirect(apres)
    return redirect(url_for("envoi.importer"))


@comptes.route("/mot-de-passe/nouveau", methods=["GET", "POST"])
def nouveau_mdp():
    lien = session.get("lien")
    if not lien or lien.get("type") != "recovery":
        return _page("comptes/nouveau_mdp.html", ErreurCompte("lien_invalide"), lien_mort=True)
    if request.method == "GET":
        return _page("comptes/nouveau_mdp.html")
    try:
        mdp = regles.verifier_mdp(request.form.get("mdp", ""))
        uid = services.comptes().mdp_par_lien(lien["jeton"], mdp)
    except ErreurCompte as erreur:
        if erreur.code == "lien_invalide":
            session.pop("lien", None)
            return _page("comptes/nouveau_mdp.html", erreur, lien_mort=True)
        return _page("comptes/nouveau_mdp.html", erreur)
    session.pop("lien", None)
    services.comptes().deconnecter_partout(uid)
    connecter(uid)
    flash("Nouveau mot de passe enregistré. Tes autres appareils sont déconnectés.")
    return redirect(url_for("pages.stats"))
