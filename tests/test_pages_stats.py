"""Page Stats générales et page d'envoi de développement.

Les résultats affichés viennent d'un vrai passage de l'import sur le faux export
(base et stockage simulés, aucune connexion à Supabase) : la page doit montrer
les valeurs de tests/donnees/deezer_test_attendu.md.
"""

import re

import pytest

from app import create_app
from app.dev import preparer_faux_export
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

    def images(self, table, colonne, ids):
        return {i: self.images_catalogue[(table, i)] for i in ids if (table, i) in self.images_catalogue}


@pytest.fixture(scope="module")
def site_importe():
    """Le faux export importé comme sur le site : exceptions prises dans le catalogue."""
    site = Site()
    preparer_faux_export(site.magasin)
    site.envoyer()
    traiter_suivants(site.base, site.stockage, site.magasin, taille_morceau=10)
    return site


def creer_client(source, **reglages):
    app = create_app({"TESTING": True, "SECRET_KEY": "cle-de-test", "UTILISATEUR_TEST_ID": UTILISATEUR,
                      **reglages})
    app.extensions["source_stats"] = source
    return app.test_client()


def texte_de(html):
    """Texte visible, sans balises ni blancs en trop."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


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
    assert podium(html, "Top sons") == [
        ("01", "Néons", f"43{ESP}min"), ("02", "Feu de camp", f"22{ESP}min"), ("03", "Marée", f"20{ESP}min"),
    ]
    assert podium(html, "Top albums") == [
        ("01", "Ville Basse", f"48{ESP}min"), ("02", "Braises", f"35{ESP}min"),
        ("03", "Le Salon", f"18{ESP}min"),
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
    assert sorted(set(elements)) == ["album", "artiste", "son"] and len(elements) == 9
    assert "js/images.js" in html and "data-cadre-deezer=" in html
    sans_deezer = creer_client(SourceMemoire(site_importe), IMAGES_DEEZER=False).get("/stats").get_data(as_text=True)
    assert "data-cadre-deezer=" not in sans_deezer


def test_etat_vide_sans_ecoute():
    vide = Site()
    html = creer_client(SourceMemoire(vide)).get("/stats").get_data(as_text=True)
    assert "Ay caramba" in html
    assert "Pas assez de données sur la période." in html
    assert "resume__chiffre" not in html


def test_etat_vide_sans_utilisateur_de_test(site_importe):
    html = creer_client(SourceMemoire(site_importe), UTILISATEUR_TEST_ID=None).get("/stats").get_data(as_text=True)
    assert "Ay caramba" in html


def test_page_stats_sans_outils_de_dev(site_importe):
    html = creer_client(SourceMemoire(site_importe)).get("/stats").get_data(as_text=True)
    assert "Outils de dev" not in html
    assert "/dev/import" not in html


# Page d'envoi de développement -------------------------------------------------

def test_dev_import_introuvable_sans_outils_dev(client):
    for adresse in ("/dev/import", "/dev/import/suivi"):
        assert client.get(adresse).status_code == 404, adresse
    for adresse in ("/dev/import/autorisation", "/dev/import/lancer"):
        assert client.post(adresse, json={}).status_code == 404, adresse


class FausseTable:
    def __init__(self, client, nom):
        self.client, self.nom = client, nom

    def insert(self, ligne):
        self.client.ajouts.append((self.nom, ligne))
        self.resultat = [{"id": "import-dev", **ligne}]
        return self

    def upsert(self, lignes, **_reglages):
        self.client.ajouts.extend((self.nom, ligne) for ligne in lignes)
        self.resultat = []
        return self

    def execute(self):
        return type("Reponse", (), {"data": self.resultat})()


class FauxSupabase:
    """Juste ce que la page d'envoi utilise : autorisation d'envoi et création de l'import."""

    def __init__(self):
        self.ajouts = []
        self.autorisations = []
        self.storage = self

    def from_(self, espace):
        self.espace = espace
        return self

    def create_signed_upload_url(self, chemin):
        self.autorisations.append((self.espace, chemin))
        return {"signed_url": f"https://stockage.exemple.test/{chemin}?token=jeton"}

    def table(self, nom):
        return FausseTable(self, nom)


@pytest.fixture
def client_dev(monkeypatch):
    from app.imports import ouvrier

    monkeypatch.setattr(ouvrier, "signaler", lambda: None)
    app = create_app({"TESTING": True, "SECRET_KEY": "cle-de-test", "OUTILS_DEV": True,
                      "UTILISATEUR_TEST_ID": UTILISATEUR})
    faux = FauxSupabase()
    app.extensions["supabase_dev"] = faux
    return app.test_client(), faux


def test_dev_import_page_avec_outils_dev(client_dev):
    client, _ = client_dev
    reponse = client.get("/dev/import")
    assert reponse.status_code == 200
    assert "Lancer l'import" in reponse.get_data(as_text=True)


def test_autorisation_pour_un_seul_fichier_au_nom_impossible_a_deviner(client_dev):
    client, faux = client_dev
    premiere = client.post("/dev/import/autorisation", json={}).get_json()
    seconde = client.post("/dev/import/autorisation", json={}).get_json()
    (espace1, chemin1), (espace2, chemin2) = faux.autorisations
    assert espace1 == espace2 == "exports"
    assert re.fullmatch(r"[0-9a-f-]{36}\.xlsx", chemin1) and chemin1 != chemin2
    assert UTILISATEUR not in chemin1          # rien de personnel dans l'adresse d'envoi
    assert premiere["adresse"].endswith(f"{chemin1}?token=jeton")
    assert set(premiere) == {"adresse"} and seconde["adresse"] != premiere["adresse"]


def test_lancer_cree_l_import_du_dernier_fichier_autorise(client_dev):
    client, faux = client_dev
    client.post("/dev/import/autorisation", json={})
    chemin = faux.autorisations[-1][1]
    assert client.post("/dev/import/lancer", json={"faux_export": True}).status_code == 200
    imports = [ligne for table, ligne in faux.ajouts if table == "imports"]
    assert imports == [{"utilisateur_id": UTILISATEUR, "plateforme": "deezer", "chemin_export": chemin}]
    artistes = [ligne["nom"] for table, ligne in faux.ajouts if table == "artistes"]
    assert artistes == ["Ciel, Mon Mari"]
    # Une autorisation ne sert qu'une fois.
    assert client.post("/dev/import/lancer", json={}).status_code == 400


def test_requetes_d_envoi_en_json_seulement(client_dev):
    client, _ = client_dev
    assert client.post("/dev/import/autorisation", data={"x": "1"}).status_code == 415
    assert client.post("/dev/import/lancer", data={"x": "1"}).status_code == 415


def test_lancer_avec_un_contenu_mal_forme_repond_400(client_dev):
    client, faux = client_dev
    client.post("/dev/import/autorisation", json={})
    for contenu in ("{pas du json", "[1, 2]", "null"):
        reponse = client.post("/dev/import/lancer", data=contenu, content_type="application/json")
        assert reponse.status_code == 400, contenu
    assert [t for t, _ in faux.ajouts] == []   # aucun import créé


def test_suivi_sans_import_lance(client_dev):
    client, _ = client_dev
    assert client.get("/dev/import/suivi").status_code == 404
