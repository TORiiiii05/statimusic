"""Pages détail artiste, album et son, et liens vers elles (lot 5c).

Le texte visible (texte_de) a des espaces simples à la place des insécables.

Faux export Deezer importé comme sur le site (base, stockage et catalogue simulés) ;
valeurs de tests/donnees/deezer_test_attendu.md, section « Lot 5c »."""

import re

import pytest

from app.stats import details, filtres
from app.stats.filtres import Filtres
from test_details import CacheFiches
from test_import_reprise import UTILISATEUR
from test_pages_stats import ESP, SourceMemoire, creer_client, lignes_de_liste, site_importe, texte_de  # noqa: F401


def ident(site, table, cle):
    return site.magasin.tables[table][cle]["id"]


@pytest.fixture
def client(site_importe):
    """Client connecté, vue par défaut ; cache des fiches à la demande simulé."""
    def creer(choix=None):
        site_importe.base.utilisateurs[UTILISATEUR]["filtres"] = choix.en_json() if choix else None
        c = creer_client(SourceMemoire(site_importe))
        c.application.extensions["cache_fiches"] = CacheFiches(site_importe)
        return c

    yield creer
    site_importe.base.utilisateurs[UTILISATEUR]["filtres"] = None
    blocs = site_importe.base.blocs[UTILISATEUR]
    for bloc in [b for b in blocs if b.startswith(details.PREFIXE_DEMANDE)]:
        del blocs[bloc]


def test_page_artiste(client, site_importe):
    lune = ident(site_importe, "artistes", "lune rousse")
    reponse = client().get(f"/stats/artiste/{lune}")
    assert reponse.status_code == 200
    html = reponse.get_data(as_text=True)
    texte = texte_de(html)
    assert "Lune Rousse" in texte and "#1 de tes artistes – 1 h 13" in texte
    assert "Découvert le 29/03/2025 avec Néons" in texte and "Depuis le début de ton historique." in texte
    assert "au fil du temps" not in texte and "À la même période" in texte   # courbe retirée (14/12/2026)
    assert "Tout l'historique" in texte   # pastille de période
    assert lignes_de_liste(html)[:3] == [("1", "Néons", f"43{ESP}min"), ("2", "Marée", f"20{ESP}min"),
                                         ("3", "Néons (Live)", f"10{ESP}min")]
    assert "Discographie" in texte
    disco = texte[texte.index("Discographie"):texte.index("À la même période")]
    assert "Ville Basse" in disco and "Néons - Single" not in disco   # sans les singles
    # Seul graphique dans le temps : affiché même avec une seule plateforme.
    assert "Temps d'écoute par plateforme" in texte
    assert "·" not in texte
    # Le premier son et les titres mènent à leur page.
    neons = next(c["element_id"] for c in site_importe.base.classements[UTILISATEUR]
                 if c["categorie"] == "son" and c["rang"] == 1)
    assert f'href="/stats/son/{neons}"' in html
    assert f'/stats/artiste/{lune}/top/sons' in html


def test_page_album(client, site_importe):
    ville_basse = ident(site_importe, "albums", "ville basse|lune rousse")
    texte = texte_de(client().get(f"/stats/album/{ville_basse}").get_data(as_text=True))
    assert "#1 de tes albums – #1 des albums de Lune Rousse – 48 min" in texte
    assert "Tes plus écoutés" in texte and "Ordre de l'album" not in texte   # plan B (13/12/2026)


def test_page_son_et_photo_des_artistes_prechargee(client, site_importe):
    feu = next(c["element_id"] for c in site_importe.base.classements[UTILISATEUR]
               if c["categorie"] == "son" and c["nom"] == "Feu de camp")
    html = client().get(f"/stats/son/{feu}").get_data(as_text=True)
    texte = texte_de(html)
    # Chiffre au-dessus du libellé (dans la page : libellé puis chiffre, affichés à l'envers).
    assert re.search(r'cartes__legende">d(?:\'|&#39;)écoute</dt><dd class="cartes__chiffre">22.min<', html)
    assert re.search(r'cartes__legende">écoutes</dt><dd class="cartes__chiffre">7<', html)
    assert "#2 de tes sons – #1 des sons de Kalo" in texte
    kalo, mira = ident(site_importe, "artistes", "kalo"), ident(site_importe, "artistes", "mira sol")
    assert f'href="/stats/artiste/{kalo}"' in html and f'href="/stats/album/' in html
    # Photos de Kalo et Mira Sol demandées dès cette page (déjà là sur la leur).
    assert f'data-image="artiste:{kalo}" data-precharger' in html
    assert f'data-image="artiste:{mira}" data-precharger' in html


