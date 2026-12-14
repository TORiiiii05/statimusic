"""Recalcul (import retiré, fuseau changé), import retiré ou compte supprimé pendant
son traitement, ménage horaire. Base et stockage simulés en mémoire."""

import io
from datetime import timedelta

import pytest

from app.comptes import donnees
from app.historique import parquet
from app.imports import traitement
from app.imports.recalcul import recalculer_suivants
from app.imports.traitement import ESPACE_EXPORTS, ESPACE_HISTORIQUES, chemin_historique, traiter_suivants
from app.stats import vue_defaut
from test_import_reprise import DEBUT, EXCEPTIONS, REGLAGES, UTILISATEUR, Site

AUTRE = "00000000-0000-4000-8000-0000000000aa"


@pytest.fixture
def site():
    """Le faux export importé ; puis la moitié de ses écoutes attribuée à un second import."""
    site = Site()
    premier = site.envoyer()
    traiter_suivants(site.base, site.stockage, site.magasin, **REGLAGES)
    second = site.base.creer_import(None)
    site.base.imports[second]["statut"] = "termine"
    historique = site.historique()
    historique.loc[historique.index[::2], "import_id"] = second
    site.stockage.deposer(ESPACE_HISTORIQUES, chemin_historique(UTILISATEUR), traitement._en_octets(historique))
    return site, premier, second


def recalculer(site):
    return recalculer_suivants(site.base, site.stockage, site.magasin, exceptions=EXCEPTIONS)


def test_retirer_un_import_enleve_ses_ecoutes(site):
    site, premier, second = site
    avant = site.historique()
    restantes = avant[avant["import_id"] == premier]
    assert donnees.retirer_import(site.base, site.stockage, UTILISATEUR, second)
    assert recalculer(site) == 1

    apres = site.historique()
    assert set(apres["import_id"]) == {premier} and len(apres) == len(restantes) == 24   # 49 écoutes gardées, une sur deux retirée
    attendu = vue_defaut.calculer(restantes, "Europe/Paris", EXCEPTIONS).resume
    resume = site.base.resumes[UTILISATEUR]
    assert (resume["secondes"], resume["nb_ecoutes"]) == (attendu.secondes, attendu.ecoutes)
    assert resume["secondes"] < 8539            # le total des 50 écoutes (deezer_test_attendu.md)
    assert site.base.utilisateurs[UTILISATEUR]["recalcul_demande"] is None


def test_reimporter_juste_apres_un_retrait_rafraichit_les_ecoutes():
    """Lot 5d : le fichier est réimporté avant le recalcul du retrait (les imports passent
    d'abord). Ses écoutes remplacent les anciennes, lues avec d'anciennes règles, au lieu
    d'être vues comme leurs doublons."""
    site = Site()
    premier = site.envoyer()
    traiter_suivants(site.base, site.stockage, site.magasin, **REGLAGES)
    anciennes = site.historique().assign(artiste="Lecture d'avant")   # comme avec d'anciennes règles
    site.stockage.deposer(ESPACE_HISTORIQUES, chemin_historique(UTILISATEUR), traitement._en_octets(anciennes))

    assert donnees.retirer_import(site.base, site.stockage, UTILISATEUR, premier)
    second = site.envoyer()
    traiter_suivants(site.base, site.stockage, site.magasin, **REGLAGES)   # avant le recalcul
    av = site.base.imports[second]["avancement"]
    assert (av["gardees"], av["doublons"]) == (49, 1)   # seul le doublon du fichier (n°16)
    historique = site.historique()
    assert len(historique) == 49 and set(historique["import_id"]) == {second}
    assert "Lecture d'avant" not in set(historique["artiste"])
    assert site.base.resumes[UTILISATEUR]["nb_ecoutes"] == 47
    recalculer(site)
    assert len(site.historique()) == 49


def test_retirer_tous_les_imports_vide_les_stats(site):
    site, premier, second = site
    for import_id in (premier, second):
        donnees.retirer_import(site.base, site.stockage, UTILISATEUR, import_id)
    recalculer(site)
    assert (ESPACE_HISTORIQUES, chemin_historique(UTILISATEUR)) not in site.stockage.fichiers
    assert site.base.resumes[UTILISATEUR] is None and site.base.classements[UTILISATEUR] == []


def test_retirer_l_import_d_un_autre_ne_fait_rien(site):
    site, premier, _ = site
    site.base.utilisateurs[AUTRE] = site.base.nouvel_utilisateur(AUTRE, "autre")
    assert not donnees.retirer_import(site.base, site.stockage, AUTRE, premier)
    assert premier in site.base.imports


