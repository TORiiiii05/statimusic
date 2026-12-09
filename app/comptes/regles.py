"""Règles des formulaires de compte, et messages montrés à l'utilisateur.

Rien ici ne parle à Supabase : ces règles se testent seules.
"""

import re
import unicodedata
from functools import lru_cache
from urllib.parse import urlsplit
from zoneinfo import available_timezones

FUSEAU_DEFAUT = "Europe/Paris"
MDP_MIN = 8
MDP_MAX = 72        # au-delà, Supabase ignore la fin du mot de passe
EMAIL_MAX = 254
NOM_MAX = 30        # même règle que la table utilisateurs (0004_lot3_nom.sql)

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

MESSAGES = {
    "nom_vide": "Dis-nous comment t'appeler : un prénom ou un pseudo suffit.",
    "nom_long": f"{NOM_MAX} caractères maximum. Un surnom, peut-être ?",
    "email_invalide": "Cette adresse e-mail a l'air bizarre.",
    "mdp_court": f"{MDP_MIN} caractères minimum, pour que personne ne devine.",
    "mdp_long": f"{MDP_MAX} caractères maximum. Là, c'est un roman.",
    "mdp_faible": "Ce mot de passe est trop facile à deviner. Ajoute des chiffres ou des signes.",
    "meme_mdp": "C'est déjà ton mot de passe actuel.",
    "fuseau_invalide": "Choisis un fuseau horaire dans la liste.",
    "identifiants_incorrects": "E-mail ou mot de passe incorrect.",
    "mdp_incorrect": "Mot de passe incorrect.",
    "email_non_confirme": "Ton adresse n'est pas encore confirmée : clique sur le lien reçu par mail.",
    "lien_invalide": "Ce lien a expiré ou a déjà servi. Demande-en un nouveau.",
    "trop_d_essais": "Doucement ! Trop d'essais d'un coup. Réessaie dans quelques minutes.",
    "indisponible": "Oups, souci de notre côté. Réessaie dans un instant.",
}


class ErreurCompte(Exception):
    """Erreur à montrer à l'utilisateur ; `code` est une clé de MESSAGES."""

    def __init__(self, code: str, champ: str | None = None):
        super().__init__(code)
        self.code = code
        self.champ = champ

    @property
    def message(self) -> str:
        return MESSAGES[self.code]


def nettoyer(texte: str | None) -> str:
    return unicodedata.normalize("NFC", (texte or "").strip())


def verifier_nom(nom: str) -> str:
    """Prénom ou pseudo affiché sur le site : pas unique, jamais utilisé pour se connecter."""
    nom = " ".join(nettoyer(nom).split())   # espaces en trop retirés
    nom = "".join(c for c in nom if unicodedata.category(c)[0] != "C")   # caractères invisibles
    if not nom:
        raise ErreurCompte("nom_vide", "nom")
    if len(nom) > NOM_MAX:
        raise ErreurCompte("nom_long", "nom")
    return nom


def verifier_email(email: str) -> str:
    email = nettoyer(email).lower()
    if len(email) > EMAIL_MAX or not _EMAIL.fullmatch(email):
        raise ErreurCompte("email_invalide", "email")
    return email


def verifier_mdp(mdp: str, champ: str = "mdp") -> str:
    mdp = mdp or ""
    if len(mdp) < MDP_MIN:
        raise ErreurCompte("mdp_court", champ)
    if len(mdp.encode("utf-8")) > MDP_MAX:
        raise ErreurCompte("mdp_long", champ)
    return mdp


@lru_cache(maxsize=1)
def fuseaux() -> list[str]:
    """Fuseaux proposés : ceux de la base tz, sans les anciens noms (« Etc/… », « US/… »)."""
    return sorted(f for f in available_timezones()
                  if "/" in f and not f.startswith(("Etc/", "SystemV/", "US/", "posix/", "right/")))


def verifier_fuseau(fuseau: str) -> str:
    fuseau = nettoyer(fuseau)
    if fuseau not in set(fuseaux()) and fuseau != "UTC":
        raise ErreurCompte("fuseau_invalide", "fuseau")
    return fuseau


def page_sure(adresse: str | None) -> str | None:
    """Adresse de retour après connexion, seulement si elle reste sur le site.

    Refuse « https://autre.site », « //autre.site » et « /\\autre.site » (que certains
    navigateurs lisent comme une adresse d'un autre site).
    """
    if not adresse or not adresse.startswith("/") or adresse.startswith(("//", "/\\")):
        return None
    morceaux = urlsplit(adresse)
    if morceaux.scheme or morceaux.netloc or "\\" in adresse:
        return None
    return adresse
