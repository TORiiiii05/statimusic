"""Filtres des stats : période, unité, plateformes (lot 5b, architecture_v2.md, « Précalcul et filtres »).

- Les filtres choisis sont rangés dans la ligne de l'utilisateur (table utilisateurs,
  colonne filtres), jamais dans l'adresse des pages.
- Sans filtre (tout l'historique, en temps d'écoute, toutes plateformes), les pages lisent
  la vue par défaut, précalculée à l'import.
- Sinon, les résultats sont calculés à la demande depuis l'historique .parquet, en
  arrière-plan (un seul calcul à la fois sur le serveur : 512 Mo), puis gardés dans la table
  resultats (bloc « filtre:<clé> ») : un filtre déjà utilisé s'affiche aussitôt. Ce cache est
  effacé à chaque import, retrait d'import ou recalcul (remplacer_resultats vide la table),
  et à la suppression du compte. On garde les 10 derniers filtres calculés par utilisateur.
- Décidé le 13/12/2026 : « 30 derniers jours », « Cette année » et « L'année dernière » se
  comptent à partir d'aujourd'hui, dans le fuseau de l'utilisateur ; l'unité « Nombre
  d'écoutes » change tout ce qui montre une quantité (pas les skips) ; seules les plateformes
  importées sont proposées.
- Récaps (lot 5d, décidé le 13/12/2026) : ils suivent les plateformes et l'unité, jamais la
  période. Sans plateforme choisie et en temps d'écoute, ceux précalculés à l'import ; sinon
  calculés à la demande, puis gardés à part (bloc « recapfiltre:<période>_<clé> », 10 au plus).
"""

import logging
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Protocol
from zoneinfo import ZoneInfo

import pandas as pd

from app.stats import graphiques, vue_defaut

journal = logging.getLogger(__name__)

PERIODES = {
    "tout": "Tout l'historique",
    "30j": "30 derniers jours",
    "annee": "Cette année",
    "annee_derniere": "L'année dernière",
    "dates": "Choisir des dates…",
}
TEMPS, ECOUTES = "temps", "ecoutes"
UNITES = {TEMPS: "Temps d'écoute", ECOUTES: "Nombre d'écoutes"}
PLATEFORMES = {"deezer": "Deezer", "spotify": "Spotify", "youtube": "YouTube", "youtube_music": "YouTube Music"}
JOURS_RECENTS = 30
PREMIER_JOUR = date(2000, 1, 1)   # dates choisies : rien avant (ni après aujourd'hui), relecture du lot 5b
FILTRES_GARDES = 10
TAILLE_TOP = 50           # Top complet : « Les 50 premiers »
PREFIXE = "filtre:"
# Récaps calculés à la demande ; pas de « _ » dans le préfixe (il compte comme un joker
# dans la recherche « like » du cache), et rien qui commence comme les blocs « recap: ».
PREFIXE_RECAP = "recapfiltre:"
RECAPS_GARDES = 10
BLOCS = ("evolution", "horloge", "course", "skips")   # blocs qui suivent les filtres
# (la liste « recaps » aussi, quand le calcul l'a rangée : SourceFiltree.blocs)


