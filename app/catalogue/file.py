"""File d'attente du catalogue : les sons à chercher dans MusicBrainz.

1. À chaque import (étape « catalogue »), les sons de l'import entrent dans la file
   avec leur priorité (secondes d'écoute) et leurs durées d'écoute (durée de
   référence, écoute la plus longue). Rien de personnel : ni utilisateur, ni date.
2. En arrière-plan, l'ouvrier traite la file, sons les plus écoutés d'abord, à une
   requête par seconde vers MusicBrainz. Les imports passent avant : la file
   s'arrête dès qu'un import arrive, et reprend ensuite. La file est dans Supabase :
   après un redémarrage du serveur, elle reprend là où elle en était.
"""

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

import pandas as pd

from app.catalogue import correspondance
from app.catalogue.correspondance import SonACherche, Trouvaille
from app.catalogue.musicbrainz import MusicBrainzIndisponible
from app.historique import regles

journal = logging.getLogger(__name__)

PAQUET = 20            # sons pris dans la file à la fois (leurs ISRC cherchés en 2 requêtes groupées)
TENTATIVES_MAX = 3     # erreurs inattendues sur un son avant de le laisser de côté
OUVRIERS = 4           # sons traités en même temps (MusicBrainz reste à une requête par seconde)
_CHAMPS_DUREES = ("duree_reference_s", "ecoute_max_s", "nb_ecoutes")


class MagasinFile(Protocol):
    """Catalogue et file d'attente (Supabase sur le site, en mémoire dans les tests)."""

    def file_lire(self, son_ids: list[int]) -> dict[int, dict]: ...
    def file_ecrire(self, lignes: list[dict]) -> None:
        """Ajoute ou remplace les lignes (clé : son_id)."""
    def file_prochains(self, nombre: int) -> list[dict]:
        """Lignes « en_attente », priorité la plus haute d'abord."""
    def file_noter(self, son_id: int, champs: dict) -> None: ...
    def son_details(self, son_id: int) -> dict | None:
        """{titre, artistes: [{id, nom, cherche_le}] (principal d'abord), isrcs,
        albums: [{id, titre, pochette_url, musicbrainz_id, date_sortie}]}"""
    def premiers_isrcs(self, son_ids: list[int]) -> dict[int, str]:
        """Premier ISRC de chaque son (le premier essayé par la recherche)."""
    def maj(self, table: str, element_id: int, champs: dict) -> None: ...
    def deja_pris(self, table: str, colonne: str, valeur, sauf_id: int) -> bool:
        """Un autre élément de la table a-t-il déjà cette valeur (colonne unique) ?"""
    def ajouter_identifiants(self, lignes: list[dict]) -> None: ...


class ChercheurSons(Protocol):
    def chercher(self, son: SonACherche) -> Trouvaille | None: ...
    def pochette(self, sortie) -> str | None: ...
    def identifiants_artiste(self, mbid: str) -> tuple[str | None, int | None]: ...


# ---------- 1. entrée dans la file, à l'import ----------

def mettre_en_file(rattachees: pd.DataFrame, magasin: MagasinFile) -> int:
    """Ajoute les sons de l'import à la file. Renvoie le nombre de lignes écrites.

    Peut être refait sans rien changer (reprise d'un import coupé) : la priorité garde
    le maximum (pas la somme), et les durées viennent de l'import qui a le plus
    d'écoutes du son. Un son « introuvable » retourne dans la file quand un import
    apporte plus d'écoutes : sa durée de référence a pu changer.
    """
    ecoutes = rattachees.dropna(subset=["son_id"])
    if ecoutes.empty:
        return 0
    nouvelles = {}
    for son_id, groupe in ecoutes.groupby("son_id"):
        secondes = [int(s) for s in groupe["secondes"]]
        nouvelles[int(son_id)] = {
            "son_id": int(son_id),
            "priorite": sum(secondes),
            "duree_reference_s": correspondance.duree_reference(secondes),
            "ecoute_max_s": max(secondes),
            "nb_ecoutes": sum(regles.est_valide(s) for s in secondes),
        }
    anciennes = magasin.file_lire(sorted(nouvelles))
    a_ecrire = []
    for son_id, nouvelle in nouvelles.items():
        ancienne = anciennes.get(son_id)
        if ancienne is None:
            a_ecrire.append({**nouvelle, "statut": "en_attente", "tentatives": 0})
            continue
        ligne = dict(ancienne)
        ligne["priorite"] = max(ancienne["priorite"], nouvelle["priorite"])
        if nouvelle["nb_ecoutes"] > ancienne["nb_ecoutes"]:
            ligne.update({c: nouvelle[c] for c in _CHAMPS_DUREES})
            if ancienne["statut"] == "introuvable":
                ligne.update(statut="en_attente", tentatives=0)
        if ligne != ancienne:
            a_ecrire.append(ligne)
    magasin.file_ecrire(a_ecrire)
    return len(a_ecrire)


