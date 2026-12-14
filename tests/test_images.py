"""Images à l'affichage : ordre des sources, cache Spotify, réglages, page.

Catalogue et Spotify simulés : aucune connexion. Artistes et sons inventés.
"""

import re

import pytest

from app import create_app
from app.images import recherche
from app.images.spotify import ClientSpotify, SpotifyIndisponible, choisir_image

CAA = "https://coverartarchive.org/release/r-1/front-500"


def img(nom, largeur=640):
    return [{"url": f"https://i.scdn.co/image/{nom}-{largeur}", "width": largeur},
            {"url": f"https://i.scdn.co/image/{nom}-300", "width": 300},
            {"url": f"https://i.scdn.co/image/{nom}-64", "width": 64}]


class SourceSimulee:
    def __init__(self):
        self.pochettes_catalogue = {("sons", 1): CAA}
        self.sons = {
            1: {"titre": "Néons", "artiste": "Lune Rousse", "album": "Ville Basse", "isrcs": ["FRAB12100001"],
                "spotify_id": None},
            2: {"titre": "Marée", "artiste": "Lune Rousse", "album": "Ville Basse", "isrcs": ["FRAB12100002"],
                "spotify_id": None},
            3: {"titre": "Feu de camp", "artiste": "Kalo", "album": None, "isrcs": [], "spotify_id": None},
        }
        self.albums = {10: {"titre": "Ville Basse", "artiste": "Lune Rousse", "isrcs": ["FRAB12100002"]}}
        self.artistes = {
            20: {"nom": "Lune Rousse", "spotify_id": "A" * 22, "deezer_id": 27, "isrcs": []},
            21: {"nom": "Kalo", "spotify_id": None, "deezer_id": None, "isrcs": ["FRAB12100003"]},
            22: {"nom": "Mira Sol", "spotify_id": None, "deezer_id": 99, "isrcs": []},
        }
        self.cache = {}
        self.ecrits = []

    def pochettes(self, table, ids):
        return {i: self.pochettes_catalogue[(table, i)] for i in ids if (table, i) in self.pochettes_catalogue}

    def cache_lire(self, type_, ids):
        return {i: self.cache[(type_, i)] for i in ids if (type_, i) in self.cache}

    def cache_ecrire(self, lignes):
        self.ecrits += lignes
        for l in lignes:
            self.cache[(l["type"], l["element_id"])] = l["image_url"]

    def infos_sons(self, ids):
        return {i: dict(self.sons[i]) for i in ids if i in self.sons}

    def infos_albums(self, ids):
        return {i: dict(self.albums[i]) for i in ids if i in self.albums}

    def infos_artistes(self, ids):
        return {i: dict(self.artistes[i]) for i in ids if i in self.artistes}

    def noter_spotify_artiste(self, artiste_id, spotify_id):
        self.artistes[artiste_id]["spotify_id"] = spotify_id


class SpotifySimule:
    def __init__(self, panne=False):
        self.panne = panne
        self.appels = []
        self.par_isrc = {
            "FRAB12100002": {"id": "S" * 22, "album": {"name": "Ville Basse", "images": img("ville-basse")},
                             "artists": [{"id": "A" * 22, "name": "Lune Rousse"}]},
            "FRAB12100003": {"id": "T" * 22, "album": {"name": "Braises", "images": img("braises")},
                             "artists": [{"id": "M" * 22, "name": "Mira Sol"}, {"id": "K" * 22, "name": "Kalo"}]},
        }
        self.profils = {"A" * 22: {"images": img("lune")}, "K" * 22: {"images": img("kalo")}}

    def _appel(self, *quoi):
        if self.panne:
            raise SpotifyIndisponible()
        self.appels.append(quoi)

    def son_par_isrc(self, isrc):
        self._appel("isrc", isrc)
        return self.par_isrc.get(isrc)

    def sons(self, ids):
        self._appel("sons", tuple(ids))
        par_id = {son["id"]: son for son in self.par_isrc.values()}
        return {i: par_id[i] for i in ids if i in par_id}

    def artistes(self, ids):
        self._appel("artistes", tuple(ids))
        return {i: self.profils[i] for i in ids if i in self.profils}


ELEMENTS = [("son", 1), ("son", 2), ("son", 3), ("album", 10), ("artiste", 20), ("artiste", 21), ("artiste", 22)]


