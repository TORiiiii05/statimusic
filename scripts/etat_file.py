"""Où en est la file d'attente du catalogue ? Seulement des totaux, jamais un titre.

Lancer depuis la racine du projet :
    .venv\\Scripts\\python scripts\\etat_file.py

« Temps d'écoute » : la priorité de chaque son (ses secondes d'écoute dans l'import
qui l'a le plus écouté) ; la part trouvée est celle du critère du lot 2b. La recherche elle-même
tourne dans le serveur (flask run), pas dans ce script.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Config  # noqa: E402
from app.supabase_client import client_serveur  # noqa: E402

STATUTS = ["en_attente", "trouve", "introuvable", "erreur"]


def lire_tout(client) -> list[dict]:
    lignes, debut = [], 0
    while True:  # par pages : Supabase renvoie 1 000 lignes au plus par requête
        page = (client.table("file_catalogue").select("statut,priorite")
                .order("priorite", desc=True).order("son_id").range(debut, debut + 999).execute().data)
        lignes += page
        if len(page) < 1000:
            return lignes
        debut += 1000


def part(trouves: list[dict], tous: list[dict]) -> str:
    total = sum(l["priorite"] for l in tous)
    return f"{100 * sum(l['priorite'] for l in trouves) / total:.1f} %" if total else "-"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if not Config.OUTILS_DEV:
        print("Échec : OUTILS_DEV=1 doit être rempli dans .env.")
        return 1
    lignes = lire_tout(client_serveur())
    if not lignes:
        print("La file est vide.")
        return 0
    print(f"{len(lignes)} sons dans la file :")
    for statut in STATUTS:
        nombre = sum(l["statut"] == statut for l in lignes)
        print(f"  {statut:<12} {nombre:>7}")
    for taille in (50, 500, len(lignes)):
        haut = lignes[:taille]
        if all(l["statut"] != "en_attente" for l in haut):
            libelle = f"top {taille}" if taille < len(lignes) else "tous les sons"
            print(f"Temps d'écoute reconnu, {libelle} : "
                  f"{part([l for l in haut if l['statut'] == 'trouve'], haut)}")
    reste = sum(l["statut"] == "en_attente" for l in lignes)
    if reste:
        print(f"Encore {reste} sons à chercher : environ {reste * 2.5 / 60:.0f} min "
              f"(un son toutes les 2 à 3 s), serveur allumé.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
