import re
from pathlib import Path

import pytest

from app import create_app

RACINE = Path(__file__).resolve().parent.parent
STATIC = RACINE / "app" / "static"


def test_page_provisoire_repond(client):
    reponse = client.get("/")
    assert reponse.status_code == 200
    html = reponse.get_data(as_text=True)
    assert '<html lang="fr">' in html
    assert "STATIMUSIC" in html.upper()


def test_page_charge_les_feuilles_de_style_avec_empreinte(client):
    html = client.get("/").get_data(as_text=True)
    for feuille in ("css/variables.css", "css/base.css"):
        assert re.search(rf'/static/{re.escape(feuille)}\?v=[0-9a-f]{{10}}"', html)


def test_fichiers_du_site_servis(client):
    for fichier in (
        "css/variables.css",
        "css/base.css",
        "js/logo.js",
        "fonts/anton-400.woff2",
        "fonts/archivo-400.woff2",
        "fonts/archivo-600.woff2",
        "fonts/archivo-800.woff2",
    ):
        reponse = client.get(f"/static/{fichier}")
        assert reponse.status_code == 200, fichier
        reponse.close()


def test_polices_hebergees_sur_le_site_et_pas_chez_google(client):
    html = client.get("/").get_data(as_text=True)
    css = (STATIC / "css" / "base.css").read_text(encoding="utf-8")
    for texte in (html, css):
        assert "fonts.googleapis.com" not in texte
        assert "fonts.gstatic.com" not in texte
    assert css.count("font-display: swap") == 4


def test_variables_css_identiques_a_design_v2():
    design = (RACINE / "docs" / "design_v2.md").read_text(encoding="utf-8")
    bloc = re.search(r"## Variables CSS\s+```css\n(.*?)```", design, re.S).group(1)
    attendues = dict(re.findall(r"(--[\w-]+):\s*([^;]+);", bloc))
    css = (STATIC / "css" / "variables.css").read_text(encoding="utf-8")
    trouvees = dict(re.findall(r"(--[\w-]+):\s*([^;]+);", css))
    assert len(attendues) == 42
    assert trouvees == attendues


def test_couleurs_principales():
    css = (STATIC / "css" / "variables.css").read_text(encoding="utf-8")
    assert "--fond: #121212;" in css
    assert "--texte: #F2EEE6;" in css
    assert "--rose: #FF4F8B;" in css
    assert "--bleu: #2F5BEA;" in css


def test_les_tests_n_utilisent_pas_le_vrai_env():
    from app.config import Config

    assert not Config.SUPABASE_URL
    assert not Config.SUPABASE_SECRET_KEY


def test_cle_secrete_obligatoire_hors_tests(monkeypatch):
    from app.config import Config

    monkeypatch.setattr(Config, "SECRET_KEY", None)
    with pytest.raises(RuntimeError, match="FLASK_SECRET_KEY"):
        create_app()