def test_ordre_des_sources():
    source, spotify = SourceSimulee(), SpotifySimule()
    r = recherche.chercher(ELEMENTS, source, spotify, deezer=True)
    assert r["son:1"] == {"url": CAA}                                            # Cover Art Archive
    assert r["son:2"] == {"url": "https://i.scdn.co/image/ville-basse-300"}       # Spotify, par ISRC
    assert r["son:3"] == {"deezer": {"titre": "Feu de camp", "de": "Kalo"}}      # Deezer, sans album
    assert r["album:10"] == {"url": "https://i.scdn.co/image/ville-basse-300"}
    assert r["artiste:20"] == {"url": "https://i.scdn.co/image/lune-300"}       # identifiant MusicBrainz
    assert r["artiste:21"] == {"url": "https://i.scdn.co/image/kalo-300"}       # option A, par ISRC
    assert r["artiste:22"] == {"deezer": {"artiste": 99}}


def test_option_a_garde_l_identifiant_spotify_trouve():
    source = SourceSimulee()
    recherche.chercher([("artiste", 21)], source, SpotifySimule(), deezer=True)
    assert source.artistes[21]["spotify_id"] == "K" * 22


def test_jamais_de_recherche_par_nom():
    spotify = SpotifySimule()
    recherche.chercher(ELEMENTS, SourceSimulee(), spotify, deezer=True)
    assert all(appel[0] in ("isrc", "sons", "artistes") for appel in spotify.appels)


def test_artiste_retrouve_par_l_identifiant_spotify_d_un_de_ses_sons():
    """Lot 5d : un appel groupé pour tous les artistes, plutôt qu'une recherche par ISRC chacun."""
    source, spotify = SourceSimulee(), SpotifySimule()
    spotify.profils["M" * 22] = {"images": img("mira")}
    source.artistes[22]["spotify_sons"] = ["T" * 22]    # Feu de camp, chez Spotify : Mira Sol et Kalo
    source.artistes[21]["spotify_sons"] = ["T" * 22]
    r = recherche.chercher([("artiste", 21), ("artiste", 22)], source, spotify, deezer=True)
    assert r["artiste:22"] == {"url": "https://i.scdn.co/image/mira-300"}
    assert r["artiste:21"] == {"url": "https://i.scdn.co/image/kalo-300"}
    assert (source.artistes[21]["spotify_id"], source.artistes[22]["spotify_id"]) == ("K" * 22, "M" * 22)
    assert [a[0] for a in spotify.appels] == ["sons", "artistes"]   # aucune recherche par ISRC


def test_son_spotify_d_un_autre_artiste_pas_pris():
    source, spotify = SourceSimulee(), SpotifySimule()
    source.artistes[22]["spotify_sons"] = ["S" * 22]   # Spotify n'y met que Lune Rousse
    r = recherche.chercher([("artiste", 22)], source, spotify, deezer=True)
    assert r["artiste:22"] == {"deezer": {"artiste": 99}}
    assert source.artistes[22]["spotify_id"] is None


def test_images_preparees_a_la_fin_de_l_import_puis_lues_dans_le_cache():
    """Lot 5d : au premier affichage, plus aucun appel Spotify."""
    source, spotify = SourceSimulee(), SpotifySimule()
    recherche.preparer(ELEMENTS + [("son", 2)], source, spotify)
    assert source.cache[("son", 2)] == "https://i.scdn.co/image/ville-basse-300"
    assert source.cache[("artiste", 21)] == "https://i.scdn.co/image/kalo-300"
    spotify.appels.clear()
    r = recherche.chercher(ELEMENTS, source, spotify, deezer=True)
    assert r["son:2"] == {"url": "https://i.scdn.co/image/ville-basse-300"}
    assert spotify.appels == []


def test_le_precalcul_note_les_images_du_top_a_preparer():
    from test_import_reprise import Site
    from app.imports import traitement
    traitement.images_a_preparer.clear()
    site = Site()
    site.envoyer()
    assert site.tourner()
    notes = set(traitement.images_a_preparer)
    traitement.images_a_preparer.clear()
    # Faux export Deezer : 5 artistes classés, 8 sons (tests/donnees/deezer_test_attendu.md).
    assert {t for t, _ in notes} == {"artiste", "son", "album"}
    assert sum(t == "son" for t, _ in notes) == 8
    assert sum(t == "artiste" for t, _ in notes) == 5


def test_album_d_une_autre_edition_pas_pris():
    source = SourceSimulee()
    source.albums[10]["isrcs"] = ["FRAB12100003"]   # Spotify le range dans l'album « Braises »
    r = recherche.chercher([("album", 10)], source, SpotifySimule(), deezer=True)
    assert r["album:10"] == {"deezer": {"album": "Ville Basse", "de": "Lune Rousse"}}


