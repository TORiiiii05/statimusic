"""Filtres des stats (lot 5b) : période, unité, plateformes, cache des filtres, pages.

Valeurs attendues calculées à la main à partir du faux export Deezer
(tests/donnees/fabriquer_export_deezer.py, dates en UTC, affichées à Paris) et des
valeurs de tests/donnees/deezer_test_attendu.md et spotify_test_attendu.md.
Base, stockage et catalogue simulés : aucune connexion à Supabase.
"""

import json
from datetime import date

import pytest
from werkzeug.datastructures import MultiDict

from app.envoi import preparer_faux_export
from app.imports.traitement import traiter_suivants
from app.stats import filtres, formats
from app.stats.filtres import Filtres
from test_fusion_plateformes import importer
from test_import_reprise import UTILISATEUR, Site
from test_pages_stats import ESP, SourceMemoire, creer_client, lignes_de_liste, texte_de

PARIS = "Europe/Paris"
TOUT = date(2026, 12, 13)   # « aujourd'hui » des calculs (sans effet pour des dates choisies)


def dates(debut, fin, **autres):
    return Filtres("dates", date.fromisoformat(debut), date.fromisoformat(fin), **autres)


@pytest.fixture(scope="module")
def site():
    site = Site()
    preparer_faux_export(site.magasin)
    site.envoyer()
    traiter_suivants(site.base, site.stockage, site.magasin, taille_morceau=10)
    return site


def calcul(site, choix):
    return filtres.calculer(site.historique(), choix, PARIS, TOUT, site.magasin.noms_proteges() | {"Ciel, Mon Mari"})


def noms(contenu, categorie):
    return [(l["nom"], l["secondes"], l["ecoutes"]) for l in contenu["classements"][categorie]]


# --- Périodes, clé du cache, rappel ---------------------------------------------------

def test_periodes_comptees_depuis_aujourd_hui():
    jour = date(2026, 3, 5)
    assert Filtres("30j").bornes(jour) == (date(2026, 2, 4), date(2026, 3, 5))   # 30 jours, aujourd'hui compris
    assert Filtres("annee").bornes(jour) == (date(2026, 1, 1), jour)
    assert Filtres("annee_derniere").bornes(jour) == (date(2025, 1, 1), date(2025, 12, 31))
    assert Filtres("annee_derniere").bornes(date(2026, 1, 1)) == (date(2025, 1, 1), date(2025, 12, 31))
    assert Filtres("30j").bornes(date(2026, 1, 10)) == (date(2025, 12, 12), date(2026, 1, 10))
    assert Filtres().bornes(jour) == (None, None)


def test_cle_du_cache_avec_les_vraies_dates():
    choix = Filtres("30j", unite="ecoutes", plateformes=("deezer", "spotify"))
    assert choix.cle(date(2026, 12, 13)) == "2026-11-14_2026-12-13_ecoutes_deezer+spotify"
    assert choix.cle(date(2026, 12, 14)) != choix.cle(date(2026, 12, 13))   # nouveau jour, nouveau calcul
    assert Filtres(unite="ecoutes").cle(TOUT) == "debut_fin_ecoutes_toutes"


def test_rappel_des_filtres():
    assert Filtres().rappel() == "Tout l'historique – en heures – toutes plateformes"
    assert Filtres("30j", unite="ecoutes", plateformes=("deezer", "youtube_music")).rappel() == \
        "30 derniers jours – en écoutes – Deezer, YouTube Music"
    assert dates("2025-02-01", "2025-03-15").rappel() == "Du 01/02/2025 au 15/03/2025 – en heures – toutes plateformes"
    assert "·" not in Filtres("annee").rappel()


def test_filtres_ranges_puis_relus():
    choix = dates("2025-02-01", "2025-03-15", unite="ecoutes", plateformes=("spotify",))
    assert Filtres.depuis_json(json.loads(json.dumps(choix.en_json()))) == choix
    assert Filtres.depuis_json(None).par_defaut
    # Valeurs abîmées : la vue par défaut, jamais une erreur.
    assert Filtres.depuis_json({"periode": "dates", "debut": "n'importe quoi"}) == Filtres()
    assert Filtres.depuis_json({"periode": "dates", "debut": "2025-03-01", "fin": "2025-02-01"}) == Filtres()
    assert Filtres.depuis_json({"periode": "?", "unite": "?", "plateformes": ["myspace"]}) == Filtres()


