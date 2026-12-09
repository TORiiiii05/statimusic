"""Efface les données de test du projet Supabase de développement (lots 2 et 2b).

Lancer depuis la racine du projet :
    .venv\\Scripts\\python scripts\\effacer_donnees_test.py

Efface :
- tout ce qui appartient à l'utilisateur de test : exports envoyés, historique,
  fichiers de travail, imports, résumé et classements ;
- les exports envoyés sur /dev/import dont l'import n'a jamais été lancé ;
- tout le catalogue commun : sons, artistes, albums, identifiants et liens
  (avec eux, la file d'attente du catalogue) ;
- le cache Spotify, s'il existe déjà (lot 2b).

Pourquoi tout le catalogue : un import y laisse des traces de l'historique importé
(sons créés, ISRC et liens) qu'on ne peut pas trier de façon sûre. Vider entièrement
efface à coup sûr les sons de ton vrai historique et les entrées du faux export
(« Ciel, Mon Mari », « Dimanche »…). Le catalogue se remplit ensuite de nouveau
au fil des imports.

Demande OUTILS_DEV=1 et UTILISATEUR_TEST_ID dans .env : projet de développement seulement.
"""

import sys
from pathlib import Path

from postgrest.exceptions import APIError

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from app.config import Config  # noqa: E402
from app.comptes.donnees import vider_utilisateur  # noqa: E402
from app.imports.traitement import ESPACE_EXPORTS  # noqa: E402
from app.supabase_client import client_serveur  # noqa: E402

TRANCHE = 5000   # lignes effacées par requête


def vider_table(client, table: str) -> int:
    """Efface toutes les lignes, par tranches d'identifiants. Renvoie leur nombre."""
    nombre = client.table(table).select("id", count="exact").limit(0).execute().count or 0
    dernier = client.table(table).select("id").order("id", desc=True).limit(1).execute().data
    if dernier:
        for debut in range(0, dernier[0]["id"] + 1, TRANCHE):
            client.table(table).delete().gte("id", debut).lt("id", debut + TRANCHE).execute()
    return nombre


def main() -> int:
    if not Config.OUTILS_DEV or not Config.UTILISATEUR_TEST_ID:
        print("Échec : OUTILS_DEV=1 et UTILISATEUR_TEST_ID doivent être remplis dans .env.")
        return 1
    reponse = input("Effacer les données de l'utilisateur de test et tout le catalogue ? (oui/non) ")
    if reponse.strip().lower() != "oui":
        print("Rien n'a été effacé.")
        return 1

    client = client_serveur()
    vider_utilisateur(client, Config.UTILISATEUR_TEST_ID)
    print("Utilisateur de test vidé : exports, historique, fichiers de travail, imports, résultats.")
    # Envois abandonnés sur /dev/import (fichier envoyé, import jamais lancé).
    exports = client.storage.from_(ESPACE_EXPORTS)
    oublies = [f["name"] for f in exports.list("", {"limit": 1000}) if f.get("id")]
    if oublies:
        exports.remove(oublies)
    print(f"  exports abandonnés : {len(oublies)} effacés")
    # Sons d'abord : leurs identifiants et liens partent avec eux.
    for table in ("sons", "albums", "artistes"):
        print(f"  {table} : {vider_table(client, table)} lignes effacées")
    restes = {t: client.table(t).select("son_id", count="exact").limit(0).execute().count
              for t in ("sons_identifiants", "sons_artistes", "sons_albums")}
    print(f"  identifiants et liens restants : {sum(restes.values())}")
    try:
        cache = client.table("cache_spotify").delete().neq("type", "").execute().data
        print(f"  cache Spotify : {len(cache)} lignes effacées")
    except APIError:
        pass   # table pas encore créée (avant 0002_lot2b.sql)
    print("Catalogue vidé. Il se remplit de nouveau au fil des imports.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
