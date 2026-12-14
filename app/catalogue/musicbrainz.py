"""Appels à MusicBrainz et à Cover Art Archive.

- MusicBrainz : données principales sous licence CC0 (stockage et réutilisation libres).
  Une requête par seconde au plus ; un contact dans chaque requête (adresse du dépôt,
  pas d'e-mail, décidé le 09/12/2026). MusicBrainz refuse parfois une requête (503)
  même à ce rythme : on attend un peu plus, puis on réessaie.
- Cover Art Archive : seule l'adresse de la pochette est gardée, jamais l'image.

Aucune donnée personnelle n'est envoyée : seulement un titre, un artiste ou un ISRC.
"""

import logging
import re
import threading
import time

import requests

from app.catalogue import correspondance
from app.catalogue.correspondance import SonACherche, Trouvaille

journal = logging.getLogger(__name__)

API = "https://musicbrainz.org/ws/2"
POCHETTES = "https://coverartarchive.org"
AGENT = "Statimusic/2.0 ( https://github.com/TORiiiii05/statimusic )"
INTERVALLE = 1.0          # secondes entre deux requêtes MusicBrainz (leur règle)
INTERVALLE_MAX = 3.0      # après des refus, on ralentit jusqu'à une requête toutes les 3 s
RALENTI_PAS = 0.5         # + 0,5 s par refus ; - 0,1 s par requête acceptée
ESSAIS = 5                # refus temporaires avant d'abandonner
DELAI = 15                # secondes d'attente d'une réponse
RESULTATS = 50            # enregistrements demandés par recherche : un son connu a
                          # souvent des dizaines de fiches (lives, compilations…)
TAILLE_POCHETTE = 500     # pixels : nette sur les écrans haute densité
GROUPE_ISRC = 10          # ISRC par recherche groupée (lot 5d)
RESULTATS_GROUPES = 100   # le plus que MusicBrainz renvoie en une page

_ISRC = re.compile(r"[A-Za-z0-9]{12}")

_SPOTIFY_ARTISTE = re.compile(r"open\.spotify\.com/artist/([A-Za-z0-9]{22})")
_DEEZER_ARTISTE = re.compile(r"deezer\.com/(?:[a-z]{2}/)?artist/(\d+)")


class MusicBrainzIndisponible(Exception):
    """MusicBrainz ne répond pas après plusieurs essais : le son sera recherché plus tard."""