class ErreurFiltres(Exception):
    """Choix refusé, avec le message à montrer (aucune donnée personnelle dedans)."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message
        self.champ = None   # erreur de tout le formulaire (partials/formulaires.html)


@dataclass(frozen=True)
class Filtres:
    periode: str = "tout"
    debut: date | None = None        # seulement pour « Choisir des dates… »
    fin: date | None = None
    unite: str = TEMPS
    plateformes: tuple[str, ...] = ()   # vide : toutes les plateformes

    # --- Lecture et écriture dans la table utilisateurs ---------------------------

    @classmethod
    def depuis_json(cls, donnees) -> "Filtres":
        """Filtres rangés ; tout ce qui est absent ou abîmé reprend la valeur par défaut."""
        if not isinstance(donnees, dict):
            return cls()
        periode = donnees.get("periode") if donnees.get("periode") in PERIODES else "tout"
        debut = fin = None
        if periode == "dates":
            try:
                debut, fin = date.fromisoformat(donnees["debut"]), date.fromisoformat(donnees["fin"])
            except (KeyError, TypeError, ValueError):
                periode = "tout"
            else:
                # Dates absurdes (an 1, an 9999) : le calcul ne saurait pas les traiter.
                if debut > fin or debut < PREMIER_JOUR or fin.year > 2100:
                    periode, debut, fin = "tout", None, None
        unite = donnees.get("unite") if donnees.get("unite") in UNITES else TEMPS
        plateformes = donnees.get("plateformes") or []
        plateformes = tuple(p for p in PLATEFORMES if isinstance(plateformes, list) and p in plateformes)
        return cls(periode, debut, fin, unite, plateformes)

    def en_json(self) -> dict:
        return {
            "periode": self.periode,
            "debut": self.debut.isoformat() if self.debut else None,
            "fin": self.fin.isoformat() if self.fin else None,
            "unite": self.unite,
            "plateformes": list(self.plateformes),
        }

    # --- Ce que veulent dire les filtres -------------------------------------------

    def selon(self, disponibles: list[str]) -> "Filtres":
        """Plateformes ramenées à celles encore importées (relecture du lot 5b) : un import retiré
        ne laisse pas un filtre vide. Aucune ou toutes restantes : « toutes plateformes »."""
        if not self.plateformes:
            return self
        restantes = tuple(p for p in self.plateformes if p in disponibles)
        if not restantes or set(restantes) == set(disponibles):
            restantes = ()
        return Filtres(self.periode, self.debut, self.fin, self.unite, restantes)

    @property
    def par_defaut(self) -> bool:
        """Vue précalculée à l'import : rien à calculer."""
        return self.periode == "tout" and self.unite == TEMPS and not self.plateformes

    def pour_recap(self) -> "Filtres":
        """Filtres d'un récap : les plateformes et l'unité, jamais la période (décidé le
        13/12/2026, lot 5d ; cadrage_v2.md, « Récap »)."""
        return Filtres(unite=self.unite, plateformes=self.plateformes)

    def bornes(self, aujourdhui: date) -> tuple[date | None, date | None]:
        """Premier et dernier jour inclus (None : pas de limite), dans le fuseau de l'utilisateur."""
        if self.periode == "30j":
            return aujourdhui - timedelta(days=JOURS_RECENTS - 1), aujourdhui
        if self.periode == "annee":
            return date(aujourdhui.year, 1, 1), aujourdhui
        if self.periode == "annee_derniere":
            return date(aujourdhui.year - 1, 1, 1), date(aujourdhui.year - 1, 12, 31)
        if self.periode == "dates":
            return self.debut, self.fin
        return None, None

    def cle(self, aujourdhui: date) -> str:
        """Clé du cache : les vraies dates, pas « 30 derniers jours » (qui change chaque jour)."""
        debut, fin = self.bornes(aujourdhui)
        return "_".join([
            debut.isoformat() if debut else "debut",
            fin.isoformat() if fin else "fin",
            self.unite,
            "+".join(self.plateformes) or "toutes",
        ])

    def periode_courte(self) -> str:
        """Pastille de période des pages détail : « Tout l'historique », « Du 01/05/2025 au 31/05/2025 »."""
        if self.periode == "dates":
            return f"Du {self.debut:%d/%m/%Y} au {self.fin:%d/%m/%Y}"
        return PERIODES[self.periode]

    def rappel(self) -> str:
        """« 30 derniers jours – en heures – toutes plateformes » (design_v2.md : séparé par un tiret)."""
        periode = self.periode_courte()
        unite = "en écoutes" if self.unite == ECOUTES else "en heures"
        plateformes = ", ".join(PLATEFORMES[p] for p in self.plateformes) or "toutes plateformes"
        return " – ".join([periode, unite, plateformes])


