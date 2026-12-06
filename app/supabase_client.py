"""Connexion à Supabase côté serveur.

La clé secrète donne tous les droits sur la base : elle ne sert qu'ici, sur le
serveur, et ne doit jamais apparaître dans une page, une adresse ou un journal.
"""

from functools import lru_cache

from supabase import Client, create_client

from app.config import Config


class SupabaseNonConfigure(RuntimeError):
    pass


@lru_cache(maxsize=1)
def client_serveur() -> Client:
    if not Config.SUPABASE_URL or not Config.SUPABASE_SECRET_KEY:
        raise SupabaseNonConfigure(
            "SUPABASE_URL ou SUPABASE_SECRET_KEY manque dans .env (voir .env.example)."
        )
    return create_client(Config.SUPABASE_URL, Config.SUPABASE_SECRET_KEY)
