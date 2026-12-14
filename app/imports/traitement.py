"""Déroulé d'un import, étape par étape (architecture_v2.md, « Import »).

Étapes, enregistrées dans la table imports :
1. lecture        : l'export est téléchargé, sa plateforme reconnue d'après son contenu,
                    puis il est lu morceau par morceau ; chaque morceau terminé est
                    déposé dans le stockage et noté ;
1b. youtube       : YouTube seulement (rien à faire pour les autres) : infos des vidéos
                    (API YouTube Data, avec son cache), durée écoutée, musique ou pas,
                    mix ; seules les écoutes de musique continuent ;
2. dedoublonnage  : écoutes déjà présentes (dans l'historique ou dans le fichier) retirées ;
                    celles de l'historique sont notées, pour leur ajouter cet import ;
3. catalogue      : chaque écoute est rattachée à un son du catalogue commun, et les
                    sons entrent dans la file des recherches MusicBrainz ;
4. historique     : les nouvelles écoutes rejoignent l'historique .parquet de l'utilisateur,
                    et cet import s'ajoute aux « autres imports » des écoutes communes ;
5. precalcul      : résultats de la vue par défaut, rangés dans resumes et classements ;
6. nettoyage      : l'export envoyé et les fichiers de travail sont effacés ;
puis statut « termine ».

Le serveur peut s'arrêter à tout moment (redémarrage quotidien) : ses fichiers
locaux sont alors perdus. Chaque étape ne lit donc que ce qui est dans Supabase,
et peut être refaite sans changer le résultat. Un import coupé reprend à
l'étape notée, et pendant la lecture au premier morceau non noté.
"""

import io
import logging
import tempfile
from collections import deque
from contextlib import closing
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from app.catalogue import file
from app.historique import catalogue, deezer, parquet, regles, spotify, youtube, youtube_musique
from app.historique.detection import plateforme_du_fichier
from app.historique.youtube_api import CacheMemoire, SourceYouTube
from app.historique.dedoublonnage import Dedoublonneur, cles
from app.historique.erreurs import ExportInvalide
from app.stats import details, suggestions, vue_defaut

journal = logging.getLogger(__name__)

ESPACE_EXPORTS = "exports"
ESPACE_HISTORIQUES = "historiques"
ETAPES = ["lecture", "youtube", "dedoublonnage", "catalogue", "historique", "precalcul", "nettoyage"]
# Lecteur de l'export de chaque plateforme. YouTube : entrées « brutes » (toutes les
# entrées de l'historique, pubs comprises), triées ensuite à l'étape youtube.
LECTEURS = {
    deezer.PLATEFORME: deezer.lire_morceaux,
    spotify.PLATEFORME: spotify.lire_morceaux,
    youtube.PLATEFORME: lambda fichier, _import_id, taille: youtube.lire_brut(fichier, taille),
}


class BaseImports(Protocol):
    """Table imports et résultats précalculés (Supabase sur le site, simulée dans les tests)."""

    def prendre_suivant(self) -> dict | None:
        """L'import à traiter : d'abord un import commencé, sinon le plus ancien en attente.

        Un import en attente passe « en_cours ». Renvoie None s'il n'y a rien à faire.
        """

    def mettre_a_jour(self, import_id: str, champs: dict) -> bool:
        """False si l'import n'existe plus (retiré par l'utilisateur, compte supprimé)."""

    def fuseau(self, utilisateur_id: str) -> str:
        """Fuseau horaire choisi par l'utilisateur."""

    def utilisateur_existe(self, utilisateur_id: str) -> bool: ...

    def remplacer_resultats(self, utilisateur_id: str, resume: dict | None, classements: list[dict],
                            blocs: dict[str, dict]) -> None:
        """Remplace le résumé, les classements et les blocs (graphiques, récaps…) de l'utilisateur."""

    def ids_imports(self, utilisateur_id: str) -> set[str]:
        """Imports de l'utilisateur qui existent encore (tous statuts)."""


