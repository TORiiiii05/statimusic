"""Import en arrière-plan : reprise après une coupure, réimport, erreurs.

Base et stockage simulés en mémoire : aucune connexion à Supabase.
Une « coupure » imite un arrêt brutal du serveur (redémarrage) : elle n'est pas
une erreur ordinaire, donc l'import reste « en_cours » et reprend au passage suivant.
"""

import copy
import json
import io
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

from app.historique import parquet, regles
from app.historique.catalogue import MagasinMemoire
from app.historique.youtube_api import CacheMemoire, InfosVideo, SourceYouTube
from app.imports import traitement
from app.imports.traitement import ESPACE_EXPORTS, ESPACE_HISTORIQUES, traiter_suivants

EXPORT = Path(__file__).parent / "donnees" / "export_deezer_test.xlsx"
EXPORT_SPOTIFY = Path(__file__).parent / "donnees" / "export_spotify_test.zip"
EXPORT_YOUTUBE = Path(__file__).parent / "donnees" / "export_youtube_test.zip"
EXPORTS = {"deezer": EXPORT, "spotify": EXPORT_SPOTIFY, "youtube": EXPORT_YOUTUBE}
EXTENSIONS = {"deezer": ".xlsx", "spotify": ".zip", "youtube": ".zip"}
EXCEPTIONS = regles.ARTISTES_AVEC_VIRGULE | {"Ciel, Mon Mari"}
UTILISATEUR = "utilisateur-test"
DEBUT = datetime(2026, 12, 9, tzinfo=timezone.utc)   # horloge des simulations
REGLAGES = {"taille_morceau": 10, "exceptions": EXCEPTIONS}  # 50 lignes → 5 morceaux


class Coupure(BaseException):
    """Arrêt brutal du serveur (BaseException : le traitement ne l'attrape pas)."""


class Pannes:
    """Provoque une coupure juste avant la n-ième action enregistrée (0 = la première)."""

    def __init__(self):
        self.restant = None
        self.actions = 0

    def armer(self, numero):
        self.restant = numero

    def action(self):
        self.actions += 1
        if self.restant is not None:
            if self.restant == 0:
                self.restant = None
                raise Coupure
            self.restant -= 1


