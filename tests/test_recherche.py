"""Recherche du header (lot 5c) : pertinence, lettres en rose, route POST.

Règles décidées avec Jules le 14/12/2026 (app/stats/suggestions.py). Le faux export
Deezer importé comme sur le site (tests/donnees/deezer_test_attendu.md)."""

import pytest

from app.stats import suggestions
from test_import_reprise import UTILISATEUR
from test_pages_stats import SourceMemoire, creer_client, site_importe  # noqa: F401


def ligne(categorie, nom, secondes, artistes=(), rang=1, element_id=1):
    return {"categorie": categorie, "nom": nom, "artistes": list(artistes), "rang": rang,
            "element_id": element_id, "secondes": secondes, **suggestions.formes(nom, list(artistes))}


def noms(lignes, texte):
    return [l["nom"] for l in suggestions.filtrer(lignes, suggestions.texte_cherche(texte))]


# --- Pertinence --------------------------------------------------------------------

def test_accents_majuscules_et_ponctuation_ignores():
    lignes = [ligne("artiste", "Beyoncé", 100), ligne("son", "Ça va pas", 50, ["Zed"])]
    assert noms(lignes, "beyonce") == ["Beyoncé"]
    assert noms(lignes, "BEYONCÉ") == ["Beyoncé"]
    assert noms(lignes, "ca va") == ["Ça va pas"]


def test_debut_des_mots_seulement():
    lignes = [ligne("son", "Sous la lune", 10, ["A"]), ligne("son", "Fortune", 99, ["B"]),
              ligne("artiste", "Lune Rousse", 5)]
    assert noms(lignes, "lune") == ["Lune Rousse", "Sous la lune"]   # pas « Fortune »
    assert noms(lignes, "une") == []


def test_ordre_nom_qui_commence_puis_autre_mot_puis_artiste():
    lignes = [
        ligne("son", "Feu de camp", 1360, ["Kalo", "Mira Sol"]),   # trouvé par son artiste
        ligne("son", "La mira", 10, ["Zed"]),                     # « mira » : autre mot du nom
        ligne("artiste", "Mira Sol", 2250),                       # le nom commence par « mira »
        ligne("album", "Mirage", 5, ["Ciel"]),                    # commence aussi, moins écouté
    ]
    assert noms(lignes, "mira") == ["Mira Sol", "Mirage", "La mira", "Feu de camp"]


def test_featurings_un_son_trouve_par_chacun_de_ses_artistes():
    lignes = [ligne("son", "Feu de camp", 1360, ["Kalo", "Mira Sol"]),
              ligne("album", "Braises", 2140, ["Kalo", "Mira Sol"])]
    assert noms(lignes, "mira sol") == ["Feu de camp"]   # un album n'est pas trouvé par son artiste
    assert noms(lignes, "kalo") == ["Feu de camp"]


def test_huit_au_plus_moins_si_peu_rien_si_rien_et_sans_page_ni_mix():
    lignes = [ligne("son", f"Néon {i}", i, ["A"], rang=i) for i in range(12)]
    assert len(noms(lignes, "neon")) == 8
    assert noms(lignes, "neon")[0] == "Néon 11"   # le plus écouté d'abord
    assert noms(lignes, "xyz") == []
    autres = [ligne("mix", "Néon mix", 999), dict(ligne("son", "Néon perdu", 999, ["A"]), element_id=None)]
    assert noms(autres, "neon") == []


def test_texte_trop_court():
    assert suggestions.texte_cherche("a") == ""
    assert suggestions.texte_cherche(" !é ") == ""
    assert suggestions.texte_cherche("Né") == "ne"


# --- Lettres en rose --------------------------------------------------------------

def test_segments_ramenes_aux_lettres_d_origine():
    assert suggestions.segments("Beyoncé", "beyon") == [["Beyon", True], ["cé", False]]
    assert suggestions.segments("Sous la Lune", "lune") == [["Sous la ", False], ["Lune", True]]
    assert suggestions.segments("Ça va", "ca va") == [["Ça va", True]]
    assert suggestions.segments("AC/DC live", "ac dc") == [["AC/DC", True], [" live", False]]
    assert suggestions.segments("Feu de camp", "kalo") == [["Feu de camp", False]]


# --- Route --------------------------------------------------------------------------

def chercher(client, texte):
    return client.post("/stats/recherche", json={"texte": texte})


def test_route_sur_le_faux_export(site_importe):
    client = creer_client(SourceMemoire(site_importe))
    reponse = chercher(client, "kalo")
    assert reponse.status_code == 200 and reponse.headers["Cache-Control"] == "no-store"
    resultats = reponse.get_json()["resultats"]
    assert resultats[0]["type"] == "artiste" and resultats[0]["nom"] == [["Kalo", True]]
    assert resultats[0]["adresse"].startswith("/stats/artiste/")
    # Puis les sons de Kalo, featurings compris, les plus écoutés d'abord ; artiste en rose.
    sons = [(r["nom"][0][0], r["artistes"]) for r in resultats[1:]]
    assert sons[0] == ("Feu de camp", [["Kalo", True], [", Mira Sol", False]])
    assert all(r["type"] == "son" and r["etiquette"] == "Son" for r in resultats[1:])
    assert len(resultats) <= 8


def test_route_rien_et_texte_court(site_importe):
    client = creer_client(SourceMemoire(site_importe))
    assert chercher(client, "zzzz").get_json() == {"resultats": []}
    assert chercher(client, "k").get_json() == {"resultats": []}
    assert chercher(client, None).get_json() == {"resultats": []}


def test_route_post_seulement_et_connectes_seulement(site_importe):
    client = creer_client(SourceMemoire(site_importe))
    assert client.get("/stats/recherche?texte=kalo").status_code == 405   # jamais dans l'adresse
    anonyme = creer_client(SourceMemoire(site_importe), connecte=False)
    assert chercher(anonyme, "kalo").status_code in (302, 401)


def test_route_limitee(site_importe):
    client = creer_client(SourceMemoire(site_importe))
    limite = client.application.extensions["limiteurs"]["recherche"]
    limite.nombre = 2
    assert chercher(client, "kalo").status_code == 200
    assert chercher(client, "kalo").status_code == 200
    assert chercher(client, "kalo").status_code == 429


def test_champ_dans_le_header(site_importe):
    html = creer_client(SourceMemoire(site_importe)).get("/stats").get_data(as_text=True)
    assert 'placeholder="Un artiste, un son ?"' in html and "js/recherche.js" in html
    assert "<form" not in html.split('data-recherche')[1].split("</header>")[0]   # pas de GET avec le texte


def test_youtube_classique_jamais_propose():
    """Retours de Jules (14/12/2026) : « Vald parle de son album » n'est pas un artiste."""
    lignes = [
        dict(ligne("artiste", "Vald parle de son album", 1521), youtube_seul=True),
        dict(ligne("son", "VALD EXPLOSE TOUS LES RECORDS", 900, ["JOSS"]), youtube_seul=True),
        ligne("son", "Désaccordé", 50_000, ["Vald"]),
        ligne("son", "Rappel", 40_000, ["Vald", "Damso"]),
        ligne("artiste", "Vald", 1_800_155),
    ]
    assert noms(lignes, "vald") == ["Vald", "Désaccordé", "Rappel"]
    # Compte qui n'a importé que YouTube : rien d'autre, on les garde.
    seul_youtube = [dict(l, youtube_seul=True) for l in lignes]
    assert noms(seul_youtube, "vald")[0] == "Vald"
