"""Mesures des pages détail sur le vrai historique de l'utilisateur de test (lot 5c, développement).

Lancer depuis la racine du projet, après un import (scripts\\mesurer_import.py), une étape par
lancement pour que la mémoire relevée soit celle de cette étape seule :
    .venv\\Scripts\\python scripts\\mesurer_details.py seuils      (1)
    .venv\\Scripts\\python scripts\\mesurer_details.py precalcul   (2 et 3)
    .venv\\Scripts\\python scripts\\mesurer_details.py demande     (4)

1. Fiches précalculées : durée du calcul et poids (JSON) pour plusieurs seuils (50, 100, 200, 400).
2. Précalcul complet de l'import avec le seuil retenu (rangé dans Supabase, comme un recalcul) :
   durée et mémoire au plus.
3. Lecture d'une fiche précalculée (page affichée en moins d'1 s ?).
4. Fiche à la demande (élément hors du top, puis avec un filtre) : durée et mémoire.
N'affiche que des durées et des tailles : jamais un titre, un artiste ni une date d'écoute.
"""

import json
import statistics
import sys
import time
from pathlib import Path

import psutil

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from app.config import Config  # noqa: E402
from app.historique import regles  # noqa: E402
from app.imports import traitement  # noqa: E402
from app.imports.supabase import BaseSupabase, MagasinSupabase, StockageSupabase  # noqa: E402
from app.stats import details, filtres, lecture, vue_defaut  # noqa: E402
from app.supabase_client import client_serveur  # noqa: E402
from scripts.mesurer_filtres import Memoire  # noqa: E402

SEUILS = (50, 100, 200, 400)
LECTURES = 6


def main(etape: str):
    uid = Config.UTILISATEUR_TEST_ID
    if not uid:
        sys.exit("UTILISATEUR_TEST_ID manque dans .env")
    client = client_serveur()
    base, stockage, magasin = BaseSupabase(client), StockageSupabase(client), MagasinSupabase(client)
    cache = filtres.CacheSupabase(client, details.PREFIXE_DEMANDE, details.FICHES_GARDEES)
    source = lecture.SourceSupabase(client)
    fuseau = base.fuseau(uid)
    jour = filtres.aujourdhui(fuseau)
    if cache.version(uid) is None:
        sys.exit("Aucun résultat pour l'utilisateur de test : importer d'abord un historique.")

    if etape == "demande":
        return demande(uid, client, fuseau, jour, stockage, magasin, cache, source)
    octets = stockage.telecharger(traitement.ESPACE_HISTORIQUES, traitement.chemin_historique(uid))
    historique = traitement._depuis_octets(octets, traitement._COLONNES_PRECALCUL)
    del octets
    exceptions = regles.ARTISTES_AVEC_VIRGULE | magasin.noms_avec_virgule()
    print(f"{len(historique)} écoutes ; mémoire au départ : {psutil.Process().memory_info().rss / 2**20:.0f} Mo")

    if etape == "precalcul":
        return precalcul(uid, base, magasin, source, historique, fuseau, exceptions)

    # 1. Fiches seules, selon le seuil (identifiants du catalogue retrouvés comme à l'import).
    vue = vue_defaut.calculer(historique, fuseau, exceptions)
    classements = vue_defaut.Classements(vue.artistes, vue.sons, vue.albums)
    ids = {}
    for categorie, table, classement in (("artiste", "artistes", vue.artistes), ("album", "albums", vue.albums),
                                         ("son", "sons", vue.sons)):
        manquants = classement[classement["element"].isna()]
        ids[categorie] = magasin.ids_par_cles(table, list(manquants["cle"].head(max(SEUILS)))) if len(manquants) else {}
    print(f"Classements : {len(vue.artistes)} artistes, {len(vue.albums)} albums, {len(vue.sons)} sons")
    for seuil in SEUILS:
        with Memoire() as memoire:
            debut = time.perf_counter()
            blocs = details.precalculer(vue.ecoutes, classements, ids, seuil)
            duree = time.perf_counter() - debut
        tailles = [len(json.dumps(b, ensure_ascii=False).encode()) for b in blocs.values()]
        print(f"- top {seuil} : {len(blocs)} fiches en {duree:.1f} s, {sum(tailles) / 2**20:.1f} Mo en tout, "
              f"{statistics.median(tailles) / 1024:.0f} Ko par fiche (médiane), {max(tailles) / 1024:.0f} Ko au plus, "
              f"mémoire au plus {memoire.maximum / 2**20:.0f} Mo")


def precalcul(uid, base, magasin, source, historique, fuseau, exceptions):
    # 2. Précalcul complet, comme à l'import, avec le seuil retenu.
    print(f"Mémoire avant le précalcul (historique chargé) : {psutil.Process().memory_info().rss / 2**20:.0f} Mo")
    with Memoire() as memoire:
        debut = time.perf_counter()
        traitement.precalculer(base, magasin, uid, historique, fuseau, exceptions)
        duree = time.perf_counter() - debut
    print(f"Précalcul de l'import (top {details.SEUIL_PRECALCUL}, rangé dans Supabase) : {duree:.1f} s, "
          f"mémoire au plus {memoire.maximum / 2**20:.0f} Mo")
    del historique

    # 3. Lecture d'une fiche précalculée : le n°1 des artistes.
    premier = source.classement(uid, "artiste", 1)
    element = premier[0]["element_id"] if premier else None
    if element is None:
        sys.exit("Le n°1 des artistes n'est pas dans le catalogue : rien à lire.")
    lectures = []
    for _ in range(LECTURES):
        debut = time.perf_counter()
        ligne = source.ligne_element(uid, "artiste", element)
        fiche = source.blocs(uid, [details.bloc_precalcule("artiste", element)])
        lectures.append(time.perf_counter() - debut)
    print(f"Lecture d'une fiche précalculée : {statistics.median(lectures):.2f} s (médiane)"
          f"{'' if fiche and ligne else ' – INTROUVABLE'}")


def demande(uid, client, fuseau, jour, stockage, magasin, cache, source):
    # 4. Fiche à la demande : un artiste hors du top, puis le n°1 avec un filtre.
    premier = source.classement(uid, "artiste", 1)
    ligne = source.ligne_element(uid, "artiste", premier[0]["element_id"]) if premier else None
    loin = (client.table("classements").select("cle,element_id").eq("utilisateur_id", uid)
            .eq("categorie", "artiste").gt("rang", details.SEUIL_PRECALCUL).not_.is_("element_id", "null")
            .order("rang").limit(1).execute().data)
    essais = [("artiste hors du top, tout l'historique", filtres.Filtres(), loin[0] if loin else None),
              ("n°1 des artistes, cette année", filtres.Filtres("annee"), ligne)]
    cles = []
    for nom, choix, cible in essais:
        if cible is None:
            print(f"- {nom} : aucun élément à mesurer")
            continue
        with Memoire() as memoire:
            debut = time.perf_counter()
            range_ = details.calculer_et_ranger(uid, fuseau, choix, jour, "artiste", cible["element_id"],
                                                cible["cle"], stockage, magasin, cache)
            duree = time.perf_counter() - debut
        cles.append(details.cle_demande(choix.cle(jour), "artiste", cible["element_id"]))
        print(f"- {nom} : {duree:.1f} s, mémoire au plus {memoire.maximum / 2**20:.0f} Mo"
              f"{'' if range_ else ' – NON RANGÉ'}")

    client.table("resultats").delete().eq("utilisateur_id", uid).in_(
        "bloc", [details.PREFIXE_DEMANDE + c for c in cles]).execute()
    print("Fiches à la demande mesurées effacées.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "seuils")
