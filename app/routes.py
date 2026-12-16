"""Pages du site."""

import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as DelaiDepasse
from functools import wraps

from flask import Blueprint, abort, current_app, g, jsonify, redirect, render_template, request, url_for

from app import services
from app.amis import regles as regles_amis
from app.comptes.session import connexion_requise, limiteur, uid
from app.images import recherche
from app.stats import details, filtres, lecture, suggestions

journal = logging.getLogger(__name__)

pages = Blueprint("pages", __name__)
# Les mêmes pages de stats, pour un ami (lot 7). Adresse : le numéro au hasard de l'amitié,
# jamais l'identifiant ni le nom d'une personne.
ami = Blueprint("ami", __name__, url_prefix="/amis/<uuid:amitie>")

# /images : au-delà, la page garde ses emplacements gris (limite des 30 s de Heroku).
DELAI_IMAGES = 20
# Les recherches d'images tournent ici ; une recherche trop lente continue après la
# réponse et remplit le cache Spotify : l'image arrivera à la page suivante.
_recherches = ThreadPoolExecutor(max_workers=4, thread_name_prefix="images")


@pages.route("/")
def accueil():
    if g.get("utilisateur"):
        return redirect(url_for("pages.stats"))
    return render_template("accueil.html")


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


def cache_fiches() -> filtres.CacheFiltres:
    """Cache des fiches des pages détail calculées à la demande (lot 5c), à part des filtres."""
    cache = current_app.extensions.get("cache_fiches")
    if cache is None:
        from app.supabase_client import client_serveur

        cache = filtres.CacheSupabase(client_serveur(), details.PREFIXE_DEMANDE, details.FICHES_GARDEES)
    return cache


def compte() -> dict:
    """Compte dont on affiche les stats : l'ami regardé (vérifié par `_chez_un_ami`), sinon soi."""
    return g.get("consulte") or g.utilisateur


def _chez_un_ami(vue):
    """Page de stats d'un ami. À chaque demande : l'amitié existe, le compte connecté en fait
    partie, et l'ami partage ses stats. Sinon, rien de lui n'est lu ni affiché."""
    @wraps(vue)
    def protegee(amitie, **valeurs):
        amitie = str(amitie)
        trouvee = services.amis().amitie(uid(), amitie)
        if trouvee is None or trouvee["statut"] != "ami":
            abort(404)
        personne = dict(trouvee["ami"], amitie=amitie, couleur=regles_amis.couleur(amitie))
        ouvert = personne["partage_amis"] and source_stats().resume(personne["id"]) is not None
        if not ouvert:
            if vue.__name__.startswith("etat_"):
                abort(403)
            return render_template("amis/ferme.html", ami=personne, nav_stats=_nav_ami())
        g.consulte = personne
        return vue(**valeurs)
    return protegee


def page_stats(regle: str):
    """Inscrit une page de stats deux fois : pour soi (/stats…) et pour un ami (/amis/<amitié>…)."""
    def inscrire(vue):
        pages.add_url_rule("/stats" + regle, vue.__name__, connexion_requise(vue))
        ami.add_url_rule(regle, vue.__name__, connexion_requise(_chez_un_ami(vue)))
        return vue
    return inscrire


def _nav_ami() -> str | None:
    """Menu et barre du bas : seulement pour un compte qui a un historique, comme ailleurs."""
    from app.publiques import _a_historique

    return "amis" if _a_historique() else None


def filtres_choisis(source: lecture.SourceStats | None = None) -> filtres.Filtres:
    """Filtres du compte, plateformes ramenées à celles encore importées."""
    choix = filtres.Filtres.depuis_json(g.utilisateur.get("filtres"))
    return choix.selon(plateformes_importees(source)) if choix.plateformes else choix


def plateformes_importees(source: lecture.SourceStats | None = None) -> list[str]:
    """Plateformes de l'historique (bloc « recaps » de la vue par défaut), dans l'ordre du site."""
    bloc = (source or source_stats()).blocs(compte()["id"], ["recaps"]).get("recaps") or {}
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
    fuseau = compte()["fuseau"]
    jour = filtres.aujourdhui(fuseau)
    cle = choix.cle(jour)
    cache = cache_filtres()
    contenu = cache.lire(compte()["id"], cle)
    if contenu is not None:
        return lecture.SourceFiltree(source, contenu), choix, None
    travail = (compte()["id"], cle)
    etat = filtres.CALCULS.etat(travail)
    if etat is None or (etat == "erreur" and relancer):
        proprietaire, stockage, magasin = compte()["id"], services.stockage(), services.magasin()
        filtres.CALCULS.lancer(travail, lambda: filtres.calculer_et_ranger(
            proprietaire, fuseau, choix, jour, stockage, magasin, cache))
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


