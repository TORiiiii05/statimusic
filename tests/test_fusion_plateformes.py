"""Historique fusionné : faux export Deezer + faux export Spotify, par l'import complet.

Valeurs attendues : tests/donnees/spotify_test_attendu.md (« Deezer + Spotify »).
Base, stockage et catalogue simulés en mémoire : aucune connexion à Supabase.
"""

import pandas as pd
import pytest

from test_import_reprise import UTILISATEUR, Site

SONS_ATTENDUS = [
    ("Néons", 3305, 14), ("Feu de camp", 1829, 11), ("Marée", 1229, 7), ("Dimanche", 1080, 6),
    ("Escale", 780, 5), ("Brume", 630, 4), ("Néons (Live)", 620, 3), ("Plage", 495, 3),
    ("Sans titre", 465, 4), ("Feu de camp - Remix", 425, 3), ("Démo maison", 150, 1),
]
ARTISTES_ATTENDUS = [
    ("Lune Rousse", 5154), ("Kalo", 3529), ("Mira Sol", 2719), ("Orage Doux", 1275),
    ("Ciel, Mon Mari", 1080), ("DJ Opale", 920),
]


def importer(*plateformes):
    site = Site()
    ids = [site.envoyer(plateforme=p) for p in plateformes]
    assert site.tourner()
    for import_id in ids:
        assert site.base.imports[import_id]["statut"] == "termine", site.base.imports[import_id]["erreur"]
    return site, ids


def classement(site, categorie, avec_ecoutes=False):
    lignes = [c for c in site.base.classements[UTILISATEUR] if c["categorie"] == categorie]
    return [(c["nom"], c["secondes"], c["ecoutes"]) if avec_ecoutes else (c["nom"], c["secondes"])
            for c in sorted(lignes, key=lambda c: c["rang"])]


@pytest.fixture(scope="module")
def fusion():
    return importer("deezer", "spotify")


def test_spotify_seul():
    site, (import_id,) = importer("spotify")
    av = site.base.imports[import_id]["avancement"]
    assert (av["lues"], av["doublons"], av["gardees"], av["valides"], av["skips"]) == (18, 2, 16, 14, 2)
    resume = site.base.resumes[UTILISATEUR]
    assert (resume["secondes"], resume["nb_ecoutes"], resume["nb_sons"], resume["nb_artistes"]) == (2469, 14, 5, 5)


def test_totaux_de_l_historique_fusionne(fusion):
    site, _ = fusion
    resume = site.base.resumes[UTILISATEUR]
    assert (resume["secondes"], resume["jours"], resume["nb_ecoutes"]) == (11008, 232, 61)
    assert (resume["nb_artistes"], resume["nb_sons"]) == (6, 11)
    assert round(resume["secondes_par_jour"], 2) == 47.45


def test_un_son_ecoute_sur_deux_plateformes_compte_une_fois(fusion):
    site, _ = fusion
    assert classement(site, "son", avec_ecoutes=True) == SONS_ATTENDUS


def test_artistes_et_featurings_toutes_plateformes(fusion):
    site, _ = fusion
    assert classement(site, "artiste") == ARTISTES_ATTENDUS


def test_albums_toutes_plateformes(fusion):
    site, _ = fusion
    albums = dict(classement(site, "album"))
    assert (albums["Ville Basse"], albums["Braises"], albums["Ciel Gris"]) == (3634, 2609, 1125)
    assert len(albums) == 9   # « Démo maison » n'a pas d'album


def test_ordre_des_imports_sans_effet(fusion):
    site, _ = fusion
    inverse, _ = importer("spotify", "deezer")
    assert inverse.base.resumes[UTILISATEUR] == site.base.resumes[UTILISATEUR]
    assert classement(inverse, "son", True) == classement(site, "son", True)
    assert classement(inverse, "artiste") == classement(site, "artiste")


def test_meme_instant_sur_deux_plateformes_deux_ecoutes(fusion):
    site, _ = fusion
    historique = site.historique()
    instant = historique[historique["date_utc"] == pd.Timestamp("2025-03-30 01:05:00", tz="UTC")]
    assert sorted(zip(instant["plateforme"], instant["titre"])) == [("deezer", "Dimanche"), ("spotify", "Néons")]


def test_un_meme_son_garde_un_seul_identifiant_interne(fusion):
    site, _ = fusion
    historique = site.historique()
    neons = historique[historique["titre"] == "Néons"]
    assert set(neons["plateforme"]) == {"deezer", "spotify"}
    assert neons["son_id"].nunique() == 1


def test_identifiant_spotify_rattache_au_son_sans_en_etre_la_cle(fusion):
    site, _ = fusion
    magasin = site.magasin
    son_neons = magasin.tables["sons"]["neons|lune rousse"]["id"]
    assert magasin.identifiants[("spotify", "0000000000000000000001")] == son_neons
    assert magasin.identifiants[("isrc", "FRZ112500001")] == son_neons
    assert not any(v == son_neons for (t, _), v in magasin.identifiants.items() if t == "youtube")
    demo = magasin.tables["sons"]["demo maison|orage doux"]["id"]
    assert demo not in {v for (t, _), v in magasin.identifiants.items() if t == "spotify"}


