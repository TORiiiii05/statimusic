"""Vérifie les règles d'accès (RLS) du projet Supabase V2.

Lancer depuis la racine du projet : python scripts\\verifier_rls.py
À relancer après chaque fichier SQL collé dans Supabase.

1. Avec la clé secrète (serveur) : les tables et les espaces de stockage existent,
   et les espaces sont privés.
2. Avec la clé publique seule (ce qu'a un navigateur) : on ne lit rien, on
   n'écrit rien, dans aucune table ni aucun espace de stockage.
N'affiche jamais les clés ni le contenu des tables.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from postgrest.exceptions import APIError  # noqa: E402
from supabase import create_client  # noqa: E402

from app.config import Config  # noqa: E402

TABLES = [
    "imports", "artistes", "albums", "sons", "sons_identifiants",
    "sons_artistes", "sons_albums", "resumes", "classements",
    "file_catalogue", "cache_spotify",   # lot 2b
]
ESPACES = ["exports", "historiques"]
REFUS = {"42501", "PGRST301", "401", "403"}  # droits refusés


def verifier_serveur(problemes):
    serveur = create_client(Config.SUPABASE_URL, Config.SUPABASE_SECRET_KEY)
    for table in TABLES:
        try:
            serveur.table(table).select("*", count="exact").limit(0).execute()
        except APIError as erreur:
            problemes.append(f"table {table} introuvable avec la clé secrète ({erreur.code})")
    espaces = {e.id: e for e in serveur.storage.list_buckets()}
    for nom in ESPACES:
        if nom not in espaces:
            problemes.append(f"espace de stockage {nom} introuvable")
        elif espaces[nom].public:
            problemes.append(f"espace de stockage {nom} PUBLIC")


def verifier_visiteur(problemes):
    visiteur = create_client(Config.SUPABASE_URL, Config.SUPABASE_PUBLISHABLE_KEY)
    for table in TABLES:
        try:
            lignes = visiteur.table(table).select("*").limit(1).execute().data
            if lignes:
                problemes.append(f"{table} : le visiteur LIT des lignes")
        except APIError as erreur:
            if str(erreur.code) not in REFUS:
                problemes.append(f"{table} : lecture refusée pour une raison inattendue ({erreur.code})")
        try:
            visiteur.table(table).insert({}).execute()
            problemes.append(f"{table} : le visiteur ÉCRIT")
        except APIError as erreur:
            if str(erreur.code) not in REFUS:
                problemes.append(f"{table} : écriture refusée pour une raison inattendue ({erreur.code})")

    for nom in ESPACES:
        espace = visiteur.storage.from_(nom)
        try:
            if espace.list():
                problemes.append(f"espace {nom} : le visiteur VOIT des fichiers")
        except Exception:  # noqa: BLE001 – refus attendu
            pass
        try:
            espace.upload("verification-rls/essai.txt", b"essai")
            problemes.append(f"espace {nom} : le visiteur ENVOIE un fichier")
        except Exception:  # noqa: BLE001 – refus attendu
            pass


def main():
    if not (Config.SUPABASE_URL and Config.SUPABASE_SECRET_KEY and Config.SUPABASE_PUBLISHABLE_KEY):
        print("Échec : SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY ou SUPABASE_SECRET_KEY manque dans .env.")
        return 1
    problemes = []
    verifier_serveur(problemes)
    verifier_visiteur(problemes)
    if problemes:
        print("Problèmes trouvés :")
        for probleme in problemes:
            print(f"  - {probleme}")
        return 1
    print(f"OK : {len(TABLES)} tables et {len(ESPACES)} espaces de stockage.")
    print("Avec la clé publique seule : aucune lecture, aucune écriture.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