def test_verification_du_formulaire():
    disponibles = ["deezer", "spotify"]
    formulaire = MultiDict([("periode", "dates"), ("debut", "2025-01-01"), ("fin", "2025-06-30"),
                            ("unite", "ecoutes"), ("plateformes", "spotify")])
    assert filtres.verifier(formulaire, disponibles, TOUT) == dates("2025-01-01", "2025-06-30", unite="ecoutes",
                                                              plateformes=("spotify",))
    # Toutes les plateformes cochées : « toutes plateformes » (une nouvelle plateforme importée suivra).
    toutes = MultiDict([("periode", "30j"), ("plateformes", "spotify"), ("plateformes", "deezer")])
    assert filtres.verifier(toutes, disponibles, TOUT) == Filtres("30j")
    # Une plateforme jamais importée est ignorée.
    assert filtres.verifier(MultiDict([("plateformes", "deezer"), ("plateformes", "myspace")]),
                            disponibles, TOUT).plateformes == ("deezer",)
    for mauvais in ([("periode", "dates"), ("debut", "2025-01-01"), ("plateformes", "deezer")],
                    [("periode", "dates"), ("debut", "2025-06-01"), ("fin", "2025-01-01"), ("plateformes", "deezer")],
                    [("periode", "tout")],
                    # Dates absurdes (relecture du lot 5b) : avant 2000, ou après aujourd'hui.
                    [("periode", "dates"), ("debut", "0001-01-01"), ("fin", "2025-01-01"), ("plateformes", "deezer")],
                    [("periode", "dates"), ("debut", "2025-01-01"), ("fin", "9999-12-31"), ("plateformes", "deezer")]):
        with pytest.raises(filtres.ErreurFiltres):
            filtres.verifier(MultiDict(mauvais), disponibles, TOUT)
    # Une date absurde déjà rangée (avant la correction) : la vue par défaut.
    assert Filtres.depuis_json({"periode": "dates", "debut": "0001-01-01", "fin": "9999-12-31"}) == Filtres()


def test_plateformes_retirees_ignorees():
    """Filtre « Deezer seul », puis l'import Deezer est retiré (relecture du lot 5b)."""
    assert Filtres(plateformes=("deezer",)).selon(["spotify"]) == Filtres()
    assert Filtres(plateformes=("deezer", "spotify")).selon(["spotify", "youtube"]).plateformes == ("spotify",)
    assert Filtres(plateformes=("deezer", "spotify")).selon(["spotify"]) == Filtres()   # la seule restante


def test_formats_des_ecoutes():
    assert formats.ecoutes(1) == f"1{ESP}écoute"
    assert formats.ecoutes(1520) == f"1{ESP}520{ESP}écoutes"
    assert [formats.moyenne(n) for n in (41 / 213, 2.3, 3.0, 9.99, 34.6, 1520.2)] == \
        ["0,1", "2,3", "3", "9,9", "34", f"1{ESP}520"]


# --- Calculs ------------------------------------------------------------------------

def test_periode_d_octobre(site):
    """n°41 à n°48 : du 05/10 au 27/10 à Paris (la n°48, 26/10 23:30 UTC, est le 27/10)."""
    contenu = calcul(site, dates("2025-10-01", "2025-10-27"))
    r = contenu["resume"]
    assert (r["secondes"], r["nb_ecoutes"], r["jours"], r["nb_artistes"]) == (1690, 8, 23, 4)
    assert noms(contenu, "artiste") == [("Lune Rousse", 880, 4), ("Kalo", 630, 3), ("Mira Sol", 440, 2),
                                        ("Ciel, Mon Mari", 180, 1)]
    assert noms(contenu, "son") == [("Néons", 480, 2), ("Feu de camp", 440, 2), ("Marée", 400, 2),
                                    ("Escale", 190, 1), ("Dimanche", 180, 1)]
    assert [l["mois"] for l in contenu["evolution"]["lignes"]] == ["2025-10"]
    assert contenu["course"]["pas"] == "jour"   # 23 jours : courbe par jour


