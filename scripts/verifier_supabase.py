"""Vérifie que le site arrive à se connecter au projet Supabase V2.

Lancer depuis la racine du projet : python scripts\\verifier_supabase.py
N'affiche jamais les clés.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.supabase_client import SupabaseNonConfigure, client_serveur  # noqa: E402


def main():
    try:
        client = client_serveur()
        # Lire la liste des espaces de stockage demande la clé secrète :
        # si ça marche, l'adresse et la clé sont bonnes.
        espaces = client.storage.list_buckets()
    except SupabaseNonConfigure as erreur:
        print(f"Échec : {erreur}")
        return 1
    except Exception as erreur:  # noqa: BLE001
        print(f"Échec de la connexion à Supabase ({type(erreur).__name__}).")
        print("Vérifie SUPABASE_URL et SUPABASE_SECRET_KEY dans .env.")
        return 1

    print("Connexion à Supabase réussie.")
    print(f"Espaces de stockage existants : {len(espaces)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