PRIORITE_AFFICHES = 10**12   # au-dessus de toute somme de secondes d'écoute


def prioriser(son_ids: list[int], magasin: MagasinFile) -> int:
    """Passe en tête de file les sons encore en attente (lot 5d) : sons des artistes
    affichés sur la page Stats, pour que leur photo arrive vite. Leur ordre entre eux
    reste celui des secondes d'écoute. Renvoie le nombre de lignes écrites."""
    a_ecrire = []
    for ligne in magasin.file_lire(sorted(set(son_ids))).values():
        if ligne["statut"] == "en_attente" and ligne["priorite"] < PRIORITE_AFFICHES:
            a_ecrire.append({**ligne, "priorite": PRIORITE_AFFICHES + ligne["priorite"]})
    magasin.file_ecrire(a_ecrire)
    return len(a_ecrire)


# ---------- 2. traitement en arrière-plan ----------

@dataclass
class Bilan:
    trouves: int = 0
    introuvables: int = 0
    erreurs: int = 0


def traiter_file(magasin: MagasinFile, chercheur: ChercheurSons, arreter=lambda: False,
                 limite: int | None = None, bilan: Bilan | None = None, ouvriers: int = OUVRIERS) -> bool:
    """Traite la file jusqu'à ce qu'elle soit vide, qu'un import arrive (arreter())
    ou que MusicBrainz ne réponde plus. Renvoie True s'il reste des sons à traiter
    tout de suite, False s'il faut attendre (file vide ou MusicBrainz indisponible).

    Plusieurs sons sont traités en même temps : le client MusicBrainz espace toujours
    ses requêtes d'une seconde (pour tous les sons réunis), mais pendant ce temps les
    lectures et écritures Supabase et les vérifications Cover Art Archive des autres
    sons avancent. La vitesse ne dépend alors presque plus que de MusicBrainz.
    """
    bilan = bilan if bilan is not None else Bilan()
    verrou = threading.Lock()
    etat = {"traites": 0, "indisponible": False}

    def un_son(ligne: dict) -> None:
        with verrou:
            if etat["indisponible"] or arreter() or (limite is not None and etat["traites"] >= limite):
                return
            etat["traites"] += 1
        try:
            trouve = chercher_un(magasin, chercheur, ligne)
        except MusicBrainzIndisponible:
            etat["indisponible"] = True
            return
        except Exception as erreur:  # noqa: BLE001 – un son ne doit pas bloquer la file
            # Seulement le type d'erreur : son message pourrait contenir un titre.
            journal.error("file du catalogue : son %s en échec (%s)", ligne["son_id"], type(erreur).__name__)
            tentatives = ligne.get("tentatives", 0) + 1
            magasin.file_noter(ligne["son_id"], {
                "tentatives": tentatives,
                "statut": "erreur" if tentatives >= TENTATIVES_MAX else "en_attente",
            })
            with verrou:
                bilan.erreurs += 1
            return
        with verrou:
            if trouve:
                bilan.trouves += 1
            else:
                bilan.introuvables += 1

    with ThreadPoolExecutor(max_workers=ouvriers, thread_name_prefix="file-catalogue") as groupe:
        while True:
            if arreter() or (limite is not None and etat["traites"] >= limite):
                return True
            lignes = magasin.file_prochains(PAQUET)
            if not lignes:
                return False
            # Recherche groupée des ISRC du paquet (lot 5d) : une requête MusicBrainz pour 10 sons.
            prechercher = getattr(chercheur, "prechercher_isrcs", None)
            if prechercher:
                try:
                    prechercher(list(magasin.premiers_isrcs([l["son_id"] for l in lignes]).values()))
                except MusicBrainzIndisponible:
                    journal.warning("MusicBrainz indisponible : la file reprendra plus tard")
                    return False
                except Exception as erreur:  # noqa: BLE001 – ne doit pas bloquer la file sur ce paquet
                    # Rien de préchargé : chaque son fait sa propre recherche (avec ses 3 essais).
                    journal.warning("recherche groupée des ISRC en échec (%s)", type(erreur).__name__)
            list(groupe.map(un_son, lignes))
            if etat["indisponible"]:
                journal.warning("MusicBrainz indisponible : la file reprendra plus tard")
                return False


def _maintenant() -> str:
    return datetime.now(timezone.utc).isoformat()


