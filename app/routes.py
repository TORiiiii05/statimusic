"""Pages du site."""

import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as DelaiDepasse

from flask import Blueprint, abort, current_app, g, jsonify, redirect, render_template, request, url_for

from app import services
from app.comptes.session import connexion_requise, limiteur, uid
from app.images import recherche
from app.stats import lecture

journal = logging.getLogger(__name__)

pages = Blueprint("pages", __name__)

# Palette des graphiques (design_v2.md), affichée sur la page provisoire.
PALETTE = [f"--g{i}" for i in range(1, 13)]

# /images : au-delà, la page garde ses emplacements gris (limite des 30 s de Heroku).
DELAI_IMAGES = 20
# Les recherches d'images tournent ici ; une recherche trop lente continue après la
# réponse et remplit le cache Spotify : l'image arrivera à la page suivante.
_recherches = ThreadPoolExecutor(max_workers=4, thread_name_prefix="images")


@pages.route("/")
def accueil():
    if g.get("utilisateur"):
        return redirect(url_for("pages.stats"))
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
@connexion_requise
def images():
    """Images des éléments affichés, demandées par le navigateur après l'affichage.

    Connectés seulement, et limité par personne : sinon un seul visiteur pourrait épuiser
    le quota de l'application Spotify, pour tout le monde (relecture du lot 2b).
    Seulement des identifiants du catalogue commun dans l'adresse (rien de personnel).
    """
    if not limiteur("images").essayer(uid()):
        abort(429)
    elements = recherche.lire_elements(request.args.get("e", ""))
    travail = _recherches.submit(recherche.chercher, elements, source_images(), client_spotify(),
                                 bool(current_app.config.get("IMAGES_DEEZER")))
    try:
        reponses = travail.result(timeout=current_app.config.get("DELAI_IMAGES", DELAI_IMAGES))
    except DelaiDepasse:
        journal.warning("/images : plus de %s s, emplacements gris", DELAI_IMAGES)
        reponses = {f"{t}:{i}": {} for t, i in elements}
    reponse = jsonify(reponses)
    # Gardée une heure par le navigateur seulement si rien ne manque : une image pas encore
    # trouvée (Spotify indisponible, file MusicBrainz en cours) sera redemandée à la page suivante.
    complete = all(reponses.values())
    reponse.headers["Cache-Control"] = "private, max-age=3600" if complete else "no-store"
    return reponse


def _lien(nom: str, **valeurs) -> str:
    return url_for(f"pages.{nom}", **valeurs)


def _rendu(gabarit: str, **valeurs):
    """Pages de stats : images Deezer seulement si l'appel à Deezer est permis."""
    return render_template(gabarit, deezer=bool(current_app.config.get("IMAGES_DEEZER")), **valeurs)


@pages.route("/stats")
@connexion_requise
def stats():
    debut = time.perf_counter()
    page = lecture.lire(source_stats(), uid(), _lien)
    duree = time.perf_counter() - debut
    if page is None and not services.base().imports_utilisateur(uid()):
        # Compte sans aucun import : sa page d'arrivée est Importer (arborescence_v2.md).
        return redirect(url_for("envoi.importer"))
    return _rendu("stats.html", page=page,
                  duree_lecture=duree if current_app.config.get("OUTILS_DEV") else None)


@pages.route("/stats/top/<any(artistes, sons, albums):categorie>")
@connexion_requise
def top(categorie):
    page = lecture.lire_top(source_stats(), uid(), lecture.PLURIELS[categorie], _lien)
    return _rendu("top.html", page=page, retour=url_for("pages.stats"))


@pages.route("/stats/mix")
@connexion_requise
def mix():
    return _rendu("top.html", page=lecture.lire_mix(source_stats(), uid()), retour=url_for("pages.stats"))


@pages.route("/stats/skips")
@connexion_requise
def skips_defaut():
    return redirect(url_for("pages.skips", categorie="artistes"))


@pages.route("/stats/skips/<any(artistes, sons):categorie>")
@connexion_requise
def skips(categorie):
    page = lecture.lire_skips(source_stats(), uid(), lecture.PLURIELS[categorie], _lien)
    if page is None:
        abort(404)
    return _rendu("top.html", page=page, retour=url_for("pages.stats"), skips=True)


# Une année (« 2025 ») ou un mois (« 2025-03 ») : rien de personnel dans l'adresse.
_PERIODE = re.compile(r"[0-9]{4}(-(0[1-9]|1[0-2]))?")


def _periode_valide(periode: str) -> None:
    if not _PERIODE.fullmatch(periode):
        abort(404)


@pages.route("/stats/recap/<periode>")
@connexion_requise
def recap(periode):
    _periode_valide(periode)
    page = lecture.lire_recap(source_stats(), uid(), periode, _lien)
    if page is None:
        abort(404)
    return _rendu("recap.html", page=page)


@pages.route("/stats/recap/<periode>/top/<any(artistes, sons, albums):categorie>")
@connexion_requise
def recap_top(periode, categorie):
    _periode_valide(periode)
    page = lecture.lire_recap_top(source_stats(), uid(), periode, lecture.PLURIELS[categorie], _lien)
    if page is None:
        abort(404)
    return _rendu("top.html", page=page, retour=url_for("pages.recap", periode=periode), recap=True)


@pages.route("/posters")
@connexion_requise
def posters():
    return render_template("posters.html")
