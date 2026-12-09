"""Mise en forme des durées (cadrage_v2.md) : arrondi à l'unité inférieure."""

import pytest

from app.stats.formats import ESPACE, duree, nombre


def affiche(texte):
    """Les tests s'écrivent avec des espaces normales, plus lisibles."""
    return texte.replace(ESPACE, " ")


@pytest.mark.parametrize("secondes, attendu", [
    (0, "0 s"),
    (45, "45 s"),
    (59.9, "59 s"),
    (40.09, "40 s"),            # minutes par jour du fichier de test
    (60, "1 min"),
    (2565, "42 min"),           # 42,75 min → 42 min
    (3599, "59 min"),
    (3600, "1 h"),
    (3900, "1 h 05"),
    (4429, "1 h 13"),           # Lune Rousse
    (8539, "2 h 22"),           # temps total du fichier de test
    (12300, "3 h 25"),
    (35999, "9 h 59"),
    (36000, "10 h"),
    (152 * 3600 + 3599, "152 h"),
    (1520 * 3600, "1 520 h"),   # jamais en jours
    (-5, "0 s"),
])
def test_duree(secondes, attendu):
    assert affiche(duree(secondes)) == attendu


def test_espace_insecable():
    assert duree(8539) == f"2{ESPACE}h{ESPACE}22"


def test_nombre():
    assert affiche(nombre(139026)) == "139 026"
    assert nombre(41) == "41"
