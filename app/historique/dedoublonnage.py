"""Dédoublonnage des écoutes.

Deux écoutes sont des doublons si elles ont la même plateforme, le même instant
(en UTC) et le même titre. Des plateformes différentes ne se comparent jamais.

YouTube et YouTube Music (décidé le 11/12/2026, relecture du lot 4b, option B) :
l'identifiant de la vidéo remplace le titre. Le titre gardé dépend de ce qu'a répondu
l'API (un mix garde le titre entier, sinon il est découpé) et l'auteur peut renommer
sa vidéo entre deux exports : le même historique réimporté compterait deux fois.
Comparer l'instant UTC, et pas l'heure affichée, garde les deux écoutes de
la nuit du retour à l'heure d'hiver (02:30 vécu deux fois).

Les écoutes déjà dans l'historique sont notées (`communes`) : l'import qui les
contenait aussi est ajouté à leurs « autres imports » (voir parquet.py).
"""

from collections.abc import Iterable

import pandas as pd


PLATEFORMES_PAR_VIDEO = {"youtube", "youtube_music"}


def cles(tableau: pd.DataFrame) -> Iterable[tuple]:
    # Toujours en secondes : un .parquet relu peut rendre des nanosecondes.
    instants = tableau["date_utc"].dt.as_unit("s").astype("int64")
    titres = tableau["titre"]
    if "id_plateforme" in tableau:
        videos = tableau["id_plateforme"].fillna("").astype(str)
        par_video = tableau["plateforme"].isin(PLATEFORMES_PAR_VIDEO) & (videos != "")
        if par_video.any():
            titres = titres.where(~par_video, "video:" + videos)
    return zip(tableau["plateforme"], instants, titres)


class Dedoublonneur:
    def __init__(self, cles_existantes: Iterable[tuple] = ()):
        self._existantes = set(cles_existantes)
        self._vues = set()
        self.communes: set[tuple] = set()   # écoutes du fichier déjà dans l'historique
        self.retirees = 0

    def filtrer(self, morceau: pd.DataFrame) -> pd.DataFrame:
        garder = []
        for cle in cles(morceau):
            if cle in self._existantes:
                self.communes.add(cle)
                garder.append(False)
            elif cle in self._vues:
                garder.append(False)       # doublon à l'intérieur du fichier
            else:
                self._vues.add(cle)
                garder.append(True)
        self.retirees += garder.count(False)
        return morceau[garder]
