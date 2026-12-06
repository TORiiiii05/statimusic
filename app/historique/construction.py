"""Construction de l'historique .parquet à partir d'un export.

Lecture par morceaux → dédoublonnage → écriture au fur et à mesure : la mémoire
utilisée ne dépend pas de la taille de l'historique (hors clés de dédoublonnage).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from app.historique import deezer
from app.historique.dedoublonnage import Dedoublonneur
from app.historique.parquet import EcrivainHistorique


@dataclass
class Bilan:
    lues: int = 0
    gardees: int = 0
    doublons: int = 0
    valides: int = 0
    skips: int = 0


def historique_depuis_export_deezer(
    source: Path | str,
    destination: Path | str,
    import_id: str,
    cles_existantes: Iterable[tuple] = (),
    taille_morceau: int = deezer.TAILLE_MORCEAU,
) -> Bilan:
    bilan = Bilan()
    dedoublonneur = Dedoublonneur(cles_existantes)
    with EcrivainHistorique(destination) as ecrivain:
        for morceau in deezer.lire_morceaux(source, import_id, taille_morceau):
            bilan.lues += len(morceau)
            gardees = dedoublonneur.filtrer(morceau)
            ecrivain.ecrire(gardees)
            bilan.gardees += len(gardees)
            bilan.valides += int(gardees["valide"].sum())
            bilan.skips += int(gardees["skip"].sum())
    bilan.doublons = dedoublonneur.retirees
    return bilan
