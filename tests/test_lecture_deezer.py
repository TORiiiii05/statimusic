"""Lecture du faux export Deezer et écriture de l'historique .parquet.

Valeurs attendues : tests/donnees/deezer_test_attendu.md.
"""

from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from app.historique import deezer, parquet
from app.historique.construction import historique_depuis_export_deezer
from app.historique.dedoublonnage import cles

EXPORT = Path(__file__).parent / "donnees" / "export_deezer_test.xlsx"
PARIS = ZoneInfo("Europe/Paris")


def lire_tout(taille=deezer.TAILLE_MORCEAU):
    return pd.concat(deezer.lire_morceaux(EXPORT, "import-test", taille), ignore_index=True)


@pytest.fixture
def historique(tmp_path):
    destination = tmp_path / "historique.parquet"
    bilan = historique_depuis_export_deezer(EXPORT, destination, "import-test")
    return bilan, parquet.lire(destination), destination


def heure_paris(tableau, titre, heure_utc):
    instant = pd.Timestamp(heure_utc, tz="UTC")
    ligne = tableau[(tableau["titre"] == titre) & (tableau["date_utc"] == instant)]
    assert len(ligne) == 1
    return ligne["date_utc"].iloc[0].tz_convert(PARIS)


def test_lit_toutes_les_lignes():
    assert len(lire_tout()) == 50


def test_ne_garde_jamais_l_adresse_ip_ni_l_appareil():
    colonnes = set(lire_tout().columns)
    assert colonnes == set(parquet.COLONNES)
    assert not any("ip" == c or "platform" in c for c in colonnes)


def test_meme_resultat_quelle_que_soit_la_taille_des_morceaux():
    pd.testing.assert_frame_equal(lire_tout(taille=7), lire_tout())


def test_bilan_de_l_import(historique):
    bilan, tableau, _ = historique
    assert (bilan.lues, bilan.doublons, bilan.gardees) == (50, 1, 49)
    assert (bilan.valides, bilan.skips) == (47, 2)
    assert len(tableau) == 49


def test_secondes_et_skips(historique):
    _, tableau, _ = historique
    assert tableau["secondes"].sum() == 8539
    limite = tableau[tableau["secondes"].isin([0, 5, 10])].set_index("secondes")
    assert bool(limite.loc[0, "skip"]) and bool(limite.loc[5, "skip"])
    assert bool(limite.loc[10, "valide"])   # n°21 : limite des 10 s


def test_plateforme_et_mix(historique):
    _, tableau, _ = historique
    assert set(tableau["plateforme"]) == {"deezer"}
    assert not tableau["mix"].any()


def test_son_sans_isrc_garde(historique):
    _, tableau, _ = historique
    sans_isrc = tableau[tableau["titre"] == "Sans titre"]
    assert len(sans_isrc) == 4
    assert sans_isrc["isrc"].isna().all()


def test_passage_a_l_heure_d_ete(historique):
    _, tableau, _ = historique
    assert heure_paris(tableau, "Néons", "2025-03-30 00:30").strftime("%H:%M") == "01:30"
    assert heure_paris(tableau, "Marée", "2025-03-30 00:59").strftime("%H:%M") == "01:59"
    assert heure_paris(tableau, "Feu de camp (feat. Mira Sol)", "2025-03-30 01:00").strftime("%H:%M") == "03:00"


def test_retour_a_l_heure_d_hiver_pas_un_doublon(historique):
    _, tableau, _ = historique
    premiere = heure_paris(tableau, "Feu de camp (feat. Mira Sol)", "2025-10-26 00:30")
    seconde = heure_paris(tableau, "Feu de camp (feat. Mira Sol)", "2025-10-26 01:30")
    assert premiere.strftime("%H:%M") == seconde.strftime("%H:%M") == "02:30"
    assert premiere != seconde


def test_changement_de_jour_a_paris(historique):
    _, tableau, _ = historique
    locales = tableau["date_utc"].dt.tz_convert(PARIS)
    assert locales.min().strftime("%d/%m/%Y %H:%M") == "29/03/2025 00:10"
    assert locales.max().strftime("%d/%m/%Y %H:%M") == "27/10/2025 00:30"
    assert heure_paris(tableau, "Dimanche", "2025-06-14 22:30").strftime("%d/%m") == "15/06"


def test_reimporter_le_meme_fichier_ne_change_rien(historique, tmp_path):
    _, tableau, _ = historique
    bilan = historique_depuis_export_deezer(
        EXPORT, tmp_path / "second.parquet", "import-test-2", cles_existantes=cles(tableau)
    )
    assert (bilan.lues, bilan.gardees, bilan.doublons) == (50, 0, 50)


def test_fichier_qui_n_est_pas_un_export_deezer(tmp_path):
    from openpyxl import Workbook

    faux = tmp_path / "autre.xlsx"
    Workbook().save(faux)
    with pytest.raises(deezer.ExportInvalide):
        list(deezer.lire_morceaux(faux, "x"))
