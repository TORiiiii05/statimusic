"""Lecture d'un export Spotify « historique de streaming étendu » (.zip ou .json), par morceaux.

Seul l'historique étendu est accepté (décidé le 10/12/2026) : il couvre tout depuis
la création du compte et donne l'identifiant de chaque son. L'export rapide du compte
(une seule année, heure à la minute près) est refusé avec un message qui dit quoi demander.

Dans le zip, seuls les fichiers « Streaming_History_Audio_*.json » sont lus, un après
l'autre. Les vidéos, les podcasts et les livres audio sont écartés. De chaque écoute,
on ne garde que la date, la durée écoutée, le titre, l'artiste, l'album et l'identifiant
du son : l'adresse IP, le pays, l'appareil et le reste ne sont jamais lus.

Dates : « ts » est l'heure de fin d'écoute, en UTC. On garde l'heure de début (fin moins
la durée écoutée), comme pour Deezer : l'horloge et les découvertes restent cohérentes
entre plateformes.

Featurings : l'export ne donne qu'un artiste. Ceux d'un « (feat. X, Y) » du titre sont
ajoutés au champ artiste, pour que le featuring compte pour chacun (cadrage_v2.md).
"""

import json
import re
import zipfile
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath

import pandas as pd

from app.historique import regles
from app.historique.erreurs import ExportInvalide
from app.historique.parquet import COLONNES

PLATEFORME = "spotify"
TAILLE_MORCEAU = 5000
# Spotify découpe l'historique en fichiers d'environ 12 Mo. Au-delà de ce plafond, ce
# n'est pas un export Spotify (ou c'est une « bombe zip » : un petit fichier qui se
# décompresse en plusieurs gigaoctets). Rien n'est jamais extrait sur le disque.
# Un fichier lu prend en mémoire environ deux fois sa taille : 30 Mo laisse de la marge
# sous les 512 Mo du serveur (relecture du lot 4), avec plus du double d'un vrai fichier.
TAILLE_MAX_JSON = 30 * 1024 * 1024
NB_MAX_FICHIERS = 1000

_AUDIO = re.compile(r"^Streaming_History_Audio_.*\.json$", re.IGNORECASE)
_EXPORT_RAPIDE = re.compile(r"^StreamingHistory.*\.json$", re.IGNORECASE)
_PREFIXE_SON = "spotify:track:"
_FEAT_DANS_TITRE = re.compile(r"[\(\[]\s*(?:feat\.?|ft\.?|featuring|with)\s+([^\)\]]+)[\)\]]", re.IGNORECASE)
# Seulement la virgule, comme pour le champ artiste de Deezer (relecture du lot 4, option A) :
# « feat. Mumford & Sons » reste un seul artiste, au prix de « feat. X & Y » compté comme un seul.
_SEPARATEURS_FEAT = re.compile(r"\s*,\s*")

MESSAGE_INVALIDE = "Ce fichier ne ressemble pas à un export Spotify."
MESSAGE_EXPORT_RAPIDE = (
    "C'est l'export rapide de Spotify (une seule année). Demande plutôt "
    "l'« historique de streaming étendu » : il contient tout, depuis tes débuts."
)


def _texte(valeur) -> str:
    return "" if valeur is None else str(valeur).strip()


def _fin_utc(valeur) -> datetime | None:
    try:
        date = datetime.fromisoformat(_texte(valeur).replace("Z", "+00:00"))
    except ValueError:
        return None
    return date.replace(tzinfo=timezone.utc) if date.tzinfo is None else date.astimezone(timezone.utc)


def _millisecondes(valeur) -> int:
    try:
        return max(0, int(valeur))
    except (TypeError, ValueError):
        return 0


def artistes_avec_featurings(artiste: str, titre: str) -> str:
    """« Kalo » + « Feu de camp (feat. Mira Sol, Opale) » → « Kalo, Mira Sol, Opale »."""
    noms = [artiste] if artiste else []
    vus = {regles.normaliser(artiste)} if artiste else set()
    for groupe in _FEAT_DANS_TITRE.findall(titre or ""):
        for nom in _SEPARATEURS_FEAT.split(groupe):
            nom = nom.strip()
            if nom and regles.normaliser(nom) not in vus:
                vus.add(regles.normaliser(nom))
                noms.append(nom)
    return ", ".join(noms)


def _ecoute(entree) -> tuple | None:
    """Une entrée du fichier → (début UTC, titre, artiste, album, id du son, secondes), ou None."""
    if not isinstance(entree, dict):
        return None
    if entree.get("episode_name") or entree.get("audiobook_title") or entree.get("audiobook_chapter_title"):
        return None   # podcast ou livre audio
    titre = _texte(entree.get("master_metadata_track_name"))
    fin = _fin_utc(entree.get("ts"))
    if not titre or fin is None:
        return None
    millisecondes = _millisecondes(entree.get("ms_played"))
    debut = (fin - timedelta(milliseconds=millisecondes)).replace(microsecond=0)
    artiste = _texte(entree.get("master_metadata_album_artist_name"))
    uri = _texte(entree.get("spotify_track_uri"))
    son = uri[len(_PREFIXE_SON):] if uri.startswith(_PREFIXE_SON) else ""
    return (
        debut,
        titre,
        artistes_avec_featurings(artiste, titre),
        _texte(entree.get("master_metadata_album_album_name")),
        son or None,
        millisecondes // 1000,
    )