class ClientMusicBrainz:
    def __init__(self, session=None, attendre=time.sleep, horloge=time.monotonic):
        self.session = session or requests.Session()
        self.attendre = attendre
        self.horloge = horloge
        self._verrou = threading.Lock()
        self._dernier = None
        self._intervalle = INTERVALLE   # grandit après un refus, redescend doucement ensuite
        self._artistes: dict[str, tuple] = {}   # fiches déjà lues : une seule requête par artiste
        self._verrous_artistes: dict[str, threading.Lock] = {}
        self._verrou_artistes = threading.Lock()
        # Réponses de la recherche groupée des ISRC d'un paquet (lot 5d) : ISRC → enregistrements.
        self._par_isrc: dict[str, list[dict]] = {}
        self._verrou_isrc = threading.Lock()

    # ---------- appels ----------

    def _patienter(self, minimum: float) -> None:
        if self._dernier is not None:
            reste = self._dernier + minimum - self.horloge()
            if reste > 0:
                self.attendre(reste)
        self._dernier = self.horloge()

    def _get(self, chemin: str, params: dict) -> dict | None:
        """Réponse JSON, None si MusicBrainz ne connaît pas l'élément (404)."""
        with self._verrou:
            for essai in range(ESSAIS):
                self._patienter(self._intervalle)
                try:
                    reponse = self.session.get(
                        f"{API}{chemin}", params={**params, "fmt": "json"},
                        headers={"User-Agent": AGENT, "Accept": "application/json"}, timeout=DELAI)
                except requests.RequestException as erreur:
                    journal.warning("MusicBrainz injoignable (%s), essai %d", type(erreur).__name__, essai + 1)
                    continue
                if reponse.status_code in (200, 404):
                    # Accepté : on réaccélère doucement, sans descendre sous une requête par seconde.
                    self._intervalle = max(INTERVALLE, self._intervalle - RALENTI_PAS / 5)
                    return reponse.json() if reponse.status_code == 200 else None
                if reponse.status_code not in (429, 500, 502, 503, 504):
                    reponse.raise_for_status()
                # Refusé : on ralentit (insister ferait refuser encore plus).
                self._intervalle = min(INTERVALLE_MAX, self._intervalle + RALENTI_PAS)
            raise MusicBrainzIndisponible()

    def chercher_par_isrc(self, isrc: str) -> list[dict]:
        if not _ISRC.fullmatch(isrc or ""):
            return []
        with self._verrou_isrc:
            if isrc.upper() in self._par_isrc:   # déjà dans la recherche groupée du paquet
                return self._par_isrc.pop(isrc.upper())
        donnees = self._get("/recording", {"query": f"isrc:{isrc}", "limit": RESULTATS})
        return (donnees or {}).get("recordings") or []

    def prechercher_isrcs(self, isrcs: list[str]) -> None:
        """Recherche groupée : une requête pour GROUPE_ISRC ISRC (« isrc:A OR isrc:B… », lot 5d),
        au lieu d'une par son. Chaque enregistrement trouvé donne ses ISRC : on range les réponses
        par ISRC, lues ensuite par chercher_par_isrc. Réponse tronquée (plus de 100 enregistrements) :
        rien n'est rangé, chaque son fera sa propre recherche, comme avant."""
        valides = list(dict.fromkeys(i.upper() for i in isrcs if _ISRC.fullmatch(i or "")))
        trouves = {}
        for debut in range(0, len(valides), GROUPE_ISRC):
            paquet = valides[debut:debut + GROUPE_ISRC]
            if len(paquet) < 2:   # un seul : la recherche du son coûte autant
                continue
            donnees = self._get("/recording", {"query": " OR ".join(f"isrc:{i}" for i in paquet),
                                               "limit": RESULTATS_GROUPES}) or {}
            enregistrements = donnees.get("recordings") or []
            if (donnees.get("count") or 0) > len(enregistrements):
                continue
            par_isrc = {i: [] for i in paquet}
            for enregistrement in enregistrements:
                for isrc in {i.upper() for i in enregistrement.get("isrcs") or []}:
                    if isrc in par_isrc:
                        par_isrc[isrc].append(enregistrement)
            trouves.update(par_isrc)
        with self._verrou_isrc:
            self._par_isrc = trouves   # celles du paquet précédent, pas lues, ne servent plus

    def chercher_par_titre(self, titre: str, artiste: str) -> list[dict]:
        if not titre.strip() or not artiste.strip():
            return []
        requete = f'recording:"{_echapper(titre)}" AND artist:"{_echapper(artiste)}"'
        donnees = self._get("/recording", {"query": requete, "limit": RESULTATS})
        return (donnees or {}).get("recordings") or []

    def identifiants_artiste(self, mbid: str) -> tuple[str | None, int | None]:
        """(identifiant Spotify, identifiant Deezer) d'après les liens de la fiche MusicBrainz.

        Une seule requête par artiste, même si plusieurs sons traités en même temps le demandent."""
        with self._verrou_artistes:
            verrou = self._verrous_artistes.setdefault(mbid, threading.Lock())
        with verrou:
            if mbid not in self._artistes:
                self._artistes[mbid] = self._lire_identifiants(mbid)
            return self._artistes[mbid]

    def _lire_identifiants(self, mbid: str) -> tuple[str | None, int | None]:
        donnees = self._get(f"/artist/{mbid}", {"inc": "url-rels"}) or {}
        spotify, deezer = set(), set()
        for relation in donnees.get("relations") or []:
            adresse = (relation.get("url") or {}).get("resource") or ""
            if m := _SPOTIFY_ARTISTE.search(adresse):
                spotify.add(m.group(1))
            if m := _DEEZER_ARTISTE.search(adresse):
                deezer.add(int(m.group(1)))
        # Plusieurs liens : on n'en garde qu'un. Spotify : un seul sûr, sinon aucun.
        # Deezer : le plus ancien (identifiant le plus petit), en général la page principale.
        return (spotify.pop() if len(spotify) == 1 else None), (min(deezer) if deezer else None)

    def pochette(self, sortie: correspondance.SortieMB | None) -> str | None:
        """Adresse de la pochette Cover Art Archive : celle de la sortie, sinon celle
        de l'album toutes éditions confondues. Rien n'est téléchargé : on lit seulement
        si Cover Art Archive renvoie vers une image."""
        if sortie is None:
            return None
        chemins = [f"release/{sortie.id}"] + ([f"release-group/{sortie.groupe_id}"] if sortie.groupe_id else [])
        for chemin in chemins:
            adresse = f"{POCHETTES}/{chemin}/front-{TAILLE_POCHETTE}"
            try:
                reponse = self.session.get(adresse, headers={"User-Agent": AGENT}, timeout=DELAI,
                                           allow_redirects=False)
            except requests.RequestException:
                return None
            if reponse.status_code in (301, 302, 303, 307, 308):
                return adresse
        return None

    # ---------- recherche d'un son ----------

    def chercher(self, son: SonACherche) -> Trouvaille | None:
        """Par ISRC d'abord (un à un, jusqu'au premier trouvé), puis par titre et artiste."""
        for isrc in son.isrcs:
            trouves = self.chercher_par_isrc(isrc)
            if trouves:
                return correspondance.choisir(son, trouves, [])
        if not son.artistes:
            return None
        return correspondance.choisir(son, [], self.chercher_par_titre(son.titre, son.artistes[0]))


def _echapper(texte: str) -> str:
    """Le texte reste une simple phrase dans la recherche MusicBrainz (syntaxe Lucene)."""
    return re.sub(r'([\\"])', r"\\\1", texte.strip())
