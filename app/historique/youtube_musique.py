"""YouTube : musique ou pas, durée écoutée, mix (cadrage_v2.md).

Durée écoutée : le plus petit entre la durée de la vidéo (API) et le temps jusqu'à
l'entrée suivante de l'historique, musique ou pas (la vidéo suivante a coupé la
précédente). Vidéo sans durée connue (supprimée depuis, quota de l'API épuisé) :
temps jusqu'à l'entrée suivante, plafonné à 4 min (décidé le 10/12/2026), et gardée
seulement si les couches 1 à 3 disent que c'est de la musique.
Dernière entrée de l'historique : la durée de la vidéo (4 min si on ne la connaît pas).

Musique seulement, détection par couches, de la plus sûre à la moins sûre :
1. écoute venant de YouTube Music → musique (sauf les podcasts) ;
2. chaîne « Artiste - Topic » → musique ;
3. vidéo ou son déjà connu du catalogue commun → musique (la fiche disait « de préférence
   dans le catalogue Deezer » : ce catalogue a été retiré au lot 2b) ;
4. indices : catégorie Musique, thème musical, titre « Artiste - Titre (Official…) »,
   durée plausible → musique probable ;
5. sinon → ignorée. Les vidéos ignorées ne sont pas enregistrées dans l'historique.
Couches 4 et 5 réglées le 11/12/2026 sur 200 vidéos étiquetées par Jules
(architecture_v2.md) : une vidéo de moins d'1 min n'a aucun point (extraits, shorts) ;
un titre de format « parlé » (analyse, réaction, quiz…) n'a aucun point non plus, car
YouTube classe souvent « Musique » les vidéos qui parlent de musique.

Mix : vidéo musicale de plus de 10 min. Elle compte dans le temps total et dans les
écoutes, pas dans les tops (décidé le 10/12/2026). Elle garde le titre de la vidéo et
le nom de la chaîne : ce n'est pas un son.
"""

import re
from dataclasses import dataclass, field

import pandas as pd

from app.historique import regles, youtube
from app.historique.parquet import COLONNES
from app.historique.youtube_api import CATEGORIE_MUSIQUE, InfosVideo

PLAFOND_SANS_DUREE = 4 * 60   # secondes
DUREE_MIX = 10 * 60           # plus de 10 min : mix
DUREE_PODCAST = 20 * 60       # sur YouTube Music, plus long et pas musical : podcast
DUREE_PLAUSIBLE = (60, DUREE_MIX)
SEUIL_INDICES = 3
VUES_MIN_INDICES = 2          # couche 4 seule : la vidéo doit avoir été vue au moins 2 fois
DUREE_MIN_INDICES = 60        # en dessous : extrait, short, pas un son

COUCHES = ("youtube_music", "topic", "catalogue", "indices")
_FORMAT_MUSICAL = re.compile(
    r"\s[-–—]\s|official|officiel|clip|lyrics?|paroles|audio|visuali[sz]er|\bft\.|\bfeat\.",
    re.IGNORECASE,
)
_FORMAT_PARLE = re.compile(
    r"\b(?:analyses?|analysis|r[ée]actions?|reacts?|reacting|interviews?|quizz?|d[ée]cryptages?|punchlines"
    r"|documentaires?|documentary|podcasts?|explications?|explained|tier\s*list|classement|top\s*\d+"
    r"|making\s*of|behind\s+the\s+scenes|tutos?|tutorial|vlog)\b",
    re.IGNORECASE,
)


@dataclass
class BilanYouTube:
    entrees: int = 0                 # entrées de l'historique (pubs comprises)
    videos: int = 0                  # entrées qui sont de vraies vidéos, avec un titre
    musique: int = 0                 # écoutes gardées
    ignorees: int = 0                # vidéos non musicales (ou inconnues), pas enregistrées
    mix: int = 0
    sans_duree: int = 0              # écoutes gardées dont la durée n'est pas connue
    couches: dict = field(default_factory=lambda: dict.fromkeys(COUCHES, 0))

    def en_dict(self) -> dict:
        return {"entrees": self.entrees, "videos": self.videos, "musique": self.musique,
                "ignorees": self.ignorees, "mix": self.mix, "sans_duree": self.sans_duree,
                "couches": dict(self.couches)}


def points_indices(titre_video: str, infos: InfosVideo | None) -> int:
    """Couche 4 : total des indices d'une vidéo (musique probable à partir de SEUIL_INDICES)."""
    if (infos is None or infos.duree is None or infos.duree < DUREE_MIN_INDICES
            or _FORMAT_PARLE.search(titre_video or "")):
        return 0
    points = 0
    if infos.categorie == CATEGORIE_MUSIQUE:
        points += 2
    if infos.theme_musique:
        points += 2
    if _FORMAT_MUSICAL.search(titre_video or ""):
        points += 1
    if DUREE_PLAUSIBLE[0] <= infos.duree <= DUREE_PLAUSIBLE[1]:
        points += 1
    return points


def est_podcast(chaine: str, infos: InfosVideo | None) -> bool:
    return (infos is not None and infos.duree is not None and infos.duree > DUREE_PODCAST
            and infos.categorie != CATEGORIE_MUSIQUE and not infos.theme_musique
            and not youtube.est_topic(chaine))


def couche_sans_catalogue(plateforme: str, titre_video: str, chaine: str, infos: InfosVideo | None) -> str | None:
    """Couches 1, 2 et 4 (sans le catalogue) : le nom de la couche qui dit « musique », ou None."""
    if plateforme == youtube.PLATEFORME_MUSIC and not est_podcast(chaine, infos):
        return "youtube_music"
    if youtube.est_topic(chaine):
        return "topic"
    if points_indices(titre_video, infos) >= SEUIL_INDICES:
        return "indices"
    return None