def test_cache_spotify_rien_n_est_redemande():
    source, spotify = SourceSimulee(), SpotifySimule()
    recherche.chercher(ELEMENTS, source, spotify, deezer=True)
    appels = len(spotify.appels)
    deuxieme = recherche.chercher(ELEMENTS, source, spotify, deezer=True)
    assert len(spotify.appels) == appels
    assert deuxieme["artiste:21"] == {"url": "https://i.scdn.co/image/kalo-300"}
    # « Rien trouvé » est aussi gardé : on passe directement à Deezer.
    assert source.cache[("artiste", 22)] is None
    assert deuxieme["artiste:22"] == {"deezer": {"artiste": 99}}


def test_rien_trouve_oublie_quand_musicbrainz_apporte_l_identifiant_spotify():
    source, spotify = SourceSimulee(), SpotifySimule()
    source.artistes[21]["isrcs"] = []
    recherche.chercher([("artiste", 21)], source, spotify, deezer=False)
    assert source.cache[("artiste", 21)] is None
    source.artistes[21]["spotify_id"] = "K" * 22   # la file du catalogue l'a trouvé depuis
    r = recherche.chercher([("artiste", 21)], source, spotify, deezer=False)
    assert r["artiste:21"] == {"url": "https://i.scdn.co/image/kalo-300"}


def test_les_pochettes_cover_art_archive_ne_vont_jamais_dans_le_cache_spotify():
    source = SourceSimulee()
    recherche.chercher(ELEMENTS, source, SpotifySimule(), deezer=True)
    assert ("son", 1) not in source.cache


def test_spotify_en_panne_rien_en_cache_et_deezer_prend_le_relais():
    source = SourceSimulee()
    r = recherche.chercher(ELEMENTS, source, SpotifySimule(panne=True), deezer=True)
    assert source.ecrits == []
    assert r["artiste:20"] == {"deezer": {"artiste": 27}}
    assert r["son:2"] == {"deezer": {"album": "Ville Basse", "de": "Lune Rousse"}}


def test_spotify_coupe():
    source = SourceSimulee()
    r = recherche.chercher(ELEMENTS, source, None, deezer=True)
    assert r["son:1"] == {"url": CAA}
    assert r["artiste:20"] == {"deezer": {"artiste": 27}}
    assert source.ecrits == []


def test_deezer_coupe():
    r = recherche.chercher(ELEMENTS, SourceSimulee(), SpotifySimule(), deezer=False)
    assert r["son:3"] == {} and r["artiste:22"] == {}
    assert r["son:1"] == {"url": CAA}


def test_les_deux_coupes_le_site_marche_avec_des_emplacements_gris():
    r = recherche.chercher(ELEMENTS, SourceSimulee(), None, deezer=False)
    assert r["son:1"] == {"url": CAA}
    assert all(v == {} for k, v in r.items() if k != "son:1")


def test_lecture_des_elements_demandes():
    assert recherche.lire_elements("son:1,artiste:20,son:1,pirate:3,album:x,,album:10") == [
        ("son", 1), ("artiste", 20), ("album", 10)]
    assert len(recherche.lire_elements(",".join(f"son:{i}" for i in range(200)))) == recherche.MAX_ELEMENTS


def test_choix_de_la_taille_d_image():
    assert choisir_image(img("x")) == "https://i.scdn.co/image/x-300"
    assert choisir_image([{"url": "u64", "width": 64}, {"url": "u160", "width": 160}]) == "u160"
    assert choisir_image([]) is None


# ---------- client Spotify ----------

class Reponse:
    def __init__(self, code=200, donnees=None, entetes=None):
        self.status_code = code
        self._donnees = donnees or {}
        self.headers = entetes or {}

    def json(self):
        return self._donnees


class SessionSpotify:
    def __init__(self, reponses):
        self.reponses = list(reponses)
        self.jetons = 0

    def post(self, adresse, data=None, headers=None, timeout=None):
        self.jetons += 1
        return Reponse(200, {"access_token": f"jeton-{self.jetons}", "expires_in": 3600})

    def get(self, adresse, params=None, headers=None, timeout=None):
        return self.reponses.pop(0)


def client_spotify(reponses):
    attentes = []
    session = SessionSpotify(reponses)
    return ClientSpotify("id", "secret", session=session, attendre=attentes.append), session, attentes


def test_spotify_trop_d_appels_attente_courte_puis_nouvel_essai():
    client, _, attentes = client_spotify([Reponse(429, entetes={"Retry-After": "1"}),
                                          Reponse(200, {"tracks": {"items": [{"id": "x"}]}})])
    assert client.son_par_isrc("FRAB12100001") == {"id": "x"}
    assert attentes == [1]