def _date(texte: str | None) -> str | None:
    """MusicBrainz donne parfois seulement l'année ou le mois : « 1975 » → 1975-01-01."""
    if not texte:
        return None
    morceaux = texte.split("-")
    if not morceaux[0].isdigit() or len(morceaux[0]) != 4:
        return None
    return "-".join((morceaux + ["01", "01"])[:3])


def chercher_un(magasin: MagasinFile, chercheur: ChercheurSons, ligne: dict) -> bool:
    """Cherche un son et range ce qui est trouvé. Renvoie True s'il est trouvé."""
    son_id = ligne["son_id"]
    details = magasin.son_details(son_id)
    if details is None:   # son effacé entre-temps
        magasin.file_noter(son_id, {"statut": "introuvable", "cherche_le": _maintenant()})
        return False
    albums = details["albums"]
    son = SonACherche(
        titre=details["titre"],
        artistes=[a["nom"] for a in details["artistes"]],
        isrcs=details["isrcs"],
        album=albums[0]["titre"] if albums else None,
        duree_reference_s=ligne.get("duree_reference_s"),
        ecoute_max_s=ligne.get("ecoute_max_s"),
    )
    trouve = chercheur.chercher(son)
    maintenant = _maintenant()
    if trouve is None:
        magasin.maj("sons", son_id, {"cherche_le": maintenant})
        magasin.file_noter(son_id, {"statut": "introuvable", "cherche_le": maintenant})
        return False

    album = albums[0] if albums else None
    pochette = (album or {}).get("pochette_url") or chercheur.pochette(trouve.sortie)
    champs_son = {"duree_s": trouve.duree_s, "date_sortie": _date(trouve.date_sortie), "cherche_le": maintenant}
    if pochette:
        champs_son["pochette_url"] = pochette
    magasin.maj("sons", son_id, champs_son)
    magasin.ajouter_identifiants([{"type": "musicbrainz", "valeur": trouve.recording_id, "son_id": son_id}])

    # L'album de l'historique ne reçoit pochette et identifiant que si MusicBrainz a
    # trouvé ce même album (sinon il recevrait par exemple la pochette d'un single).
    if album and trouve.sortie and regles.normaliser(trouve.sortie.titre) == regles.normaliser(album["titre"]):
        champs_album = {}
        if pochette and not album.get("pochette_url"):
            champs_album["pochette_url"] = pochette
        if not album.get("date_sortie") and _date(trouve.sortie.date):
            champs_album["date_sortie"] = _date(trouve.sortie.date)
        if not album.get("musicbrainz_id") and not magasin.deja_pris(
                "albums", "musicbrainz_id", trouve.sortie.id, album["id"]):
            champs_album["musicbrainz_id"] = trouve.sortie.id
        if champs_album:
            magasin.maj("albums", album["id"], champs_album)

    _ranger_artistes(magasin, chercheur, details["artistes"], trouve, maintenant)
    magasin.file_noter(son_id, {"statut": "trouve", "cherche_le": maintenant})
    return True


def _ranger_artistes(magasin: MagasinFile, chercheur: ChercheurSons, nos_artistes: list[dict],
                     trouve: Trouvaille, maintenant: str) -> None:
    """Identifiants MusicBrainz, Spotify et Deezer de nos artistes, une seule fois par
    artiste. Un artiste n'est rattaché que si son nom est celui crédité (ou officiel)."""
    for artiste in nos_artistes:
        if artiste.get("cherche_le"):
            continue
        cle = regles.normaliser(artiste["nom"])
        mb = next((a for a in trouve.artistes
                   if cle in {regles.normaliser(a.nom), regles.normaliser(a.credite)}), None)
        if mb is None:
            continue
        # Fiche déjà lue pour un autre de nos artistes (autre écriture du même nom) : ses
        # identifiants sont uniques et déjà pris, rien à redemander à MusicBrainz. Le cache du
        # client MusicBrainz s'efface au redémarrage du serveur, le catalogue non (lot 5d).
        if magasin.deja_pris("artistes", "musicbrainz_id", mb.id, artiste["id"]):
            magasin.maj("artistes", artiste["id"], {"cherche_le": maintenant})
            continue
        spotify, deezer = chercheur.identifiants_artiste(mb.id)
        champs = {"cherche_le": maintenant}
        for colonne, valeur in (("musicbrainz_id", mb.id), ("spotify_id", spotify), ("deezer_id", deezer)):
            if valeur is not None and not magasin.deja_pris("artistes", colonne, valeur, artiste["id"]):
                champs[colonne] = valeur
        magasin.maj("artistes", artiste["id"], champs)
