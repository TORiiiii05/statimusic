"""Accès à Supabase pour les pages : comptes, imports, stockage, catalogue.

Sur le site : Supabase avec la clé secrète (serveur seulement). Les tests posent
leurs simulations dans app.extensions (« comptes », « base », « stockage »,
« magasin ») : aucune connexion à Supabase.
"""

from flask import current_app


def _ou_supabase(nom, fabrique):
    objet = current_app.extensions.get(nom)
    if objet is None:
        from app.supabase_client import client_serveur

        objet = fabrique(client_serveur())
    return objet


def comptes():
    from app.comptes.supabase import ComptesSupabase

    return _ou_supabase("comptes", lambda c: ComptesSupabase(
        c, current_app.config["SUPABASE_URL"], current_app.config["SUPABASE_PUBLISHABLE_KEY"]))


def base():
    from app.imports.supabase import BaseSupabase

    return _ou_supabase("base", BaseSupabase)


def stockage():
    from app.imports.supabase import StockageSupabase

    return _ou_supabase("stockage", StockageSupabase)


def magasin():
    from app.imports.supabase import MagasinSupabase

    return _ou_supabase("magasin", MagasinSupabase)


def amis():
    from app.amis.supabase import AmisSupabase

    return _ou_supabase("amis", AmisSupabase)


def client_stockage():
    """Client Supabase brut, pour les autorisations d'envoi (tests : « supabase_envoi »)."""
    client = current_app.extensions.get("supabase_envoi")
    if client is None:
        from app.supabase_client import client_serveur

        client = client_serveur()
    return client