def aujourdhui(fuseau: str) -> date:
    return datetime.now(ZoneInfo(fuseau)).date()


def verifier(formulaire, disponibles: list[str], jour: date) -> Filtres:
    """Choix de la page Filtres → Filtres. `disponibles` : plateformes importées ; `jour` : aujourd'hui."""
    periode = formulaire.get("periode", "tout")
    if periode not in PERIODES:
        periode = "tout"
    debut = fin = None
    if periode == "dates":
        try:
            debut = date.fromisoformat(formulaire.get("debut", ""))
            fin = date.fromisoformat(formulaire.get("fin", ""))
        except ValueError:
            raise ErreurFiltres("Choisis une date de début et une date de fin.") from None
        if debut < PREMIER_JOUR or fin > jour:
            raise ErreurFiltres(f"Choisis des dates entre le {PREMIER_JOUR:%d/%m/%Y} et aujourd'hui.")
        if debut > fin:
            raise ErreurFiltres("La date de début doit venir avant la date de fin. "
                                "Le temps ne remonte pas, même ici.")
    unite = formulaire.get("unite", TEMPS)
    if unite not in UNITES:
        unite = TEMPS
    plateformes = ()
    if disponibles:
        cochees = [p for p in disponibles if p in formulaire.getlist("plateformes")]
        if not cochees:
            raise ErreurFiltres("Coche au moins une plateforme, sinon on n'a rien à compter.")
        if set(cochees) != set(disponibles):   # toutes cochées : « toutes plateformes »
            plateformes = tuple(p for p in PLATEFORMES if p in cochees)
    return Filtres(periode, debut, fin, unite, plateformes)


# --- Calcul ------------------------------------------------------------------------

def _minuit(jour: date, fuseau: str) -> pd.Timestamp:
    """Début du jour dans le fuseau de l'utilisateur, en UTC."""
    return (pd.Timestamp(jour.year, jour.month, jour.day)
            .tz_localize(fuseau, nonexistent="shift_forward", ambiguous=False).tz_convert("UTC"))


def filtrer(historique: pd.DataFrame, filtres: Filtres, fuseau: str, jour: date) -> pd.DataFrame:
    """Écoutes de la période (jours du fuseau de l'utilisateur) et des plateformes choisies."""
    debut, fin = filtres.bornes(jour)
    garde = pd.Series(True, index=historique.index)
    if debut is not None:
        garde &= historique["date_utc"] >= _minuit(debut, fuseau)
    if fin is not None:
        garde &= historique["date_utc"] < _minuit(fin + timedelta(days=1), fuseau)
    if filtres.plateformes:
        garde &= historique["plateforme"].isin(filtres.plateformes)
    return historique[garde]


def calculer(historique: pd.DataFrame, filtres: Filtres, fuseau: str, jour: date, exceptions=None) -> dict:
    """Résultats d'un filtre, prêts à ranger en JSON : résumé (None : aucune écoute), top 50 de
    chaque catégorie, évolution, horloge, course, skips. Mêmes règles que la vue par défaut."""
    # Préparé sur tout l'historique, puis filtré : les sons courts se reconnaissent à toutes
    # leurs écoutes, une écoute est valide ou non quel que soit le filtre (lot 5d).
    if historique.empty:
        return {"resume": None}
    tout = vue_defaut.preparer(historique, fuseau, exceptions)
    del historique
    df = filtrer(tout, filtres, fuseau, jour)
    # Section Récap : années et mois des plateformes choisies, quelle que soit la période.
    pour_recaps = filtrer(tout, filtres.pour_recap(), fuseau, jour)
    recaps = graphiques.liste_recaps(pour_recaps, list(filtres.plateformes) or None) if len(pour_recaps) else None
    del tout, pour_recaps
    if df.empty:
        return {"resume": None}
    tri = vue_defaut.TRI_ECOUTES if filtres.unite == ECOUTES else vue_defaut.TRI_TEMPS
    tous = vue_defaut.classer_tout(df, tri)
    mix = vue_defaut.classer_mix(df, tri)
    r = vue_defaut.resumer(df, tous)
    return {
        "resume": {"secondes": r.secondes, "jours": r.jours, "secondes_par_jour": r.secondes_par_jour,
                   "nb_artistes": r.artistes, "nb_ecoutes": r.ecoutes},
        "classements": {
            "artiste": graphiques.lignes_classement(tous.artistes, TAILLE_TOP),
            "son": graphiques.lignes_classement(tous.sons, TAILLE_TOP),
            "album": graphiques.lignes_classement(tous.albums, TAILLE_TOP),
            "mix": graphiques.lignes_classement(mix, TAILLE_TOP),
        },
        "evolution": graphiques.evolution(df),
        "horloge": graphiques.horloge(df),
        "course": graphiques.course(df, tous.artistes, valeur="valide" if filtres.unite == ECOUTES else "secondes"),
        "skips": graphiques.skips(df),
        "recaps": recaps,
    }


