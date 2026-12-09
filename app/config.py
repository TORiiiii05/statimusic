"""Réglages du site, lus dans les variables d'environnement (fichier .env en local)."""

import os

from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.environ.get("FLASK_SECRET_KEY")

    SUPABASE_URL = os.environ.get("SUPABASE_URL")
    SUPABASE_PUBLISHABLE_KEY = os.environ.get("SUPABASE_PUBLISHABLE_KEY")
    SUPABASE_SECRET_KEY = os.environ.get("SUPABASE_SECRET_KEY")

    # Développement seulement (lot 2) : utilisateur affiché et outils de test.
    UTILISATEUR_TEST_ID = os.environ.get("UTILISATEUR_TEST_ID")
    OUTILS_DEV = os.environ.get("OUTILS_DEV") == "1"

    # Fichiers du site gardés un an par le navigateur : leur adresse change
    # à chaque modification (voir app/__init__.py), donc pas de version périmée.
    SEND_FILE_MAX_AGE_DEFAULT = 60 * 60 * 24 * 365