def ecarts(dates: pd.Series) -> pd.Series:
    """Secondes jusqu'à l'entrée suivante strictement plus tardive (NaN pour la dernière).

    Deux copies d'une même entrée (même instant) ont ainsi le même écart : le
    dédoublonnage en garde une, avec la bonne durée.
    """
    instants = dates.dt.as_unit("s").astype("int64").to_numpy()
    uniques = pd.unique(instants)
    uniques.sort()
    rangs = uniques.searchsorted(instants, side="right")
    suivants = pd.Series(uniques).reindex(rangs).to_numpy()
    return pd.Series(suivants - instants, index=dates.index, dtype="float64")


def convertir(brut: pd.DataFrame, infos: dict[str, InfosVideo], magasin, import_id: str,
              exceptions=None) -> tuple[pd.DataFrame, BilanYouTube]:
    """Entrées brutes de tout l'historique → écoutes au format commun, musique seulement."""
    bilan = BilanYouTube(entrees=len(brut))
    brut = brut.assign(ecart=ecarts(brut["date_utc"]))
    videos = brut[brut["garder"]]
    bilan.videos = len(videos)

    # Chaque vidéo distincte est examinée une fois (une vidéo revue 100 fois : 1 seul examen).
    distinctes = videos[["video_id", "titre_video", "chaine", "plateforme"]].drop_duplicates()
    decisions = {}
    a_chercher = {}
    # Vues à des instants différents : deux copies d'une même entrée (même seconde) comptent pour une.
    vues = videos.drop_duplicates(["video_id", "date_utc"])["video_id"].value_counts()
    noms_x = youtube.noms_avec_x(exceptions)   # « A x B » du catalogue : un seul artiste (lot 5d)
    for video_id, titre_video, chaine, plateforme in distinctes.itertuples(index=False):
        cle_video = (video_id, titre_video, chaine, plateforme)
        info = infos.get(video_id)
        artiste, titre = youtube.artiste_et_titre(titre_video, chaine, noms_x)
        couche = couche_sans_catalogue(plateforme, titre_video, chaine, info)
        # Reconnue seulement aux indices (couche 4) et vue une seule fois : presque toujours une
        # interview ou un sketch (décidé le 14/12/2026, sur l'historique de Jules). Gardée seulement
        # si le catalogue la reconnaît (couche 3, plus sûre).
        if couche == "indices" and vues.get(video_id, 0) < VUES_MIN_INDICES:
            couche = None
        decisions[cle_video] = {"couche": couche, "info": info, "artiste": artiste, "titre": titre}
        if couche is None:
            a_chercher[cle_video] = regles.cle_son(titre, artiste, exceptions)

    # Couche 3 : seulement pour les vidéos que les autres couches n'ont pas reconnues.
    if a_chercher:
        par_video = magasin.ids_par_identifiants("youtube", sorted({c[0] for c in a_chercher}))
        par_cle = magasin.ids_par_cles("sons", sorted(set(a_chercher.values())))
        for cle_video, cle in a_chercher.items():
            if cle_video[0] in par_video or cle in par_cle:
                decisions[cle_video]["couche"] = "catalogue"

    lignes = []
    for date, plateforme, video_id, titre_video, chaine, ecart in videos[
            ["date_utc", "plateforme", "video_id", "titre_video", "chaine", "ecart"]].itertuples(index=False):
        decision = decisions[(video_id, titre_video, chaine, plateforme)]
        if decision["couche"] is None:
            bilan.ignorees += 1
            continue
        duree = decision["info"].duree if decision["info"] is not None else None
        plafond = duree if duree is not None else PLAFOND_SANS_DUREE
        secondes = int(plafond if pd.isna(ecart) else min(plafond, ecart))
        mix = duree is not None and duree > DUREE_MIX
        if mix:
            titre, artiste = titre_video, youtube.nom_de_chaine(chaine)
        else:
            titre, artiste = decision["titre"], decision["artiste"]
        lignes.append((date, plateforme, titre, artiste, video_id, secondes, mix))
        bilan.musique += 1
        bilan.mix += mix
        bilan.sans_duree += duree is None
        bilan.couches[decision["couche"]] += 1
    return _vers_tableau(lignes, import_id), bilan


def _vers_tableau(lignes: list[tuple], import_id: str) -> pd.DataFrame:
    tableau = pd.DataFrame(lignes, columns=["date_utc", "plateforme", "titre", "artiste", "id_plateforme",
                                            "secondes", "mix"])
    tableau["date_utc"] = pd.to_datetime(tableau["date_utc"], utc=True).astype("datetime64[s, UTC]")
    tableau = tableau.sort_values("date_utc", kind="stable").reset_index(drop=True)
    tableau["son_id"] = pd.array([None] * len(tableau), dtype="Int64")
    tableau["album"] = pd.Series([""] * len(tableau), dtype=object)   # YouTube ne donne pas d'album
    tableau["isrc"] = None
    tableau["secondes"] = tableau["secondes"].astype("int32")
    tableau["valide"] = tableau["secondes"].map(regles.est_valide).astype(bool)
    tableau["skip"] = ~tableau["valide"]
    tableau["mix"] = tableau["mix"].astype(bool)
    tableau["import_id"] = import_id
    tableau["autres_imports"] = ""
    return tableau[COLONNES]