class Stockage(Protocol):
    def telecharger(self, espace: str, chemin: str) -> bytes | None:
        """Contenu du fichier, ou None s'il n'existe pas."""

    def deposer(self, espace: str, chemin: str, contenu: bytes) -> None:
        """Dépose le fichier (en remplaçant celui qui existe)."""

    def effacer(self, espace: str, chemins: list[str]) -> None:
        """Efface les fichiers (ceux qui n'existent pas sont ignorés)."""


def garder_ecoutes(historique: pd.DataFrame, existants: set[str]) -> tuple[pd.DataFrame, bool]:
    """Garde chaque écoute qui a au moins un import encore là.

    Ses imports (l'origine, puis les autres) sont réduits à ceux qui existent ; le premier
    restant devient son import d'origine. Renvoie aussi si quelque chose a changé.
    """
    origines, autres = [], []
    for origine, texte in zip(historique["import_id"], historique["autres_imports"].fillna("")):
        restants = [i for i in [origine, *texte.split(",")] if i and i in existants]
        origines.append(restants[0] if restants else None)
        autres.append(",".join(restants[1:]))
    resultat = historique.assign(import_id=origines, autres_imports=autres)
    resultat = resultat[resultat["import_id"].notna()]
    change = (len(resultat) != len(historique)
              or not resultat["import_id"].equals(historique["import_id"])
              or not resultat["autres_imports"].equals(historique["autres_imports"].fillna("")))
    return resultat, change


class ErreurImport(Exception):
    """Erreur à montrer telle quelle à l'utilisateur (aucune donnée personnelle dedans)."""


class ImportAnnule(Exception):
    """L'import a disparu pendant son traitement : retiré dans Mes imports, ou compte supprimé."""


def chemin_historique(utilisateur_id: str) -> str:
    return f"{utilisateur_id}/historique.parquet"


def _dossier_travail(imp: dict) -> str:
    return f"{imp['utilisateur_id']}/imports/{imp['id']}"


def _chemin_morceau(imp: dict, numero: int) -> str:
    return f"{_dossier_travail(imp)}/morceau_{numero:05d}.parquet"


def _chemin_brut(imp: dict, numero: int) -> str:
    return f"{_dossier_travail(imp)}/brut_{numero:05d}.parquet"


def _en_octets(tableau: pd.DataFrame) -> bytes:
    tampon = io.BytesIO()
    with parquet.EcrivainHistorique(tampon) as ecrivain:
        ecrivain.ecrire(tableau)
    return tampon.getvalue()


def _depuis_octets(contenu: bytes | None, colonnes: list[str] | None = None) -> pd.DataFrame:
    """Relit un .parquet ; « colonnes » limite la lecture à ce qui sert (mémoire)."""
    if contenu is None:
        return pd.DataFrame({c: pd.Series(dtype=t) for c, t in _TYPES_VIDES.items()
                             if colonnes is None or c in colonnes})
    return parquet.lire(io.BytesIO(contenu), colonnes)


_TYPES_VIDES = {
    "date_utc": "datetime64[s, UTC]", "plateforme": object, "son_id": "Int64", "titre": object,
    "artiste": object, "album": object, "isrc": object, "secondes": "int32", "valide": bool,
    "skip": bool, "mix": bool, "import_id": object, "autres_imports": object, "id_plateforme": object,
}

# Seules colonnes relues par le dédoublonnage et par le précalcul.
_COLONNES_DEDOUBLONNAGE = ["plateforme", "date_utc", "titre", "id_plateforme", "import_id", "autres_imports"]
_COLONNES_PRECALCUL = ["date_utc", "plateforme", "son_id", "titre", "artiste", "album", "secondes", "valide", "mix"]