def test_jours_dans_le_fuseau_de_l_utilisateur(site):
    # Sans la n°48 (le 27/10 à Paris, encore le 26/10 en UTC).
    r = calcul(site, dates("2025-10-01", "2025-10-26"))["resume"]
    assert (r["secondes"], r["nb_ecoutes"]) == (1490, 7)
    # Le 29/03 à Paris : n°1 (28/03 23:10 UTC), n°2 et la n°3 (15 s, valide depuis le seuil des 10 s).
    r = calcul(site, dates("2025-03-29", "2025-03-29"))["resume"]
    assert (r["secondes"], r["nb_ecoutes"], r["jours"]) == (455, 3, 1)


def test_unite_nombre_d_ecoutes(site):
    """Tops classés par écoutes valides, puis par temps : Sans titre (4) passe devant Néons (Live) (3),
    Feu de camp (Remixes) (3) devant Ville Basse (Deluxe) (2)."""
    contenu = calcul(site, Filtres(unite="ecoutes"))
    assert [n for n, _, _ in noms(contenu, "son")] == [
        "Néons", "Feu de camp", "Marée", "Dimanche", "Escale", "Sans titre", "Néons (Live)", "Feu de camp - Remix"]
    assert [n for n, _, _ in noms(contenu, "album")] == [
        "Ville Basse", "Braises", "Le Salon", "Démos", "Live à la Cigale", "Feu de camp (Remixes)",
        "Ville Basse (Deluxe)", "Néons - Single"]
    course = {a["nom"]: a["cumul"][-1] for a in contenu["course"]["artistes"]}
    assert course["Lune Rousse"] == 21 and course["Kalo"] == 16
    assert contenu["resume"]["nb_ecoutes"] == 47


def test_periode_sans_ecoute(site):
    assert calcul(site, dates("2024-01-01", "2024-12-31")) == {"resume": None}
    assert calcul(site, Filtres(plateformes=("spotify",))) == {"resume": None}


def test_filtre_par_plateforme():
    site, _ = importer("deezer", "spotify")
    historique = site.historique()
    spotify = filtres.calculer(historique, Filtres(plateformes=("spotify",)), PARIS, TOUT)["resume"]
    assert (spotify["secondes"], spotify["nb_ecoutes"], spotify["nb_artistes"]) == (2469, 14, 5)   # Spotify seul
    deezer = filtres.calculer(historique, Filtres(plateformes=("deezer",)), PARIS, TOUT)["resume"]
    assert (deezer["secondes"], deezer["nb_ecoutes"]) == (8539, 47)


# --- Cache des filtres et pages ------------------------------------------------------

class CacheMemoire:
    """Cache des filtres rangé avec les blocs de l'utilisateur, comme dans la table resultats :
    un nouvel import (remplacer_resultats) l'efface."""

    def __init__(self, site, prefixe=filtres.PREFIXE, gardes=filtres.FILTRES_GARDES):
        self.site = site
        self.prefixe = prefixe
        self.gardes = gardes
        self.rangements = 0

    def version(self, utilisateur_id):
        return json.dumps(self.site.base.resumes.get(utilisateur_id), sort_keys=True)

    def lire(self, utilisateur_id, cle):
        return self.site.base.blocs.get(utilisateur_id, {}).get(self.prefixe + cle)

    def effacer(self, utilisateur_id, cle):
        self.site.base.blocs.get(utilisateur_id, {}).pop(self.prefixe + cle, None)

    def ranger(self, utilisateur_id, cle, contenu):
        self.rangements += 1
        blocs = self.site.base.blocs.setdefault(utilisateur_id, {})
        blocs.pop(self.prefixe + cle, None)
        blocs[self.prefixe + cle] = json.loads(json.dumps(contenu))
        gardes = [b for b in blocs if b.startswith(self.prefixe)]
        for ancien in gardes[:-self.gardes]:
            del blocs[ancien]


@pytest.fixture
def client_filtre(site):
    """Client connecté ; ses filtres sont remis à zéro après chaque test."""
    def creer(choix=None):
        site.base.utilisateurs[UTILISATEUR]["filtres"] = choix.en_json() if choix else None
        client = creer_client(SourceMemoire(site))
        client.application.extensions["cache_filtres"] = cache
        return client

    cache = CacheMemoire(site)
    yield creer
    site.base.utilisateurs[UTILISATEUR]["filtres"] = None
    site.base.blocs[UTILISATEUR] = {b: c for b, c in site.base.blocs[UTILISATEUR].items()
                                    if not b.startswith(filtres.PREFIXE)}