@pages.route("/stats/recherche", methods=["POST"])
@connexion_requise
def rechercher():
    """Suggestions de la recherche du header (lot 5c), dans tout l'historique.

    Le texte tapé arrive dans le corps de la demande (POST), jamais dans l'adresse : il
    n'apparaît pas dans les journaux. Limité par personne : une demande par lettre tapée.
    """
    if not limiteur("recherche").essayer(uid()):
        abort(429)
    texte = (request.get_json(silent=True) or {}).get("texte")
    resultats = suggestions.suggerer(source_stats(), uid(), texte if isinstance(texte, str) else "", lien_stats)
    reponse = jsonify({"resultats": resultats})
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


def lien_stats(nom: str, **valeurs) -> str:
    """Adresse d'une page de stats, chez le compte regardé. Aussi dans les gabarits."""
    if g.get("consulte"):
        return url_for(f"ami.{nom}", amitie=g.consulte["amitie"], **valeurs)
    return url_for(f"pages.{nom}", **valeurs)


def titre_stats(titre: str) -> str:
    """« Top complet », ou « Top complet de Léa » chez un ami."""
    return f"{titre} {regles_amis.de(g.consulte['nom'])}" if g.get("consulte") else titre


def _rendu(gabarit: str, **valeurs):
    """Pages de stats : images Deezer seulement si l'appel à Deezer est permis."""
    nav = _nav_ami() if g.get("consulte") else "stats"
    return render_template(gabarit, deezer=bool(current_app.config.get("IMAGES_DEEZER")), nav_stats=nav, **valeurs)


def _rendu_filtre(gabarit: str, choix: filtres.Filtres, attente: str | None = None, **valeurs):
    """Pages qui suivent les filtres : rappel des filtres, attente du calcul, état vide."""
    return _rendu(gabarit, rappel=choix.rappel(), filtre_actif=not choix.par_defaut, attente=attente, **valeurs)


def _relancer() -> bool:
    return request.args.get("relancer") == "1"


@page_stats("")
def stats():
    debut = time.perf_counter()
    source, choix, attente = vue_stats(_relancer())
    page = lecture.lire(source, compte()["id"], lien_stats, choix.unite) if source else None
    duree = time.perf_counter() - debut
    if page is None and not attente and not g.get("consulte") and not services.base().imports_utilisateur(uid()):
        # Compte sans aucun import : sa page d'arrivée est Importer (arborescence_v2.md).
        return redirect(url_for("envoi.importer"))
    return _rendu_filtre("stats.html", choix, attente, page=page,
                         duree_lecture=duree if current_app.config.get("OUTILS_DEV") else None)


@page_stats("/filtre/etat")
def etat_filtre():
    """Lu toutes les secondes par la page d'attente : « pret », « en_cours » ou « erreur ».
    Rien dans l'adresse : le filtre est celui du compte connecté."""
    _, _, attente = vue_stats()
    reponse = jsonify({"etat": attente or "pret"})
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


def _vide(source) -> bool:
    """Filtre sans aucune écoute : état vide (« Ay caramba »)."""
    resume = source.resume(compte()["id"]) if source else None
    return not (resume and resume.get("nb_ecoutes"))


@page_stats("/top/<any(artistes, sons, albums):categorie>")
def top(categorie):
    source, choix, attente = vue_stats(_relancer())
    page = (lecture.lire_top(source, compte()["id"], lecture.PLURIELS[categorie], lien_stats, choix.unite) if source
            else lecture.PageTop("Top complet", [], "carree", []))
    return _rendu_filtre("top.html", choix, attente, page=page, retour=lien_stats("stats"),
                         vide=bool(source) and not choix.par_defaut and _vide(source))


@page_stats("/mix")
def mix():
    source, choix, attente = vue_stats(_relancer())
    page = (lecture.lire_mix(source, compte()["id"], choix.unite) if source
            else lecture.PageTop("Mix les plus écoutés", [], "carree", []))
    return _rendu_filtre("top.html", choix, attente, page=page, retour=lien_stats("stats"),
                         vide=bool(source) and not choix.par_defaut and _vide(source))


@page_stats("/skips")
def skips_defaut():
    return redirect(lien_stats("skips", categorie="artistes"))