class Import:
    """Traite un import, en reprenant à l'étape notée dans la table imports."""

    def __init__(self, imp: dict, base: BaseImports, stockage: Stockage,
                 magasin: catalogue.MagasinCatalogue, taille_morceau: int = deezer.TAILLE_MORCEAU,
                 fuseau: str | None = None, exceptions=None, youtube: SourceYouTube | None = None):
        self.imp = imp
        self.base = base
        self.stockage = stockage
        self.magasin = magasin
        self.fuseau = fuseau  # None : celui de l'utilisateur
        self.exceptions = exceptions  # None : liste fixe + noms à virgule du catalogue
        # Infos des vidéos YouTube. None : aucune (tri sans l'API, durée plafonnée).
        self.youtube = youtube or SourceYouTube(CacheMemoire(), None)
        self.avancement = dict(imp.get("avancement") or {})
        # Même découpage qu'au premier passage : sinon les morceaux notés ne correspondent plus.
        self.avancement.setdefault("taille_morceau", taille_morceau)

    @property
    def id(self) -> str:
        return self.imp["id"]

    @property
    def utilisateur_id(self) -> str:
        return self.imp["utilisateur_id"]

    def noter(self, etape: str | None = None, **champs) -> None:
        if etape is not None:
            self.imp["etape"] = etape
            champs["etape"] = etape
        champs["avancement"] = self.avancement
        champs["maj_le"] = datetime.now(timezone.utc).isoformat()
        if self.base.mettre_a_jour(self.id, champs) is False:
            raise ImportAnnule

    def traiter(self) -> None:
        if self.imp.get("statut") == "termine":
            return
        if self.imp.get("plateforme") not in LECTEURS:
            raise ErreurImport("Cette plateforme n'est pas encore prise en charge.")
        if self.exceptions is None:
            self.exceptions = self._exceptions_du_catalogue()
        etapes: dict[str, Callable[[], None]] = {
            "lecture": self.lecture,
            "youtube": self.tri_youtube,
            "dedoublonnage": self.dedoublonnage,
            "catalogue": self.rattachement,
            "historique": self.historique,
            "precalcul": self.precalcul,
            "nettoyage": self.nettoyage,
        }
        debut = ETAPES.index(self.imp.get("etape") or "lecture")
        for etape in ETAPES[debut:]:
            if self.imp.get("etape") != etape:
                self.noter(etape)
            journal.info("import %s : étape %s", self.id, etape)
            etapes[etape]()
        self.noter(statut="termine")

    def _exceptions_du_catalogue(self) -> set[str]:
        """Artistes à ne pas couper à la virgule : la liste fixe et ceux du catalogue.

        Relevés au premier passage et gardés dans l'avancement : après une coupure,
        l'import reprend avec exactement les mêmes, même si le catalogue a changé.
        """
        if "exceptions" not in self.avancement:
            self.avancement["exceptions"] = sorted(self.magasin.noms_proteges())
        return regles.ARTISTES_AVEC_VIRGULE | set(self.avancement["exceptions"])

    # 1. Lecture -------------------------------------------------------------

    @property
    def est_youtube(self) -> bool:
        return self.imp.get("plateforme") == youtube.PLATEFORME

    def lecture(self) -> None:
        contenu = self.stockage.telecharger(ESPACE_EXPORTS, self.imp["chemin_export"])
        if contenu is None:
            raise ErreurImport("Le fichier envoyé est introuvable : renvoie-le.")
        with tempfile.TemporaryDirectory() as dossier:
            fichier = Path(dossier) / ("export" + Path(self.imp["chemin_export"]).suffix.lower())
            fichier.write_bytes(contenu)
            del contenu
            plateforme = plateforme_du_fichier(fichier)
            if plateforme != self.imp.get("plateforme"):
                # Un .zip ou un .json : Spotify ou Google, d'après ce qu'il contient.
                self.imp["plateforme"] = plateforme
                self.noter(plateforme=plateforme)
            # YouTube : morceaux « bruts », triés à l'étape suivante.
            cle, chemin, en_octets = (("morceaux_bruts", _chemin_brut, youtube.brut_en_octets) if self.est_youtube
                                      else ("morceaux", _chemin_morceau, _en_octets))
            deja = self.avancement.get(cle, 0)
            try:
                morceaux = LECTEURS[plateforme](fichier, self.id, self.avancement["taille_morceau"])
                # closing : le fichier est fermé même si la lecture s'arrête en route
                # (sous Windows, un fichier ouvert ne peut pas être effacé).
                with closing(morceaux):
                    for numero, morceau in enumerate(morceaux):
                        if numero < deja:
                            continue
                        self.stockage.deposer(ESPACE_HISTORIQUES, chemin(self.imp, numero), en_octets(morceau))
                        self._noter_periode(morceau)
                        self.avancement[cle] = numero + 1
                        self.avancement["lues"] = self.avancement.get("lues", 0) + len(morceau)
                        self.noter()
            except ExportInvalide as erreur:
                raise ErreurImport(str(erreur)) from erreur
        self.avancement.setdefault(cle, 0)
        self.avancement.setdefault("lues", 0)
        self.noter(premiere_ecoute=self.avancement.get("premiere"),
                   derniere_ecoute=self.avancement.get("derniere"))

    def _noter_periode(self, morceau: pd.DataFrame) -> None:
        """Période couverte par le fichier : pour l'affichage seulement."""
        if morceau.empty:
            return
        premiere = morceau["date_utc"].min().isoformat()
        derniere = morceau["date_utc"].max().isoformat()
        # Même format partout (UTC, en secondes) : la comparaison de textes suit l'ordre des dates.
        if premiere < self.avancement.get("premiere", "9999"):
            self.avancement["premiere"] = premiere
        if derniere > self.avancement.get("derniere", ""):
            self.avancement["derniere"] = derniere

    # 1b. YouTube : musique ou pas, durée écoutée --------------------------

    def tri_youtube(self) -> None:
        """Toutes les entrées brutes → écoutes de musique, au format commun.

        Peut être refait sans changer le résultat : les infos déjà reçues de l'API
        sont dans le cache, et les morceaux sont réécrits en entier.
        """
        if not self.est_youtube:
            return
        bruts = [youtube.brut_depuis_octets(self.stockage.telecharger(ESPACE_HISTORIQUES, _chemin_brut(self.imp, n)))
                 for n in range(self.avancement.get("morceaux_bruts", 0))]
        brut = (pd.concat(bruts, ignore_index=True) if bruts
                else youtube.vers_tableau_brut([]))
        del bruts
        ids = sorted(set(brut.loc[brut["garder"], "video_id"]))
        infos, bilan_api = self.youtube.infos(ids)
        ecoutes, bilan = youtube_musique.convertir(brut, infos, self.magasin, self.id, self.exceptions)
        del brut, infos
        taille = self.avancement["taille_morceau"]
        nombre = 0
        for nombre, debut in enumerate(range(0, len(ecoutes), taille), start=1):
            self.stockage.deposer(ESPACE_HISTORIQUES, _chemin_morceau(self.imp, nombre - 1),
                                  _en_octets(ecoutes.iloc[debut:debut + taille]))
        self.avancement["morceaux"] = nombre
        self.avancement["youtube"] = {
            **bilan.en_dict(),
            "api_demandees": bilan_api.demandees, "api_demandes": bilan_api.demandes,
            "quota_epuise": bilan_api.quota_epuise, "sans_api": bilan_api.sans_api,
        }
        self.noter()

    # 2. Dédoublonnage -------------------------------------------------------

    def _historique_sans_cet_import(self, colonnes: list[str] | None = None) -> pd.DataFrame:
        """Historique actuel, comme avant cet import s'il a déjà été ajouté (coupure entre
        l'enregistrement de l'historique et la note de l'étape) : sans ses écoutes, et
        sans lui dans les « autres imports ».

        Sans non plus les écoutes des imports déjà retirés, dont le recalcul n'est pas encore
        passé (lot 5d) : sinon, réimporter un fichier juste après l'avoir retiré ne rafraîchit
        rien, toutes ses écoutes étant vues comme des doublons des anciennes."""
        historique = _depuis_octets(
            self.stockage.telecharger(ESPACE_HISTORIQUES, chemin_historique(self.utilisateur_id)), colonnes
        )
        historique = historique[historique["import_id"] != self.id].copy()
        historique["autres_imports"] = retirer_des_autres(historique["autres_imports"], {self.id})
        historique, _ = garder_ecoutes(historique, self.base.ids_imports(self.utilisateur_id) | {self.id})
        return historique

    def _chemin_communes(self) -> str:
        return f"{_dossier_travail(self.imp)}/communes.parquet"

    def dedoublonnage(self) -> None:
        existant = self._historique_sans_cet_import(_COLONNES_DEDOUBLONNAGE)
        dedoublonneur = Dedoublonneur(cles(existant))
        del existant
        gardees = []
        for numero in range(self.avancement["morceaux"]):
            morceau = _depuis_octets(self.stockage.telecharger(ESPACE_HISTORIQUES, _chemin_morceau(self.imp, numero)))
            gardees.append(dedoublonneur.filtrer(morceau))
        nouvelles = pd.concat(gardees, ignore_index=True) if gardees else _depuis_octets(None)
        self.stockage.deposer(ESPACE_HISTORIQUES, f"{_dossier_travail(self.imp)}/nouvelles.parquet",
                              _en_octets(nouvelles))
        self.stockage.deposer(ESPACE_HISTORIQUES, self._chemin_communes(),
                              _cles_en_octets(dedoublonneur.communes))
        self.avancement.update(
            gardees=len(nouvelles),
            doublons=dedoublonneur.retirees,
            valides=int(nouvelles["valide"].sum()),
            skips=int(nouvelles["skip"].sum()),
        )
        self.noter()

    # 3. Catalogue -----------------------------------------------------------

    def rattachement(self) -> None:
        nouvelles = _depuis_octets(self.stockage.telecharger(
            ESPACE_HISTORIQUES, f"{_dossier_travail(self.imp)}/nouvelles.parquet"))
        # Un mix YouTube n'est pas un son : il n'entre pas dans le catalogue.
        sons = ~nouvelles["mix"].astype(bool)
        rattachees = nouvelles.copy()
        partie, bilan = catalogue.rattacher(nouvelles[sons], self.magasin, self.exceptions)
        rattachees.loc[partie.index, "son_id"] = partie["son_id"]
        self.stockage.deposer(ESPACE_HISTORIQUES, f"{_dossier_travail(self.imp)}/rattachees.parquet",
                              _en_octets(rattachees))
        # Sons à chercher dans MusicBrainz, en arrière-plan : les stats ne l'attendent pas.
        file.mettre_en_file(partie[["son_id", "secondes"]], self.magasin)
        # Si l'étape est refaite après une coupure, les sons créés au premier passage
        # sont « trouvés » : on garde le bilan du premier passage.
        self.avancement.setdefault("catalogue", {
            "sons": bilan.sons, "sons_trouves": bilan.sons_trouves,
            "secondes": bilan.secondes, "secondes_trouvees": bilan.secondes_trouvees,
        })
        self.noter()

    # 4. Historique ----------------------------------------------------------

    def historique(self) -> None:
        existant = self._historique_sans_cet_import()
        communes = _cles_depuis_octets(self.stockage.telecharger(ESPACE_HISTORIQUES, self._chemin_communes()))
        if communes:
            # Écoutes de ce fichier déjà dans l'historique : gardées une fois, cet import s'y ajoute.
            touchees = [cle in communes for cle in cles(existant)]
            existant.loc[touchees, "autres_imports"] = ajouter_aux_autres(
                existant.loc[touchees, "autres_imports"], self.id)
        rattachees = _depuis_octets(self.stockage.telecharger(
            ESPACE_HISTORIQUES, f"{_dossier_travail(self.imp)}/rattachees.parquet"))
        complet = pd.concat([existant, rattachees], ignore_index=True)
        self.stockage.deposer(ESPACE_HISTORIQUES, chemin_historique(self.utilisateur_id), _en_octets(complet))

    # 5. Précalcul -----------------------------------------------------------

    def precalcul(self) -> None:
        historique = _depuis_octets(
            self.stockage.telecharger(ESPACE_HISTORIQUES, chemin_historique(self.utilisateur_id)),
            _COLONNES_PRECALCUL)
        fuseau = self.fuseau or self.base.fuseau(self.utilisateur_id)
        precalculer(self.base, self.magasin, self.utilisateur_id, historique, fuseau, self.exceptions)

    # 6. Nettoyage -----------------------------------------------------------

    def nettoyage(self) -> None:
        # + 1 : un morceau peut avoir été déposé juste avant une panne, sans être noté.
        # YouTube : l'étape youtube peut avoir écrit plus de morceaux à un passage coupé qu'au
        # suivant (quota épuisé entre-temps) ; il n'y en a jamais plus que de morceaux bruts.
        nombre = max(self.avancement.get("morceaux", 0), self.avancement.get("morceaux_bruts", 0))
        travail = [_chemin_morceau(self.imp, n) for n in range(nombre + 1)]
        travail += [_chemin_brut(self.imp, n) for n in range(self.avancement.get("morceaux_bruts", 0) + 1)
                    if self.est_youtube or self.avancement.get("morceaux_bruts")]
        travail += [f"{_dossier_travail(self.imp)}/{nom}"
                    for nom in ("nouvelles.parquet", "communes.parquet", "rattachees.parquet")]
        self.stockage.effacer(ESPACE_HISTORIQUES, travail)
        if self.imp.get("chemin_export"):
            self.stockage.effacer(ESPACE_EXPORTS, [self.imp["chemin_export"]])


