"""Préchargement du catalogue commun depuis l'API publique de Deezer (lot 2, développement).

Lancer depuis la racine du projet :
    .venv\\Scripts\\python scripts\\precharger_catalogue.py
    .venv\\Scripts\\python scripts\\precharger_catalogue.py --artistes 300 --sons 20   (essai rapide)

Ce que fait le script :
1. part des 100 artistes du classement Deezer, puis suit leurs artistes similaires ;
2. pour chacun, lit ses sons les plus écoutés (deux appels par artiste au plus) ;
3. range artistes, sons, albums, identifiants Deezer et liens dans le catalogue,
   avec les mêmes clés que l'import (titre nettoyé + artiste principal).

Seules les ADRESSES des photos et pochettes sont gardées, jamais les images.
Aucun compte ni clé Deezer : API publique, sans connexion. Rythme limité à
6 appels par seconde (Deezer en accepte 50 toutes les 5 secondes) ; si Deezer
dit « trop d'appels », le script attend puis reprend.
Peut être relancé : ce qui existe déjà est complété, jamais en double.
Conditions d'utilisation de l'API : voir docs/architecture_v2.md, « Mesures ».
"""

import argparse
import itertools
import sys
import time
from pathlib import Path

import requests

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from postgrest.exceptions import APIError  # noqa: E402

from app.config import Config  # noqa: E402
from app.historique import regles  # noqa: E402
from app.imports.supabase import PAQUET, MagasinSupabase, _paquets  # noqa: E402
from app.supabase_client import client_serveur  # noqa: E402

API = "https://api.deezer.com"
INTERVALLE = 1 / 6            # secondes entre deux appels
ARTISTES_PAR_LOT = 50         # écrits dans Supabase tous les 50 artistes


class Deezer:
    """Appels à l'API publique, au rythme permis."""

    def __init__(self):
        self.session = requests.Session()
        self.dernier = 0.0
        self.appels = 0

    def lire(self, chemin: str, **parametres) -> dict:
        for essai in range(6):
            attente = self.dernier + INTERVALLE - time.monotonic()
            if attente > 0:
                time.sleep(attente)
            self.dernier = time.monotonic()
            self.appels += 1
            try:
                reponse = self.session.get(f"{API}{chemin}", params=parametres, timeout=20)
                donnees = reponse.json()
            except (requests.RequestException, ValueError):
                time.sleep(2 * (essai + 1))
                continue
            erreur = donnees.get("error") if isinstance(donnees, dict) else None
            if not erreur:
                return donnees
            if erreur.get("code") == 4:        # « Quota limit exceeded » : on souffle
                time.sleep(5)
                continue
            return {}                          # artiste retiré, page vide… : on passe
        return {}


def _image(adresse: str | None) -> str | None:
    """Adresse de l'image, sauf l'image par défaut de Deezer (sans empreinte : « /artist// »)."""
    if not adresse or "//" in adresse.split("://", 1)[-1]:
        return None
    return adresse


def parcourir_artistes(deezer: Deezer, nombre: int):
    """Artistes à précharger, du plus populaire au moins connu.

    Le classement Deezer ne donne que 100 artistes (le même pour tous les genres,
    vérifié le 06/12/2026) : on part de lui, puis on suit les artistes similaires
    de chacun, jusqu'au nombre voulu.
    """
    file = list(deezer.lire("/chart/0/artists", limit=100).get("data", []))
    vus = {a["id"] for a in file}
    rendus = 0
    while file and rendus < nombre:
        artiste = file.pop(0)
        if len(vus) < nombre:
            for voisin in deezer.lire(f"/artist/{artiste['id']}/related", limit=20).get("data", []):
                if voisin["id"] not in vus:
                    vus.add(voisin["id"])
                    file.append(voisin)
        rendus += 1
        yield artiste


