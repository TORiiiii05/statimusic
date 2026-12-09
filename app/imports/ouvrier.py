"""Fil de fond qui traite les imports, un à la fois.

Il démarre avec le serveur (gunicorn.conf.py) ou à la première page ouverte
(`flask run`), reprend les imports interrompus, puis attend les nouveaux.
Le serveur n'a qu'un processus (gunicorn --workers 1) : donc un seul ouvrier.
"""

import logging
import threading

from app.config import Config

journal = logging.getLogger(__name__)

ATTENTE = 60  # secondes entre deux vérifications, si personne ne signale un nouvel import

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
    from app.imports.supabase import BaseSupabase, MagasinSupabase, StockageSupabase
    from app.imports.traitement import traiter_suivants
    from app.supabase_client import client_serveur

    while True:
        _reveil.clear()
        try:
            client = client_serveur()
            traiter_suivants(BaseSupabase(client), StockageSupabase(client), MagasinSupabase(client))
        except Exception as erreur:  # noqa: BLE001 – Supabase injoignable : on réessaie plus tard
            journal.error("ouvrier des imports : %s", type(erreur).__name__)
        _reveil.wait(ATTENTE)