def retirer_des_autres(autres: pd.Series, retires: set[str]) -> pd.Series:
    """« a,b,c » sans les imports retirés ; vide s'il n'en reste aucun."""
    return autres.fillna("").map(
        lambda texte: ",".join(i for i in texte.split(",") if i and i not in retires) if texte else "")


def ajouter_aux_autres(autres: pd.Series, import_id: str) -> pd.Series:
    return autres.fillna("").map(lambda texte: f"{texte},{import_id}" if texte else import_id)


_SCHEMA_CLES = pa.schema([("plateforme", pa.string()), ("instant", pa.int64()), ("titre", pa.string())])


def _cles_en_octets(cles_communes: set[tuple]) -> bytes:
    plateformes, instants, titres = zip(*cles_communes) if cles_communes else ((), (), ())
    tampon = io.BytesIO()
    pq.write_table(pa.table([list(plateformes), list(instants), list(titres)], schema=_SCHEMA_CLES), tampon)
    return tampon.getvalue()


def _cles_depuis_octets(contenu: bytes | None) -> set[tuple]:
    if contenu is None:
        return set()
    table = pq.read_table(io.BytesIO(contenu)).to_pydict()
    return set(zip(table["plateforme"], table["instant"], table["titre"]))


def precalculer(base: BaseImports, magasin: catalogue.MagasinCatalogue, utilisateur_id: str,
                historique: pd.DataFrame, fuseau: str, exceptions, seuil: int | None = None) -> None:
    """Résultats de la vue par défaut, rangés dans resumes, classements et resultats (remplacés)."""
    vue = vue_defaut.calculer(historique[[c for c in _COLONNES_PRECALCUL if c in historique]], fuseau, exceptions)
    resume = None
    if vue.resume is not None:
        r = vue.resume
        resume = {
            "secondes": r.secondes, "jours": r.jours, "secondes_par_jour": r.secondes_par_jour,
            "nb_artistes": r.artistes, "nb_sons": r.sons, "nb_ecoutes": r.ecoutes,
        }
    # Identifiants du catalogue : un son rattaché porte déjà le sien dans l'historique ;
    # artistes et albums se retrouvent par leur clé. Tout élément des récaps, de la course
    # et des skips est aussi dans le classement complet : une recherche par catégorie suffit.
    ids = {"artiste": {}, "album": {}, "son": {}}
    for categorie, table, classement in (("artiste", "artistes", vue.artistes), ("album", "albums", vue.albums),
                                         ("son", "sons", vue.sons)):
        a_chercher = classement[classement["element"].isna()]
        if len(a_chercher):
            ids[categorie] = magasin.ids_par_cles(table, list(a_chercher["cle"]))
    lignes = []
    for categorie, classement in (("artiste", vue.artistes), ("son", vue.sons), ("album", vue.albums),
                                  ("mix", vue.mix)):   # mix YouTube : pas dans le catalogue
        for ligne in classement.itertuples(index=False):
            lignes.append({
                "categorie": categorie,
                "rang": int(ligne.rang),
                "cle": ligne.cle,
                "nom": ligne.nom,
                "artistes": list(ligne.artistes),
                "element_id": _element(ligne.element, ids.get(categorie, {}).get(ligne.cle)),
                "secondes": int(ligne.secondes),
                "ecoutes": int(ligne.ecoutes),
                "decouverte": ligne.decouverte_utc.isoformat(),
                **suggestions.formes(ligne.nom, list(ligne.artistes)),   # recherche du header
                "youtube_seul": bool(ligne.youtube_seul),
            })
    blocs = _completer_blocs(vue.blocs, ids)
    if vue.ecoutes is not None:
        # Pages détail des premiers de chaque catégorie (lot 5c) : affichées sans calcul.
        blocs.update(details.precalculer(vue.ecoutes, vue_defaut.Classements(vue.artistes, vue.sons, vue.albums),
                                         ids, seuil or details.SEUIL_PRECALCUL))
    a_prioriser = sons_des_artistes_affiches(vue)
    del vue
    base.remplacer_resultats(utilisateur_id, resume, lignes, blocs)
    images_a_preparer.extend((l["categorie"], l["element_id"]) for l in lignes
                             if l["categorie"] != "mix" and l["element_id"] is not None
                             and l["rang"] <= IMAGES_PREPAREES)
    if a_prioriser and hasattr(magasin, "file_lire"):
        file.prioriser(a_prioriser, magasin)   # photos des artistes affichés d'abord (lot 5d)


