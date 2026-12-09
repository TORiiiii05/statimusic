"""Appels à l'API Spotify, côté serveur seulement (les clés ne vont jamais au navigateur).

Conditions Spotify : cache temporaire pour les performances seulement. Les adresses
des images sont gardées 30 jours au plus dans la table cache_spotify, jamais dans
le catalogue commun. Pochettes jamais recadrées ni recouvertes.
Application de Jules (créée avant février 2026) : les appels groupés marchent encore.
"""

import base64
import logging
import re
import threading
import time

import requests

journal = logging.getLogger(__name__)

JETON = "https://accounts.spotify.com/api/token"
API = "https://api.spotify.com/v1"
DELAI = 5              # secondes : l'appel se fait pendant l'affichage d'une page
ATTENTE_MAX = 3        # secondes : au-delà, on renonce cette fois (emplacement gris)
GROUPE = 50            # identifiants par appel groupé
TAILLE_MIN = 300       # pixels : la plus petite image au moins aussi grande
_ID = re.compile(r"[A-Za-z0-9]{22}")


class SpotifyIndisponible(Exception):
    """Spotify ne répond pas ou demande d'attendre trop longtemps : rien n'est mis en cache."""


def choisir_image(images: list[dict] | None) -> str | None:
    """La plus petite image d'au moins 300 pixels (sinon la plus grande)."""
    images = [i for i in (images or []) if i.get("url")]
    if not images:
        return None
    assez_grandes = [i for i in images if (i.get("width") or 0) >= TAILLE_MIN]
    if assez_grandes:
        return min(assez_grandes, key=lambda i: i.get("width") or 0)["url"]
    return max(images, key=lambda i: i.get("width") or 0)["url"]


class ClientSpotify:
    def __init__(self, client_id: str, secret: str, session=None, attendre=time.sleep, horloge=time.monotonic):
        self._identifiants = base64.b64encode(f"{client_id}:{secret}".encode()).decode()
        self.session = session or requests.Session()
        self.attendre = attendre
        self.horloge = horloge
        self._jeton = None
        self._expire = 0.0
        self._verrou = threading.Lock()

    def _jeton_valide(self) -> str:
        with self._verrou:
            if self._jeton is None or self.horloge() > self._expire - 60:
                try:
                    reponse = self.session.post(JETON, data={"grant_type": "client_credentials"},
                                                headers={"Authorization": f"Basic {self._identifiants}"},
                                                timeout=DELAI)
                except requests.RequestException as erreur:
                    raise SpotifyIndisponible() from erreur
                if reponse.status_code != 200:
                    raise SpotifyIndisponible()
                donnees = reponse.json()
                self._jeton = donnees["access_token"]
                self._expire = self.horloge() + int(donnees.get("expires_in", 3600))
            return self._jeton

    def _get(self, chemin: str, params: dict) -> dict | None:
        for _ in range(2):
            try:
                reponse = self.session.get(f"{API}{chemin}", params=params, timeout=DELAI,
                                           headers={"Authorization": f"Bearer {self._jeton_valide()}"})
            except requests.RequestException as erreur:
                raise SpotifyIndisponible() from erreur
            if reponse.status_code == 200:
                return reponse.json()
            if reponse.status_code in (400, 404):
                return None
            if reponse.status_code == 401:       # jeton expiré plus tôt que prévu
                self._jeton = None
                continue
            if reponse.status_code == 429:       # trop d'appels : Spotify dit combien attendre
                attente = int(reponse.headers.get("Retry-After") or ATTENTE_MAX + 1)
                if attente > ATTENTE_MAX:
                    journal.warning("Spotify demande d'attendre %d s : images remises à plus tard", attente)
                    raise SpotifyIndisponible()
                self.attendre(attente)
                continue
            raise SpotifyIndisponible()
        raise SpotifyIndisponible()

    # ---------- ce dont le site a besoin ----------

    def son_par_isrc(self, isrc: str) -> dict | None:
        """Le son Spotify d'un ISRC (avec son album et ses artistes), ou None."""
        if not re.fullmatch(r"[A-Za-z0-9]{12}", isrc or ""):
            return None
        donnees = self._get("/search", {"q": f"isrc:{isrc}", "type": "track", "limit": 1, "market": "FR"})
        sons = ((donnees or {}).get("tracks") or {}).get("items") or []
        return sons[0] if sons else None

    def sons(self, ids: list[str]) -> dict[str, dict]:
        return self._groupes("/tracks", "tracks", ids)

    def artistes(self, ids: list[str]) -> dict[str, dict]:
        return self._groupes("/artists", "artists", ids)

    def _groupes(self, chemin: str, cle: str, ids: list[str]) -> dict[str, dict]:
        ids = sorted({i for i in ids if i and _ID.fullmatch(i)})
        trouves = {}
        for debut in range(0, len(ids), GROUPE):
            donnees = self._get(chemin, {"ids": ",".join(ids[debut:debut + GROUPE])}) or {}
            for element in donnees.get(cle) or []:
                if element and element.get("id"):
                    trouves[element["id"]] = element
        return trouves