def calculer_recap(historique: pd.DataFrame, filtres: Filtres, cle: str, fuseau: str, exceptions=None,
                   jour: date | None = None) -> dict:
    """Récap d'une année ou d'un mois selon les plateformes et l'unité choisies (lot 5d).
    {"recap": None} : rien d'écouté sur ces plateformes à cette période (état vide)."""
    if historique.empty:
        return {"recap": None}
    tout = vue_defaut.preparer(historique, fuseau, exceptions)
    del historique
    choix = filtres.pour_recap()
    df = graphiques.periode_du_recap(filtrer(tout, choix, fuseau, jour or date.today()), cle)
    del tout
    if df.empty:
        return {"recap": None}
    tri = vue_defaut.TRI_ECOUTES if choix.unite == ECOUTES else vue_defaut.TRI_TEMPS
    return {"recap": graphiques.recap(df, tri)}


def completer_identifiants(contenu: dict, magasin) -> None:
    """Identifiant du catalogue des artistes et albums (et des sons non rattachés), pour
    demander leurs images, comme à l'import (traitement.precalculer)."""
    from app.imports import traitement

    if contenu.get("resume") is None:
        return
    a_chercher = {"artiste": set(), "album": set(), "son": set()}
    for categorie in a_chercher:
        a_chercher[categorie] |= {l["cle"] for l in contenu["classements"][categorie] if l["element"] is None}
    a_chercher["artiste"] |= {a["cle"] for a in contenu["course"]["artistes"]}
    a_chercher["artiste"] |= {s["cle"] for s in contenu["skips"]["artistes"] if s["element"] is None}
    a_chercher["son"] |= {s["cle"] for s in contenu["skips"]["sons"] if s["element"] is None}
    tables = {"artiste": "artistes", "album": "albums", "son": "sons"}
    ids = {c: (magasin.ids_par_cles(tables[c], sorted(cles)) if cles else {}) for c, cles in a_chercher.items()}
    for categorie, lignes in contenu["classements"].items():
        for ligne in lignes:
            if categorie in ids:
                ligne["element"] = traitement._element(ligne["element"], ids[categorie].get(ligne["cle"]))
    traitement._completer_blocs({"course": contenu["course"], "skips": contenu["skips"]}, ids)


# --- Cache des filtres ----------------------------------------------------------------

class CacheFiltres(Protocol):
    def version(self, utilisateur_id: str) -> str | None:
        """Date du dernier précalcul de la vue par défaut : elle change à chaque import ou recalcul."""

    def lire(self, utilisateur_id: str, cle: str) -> dict | None: ...

    def ranger(self, utilisateur_id: str, cle: str, contenu: dict) -> None:
        """Range le résultat, puis efface les plus anciens au-delà de FILTRES_GARDES."""

    def effacer(self, utilisateur_id: str, cle: str) -> None: ...


