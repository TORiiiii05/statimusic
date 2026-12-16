"""Fabrique du site Flask."""

import hashlib
import os
from functools import lru_cache
from pathlib import Path

from flask import Flask, request, url_for
from flask_wtf.csrf import CSRFProtect

from app.config import Config

# Fenêtre isolée des images Deezer (static/deezer/cadre.html) : sandbox sans allow-same-origin,
# seuls son propre script et l'API Deezer peuvent tourner, intégrable par nos pages seulement.
CSP_CADRE_DEEZER = ("sandbox allow-scripts; default-src 'none'; "
                    "script-src 'unsafe-inline' https://api.deezer.com; frame-ancestors 'self'")

# Sites d'où viennent les images (architecture_v2.md, « Sources du catalogue »).
SOURCES_IMAGES = ["https://coverartarchive.org", "https://archive.org", "https://*.archive.org", "https://i.scdn.co",
                  "https://*.dzcdn.net"]

csrf = CSRFProtect()


def politique_contenu(supabase_url: str | None) -> str:
    """Content-Security-Policy des pages : seuls nos propres scripts tournent.

    Styles : nos fichiers CSS, plus les attributs style (couleurs du nuancier, logo SVG),
    jamais de balise <style> venue d'ailleurs. Envoi des exports : vers Supabase seulement.
    """
    connexions = " ".join(filter(None, ["'self'", (supabase_url or "").rstrip("/")]))
    return "; ".join([
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "style-src-attr 'unsafe-inline'",
        f"img-src 'self' data: {' '.join(SOURCES_IMAGES)}",
        "font-src 'self'",
        f"connect-src {connexions}",
        "frame-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ])


def create_app(reglages=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if reglages:
        app.config.update(reglages)

    if not app.config.get("SECRET_KEY") and not app.config.get("TESTING"):
        raise RuntimeError(
            "FLASK_SECRET_KEY manque : remplis-la dans le fichier .env (voir .env.example)."
        )

    if os.environ.get("DYNO"):
        # Sur Heroku, le routeur est devant le site : l'adresse IP du visiteur et le https
        # arrivent dans des en-têtes, à croire seulement pour ce premier intermédiaire.
        from werkzeug.middleware.proxy_fix import ProxyFix

        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    csrf.init_app(app)

    from app.limites import creer_limiteurs

    app.extensions["limiteurs"] = creer_limiteurs()

    dossier_static = Path(app.static_folder)

    @lru_cache(maxsize=256)
    def empreinte(fichier, modifie_le):
        contenu = (dossier_static / fichier).read_bytes()
        return hashlib.sha256(contenu).hexdigest()[:10]

    @app.context_processor
    def outils_gabarits():
        def static_v(fichier):
            """Adresse d'un fichier du site, qui change quand le fichier change."""
            return url_for("static", filename=fichier, v=empreinte(fichier, (dossier_static / fichier).stat().st_mtime_ns))

        return {"static_v": static_v}

    from app.comptes.session import charger_utilisateur

    app.before_request(charger_utilisateur)

    csp_pages = politique_contenu(app.config.get("SUPABASE_URL"))

    @app.after_request
    def en_tetes_de_securite(reponse):
        reponse.headers.setdefault("X-Content-Type-Options", "nosniff")
        reponse.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if request.path.startswith("/static/deezer/"):
            # La fenêtre Deezer (option B) est mise en quarantaine par le serveur lui-même, pas
            # seulement par notre page : même ouverte directement ou intégrée par un autre site,
            # le navigateur la sandboxe (sans accès aux cookies ni à la page de Statimusic),
            # et seules nos pages peuvent l'intégrer.
            reponse.headers["Content-Security-Policy"] = CSP_CADRE_DEEZER
            reponse.headers["X-Frame-Options"] = "SAMEORIGIN"
        else:
            reponse.headers.setdefault("Content-Security-Policy", csp_pages)
            reponse.headers.setdefault("X-Frame-Options", "DENY")
        if request.is_secure:
            reponse.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        if request.endpoint != "static":
            # Pages propres à chaque compte : jamais gardées par un intermédiaire.
            reponse.headers.setdefault("Cache-Control", "private, no-store")
        return reponse

    if not app.config.get("TESTING"):
        from app.imports import ouvrier

        @app.before_request
        def demarrer_ouvrier():
            # En local (flask run), l'ouvrier des imports démarre à la première page ouverte.
            ouvrier.demarrer()

    from app.amis.routes import amis
    from app.comptes.parametres import parametres
    from app.comptes.routes import comptes
    from app.envoi import envoi
    from app.publiques import page_introuvable, publiques
    from app.routes import ami, lien_stats, pages, titre_stats

    # Gabarits des stats, partagés avec les pages d'un ami : liens et titres selon le compte regardé.
    app.jinja_env.globals.update(lien_stats=lien_stats, titre_stats=titre_stats)

    for blueprint in (pages, ami, amis, comptes, parametres, envoi, publiques):
        app.register_blueprint(blueprint)
    app.register_error_handler(404, page_introuvable)
    return app