def test_element_absent_de_l_historique(client):
    assert client().get("/stats/artiste/999999").status_code == 404
    assert client().get("/stats/mix/1").status_code == 404


def test_liens_depuis_la_page_stats(client, site_importe):
    html = client().get("/stats").get_data(as_text=True)
    lune = ident(site_importe, "artistes", "lune rousse")
    assert f'<a class="marche__lien cliquable" href="/stats/artiste/{lune}">' in html
    html = client().get("/stats/top/albums").get_data(as_text=True)
    assert html.count('class="liste__ligne cliquable" href="/stats/album/') == 8


def test_page_avec_un_filtre_calculee_a_la_demande(client, site_importe):
    kalo = ident(site_importe, "artistes", "kalo")
    c = client(Filtres("dates", *map(__import__("datetime").date.fromisoformat, ("2025-05-01", "2025-05-31"))))
    html = c.get(f"/stats/artiste/{kalo}").get_data(as_text=True)
    assert "On recompte tout ça" in html and f'data-attente="/stats/artiste/{kalo}/etat"' in html
    filtres.CALCULS.attendre()
    assert c.get(f"/stats/artiste/{kalo}/etat").get_json() == {"etat": "pret"}
    texte = texte_de(c.get(f"/stats/artiste/{kalo}").get_data(as_text=True))
    assert "Du 01/05/2025 au 31/05/2025" in texte
    assert "#3 de tes artistes – 3 min" in texte   # 200 s en mai (le remix)
    assert "Pas encore assez d'écoutes" in texte          # un seul jour d'écoute en mai


def test_rien_sur_la_periode(client, site_importe):
    ciel = ident(site_importe, "artistes", "ciel mon mari")
    c = client(Filtres("dates", *map(__import__("datetime").date.fromisoformat, ("2025-05-01", "2025-05-31"))))
    c.get(f"/stats/artiste/{ciel}")
    filtres.CALCULS.attendre()
    texte = texte_de(c.get(f"/stats/artiste/{ciel}").get_data(as_text=True))
    assert "Rien de Ciel, Mon Mari sur cette période" in texte


def test_tout_voir_d_un_artiste(client, site_importe):
    kalo = ident(site_importe, "artistes", "kalo")
    c = client()
    c.get(f"/stats/artiste/{kalo}/top/sons")
    filtres.CALCULS.attendre()
    html = c.get(f"/stats/artiste/{kalo}/top/sons").get_data(as_text=True)
    assert [l[1] for l in lignes_de_liste(html)] == ["Feu de camp", "Escale", "Feu de camp - Remix"]
    assert "Top Kalo" in texte_de(html)
    html = c.get(f"/stats/artiste/{kalo}/top/albums").get_data(as_text=True)
    assert [l[1] for l in lignes_de_liste(html)] == ["Braises", "Feu de camp (Remixes)"]


def test_retour_apres_les_filtres(client, site_importe):
    """La pastille mène aux filtres ; « Appliquer » et la flèche ramènent à la page détail."""
    lune = ident(site_importe, "artistes", "lune rousse")
    c = client()
    html = c.get(f"/stats/artiste/{lune}").get_data(as_text=True)
    assert f'href="/parametres/filtres?retour=/stats/artiste/{lune}"' in html
    html = c.get(f"/parametres/filtres?retour=/stats/artiste/{lune}").get_data(as_text=True)
    assert f'href="/stats/artiste/{lune}"' in html and f'name="retour" value="/stats/artiste/{lune}"' in html
    reponse = c.post("/parametres/filtres", data={"periode": "tout", "unite": "temps", "plateformes": "deezer",
                                                  "retour": f"/stats/artiste/{lune}"})
    assert reponse.status_code == 302 and reponse.headers["Location"] == f"/stats/artiste/{lune}"
    # Jamais vers un autre site, ni une autre partie du site.
    for piege in ("https://exemple.test/stats", "//exemple.test", "/parametres/compte", "/stats/../comptes"):
        reponse = c.post("/parametres/filtres", data={"periode": "tout", "unite": "temps",
                                                      "plateformes": "deezer", "retour": piege})
        assert reponse.headers["Location"] == "/stats", piege

