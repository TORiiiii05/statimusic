"""Import du faux export Deezer dans Supabase, pour l'utilisateur de test (lot 2, développement).

Lancer depuis la racine du projet :
    .venv\\Scripts\\python scripts\\importer_test.py            envoie le faux export et l'importe
    .venv\\Scripts\\python scripts\\importer_test.py --lent     pareil, avec une pause d'une seconde
                                                             par morceau : le temps de couper (Ctrl+C)
    .venv\\Scripts\\python scripts\\importer_test.py --reprendre  reprend un import coupé, sans rien envoyer
    .venv\\Scripts\\python scripts\\importer_test.py --vider      efface d'abord l'historique, les imports
                                                             et les résultats de l'utilisateur de test

Seulement le faux export de tests/donnees (aucune donnée personnelle).
Demande OUTILS_DEV=1 et UTILISATEUR_TEST_ID dans .env. Ne pas lancer `flask run`
en même temps : son ouvrier prendrait aussi l'import.
"""

import argparse
import logging
import sys
import time
import uuid
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from app.config import Config  # noqa: E402
from app.dev import preparer_faux_export  # noqa: E402
from app.historique import deezer  # noqa: E402
from app.imports.supabase import BaseSupabase, MagasinSupabase, StockageSupabase  # noqa: E402
from app.imports.traitement import (  # noqa: E402
    ESPACE_EXPORTS, ESPACE_HISTORIQUES, chemin_historique, traiter_suivants,
)
from app.supabase_client import client_serveur  # noqa: E402

EXPORT = RACINE / "tests" / "donnees" / "export_deezer_test.xlsx"
TYPE_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def envoyer(client) -> str:
    chemin = f"{Config.UTILISATEUR_TEST_ID}/{uuid.uuid4()}.xlsx"
    client.storage.from_(ESPACE_EXPORTS).upload(chemin, EXPORT.read_bytes(), {"content-type": TYPE_XLSX})
    imp = client.table("imports").insert({
        "utilisateur_id": Config.UTILISATEUR_TEST_ID, "plateforme": deezer.PLATEFORME,
        "chemin_export": chemin,
    }).execute().data[0]
    return imp["id"]


def vider(client) -> None:
    """Efface ce qui appartient à l'utilisateur de test (le catalogue commun reste)."""
    uid = Config.UTILISATEUR_TEST_ID
    imports = client.table("imports").select("chemin_export").eq("utilisateur_id", uid).execute().data
    exports = [i["chemin_export"] for i in imports if i["chemin_export"]]
    if exports:
        client.storage.from_(ESPACE_EXPORTS).remove(exports)
    client.storage.from_(ESPACE_HISTORIQUES).remove([chemin_historique(uid)])
    for table in ("classements", "resumes", "imports"):
        client.table(table).delete().eq("utilisateur_id", uid).execute()
    print("Utilisateur de test vidé : historique, imports et résultats effacés.")


def bilan(client) -> None:
    imports = (client.table("imports").select("id,statut,etape,avancement,erreur")
               .eq("utilisateur_id", Config.UTILISATEUR_TEST_ID)
               .order("cree_le", desc=True).limit(1).execute().data)
    if not imports:
        print("Aucun import pour l'utilisateur de test.")
        return
    imp = imports[0]
    av = imp["avancement"]
    print(f"\nDernier import : {imp['statut']} (étape {imp['etape']})")
    if imp["erreur"]:
        print(f"  erreur : {imp['erreur']}")
    print(f"  lignes lues {av.get('lues')}, gardées {av.get('gardees')}, doublons retirés {av.get('doublons')}")
    cat = av.get("catalogue", {})
    print(f"  sons {cat.get('sons')}, déjà dans le catalogue {cat.get('sons_trouves')}")
    resume = (client.table("resumes").select("*")
              .eq("utilisateur_id", Config.UTILISATEUR_TEST_ID).execute().data)
    if resume:
        r = resume[0]
        print(f"Résumé : {r['secondes']} s en {r['jours']} jours, {r['nb_ecoutes']} écoutes, "
              f"{r['nb_artistes']} artistes, {r['nb_sons']} sons")
    nb = (client.table("classements").select("rang", count="exact")
          .eq("utilisateur_id", Config.UTILISATEUR_TEST_ID).limit(0).execute().count)
    print(f"Classements : {nb} lignes")


def main() -> int:
    parametres = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parametres.add_argument("--lent", action="store_true")
    parametres.add_argument("--reprendre", action="store_true")
    parametres.add_argument("--vider", action="store_true")
    options = parametres.parse_args()

    if not Config.OUTILS_DEV or not Config.UTILISATEUR_TEST_ID:
        print("Échec : OUTILS_DEV=1 et UTILISATEUR_TEST_ID doivent être remplis dans .env.")
        return 1
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S",
                        stream=sys.stdout)
    for bavard in ("httpx", "httpcore", "hpack"):
        logging.getLogger(bavard).setLevel(logging.WARNING)

    client = client_serveur()
    if options.vider:
        vider(client)
    if not options.reprendre:
        preparer_faux_export(MagasinSupabase(client))  # « Ciel, Mon Mari » : un seul artiste
        envoyer(client)
        print("Faux export envoyé, import créé.")

    stockage = StockageSupabase(client)
    if options.lent:
        deposer = stockage.deposer

        def deposer_lentement(espace, chemin, contenu):
            deposer(espace, chemin, contenu)
            if "morceau_" in chemin:
                print(f"  morceau {chemin[-13:-8]} déposé")
                time.sleep(1)

        stockage.deposer = deposer_lentement

    debut = time.perf_counter()
    try:
        traiter_suivants(BaseSupabase(client), stockage, MagasinSupabase(client), taille_morceau=10)
    except KeyboardInterrupt:
        print("\nCoupé ! L'import est resté « en cours ». Relance avec --reprendre.")
        return 1
    print(f"Fini en {time.perf_counter() - debut:.1f} s.")
    bilan(client)
    return 0


if __name__ == "__main__":
    sys.exit(main())
