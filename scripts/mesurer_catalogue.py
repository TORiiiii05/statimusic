"""Mesure de fin du lot 2b, sur l'utilisateur de test. Seulement des totaux, jamais un titre.

Lancer depuis la racine du projet (la file du catalogue doit avoir traité le top 500) :
    .venv\\Scripts\\python scripts\\mesurer_catalogue.py

Critères (developpement_v2.md, lot 2b) :
1. au moins 95 % du temps d'écoute du top 500 reconnu ;
2. pochettes et photos affichées pour le top 50 des artistes (et des sons, albums) ;
3. aucune donnée Deezer stockée ;
4. adresses Spotify effacées après 30 jours ;
5. site utilisable avec Deezer et Spotify coupés.
"""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app  # noqa: E402
from app.config import Config  # noqa: E402
from app.images.supabase import SourceImagesSupabase  # noqa: E402
from app.supabase_client import client_serveur  # noqa: E402

TOP_SONS = 500
TOP_IMAGES = 50


def pages(requete_par_page):
    lignes, debut = [], 0
    while True:  # Supabase renvoie 1 000 lignes au plus par requête
        page = requete_par_page(debut, debut + 999).execute().data
        lignes += page
        if len(page) < 1000:
            return lignes
        debut += 1000


def ok(condition: bool) -> str:
    return "OK" if condition else "PAS ATTEINT"


def mesure_reconnaissance(client, uid) -> bool:
    sons = pages(lambda a, b: client.table("classements").select("element_id,secondes").eq("utilisateur_id", uid)
                 .eq("categorie", "son").order("rang").range(a, b))[:TOP_SONS]
    ids = [s["element_id"] for s in sons if s["element_id"]]
    statuts = {}
    for debut in range(0, len(ids), 100):
        for l in (client.table("file_catalogue").select("son_id,statut")
                  .in_("son_id", ids[debut:debut + 100]).execute().data):
            statuts[l["son_id"]] = l["statut"]
    total = sum(s["secondes"] for s in sons)
    trouve = sum(s["secondes"] for s in sons if statuts.get(s["element_id"]) == "trouve")
    attente = sum(1 for s in sons if statuts.get(s["element_id"]) in (None, "en_attente"))
    part = 100 * trouve / total if total else 0
    print(f"1. Top {len(sons)} des sons : {part:.1f} % du temps d'écoute reconnu "
          f"({sum(1 for v in statuts.values() if v == 'trouve')} sons trouvés"
          + (f", {attente} encore à chercher)" if attente else ")") + f" -> {ok(part >= 95 and not attente)}")
    return part >= 95 and not attente


def mesure_images(client, uid) -> bool:
    lignes = (client.table("classements").select("categorie,element_id").eq("utilisateur_id", uid)
              .lte("rang", TOP_IMAGES).execute().data)
    elements = [f"{l['categorie']}:{l['element_id']}" for l in lignes if l["element_id"]]
    web = create_app({"TESTING": True, "IMAGES_SPOTIFY": True, "IMAGES_DEEZER": True}).test_client()
    reponses = {}
    for debut in range(0, len(elements), 50):
        reponses.update(web.get("/images?e=" + ",".join(elements[debut:debut + 50])).get_json())
    atteint = True
    print(f"2. Images du top {TOP_IMAGES} :")
    for categorie in ("artiste", "son", "album"):
        les = {k: v for k, v in reponses.items() if k.startswith(categorie + ":")}
        sources = {"Cover Art Archive": 0, "Spotify": 0, "Deezer (navigateur)": 0, "gris": 0}
        for v in les.values():
            url = v.get("url", "")
            cle = ("Cover Art Archive" if "coverartarchive" in url else "Spotify" if url
                   else "Deezer (navigateur)" if "deezer" in v else "gris")
            sources[cle] += 1
        print(f"   {categorie:<8} {len(les) - sources['gris']}/{len(les)} : "
              + ", ".join(f"{n} {s}" for s, n in sources.items() if n))
        atteint &= sources["gris"] == 0
    print(f"   -> {ok(atteint)} (Deezer : image demandée par le navigateur, vérifiée à l'œil)")

    coupe = create_app({"TESTING": True, "IMAGES_SPOTIFY": False, "IMAGES_DEEZER": False}).test_client()
    page = coupe.get("/stats")
    reponse = coupe.get("/images?e=" + ",".join(elements[:50]))
    marche = page.status_code == 200 and reponse.status_code == 200 and not any(
        "deezer" in v or "scdn" in v.get("url", "") for v in reponse.get_json().values())
    print(f"5. Spotify et Deezer coupés : page Stats et images répondent, sans rien de Spotify ni Deezer "
          f"-> {ok(marche)}")
    return atteint and marche


def mesure_deezer(client) -> bool:
    colonnes = client.table("artistes").select("*").limit(1).execute().data
    interdites = {"photo_url"} & set(colonnes[0] if colonnes else {})
    traces = 0
    for table in ("sons", "albums"):
        traces += client.table(table).select("id", count="exact").ilike("pochette_url", "%dzcdn%") \
            .limit(0).execute().count or 0
    traces += client.table("cache_spotify").select("type", count="exact").ilike("image_url", "%dzcdn%") \
        .limit(0).execute().count or 0
    albums_deezer = "deezer_id" in set((client.table("albums").select("*").limit(1).execute().data or [{}])[0])
    atteint = not interdites and not traces and not albums_deezer
    print(f"3. Données Deezer stockées : {traces} adresses d'image Deezer, colonnes photo/album Deezer "
          f"{'présentes' if interdites or albums_deezer else 'absentes'} -> {ok(atteint)}")
    return atteint


def mesure_purge(client) -> bool:
    """Une fausse entrée datée de 31 jours doit disparaître à la purge (celle du fil de fond)."""
    vieux = (datetime.now(timezone.utc) - timedelta(days=31)).isoformat()
    essai = {"type": "son", "element_id": -1, "image_url": None, "cree_le": vieux}
    client.table("cache_spotify").upsert(essai, on_conflict="type,element_id").execute()
    SourceImagesSupabase(client).purger_cache()
    reste = client.table("cache_spotify").select("type").eq("element_id", -1).execute().data
    plus_vieux = (client.table("cache_spotify").select("cree_le").order("cree_le").limit(1).execute().data)
    print(f"4. Cache Spotify : entrée de 31 jours {'effacée' if not reste else 'TOUJOURS LÀ'} par la purge "
          f"-> {ok(not reste)}")
    if plus_vieux:
        age = datetime.now(timezone.utc) - datetime.fromisoformat(plus_vieux[0]["cree_le"])
        print(f"   plus vieille adresse gardée : {age.days} jours")
    return not reste


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if not Config.OUTILS_DEV or not Config.UTILISATEUR_TEST_ID:
        print("Échec : OUTILS_DEV=1 et UTILISATEUR_TEST_ID doivent être remplis dans .env.")
        return 1
    client = client_serveur()
    resultats = [mesure_reconnaissance(client, Config.UTILISATEUR_TEST_ID),
                 mesure_images(client, Config.UTILISATEUR_TEST_ID),
                 mesure_deezer(client), mesure_purge(client)]
    print("Lot 2b :", "tous les critères mesurés sont atteints." if all(resultats) else "critère(s) pas atteint(s).")
    return 0 if all(resultats) else 1


if __name__ == "__main__":
    sys.exit(main())
