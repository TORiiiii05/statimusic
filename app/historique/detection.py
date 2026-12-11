"""Plateforme d'un export, d'après son contenu (lot 4b).

Un .zip ou un .json peut venir de Spotify ou de Google Takeout : seule l'extension ne
suffit pas. Le serveur regarde donc dedans au moment de la lecture, sans rien extraire :
noms des fichiers d'un zip, début d'un .json. Le lecteur de la plateforme revérifie
ensuite tout le contenu (un faux fichier finit en erreur, avec un message).
"""

import re
import zipfile
from pathlib import Path, PurePosixPath

from app.historique import deezer, spotify, youtube

_SPOTIFY = re.compile(r"^(Streaming_History_Audio_|StreamingHistory).*\.json$", re.IGNORECASE)
DEBUT_JSON = 64 * 1024


def plateforme_du_fichier(fichier: Path) -> str:
    extension = fichier.suffix.lower().lstrip(".")
    if extension == "xlsx":
        return deezer.PLATEFORME
    if extension in ("html", "htm"):
        return youtube.PLATEFORME
    if extension == "zip":
        try:
            with zipfile.ZipFile(fichier) as archive:
                noms = [i.filename for i in archive.infolist()[: youtube.NB_MAX_FICHIERS + 1]]
        except (zipfile.BadZipFile, OSError):
            return spotify.PLATEFORME   # zip illisible : le lecteur Spotify le refusera
        if any(_SPOTIFY.match(PurePosixPath(n).name) for n in noms):
            return spotify.PLATEFORME
        if youtube.nom_historique_dans_zip(noms) or any(n.startswith("Takeout/") for n in noms):
            return youtube.PLATEFORME
        return spotify.PLATEFORME
    if extension == "json":
        with open(fichier, "rb") as flux:
            debut = flux.read(DEBUT_JSON)
        if b'"ms_played"' in debut or b'"msPlayed"' in debut:
            return spotify.PLATEFORME
        if b'"titleUrl"' in debut or b'"header"' in debut:
            return youtube.PLATEFORME
        return spotify.PLATEFORME
    raise ValueError("extension inconnue")
