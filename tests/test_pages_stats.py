"""Page Stats générales et page d'envoi de développement.

Les résultats affichés viennent d'un vrai passage de l'import sur le faux export
(base et stockage simulés, aucune connexion à Supabase) : la page doit montrer
les valeurs de tests/donnees/deezer_test_attendu.md.
"""

import html as html_module
import re

import pytest

from comptes_faux import connecter, creer_site
from app.envoi import preparer_faux_export
from app.imports.traitement import traiter_suivants
from test_import_reprise import UTILISATEUR, Site

ESP = " "  # espace insécable des durées


class SourceMemoire:
    """Lit les résultats rangés par l'import dans la base simulée."""

    def __init__(self, site, images=None):
        self.site = site
        self.images_catalogue = images or {}

    def resume(self, utilisateur_id):
        return self.site.base.resumes.get(utilisateur_id)

    def podiums(self, utilisateur_id, rang_max):
        return [c for c in self.site.base.classements.get(utilisateur_id, []) if c["rang"] <= rang_max]

    def classement(self, utilisateur_id, categorie, rang_max):
        return sorted((c for c in self.podiums(utilisateur_id, rang_max) if c["categorie"] == categorie),
                      key=lambda c: c["rang"])

    def blocs(self, utilisateur_id, noms):
        blocs = self.site.base.blocs.get(utilisateur_id, {})
        return {nom: blocs[nom] for nom in noms if nom in blocs}

    def images(self, table, colonne, ids):
        return {i: self.images_catalogue[(table, i)] for i in ids if (table, i) in self.images_catalogue}

    def ligne_element(self, utilisateur_id, categorie, element_id):
        lignes = sorted((c for c in self.site.base.classements.get(utilisateur_id, [])
                         if c["categorie"] == categorie and c["element_id"] == element_id), key=lambda c: c["rang"])
        return lignes[0] if lignes else None

    def rechercher(self, utilisateur_id, texte, nombre):
        from app.stats import suggestions
        return suggestions.filtrer(self.site.base.classements.get(utilisateur_id, []), texte, nombre)

    def infos(self, table, ids, colonnes):
        lignes = {l["id"]: l for l in self.site.magasin.tables[table].values()}
        return {i: {"id": i, **{c: lignes[i].get(c) for c in colonnes}} for i in ids if i in lignes}


@pytest.fixture(scope="module")
def site_importe():
    """Le faux export importé comme sur le site : exceptions prises dans le catalogue."""
    site = Site()
    preparer_faux_export(site.magasin)
    site.envoyer()
    traiter_suivants(site.base, site.stockage, site.magasin, taille_morceau=10)
    return site


def creer_client(source, connecte=True, **reglages):
    """Client du site, connecté avec le compte de l'import simulé."""
    app, _, _, _ = creer_site(source.site, **reglages)
    app.extensions["source_stats"] = source
    client = app.test_client()
    if connecte:
        connecter(client, UTILISATEUR)
    return client


def texte_de(html):
    """Texte visible, sans balises ni blancs en trop."""
    return html_module.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)))


def podium(html, titre):
    bloc = re.search(rf"{titre}</h2>(.*?)</ol>", html, re.S).group(1)
    return [
        (rang, nom.strip(), duree)
        for rang, nom, duree in re.findall(
            r'marche__rang">(\d\d)</span>\s*<span class="marche__nom"[^>]*>([^<]*)</span>\s*'
            r'<span class="marche__duree">([^<]*)</span>', bloc)
    ]


def test_trois_chiffres_attendus(site_importe):
    html = creer_client(SourceMemoire(site_importe)).get("/stats").get_data(as_text=True)
    chiffres = re.findall(r'resume__legende">([^<]*)</dt>\s*<dd class="resume__chiffre">([^<]*)</dd>', html)
    assert chiffres == [("temps total", f"2{ESP}h{ESP}22"), ("par jour", f"40{ESP}s"), ("artistes", "5")]


def test_trois_podiums_attendus(site_importe):
    html = creer_client(SourceMemoire(site_importe)).get("/stats").get_data(as_text=True)
    assert podium(html, "Top artistes") == [
        ("01", "Lune Rousse", f"1{ESP}h{ESP}13"), ("02", "Kalo", f"42{ESP}min"), ("03", "Mira Sol", f"37{ESP}min"),
    ]
    # Sons et albums : l'artiste principal avant la durée (maquette des podiums).
    assert podium(html, "Top sons") == [
        ("01", "Néons", f"Lune Rousse – 43{ESP}min"), ("02", "Feu de camp", f"Kalo – 22{ESP}min"),
        ("03", "Marée", f"Lune Rousse – 20{ESP}min"),
    ]
    assert podium(html, "Top albums") == [
        ("01", "Ville Basse", f"Lune Rousse – 48{ESP}min"), ("02", "Braises", f"Kalo – 35{ESP}min"),
        ("03", "Le Salon", f"Ciel, Mon Mari – 18{ESP}min"),
    ]


