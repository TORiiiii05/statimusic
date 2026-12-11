"""Réglages du site, lus dans les variables d'environnement (fichier .env en local)."""

import os
from datetime import timedelta

from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.environ.get("FLASK_SECRET_KEY")

    SUPABASE_URL = os.environ.get("SUPABASE_URL")
    SUPABASE_PUBLISHABLE_KEY = os.environ.get("SUPABASE_PUBLISHABLE_KEY")
    SUPABASE_SECRET_KEY = os.environ.get("SUPABASE_SECRET_KEY")

    # Images (lot 2b) : Spotify (clés côté serveur seulement) et Deezer (appelé par le
    # navigateur). Chacun se coupe avec 0 ; le site affiche alors un emplacement gris.
    SPOTIFY_CLIENT_ID = os.environ.get("SPOTIFY_CLIENT_ID")
    SPOTIFY_CLIENT_SECRET = os.environ.get("SPOTIFY_CLIENT_SECRET")
    IMAGES_SPOTIFY = os.environ.get("IMAGES_SPOTIFY", "1") != "0"
    IMAGES_DEEZER = os.environ.get("IMAGES_DEEZER", "1") != "0"

    # YouTube (lot 4b) : clé de l'API YouTube Data, côté serveur seulement. Vide : les
    # imports YouTube trient les vidéos sans l'API (YouTube Music, chaînes « Topic », catalogue).
    YOUTUBE_API_KEY = os.environ.get("YOUTUBE_API_KEY")

    # Cookie de session (lot 3) : envoyé seulement en https (les navigateurs l'acceptent
    # aussi sur http://localhost et http://127.0.0.1), illisible par le JavaScript de la page,
    # pas envoyé par les formulaires d'autres sites. Connexion gardée 30 jours.
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(days=30)
    # Jeton anti-formulaire forgé : valable tant que la session dure (pas d'expiration
    # au bout d'une heure sur une page restée ouverte).
    WTF_CSRF_TIME_LIMIT = None

    # Développement seulement : scripts de mesure (UTILISATEUR_TEST_ID) et outils de test.
    UTILISATEUR_TEST_ID = os.environ.get("UTILISATEUR_TEST_ID")
    OUTILS_DEV = os.environ.get("OUTILS_DEV") == "1"

    # Fichiers du site gardés un an par le navigateur : leur adresse change
    # à chaque modification (voir app/__init__.py), donc pas de version périmée.
    SEND_FILE_MAX_AGE_DEFAULT = 60 * 60 * 24 * 365