def test_reimporter_l_export_spotify_ne_change_rien(fusion):
    site, _ = importer("deezer", "spotify")
    avant = (site.base.resumes[UTILISATEUR], classement(site, "son", True), len(site.historique()))
    second = site.envoyer(plateforme="spotify")
    assert site.tourner()
    av = site.base.imports[second]["avancement"]
    assert (av["lues"], av["gardees"], av["doublons"]) == (18, 0, 18)
    assert (site.base.resumes[UTILISATEUR], classement(site, "son", True), len(site.historique())) == avant


def test_coupure_a_chaque_action_d_un_import_spotify():
    reference = Site()
    reference.envoyer(plateforme="spotify")
    assert reference.tourner()
    attendu = reference.resultat()
    total = reference.pannes.actions
    for coupure in range(total):
        site = Site()
        site.envoyer(plateforme="spotify")
        assert not site.tourner(coupure_a=coupure), coupure
        assert site.tourner(), coupure          # redémarrage : l'import reprend
        assert site.resultat() == attendu, f"coupure avant l'action {coupure}"


def test_export_spotify_invalide_import_en_erreur_avec_message_clair():
    site = Site()
    import_id = site.envoyer(contenu=b'[{"endTime": "2025-01-01 10:00", "msPlayed": 1000}]', plateforme="spotify")
    site.tourner()
    imp = site.base.imports[import_id]
    assert imp["statut"] == "erreur"
    assert "historique de streaming étendu" in imp["erreur"]


# Lot 4b : Deezer + Spotify + YouTube (tests/donnees/youtube_test_attendu.md) ----------

@pytest.fixture(scope="module")
def fusion3():
    return importer("deezer", "spotify", "youtube")


def test_trois_plateformes_totaux(fusion3):
    site, (_, _, youtube) = fusion3
    resume = site.base.resumes[UTILISATEUR]
    assert (resume["secondes"], resume["jours"], resume["nb_ecoutes"]) == (15498, 232, 72)
    # « Lumières » : seulement sur YouTube, aux indices, vue une fois : ignorée (14/12/2026).
    assert (resume["nb_artistes"], resume["nb_sons"]) == (6, 11)
    assert round(resume["secondes_par_jour"], 2) == 66.8
    # « Ciel, Mon Mari - Dimanche » est reconnu grâce au son déjà au catalogue (Deezer).
    assert site.base.imports[youtube]["avancement"]["youtube"]["couches"]["catalogue"] == 1


def test_trois_plateformes_sons(fusion3):
    site, _ = fusion3
    assert classement(site, "son", avec_ecoutes=True) == [
        ("Néons", 3985, 17), ("Feu de camp", 2084, 13), ("Marée", 1439, 8), ("Dimanche", 1260, 7),
        ("Escale", 1020, 6), ("Brume", 855, 6), ("Néons (Live)", 620, 3), ("Plage", 495, 3),
        ("Sans titre", 465, 4), ("Feu de camp - Remix", 425, 3), ("Démo maison", 150, 1),
    ]


def test_trois_plateformes_artistes_et_albums(fusion3):
    site, _ = fusion3
    assert classement(site, "artiste") == [
        ("Lune Rousse", 6044), ("Kalo", 4024), ("Mira Sol", 2974), ("Orage Doux", 1500),
        ("Ciel, Mon Mari", 1260), ("DJ Opale", 920),
    ]
    albums = dict(classement(site, "album"))
    assert (albums["Ville Basse"], albums["Braises"], albums["Ciel Gris"], len(albums)) == (3634, 2609, 1125, 9)
    assert classement(site, "mix") == [("Lofi pour travailler - 1 heure", 2700)]


def test_un_son_ecoute_sur_trois_plateformes_garde_un_seul_identifiant(fusion3):
    site, _ = fusion3
    historique = site.historique()
    neons = historique[historique["titre"] == "Néons"]
    assert set(neons["plateforme"]) == {"deezer", "spotify", "youtube"}
    assert neons["son_id"].nunique() == 1


def test_reimporter_l_export_youtube_ne_change_rien(fusion3):
    site, _ = importer("deezer", "spotify", "youtube")
    avant = (site.base.resumes[UTILISATEUR], classement(site, "son", True), len(site.historique()))
    second = site.envoyer(plateforme="youtube")
    assert site.tourner()
    av = site.base.imports[second]["avancement"]
    assert (av["lues"], av["gardees"], av["doublons"]) == (19, 0, 12)   # Lumières (vue une fois) n'est plus enregistrée
    assert (site.base.resumes[UTILISATEUR], classement(site, "son", True), len(site.historique())) == avant