def test_rappel_des_filtres_et_page_en_francais(site_importe):
    reponse = creer_client(SourceMemoire(site_importe)).get("/stats")
    assert reponse.status_code == 200
    html = reponse.get_data(as_text=True)
    assert "Tout l'historique – en heures" in texte_de(html)
    assert "·" not in texte_de(html)


def test_images_du_catalogue_sinon_emplacement_gris(site_importe):
    classements = site_importe.base.classements[UTILISATEUR]
    neons = next(c["element_id"] for c in classements if c["categorie"] == "son" and c["rang"] == 1)
    lune_rousse = next(c["element_id"] for c in classements if c["categorie"] == "artiste" and c["rang"] == 1)
    adresse = "https://images.exemple.test/neons.jpg"
    # Une photo d'artiste dans le catalogue n'est jamais lue : elle n'y a pas sa place.
    source = SourceMemoire(site_importe, images={("sons", neons): adresse,
                                                 ("artistes", lune_rousse): "https://images.exemple.test/x.jpg"})
    html = creer_client(source).get("/stats").get_data(as_text=True)
    assert html.count("<img class=\"marche__image") == 1
    assert f'src="{adresse}"' in html
    assert 'referrerpolicy="no-referrer"' in html
    assert html.count("marche__image--vide") == 8
    assert "marche__image--ronde" in html and "marche__image--carree" in html


def test_emplacements_gris_demandes_par_le_navigateur(site_importe):
    html = creer_client(SourceMemoire(site_importe), IMAGES_DEEZER=True).get("/stats").get_data(as_text=True)
    elements = re.findall(r'data-image="(\w+):\d+"', html)
    # 9 marches de podium, 5 photos de la course, 1 artiste le plus skippé (Kalo).
    assert sorted(set(elements)) == ["album", "artiste", "son"] and len(elements) == 15
    assert "js/images.js" in html and "data-cadre-deezer=" in html
    sans_deezer = creer_client(SourceMemoire(site_importe), IMAGES_DEEZER=False).get("/stats").get_data(as_text=True)
    assert "data-cadre-deezer=" not in sans_deezer


def test_etat_vide_sans_ecoute():
    vide = Site()
    vide.base.creer_import("chemin.xlsx")   # un import, mais aucune écoute dans les résultats
    html = creer_client(SourceMemoire(vide)).get("/stats").get_data(as_text=True)
    assert "Ay caramba" in html
    assert "Pas assez de données sur la période." in html
    assert "resume__chiffre" not in html


def test_stats_reservees_aux_connectes(site_importe):
    reponse = creer_client(SourceMemoire(site_importe), connecte=False).get("/stats")
    assert reponse.status_code == 302 and reponse.headers["Location"] == "/connexion"


def test_compte_sans_import_envoye_sur_importer():
    reponse = creer_client(SourceMemoire(Site())).get("/stats")
    assert reponse.status_code == 302 and reponse.headers["Location"] == "/importer"


def test_page_stats_sans_outils_de_dev(site_importe):
    html = creer_client(SourceMemoire(site_importe)).get("/stats").get_data(as_text=True)
    assert "Outils de dev" not in html
    assert "/dev/import" not in html


# --- Lot 5a : graphiques, tops, skips, récaps ------------------------------------

def page(site, adresse, **reglages):
    return creer_client(SourceMemoire(site), **reglages).get(adresse)


def test_graphiques_de_la_page_stats(site_importe):
    html = page(site_importe, "/stats").get_data(as_text=True)
    texte = texte_de(html)
    for titre in ("Écoute au fil du temps", "Course des artistes", "Temps d'écoute par plateforme", "Horloge des écoutes",
                  "Artistes les plus skippés", "Récap"):
        assert titre in texte, titre
    # Horloge : 24 parts, l'heure la plus écoutée au centre (minuit, 920 s).
    assert html.count('class="horloge__part"') == 24
    assert re.search(rf'horloge__valeur"[^>]*>0{ESP}h<', html)
    # 20 h : 825 s sur 8 539 s.
    assert f'data-part="9,7{ESP}%" data-tranche="20{ESP}h – 21{ESP}h"' in html
    # Une seule plateforme dans le faux export.
    assert "Plateformes : Deezer" in texte
    # La ligne des plateformes du récap ouvre Paramètres > Filtres, avec retour vers Stats (lot 5d).
    assert '<a class="recap-plateformes" href="/parametres/filtres?retour=/stats"' in html
    # Pas de YouTube : pas de bloc des mix. Aucun son lancé 10 fois et skippé : pas de bloc.
    assert "Mix les plus écoutés" not in texte and "Sons les plus skippés" not in texte
    assert "·" not in texte


