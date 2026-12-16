"""Données d'un utilisateur : retrait d'un import, suppression du compte, ménage.

Suppression d'un compte (architecture_v2.md, « Suppression d'un compte (RGPD) ») :
fichier d'historique, exports envoyés, fichiers de travail, imports, résultats, amitiés et
lien d'invitation ; puis
le compte Supabase Auth, qui emporte sa ligne utilisateurs (cascade). Le catalogue
commun reste. Au lot 8, ajouter ici les jeux.

Fonctions écrites pour une « base » et un « stockage » : Supabase sur le site,
simulations en mémoire dans les tests.
"""

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Protocol

from app.imports.traitement import ESPACE_EXPORTS, ESPACE_HISTORIQUES, Stockage

journal = logging.getLogger(__name__)

EXPORT_ABANDONNE = timedelta(hours=24)   # l'autorisation d'envoi dure 2 h : large marge
ORPHELIN = timedelta(hours=1)
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


class BaseDonnees(Protocol):
    def imports_utilisateur(self, utilisateur_id: str) -> list[dict]: ...

    def supprimer_import(self, utilisateur_id: str, import_id: str) -> dict | None:
        """Efface l'import s'il appartient à l'utilisateur ; renvoie la ligne effacée."""

    def demander_recalcul(self, utilisateur_id: str) -> None: ...

    def effacer_tables(self, utilisateur_id: str) -> None:
        """Imports (d'abord : l'import en cours s'arrête), résumé, classements, blocs de
        résultats, amitiés et lien d'invitation."""

    def chemins_exports_attendus(self) -> set[str]:
        """Exports des imports en attente ou en cours (à ne pas effacer)."""

    def utilisateurs_existants(self, ids: list[str]) -> set[str]: ...


class StockageListable(Stockage, Protocol):
    def lister(self, espace: str, dossier: str) -> list[dict]:
        """Contenu direct du dossier : {nom, dossier (bool), cree_le (datetime ou None)}."""


def fichiers(stockage: StockageListable, espace: str, dossier: str, profondeur: int = 3) -> list[dict]:
    """Tous les fichiers sous `dossier` : {chemin, cree_le}."""
    trouves = []
    for entree in stockage.lister(espace, dossier):
        chemin = f"{dossier}/{entree['nom']}" if dossier else entree["nom"]
        if entree["dossier"]:
            if profondeur > 0:
                trouves += fichiers(stockage, espace, chemin, profondeur - 1)
        else:
            trouves.append({"chemin": chemin, "cree_le": entree.get("cree_le")})
    return trouves


def retirer_import(base: BaseDonnees, stockage: Stockage, utilisateur_id: str, import_id: str) -> bool:
    """Retire un import de l'utilisateur. False s'il n'existe pas ou n'est pas à lui.

    Ses écoutes quittent l'historique au recalcul, fait en arrière-plan ; s'il était en
    cours de traitement, l'import s'arrête de lui-même et efface ses fichiers de travail.
    """
    imp = base.supprimer_import(utilisateur_id, import_id)
    if imp is None:
        return False
    if imp.get("chemin_export"):
        stockage.effacer(ESPACE_EXPORTS, [imp["chemin_export"]])
    base.demander_recalcul(utilisateur_id)
    return True


def supprimer_donnees(base: BaseDonnees, stockage: StockageListable, utilisateur_id: str) -> None:
    """Tout ce qui appartient à l'utilisateur, sauf son compte Supabase Auth."""
    exports = {i["chemin_export"] for i in base.imports_utilisateur(utilisateur_id) if i.get("chemin_export")}
    base.effacer_tables(utilisateur_id)
    exports |= {f["chemin"] for f in fichiers(stockage, ESPACE_EXPORTS, utilisateur_id)}
    if exports:
        stockage.effacer(ESPACE_EXPORTS, sorted(exports))
    historiques = [f["chemin"] for f in fichiers(stockage, ESPACE_HISTORIQUES, utilisateur_id)]
    if historiques:
        stockage.effacer(ESPACE_HISTORIQUES, historiques)


def menage(base: BaseDonnees, stockage: StockageListable, maintenant: datetime | None = None) -> int:
    """Ménage horaire. Renvoie le nombre de fichiers effacés.

    - Exports abandonnés (fichier envoyé, import jamais lancé) de plus de 24 h.
    - Historiques restés d'un compte supprimé (un import qui tournait pendant la
      suppression a pu réécrire un fichier juste après).
    """
    maintenant = maintenant or datetime.now(timezone.utc)
    efface = 0

    attendus = base.chemins_exports_attendus()
    vieux = [f["chemin"] for f in fichiers(stockage, ESPACE_EXPORTS, "", profondeur=1)
             if f["chemin"] not in attendus and f["cree_le"] and maintenant - f["cree_le"] > EXPORT_ABANDONNE]
    if vieux:
        stockage.effacer(ESPACE_EXPORTS, vieux)
        efface += len(vieux)

    dossiers = [e["nom"] for e in stockage.lister(ESPACE_HISTORIQUES, "")
                if e["dossier"] and _UUID.fullmatch(e["nom"])]
    if dossiers:
        existants = base.utilisateurs_existants(dossiers)
        for dossier in dossiers:
            if dossier in existants:
                continue
            restes = [f["chemin"] for f in fichiers(stockage, ESPACE_HISTORIQUES, dossier)
                      if f["cree_le"] and maintenant - f["cree_le"] > ORPHELIN]
            if restes:
                stockage.effacer(ESPACE_HISTORIQUES, restes)
                efface += len(restes)
    if efface:
        journal.info("ménage : %s fichiers effacés", efface)
    return efface


def vider_utilisateur(client, utilisateur_id: str) -> None:
    """Scripts de développement : efface les données d'un compte (pas le compte), avec Supabase."""
    from app.imports.supabase import BaseSupabase, StockageSupabase

    supprimer_donnees(BaseSupabase(client), StockageSupabase(client), utilisateur_id)
