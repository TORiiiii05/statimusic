"""Mise en forme des chiffres pour l'affichage (cadrage_v2.md, « Temps et affichage »).

Espace insécable entre le nombre et l'unité, et entre les milliers :
« 152 h » ne se coupe jamais en fin de ligne.
"""

import math

ESPACE = " "  # espace insécable


def nombre(n: int) -> str:
    """1520 → « 1 520 »."""
    return f"{int(n):,}".replace(",", ESPACE)


def duree(secondes: float) -> str:
    """Durée affichée, toujours arrondie à l'unité inférieure.

    - moins d'1 min : « 45 s » ;
    - moins d'1 h : « 12 min » ;
    - moins de 10 h : « 3 h 25 » (« 3 h 05 », « 3 h » pile) ;
    - à partir de 10 h : heures seules, « 152 h », jamais en jours.
    """
    s = max(0, math.floor(secondes))
    if s < 60:
        return f"{s}{ESPACE}s"
    if s < 3600:
        return f"{s // 60}{ESPACE}min"
    heures, reste = divmod(s, 3600)
    if heures < 10:
        minutes = reste // 60
        return f"{heures}{ESPACE}h" + (f"{ESPACE}{minutes:02d}" if minutes else "")
    return f"{nombre(heures)}{ESPACE}h"


def date_courte(moment, fuseau: str = "Europe/Paris") -> str:
    """Date et heure (avec fuseau) → « 02/02/2018 », le jour vu dans le fuseau de l'utilisateur."""
    from zoneinfo import ZoneInfo

    return moment.astimezone(ZoneInfo(fuseau)).strftime("%d/%m/%Y")
