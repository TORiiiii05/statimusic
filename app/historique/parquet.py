"""Format du fichier d'historique (.parquet), le même pour toutes les plateformes.

Une ligne par écoute. Les dates sont gardées en UTC ; la conversion dans le
fuseau de l'utilisateur se fait au moment des calculs.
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
    ("valide", pa.bool_()),        # 30 s ou plus
    ("skip", pa.bool_()),          # moins de 30 s
    ("mix", pa.bool_()),           # vidéo YouTube de plus de 10 min (jamais pour Deezer)
    ("import_id", pa.string()),
])
COLONNES = SCHEMA.names


def vers_table(morceau: pd.DataFrame) -> pa.Table:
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
    table = pq.read_table(_source(chemin), columns=colonnes)
    return table.to_pandas(types_mapper={pa.int64(): pd.Int64Dtype()}.get)
