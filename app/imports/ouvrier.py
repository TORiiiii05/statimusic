"""Fil de fond qui traite les imports, un à la fois, puis les recalculs, puis la file du catalogue.

Il démarre avec le serveur (gunicorn.conf.py) ou à la première page ouverte
(`flask run`), reprend les imports interrompus, recalcule les stats demandées
(import retiré, fuseau changé), puis cherche dans MusicBrainz les sons de la file
d'attente (les imports passent toujours avant), puis attend.
Toutes les heures : adresses Spotify et infos YouTube périmées, exports abandonnés,
fichiers de comptes supprimés.
Le serveur n'a qu'un processus (gunicorn --workers 1) : donc un seul ouvrier.
"""

import logging
import threading
import time

from app.config import Config

journal = logging.getLogger(__name__)

ATTENTE = 60  # secondes entre deux vérifications, si personne ne signale un nouvel import
PURGE = 3600  # secondes entre deux ménages (adresses Spotify périmées, exports abandonnés…)

_reveil = threading.Event()
_verrou = threading.Lock()
_fil: threading.Thread | None = None


def demarrer() -> bool:
    """Démarre l'ouvrier s'il ne tourne pas déjà. Renvoie False sans Supabase configuré."""
    global _fil
    if not (Config.SUPABASE_URL and Config.SUPABASE_SECRET_KEY):
        return False
    with _verrou:
        if _fil is None or not _fil.is_alive():
            _fil = threading.Thread(target=_boucle, name="ouvrier-imports", daemon=True)
            _fil.start()
    return True


def signaler() -> None:
    """Un import vient d'être créé : réveille l'ouvrier sans attendre."""
    _reveil.set()


def _boucle() -> None:
    from app.catalogue.file import traiter_file
    from app.comptes.donnees import menage
    from app.imports.recalcul import recalculer_suivants
    from app.catalogue.musicbrainz import ClientMusicBrainz
    from app.historique.youtube_api import CacheSupabase, ClientYouTube, SourceYouTube
    from app.images.supabase import SourceImagesSupabase
    from app.imports.supabase import BaseSupabase, MagasinSupabase, StockageSupabase
    from app.imports.traitement import traiter_suivants
    from app.supabase_client import client_serveur

    musicbrainz = ClientMusicBrainz()   # un seul : il tient le rythme d'une requête par seconde
    client_youtube = ClientYouTube(Config.YOUTUBE_API_KEY)
    derniere_purge = 0.0
    while True:
        _reveil.clear()
        encore = False
        try:
            client = client_serveur()
            base, stockage = BaseSupabase(client), StockageSupabase(client)
            if time.monotonic() - derniere_purge > PURGE:
                derniere_purge = time.monotonic()
                SourceImagesSupabase(client).purger_cache()   # adresses Spotify de plus de 30 jours
                CacheSupabase(client).purger()                # infos YouTube de plus de 30 jours
                menage(base, stockage)
            traiter_suivants(base, stockage, MagasinSupabase(client),
                             youtube=SourceYouTube(CacheSupabase(client), client_youtube))
            recalculer_suivants(base, stockage, MagasinSupabase(client), arreter=_reveil.is_set)
            # Ensuite seulement, la file du catalogue ; elle s'arrête dès qu'un import arrive.
            encore = traiter_file(MagasinSupabase(client), musicbrainz, arreter=_reveil.is_set)
        except Exception as erreur:  # noqa: BLE001 – Supabase injoignable : on réessaie plus tard
            journal.error("ouvrier des imports : %s", type(erreur).__name__)
        if not encore:
            _reveil.wait(ATTENTE)
