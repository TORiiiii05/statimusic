"""Mesures du lot 5d sur l'utilisateur de test. Seulement des totaux et des durées, jamais un titre.

Lancer depuis la racine du projet :
    .venv\\Scripts\\python scripts\\mesurer_images.py [--avant]

1. Images au premier affichage : le cache Spotify des éléments du top 50 (artistes, sons,
   albums) est vidé, puis la page Stats est simulée : demandes de 50 éléments au plus,
   envoyées ensemble, comme le navigateur. On mesure l'arrivée des images des podiums
   et de toutes les images. Avec --avant : code d'avant le lot 5d (podiums dans la première
   demande, types cherchés l'un après l'autre), lu dans git (HEAD), pour comparer.
   Sans --avant : code du lot 5d, puis le cache rempli à la fin de l'import (recherche.preparer)
   et l'affichage qui suit.
   Le cache Spotify est seulement une copie de 30 jours : le vider ne perd rien.
2. Sons écoutés seulement sur YouTube (aucun ISRC, ni identifiant Deezer ou Spotify) dans
   le top 500 : combien sont trouvés par MusicBrainz, combien restent sans pochette.
"""

import importlib.util
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from app.config import Config  # noqa: E402
from app.images import recherche  # noqa: E402
from app.images.spotify import ClientSpotify  # noqa: E402
from app.images.supabase import SourceImagesSupabase  # noqa: E402
from app.supabase_client import client_serveur  # noqa: E402

TOP_IMAGES = 50
PODIUM = 3
TOP_SONS = 500
GROUPE = 50


def recherche_d_avant():
    """app/images/recherche.py tel qu'avant le lot 5d (dernier commit)."""
    code = subprocess.run(["git", "show", "HEAD:app/images/recherche.py"], cwd=RACINE,
                          capture_output=True, check=True).stdout.decode("utf-8")
    spec = importlib.util.spec_from_loader("recherche_avant", loader=None)
    module = importlib.util.module_from_spec(spec)
    exec(compile(code, "recherche_avant.py", "exec"), module.__dict__)
    return module


def elements_du_top(client, uid):
    lignes = (client.table("classements").select("categorie,element_id,rang").eq("utilisateur_id", uid)
              .in_("categorie", ["artiste", "son", "album"]).lte("rang", TOP_IMAGES).order("rang")
              .execute().data)
    tous = [(l["categorie"], l["element_id"]) for l in lignes if l["element_id"]]
    podiums = [(l["categorie"], l["element_id"]) for l in lignes if l["element_id"] and l["rang"] <= PODIUM]
    return tous, podiums


def vider_cache(client, elements):
    for type_ in ("artiste", "son", "album"):
        ids = [i for t, i in elements if t == type_]
        if ids:
            client.table("cache_spotify").delete().eq("type", type_).in_("element_id", ids).execute()


def page_stats(module, demandes, source, spotify):
    """Demandes envoyées ensemble (le serveur en traite 4 à la fois). Renvoie le moment
    d'arrivée de chaque demande (secondes) et le nombre d'images trouvées."""
    debut = time.monotonic()

    def une(elements):
        reponses = module.chercher(elements, source, spotify, deezer=True)
        return time.monotonic() - debut, sum(1 for r in reponses.values() if r.get("url"))

    with ThreadPoolExecutor(max_workers=4) as groupe:
        return list(groupe.map(une, demandes))


def mesure_premier_affichage(client, uid, avant: bool):
    source = SourceImagesSupabase(client)
    spotify = ClientSpotify(Config.SPOTIFY_CLIENT_ID, Config.SPOTIFY_CLIENT_SECRET)
    tous, podiums = elements_du_top(client, uid)
    vider_cache(client, tous)
    if avant:
        module = recherche_d_avant()
        demandes = [tous[d:d + GROUPE] for d in range(0, len(tous), GROUPE)]
        # Le navigateur envoyait les éléments dans l'ordre de la page : podiums dans la première demande.
        arrivees = page_stats(module, demandes, source, spotify)
        podium = max(t for (t, _), d in zip(arrivees, demandes) if set(d) & set(podiums))
        print(f"1. Avant le lot 5d, cache vide : {len(tous)} éléments, podiums en {podium:.1f} s, "
              f"tout en {max(t for t, _ in arrivees):.1f} s ({sum(n for _, n in arrivees)} images Spotify ou CAA)")
        return
    reste = [e for e in tous if e not in podiums]
    demandes = [podiums] + [reste[d:d + GROUPE] for d in range(0, len(reste), GROUPE)]
    arrivees = page_stats(recherche, demandes, source, spotify)
    print(f"1. Lot 5d, cache vide : {len(tous)} éléments, podiums en {arrivees[0][0]:.1f} s, "
          f"tout en {max(t for t, _ in arrivees):.1f} s ({sum(n for _, n in arrivees)} images Spotify ou CAA)")
    vider_cache(client, tous)
    debut = time.monotonic()
    recherche.preparer(tous, source, spotify)
    print(f"   Cache rempli à la fin de l'import (arrière-plan) : {time.monotonic() - debut:.1f} s")
    arrivees = page_stats(recherche, demandes, source, spotify)
    print(f"   Puis premier affichage : podiums en {arrivees[0][0]:.1f} s, "
          f"tout en {max(t for t, _ in arrivees):.1f} s")


def mesure_youtube_seul(client, uid):
    sons = (client.table("classements").select("element_id").eq("utilisateur_id", uid)
            .eq("categorie", "son").lte("rang", TOP_SONS).execute().data)
    ids = [s["element_id"] for s in sons if s["element_id"]]
    types, statuts, pochettes = {}, {}, set()
    for d in range(0, len(ids), 100):
        paquet = ids[d:d + 100]
        for l in client.table("sons_identifiants").select("son_id,type").in_("son_id", paquet).execute().data:
            types.setdefault(l["son_id"], set()).add(l["type"])
        for l in client.table("file_catalogue").select("son_id,statut").in_("son_id", paquet).execute().data:
            statuts[l["son_id"]] = l["statut"]
        pochettes |= {l["id"] for l in client.table("sons").select("id").in_("id", paquet)
                      .not_.is_("pochette_url", "null").execute().data}
        pochettes |= {l["element_id"] for l in client.table("cache_spotify").select("element_id")
                      .eq("type", "son").in_("element_id", paquet).not_.is_("image_url", "null").execute().data}
    for nom, groupe in (("seulement YouTube", [i for i in ids if types.get(i, set()) <= {"youtube"}]),
                        ("autres", [i for i in ids if not types.get(i, set()) <= {"youtube"}])):
        traites = [i for i in groupe if statuts.get(i) in ("trouve", "introuvable")]
        trouves = sum(statuts.get(i) == "trouve" for i in traites)
        sans = sum(i not in pochettes for i in groupe)
        print(f"2. Top {TOP_SONS}, sons {nom} : {len(groupe)}, déjà cherchés {len(traites)}, "
              f"dont trouvés par MusicBrainz {trouves} ; sans pochette (CAA ni Spotify) : {sans}")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if not Config.OUTILS_DEV or not Config.UTILISATEUR_TEST_ID:
        print("Échec : OUTILS_DEV=1 et UTILISATEUR_TEST_ID doivent être remplis dans .env.")
        return 1
    client = client_serveur()
    mesure_premier_affichage(client, Config.UTILISATEUR_TEST_ID, "--avant" in sys.argv)
    if "--avant" not in sys.argv:
        mesure_youtube_seul(client, Config.UTILISATEUR_TEST_ID)
    return 0


if __name__ == "__main__":
    sys.exit(main())
