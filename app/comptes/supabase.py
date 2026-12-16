"""Comptes dans Supabase Auth et la table utilisateurs (côté serveur seulement).

Deux sortes d'appels :
- au nom d'un visiteur (inscription, connexion, liens reçus par mail) : un client neuf,
  avec la clé publique, à chaque appel. Le jeton Supabase obtenu reste dans ce client,
  sur le serveur, et disparaît avec lui : il ne va jamais dans le navigateur ;
- avec la clé secrète (lire la table utilisateurs, effacer un compte).

Pas de test automatique ici (les tests n'utilisent jamais Supabase) : tests/test_comptes.py
utilise une simulation qui fait la même chose (FauxComptes).
"""

import logging
from collections.abc import Iterator
from contextlib import contextmanager

from supabase import Client, create_client
from supabase.lib.client_options import SyncClientOptions
from supabase_auth.errors import AuthError

from app.comptes.regles import ErreurCompte

journal = logging.getLogger(__name__)

# Codes d'erreur de Supabase Auth → message montré (app/comptes/regles.py).
_CODES = {
    "invalid_credentials": "identifiants_incorrects",
    "email_not_confirmed": "email_non_confirme",
    "weak_password": "mdp_faible",
    "same_password": "meme_mdp",
    "otp_expired": "lien_invalide",
    "flow_state_expired": "lien_invalide",
    "flow_state_not_found": "lien_invalide",
    "bad_jwt": "lien_invalide",
    "email_address_invalid": "email_invalide",
    "validation_failed": "email_invalide",
    "over_request_rate_limit": "trop_d_essais",
    "over_email_send_rate_limit": "trop_d_essais",
}

_COLONNES = "id,nom,fuseau,version_session,recalcul_demande,filtres,partage_amis"


def _traduire(erreur: AuthError, par_defaut: str = "indisponible") -> ErreurCompte:
    code = _CODES.get(getattr(erreur, "code", None) or "", par_defaut)
    if code == "indisponible":
        # Seulement le code de Supabase : jamais l'e-mail ni le message complet.
        journal.warning("Supabase Auth : erreur %s", getattr(erreur, "code", None))
    return ErreurCompte(code)


