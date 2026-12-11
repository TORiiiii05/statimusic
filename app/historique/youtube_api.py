"""Infos des vidéos par l'API YouTube Data : durée, catégorie, thème musical.

Conditions de l'API YouTube : ces infos ne se gardent pas plus de 30 jours. Elles vont
dans la table cache_youtube (serveur seulement), effacée après 30 jours par le ménage
horaire ; le temps d'écoute calculé, lui, reste dans l'historique (décidé le 10/12/2026).

Une demande à l'API couvre 50 vidéos et coûte 1 unité du quota (10 000 par jour pour
tout le site). Chaque paquet reçu est aussitôt rangé dans le cache : un import coupé
reprend sans redemander ce qui est déjà arrivé. Une vidéo que l'API ne connaît pas
(supprimée, privée) est aussi gardée, sans durée, pour ne pas la redemander.

Quota épuisé, clé absente ou API injoignable : l'import ne s'arrête pas. Les vidéos sans
infos sont triées avec ce qu'on sait sans l'API (YouTube Music, chaîne « Topic »,
catalogue), avec une durée plafonnée (voir youtube_musique.py).

La clé passe dans un en-tête de la requête, jamais dans l'adresse : une adresse peut
finir dans un journal (logs).
"""

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Protocol

import requests

journal = logging.getLogger(__name__)

ADRESSE = "https://www.googleapis.com/youtube/v3/videos"
PAR_DEMANDE = 50          # maximum de l'API
EN_PARALLELE = 4
ESSAIS = 3
DUREE_CACHE = timedelta(days=30)
CATEGORIE_MUSIQUE = "10"

