"""Règles de données : seuil des 10 s, artistes multiples, regroupement des versions."""

import pytest

from app.historique.regles import cle_son, est_valide, nettoyer_titre, normaliser, separer_artistes


@pytest.mark.parametrize("secondes, attendu", [(0, False), (9, False), (10, True), (29, True), (240, True)])
def test_seuil_des_10_secondes(secondes, attendu):
    assert est_valide(secondes) is attendu


def test_separer_plusieurs_artistes():
    assert separer_artistes("Kalo, Mira Sol, DJ Opale") == ["Kalo", "Mira Sol", "DJ Opale"]
    assert separer_artistes("Kalo") == ["Kalo"]
    assert separer_artistes("") == []


def test_ne_coupe_pas_un_nom_avec_virgule():
    assert separer_artistes("Tyler, The Creator") == ["Tyler, The Creator"]
    assert separer_artistes("Kali Uchis, Tyler, The Creator") == ["Kali Uchis", "Tyler, The Creator"]
    assert separer_artistes("Ciel, Mon Mari", exceptions={"Ciel, Mon Mari"}) == ["Ciel, Mon Mari"]
    # Sans l'exception, le nom serait coupé en deux : c'est le piège.
    assert separer_artistes("Ciel, Mon Mari", exceptions=set()) == ["Ciel", "Mon Mari"]


@pytest.mark.parametrize("titre, attendu", [
    ("Néons", "Néons"),
    ("Néons (Single Version)", "Néons"),
    ("Néons (Remastered 2025)", "Néons"),
    ("Néons - 2011 Remaster", "Néons"),
    ("Néons [Radio Edit]", "Néons"),
    ("Feu de camp (feat. Mira Sol)", "Feu de camp"),
    ("Feu de camp feat. Mira Sol", "Feu de camp"),
    ("Néons (Live)", "Néons (Live)"),
    ("Feu de camp - Remix", "Feu de camp - Remix"),
    ("Néons (Sped Up)", "Néons (Sped Up)"),
])
def test_nettoyer_titre(titre, attendu):
    assert nettoyer_titre(titre) == attendu


def test_versions_regroupees_en_un_son():
    neons = cle_son("Néons", "Lune Rousse")
    assert cle_son("Néons (Single Version)", "Lune Rousse") == neons
    assert cle_son("Néons (Remastered 2025)", "Lune Rousse") == neons
    assert cle_son("NEONS", "Lune Rousse") == neons


def test_live_et_remix_restent_a_part():
    assert cle_son("Néons (Live)", "Lune Rousse") != cle_son("Néons", "Lune Rousse")
    assert cle_son("Feu de camp - Remix", "Kalo, Mira Sol, DJ Opale") != cle_son(
        "Feu de camp (feat. Mira Sol)", "Kalo, Mira Sol"
    )


def test_meme_titre_autre_artiste_autre_son():
    assert cle_son("Escale", "Kalo") != cle_son("Escale", "Mira Sol")


def test_son_avec_featuring_garde_l_artiste_principal():
    assert cle_son("Feu de camp (feat. Mira Sol)", "Kalo, Mira Sol") == cle_son("Feu de camp", "Kalo")


def test_normaliser_lettres_latines_sans_accents_ni_ponctuation():
    assert normaliser("  Néons — Édition SPÉCIALE !  ") == "neons edition speciale"
    assert normaliser("Mötley_Crüe") == "motley crue"


def test_normaliser_garde_les_autres_alphabets():
    # Avant : tous ces titres donnaient une clé vide, donc un seul « son ».
    titres = ["夜に駆ける", "群青", "Кино", "Звезда по имени Солнце", "봄날", "Dynamite"]
    cles = [normaliser(t) for t in titres]
    assert all(cles)
    assert len(set(cles)) == len(titres)
    assert normaliser("КИНО") == normaliser("кино")


def test_normaliser_garde_les_accents_qui_changent_le_mot():
    assert normaliser("がき") != normaliser("かき")
    assert normaliser("Й") == "й"


def test_sons_en_japonais_pas_confondus():
    assert cle_son("夜に駆ける", "YOASOBI") != cle_son("群青", "YOASOBI")
    assert cle_son("봄날", "BTS") != cle_son("Dynamite", "BTS")