class ComptesSupabase:
    def __init__(self, serveur: Client, url: str, cle_publique: str):
        self.serveur = serveur
        self.url = url
        self.cle_publique = cle_publique

    def _visiteur(self) -> Client:
        return create_client(self.url, self.cle_publique, options=SyncClientOptions(
            persist_session=False, auto_refresh_token=False))

    @contextmanager
    def _visite(self) -> Iterator[Client]:
        """Client visiteur dont la session Supabase est fermée à la fin.

        Sinon, chaque connexion laisserait une session inutilisée dans Supabase Auth
        (son jeton ne quitte jamais le serveur : c'est du ménage, pas une faille).
        """
        visiteur = self._visiteur()
        try:
            yield visiteur
        finally:
            try:
                visiteur.auth.sign_out({"scope": "local"})   # cette session seulement
            except Exception:  # noqa: BLE001 – une session restée ouverte expire seule
                journal.warning("Supabase Auth : session non fermée")

    # Table utilisateurs ------------------------------------------------------

    def utilisateur(self, uid: str) -> dict | None:
        lignes = self.serveur.table("utilisateurs").select(_COLONNES).eq("id", uid).limit(1).execute().data
        return lignes[0] if lignes else None

    def modifier(self, uid: str, champs: dict) -> None:
        self.serveur.table("utilisateurs").update(champs).eq("id", uid).execute()

    def deconnecter_partout(self, uid: str) -> int:
        """Change la version de session : les autres appareils sont déconnectés."""
        version = (self.utilisateur(uid) or {}).get("version_session", 1) + 1
        self.modifier(uid, {"version_session": version})
        return version

    # Supabase Auth ------------------------------------------------------------

    def email(self, uid: str) -> str | None:
        try:
            return self.serveur.auth.admin.get_user_by_id(uid).user.email
        except AuthError:
            return None

    def inscrire(self, nom: str, email: str, mdp: str, fuseau: str) -> None:
        """Crée le compte ; Supabase envoie le mail de confirmation.

        Adresse déjà utilisée : Supabase ne dit rien et n'envoie rien (pour ne pas
        révéler qui a un compte) ; on affiche la même page « Vérifie tes mails ».
        """
        try:
            self._visiteur().auth.sign_up({
                "email": email, "password": mdp,
                "options": {"data": {"nom": nom, "fuseau": fuseau}},
            })
        except AuthError as erreur:
            raise _traduire(erreur) from erreur

    def renvoyer_confirmation(self, email: str) -> None:
        try:
            self._visiteur().auth.resend({"type": "signup", "email": email})
        except AuthError as erreur:
            raise _traduire(erreur) from erreur

    def verifier_mdp(self, email: str, mdp: str) -> str:
        """Identifiant interne du compte si le mot de passe est bon."""
        with self._visite() as visiteur:
            try:
                return visiteur.auth.sign_in_with_password({"email": email, "password": mdp}).user.id
            except AuthError as erreur:
                raise _traduire(erreur) from erreur

    def confirmer(self, jeton: str, type_: str) -> str | None:
        """Lien reçu par mail (inscription ou changement d'adresse).

        Renvoie le compte confirmé, ou None quand Supabase attend encore le second
        lien d'un changement d'adresse (un lien envoyé à chaque adresse).
        """
        with self._visite() as visiteur:
            try:
                reponse = visiteur.auth.verify_otp({"token_hash": jeton, "type": type_})
            except AuthError as erreur:
                raise _traduire(erreur, "lien_invalide") from erreur
            return reponse.user.id if reponse.user and reponse.session else None

    def envoyer_lien_mdp(self, email: str) -> None:
        """Mail « mot de passe oublié ». Adresse inconnue : rien ne part, rien n'est dit."""
        try:
            self._visiteur().auth.reset_password_for_email(email)
        except AuthError as erreur:
            raise _traduire(erreur) from erreur

    def mdp_par_lien(self, jeton: str, mdp: str) -> str:
        """Nouveau mot de passe choisi depuis le lien du mail « mot de passe oublié »."""
        with self._visite() as visiteur:
            try:
                reponse = visiteur.auth.verify_otp({"token_hash": jeton, "type": "recovery"})
            except AuthError as erreur:
                raise _traduire(erreur, "lien_invalide") from erreur
            try:
                visiteur.auth.update_user({"password": mdp})
            except AuthError as erreur:
                raise _traduire(erreur) from erreur
            return reponse.user.id

    def changer_mdp(self, uid: str, ancien: str, nouveau: str) -> None:
        with self._visite() as visiteur:
            self._se_reconnecter(visiteur, uid, ancien)
            try:
                visiteur.auth.update_user({"password": nouveau})
            except AuthError as erreur:
                raise _traduire(erreur) from erreur

    def changer_email(self, uid: str, mdp: str, nouvel_email: str) -> None:
        """Supabase envoie un lien à l'ancienne et à la nouvelle adresse ; rien ne change avant."""
        with self._visite() as visiteur:
            self._se_reconnecter(visiteur, uid, mdp)
            try:
                visiteur.auth.update_user({"email": nouvel_email})
            except AuthError as erreur:
                raise _traduire(erreur) from erreur

    def _se_reconnecter(self, visiteur: Client, uid: str, mdp: str) -> None:
        """Mot de passe redemandé avant un changement sensible."""
        email = self.email(uid)
        if not email:
            raise ErreurCompte("indisponible")
        try:
            reponse = visiteur.auth.sign_in_with_password({"email": email, "password": mdp})
        except AuthError as erreur:
            code = _traduire(erreur).code
            raise ErreurCompte("mdp_incorrect" if code == "identifiants_incorrects" else code, "mdp") from erreur
        if reponse.user.id != uid:
            raise ErreurCompte("indisponible")

    def verifier_mdp_de(self, uid: str, mdp: str) -> None:
        with self._visite() as visiteur:
            self._se_reconnecter(visiteur, uid, mdp)

    def supprimer_compte(self, uid: str) -> None:
        """Le compte Supabase Auth ; sa ligne utilisateurs, ses imports et résultats suivent (cascade)."""
        self.serveur.auth.admin.delete_user(uid)