class BaseMemoire:
    """Tables imports, utilisateurs, resumes, classements et resultats, en mémoire."""

    def __init__(self, pannes):
        self.pannes = pannes
        self.imports = {}
        self.resumes = {}
        self.classements = {}
        self.blocs = {}
        self.utilisateurs = {UTILISATEUR: self.nouvel_utilisateur(UTILISATEUR, "testeur")}
        self.numero = 0
        self.horloge = 0

    @staticmethod
    def nouvel_utilisateur(uid, nom, fuseau="Europe/Paris"):
        return {"id": uid, "nom": nom, "fuseau": fuseau, "version_session": 1,
                "recalcul_demande": None, "partage_amis": True}

    def _maintenant(self):
        self.horloge += 1
        return (DEBUT + timedelta(seconds=self.horloge)).isoformat()

    def creer_import(self, chemin_export, plateforme="deezer", utilisateur=UTILISATEUR, nom_fichier=None):
        self.numero += 1
        import_id = f"import-{self.numero}"
        self.imports[import_id] = {
            "id": import_id, "utilisateur_id": utilisateur, "plateforme": plateforme,
            "statut": "en_attente", "etape": None, "avancement": {}, "chemin_export": chemin_export,
            "nom_fichier": nom_fichier, "premiere_ecoute": None, "derniere_ecoute": None,
            "cree_le": self._maintenant(), "erreur": None,
        }
        return import_id

    def prendre_suivant(self):
        for statut in ("en_cours", "en_attente"):
            candidats = sorted((i for i in self.imports.values() if i["statut"] == statut),
                               key=lambda i: i["cree_le"])
            if candidats:
                candidats[0]["statut"] = "en_cours"
                return copy.deepcopy(candidats[0])
        return None

    def mettre_a_jour(self, import_id, champs):
        self.pannes.action()
        if import_id not in self.imports:
            return False
        self.imports[import_id].update(copy.deepcopy(champs))
        return True

    def fuseau(self, utilisateur_id):
        return self.utilisateurs.get(utilisateur_id, {}).get("fuseau", "Europe/Paris")

    def utilisateur_existe(self, utilisateur_id):
        return utilisateur_id in self.utilisateurs

    # Recalculs
    def recalculs_demandes(self):
        demandes = [u for u in self.utilisateurs.values() if u["recalcul_demande"]]
        return [{k: u[k] for k in ("id", "fuseau", "recalcul_demande")}
                for u in sorted(demandes, key=lambda u: u["recalcul_demande"])]

    def ids_imports(self, utilisateur_id):
        return {i for i, imp in self.imports.items() if imp["utilisateur_id"] == utilisateur_id}

    def terminer_recalcul(self, utilisateur_id, demande):
        u = self.utilisateurs.get(utilisateur_id)
        if u and u["recalcul_demande"] == demande:
            u["recalcul_demande"] = None

    def demander_recalcul(self, utilisateur_id):
        if utilisateur_id in self.utilisateurs:
            self.utilisateurs[utilisateur_id]["recalcul_demande"] = self._maintenant()

    # Données d'un utilisateur
    def imports_utilisateur(self, utilisateur_id):
        return [copy.deepcopy(i) for i in sorted(self.imports.values(), key=lambda i: i["cree_le"], reverse=True)
                if i["utilisateur_id"] == utilisateur_id]

    def import_de(self, utilisateur_id, import_id):
        imp = self.imports.get(import_id)
        return copy.deepcopy(imp) if imp and imp["utilisateur_id"] == utilisateur_id else None

    def ajouter_import(self, utilisateur_id, plateforme, chemin_export, nom_fichier):
        import_id = self.creer_import(chemin_export, plateforme, utilisateur_id, nom_fichier)
        return copy.deepcopy(self.imports[import_id])

    def supprimer_import(self, utilisateur_id, import_id):
        imp = self.imports.get(import_id)
        if not imp or imp["utilisateur_id"] != utilisateur_id:
            return None
        return self.imports.pop(import_id)

    def effacer_tables(self, utilisateur_id):
        for i in list(self.ids_imports(utilisateur_id)):
            del self.imports[i]
        self.resumes.pop(utilisateur_id, None)
        self.classements.pop(utilisateur_id, None)
        self.blocs.pop(utilisateur_id, None)
        if hasattr(self, "faux_amis"):
            self.faux_amis.effacer(utilisateur_id)

    def chemins_exports_attendus(self):
        return {i["chemin_export"] for i in self.imports.values()
                if i["statut"] in ("en_attente", "en_cours") and i["chemin_export"]}

    def utilisateurs_existants(self, ids):
        return {i for i in ids if i in self.utilisateurs}

    def remplacer_resultats(self, utilisateur_id, resume, classements, blocs):
        self.pannes.action()
        self.resumes[utilisateur_id] = copy.deepcopy(resume)
        self.classements[utilisateur_id] = copy.deepcopy(classements)
        # Comme dans Supabase : rangés en JSON (un type que JSON ne connaît pas ferait une erreur).
        self.blocs[utilisateur_id] = json.loads(json.dumps(blocs))


class StockageMemoire:
    def __init__(self, pannes):
        self.pannes = pannes
        self.fichiers = {}
        self.dates = {}   # date de création, quand un test la fixe (sinon : maintenant)

    def telecharger(self, espace, chemin):
        return self.fichiers.get((espace, chemin))

    def deposer(self, espace, chemin, contenu):
        self.pannes.action()
        self.fichiers[(espace, chemin)] = bytes(contenu)

    def effacer(self, espace, chemins):
        self.pannes.action()
        for chemin in chemins:
            self.fichiers.pop((espace, chemin), None)

    def lister(self, espace, dossier):
        prefixe = f"{dossier}/" if dossier else ""
        entrees = {}
        for (e, chemin) in self.fichiers:
            if e != espace or not chemin.startswith(prefixe):
                continue
            nom, separateur, _ = chemin[len(prefixe):].partition("/")
            if separateur:
                entrees[nom] = {"nom": nom, "dossier": True, "cree_le": None}
            else:
                cree = self.dates.get((espace, chemin), datetime.now(timezone.utc))
                entrees[nom] = {"nom": nom, "dossier": False, "cree_le": cree}
        return list(entrees.values())


