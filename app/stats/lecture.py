"""Lecture des résultats précalculés pour la page Stats générales (vue par défaut).

Rien n'est calculé à l'affichage : le résumé et les classements ont été rangés
par l'import (étape « precalcul »). La page lit 3 lignes par classement, puis
les pochettes du catalogue (Cover Art Archive).

Les résultats viennent d'une « source » : Supabase sur le site, une source
simulée dans les tests (aucune connexion à Supabase).
"""

from dataclasses import dataclass
from typing import Protocol

from app.stats import formats

CATEGORIES = [
    # (catégorie des classements, titre du podium, table du catalogue, colonne de l'image, forme)
    # Photos d'artistes : jamais dans le catalogue (Spotify puis Deezer, demandées à l'affichage).
    ("artiste", "Top artistes", "artistes", None, "ronde"),
    ("son", "Top sons", "sons", "pochette_url", "carree"),
    ("album", "Top albums", "albums", "pochette_url", "carree"),
]
TAILLE_PODIUM = 3


class SourceStats(Protocol):
    def resume(self, utilisateur_id: str) -> dict | None: ...
    def podiums(self, utilisateur_id: str, rang_max: int) -> list[dict]:
        """Lignes de classements (toutes catégories) dont le rang va de 1 à rang_max."""
    def images(self, table: str, colonne: str, ids: list[int]) -> dict[int, str]:
        """Adresse de l'image de chaque élément du catalogue qui en a une."""


@dataclass
class Marche:
    rang: str           # « 01 »
    nom: str
    duree: str
    image: str | None   # pochette du catalogue ; sinon emplacement gris, rempli par le navigateur
    element: str | None = None  # « artiste:12 » : le navigateur demande l'image à /images


@dataclass
class Podium:
    titre: str
    forme: str          # « ronde » (artistes) ou « carree » (sons, albums)
    marches: list[Marche]


@dataclass
class Chiffre:
    valeur: str
    legende: str


@dataclass
class PageStats:
    chiffres: list[Chiffre]
    podiums: list[Podium]


def lire(source: SourceStats, utilisateur_id: str | None) -> PageStats | None:
    """Ce qu'affiche la page. None : aucune écoute (état vide)."""
    if not utilisateur_id:
        return None
    resume = source.resume(utilisateur_id)
    if resume is None or not resume.get("nb_ecoutes"):
        return None

    chiffres = [
        Chiffre(formats.duree(resume["secondes"]), "temps total"),
        Chiffre(formats.duree(resume["secondes_par_jour"]), "par jour"),
        Chiffre(formats.nombre(resume["nb_artistes"]), "artistes"),
    ]

    lignes = source.podiums(utilisateur_id, TAILLE_PODIUM)
    podiums = []
    for categorie, titre, table, colonne, forme in CATEGORIES:
        haut = sorted((l for l in lignes if l["categorie"] == categorie), key=lambda l: l["rang"])
        ids = sorted({l["element_id"] for l in haut if l.get("element_id") is not None})
        images = source.images(table, colonne, ids) if ids and colonne else {}
        marches = [
            Marche(f"{l['rang']:02d}", l["nom"], formats.duree(l["secondes"]), images.get(l.get("element_id")),
                   f"{categorie}:{l['element_id']}" if l.get("element_id") is not None else None)
            for l in haut[:TAILLE_PODIUM]
        ]
        if marches:
            podiums.append(Podium(titre, forme, marches))
    return PageStats(chiffres, podiums)


class SourceSupabase:
    """Lecture avec la clé secrète, côté serveur, pour l'utilisateur affiché seulement."""

    def __init__(self, client):
        self.client = client

    def resume(self, utilisateur_id):
        lignes = (self.client.table("resumes").select("secondes,secondes_par_jour,nb_artistes,nb_ecoutes")
                  .eq("utilisateur_id", utilisateur_id).limit(1).execute().data)
        return lignes[0] if lignes else None

    def podiums(self, utilisateur_id, rang_max):
        return (self.client.table("classements").select("categorie,rang,nom,element_id,secondes")
                .eq("utilisateur_id", utilisateur_id).lte("rang", rang_max)
                .order("categorie").order("rang").execute().data)

    def images(self, table, colonne, ids):
        lignes = (self.client.table(table).select(f"id,{colonne}")
                  .in_("id", ids).not_.is_(colonne, "null").execute().data)
        return {ligne["id"]: ligne[colonne] for ligne in lignes}