_DUREE = re.compile(r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")
# Thèmes (topicDetails) : adresses Wikipédia. Musique : « Music », « Hip_hop_music »,
# « Pop_music », « Music_of_Asia »… et quelques genres sans le mot « music ».
_THEMES_MUSIQUE = re.compile(r"/wiki/(?:.*music.*|Jazz|Reggae|Rhythm_and_blues|Soul_music|Blues)$", re.IGNORECASE)


@dataclass(frozen=True)
class InfosVideo:
    duree: int | None             # secondes ; None : vidéo inconnue de l'API (supprimée, privée)
    categorie: str | None = None  # « 10 » = Musique
    theme_musique: bool = False


def lire_duree(texte: str | None) -> int | None:
    """« PT4M13S » → 253. « P0D » (direct en cours) → None."""
    trouve = _DUREE.match(texte or "")
    if not trouve:
        return None
    jours, heures, minutes, secondes = (int(g or 0) for g in trouve.groups())
    total = ((jours * 24 + heures) * 60 + minutes) * 60 + secondes
    return total or None


def infos_depuis_api(element: dict) -> InfosVideo:
    themes = (element.get("topicDetails") or {}).get("topicCategories") or []
    return InfosVideo(
        duree=lire_duree((element.get("contentDetails") or {}).get("duration")),
        categorie=(element.get("snippet") or {}).get("categoryId"),
        theme_musique=any(_THEMES_MUSIQUE.search(str(t)) for t in themes),
    )


class QuotaEpuise(Exception):
    """L'API refuse : quota du jour épuisé (ou clé refusée)."""


class ClientYouTube:
    def __init__(self, cle: str | None, session: requests.Session | None = None):
        self.cle = cle
        self.session = session or requests.Session()

    @property
    def disponible(self) -> bool:
        return bool(self.cle)

    def paquet(self, ids: list[str]) -> dict[str, InfosVideo]:
        """Infos de 50 vidéos au plus. Les vidéos absentes de la réponse sont inconnues."""
        for essai in range(ESSAIS):
            try:
                reponse = self.session.get(
                    ADRESSE, timeout=20,
                    headers={"X-Goog-Api-Key": self.cle},
                    params={"part": "contentDetails,snippet,topicDetails", "id": ",".join(ids),
                            "fields": "items(id,contentDetails/duration,snippet/categoryId,"
                                      "topicDetails/topicCategories)"},
                )
            except requests.RequestException:
                if essai == ESSAIS - 1:
                    raise
                continue
            if reponse.status_code in (400, 401, 403):
                raise QuotaEpuise
            if reponse.status_code >= 500 and essai < ESSAIS - 1:
                continue
            reponse.raise_for_status()
            trouves = {e["id"]: infos_depuis_api(e) for e in reponse.json().get("items", []) if "id" in e}
            return {i: trouves.get(i, InfosVideo(duree=None)) for i in ids}
        raise requests.RequestException("API YouTube injoignable")


class CacheYouTube(Protocol):
    def lire(self, ids: list[str]) -> dict[str, InfosVideo]:
        """Infos de moins de 30 jours des vidéos demandées (les autres sont absentes)."""

    def ecrire(self, infos: dict[str, InfosVideo]) -> None: ...


class CacheMemoire:
    """Cache en mémoire, pour les tests et quand Supabase n'est pas là."""

    def __init__(self):
        self.lignes: dict[str, InfosVideo] = {}

    def lire(self, ids):
        return {i: self.lignes[i] for i in ids if i in self.lignes}

    def ecrire(self, infos):
        self.lignes.update(infos)


class CacheSupabase:
    """Table cache_youtube (clé secrète, serveur seulement). Pas de test automatique ici."""

    PAQUET_LECTURE = 100   # identifiants par recherche (ils passent dans l'adresse)

    def __init__(self, client):
        self.client = client

    @staticmethod
    def _limite() -> str:
        return (datetime.now(timezone.utc) - DUREE_CACHE).isoformat()

    def lire(self, ids):
        trouves = {}
        for debut in range(0, len(ids), self.PAQUET_LECTURE):
            lignes = (self.client.table("cache_youtube").select("video_id,duree,categorie,theme_musique")
                      .in_("video_id", ids[debut:debut + self.PAQUET_LECTURE])
                      .gte("cree_le", self._limite()).execute().data)
            for l in lignes:
                trouves[l["video_id"]] = InfosVideo(l["duree"], l["categorie"], bool(l["theme_musique"]))
        return trouves

    def ecrire(self, infos):
        if not infos:
            return
        maintenant = datetime.now(timezone.utc).isoformat()
        lignes = [{"video_id": i, "duree": v.duree, "categorie": v.categorie,
                   "theme_musique": v.theme_musique, "cree_le": maintenant} for i, v in infos.items()]
        for debut in range(0, len(lignes), 500):
            (self.client.table("cache_youtube").upsert(lignes[debut:debut + 500], on_conflict="video_id",
                                                        returning="minimal").execute())

    def purger(self) -> None:
        """Efface les infos de plus de 30 jours (conditions de l'API YouTube)."""
        self.client.table("cache_youtube").delete().lt("cree_le", self._limite()).execute()


@dataclass
class BilanApi:
    demandees: int = 0      # vidéos demandées à l'API (absentes du cache)
    demandes: int = 0       # demandes envoyées (unités de quota)
    quota_epuise: bool = False
    sans_api: bool = False  # pas de clé


class SourceYouTube:
    """Infos des vidéos : le cache d'abord, puis l'API pour les autres."""

    def __init__(self, cache: CacheYouTube, client: ClientYouTube | None):
        self.cache = cache
        self.client = client

    def infos(self, ids: list[str]) -> tuple[dict[str, InfosVideo], BilanApi]:
        ids = sorted(set(ids))
        connues = self.cache.lire(ids)
        manquantes = [i for i in ids if i not in connues]
        bilan = BilanApi(demandees=len(manquantes))
        if not manquantes:
            return connues, bilan
        if self.client is None or not self.client.disponible:
            bilan.sans_api = True
            return connues, bilan
        paquets = [manquantes[d:d + PAR_DEMANDE] for d in range(0, len(manquantes), PAR_DEMANDE)]
        with ThreadPoolExecutor(EN_PARALLELE) as fils:
            # Par vagues : un quota épuisé arrête tout de suite les demandes suivantes.
            for vague in range(0, len(paquets), EN_PARALLELE):
                resultats = list(fils.map(self._paquet, paquets[vague:vague + EN_PARALLELE]))
                bilan.demandes += len(resultats)
                for resultat in resultats:
                    if isinstance(resultat, QuotaEpuise):
                        bilan.quota_epuise = True
                    elif resultat:
                        self.cache.ecrire(resultat)
                        connues.update(resultat)
                if bilan.quota_epuise:
                    break
        return connues, bilan

    def _paquet(self, ids):
        try:
            return self.client.paquet(ids)
        except QuotaEpuise as erreur:
            return erreur
        except requests.RequestException as erreur:
            # Seulement le type : jamais l'adresse ni les identifiants.
            journal.warning("API YouTube : paquet abandonné (%s)", type(erreur).__name__)
            return None
