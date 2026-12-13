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


def ecoutes(n: int) -> str:
    """214 → « 214 écoutes » ; 1 → « 1 écoute » (filtre « Nombre d'écoutes », lot 5b)."""
    return f"{nombre(n)}{ESPACE}écoute" + ("s" if n > 1 else "")


def moyenne(n: float) -> str:
    """Écoutes par jour : 34,6 → « 34 » ; sous 10, un chiffre après la virgule (0,19 → « 0,1 »).
    Toujours arrondi à l'inférieur, comme les durées."""
    if n >= 10:
        return nombre(math.floor(n))
    dixiemes = math.floor(round(n * 10, 6))   # round : 2,3 × 10 ne doit pas donner 22,999…
    entier, reste = divmod(dixiemes, 10)
    return f"{entier},{reste}" if reste else str(entier)


def date_courte(moment, fuseau: str = "Europe/Paris") -> str:
    """Date et heure (avec fuseau) → « 02/02/2018 », le jour vu dans le fuseau de l'utilisateur."""
    from zoneinfo import ZoneInfo

    return moment.astimezone(ZoneInfo(fuseau)).strftime("%d/%m/%Y")