class ApiYouTubeSimulee:
    """L'API YouTube Data, simulée avec les infos du faux export (aucun appel réseau)."""

    disponible = True

    def __init__(self, infos=None, quota_epuise=False):
        if infos is None:
            from donnees.fabriquer_export_youtube import INFOS_API
            infos = INFOS_API
        self.infos = {i: InfosVideo(*v) for i, v in infos.items()}
        self.quota_epuise = quota_epuise
        self.demandes = []

    def paquet(self, ids):
        from app.historique.youtube_api import QuotaEpuise

        self.demandes.append(list(ids))
        if self.quota_epuise:
            raise QuotaEpuise
        return {i: self.infos.get(i, InfosVideo(duree=None)) for i in ids}


class Site:
    """Base, stockage et catalogue d'un site simulé."""

    def __init__(self, api_youtube=None):
        self.pannes = Pannes()
        self.base = BaseMemoire(self.pannes)
        self.stockage = StockageMemoire(self.pannes)
        self.magasin = MagasinMemoire()
        self.api_youtube = api_youtube or ApiYouTubeSimulee()
        self.cache_youtube = CacheMemoire()

    def envoyer(self, contenu=None, plateforme="deezer", extension=None):
        chemin = f"{UTILISATEUR}/envoi-{len(self.base.imports) + 1}{extension or EXTENSIONS[plateforme]}"
        if contenu is None:
            contenu = EXPORTS[plateforme].read_bytes()
        self.stockage.fichiers[(ESPACE_EXPORTS, chemin)] = contenu
        return self.base.creer_import(chemin, plateforme)

    def tourner(self, coupure_a=None):
        """Un démarrage du serveur. Renvoie False si une coupure l'a arrêté."""
        self.pannes.armer(coupure_a)
        try:
            traiter_suivants(self.base, self.stockage, self.magasin, **REGLAGES,
                             youtube=SourceYouTube(self.cache_youtube, self.api_youtube))
            return True
        except Coupure:
            return False
        finally:
            self.pannes.armer(None)

    def historique(self):
        contenu = self.stockage.fichiers[(ESPACE_HISTORIQUES, traitement.chemin_historique(UTILISATEUR))]
        return parquet.lire(io.BytesIO(contenu))

    def resultat(self):
        """Tout ce qui doit être identique, quel que soit le nombre de coupures."""
        return {
            "historique": self.historique().to_dict("list"),
            "resume": self.base.resumes[UTILISATEUR],
            "classements": self.base.classements[UTILISATEUR],
            "blocs": self.base.blocs[UTILISATEUR],
            "catalogue": {t: sorted(l, key=str) for t, l in self.magasin.tables.items()},
            "liens": {t: sorted(l, key=str) for t, l in self.magasin.liens.items()},
            "file": self.magasin.file,
            "fichiers": sorted(self.stockage.fichiers),
            "statuts": {i: imp["statut"] for i, imp in self.base.imports.items()},
        }


@pytest.fixture(scope="module")
def reference():
    """Un import d'un seul coup, sans coupure."""
    site = Site()
    import_id = site.envoyer()
    assert site.tourner()
    return site, import_id


def test_import_d_un_coup(reference):
    site, import_id = reference
    imp = site.base.imports[import_id]
    assert imp["statut"] == "termine" and imp["erreur"] is None
    av = imp["avancement"]
    assert (av["morceaux"], av["lues"], av["gardees"], av["doublons"]) == (5, 50, 49, 1)
    assert (av["catalogue"]["sons"], av["catalogue"]["sons_trouves"]) == (8, 0)
    assert imp["premiere_ecoute"] < imp["derniere_ecoute"]

    resume = site.base.resumes[UTILISATEUR]
    assert (resume["secondes"], resume["jours"], resume["nb_ecoutes"]) == (8539, 213, 47)
    assert (resume["nb_artistes"], resume["nb_sons"]) == (5, 8)
    sons = [c for c in site.base.classements[UTILISATEUR] if c["categorie"] == "son"]
    assert [(c["rang"], c["nom"], c["secondes"]) for c in sons[:2]] == [(1, "Néons", 2580), (2, "Feu de camp", 1360)]
    assert all(c["element_id"] is not None for c in site.base.classements[UTILISATEUR])


def test_fichiers_de_travail_et_export_effaces(reference):
    site, _ = reference
    assert sorted(site.stockage.fichiers) == [(ESPACE_HISTORIQUES, f"{UTILISATEUR}/historique.parquet")]


