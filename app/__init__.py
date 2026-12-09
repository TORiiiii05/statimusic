"""Fabrique du site Flask."""

import hashlib
from functools import lru_cache
from pathlib import Path

from flask import Flask, request, url_for

from app.config import Config

# Fenêtre isolée des images Deezer (static/deezer/cadre.html) : sandbox sans allow-same-origin,
# seuls son propre script et l'API Deezer peuvent tourner, intégrable par nos pages seulement.
CSP_CADRE_DEEZER = ("sandbox allow-scripts; default-src 'none'; "
                    "script-src 'unsafe-inline' https://api.deezer.com; frame-ancestors 'self'")


def create_app(reglages=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if reglages:
        app.config.update(reglages)

    if not app.config.get("SECRET_KEY") and not app.config.get("TESTING"):
        raise RuntimeError(
            "FLASK_SECRET_KEY manque : remplis-la dans le fichier .env (voir .env.example)."
        )

    dossier_static = Path(app.static_folder)

    @lru_cache(maxsize=None)
    def empreinte(fichier):
        contenu = (dossier_static / fichier).read_bytes()
        return hashlib.sha256(contenu).hexdigest()[:10]

    @app.context_processor
    def outils_gabarits():
        def static_v(fichier):
            """Adresse d'un fichier du site, qui change quand le fichier change."""
            return url_for("static", filename=fichier, v=empreinte(fichier))

        return {"static_v": static_v}

    @app.after_request
    def isoler_cadre_deezer(reponse):
        # La fenêtre Deezer (option B) est mise en quarantaine par le serveur lui-même, pas
        # seulement par notre page : même ouverte directement ou intégrée par un autre site,
        # le navigateur la sandboxe (sans accès aux cookies ni à la page de Statimusic),
        # et seules nos pages peuvent l'intégrer.
        if request.path.startswith("/static/deezer/"):
            reponse.headers["Content-Security-Policy"] = CSP_CADRE_DEEZER
            reponse.headers["X-Frame-Options"] = "SAMEORIGIN"
        return reponse

    if not app.config.get("TESTING"):
        from app.imports import ouvrier

        @app.before_request
        def demarrer_ouvrier():
            # En local (flask run), l'ouvrier des imports démarre à la première page ouverte.
            ouvrier.demarrer()

    from app.routes import pages

    app.register_blueprint(pages)

    if app.config.get("OUTILS_DEV"):
        # Outils de développement : sans OUTILS_DEV=1, leurs adresses n'existent pas.
        from app.dev import dev

        app.register_blueprint(dev)
    return app
