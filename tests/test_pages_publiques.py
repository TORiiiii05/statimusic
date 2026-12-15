"""Pages publiques et Traitement (lot 6)."""

import re

import pytest

from comptes_faux import connecter, creer_site

PUBLIQUES = ["/", "/comment-obtenir-mon-historique", "/comment-on-compte", "/mentions-legales", "/confidentialite"]


@pytest.fixture
def site():
    """Léa a un import terminé, Tom n'a rien."""
    app, simule, comptes, _ = creer_site()
    lea = comptes.creer("Lea", "lea@exemple.test")
    tom = comptes.creer("Tom", "tom@exemple.test")
    imp = simule.base.ajouter_import(lea, "deezer", f"{lea}/export.xlsx", "export.xlsx")
    simule.base.imports[imp["id"]]["statut"] = "termine"
    return app, simule, lea, tom, imp["id"]


def client_de(app, uid=None):
    client = app.test_client()
    if uid:
        connecter(client, uid)
    return client


def page(client, adresse, code=200):
    reponse = client.get(adresse)
    assert reponse.status_code == code, adresse
    return reponse.get_data(as_text=True)


@pytest.mark.parametrize("adresse", PUBLIQUES)
def test_pages_lisibles_sans_compte(site, adresse):
    html = page(client_de(site[0]), adresse)
    assert len(re.findall(r"<h1[ >]", html)) == 1
    assert 'class="pied' in html


@pytest.mark.parametrize("adresse", PUBLIQUES[1:])
def test_pages_lisibles_avec_un_compte(site, adresse):
    app, _, lea, tom, _ = site
    assert "avec-navigation" in page(client_de(app, lea), adresse)
    page(client_de(app, tom), adresse)


def test_accueil_envoie_un_compte_connecte_vers_ses_stats(site):
    reponse = client_de(site[0], site[2]).get("/")
    assert reponse.status_code == 302


def test_aucun_lien_mort_ni_compte_demo(site):
    app, _, _, tom, _ = site
    pages = [page(client_de(app), a) for a in PUBLIQUES + ["/inscription"]]
    pages += [page(client_de(app, tom), a) for a in ("/importer", "/parametres")]
    for html in pages:
        assert 'href="#"' not in html
        assert "sans attendre" not in html      # compte démo : lot 9
        assert "Rejoindre une partie" not in html   # jeux : lot 8


def test_pied_de_page_du_telephone_seulement_sur_l_accueil(site):
    client = client_de(site[0])
    assert "pied--telephone" in page(client, "/")
    assert "pied--telephone" not in page(client, "/comment-on-compte")


def test_regles_de_calcul(site):
    html = page(client_de(site[0]), "/comment-on-compte")
    assert html.count('class="regles__ligne"') == 8
    assert "10 secondes" in html and "30 secondes" not in html


def test_tutos_fin_adaptee_a_la_page(site):
    app, _, lea, tom, _ = site
    importer = page(client_de(app, tom), "/importer")
    assert 'dépose-le <span class="sur-tel">ci-dessus</span><span class="sur-ordi">à gauche</span>' in importer
    assert "ajoute-le dans Mes imports" in page(client_de(app, lea), "/comment-obtenir-mon-historique")
    html = page(client_de(app), "/comment-obtenir-mon-historique")
    assert "ci-dessus" not in html
    for contenu in (importer, html):
        assert contenu.count('<details class="tuto"') == 3
        assert contenu.count('<details class="tuto" open>') == 1


def test_traitement_ferme_sans_compte_ou_sans_import(site):
    app, _, _, tom, _ = site
    assert "connexion" in client_de(app).get("/importer/traitement").headers["Location"]
    assert client_de(app, tom).get("/importer/traitement").headers["Location"].endswith("/importer")


def test_traitement_ferme_pour_l_import_d_un_autre(site):
    app, _, _, tom, imp = site
    client = client_de(app, tom)
    with client.session_transaction() as session:
        session["envoi_imports"] = [imp]
    assert client.get("/importer/traitement").headers["Location"].endswith("/importer")


def test_traitement_affiche_l_avancement(site):
    app, _, lea, _, imp = site
    client = client_de(app, lea)
    with client.session_transaction() as session:
        session["envoi_imports"] = [imp]
    html = page(client, "/importer/traitement")
    assert 'class="dvd__logo"' in html and 'role="progressbar"' in html
    assert re.search(r'<section class="installation" hidden>', html)   # affichée selon le téléphone


def test_404(site):
    app, _, lea, tom, _ = site
    html = page(client_de(app), "/nulle-part", 404)
    assert "existe pas dans ton historique" in html and "Retour à l'accueil" in html
    avec = page(client_de(app, lea), "/nulle-part", 404)
    assert "Retour à mes stats" in avec and "barre-bas" in avec
    sans = page(client_de(app, tom), "/nulle-part", 404)   # rien d'importé : pas de menu
    assert "Retour à Importer" in sans and "Retour à mes stats" not in sans
    assert "barre-bas" not in sans and "data-recherche" not in sans


def test_404_quand_la_base_ne_repond_pas(site, monkeypatch):
    app, _, lea, _, _ = site

    def panne():
        raise ConnectionError

    monkeypatch.setattr("app.publiques._a_historique", panne)
    page(client_de(app, lea), "/nulle-part", 404)
