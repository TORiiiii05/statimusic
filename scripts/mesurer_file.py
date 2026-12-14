"""Vitesse de la file du catalogue (lot 5d) : sons traités par minute, requêtes MusicBrainz.
Seulement des totaux, jamais un titre.

Lancer depuis la racine du projet, serveur du site arrêté (sinon deux programmes
interrogent MusicBrainz en même temps et la mesure est faussée) :
    .venv\\Scripts\\python scripts\\mesurer_file.py [minutes] [--sans-groupe]

Le script fait le vrai travail de la file (les sons trouvés sont rangés dans le catalogue,
comme le ferait le serveur), pendant la durée donnée (5 minutes par défaut).
--sans-groupe : sans la recherche groupée des ISRC, pour comparer avec la vitesse d'avant.
"""

import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.catalogue import file  # noqa: E402
from app.catalogue.musicbrainz import ClientMusicBrainz  # noqa: E402
from app.imports.supabase import MagasinSupabase  # noqa: E402
from app.supabase_client import client_serveur  # noqa: E402


class SessionComptee:
    """Session HTTP qui compte les requêtes par site et les refus de MusicBrainz."""

    def __init__(self):
        import requests

        self.session = requests.Session()
        self.requetes = Counter()
        self.refus = 0
        self.groupees = 0

    def get(self, adresse, **options):
        site = "musicbrainz" if "musicbrainz.org" in adresse else "coverartarchive"
        self.requetes[site] += 1
        if " OR " in str((options.get("params") or {}).get("query", "")):
            self.groupees += 1
        reponse = self.session.get(adresse, **options)
        if site == "musicbrainz" and reponse.status_code in (429, 500, 502, 503, 504):
            self.refus += 1
        return reponse


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    arguments = [a for a in sys.argv[1:] if not a.startswith("--")]
    minutes = float(arguments[0]) if arguments else 5
    session = SessionComptee()
    client = ClientMusicBrainz(session=session)
    if "--sans-groupe" in sys.argv:
        client.prechercher_isrcs = None   # traiter_file passe alors directement aux sons
    magasin = MagasinSupabase(client_serveur())
    bilan = file.Bilan()
    debut = time.monotonic()
    fin = debut + minutes * 60
    file.traiter_file(magasin, client, arreter=lambda: time.monotonic() > fin, bilan=bilan)
    duree = (time.monotonic() - debut) / 60
    traites = bilan.trouves + bilan.introuvables + bilan.erreurs
    print(f"Durée : {duree:.1f} min")
    print(f"Sons traités : {traites} ({bilan.trouves} trouvés, {bilan.introuvables} introuvables, "
          f"{bilan.erreurs} erreurs), soit {traites / duree:.1f} sons/min")
    mb = session.requetes["musicbrainz"]
    print(f"Requêtes MusicBrainz : {mb} ({mb / duree:.1f}/min, {mb / max(traites, 1):.2f} par son), "
          f"dont {session.refus} refusées et {session.groupees} groupées")
    print(f"Vérifications Cover Art Archive : {session.requetes['coverartarchive']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
