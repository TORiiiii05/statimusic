import os

# Avant tout import du site : on vide les clés pour que les tests n'utilisent
# jamais le vrai .env (ni la vraie base). Une variable déjà définie, même vide,
# n'est pas remplacée par celles de .env.
for nom in ("FLASK_SECRET_KEY", "SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "SUPABASE_SECRET_KEY",
            "UTILISATEUR_TEST_ID", "OUTILS_DEV", "YOUTUBE_API_KEY"):
    os.environ[nom] = ""

import pytest  # noqa: E402

from app import create_app  # noqa: E402


@pytest.fixture
def app():
    return create_app({"TESTING": True, "SECRET_KEY": "cle-de-test"})


@pytest.fixture
def client(app):
    return app.test_client()
