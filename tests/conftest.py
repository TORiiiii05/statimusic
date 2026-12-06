import pytest

from app import create_app


@pytest.fixture
def app():
    # Pas de vraie base ni de vraies clés dans les tests.
    return create_app({"TESTING": True, "SECRET_KEY": "cle-de-test"})


@pytest.fixture
def client(app):
    return app.test_client()