def test_spotify_attente_trop_longue_on_renonce():
    client, _, _ = client_spotify([Reponse(429, entetes={"Retry-After": "60"})])
    with pytest.raises(SpotifyIndisponible):
        client.son_par_isrc("FRAB12100001")


def test_spotify_jeton_garde_puis_renouvele_s_il_expire():
    client, session, _ = client_spotify([Reponse(200, {"tracks": {"items": []}}),
                                         Reponse(401), Reponse(200, {"tracks": {"items": []}})])
    client.son_par_isrc("FRAB12100001")
    client.son_par_isrc("FRAB12100001")
    assert session.jetons == 2


# ---------- route et page ----------

def creer_client(connecte=True, **reglages):
    """Client du site, connecté par défaut : /images est réservé aux connectés (lot 3)."""
    from comptes_faux import connecter, creer_site
    from test_import_reprise import UTILISATEUR

    app, _, _, _ = creer_site(**reglages)
    app.extensions["source_images"] = SourceSimulee()
    app.extensions["spotify"] = SpotifySimule()
    client = app.test_client()
    if connecte:
        connecter(client, UTILISATEUR)
    return client


def test_route_images_reservee_aux_connectes():
    reponse = creer_client(connecte=False).get("/images?e=son:1")
    assert reponse.status_code == 401


def test_route_images_limitee_par_personne():
    client = creer_client(IMAGES_SPOTIFY=False, IMAGES_DEEZER=False)
    codes = [client.get("/images?e=son:1").status_code for _ in range(61)]
    assert codes[:60] == [200] * 60 and codes[60] == 429


def test_route_images_abandonnee_si_trop_lente(monkeypatch):
    """Au-delà du délai (20 s sur le site), emplacements gris plutôt qu'une page qui expire."""
    import threading

    libere = threading.Event()
    monkeypatch.setattr(recherche, "chercher", lambda *a, **k: libere.wait(5) or {})
    reponse = creer_client(DELAI_IMAGES=0.05).get("/images?e=son:1,artiste:2")
    libere.set()
    assert reponse.status_code == 200
    assert reponse.get_json() == {"son:1": {}, "artiste:2": {}}
    assert reponse.headers["Cache-Control"] == "no-store"


def test_route_images():
    reponse = creer_client(IMAGES_SPOTIFY=True, IMAGES_DEEZER=True).get("/images?e=son:1,artiste:22")
    assert reponse.status_code == 200
    assert reponse.get_json() == {"son:1": {"url": CAA}, "artiste:22": {"deezer": {"artiste": 99}}}
    assert reponse.headers["Cache-Control"] == "private, max-age=3600"


def test_route_images_sources_coupees():
    reponse = creer_client(IMAGES_SPOTIFY=False, IMAGES_DEEZER=False).get("/images?e=artiste:20")
    assert reponse.get_json() == {"artiste:20": {}}
    assert reponse.headers["Cache-Control"] == "no-store"   # le gris n'est pas gardé par le navigateur


def test_cadre_deezer_mis_en_quarantaine_par_le_serveur():
    """Même ouverte directement ou intégrée par un autre site, la fenêtre Deezer reste isolée."""
    reponse = creer_client().get("/static/deezer/cadre.html")
    assert reponse.status_code == 200
    csp = reponse.headers["Content-Security-Policy"]
    assert "sandbox allow-scripts;" in csp and "allow-same-origin" not in csp
    assert "frame-ancestors 'self'" in csp and "default-src 'none'" in csp
    assert reponse.headers["X-Frame-Options"] == "SAMEORIGIN"
    # Les autres fichiers du site ne sont pas mis en quarantaine.
    assert "sandbox" not in creer_client().get("/static/js/images.js").headers["Content-Security-Policy"]


def test_cadre_deezer_isole():
    """La fenêtre Deezer ne renvoie qu'une adresse ; la page la charge sans accès à elle-même."""
    from pathlib import Path

    js = (Path(__file__).parent.parent / "app" / "static" / "js" / "images.js").read_text(encoding="utf-8")
    assert '"sandbox", "allow-scripts"' in js and "allow-same-origin" not in js.replace(
        "sans allow-same-origin", "")
    assert "evenement.source !== cadre.contentWindow" in js
    assert "IMAGES_DEEZER.test(adresse)" in js
    # Les demandes partent par groupes que le serveur accepte en entier.
    groupe = int(re.search(r"const GROUPE = (\d+);", js).group(1))
    assert groupe <= recherche.MAX_ELEMENTS
