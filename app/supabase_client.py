"""Connexion à Supabase côté serveur.

La clé secrète donne tous les droits sur la base : elle ne sert qu'ici, sur le
serveur, et ne doit jamais apparaître dans une page, une adresse ou un journal.
"""

from functools import lru_cache

import httpx
from supabase import Client, create_client
from supabase.lib.client_options import SyncClientOptions

from app.config import Config


class SupabaseNonConfigure(RuntimeError):
    pass


@lru_cache(maxsize=1)
def client_serveur() -> Client:
    if not Config.SUPABASE_URL or not Config.SUPABASE_SECRET_KEY:
        raise SupabaseNonConfigure(
            "SUPABASE_URL ou SUPABASE_SECRET_KEY manque dans .env (voir .env.example)."
        )
    return create_client(Config.SUPABASE_URL, Config.SUPABASE_SECRET_KEY,
                         options=SyncClientOptions(httpx_client=connexion_partagee()))


def connexion_partagee() -> httpx.Client:
    """Connexion HTTP/1.1 partagée par la base, le stockage et Auth.

    Par défaut, la bibliothèque Supabase ouvre des connexions HTTP/2. Utilisées en
    même temps par plusieurs fils (ouvrier des imports, file du catalogue, pages),
    elles se coupent (RemoteProtocolError, vu le 10/12/2026 pendant un import suivi
    depuis la page). En HTTP/1.1, chaque fil prend sa propre connexion dans la réserve.
    """
    return httpx.Client(
        http2=False,
        follow_redirects=True,
        timeout=httpx.Timeout(120, connect=10),   # 120 s : durée par défaut de la base
        limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
    )
