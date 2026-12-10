"""Lecture d'un export Deezer (.xlsx), par morceaux, pour tenir en mémoire.

Seule la feuille « 10_listeningHistory » est lue, et seulement 6 colonnes.
Les autres feuilles (infos du compte…) et les colonnes « IP Address »,
« Platform Name » et « Platform Model » ne sont jamais gardées.
Les dates de l'export sont en UTC (vérifié sur un vrai export le 06/12/2026).
"""

from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from zipfile import BadZipFile

import pandas as pd
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from app.historique.erreurs import ExportInvalide
from app.historique.parquet import COLONNES
from app.historique.regles import est_valide

PLATEFORME = "deezer"
FEUILLE = "10_listeningHistory"
COLONNES_UTILES = {
    "Song Title": "titre",
    "Artist": "artiste",
    "Album Title": "album",
    "ISRC": "isrc",
    "Listening Time": "secondes",
    "Date": "date_utc",
}
TAILLE_MORCEAU = 5000


def _texte(valeur) -> str:
    return "" if valeur is None else str(valeur).strip()


def _secondes(valeur) -> int:
    try:
        return max(0, int(float(valeur)))
    except (TypeError, ValueError):
        return 0


def _date_utc(valeur) -> datetime | None:
    if isinstance(valeur, datetime):
        date = valeur
    else:
        try:
            date = datetime.strptime(_texte(valeur), "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None
    return date.replace(tzinfo=timezone.utc) if date.tzinfo is None else date.astimezone(timezone.utc)


def lire_morceaux(source: Path | str, import_id: str, taille: int = TAILLE_MORCEAU) -> Iterator[pd.DataFrame]:
    """Donne l'historique par morceaux de « taille » lignes, dans l'ordre du fichier.

    Les lignes sans date lisible sont écartées. Le dédoublonnage se fait
    ensuite (voir app.historique.construction).
    """
    try:
        classeur = load_workbook(source, read_only=True, data_only=True)
    except (BadZipFile, InvalidFileException, KeyError) as erreur:
        raise ExportInvalide("Ce fichier ne ressemble pas à un export Deezer.") from erreur
    try:
        if FEUILLE not in classeur.sheetnames:
            raise ExportInvalide("Ce fichier ne ressemble pas à un export Deezer.")
        lignes = classeur[FEUILLE].iter_rows(values_only=True)
        entete = [_texte(c) for c in next(lignes, ())]
        manquantes = [c for c in COLONNES_UTILES if c not in entete]
        if manquantes:
            raise ExportInvalide("Ce fichier ne ressemble pas à un export Deezer.")
        positions = {nom: entete.index(col) for col, nom in COLONNES_UTILES.items()}

        paquet = []
        for ligne in lignes:
            date = _date_utc(ligne[positions["date_utc"]])
            if date is None:
                continue
            secondes = _secondes(ligne[positions["secondes"]])
            paquet.append((
                date,
                _texte(ligne[positions["titre"]]),
                _texte(ligne[positions["artiste"]]),
                _texte(ligne[positions["album"]]),
                _texte(ligne[positions["isrc"]]) or None,
                secondes,
            ))
            if len(paquet) >= taille:
                yield _vers_tableau(paquet, import_id)
                paquet = []
        if paquet:
            yield _vers_tableau(paquet, import_id)
    finally:
        classeur.close()


def _vers_tableau(paquet: list[tuple], import_id: str) -> pd.DataFrame:
    morceau = pd.DataFrame(paquet, columns=["date_utc", "titre", "artiste", "album", "isrc", "secondes"])
    morceau["date_utc"] = pd.to_datetime(morceau["date_utc"], utc=True).astype("datetime64[s, UTC]")
    morceau["plateforme"] = PLATEFORME
    morceau["son_id"] = pd.array([None] * len(morceau), dtype="Int64")
    morceau["secondes"] = morceau["secondes"].astype("int32")
    morceau["valide"] = morceau["secondes"].map(est_valide).astype(bool)
    morceau["skip"] = ~morceau["valide"]
    morceau["mix"] = False
    morceau["import_id"] = import_id
    morceau["autres_imports"] = ""
    morceau["id_plateforme"] = None   # Deezer donne l'ISRC
    return morceau[COLONNES]