def test_changement_de_fuseau(site):
    site, _, _ = site
    historique = site.historique()
    site.base.utilisateurs[UTILISATEUR]["fuseau"] = "Pacific/Kiritimati"   # UTC+14
    site.base.demander_recalcul(UTILISATEUR)
    recalculer(site)
    attendu = vue_defaut.calculer(historique, "Pacific/Kiritimati", EXCEPTIONS).resume
    assert site.base.resumes[UTILISATEUR]["jours"] == attendu.jours
    assert len(site.historique()) == len(historique)       # aucune écoute perdue


def test_demande_arrivee_pendant_le_recalcul_pas_perdue(site):
    site, _, _ = site
    site.base.demander_recalcul(UTILISATEUR)
    demande = site.base.recalculs_demandes()[0]
    site.base.demander_recalcul(UTILISATEUR)              # nouvelle demande entre-temps
    site.base.terminer_recalcul(UTILISATEUR, demande["recalcul_demande"])
    assert site.base.utilisateurs[UTILISATEUR]["recalcul_demande"]


def test_import_utilise_le_fuseau_de_l_utilisateur():
    site = Site()
    site.base.utilisateurs[UTILISATEUR]["fuseau"] = "UTC"
    site.envoyer()
    reglages = {k: v for k, v in REGLAGES.items()}
    traiter_suivants(site.base, site.stockage, site.magasin, **reglages)
    attendu = vue_defaut.calculer(site.historique(), "UTC", EXCEPTIONS).resume
    assert site.base.resumes[UTILISATEUR]["jours"] == attendu.jours


# Import retiré ou compte supprimé pendant son traitement ----------------------------------

class Interruption:
    """Fait disparaître l'import (ou le compte) juste avant l'étape donnée."""

    def __init__(self, site, etape, compte=False):
        self.site, self.etape, self.compte = site, etape, compte
        self.original = site.base.mettre_a_jour
        site.base.mettre_a_jour = self.mettre_a_jour

    def mettre_a_jour(self, import_id, champs):
        if champs.get("etape") == self.etape and import_id in self.site.base.imports:
            if self.compte:
                self.site.base.utilisateurs.pop(UTILISATEUR)
                self.site.base.effacer_tables(UTILISATEUR)
            else:
                self.site.base.supprimer_import(UTILISATEUR, import_id)
        return self.original(import_id, champs)


@pytest.mark.parametrize("etape", ["dedoublonnage", "catalogue", "historique", "precalcul", "nettoyage"])
def test_import_retire_pendant_son_traitement(etape):
    site = Site()
    import_id = site.envoyer()
    Interruption(site, etape)
    traiter_suivants(site.base, site.stockage, site.magasin, **REGLAGES)
    # Ni export, ni fichiers de travail : seulement l'historique, que le recalcul nettoie.
    restes = [chemin for _, chemin in site.stockage.fichiers if chemin != chemin_historique(UTILISATEUR)]
    assert restes == []
    site.base.demander_recalcul(UTILISATEUR)
    recalculer(site)
    assert (ESPACE_HISTORIQUES, chemin_historique(UTILISATEUR)) not in site.stockage.fichiers
    assert import_id not in site.base.imports


@pytest.mark.parametrize("etape", ["dedoublonnage", "precalcul", "nettoyage"])
def test_compte_supprime_pendant_l_import(etape):
    site = Site()
    site.envoyer()
    Interruption(site, etape, compte=True)
    traiter_suivants(site.base, site.stockage, site.magasin, **REGLAGES)
    assert site.stockage.fichiers == {}


# Ménage horaire ------------------------------------------------------------------------------

def test_menage():
    site = Site()
    maintenant = DEBUT + timedelta(days=3)
    vieux, recent = maintenant - timedelta(hours=25), maintenant - timedelta(hours=2)
    fichiers = site.stockage.fichiers
    for espace, chemin, date in [
        (ESPACE_EXPORTS, f"{AUTRE}/abandonne.xlsx", vieux),            # à effacer
        (ESPACE_EXPORTS, "ancien_lot2.xlsx", vieux),                    # à effacer (racine, lot 2)
        (ESPACE_EXPORTS, f"{AUTRE}/en_cours_d_envoi.xlsx", recent),     # gardé : moins de 24 h
        (ESPACE_EXPORTS, f"{AUTRE}/attendu.xlsx", vieux),               # gardé : import en attente
        (ESPACE_HISTORIQUES, f"{AUTRE}/historique.parquet", recent),    # compte existant : gardé
        (ESPACE_HISTORIQUES, f"{AUTRE[:-2]}bb/historique.parquet", recent),          # compte supprimé
        (ESPACE_HISTORIQUES, f"{AUTRE[:-2]}bb/imports/x/morceau_00000.parquet", recent),
    ]:
        fichiers[(espace, chemin)] = b"x"
        site.stockage.dates[(espace, chemin)] = date
    site.base.utilisateurs[AUTRE] = site.base.nouvel_utilisateur(AUTRE, "autre")
    site.base.creer_import(f"{AUTRE}/attendu.xlsx", utilisateur=AUTRE)

    assert donnees.menage(site.base, site.stockage, maintenant) == 4
    assert sorted(chemin for _, chemin in fichiers) == sorted([
        f"{AUTRE}/en_cours_d_envoi.xlsx", f"{AUTRE}/attendu.xlsx", f"{AUTRE}/historique.parquet"])