# Images du top 50 de chaque catégorie, cherchées par l'ouvrier juste après le précalcul
# (lot 5d) : au premier affichage de la page Stats, elles sont déjà dans le cache Spotify.
# Seulement des numéros du catalogue, rien de personnel. Vidée par app/imports/ouvrier.py.
IMAGES_PREPAREES = 50
images_a_preparer: deque[tuple[str, int]] = deque(maxlen=10 * 3 * IMAGES_PREPAREES)

ARTISTES_AFFICHES = 50       # top 50 artistes (podium compris)
SONS_PAR_ARTISTE_AFFICHE = 3  # un son trouvé suffit pour la fiche d'artiste ; 3 au cas où


def sons_des_artistes_affiches(vue: vue_defaut.VueDefaut) -> list[int]:
    """Sons du catalogue les plus écoutés de chaque artiste affiché sur la page Stats :
    top 50 artistes, course et plus skippés. Leur recherche donne la fiche MusicBrainz
    de l'artiste, donc sa photo."""
    if vue.artistes is None or vue.sons is None or vue.artistes.empty:
        return []
    cles = set(vue.artistes.sort_values("rang")["cle"].head(ARTISTES_AFFICHES))
    for nom in ("course", "skips"):
        cles |= {a["cle"] for a in (vue.blocs.get(nom) or {}).get("artistes", [])}
    restants = dict.fromkeys(cles, SONS_PAR_ARTISTE_AFFICHE)
    choisis = []
    sons = vue.sons[vue.sons["element"].notna()].sort_values("rang")
    for son_id, noms in zip(sons["element"], sons["artistes"]):
        vises = [c for c in {regles.normaliser(n) for n in noms} if restants.get(c, 0) > 0]
        if vises:
            choisis.append(int(son_id))
            for c in vises:
                restants[c] -= 1
    return choisis