def test_coupure_a_chaque_action_meme_resultat(reference):
    attendu = reference[0].resultat()
    actions = Site()
    actions.envoyer()
    actions.tourner()
    total = actions.pannes.actions
    assert total > 10

    for coupure in range(total):
        site = Site()
        site.envoyer()
        assert not site.tourner(coupure_a=coupure), coupure
        assert site.tourner(), coupure          # redémarrage : l'import reprend
        assert site.resultat() == attendu, f"coupure avant l'action {coupure}"


def test_coupures_a_repetition(reference):
    attendu = reference[0].resultat()
    site = Site()
    site.envoyer()
    redemarrages = 0
    # Coupure toutes les 5 actions : chaque étape avance en 4 actions au plus.
    while not site.tourner(coupure_a=4):
        redemarrages += 1
        assert redemarrages < 100
    assert redemarrages > 5
    assert site.resultat() == attendu


def test_la_lecture_reprend_au_premier_morceau_non_note():
    site = Site()
    import_id = site.envoyer()
    # Coupure en pleine lecture : après les 2 premiers morceaux (déposés et notés).
    deposes = []
    deposer = site.stockage.deposer

    def deposer_et_compter(espace, chemin, contenu):
        deposes.append(chemin)
        deposer(espace, chemin, contenu)

    site.stockage.deposer = deposer_et_compter
    # actions : note de l'étape, puis (dépôt, note) par morceau
    assert not site.tourner(coupure_a=5)
    assert site.base.imports[import_id]["avancement"]["morceaux"] == 2
    deposes.clear()
    assert site.tourner()
    morceaux = [c for c in deposes if "morceau_" in c]
    assert [c[-13:] for c in morceaux] == [f"{n:05d}.parquet" for n in (2, 3, 4)]


def test_reimport_du_meme_fichier_ne_change_rien(reference):
    site = Site()
    site.envoyer()
    site.tourner()
    avant = site.resultat()
    second = site.envoyer()
    assert site.tourner()
    apres = site.resultat()

    av = site.base.imports[second]["avancement"]
    assert (av["lues"], av["gardees"], av["doublons"]) == (50, 0, 50)
    assert av["catalogue"]["sons"] == 0
    for partie in ("resume", "classements", "catalogue", "liens"):
        assert apres[partie] == avant[partie], partie
    # Mêmes écoutes, comptées une fois ; le second import s'ajoute à chacune (option B).
    assert set(apres["historique"]["autres_imports"]) == {second}
    apres["historique"]["autres_imports"] = avant["historique"]["autres_imports"]
    assert apres["historique"] == avant["historique"]


def test_un_import_a_la_fois_dans_l_ordre_d_arrivee():
    site = Site()
    premier = site.envoyer()
    second = site.envoyer()
    ordre = []
    prendre = site.base.prendre_suivant

    def prendre_et_noter():
        imp = prendre()
        if imp:
            ordre.append(imp["id"])
            # pendant un import, l'autre attend
            assert [i["statut"] for i in site.base.imports.values()].count("en_cours") == 1
        return imp

    site.base.prendre_suivant = prendre_et_noter
    assert site.tourner()
    assert ordre == [premier, second]
    assert site.base.imports[second]["avancement"]["gardees"] == 0


def test_fichier_invalide_import_en_erreur_et_le_suivant_passe():
    site = Site()
    mauvais = site.envoyer(contenu=b"pas un classeur")
    bon = site.envoyer()
    assert site.tourner()
    assert site.base.imports[mauvais]["statut"] == "erreur"
    assert site.base.imports[mauvais]["erreur"] == "Ce fichier ne ressemble pas à un export Deezer."
    assert site.base.imports[bon]["statut"] == "termine"
    # L'export en erreur est effacé lui aussi : seul l'historique reste.
    assert sorted(site.stockage.fichiers) == [(ESPACE_HISTORIQUES, f"{UTILISATEUR}/historique.parquet")]


def test_export_deezer_mal_forme_message_clair(tmp_path):
    from openpyxl import Workbook

    classeur = Workbook()
    classeur.active.title = "autre_feuille"
    fichier = tmp_path / "faux.xlsx"
    classeur.save(fichier)
    site = Site()
    import_id = site.envoyer(contenu=fichier.read_bytes())
    site.tourner()
    imp = site.base.imports[import_id]
    assert imp["statut"] == "erreur"
    assert imp["erreur"] == "Ce fichier ne ressemble pas à un export Deezer."