class CacheSupabase:
    """Table resultats (RLS : chacun lit ses lignes, seul le serveur écrit).

    `prefixe` et `gardes` : cache des filtres (« filtre: », 10) ou des fiches des pages détail
    (« fiche: », 30, lot 5c) ; chacun n'efface que ses propres blocs."""

    def __init__(self, client, prefixe: str = PREFIXE, gardes: int = FILTRES_GARDES):
        self.client = client
        self.prefixe = prefixe
        self.gardes = gardes

    def version(self, utilisateur_id):
        lignes = (self.client.table("resumes").select("calcule_le")
                  .eq("utilisateur_id", utilisateur_id).limit(1).execute().data)
        return lignes[0]["calcule_le"] if lignes else None

    def lire(self, utilisateur_id, cle):
        lignes = (self.client.table("resultats").select("contenu").eq("utilisateur_id", utilisateur_id)
                  .eq("bloc", self.prefixe + cle).limit(1).execute().data)
        return lignes[0]["contenu"] if lignes else None

    def ranger(self, utilisateur_id, cle, contenu):
        self.client.table("resultats").upsert({
            "utilisateur_id": utilisateur_id, "bloc": self.prefixe + cle, "contenu": contenu,
            "calcule_le": datetime.now(timezone.utc).isoformat(),
        }, returning="minimal").execute()
        lignes = (self.client.table("resultats").select("bloc").eq("utilisateur_id", utilisateur_id)
                  .like("bloc", self.prefixe + "%").order("calcule_le", desc=True).execute().data)
        anciens = [l["bloc"] for l in lignes[self.gardes:]]
        if anciens:
            (self.client.table("resultats").delete().eq("utilisateur_id", utilisateur_id)
             .in_("bloc", anciens).execute())

    def effacer(self, utilisateur_id, cle):
        (self.client.table("resultats").delete().eq("utilisateur_id", utilisateur_id)
         .eq("bloc", self.prefixe + cle).execute())


def calculer_et_ranger(utilisateur_id: str, fuseau: str, filtres: Filtres, jour: date,
                       stockage, magasin, cache: CacheFiltres) -> bool:
    """Calcule un filtre depuis l'historique et le range. False : l'historique a changé pendant
    le calcul (import, recalcul) ; rien n'est rangé, la page relancera le calcul."""
    def calcul(charger, exceptions):
        contenu = calculer(charger(), filtres, fuseau, jour, exceptions)
        completer_identifiants(contenu, magasin)
        return contenu

    return ranger_calcul(utilisateur_id, filtres.cle(jour), calcul, stockage, magasin, cache, "filtre")


def cle_recap(periode: str, filtres: Filtres, jour: date) -> str:
    """Clé du cache d'un récap filtré : « 2025-03_debut_fin_ecoutes_deezer+spotify »."""
    return f"{periode}_{filtres.pour_recap().cle(jour)}"


def completer_identifiants_recap(contenu: dict, magasin) -> None:
    """Identifiants du catalogue des éléments d'un récap filtré, comme à l'import."""
    from app.imports import traitement

    bloc = contenu.get("recap")
    if bloc is None:
        return
    a_chercher = {"artiste": set(), "album": set(), "son": set()}
    for categorie, liste in (("artiste", "artistes"), ("son", "sons"), ("album", "albums")):
        a_chercher[categorie] |= {l["cle"] for l in bloc[liste] if l["element"] is None}
    a_chercher["artiste"] |= {a["cle"] for a in bloc["course"]["artistes"]}
    tables = {"artiste": "artistes", "album": "albums", "son": "sons"}
    ids = {c: (magasin.ids_par_cles(tables[c], sorted(cles)) if cles else {}) for c, cles in a_chercher.items()}
    traitement._completer_blocs({"recap:filtre": bloc}, ids)