def _element(dans_historique, par_cle) -> int | None:
    if dans_historique is not None and not pd.isna(dans_historique):
        return int(dans_historique)
    return par_cle


def _completer_blocs(blocs: dict[str, dict], ids: dict[str, dict]) -> dict[str, dict]:
    """Ajoute l'identifiant du catalogue des artistes et albums, pour demander leurs images."""
    def completer(elements, categorie):
        for element in elements:
            element["element"] = _element(element.get("element"), ids[categorie].get(element["cle"]))

    for nom, bloc in blocs.items():
        if nom == "course":
            completer(bloc["artistes"], "artiste")
        elif nom == "skips":
            completer(bloc["artistes"], "artiste")
            completer(bloc["sons"], "son")
        elif nom.startswith("recap:"):
            for categorie, liste in (("artiste", "artistes"), ("son", "sons"), ("album", "albums")):
                completer(bloc[liste], categorie)
            completer(bloc["course"]["artistes"], "artiste")
    return blocs


def traiter_suivants(base: BaseImports, stockage: Stockage, magasin: catalogue.MagasinCatalogue,
                     **reglages) -> int:
    """Traite les imports un par un jusqu'à ce qu'il n'y en ait plus. Renvoie leur nombre.

    Une erreur arrête l'import concerné (statut « erreur ») sans arrêter les suivants ;
    son export et ses fichiers de travail sont alors effacés.
    Un arrêt brutal du serveur, lui, laisse l'import « en_cours » : il reprendra.
    """
    traites = 0
    while (imp := base.prendre_suivant()) is not None:
        traites += 1
        travail = Import(imp, base, stockage, magasin, **reglages)
        try:
            travail.traiter()
        except ImportAnnule:
            journal.info("import %s : retiré pendant son traitement", imp["id"])
            _apres_annulation(travail, base, stockage)
            continue
        except ErreurImport as erreur:
            journal.warning("import %s : arrêté à l'étape %s", imp["id"], travail.imp.get("etape"))
            travail.noter(statut="erreur", erreur=str(erreur))
        except Exception as erreur:  # noqa: BLE001 – l'import suivant doit pouvoir passer
            # Seulement le type d'erreur : son message pourrait contenir un titre ou un artiste.
            journal.error("import %s : échec à l'étape %s (%s)", imp["id"], travail.imp.get("etape"),
                          type(erreur).__name__)
            try:
                travail.noter(statut="erreur",
                              erreur="Oups, l'import a planté de notre côté. Réessaie un peu plus tard.")
            except ImportAnnule:
                # L'échec venait sans doute de là (compte supprimé pendant l'import).
                _apres_annulation(travail, base, stockage)
                continue
        else:
            continue
        _effacer_apres_erreur(travail)
    return traites


def _apres_annulation(travail: Import, base: BaseImports, stockage: Stockage) -> None:
    """Import retiré ou compte supprimé en cours de route : ses fichiers ne servent plus.

    Compte supprimé : l'historique a pu être réécrit juste après son effacement ; on le
    retire aussi. Import retiré seulement : le recalcul demandé enlèvera ses écoutes.
    """
    _effacer_apres_erreur(travail)
    try:
        if not base.utilisateur_existe(travail.utilisateur_id):
            stockage.effacer(ESPACE_HISTORIQUES, [chemin_historique(travail.utilisateur_id)])
    except Exception as erreur:  # noqa: BLE001 – le ménage horaire repassera
        journal.error("import %s : effacement après annulation impossible (%s)", travail.id,
                      type(erreur).__name__)


def _effacer_apres_erreur(travail: Import) -> None:
    """Un import en erreur ne reprend pas : son export (qui contient bien plus que les
    écoutes : adresses IP, infos du compte) et ses fichiers de travail ne servent plus."""
    try:
        travail.nettoyage()
    except Exception as erreur:  # noqa: BLE001
        journal.error("import %s : effacement après erreur impossible (%s)", travail.id, type(erreur).__name__)
