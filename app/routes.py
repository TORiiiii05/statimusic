"""Pages du site."""

import time

from flask import Blueprint, current_app, jsonify, render_template, request

from app.images import recherche
from app.stats import lecture

pages = Blueprint("pages", __name__)

# Palette des graphiques (design_v2.md), affichée sur la page provisoire.
PALETTE = [f"--g{i}" for i in range(1, 13)]


@pages.route("/")
def accueil():
    return render_template("provisoire.html", palette=PALETTE)


def source_stats() -> lecture.SourceStats:
    """Supabase sur le site ; les tests posent une source simulée dans app.extensions."""
    source = current_app.extensions.get("source_stats")
    if source is None:
        from app.supabase_client import client_serveur

        source = lecture.SourceSupabase(client_serveur())
    return source


def source_images():
    source = current_app.extensions.get("source_images")
    if source is None:
        from app.images.supabase import SourceImagesSupabase
        from app.supabase_client import client_serveur

        source = SourceImagesSupabase(client_serveur())
    return source


def client_spotify():
    """Un seul client par serveur : il garde son jeton d'accès. None si Spotify est coupé."""
    if not current_app.config.get("IMAGES_SPOTIFY"):
        return None
    if "spotify" not in current_app.extensions:
        from app.images.spotify import ClientSpotify

        cid, secret = current_app.config.get("SPOTIFY_CLIENT_ID"), current_app.config.get("SPOTIFY_CLIENT_SECRET")
        current_app.extensions["spotify"] = ClientSpotify(cid, secret) if cid and secret else None
    return current_app.extensions["spotify"]


@pages.route("/images")
def images():
    """Images des éléments affichés, demandées par le navigateur après l'affichage.

    Seulement des identifiants du catalogue commun dans l'adresse (rien de personnel).
    Au lot 3 : réservé aux utilisateurs connectés, comme les pages de stats.
    """
    elements = recherche.lire_elements(request.args.get("e", ""))
    reponses = recherche.chercher(elements, source_images(), client_spotify(),
                                  deezer=bool(current_app.config.get("IMAGES_DEEZER")))
    reponse = jsonify(reponses)
    # Gardée une heure par le navigateur seulement si rien ne manque : une image pas encore
    # trouvée (Spotify indisponible, file MusicBrainz en cours) sera redemandée à la page suivante.
    complete = all(reponses.values())
    reponse.headers["Cache-Control"] = "private, max-age=3600" if complete else "no-store"
    return reponse


@pages.route("/stats")
def stats():
    # Jusqu'au lot 3 (comptes), la page montre l'utilisateur de test de .env.
    debut = time.perf_counter()
    page = lecture.lire(source_stats(), current_app.config.get("UTILISATEUR_TEST_ID"))
    duree = time.perf_counter() - debut
    return render_template("stats.html", page=page, deezer=bool(current_app.config.get("IMAGES_DEEZER")),
                           duree_lecture=duree if current_app.config.get("OUTILS_DEV") else None)
