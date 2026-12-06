"""Point d'entrée du site, pour `flask --app wsgi run` en local et gunicorn sur Heroku."""

from app import create_app

app = create_app()