def test_nouveau_filtre_attente_puis_resultat_garde(client_filtre):
    client = client_filtre(dates("2025-10-01", "2025-10-27"))
    html = client.get("/stats").get_data(as_text=True)
    assert "On recompte tout ça" in html and "data-attente" in html
    filtres.CALCULS.attendre()
    assert client.get("/stats/filtre/etat").get_json() == {"etat": "pret"}

    html = client.get("/stats").get_data(as_text=True)
    assert "On recompte" not in html
    assert "Du 01/10/2025 au 27/10/2025 – en heures – toutes plateformes" in texte_de(html)
    assert f"28{ESP}min" in html   # 1 690 s
    # Déjà calculé : lu dans le cache, pas recalculé.
    rangements = client.application.extensions["cache_filtres"].rangements
    client.get("/stats")
    client.get("/stats/top/sons")
    assert client.application.extensions["cache_filtres"].rangements == rangements
    assert lignes_de_liste(client.get("/stats/top/sons").get_data(as_text=True))[:2] == [
        ("1", "Néons", f"8{ESP}min"), ("2", "Feu de camp", f"7{ESP}min")]


def test_unite_ecoutes_sur_les_pages(client_filtre):
    client = client_filtre(Filtres(unite="ecoutes"))
    client.get("/stats")
    filtres.CALCULS.attendre()
    html = client.get("/stats").get_data(as_text=True)
    assert "Tout l'historique – en écoutes – toutes plateformes" in texte_de(html)
    assert "Écoutes par plateforme" in html
    lignes = lignes_de_liste(client.get("/stats/top/sons").get_data(as_text=True))
    assert lignes[5] == ("6", "Sans titre", f"4{ESP}écoutes")


def test_etat_vide_avec_un_filtre(client_filtre):
    client = client_filtre(dates("2024-01-01", "2024-12-31"))
    client.get("/stats")
    filtres.CALCULS.attendre()
    texte = texte_de(client.get("/stats").get_data(as_text=True))
    assert "Ay caramba" in texte and "Changer les filtres" in texte
    assert "Ay caramba" in texte_de(client.get("/stats/top/artistes").get_data(as_text=True))
    assert client.get("/stats/skips/artistes").status_code == 200


def test_page_filtres(client_filtre, site):
    client = client_filtre()
    html = client.get("/parametres/filtres").get_data(as_text=True)
    assert "Ils s'appliquent à tout le site." in html
    assert 'value="deezer"' in html and 'value="spotify"' not in html   # seulement les plateformes importées
    reponse = client.post("/parametres/filtres", data={"periode": "annee_derniere", "unite": "ecoutes",
                                                       "plateformes": "deezer"})
    assert reponse.status_code == 302 and reponse.headers["Location"].endswith("/stats")
    assert site.base.utilisateurs[UTILISATEUR]["filtres"]["periode"] == "annee_derniere"
    reponse = client.post("/parametres/filtres", data={"periode": "dates", "debut": "2025-06-01",
                                                       "fin": "2025-01-01", "plateformes": "deezer"})
    assert reponse.status_code == 400
    assert "Le temps ne remonte pas" in reponse.get_data(as_text=True)
    assert site.base.utilisateurs[UTILISATEUR]["filtres"]["periode"] == "annee_derniere"   # rien changé


def test_rappel_mene_aux_filtres(client_filtre):
    html = client_filtre().get("/stats").get_data(as_text=True)
    assert 'class="rappel-filtres" href="/parametres/filtres?retour=/stats"' in html


def test_dix_filtres_gardes_au_plus(site):
    cache = CacheMemoire(site)
    for jour in range(1, 13):
        cache.ranger(UTILISATEUR, f"cle-{jour}", {"resume": None})
    gardes = [b for b in site.base.blocs[UTILISATEUR] if b.startswith(filtres.PREFIXE)]
    assert len(gardes) == filtres.FILTRES_GARDES and "filtre:cle-12" in gardes and "filtre:cle-1" not in gardes
    for b in gardes:
        del site.base.blocs[UTILISATEUR][b]