def calculer_et_ranger_recap(utilisateur_id: str, fuseau: str, filtres: Filtres, periode: str, jour: date,
                             stockage, magasin, cache: CacheFiltres) -> bool:
    """Récap filtré à la demande, rangé dans le cache des récaps (même circuit que les filtres)."""
    def calcul(charger, exceptions):
        contenu = calculer_recap(charger(), filtres, periode, fuseau, exceptions, jour)
        completer_identifiants_recap(contenu, magasin)
        return contenu

    return ranger_calcul(utilisateur_id, cle_recap(periode, filtres, jour), calcul, stockage, magasin, cache, "récap")


def ranger_calcul(utilisateur_id: str, cle: str, calcul, stockage, magasin, cache: CacheFiltres,
                  quoi: str) -> bool:
    """Lance `calcul(charger, exceptions)` et range son résultat sous `cle`, seulement si
    l'historique n'a pas changé pendant ce temps (filtres, fiches du lot 5c).

    `charger()` télécharge et lit l'historique : le calcul le passe directement à la fonction qui
    l'utilise, seule à le garder, et qui peut ainsi le libérer dès qu'il ne sert plus (mémoire)."""
    from app.historique import regles
    from app.imports import traitement

    debut = time.perf_counter()
    version = cache.version(utilisateur_id)
    def charger():
        octets = stockage.telecharger(traitement.ESPACE_HISTORIQUES, traitement.chemin_historique(utilisateur_id))
        return traitement._depuis_octets(octets, traitement._COLONNES_PRECALCUL)

    exceptions = regles.ARTISTES_AVEC_VIRGULE | magasin.noms_proteges()
    contenu = calcul(charger, exceptions)
    if cache.version(utilisateur_id) != version:
        return False
    cache.ranger(utilisateur_id, cle, contenu)
    # Un import a pu ranger ses résultats juste avant : le résultat, calculé sur l'ancien
    # historique, est alors effacé (relecture du lot 5b).
    if cache.version(utilisateur_id) != version:
        cache.effacer(utilisateur_id, cle)
        return False
    journal.info("%s calculé en %.1f s", quoi, time.perf_counter() - debut)
    return True


# --- Calculs en arrière-plan --------------------------------------------------------------

class Calculs:
    """Un seul calcul de filtre à la fois sur le serveur (mémoire), jamais deux fois le même."""

    def __init__(self):
        self._executeur = ThreadPoolExecutor(max_workers=1, thread_name_prefix="filtres")
        self._verrou = threading.Lock()
        self._en_cours: dict[tuple[str, str], Future] = {}
        self._erreurs: set[tuple[str, str]] = set()

    def etat(self, cle: tuple[str, str]) -> str | None:
        """« en_cours », « erreur », ou None (rien en cours : fini, ou jamais lancé)."""
        with self._verrou:
            if cle in self._en_cours:
                return "en_cours"
            return "erreur" if cle in self._erreurs else None

    def lancer(self, cle: tuple[str, str], travail) -> None:
        """Lance `travail` s'il ne tourne pas déjà pour cette clé (une erreur passée est oubliée)."""
        with self._verrou:
            if cle in self._en_cours:
                return
            self._erreurs.discard(cle)
            self._en_cours[cle] = self._executeur.submit(self._faire, cle, travail)

    def _faire(self, cle, travail):
        try:
            travail()
        except Exception as erreur:  # noqa: BLE001 – la page affiche l'erreur, le serveur continue
            journal.error("filtre : échec du calcul (%s)", type(erreur).__name__)
            with self._verrou:
                self._erreurs.add(cle)
        finally:
            with self._verrou:
                self._en_cours.pop(cle, None)

    def attendre(self, delai: float = 30) -> None:
        """Attend la fin des calculs lancés (tests, mesures)."""
        with self._verrou:
            futurs = list(self._en_cours.values())
        for futur in futurs:
            try:
                futur.result(timeout=delai)
            except Exception:  # noqa: BLE001 – déjà noté par _faire
                pass


CALCULS = Calculs()
