"""Calculs de la vue par défaut sur le faux export Deezer.

Chaque chiffre vient de tests/donnees/deezer_test_attendu.md (validé par Jules).
"""

from pathlib import Path

import pandas as pd
import pytest

from app.historique import parquet, regles
from app.historique.construction import historique_depuis_export_deezer
from app.stats import vue_defaut
from app.stats.formats import ESPACE, duree

EXPORT = Path(__file__).parent / "donnees" / "export_deezer_test.xlsx"
# « Ciel, Mon Mari » est un groupe inventé : on l'ajoute aux noms avec une virgule.
EXCEPTIONS = regles.ARTISTES_AVEC_VIRGULE | {"Ciel, Mon Mari"}


@pytest.fixture(scope="module")
def vue(tmp_path_factory):
    destination = tmp_path_factory.mktemp("vue") / "historique.parquet"
    historique_depuis_export_deezer(EXPORT, destination, "import-test")
    return vue_defaut.calculer(parquet.lire(destination), exceptions=EXCEPTIONS)


def lignes(classement):
    """(nom, artistes, secondes, écoutes, découverte à Paris) dans l'ordre des rangs."""
    assert list(classement["rang"]) == list(range(1, len(classement) + 1))
    decouvertes = classement["decouverte_utc"].dt.tz_convert("Europe/Paris").dt.strftime("%d/%m/%Y %H:%M")
    return list(zip(
        classement["nom"],
        classement["artistes"].map(", ".join),
        classement["secondes"],
        classement["ecoutes"],
        decouvertes,
    ))


def test_resume(vue):
    r = vue.resume
    assert r.secondes == 8539
    assert r.jours == 213
    assert r.secondes_par_jour == pytest.approx(8539 / 213)
    assert (r.artistes, r.sons, r.ecoutes) == (5, 8, 47)


def test_resume_affiche(vue):
    r = vue.resume
    assert duree(r.secondes).replace(ESPACE, " ") == "2 h 22"
    assert duree(r.secondes_par_jour).replace(ESPACE, " ") == "40 s"


def test_classement_des_sons(vue):
    assert lignes(vue.sons) == [
        ("Néons", "Lune Rousse", 2580, 11, "29/03/2025 00:10"),
        ("Feu de camp", "Kalo, Mira Sol", 1360, 8, "30/03/2025 03:00"),
        ("Marée", "Lune Rousse", 1229, 7, "29/03/2025 09:00"),
        ("Dimanche", "Ciel, Mon Mari", 1080, 6, "30/03/2025 03:05"),
        ("Escale", "Kalo", 780, 5, "29/03/2025 09:04"),
        ("Néons (Live)", "Lune Rousse", 620, 3, "19/05/2025 00:00"),
        ("Sans titre", "Mira Sol", 465, 4, "20/04/2025 22:00"),
        ("Feu de camp - Remix", "Kalo, Mira Sol, DJ Opale", 425, 3, "10/05/2025 09:30"),
    ]


def test_classement_des_artistes(vue):
    assert lignes(vue.artistes) == [
        ("Lune Rousse", "Lune Rousse", 4429, 21, "29/03/2025 00:10"),
        ("Kalo", "Kalo", 2565, 16, "29/03/2025 09:04"),
        ("Mira Sol", "Mira Sol", 2250, 15, "30/03/2025 03:00"),
        ("Ciel, Mon Mari", "Ciel, Mon Mari", 1080, 6, "30/03/2025 03:05"),
        ("DJ Opale", "DJ Opale", 425, 3, "10/05/2025 09:30"),
    ]


def test_classement_des_albums(vue):
    assert lignes(vue.albums) == [
        ("Ville Basse", "Lune Rousse", 2909, 14, "29/03/2025 00:10"),
        ("Braises", "Kalo", 2140, 13, "29/03/2025 09:04"),
        ("Le Salon", "Ciel, Mon Mari", 1080, 6, "30/03/2025 03:05"),
        ("Live à la Cigale", "Lune Rousse", 620, 3, "19/05/2025 00:00"),
        ("Ville Basse (Deluxe)", "Lune Rousse", 480, 2, "20/06/2025 18:04"),
        ("Démos", "Mira Sol", 465, 4, "20/04/2025 22:00"),
        ("Feu de camp (Remixes)", "Kalo", 425, 3, "10/05/2025 09:30"),
        ("Néons - Single", "Lune Rousse", 420, 2, "05/04/2025 20:00"),
    ]