def test_import_pendant_le_calcul_rien_n_est_range(site):
    """L'historique change pendant le calcul : le résultat (périmé) n'est pas gardé."""
    cache = CacheMemoire(site)
    versions = iter(["avant", "apres"])
    cache.version = lambda uid: next(versions)
    assert not filtres.calculer_et_ranger(UTILISATEUR, PARIS, Filtres(unite="ecoutes"), TOUT,
                                          site.stockage, site.magasin, cache)
    assert cache.rangements == 0


def test_import_juste_avant_le_rangement(site):
    """Un import range ses résultats pendant que le filtre est rangé : le filtre est effacé."""
    cache = CacheMemoire(site)
    versions = iter(["avant", "avant", "apres"])
    cache.version = lambda uid: next(versions)
    choix = Filtres(unite="ecoutes")
    assert not filtres.calculer_et_ranger(UTILISATEUR, PARIS, choix, TOUT, site.stockage, site.magasin, cache)
    assert cache.rangements == 1 and cache.lire(UTILISATEUR, choix.cle(TOUT)) is None


# --- Récaps selon les plateformes et l'unité (lot 5d) ---------------------------------------

def test_un_recap_ignore_la_periode():
    choix = Filtres("30j", unite="ecoutes", plateformes=("spotify",))
    assert choix.pour_recap() == Filtres(unite="ecoutes", plateformes=("spotify",))
    assert Filtres("30j").pour_recap().par_defaut
    assert filtres.cle_recap("2025-06", choix, TOUT) == "2025-06_debut_fin_ecoutes_spotify"


@pytest.fixture(scope="module")
def deux_plateformes():
    site, _ = importer("deezer", "spotify")
    return site


def test_liste_des_recaps_selon_les_plateformes(deux_plateformes):
    """Spotify seul : mois des écoutes Spotify (spotify_test_attendu.md), quelle que soit la période."""
    historique = deux_plateformes.historique()
    for periode in (Filtres(plateformes=("spotify",)), dates("2025-11-01", "2025-11-30", plateformes=("spotify",))):
        recaps = filtres.calculer(historique, periode, PARIS, TOUT)["recaps"]
        assert recaps == {"annees": ["2025"], "plateformes": ["spotify"],
                          "mois": ["2025-11", "2025-09", "2025-08", "2025-07", "2025-06", "2025-05", "2025-04",
                                   "2025-03"]}
    # Seulement l'unité : toutes les plateformes de l'historique, octobre (Deezer seul) compris.
    recaps = filtres.calculer(historique, Filtres(unite="ecoutes"), PARIS, TOUT)["recaps"]
    assert recaps["plateformes"] == ["deezer", "spotify"] and "2025-10" in recaps["mois"]


def test_recap_d_un_mois_sur_spotify(deux_plateformes):
    """Juin 2025 sur Spotify : n°10 Feu de camp (220 s), n°11 (29 s), n°12 Brume (30 s), n°13 Démo maison
    (150 s) ; la n°16 est un doublon de la n°10. Du 05/06 au 20/06 : 16 jours."""
    recap = filtres.calculer_recap(deux_plateformes.historique(), Filtres(plateformes=("spotify",)), "2025-06",
                                   PARIS)["recap"]
    assert recap["resume"] == {"secondes": 429, "jours": 16, "secondes_par_jour": pytest.approx(429 / 16),
                               "nb_artistes": 3, "nb_ecoutes": 4}
    assert [(l["nom"], l["secondes"], l["ecoutes"]) for l in recap["sons"]] == [
        ("Feu de camp", 249, 2), ("Démo maison", 150, 1), ("Brume", 30, 1)]
    assert [l["nom"] for l in recap["artistes"]] == ["Kalo", "Mira Sol", "Orage Doux"]


def test_recap_vide_sur_les_plateformes_choisies(deux_plateformes):
    """Octobre 2025 : que du Deezer."""
    assert filtres.calculer_recap(deux_plateformes.historique(), Filtres(plateformes=("spotify",)), "2025-10",
                                  PARIS) == {"recap": None}


def test_recap_en_nombre_d_ecoutes(site):
    """Mai 2025 (Deezer) : mêmes sons qu'en temps (deezer_test_attendu.md), classés par écoutes."""
    recap = filtres.calculer_recap(site.historique(), Filtres(unite="ecoutes"), "2025-05", PARIS)["recap"]
    assert [(l["nom"], l["ecoutes"]) for l in recap["sons"]] == [
        ("Néons", 2), ("Néons (Live)", 1), ("Feu de camp - Remix", 1), ("Marée", 1)]
    assert recap["course"]["artistes"][0]["cumul"][-1] == 4   # Lune Rousse : 4 écoutes en mai