@page_stats("/skips/<any(artistes, sons):categorie>")
def skips(categorie):
    source, choix, attente = vue_stats(_relancer())
    vide = bool(source) and not choix.par_defaut and _vide(source)
    if attente or vide:
        page = lecture.PageTop("Les plus skippés", [], "carree", [])
    else:
        page = lecture.lire_skips(source, compte()["id"], lecture.PLURIELS[categorie], lien_stats)
        if page is None:
            abort(404)
    return _rendu_filtre("top.html", choix, attente, page=page, retour=lien_stats("stats"), skips=True,
                         vide=vide)


# Une année (« 2025 ») ou un mois (« 2025-03 ») : rien de personnel dans l'adresse.
_PERIODE = re.compile(r"[0-9]{4}(-(0[1-9]|1[0-2]))?")


def _periode_valide(periode: str) -> None:
    if not _PERIODE.fullmatch(periode):
        abort(404)


def cache_recaps() -> filtres.CacheFiltres:
    """Cache des récaps calculés selon les filtres (lot 5d), à part des filtres et des fiches."""
    cache = current_app.extensions.get("cache_recaps")
    if cache is None:
        from app.supabase_client import client_serveur

        cache = filtres.CacheSupabase(client_serveur(), filtres.PREFIXE_RECAP, filtres.RECAPS_GARDES)
    return cache


def _periodes(liste: dict | None) -> set[str]:
    """Années et mois d'une liste de récaps (bloc « recaps »)."""
    return set((liste or {}).get("annees", [])) | set((liste or {}).get("mois", []))


def vue_recap(periode: str, relancer: bool = False):
    """(source, bloc, filtres, attente) d'un récap.

    Les récaps suivent les plateformes et l'unité choisies, jamais la période (lot 5d).
    Toutes plateformes en temps d'écoute : récap précalculé (404 si la période n'a pas
    d'écoute). Sinon : cache des récaps, ou calcul en arrière-plan (`attente`) ; bloc None
    une fois calculé : rien d'écouté sur ces plateformes à cette période (état vide)."""
    source = source_stats()
    choix = filtres_choisis(source).pour_recap()
    if choix.par_defaut:
        bloc = lecture.bloc_recap(source, compte()["id"], periode)
        if bloc is None:
            abort(404)
        return source, bloc, choix, None
    # Relecture du lot 5d : pas de calcul (3 s, mémoire) pour une période sans écoute.
    # Aucune écoute, toutes plateformes confondues : 404 comme sans filtre.
    if periode not in _periodes(source.blocs(compte()["id"], ["recaps"]).get("recaps")):
        abort(404)
    fuseau = compte()["fuseau"]
    jour = filtres.aujourdhui(fuseau)
    # Liste des récaps du filtre déjà calculée, sans cette période : état vide tout de suite.
    contenu_filtre = cache_filtres().lire(compte()["id"], filtres_choisis(source).cle(jour))
    if contenu_filtre and contenu_filtre.get("recaps") and periode not in _periodes(contenu_filtre["recaps"]):
        return source, None, choix, None
    cle = filtres.cle_recap(periode, choix, jour)
    cache = cache_recaps()
    contenu = cache.lire(compte()["id"], cle)
    if contenu is not None:
        return source, contenu.get("recap"), choix, None
    travail = (compte()["id"], filtres.PREFIXE_RECAP + cle)
    etat = filtres.CALCULS.etat(travail)
    if etat is None or (etat == "erreur" and relancer):
        proprietaire, stockage, magasin = compte()["id"], services.stockage(), services.magasin()
        filtres.CALCULS.lancer(travail, lambda: filtres.calculer_et_ranger_recap(
            proprietaire, fuseau, choix, periode, jour, stockage, magasin, cache))
        etat = "en_cours"
    return source, None, choix, etat


@page_stats("/recap/<periode>")
def recap(periode):
    _periode_valide(periode)
    source, bloc, choix, attente = vue_recap(periode, _relancer())
    page = (lecture.lire_recap(source, bloc, periode, lien_stats, choix.unite) if bloc
            else lecture.page_recap_vide(periode))
    return _rendu("recap.html", page=page, attente=attente, vide=not attente and bloc is None,
                  etat=lien_stats("etat_recap", periode=periode))


@page_stats("/recap/<periode>/etat")
def etat_recap(periode):
    """Lu toutes les secondes par la page d'attente d'un récap : « pret », « en_cours » ou « erreur »."""
    _periode_valide(periode)
    _, _, _, attente = vue_recap(periode)
    reponse = jsonify({"etat": attente or "pret"})
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


