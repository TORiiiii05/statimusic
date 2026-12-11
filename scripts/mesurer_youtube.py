"""Mesure de la détection musique YouTube sur tes 200 vidéos étiquetées (lot 4b, développement).

Lancer depuis la racine du projet, après l'étiquetage (scripts\\etiqueter_youtube.py) :
    .venv\\Scripts\\python scripts\\mesurer_youtube.py C:\\Users\\<toi>\\Downloads\\etiquettes_youtube.json
Ajoute --details pour voir aussi les titres des vidéos mal classées.

Ce que fait le script :
1. demande à l'API YouTube les infos des vidéos étiquetées (YOUTUBE_API_KEY, 4 unités de quota) ;
2. regarde le catalogue commun du projet de développement (couche 3), si Supabase est configuré ;
3. applique les mêmes couches que le site, puis compare avec tes réponses :
   sons ratés (musique écartée) et vidéos non musicales gardées, couche par couche ;
4. affiche les points des indices (couche 4) selon tes réponses, pour régler le seuil.

Sans --details, n'affiche que des totaux. Rien n'est enregistré.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from app.config import Config  # noqa: E402
from app.historique import regles, youtube, youtube_musique  # noqa: E402
from app.historique.youtube_api import CacheMemoire, ClientYouTube, SourceYouTube  # noqa: E402


def catalogue():
    """Catalogue commun du projet de développement, ou None (couche 3 alors non mesurée)."""
    if not (Config.SUPABASE_URL and Config.SUPABASE_SECRET_KEY):
        return None
    from app.imports.supabase import MagasinSupabase
    from app.supabase_client import client_serveur

    return MagasinSupabase(client_serveur())


def pourcent(n: int, total: int) -> str:
    return f"{n}/{total} ({n / total:.0%})" if total else "0/0"


def main() -> int:
    parametres = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parametres.add_argument("etiquettes", type=Path, help="etiquettes_youtube.json téléchargé depuis la page")
    parametres.add_argument("--details", action="store_true", help="affiche les titres des vidéos mal classées")
    options = parametres.parse_args()
    if not options.etiquettes.is_file():
        print("Échec : fichier introuvable.")
        return 1
    videos = [v for v in json.loads(options.etiquettes.read_text(encoding="utf-8")) if v.get("musique") is not None]
    if not videos:
        print("Échec : aucune vidéo étiquetée « Musique » ou « Pas musique ».")
        return 1
    if not Config.YOUTUBE_API_KEY:
        print("Attention : pas de YOUTUBE_API_KEY dans .env, la couche 4 ne peut pas être mesurée.")

    infos, bilan = SourceYouTube(CacheMemoire(), ClientYouTube(Config.YOUTUBE_API_KEY)).infos(
        [v["video_id"] for v in videos])
    if bilan.quota_epuise:
        print("Attention : l'API YouTube a refusé (quota épuisé ou clé refusée).")
    magasin = catalogue()
    exceptions = regles.ARTISTES_AVEC_VIRGULE | (magasin.noms_avec_virgule() if magasin else set())

    couches = {}
    for v in videos:
        couches[v["video_id"]] = youtube_musique.couche_sans_catalogue(
            v["plateforme"], v["titre"], v["chaine"], infos.get(v["video_id"]))
    if magasin is not None:
        restantes = [v for v in videos if couches[v["video_id"]] is None]
        cles = {v["video_id"]: regles.cle_son(*reversed(youtube.artiste_et_titre(v["titre"], v["chaine"])),
                                              exceptions) for v in restantes}
        par_video = magasin.ids_par_identifiants("youtube", sorted(cles))
        par_cle = magasin.ids_par_cles("sons", sorted(set(cles.values())))
        for video_id, cle in cles.items():
            if video_id in par_video or cle in par_cle:
                couches[video_id] = "catalogue"
    else:
        print("Couche 3 (catalogue) non mesurée : Supabase n'est pas configuré.")

    musique = [v for v in videos if v["musique"]]
    autres = [v for v in videos if not v["musique"]]
    ratees = [v for v in musique if couches[v["video_id"]] is None]
    gardees_a_tort = [v for v in autres if couches[v["video_id"]] is not None]
    vues = lambda liste: sum(v.get("vues", 1) for v in liste)  # noqa: E731

    print(f"\nVidéos étiquetées : {len(videos)} ({len(musique)} musique, {len(autres)} pas musique)")
    print(f"Musique reconnue      : {pourcent(len(musique) - len(ratees), len(musique))} des vidéos, "
          f"{pourcent(vues(musique) - vues(ratees), vues(musique))} des vues")
    print(f"Pas musique gardée    : {pourcent(len(gardees_a_tort), len(autres))} des vidéos, "
          f"{pourcent(vues(gardees_a_tort), vues(autres))} des vues")

    print("\nCouche par couche (vidéos gardées : justes / à tort) :")
    for couche in youtube_musique.COUCHES:
        justes = sum(1 for v in musique if couches[v["video_id"]] == couche)
        faux = sum(1 for v in autres if couches[v["video_id"]] == couche)
        print(f"  {couche:<14} {justes:>4} / {faux}")

    print("\nCouche 4, points des indices des vidéos que les couches 1 à 3 n'ont pas reconnues "
          f"(seuil actuel : {youtube_musique.SEUIL_INDICES}) :")
    tableau = Counter()
    for v in videos:
        if couches[v["video_id"]] in (None, "indices"):
            tableau[(youtube_musique.points_indices(v["titre"], infos.get(v["video_id"])), v["musique"])] += 1
    print("  points   musique   pas musique")
    for points in range(7):
        print(f"  {points:>6} {tableau[(points, True)]:>9} {tableau[(points, False)]:>13}")
    sans_infos = sum(1 for v in videos if infos.get(v["video_id"]) is None or infos[v["video_id"]].duree is None)
    print(f"  (vidéos sans infos de l'API : {sans_infos})")

    if options.details:
        print("\nSons ratés :")
        for v in ratees:
            i = infos.get(v["video_id"])
            print(f"  - {v['titre']} | {v['chaine']} | {i}")
        print("\nPas musique gardée à tort :")
        for v in gardees_a_tort:
            print(f"  - [{couches[v['video_id']]}] {v['titre']} | {v['chaine']} | {infos.get(v['video_id'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
