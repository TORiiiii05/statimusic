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
from app.stats import filtres, lecture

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


def cache_filtres() -> filtres.CacheFiltres:
    """Cache des filtres : table resultats sur le site ; les tests posent le leur."""
    cache = current_app.extensions.get("cache_filtres")
    if cache is None:
        from app.supabase_client import client_serveur

        cache = filtres.CacheSupabase(client_serveur())
    return cache


def filtres_choisis(source: lecture.SourceStats | None = None) -> filtres.Filtres:
    """Filtres du compte, plateformes ramenées à celles encore importées."""
    choix = filtres.Filtres.depuis_json(g.utilisateur.get("filtres"))
    return choix.selon(plateformes_importees(source)) if choix.plateformes else choix


def plateformes_importees(source: lecture.SourceStats | None = None) -> list[str]:
    """Plateformes de l'historique (bloc « recaps » de la vue par défaut), dans l'ordre du site."""
    bloc = (source or source_stats()).blocs(uid(), ["recaps"]).get("recaps") or {}
    return [p for p in filtres.PLATEFORMES if p in bloc.get("plateformes", [])]


def vue_stats(relancer: bool = False):
    """Source des pages de stats selon les filtres choisis : (source, filtres, attente).

    Vue par défaut : lue telle quelle. Filtre déjà calculé : lu dans le cache. Sinon, le calcul
    est lancé en arrière-plan et `attente` vaut « en_cours » (ou « erreur » si le dernier essai
    a échoué : il n'est relancé que sur demande, `relancer`)."""
    source = source_stats()
    choix = filtres_choisis(source)
    if choix.par_defaut:
        return source, choix, None
    fuseau = g.utilisateur["fuseau"]
    jour = filtres.aujourdhui(fuseau)
    cle = choix.cle(jour)
    cache = cache_filtres()
    contenu = cache.lire(uid(), cle)
    if contenu is not None:
        return lecture.SourceFiltree(source, contenu), choix, None
    travail = (uid(), cle)
    etat = filtres.CALCULS.etat(travail)
    if etat is None or (etat == "erreur" and relancer):
        compte, stockage, magasin = uid(), services.stockage(), services.magasin()
        filtres.CALCULS.lancer(travail, lambda: filtres.calculer_et_ranger(
            compte, fuseau, choix, jour, stockage, magasin, cache))
        etat = "en_cours"
    return None, choix, etat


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


def _rendu_filtre(gabarit: str, choix: filtres.Filtres, attente: str | None = None, **valeurs):
    """Pages qui suivent les filtres : rappel des filtres, attente du calcul, état vide."""
    return _rendu(gabarit, rappel=choix.rappel(), filtre_actif=not choix.par_defaut, attente=attente, **valeurs)


def _relancer() -> bool:
    return request.args.get("relancer") == "1"


@pages.route("/stats")
@connexion_requise
def stats():
    debut = time.perf_counter()
    source, choix, attente = vue_stats(_relancer())
    page = lecture.lire(source, uid(), _lien, choix.unite) if source else None
    duree = time.perf_counter() - debut
    if page is None and not attente and not services.base().imports_utilisateur(uid()):
        # Compte sans aucun import : sa page d'arrivée est Importer (arborescence_v2.md).
        return redirect(url_for("envoi.importer"))
    return _rendu_filtre("stats.html", choix, attente, page=page,
                         duree_lecture=duree if current_app.config.get("OUTILS_DEV") else None)


@pages.route("/stats/filtre/etat")
@connexion_requise
def etat_filtre():
    """Lu toutes les secondes par la page d'attente : « pret », « en_cours » ou « erreur ».
    Rien dans l'adresse : le filtre est celui du compte connecté."""
    _, _, attente = vue_stats()
    reponse = jsonify({"etat": attente or "pret"})
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


def _vide(source) -> bool:
    """Filtre sans aucune écoute : état vide (« Ay caramba »)."""
    resume = source.resume(uid()) if source else None
    return not (resume and resume.get("nb_ecoutes"))


@pages.route("/stats/top/<any(artistes, sons, albums):categorie>")
@connexion_requise
def top(categorie):
    source, choix, attente = vue_stats(_relancer())
    page = (lecture.lire_top(source, uid(), lecture.PLURIELS[categorie], _lien, choix.unite) if source
            else lecture.PageTop("Top complet", [], "carree", []))
    return _rendu_filtre("top.html", choix, attente, page=page, retour=url_for("pages.stats"),
                         vide=bool(source) and not choix.par_defaut and _vide(source))


@pages.route("/stats/mix")
@connexion_requise
def mix():
    source, choix, attente = vue_stats(_relancer())
    page = (lecture.lire_mix(source, uid(), choix.unite) if source
            else lecture.PageTop("Mix les plus écoutés", [], "carree", []))
    return _rendu_filtre("top.html", choix, attente, page=page, retour=url_for("pages.stats"),
                         vide=bool(source) and not choix.par_defaut and _vide(source))


@pages.route("/stats/skips")
@connexion_requise
def skips_defaut():
    return redirect(url_for("pages.skips", categorie="artistes"))


@pages.route("/stats/skips/<any(artistes, sons):categorie>")
@connexion_requise
def skips(categorie):
    source, choix, attente = vue_stats(_relancer())
    vide = bool(source) and not choix.par_defaut and _vide(source)
    if attente or vide:
        page = lecture.PageTop("Les plus skippés", [], "carree", [])
    else:
        page = lecture.lire_skips(source, uid(), lecture.PLURIELS[categorie], _lien)
        if page is None:
            abort(404)
    return _rendu_filtre("top.html", choix, attente, page=page, retour=url_for("pages.stats"), skips=True,
                         vide=vide)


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