def test_pages_de_recap_selon_les_filtres(deux_plateformes):
    site = deux_plateformes
    site.base.utilisateurs[UTILISATEUR]["filtres"] = Filtres("30j", plateformes=("spotify",)).en_json()
    client = creer_client(SourceMemoire(site))
    client.application.extensions["cache_filtres"] = CacheMemoire(site)
    cache = CacheMemoire(site, filtres.PREFIXE_RECAP, filtres.RECAPS_GARDES)
    client.application.extensions["cache_recaps"] = cache
    try:
        html = client.get("/stats/recap/2025-06").get_data(as_text=True)
        assert "On recompte tout ça" in html and 'data-attente="/stats/recap/2025-06/etat"' in html
        filtres.CALCULS.attendre()
        assert client.get("/stats/recap/2025-06/etat").get_json() == {"etat": "pret"}
        html = client.get("/stats/recap/2025-06").get_data(as_text=True)
        assert f"7{ESP}min" in html   # 429 s
        texte = texte_de(html)
        assert "Juin" in texte and "Feu de camp" in texte and "Néons" not in texte
        top = client.get("/stats/recap/2025-06/top/sons").get_data(as_text=True)
        assert [nom for _, nom, _ in lignes_de_liste(top)] == ["Feu de camp", "Démo maison", "Brume"]
        assert cache.rangements == 1   # la page Top lit le récap déjà calculé

        client.get("/stats/recap/2025-10")
        filtres.CALCULS.attendre()
        texte = texte_de(client.get("/stats/recap/2025-10").get_data(as_text=True))
        assert "Ay caramba" in texte and "Rien d'écouté sur ces plateformes" in texte

        # Section Récap de Stats : la ligne « Plateformes » montre la sélection (le filtre de la page
        # Stats, lui, suit aussi la période : 30 derniers jours, sans écoute ici).
        site.base.utilisateurs[UTILISATEUR]["filtres"] = Filtres(plateformes=("spotify",)).en_json()
        client.get("/stats")
        filtres.CALCULS.attendre()
        texte = texte_de(client.get("/stats").get_data(as_text=True))
        assert "Plateformes : Spotify" in texte and 'href="/stats/recap/2025-10"' not in \
            client.get("/stats").get_data(as_text=True)

        # Relecture du lot 5d : pas de calcul pour une période sans écoute.
        rangements = cache.rangements
        assert client.get("/stats/recap/1999").status_code == 404           # aucune écoute du tout
        # Octobre 2025 : écouté seulement sur Deezer ; son récap Spotify (vide) est retiré du cache,
        # la liste des récaps du filtre suffit à afficher l'état vide sans recalculer.
        cle_octobre = filtres.cle_recap("2025-10", Filtres(plateformes=("spotify",)), TOUT)
        assert cache.lire(UTILISATEUR, cle_octobre) == {"recap": None}
        cache.effacer(UTILISATEUR, cle_octobre)
        html = client.get("/stats/recap/2025-10").get_data(as_text=True)
        assert "Rien d'écouté sur ces plateformes" in texte_de(html) and "On recompte" not in html
        filtres.CALCULS.attendre()
        assert cache.rangements == rangements   # rien calculé
    finally:
        site.base.utilisateurs[UTILISATEUR]["filtres"] = None


def test_recap_par_defaut_sans_calcul(client_filtre):
    client = client_filtre(dates("2025-10-01", "2025-10-27"))   # période seulement : récaps précalculés
    html = client.get("/stats/recap/2025-05").get_data(as_text=True)
    assert "On recompte" not in html and f"19{ESP}min" in html
    assert client.get("/stats/recap/2024-01").status_code == 404


def test_page_avec_une_plateforme_retiree(client_filtre, site):
    client = client_filtre(Filtres(plateformes=("spotify",)))   # Spotify n'est pas (plus) importé
    texte = texte_de(client.get("/stats").get_data(as_text=True))
    assert "Tout l'historique – en heures – toutes plateformes" in texte and "On recompte" not in texte
    assert 'value="deezer" checked' in client.get("/parametres/filtres").get_data(as_text=True)