def test_menage_ne_touche_pas_un_historique_tout_juste_ecrit():
    site = Site()
    orphelin = f"{AUTRE}/historique.parquet"
    site.stockage.fichiers[(ESPACE_HISTORIQUES, orphelin)] = b"x"
    site.stockage.dates[(ESPACE_HISTORIQUES, orphelin)] = DEBUT
    assert donnees.menage(site.base, site.stockage, DEBUT + timedelta(minutes=10)) == 0


def test_historique_lisible_apres_recalcul(site):
    site, _, second = site
    donnees.retirer_import(site.base, site.stockage, UTILISATEUR, second)
    recalculer(site)
    contenu = site.stockage.fichiers[(ESPACE_HISTORIQUES, chemin_historique(UTILISATEUR))]
    assert list(parquet.lire(io.BytesIO(contenu)).columns) == list(traitement._TYPES_VIDES)


# Option B : une écoute garde tous les imports qui la contenaient ------------------------------

@pytest.fixture
def deux_exports_qui_se_recouvrent():
    """Le même export importé deux fois (le second recouvre tout le premier)."""
    site = Site()
    premier = site.envoyer()
    traiter_suivants(site.base, site.stockage, site.magasin, **REGLAGES)
    resume = dict(site.base.resumes[UTILISATEUR])
    second = site.envoyer()
    traiter_suivants(site.base, site.stockage, site.magasin, **REGLAGES)
    return site, premier, second, resume


def test_retirer_le_vieil_export_garde_les_ecoutes_du_recent(deux_exports_qui_se_recouvrent):
    site, premier, second, resume = deux_exports_qui_se_recouvrent
    donnees.retirer_import(site.base, site.stockage, UTILISATEUR, premier)
    recalculer(site)
    historique = site.historique()
    assert len(historique) == 49                                  # aucune écoute perdue
    assert set(historique["import_id"]) == {second} and set(historique["autres_imports"]) == {""}
    assert site.base.resumes[UTILISATEUR] == resume | {"secondes": 8539, "nb_ecoutes": 47}


def test_retirer_le_recent_garde_le_vieux(deux_exports_qui_se_recouvrent):
    site, premier, second, resume = deux_exports_qui_se_recouvrent
    donnees.retirer_import(site.base, site.stockage, UTILISATEUR, second)
    recalculer(site)
    historique = site.historique()
    assert len(historique) == 49 and set(historique["import_id"]) == {premier}
    assert set(historique["autres_imports"]) == {""}
    assert site.base.resumes[UTILISATEUR] == resume


def test_retirer_les_deux_vide_tout(deux_exports_qui_se_recouvrent):
    site, premier, second, _ = deux_exports_qui_se_recouvrent
    for import_id in (premier, second):
        donnees.retirer_import(site.base, site.stockage, UTILISATEUR, import_id)
    recalculer(site)
    assert (ESPACE_HISTORIQUES, chemin_historique(UTILISATEUR)) not in site.stockage.fichiers


def test_regle_des_imports_d_une_ecoute():
    import pandas as pd

    from app.imports.recalcul import garder_ecoutes

    historique = pd.DataFrame({
        "titre": ["a", "b", "c", "d", "e"],
        "import_id": ["A", "A", "A", "B", "C"],
        "autres_imports": ["", "B", "C,B", "", "A"],
    })
    gardees, change = garder_ecoutes(historique, {"B", "C"})     # A retiré
    assert change
    assert gardees[["titre", "import_id", "autres_imports"]].values.tolist() == [
        ["b", "B", ""], ["c", "C", "B"], ["d", "B", ""], ["e", "C", ""]]
    assert not garder_ecoutes(historique, {"A", "B", "C"})[1]   # rien retiré : rien à réécrire


def test_ancien_historique_sans_la_colonne_se_relit():
    import pyarrow as pa
    import pyarrow.parquet as pq

    ancien = pa.table({"titre": ["a"], "import_id": ["A"]})
    tampon = io.BytesIO()
    pq.write_table(ancien, tampon)
    tampon.seek(0)
    relu = parquet.lire(tampon, ["titre", "import_id", "autres_imports"])
    assert relu.to_dict("list") == {"titre": ["a"], "import_id": ["A"], "autres_imports": [""]}