class Catalogue:
    """Écriture dans les tables du catalogue, avec les clés de l'import."""

    def __init__(self, client):
        self.client = client
        self.magasin = MagasinSupabase(client)
        self.albums_deezer = {}   # identifiant Deezer → clé déjà utilisée (pas deux fois le même)
        self.refus = 0

    def _completer(self, table: str, lignes: list[dict]) -> None:
        """Ajoute les lignes, ou complète celles qui existent déjà (photo, identifiant Deezer…)."""
        for paquet in _paquets(lignes, PAQUET):
            try:
                self.client.table(table).upsert(paquet, on_conflict="cle", returning="minimal").execute()
            except APIError:
                # Un identifiant Deezer déjà pris par une autre clé (artiste renommé…) :
                # ligne par ligne, et on laisse de côté celles qui coincent.
                for ligne in paquet:
                    try:
                        self.client.table(table).upsert(ligne, on_conflict="cle", returning="minimal").execute()
                    except APIError:
                        self.refus += 1

    def ranger(self, artistes_classements: list[dict], sons_deezer: list[dict]) -> dict:
        artistes, sons, albums = {}, {}, {}
        liens_artistes, liens_albums, identifiants = {}, set(), {}

        def artiste(a: dict) -> str:
            cle = regles.normaliser(a["name"])
            if cle:
                ligne = artistes.setdefault(cle, {
                    "cle": cle, "nom": a["name"], "deezer_id": a["id"], "photo_url": None,
                })
                # L'artiste principal d'un son arrive sans photo : on prend la première trouvée.
                if ligne["photo_url"] is None and ligne["deezer_id"] == a["id"]:
                    ligne["photo_url"] = _image(a.get("picture_medium"))
            return cle

        for a in artistes_classements:
            artiste(a)

        for s in sons_deezer:
            principal = s["artist"]["name"]
            cle_principal = regles.normaliser(principal)
            cles_artistes = [artiste(s["artist"])]
            for contributeur in s.get("contributors", []):
                cle = artiste(contributeur)
                if cle not in cles_artistes:
                    cles_artistes.append(cle)
            titre = regles.nettoyer_titre(s["title"])
            cle_son = f"{regles.normaliser(titre)}|{cle_principal}"
            album = s.get("album") or {}
            sons.setdefault(cle_son, {
                "cle": cle_son, "titre": titre, "artiste_principal": principal,
                "duree_s": s.get("duration"), "pochette_url": _image(album.get("cover_medium")),
            })
            identifiants.setdefault(str(s["id"]), cle_son)
            for position, cle in enumerate(c for c in cles_artistes if c):
                liens_artistes.setdefault((cle_son, cle), position + 1)
            if album.get("title"):
                cle_album = f"{regles.normaliser(album['title'])}|{cle_principal}"
                if cle_album not in albums:
                    deja = self.albums_deezer.setdefault(album["id"], cle_album)
                    albums[cle_album] = {
                        "cle": cle_album, "titre": album["title"], "artiste_cle": cle_principal,
                        "deezer_id": album["id"] if deja == cle_album else None,
                        "pochette_url": _image(album.get("cover_medium")),
                    }
                liens_albums.add((cle_son, cle_album))

        self._completer("artistes", list(artistes.values()))
        ids_artistes = self.magasin.ids_par_cles("artistes", list(artistes))
        self._completer("sons", list(sons.values()))
        ids_sons = self.magasin.ids_par_cles("sons", list(sons))
        self._completer("albums", [
            {**{k: v for k, v in a.items() if k != "artiste_cle"}, "artiste_id": ids_artistes.get(a["artiste_cle"])}
            for a in albums.values()
        ])
        ids_albums = self.magasin.ids_par_cles("albums", list(albums))

        self.magasin.ajouter_identifiants([
            {"type": "deezer", "valeur": valeur, "son_id": ids_sons[cle]}
            for valeur, cle in identifiants.items() if cle in ids_sons
        ])
        self.magasin.lier("sons_artistes", [
            {"son_id": ids_sons[s], "artiste_id": ids_artistes[a], "position": p}
            for (s, a), p in liens_artistes.items() if s in ids_sons and a in ids_artistes
        ])
        self.magasin.lier("sons_albums", [
            {"son_id": ids_sons[s], "album_id": ids_albums[a]}
            for s, a in liens_albums if s in ids_sons and a in ids_albums
        ])
        return {"artistes": len(artistes), "sons": len(sons), "albums": len(albums)}


def compter(client, table: str) -> int:
    return client.table(table).select("cle", count="exact").limit(0).execute().count


def main() -> int:
    parametres = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parametres.add_argument("--artistes", type=int, default=2000, help="nombre d'artistes (2000)")
    parametres.add_argument("--sons", type=int, default=50, help="sons par artiste, 100 au plus (50)")
    options = parametres.parse_args()

    if not Config.OUTILS_DEV:
        print("Échec : OUTILS_DEV=1 doit être rempli dans .env (projet de développement seulement).")
        return 1
    client = client_serveur()
    deezer = Deezer()
    catalogue = Catalogue(client)
    debut = time.perf_counter()

    sons_lus = faits = 0
    artistes = parcourir_artistes(deezer, options.artistes)
    try:
        while lot := list(itertools.islice(artistes, ARTISTES_PAR_LOT)):
            sons = []
            for artiste in lot:
                sons += deezer.lire(f"/artist/{artiste['id']}/top", limit=min(options.sons, 100)).get("data", [])
            sons_lus += len(sons)
            faits += len(lot)
            catalogue.ranger(lot, sons)
            print(f"  {faits} / {options.artistes} artistes, {sons_lus} sons lus "
                  f"({time.perf_counter() - debut:.0f} s)")
    except KeyboardInterrupt:
        print("\nCoupé. Ce qui est déjà rangé reste ; relance pour compléter.")
        return 1

    print(f"\nFini en {time.perf_counter() - debut:.0f} s, {deezer.appels} appels à Deezer.")
    if catalogue.refus:
        print(f"{catalogue.refus} lignes laissées de côté (identifiant Deezer déjà pris).")
    print("Catalogue maintenant : " + ", ".join(
        f"{compter(client, t)} {t}" for t in ("sons", "artistes", "albums")))
    noms = MagasinSupabase(client).noms_avec_virgule()
    print(f"Artistes dont le nom contient une virgule : {len(noms)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
