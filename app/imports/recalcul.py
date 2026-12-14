"""Recalcul des stats d'un utilisateur, en arrière-plan (lot 3).

Demandé quand un import est retiré dans Mes imports ou quand le fuseau horaire
change dans Paramètres (colonne recalcul_demande de la table utilisateurs).

1. L'historique garde seulement les écoutes d'au moins un import qui existe encore :
   chaque écoute connaît son import d'origine et les autres imports qui la
   contenaient (option B, voir app/historique/parquet.py). Retirer un vieil export
   garde donc les écoutes qu'un export plus récent contenait aussi.
2. Les résultats de la vue par défaut sont recalculés dans le fuseau de l'utilisateur.

Les anciennes stats restent affichées pendant ce temps. Une nouvelle demande arrivée
pendant le recalcul n'est pas perdue : la demande n'est effacée que si elle n'a pas changé.
Le recalcul peut être refait sans changer le résultat (coupure du serveur).
"""

import logging
from typing import Protocol


from app.historique import catalogue, regles
from app.imports import traitement
from app.imports.traitement import ESPACE_HISTORIQUES, chemin_historique, garder_ecoutes  # noqa: F401

journal = logging.getLogger(__name__)


class BaseRecalculs(traitement.BaseImports, Protocol):
    def recalculs_demandes(self) -> list[dict]:
        """Utilisateurs à recalculer : {id, fuseau, recalcul_demande}, les plus anciens d'abord."""

    def terminer_recalcul(self, utilisateur_id: str, demande: str) -> None:
        """Efface la demande, seulement si elle vaut encore `demande`."""


def recalculer(base: BaseRecalculs, stockage: traitement.Stockage, magasin: catalogue.MagasinCatalogue,
               utilisateur: dict, exceptions=None) -> None:
    uid = utilisateur["id"]
    contenu = stockage.telecharger(ESPACE_HISTORIQUES, chemin_historique(uid))
    if contenu is not None:
        historique = traitement._depuis_octets(contenu)
        del contenu
        gardees, change = garder_ecoutes(historique, base.ids_imports(uid))
        if change:
            if gardees.empty:
                stockage.effacer(ESPACE_HISTORIQUES, [chemin_historique(uid)])
            else:
                stockage.deposer(ESPACE_HISTORIQUES, chemin_historique(uid), traitement._en_octets(gardees))
        historique = gardees
    else:
        historique = traitement._depuis_octets(None)
    if exceptions is None:
        exceptions = regles.ARTISTES_AVEC_VIRGULE | magasin.noms_proteges()
    traitement.precalculer(base, magasin, uid, historique, utilisateur["fuseau"], exceptions)
    base.terminer_recalcul(uid, utilisateur["recalcul_demande"])


def recalculer_suivants(base: BaseRecalculs, stockage: traitement.Stockage, magasin: catalogue.MagasinCatalogue,
                        arreter=lambda: False, exceptions=None) -> int:
    """Traite les demandes en attente ; s'arrête dès qu'un import arrive (`arreter`)."""
    faits = 0
    for utilisateur in base.recalculs_demandes():
        if arreter():
            break
        try:
            recalculer(base, stockage, magasin, utilisateur, exceptions)
            faits += 1
        except Exception as erreur:  # noqa: BLE001 – les autres utilisateurs doivent passer
            journal.error("recalcul : échec (%s)", type(erreur).__name__)
    return faits
