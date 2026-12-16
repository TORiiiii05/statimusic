"""Règles des amis, sans Supabase ni Flask."""

import secrets
import unicodedata


def nouveau_code() -> str:
    """Code d'un lien d'invitation : 128 bits au hasard, impossible à deviner."""
    return secrets.token_urlsafe(16)


def de(nom: str) -> str:
    """« de Léa », « d'Inès ». Devant un h ou un y : « de »."""
    premiere = unicodedata.normalize("NFD", nom[:1]).lower()[:1]
    return f"d'{nom}" if premiere and premiere in "aeiouœæ" else f"de {nom}"


# Couleurs du rond d'un ami (palette de design_v2.md), assez claires pour un texte sombre.
COULEURS = ("g2", "g4", "g5", "g6", "g7", "g8", "g12")


def couleur(amitie_id: str) -> str:
    """Toujours la même pour un ami."""
    return COULEURS[int(amitie_id.replace("-", "")[:8], 16) % len(COULEURS)]
