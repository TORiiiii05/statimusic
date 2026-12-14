"""Mesures des filtres sur le vrai historique de l'utilisateur de test (lot 5b, développement).

Lancer depuis la racine du projet, après un import (scripts\\mesurer_import.py) :
    .venv\\Scripts\\python scripts\\mesurer_filtres.py

Pour plusieurs filtres : durée d'un nouveau filtre (téléchargement de l'historique, calcul,
identifiants du catalogue, rangement), mémoire au plus, puis durée de lecture d'un filtre
déjà calculé. Les filtres mesurés sont effacés à la fin.
N'affiche que des durées et des tailles : jamais un titre, un artiste ni une date d'écoute.
"""

import statistics
import sys
import threading
import time
from pathlib import Path

import psutil

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from app.config import Config  # noqa: E402
from app.imports.supabase import BaseSupabase, MagasinSupabase, StockageSupabase  # noqa: E402
from app.stats import filtres  # noqa: E402
from app.stats.filtres import Filtres  # noqa: E402
from app.supabase_client import client_serveur  # noqa: E402

LECTURES = 6


class Memoire:
    """Mémoire du processus au plus, relevée toutes les 20 ms."""

    def __init__(self):
        self.processus = psutil.Process()
        self.maximum = 0
        self._fin = threading.Event()

    def __enter__(self):
        self.maximum = self.processus.memory_info().rss
        self._fil = threading.Thread(target=self._relever, daemon=True)
        self._fil.start()
        return self

    def _relever(self):
        while not self._fin.wait(0.02):
            self.maximum = max(self.maximum, self.processus.memory_info().rss)

    def __exit__(self, *_):
        self._fin.set()
        self._fil.join()


def main():
    uid = Config.UTILISATEUR_TEST_ID
    if not uid:
        sys.exit("UTILISATEUR_TEST_ID manque dans .env")
    client = client_serveur()
    base, stockage, magasin = BaseSupabase(client), StockageSupabase(client), MagasinSupabase(client)
    cache = filtres.CacheSupabase(client)
    fuseau = base.fuseau(uid)
    jour = filtres.aujourdhui(fuseau)
    if cache.version(uid) is None:
        sys.exit("Aucun résultat pour l'utilisateur de test : importer d'abord un historique.")

    essais = [
        ("Tout l'historique, en écoutes", Filtres(unite="ecoutes")),
        ("Cette année", Filtres("annee")),
        ("L'année dernière", Filtres("annee_derniere")),
        ("30 derniers jours", Filtres("30j")),
    ]
    print(f"Mémoire au départ : {psutil.Process().memory_info().rss / 2**20:.0f} Mo")
    cles = []
    for nom, choix in essais:
        with Memoire() as memoire:
            debut = time.perf_counter()
            range_ = filtres.calculer_et_ranger(uid, fuseau, choix, jour, stockage, magasin, cache)
            duree = time.perf_counter() - debut
        cles.append(choix.cle(jour))
        lectures = []
        for _ in range(LECTURES):
            debut = time.perf_counter()
            contenu = cache.lire(uid, choix.cle(jour))
            lectures.append(time.perf_counter() - debut)
        vide = contenu is None or contenu.get("resume") is None
        print(f"- {nom} : nouveau filtre {duree:.1f} s, mémoire au plus {memoire.maximum / 2**20:.0f} Mo, "
              f"déjà calculé {statistics.median(lectures):.2f} s (médiane){' – aucune écoute' if vide else ''}"
              f"{'' if range_ else ' – NON RANGÉ'}")

    client.table("resultats").delete().eq("utilisateur_id", uid).in_(
        "bloc", [filtres.PREFIXE + c for c in cles]).execute()
    print("Filtres mesurés effacés.")

    # Lot 5d : récap filtré (l'année dernière, une seule plateforme, en écoutes).
    recaps = filtres.CacheSupabase(client, filtres.PREFIXE_RECAP, filtres.RECAPS_GARDES)
    lignes = (client.table("resultats").select("contenu").eq("utilisateur_id", uid).eq("bloc", "recaps")
              .execute().data)
    plateformes = sorted((lignes[0]["contenu"] or {}).get("plateformes", [])) if lignes else []
    choix = Filtres(unite="ecoutes", plateformes=tuple(plateformes[:1]))
    periode = str(jour.year - 1)
    with Memoire() as memoire:
        debut = time.perf_counter()
        range_ = filtres.calculer_et_ranger_recap(uid, fuseau, choix, periode, jour, stockage, magasin, recaps)
        duree = time.perf_counter() - debut
    cle = filtres.cle_recap(periode, choix, jour)
    debut = time.perf_counter()
    contenu = recaps.lire(uid, cle)
    lecture = time.perf_counter() - debut
    vide = contenu is None or contenu.get("recap") is None
    print(f"- Récap de l'année dernière, une plateforme, en écoutes : nouveau {duree:.1f} s, mémoire au plus "
          f"{memoire.maximum / 2**20:.0f} Mo, déjà calculé {lecture:.2f} s{' – vide' if vide else ''}"
          f"{'' if range_ else ' – NON RANGÉ'}")
    client.table("resultats").delete().eq("utilisateur_id", uid).eq("bloc", filtres.PREFIXE_RECAP + cle).execute()
    print("Récap mesuré effacé.")


if __name__ == "__main__":
    main()
