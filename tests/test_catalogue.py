"""Rattachement du faux export Deezer au catalogue commun (magasin en mémoire)."""

from pathlib import Path

import pandas as pd
import pytest

from app.historique import parquet, regles
from app.historique.catalogue import MagasinMemoire, rattacher
from app.historique.construction import historique_depuis_export_deezer

EXPORT = Path(__file__).parent / "donnees" / "export_deezer_test.xlsx"
EXCEPTIONS = regles.ARTISTES_AVEC_VIRGULE | {"Ciel, Mon Mari"}


@pytest.fixture(scope="module")
def historique(tmp_path_factory):
    destination = tmp_path_factory.mktemp("catalogue") / "historique.parquet"
    historique_depuis_export_deezer(EXPORT, destination, "import-test")
    return parquet.lire(destination)


@pytest.fixture
def rattache(historique):
    magasin = MagasinMemoire()
    tableau, bilan = rattacher(historique, magasin, EXCEPTIONS)
    return magasin, tableau, bilan


def ids_de(tableau, titre):
    return set(tableau.loc[tableau["titre"] == titre, "son_id"])


def test_chaque_ecoute_a_un_son(rattache):
    _, tableau, _ = rattache
    assert tableau["son_id"].notna().all()
    assert tableau["son_id"].nunique() == 8


def test_versions_regroupees_live_et_remix_a_part(rattache):
    _, tableau, _ = rattache
    neons = ids_de(tableau, "Néons")
    assert len(neons) == 1
    assert ids_de(tableau, "Néons (Single Version)") == neons
    assert ids_de(tableau, "Néons (Remastered 2025)") == neons
    assert ids_de(tableau, "Néons (Live)").isdisjoint(neons)
    assert ids_de(tableau, "Feu de camp - Remix").isdisjoint(ids_de(tableau, "Feu de camp (feat. Mira Sol)"))


def test_plusieurs_isrc_pour_un_son(rattache):
    magasin, tableau, _ = rattache
    (neons,) = ids_de(tableau, "Néons")
    isrc = {valeur for (type_, valeur), son in magasin.identifiants.items() if son == neons}
    assert isrc == {"FRZ112500001", "FRZ112400001", "FRZ112500101"}


def test_titres_et_artistes_du_catalogue(rattache):
    magasin, _, _ = rattache
    titres = sorted(s["titre"] for s in magasin.tables["sons"].values())
    assert titres == sorted([
        "Néons", "Néons (Live)", "Marée", "Feu de camp", "Feu de camp - Remix",
        "Escale", "Dimanche", "Sans titre",
    ])
    noms = sorted(a["nom"] for a in magasin.tables["artistes"].values())
    assert noms == ["Ciel, Mon Mari", "DJ Opale", "Kalo", "Lune Rousse", "Mira Sol"]


def test_featurings_lies_dans_l_ordre(rattache):
    magasin, tableau, _ = rattache
    (remix,) = ids_de(tableau, "Feu de camp - Remix")
    noms = {a["id"]: a["nom"] for a in magasin.tables["artistes"].values()}
    liens = sorted(
        (lien["position"], noms[lien["artiste_id"]])
        for lien in magasin.liens["sons_artistes"].values() if lien["son_id"] == remix
    )
    assert liens == [(1, "Kalo"), (2, "Mira Sol"), (3, "DJ Opale")]


def test_albums_titre_plus_artiste_principal(rattache):
    magasin, tableau, _ = rattache
    albums = magasin.tables["albums"]
    assert len(albums) == 8
    noms = {a["id"]: a["nom"] for a in magasin.tables["artistes"].values()}
    assert {(a["titre"], noms[a["artiste_id"]]) for a in albums.values()} >= {
        ("Ville Basse", "Lune Rousse"), ("Braises", "Kalo"), ("Feu de camp (Remixes)", "Kalo"),
    }
    # « Néons » est sur trois albums (album, single, deluxe) : un seul son, trois liens.
    (neons,) = ids_de(tableau, "Néons")
    assert sum(1 for (son, _) in magasin.liens["sons_albums"] if son == neons) == 3


def test_premier_import_rien_de_connu(rattache):
    _, _, bilan = rattache
    assert (bilan.sons, bilan.sons_trouves, bilan.secondes) == (8, 0, 8539)
    assert bilan.taux_sons == 0


def test_second_import_tout_est_connu_et_rien_n_est_cree(historique, rattache):
    magasin, premier, _ = rattache
    taille = {t: len(lignes) for t, lignes in magasin.tables.items()}
    second, bilan = rattacher(historique, magasin, EXCEPTIONS)
    assert {t: len(lignes) for t, lignes in magasin.tables.items()} == taille
    assert list(second["son_id"]) == list(premier["son_id"])
    assert (bilan.sons_trouves, bilan.taux_sons, bilan.taux_temps) == (8, 1, 1)


def test_son_precharge_trouve_par_isrc_meme_avec_un_autre_titre(historique):
    magasin = MagasinMemoire()
    magasin.creer("sons", [{"cle": "neons|lune rousse", "titre": "Néons", "artiste_principal": "Lune Rousse"}])
    (son_id,) = magasin.ids_par_cles("sons", ["neons|lune rousse"]).values()
    magasin.ajouter_identifiants([{"type": "isrc", "valeur": "FRZ112500001", "son_id": son_id}])
    tableau, bilan = rattacher(historique, magasin, EXCEPTIONS)
    assert ids_de(tableau, "Néons") == {son_id}
    assert bilan.sons_trouves == 1
    assert bilan.secondes_trouvees == 2580


def test_son_trouve_par_isrc_prioritaire_sur_la_cle():
    magasin = MagasinMemoire()
    magasin.creer("sons", [{"cle": "autre|x", "titre": "Autre", "artiste_principal": "X"}])
    (son_id,) = magasin.ids_par_cles("sons", ["autre|x"]).values()
    magasin.ajouter_identifiants([{"type": "isrc", "valeur": "ISRC1", "son_id": son_id}])
    historique = pd.DataFrame([{
        "titre": "Titre différent", "artiste": "Y", "album": "", "isrc": "ISRC1", "secondes": 100,
    }])
    tableau, _ = rattacher(historique, magasin)
    assert list(tableau["son_id"]) == [son_id]


def test_historique_vide():
    tableau, bilan = rattacher(pd.DataFrame(columns=parquet.COLONNES), MagasinMemoire())
    assert tableau.empty and bilan.sons == 0