def _entrees(contenu: bytes) -> list:
    """Le contenu d'un fichier .json de l'historique étendu, vérifié."""
    try:
        entrees = json.loads(contenu)
    except (UnicodeDecodeError, ValueError) as erreur:
        raise ExportInvalide(MESSAGE_INVALIDE) from erreur
    if not isinstance(entrees, list):
        raise ExportInvalide(MESSAGE_INVALIDE)
    premiere = next((e for e in entrees if isinstance(e, dict)), None)
    if premiere is None:
        return []
    if "msPlayed" in premiere and "ms_played" not in premiere:
        raise ExportInvalide(MESSAGE_EXPORT_RAPIDE)
    if "ms_played" not in premiere or "ts" not in premiere:
        raise ExportInvalide(MESSAGE_INVALIDE)
    return entrees


def _lire_borne(fichier, taille_annoncee: int) -> bytes:
    if taille_annoncee > TAILLE_MAX_JSON:
        raise ExportInvalide(MESSAGE_INVALIDE)
    contenu = fichier.read(TAILLE_MAX_JSON + 1)   # la taille annoncée peut mentir
    if len(contenu) > TAILLE_MAX_JSON:
        raise ExportInvalide(MESSAGE_INVALIDE)
    return contenu


def _fichiers(source: Path) -> Iterator[list]:
    """Écoutes de chaque fichier d'historique audio, un fichier à la fois (mémoire).

    Le contenu brut est libéré dès qu'il est déchiffré, avant de passer la main : un seul
    fichier est en mémoire à la fois, jamais sous ses deux formes en même temps.
    """
    for contenu in _contenus(source):
        entrees = _entrees(contenu)
        del contenu
        yield entrees
        del entrees


def _contenus(source: Path) -> Iterator[bytes]:
    """Contenu de chaque fichier d'historique audio, un à la fois."""
    if not zipfile.is_zipfile(source):
        with open(source, "rb") as fichier:
            contenu = _lire_borne(fichier, source.stat().st_size)
        yield contenu
        return
    try:
        archive = zipfile.ZipFile(source)
    except (zipfile.BadZipFile, OSError) as erreur:
        raise ExportInvalide(MESSAGE_INVALIDE) from erreur
    with archive:
        infos = archive.infolist()
        if len(infos) > NB_MAX_FICHIERS:
            raise ExportInvalide(MESSAGE_INVALIDE)
        noms = {info.filename: PurePosixPath(info.filename).name for info in infos if not info.is_dir()}
        audio = sorted((nom for nom, court in noms.items() if _AUDIO.match(court)), key=lambda n: noms[n])
        if not audio:
            if any(_EXPORT_RAPIDE.match(court) for court in noms.values()):
                raise ExportInvalide(MESSAGE_EXPORT_RAPIDE)
            raise ExportInvalide(MESSAGE_INVALIDE)
        for nom in audio:
            try:
                with archive.open(nom) as fichier:
                    contenu = _lire_borne(fichier, archive.getinfo(nom).file_size)
            except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError) as erreur:
                raise ExportInvalide(MESSAGE_INVALIDE) from erreur   # zip abîmé ou chiffré
            yield contenu
            del contenu


def lire_morceaux(source: Path | str, import_id: str, taille: int = TAILLE_MORCEAU) -> Iterator[pd.DataFrame]:
    """Donne l'historique par morceaux de « taille » écoutes, fichier après fichier.

    Le dédoublonnage se fait ensuite, comme pour Deezer (plateforme + instant + titre).
    """
    paquet = []
    for entrees in _fichiers(Path(source)):
        entrees.reverse()
        while entrees:
            ecoute = _ecoute(entrees.pop())   # chaque entrée est libérée dès qu'elle est lue
            if ecoute is None:
                continue
            paquet.append(ecoute)
            if len(paquet) >= taille:
                yield _vers_tableau(paquet, import_id)
                paquet = []
        del entrees
    if paquet:
        yield _vers_tableau(paquet, import_id)


def _vers_tableau(paquet: list[tuple], import_id: str) -> pd.DataFrame:
    morceau = pd.DataFrame(paquet, columns=["date_utc", "titre", "artiste", "album", "id_plateforme", "secondes"])
    morceau["date_utc"] = pd.to_datetime(morceau["date_utc"], utc=True).astype("datetime64[s, UTC]")
    morceau["plateforme"] = PLATEFORME
    morceau["son_id"] = pd.array([None] * len(morceau), dtype="Int64")
    morceau["isrc"] = None   # l'export Spotify ne donne pas l'ISRC
    morceau["secondes"] = morceau["secondes"].astype("int32")
    morceau["valide"] = morceau["secondes"].map(regles.est_valide).astype(bool)
    morceau["skip"] = ~morceau["valide"]
    morceau["mix"] = False   # les mix ne concernent que YouTube (lot 4b)
    morceau["import_id"] = import_id
    morceau["autres_imports"] = ""
    morceau["album"] = morceau["album"].astype(object)
    return morceau[COLONNES]