def test_durees_des_podiums(vue):
    temps = [duree(s).replace(ESPACE, " ") for s in vue.artistes["secondes"].head(3)]
    assert temps == ["1 h 13", "42 min", "37 min"]


# --- Petits historiques fabriqués pour les règles isolées ---------------------

def ecoute(date, titre, artiste, secondes, album="Album"):
    return {
        "date_utc": pd.Timestamp(date, tz="UTC"), "titre": titre, "artiste": artiste,
        "album": album, "secondes": secondes, "valide": regles.est_valide(secondes),
    }


def test_historique_vide():
    vide = pd.DataFrame(columns=parquet.COLONNES)
    vue = vue_defaut.calculer(vide)
    assert vue.resume is None
    assert vue.artistes.empty and vue.sons.empty and vue.albums.empty


def test_artiste_seulement_skippe_pas_compte_mais_son_temps_oui():
    historique = pd.DataFrame([
        ecoute("2025-01-01 10:00", "A", "Groupe", 200),
        ecoute("2025-01-01 11:00", "B", "Zappé", 8),   # une seule écoute de 8 s : un skip, pas un son court
    ])
    vue = vue_defaut.calculer(historique)
    assert vue.resume.secondes == 208
    assert vue.resume.artistes == 1
    assert list(vue.artistes["nom"]) == ["Groupe"]
    assert list(vue.sons["nom"]) == ["A"]


def test_un_skip_ne_fait_pas_la_decouverte():
    historique = pd.DataFrame([
        ecoute("2025-01-01 10:00", "A", "Groupe", 9),    # skip : moins de 10 s
        ecoute("2025-01-02 10:00", "A", "Groupe", 10),   # première écoute valide (limite)
    ])
    vue = vue_defaut.calculer(historique, fuseau="UTC")
    assert vue.sons["decouverte_utc"].iloc[0] == pd.Timestamp("2025-01-02 10:00", tz="UTC")
    assert vue.sons["ecoutes"].iloc[0] == 1


def test_jours_calendaires_meme_sans_ecoute():
    historique = pd.DataFrame([
        ecoute("2025-01-01 10:00", "A", "Groupe", 100),
        ecoute("2025-01-10 10:00", "A", "Groupe", 100),
    ])
    r = vue_defaut.calculer(historique).resume
    assert r.jours == 10
    assert r.secondes_par_jour == 20


def test_jours_comptes_dans_le_fuseau_de_l_utilisateur():
    # 31/12 23:30 UTC = 01/01 00:30 à Paris : un seul jour à Paris, deux en UTC.
    historique = pd.DataFrame([
        ecoute("2024-12-31 23:30", "A", "Groupe", 100),
        ecoute("2025-01-01 20:00", "A", "Groupe", 100),
    ])
    assert vue_defaut.calculer(historique).resume.jours == 1
    assert vue_defaut.calculer(historique, fuseau="UTC").resume.jours == 2


def test_egalite_departagee_par_les_ecoutes_puis_la_decouverte():
    historique = pd.DataFrame([
        ecoute("2025-01-02 10:00", "Tardif", "X", 100),
        ecoute("2025-01-01 10:00", "Précoce", "Y", 100),
        ecoute("2025-01-03 10:00", "Deux fois", "Z", 50),
        ecoute("2025-01-03 11:00", "Deux fois", "Z", 50),
    ])
    assert list(vue_defaut.calculer(historique).sons["nom"]) == ["Deux fois", "Précoce", "Tardif"]


def test_album_vide_ignore():
    historique = pd.DataFrame([ecoute("2025-01-01 10:00", "A", "Groupe", 100, album="")])
    vue = vue_defaut.calculer(historique)
    assert vue.albums.empty
    assert len(vue.sons) == 1
