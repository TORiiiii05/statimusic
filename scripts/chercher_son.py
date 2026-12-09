"""Cherche un son dans MusicBrainz et Cover Art Archive, sans rien écrire dans la base.

Lancer depuis la racine du projet :
    .venv\\Scripts\\python scripts\\chercher_son.py "Get Lucky" "Daft Punk" --duree 369
    .venv\\Scripts\\python scripts\\chercher_son.py "Get Lucky" "Daft Punk" --isrc USQX91300108

--duree : durée d'écoute habituelle en secondes (la « durée de référence »).
Sans --duree, la règle de la longue traîne s'applique avec --ecoute-max.
Seuls un titre, un artiste et un ISRC partent vers MusicBrainz.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.catalogue.correspondance import SonACherche  # noqa: E402
from app.catalogue.musicbrainz import ClientMusicBrainz  # noqa: E402
from app.historique import regles  # noqa: E402


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Cherche un son dans MusicBrainz.")
    p.add_argument("titre")
    p.add_argument("artistes", help="un ou plusieurs artistes, séparés par des virgules")
    p.add_argument("--isrc", action="append", default=[])
    p.add_argument("--album")
    p.add_argument("--duree", type=int, help="durée de référence, en secondes")
    p.add_argument("--ecoute-max", type=int, help="écoute la plus longue, en secondes")
    args = p.parse_args()

    son = SonACherche(
        titre=regles.nettoyer_titre(args.titre), artistes=regles.separer_artistes(args.artistes),
        isrcs=args.isrc, album=args.album, duree_reference_s=args.duree, ecoute_max_s=args.ecoute_max,
    )
    mb = ClientMusicBrainz()
    trouve = mb.chercher(son)
    if trouve is None:
        print("Pas trouvé dans MusicBrainz.")
        return 1
    print(f"Trouvé ({trouve.methode}) : « {trouve.titre} », {trouve.duree_s} s, sorti le {trouve.date_sortie}")
    print(f"  MusicBrainz : https://musicbrainz.org/recording/{trouve.recording_id}")
    if trouve.sortie:
        print(f"  Album : « {trouve.sortie.titre} » ({trouve.sortie.date})")
    print(f"  Pochette : {mb.pochette(trouve.sortie) or 'aucune'}")
    for artiste in trouve.artistes:
        spotify, deezer = mb.identifiants_artiste(artiste.id)
        print(f"  Artiste « {artiste.nom} » : Spotify {spotify or '-'}, Deezer {deezer or '-'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