@page_stats("/recap/<periode>/top/<any(artistes, sons, albums):categorie>")
def recap_top(periode, categorie):
    _periode_valide(periode)
    source, bloc, choix, attente = vue_recap(periode, _relancer())
    page = (lecture.lire_recap_top(source, bloc, periode, lecture.PLURIELS[categorie], lien_stats, choix.unite) if bloc
            else lecture.PageTop(f"Top {lecture.libelle_periode(periode)}", [], "carree", []))
    return _rendu("top.html", page=page, retour=lien_stats("recap", periode=periode), recap=True,
                  attente=attente, vide=not attente and bloc is None,
                  etat=lien_stats("etat_recap", periode=periode))


# --- Pages détail artiste, album, son (lot 5c) ----------------------------------------
# Adresse : l'identifiant du catalogue commun (rien de personnel), jamais un nom.

def fiche_detail(type_: str, element: int, complete: bool = False, relancer: bool = False):
    """(source, ligne, fiche, filtres, attente) de la page détail d'un élément de l'historique.

    `ligne` : sa ligne du classement complet (404 s'il n'est pas dans l'historique).
    Vue par défaut : fiche précalculée à l'import (les 200 premiers de chaque catégorie).
    Sinon, ou pour « Tout voir » (`complete` : listes de 50), fiche du cache, ou calculée en
    arrière-plan (`attente` : « en_cours » ou « erreur »), comme un filtre. `fiche` None et pas
    d'attente : rien d'écouté sur la période (état vide)."""
    source = source_stats()
    ligne = source.ligne_element(compte()["id"], type_, element)
    if ligne is None:
        abort(404)
    choix = filtres_choisis(source)
    if choix.par_defaut and not complete:
        bloc = details.bloc_precalcule(type_, element)
        fiche = source.blocs(compte()["id"], [bloc]).get(bloc)
        if fiche is not None:
            return source, ligne, fiche, choix, None
    fuseau = compte()["fuseau"]
    jour = filtres.aujourdhui(fuseau)
    cle = details.cle_demande(choix.cle(jour), type_, element)
    cache = cache_fiches()
    contenu = cache.lire(compte()["id"], cle)
    if contenu is not None:
        return source, ligne, contenu["fiche"], choix, None
    travail = (compte()["id"], details.PREFIXE_DEMANDE + cle)
    etat = filtres.CALCULS.etat(travail)
    if etat is None or (etat == "erreur" and relancer):
        proprietaire, stockage, magasin = compte()["id"], services.stockage(), services.magasin()
        filtres.CALCULS.lancer(travail, lambda: details.calculer_et_ranger(
            proprietaire, fuseau, choix, jour, type_, element, ligne["cle"], stockage, magasin, cache))
        etat = "en_cours"
    return source, ligne, None, choix, etat


_DETAIL = "/<any(artiste, album, son):type_>/<int:element>"


@page_stats(_DETAIL)
def detail(type_, element):
    source, ligne, fiche, choix, attente = fiche_detail(type_, element, relancer=_relancer())
    page = (lecture.lire_detail(source, fiche, lien_stats, choix.unite, compte()["fuseau"],
                                de_qui=titre_stats("").strip()) if fiche
            else None)
    haut = page.image if page else lecture.element_de_ligne(source, type_, dict(ligne, element=element))
    return _rendu("detail.html", page=page, type_=type_, element=element, attente=attente,
                  nom=page.nom if page else ligne["nom"], haut=haut, forme=lecture.CATEGORIES[type_][4],
                  periode=choix.periode_courte())


@page_stats(_DETAIL + "/etat")
def etat_detail(type_, element):
    """Lu toutes les secondes par la page d'attente d'une fiche calculée à la demande."""
    _, _, _, _, attente = fiche_detail(type_, element, complete=request.args.get("complete") == "1")
    reponse = jsonify({"etat": attente or "pret"})
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


@page_stats("/artiste/<int:element>/top/<any(sons, albums):categorie>")
def detail_top(element, categorie):
    """« Tout voir » d'un artiste : Top complet filtré sur lui (fiche avec les listes de 50)."""
    source, ligne, fiche, choix, attente = fiche_detail("artiste", element, complete=True, relancer=_relancer())
    if fiche:
        page = lecture.lire_detail_top(source, fiche, lecture.PLURIELS[categorie], lien_stats, choix.unite)
    else:
        page = lecture.PageTop(f"Top {ligne['nom']}", [], "carree", [])
    return _rendu_filtre("top.html", choix, attente, page=page, vide=not attente and not fiche,
                         retour=lien_stats("detail", type_="artiste", element=element), retour_texte=ligne["nom"],
                         etat=lien_stats("etat_detail", type_="artiste", element=element) + "?complete=1")


@pages.route("/posters")
@connexion_requise
def posters():
    return render_template("posters.html")