def test_erreur_inattendue_sans_detail_personnel(monkeypatch):
    site = Site()
    import_id = site.envoyer()

    def plante(*_args, **_kwargs):
        raise ValueError("Néons – Lune Rousse")  # un message qui contiendrait un titre

    monkeypatch.setattr(traitement.catalogue, "rattacher", plante)
    site.tourner()
    imp = site.base.imports[import_id]
    assert imp["statut"] == "erreur"
    assert "Néons" not in imp["erreur"]
    # Plantage après la lecture : export et morceaux déjà déposés sont effacés.
    assert imp["avancement"]["morceaux"] == 5
    assert site.stockage.fichiers == {}


def test_effacement_apres_erreur_meme_d_un_morceau_non_note():
    site = Site()
    import_id = site.envoyer()
    deposer = site.stockage.deposer

    def panne_apres_le_second_morceau(espace, chemin, contenu):
        deposer(espace, chemin, contenu)
        if chemin.endswith("morceau_00001.parquet"):
            raise ValueError("panne")  # morceau déposé, mais pas encore noté

    site.stockage.deposer = panne_apres_le_second_morceau
    site.tourner()
    assert site.base.imports[import_id]["avancement"]["morceaux"] == 1
    assert site.stockage.fichiers == {}


def test_plateforme_pas_encore_prise_en_charge():
    site = Site()
    import_id = site.envoyer(contenu=b"<html></html>", plateforme="youtube")
    site.tourner()
    assert site.base.imports[import_id]["statut"] == "erreur"


def test_historique_vide_aucun_resume(tmp_path):
    from openpyxl import Workbook

    classeur = Workbook()
    feuille = classeur.active
    feuille.title = "10_listeningHistory"
    feuille.append(["Song Title", "Artist", "ISRC", "Album Title", "IP Address", "Listening Time",
                    "Platform Name", "Platform Model", "Date"])
    fichier = tmp_path / "vide.xlsx"
    classeur.save(fichier)
    site = Site()
    import_id = site.envoyer(contenu=fichier.read_bytes())
    assert site.tourner()
    assert site.base.imports[import_id]["statut"] == "termine"
    assert site.base.resumes[UTILISATEUR] is None
    assert site.base.classements[UTILISATEUR] == []
    assert site.historique().empty
    assert isinstance(site.historique(), pd.DataFrame)


def test_noms_a_virgule_du_catalogue_pas_coupes():
    """Sans liste donnée : liste fixe + artistes à virgule déjà dans le catalogue (choix b)."""
    site = Site()
    site.magasin.creer("artistes", [{"cle": regles.normaliser("Ciel, Mon Mari"), "nom": "Ciel, Mon Mari"}])
    import_id = site.envoyer()
    traiter_suivants(site.base, site.stockage, site.magasin, taille_morceau=10)
    assert site.base.imports[import_id]["avancement"]["exceptions"] == ["Ciel, Mon Mari"]
    assert site.base.resumes[UTILISATEUR]["nb_artistes"] == 5


def test_sans_le_nom_au_catalogue_le_groupe_est_coupe():
    site = Site()
    site.envoyer()
    traiter_suivants(site.base, site.stockage, site.magasin, taille_morceau=10)
    assert site.base.resumes[UTILISATEUR]["nb_artistes"] == 6  # « Ciel » et « Mon Mari »


def test_reprise_garde_les_noms_releves_au_premier_passage():
    site = Site()
    site.magasin.creer("artistes", [{"cle": regles.normaliser("Ciel, Mon Mari"), "nom": "Ciel, Mon Mari"}])
    import_id = site.envoyer()
    site.pannes.armer(8)
    with pytest.raises(Coupure):
        traiter_suivants(site.base, site.stockage, site.magasin, taille_morceau=10)
    site.pannes.armer(None)
    # Entre-temps, le catalogue a perdu le nom : la reprise garde la liste du premier passage.
    del site.magasin.tables["artistes"][regles.normaliser("Ciel, Mon Mari")]
    traiter_suivants(site.base, site.stockage, site.magasin, taille_morceau=10)
    assert site.base.imports[import_id]["statut"] == "termine"
    assert site.base.resumes[UTILISATEUR]["nb_artistes"] == 5