def test_barres_mennent_aux_recaps(site_importe):
    html = page(site_importe, "/stats").get_data(as_text=True)
    assert 'href="/stats/recap/2025"' in html
    for mois in ("2025-06", "2025-07", "2025-08", "2025-09", "2025-10"):   # 5 derniers mois
        assert f'href="/stats/recap/{mois}"' in html
    assert 'graphique__barre--avant' not in html   # toutes les barres en bleu (décidé le 13/12/2026)


def test_skips_en_apercu(site_importe):
    html = page(site_importe, "/stats").get_data(as_text=True)
    noms = re.findall(r'grille-skips__nom" title="[^"]*">([^<]*)</span>\s*<span class="grille-skips__taux">([^<]*)<', html)
    assert noms == [("Kalo", f"6{ESP}%")]   # 1 skip sur 17 lancements


def lignes_de_liste(html):
    return [(rang, nom, droite.strip()) for rang, nom, droite in re.findall(
        r'liste__rang[^"]*">(\d+)</span>.*?liste__nom">([^<]*)</span>.*?class="liste__(?:duree|valeur)[^"]*">([^<]*)<',
        html, re.S)]


def test_top_complet(site_importe):
    reponse = page(site_importe, "/stats/top/sons")
    assert reponse.status_code == 200
    html = reponse.get_data(as_text=True)
    assert lignes_de_liste(html)[:3] == [("1", "Néons", f"43{ESP}min"), ("2", "Feu de camp", f"22{ESP}min"),
                                         ("3", "Marée", f"20{ESP}min")]
    assert len(lignes_de_liste(html)) == 8
    assert 'aria-current="page">Sons<' in html
    assert len(lignes_de_liste(page(site_importe, "/stats/top/albums").get_data(as_text=True))) == 8
    assert page(site_importe, "/stats/top/inconnu").status_code == 404


def test_les_plus_skippes(site_importe):
    html = page(site_importe, "/stats/skips/artistes").get_data(as_text=True)
    assert lignes_de_liste(html) == [("1", "Kalo", f"6{ESP}%")]
    assert "17 lancements" in html
    assert "moins de 10 s" in texte_de(html)
    assert "Rien à classer" in page(site_importe, "/stats/skips/sons").get_data(as_text=True)


def test_recap_d_un_mois(site_importe):
    reponse = page(site_importe, "/stats/recap/2025-05")
    assert reponse.status_code == 200
    html = reponse.get_data(as_text=True)
    texte = texte_de(html)
    assert "Ton récap" in texte and "Mai" in texte and "2025" in texte
    chiffres = re.findall(r'resume__legende">([^<]*)</dt>\s*<dd class="resume__chiffre">([^<]*)</dd>', html)
    assert chiffres == [("temps total", f"19{ESP}min"), ("par jour", f"1{ESP}min"), ("artistes", "4")]
    assert podium(html, "Top artistes")[0] == ("01", "Lune Rousse", f"16{ESP}min")
    assert 'href="/stats/recap/2025-05/top/sons"' in html


def test_top_50_d_un_recap(site_importe):
    html = page(site_importe, "/stats/recap/2025/top/artistes").get_data(as_text=True)
    assert [nom for _, nom, _ in lignes_de_liste(html)] == ["Lune Rousse", "Kalo", "Mira Sol", "Ciel, Mon Mari",
                                                            "DJ Opale"]


def test_recap_inconnu_ou_adresse_fausse(site_importe):
    assert page(site_importe, "/stats/recap/2019").status_code == 404
    assert page(site_importe, "/stats/recap/2025-13").status_code == 404
    assert page(site_importe, "/stats/recap/abc").status_code == 404


def test_navigation_des_pages_connectees(site_importe):
    html = page(site_importe, "/stats").get_data(as_text=True)
    assert 'class="barre-bas"' in html and 'class="menu-haut"' in html
    assert 'aria-label="Stats" aria-current="page"' in html
    assert "js/entete.js" in html
    posters = page(site_importe, "/posters").get_data(as_text=True)
    assert "Les posters arrivent" in posters and 'aria-label="Posters" aria-current="page"' in posters


@pytest.mark.parametrize("adresse", ["/stats/top/sons", "/stats/mix", "/stats/skips", "/stats/recap/2025",
                                     "/stats/recap/2025/top/sons", "/posters"])
def test_pages_reservees_aux_connectes(site_importe, adresse):
    reponse = creer_client(SourceMemoire(site_importe), connecte=False).get(adresse)
    assert reponse.status_code == 302 and reponse.headers["Location"] == "/connexion"