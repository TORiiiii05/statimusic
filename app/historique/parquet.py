"""Format du fichier d'historique (.parquet), le même pour toutes les plateformes.

Une ligne par écoute. Les dates sont gardées en UTC ; la conversion dans le
fuseau de l'utilisateur se fait au moment des calculs.

Imports d'une écoute (décidé le 09/12/2026, option B) : `import_id` est l'import qui
l'a apportée ; `autres_imports` liste, séparés par des virgules, les imports suivants
qui la contenaient aussi (écoute gardée une seule fois au dédoublonnage). Retirer un
import ne retire une écoute que si aucun autre import ne la contenait.
Les historiques écrits avant cette colonne se relisent avec « aucun autre import ».

`id_plateforme` (lot 4) : l'identifiant du son chez la plateforme d'écoute (son Spotify ;
vidéo YouTube au lot 4b). Rattaché au son du catalogue, jamais sa clé. Vide pour Deezer,
qui donne l'ISRC, et pour les historiques écrits avant cette colonne.
"""

from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

SCHEMA = pa.schema([
    ("date_utc", pa.timestamp("s", tz="UTC")),
    ("plateforme", pa.string()),
    ("son_id", pa.int64()),        # identifiant interne, rempli au rattachement au catalogue
    ("titre", pa.string()),        # titre d'origine
    ("artiste", pa.string()),      # champ artiste d'origine (peut contenir plusieurs artistes)
    ("album", pa.string()),
    ("isrc", pa.string()),
    ("secondes", pa.int32()),
    ("valide", pa.bool_()),        # à l'import : 10 s ou plus (les stats la recalculent, sons courts compris)
    ("skip", pa.bool_()),          # à l'import : moins de 10 s
    ("mix", pa.bool_()),           # vidéo YouTube de plus de 10 min (jamais pour Deezer)
    ("import_id", pa.string()),
    ("autres_imports", pa.string()),   # « id1,id2 », vide s'il n'y en a pas
    ("id_plateforme", pa.string()),    # identifiant du son chez la plateforme (Spotify…), ou vide
])
# Colonnes ajoutées après coup : valeur donnée aux historiques écrits avant elles.
_PAR_DEFAUT = {"autres_imports": "", "id_plateforme": None}
COLONNES = SCHEMA.names


def vers_table(morceau: pd.DataFrame) -> pa.Table:
    manquantes = {c: v for c, v in _PAR_DEFAUT.items() if c not in morceau}
    if manquantes:   # morceaux tout juste lus d'un export, historiques plus anciens
        morceau = morceau.assign(**manquantes)
    return pa.Table.from_pandas(morceau[COLONNES], schema=SCHEMA, preserve_index=False)


def _source(chemin):
    """Un chemin, ou un fichier en mémoire (io.BytesIO) pour le stockage Supabase."""
    return str(chemin) if isinstance(chemin, (str, Path)) else chemin


class EcrivainHistorique:
    """Écrit un .parquet morceau par morceau, sans tout garder en mémoire."""

    def __init__(self, chemin):
        self._ecrivain = pq.ParquetWriter(_source(chemin), SCHEMA, compression="zstd")

    def ecrire(self, morceau: pd.DataFrame) -> None:
        if len(morceau):
            self._ecrivain.write_table(vers_table(morceau))

    def fermer(self) -> None:
        self._ecrivain.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.fermer()


def lire(chemin, colonnes: list[str] | None = None) -> pd.DataFrame:
    """Relit l'historique ; « colonnes » limite la lecture à ce qui sert."""
    source = _source(chemin)
    presentes = pq.read_schema(source).names
    if hasattr(source, "seek"):
        source.seek(0)
    voulues = COLONNES if colonnes is None else colonnes
    table = pq.read_table(source, columns=[c for c in voulues if c in presentes])
    tableau = table.to_pandas(types_mapper={pa.int64(): pd.Int64Dtype()}.get)
    for colonne, valeur in _PAR_DEFAUT.items():
        if colonne in voulues and colonne not in presentes:
            tableau[colonne] = valeur   # historique écrit avant la colonne
    return tableau
