"""File d'attente du catalogue : entrée à l'import, traitement en arrière-plan.

Catalogue simulé en mémoire et MusicBrainz simulé : aucune connexion.
"""

import pandas as pd
import pytest

from app.catalogue import file
from app.catalogue.correspondance import ArtisteMB, SortieMB, Trouvaille
from app.catalogue.musicbrainz import MusicBrainzIndisponible
from app.historique.catalogue import MagasinMemoire
from test_import_reprise import Site


@pytest.fixture(scope="module")
def site_importe():
    site = Site()
    site.envoyer()
    assert site.tourner()
    return site


def son_id(magasin, titre):
    return next(l["id"] for l in magasin.tables["sons"].values() if l["titre"] == titre)


# ---------- entrée dans la file à l'import ----------

def test_l_import_met_ses_sons_dans_la_file(site_importe):
    magasin = site_importe.magasin
    assert len(magasin.file) == 8   # les 8 sons du faux export
    assert all(l["statut"] == "en_attente" for l in magasin.file.values())
    neons = magasin.file[son_id(magasin, "Néons")]
    # Valeurs de tests/donnees/deezer_test_attendu.md : 2 580 s d'écoute pour Néons.
    # Ses artistes sont affichés sur la page Stats : il passe en tête de file (lot 5d).
    assert neons["priorite"] == file.PRIORITE_AFFICHES + 2580
    premier = magasin.file_prochains(1)[0]
    assert premier["son_id"] == son_id(magasin, "Néons")   # le plus écouté d'abord


def test_reimporter_le_meme_fichier_ne_change_pas_la_file(site_importe):
    avant = {k: dict(v) for k, v in site_importe.magasin.file.items()}
    site_importe.envoyer()
    assert site_importe.tourner()
    assert site_importe.magasin.file == avant


def magasin_avec_file(ligne):
    magasin = MagasinMemoire()
    magasin.file_ecrire([ligne])
    return magasin


def ecoutes(son, secondes):
    return pd.DataFrame({"son_id": pd.array([son] * len(secondes), dtype="Int64"), "secondes": secondes})


def test_durees_et_priorite_d_un_son():
    magasin = MagasinMemoire()
    file.mettre_en_file(ecoutes(7, [200, 200, 410, 8]), magasin)
    assert magasin.file[7] == {"son_id": 7, "priorite": 818, "duree_reference_s": 200, "ecoute_max_s": 410,
                               "nb_ecoutes": 3, "statut": "en_attente", "tentatives": 0}


def test_priorite_garde_le_maximum_pas_la_somme():
    """Refaire l'étape (import repris) ne doit pas doubler la priorité."""
    magasin = MagasinMemoire()
    file.mettre_en_file(ecoutes(7, [200, 200]), magasin)
    file.mettre_en_file(ecoutes(7, [200, 200]), magasin)
    assert magasin.file[7]["priorite"] == 400
    file.mettre_en_file(ecoutes(7, [300]), magasin)
    assert magasin.file[7]["priorite"] == 400


def test_un_import_avec_plus_d_ecoutes_redonne_sa_chance_a_un_introuvable():
    magasin = magasin_avec_file({"son_id": 7, "priorite": 100, "duree_reference_s": None, "ecoute_max_s": 100,
                                 "nb_ecoutes": 1, "statut": "introuvable", "tentatives": 0})
    file.mettre_en_file(ecoutes(7, [210, 210, 210]), magasin)
    ligne = magasin.file[7]
    assert (ligne["statut"], ligne["duree_reference_s"], ligne["nb_ecoutes"]) == ("en_attente", 210, 3)


def test_un_son_deja_trouve_reste_trouve():
    magasin = magasin_avec_file({"son_id": 7, "priorite": 100, "duree_reference_s": 200, "ecoute_max_s": 200,
                                 "nb_ecoutes": 2, "statut": "trouve", "tentatives": 0})
    file.mettre_en_file(ecoutes(7, [200, 200, 200]), magasin)
    assert magasin.file[7]["statut"] == "trouve"


# ---------- artistes affichés en tête de file (lot 5d) ----------

def ligne_file(son, priorite, statut="en_attente"):
    return {"son_id": son, "priorite": priorite, "duree_reference_s": 200, "ecoute_max_s": 200,
            "nb_ecoutes": 1, "statut": statut, "tentatives": 0}


def test_prioriser_passe_devant_sans_toucher_aux_sons_deja_cherches():
    magasin = MagasinMemoire()
    magasin.file_ecrire([ligne_file(1, 5000), ligne_file(2, 100), ligne_file(3, 300),
                         ligne_file(4, 900, "trouve")])
    assert file.prioriser([2, 3, 4, 99], magasin) == 2
    assert [l["son_id"] for l in magasin.file_prochains(3)] == [3, 2, 1]   # ordre des secondes gardé
    assert magasin.file[4]["priorite"] == 900
    assert file.prioriser([2, 3], magasin) == 0   # refaire ne change rien
    assert magasin.file[2]["priorite"] == file.PRIORITE_AFFICHES + 100


def test_sons_choisis_pour_les_artistes_affiches(site_importe, monkeypatch):
    """Classements de tests/donnees/deezer_test_attendu.md : Lune Rousse, Kalo, Mira Sol en tête."""
    from app.imports import traitement
    from app.stats import vue_defaut
    vue = vue_defaut.calculer(site_importe.historique())
    vue.blocs.clear()   # sans course ni skips : seulement le top des artistes
    magasin = site_importe.magasin
    ids = {t: son_id(magasin, t) for t in ("Néons", "Marée", "Feu de camp")}
    monkeypatch.setattr(traitement, "ARTISTES_AFFICHES", 1)
    monkeypatch.setattr(traitement, "SONS_PAR_ARTISTE_AFFICHE", 2)
    assert traitement.sons_des_artistes_affiches(vue) == [ids["Néons"], ids["Marée"]]
    # Feu de camp (Kalo, Mira Sol) compte pour les deux : Escale et Sans titre restent à leur place.
    monkeypatch.setattr(traitement, "ARTISTES_AFFICHES", 3)
    monkeypatch.setattr(traitement, "SONS_PAR_ARTISTE_AFFICHE", 1)
    assert traitement.sons_des_artistes_affiches(vue) == [ids["Néons"], ids["Feu de camp"]]


# ---------- traitement de la file ----------

def catalogue_simule():
    """Deux sons : « Néons » (Lune Rousse, album Ville Basse) et « Marée » (Lune Rousse, Kalo)."""
    m = MagasinMemoire()
    m.creer("artistes", [{"cle": "lune rousse", "nom": "Lune Rousse"}, {"cle": "kalo", "nom": "Kalo"}])
    m.creer("sons", [{"cle": "neons|lune rousse", "titre": "Néons", "artiste_principal": "Lune Rousse"},
                     {"cle": "maree|lune rousse", "titre": "Marée", "artiste_principal": "Lune Rousse"}])
    m.creer("albums", [{"cle": "ville basse|lune rousse", "titre": "Ville Basse", "artiste_id": 1}])
    neons, maree = son_id(m, "Néons"), son_id(m, "Marée")
    lune, kalo = (m.tables["artistes"][c]["id"] for c in ("lune rousse", "kalo"))
    album = m.tables["albums"]["ville basse|lune rousse"]["id"]
    m.lier("sons_artistes", [{"son_id": neons, "artiste_id": lune, "position": 1},
                             {"son_id": maree, "artiste_id": lune, "position": 1},
                             {"son_id": maree, "artiste_id": kalo, "position": 2}])
    m.lier("sons_albums", [{"son_id": neons, "album_id": album}])
    m.ajouter_identifiants([{"type": "isrc", "valeur": "FRAB12100001", "son_id": neons}])
    m.file_ecrire([
        {"son_id": neons, "priorite": 500, "duree_reference_s": 200, "ecoute_max_s": 210, "nb_ecoutes": 3,
         "statut": "en_attente", "tentatives": 0},
        {"son_id": maree, "priorite": 300, "duree_reference_s": None, "ecoute_max_s": 180, "nb_ecoutes": 1,
         "statut": "en_attente", "tentatives": 0},
    ])
    return m, {"neons": neons, "maree": maree, "lune": lune, "kalo": kalo, "album": album}


def trouvaille(rec="rec-1", sortie="Ville Basse", artistes=(("mb-lune", "Lune Rousse"),)):
    return Trouvaille(
        methode="isrc", recording_id=rec, titre="x", duree_s=201, date_sortie="2021",
        artistes=[ArtisteMB(i, n, n) for i, n in artistes],
        sortie=SortieMB("rel-1", "grp-1", sortie, "2021-03-05") if sortie else None,
    )


class ChercheurSimule:
    def __init__(self, reponses):
        self.reponses = dict(reponses)   # titre → Trouvaille, None ou exception
        self.cherches = []
        self.artistes_demandes = []

    def chercher(self, son):
        self.cherches.append(son)
        reponse = self.reponses.get(son.titre)
        if isinstance(reponse, Exception):
            raise reponse
        return reponse

    def pochette(self, sortie):
        return f"https://coverartarchive.org/release/{sortie.id}/front-500" if sortie else None

    def identifiants_artiste(self, mbid):
        self.artistes_demandes.append(mbid)
        return {"mb-lune": ("spotifyLune", 111), "mb-kalo": ("spotifyKalo", 222)}.get(mbid, (None, None))


def test_un_son_trouve_est_range_dans_le_catalogue():
    m, ids = catalogue_simule()
    chercheur = ChercheurSimule({"Néons": trouvaille(), "Marée": None})
    assert file.traiter_file(m, chercheur) is False   # file vide à la fin
    # Ce qui part vers MusicBrainz : titre, artistes, ISRC, album, durées. Rien de personnel.
    neons = chercheur.cherches[0]
    assert (neons.titre, neons.artistes, neons.isrcs, neons.album) == ("Néons", ["Lune Rousse"], ["FRAB12100001"],
                                                                      "Ville Basse")
    assert (neons.duree_reference_s, neons.ecoute_max_s) == (200, 210)

    son = m._par_id("sons", ids["neons"])
    pochette = "https://coverartarchive.org/release/rel-1/front-500"
    assert (son["duree_s"], son["date_sortie"], son["pochette_url"]) == (201, "2021-01-01", pochette)
    assert son["cherche_le"]
    assert m.identifiants[("musicbrainz", "rec-1")] == ids["neons"]
    album = m._par_id("albums", ids["album"])
    assert (album["pochette_url"], album["musicbrainz_id"], album["date_sortie"]) == (pochette, "rel-1",
                                                                                      "2021-03-05")
    lune = m._par_id("artistes", ids["lune"])
    assert (lune["musicbrainz_id"], lune["spotify_id"], lune["deezer_id"]) == ("mb-lune", "spotifyLune", 111)
    assert m.file[ids["neons"]]["statut"] == "trouve"
    assert m.file[ids["maree"]]["statut"] == "introuvable"
    assert m._par_id("sons", ids["maree"])["cherche_le"]


def test_les_plus_ecoutes_d_abord():
    m, _ = catalogue_simule()
    chercheur = ChercheurSimule({})
    file.traiter_file(m, chercheur, ouvriers=1)
    assert [s.titre for s in chercheur.cherches] == ["Néons", "Marée"]


def test_plusieurs_sons_en_meme_temps_chacun_une_seule_fois():
    m = MagasinMemoire()
    m.creer("sons", [{"cle": f"son {i}|x", "titre": f"Son {i}", "artiste_principal": "X"} for i in range(45)])
    m.file_ecrire([{"son_id": l["id"], "priorite": l["id"], "duree_reference_s": 200, "ecoute_max_s": 200,
                    "nb_ecoutes": 2, "statut": "en_attente", "tentatives": 0} for l in m.tables["sons"].values()])
    chercheur = ChercheurSimule({})
    bilan = file.Bilan()
    assert file.traiter_file(m, chercheur, bilan=bilan, ouvriers=4) is False
    assert sorted(s.titre for s in chercheur.cherches) == sorted(f"Son {i}" for i in range(45))
    assert bilan.introuvables == 45
    assert all(l["statut"] == "introuvable" for l in m.file.values())


def test_un_autre_album_ne_donne_pas_sa_pochette_a_celui_de_l_historique():
    m, ids = catalogue_simule()
    file.traiter_file(m, ChercheurSimule({"Néons": trouvaille(sortie="Néons (single)")}))
    album = m._par_id("albums", ids["album"])
    assert album.get("pochette_url") is None and album.get("musicbrainz_id") is None
    assert m._par_id("sons", ids["neons"])["pochette_url"]   # le son, lui, a une pochette


def test_les_identifiants_d_un_artiste_sont_cherches_une_seule_fois():
    m, ids = catalogue_simule()
    deux = (("mb-lune", "Lune Rousse"), ("mb-kalo", "Kalo"))
    chercheur = ChercheurSimule({"Néons": trouvaille(), "Marée": trouvaille("rec-2", sortie=None, artistes=deux)})
    file.traiter_file(m, chercheur)
    assert chercheur.artistes_demandes == ["mb-lune", "mb-kalo"]
    assert m._par_id("artistes", ids["kalo"])["spotify_id"] == "spotifyKalo"


def test_isrc_du_paquet_cherches_ensemble_avant_les_sons():
    m, _ = catalogue_simule()

    class Groupe(ChercheurSimule):
        def prechercher_isrcs(self, isrcs):
            self.groupes = getattr(self, "groupes", []) + [list(isrcs)]
            assert self.cherches == []   # avant la recherche de chaque son

    chercheur = Groupe({"Néons": trouvaille()})
    file.traiter_file(m, chercheur)
    assert chercheur.groupes == [["FRAB12100001"]]   # Marée n'a pas d'ISRC


def test_recherche_groupee_en_echec_chaque_son_cherche_seul():
    """Relecture du lot 5d : une erreur inattendue de la recherche groupée ne bloque pas la file."""
    m, _ = catalogue_simule()

    class GroupeEnPanne(ChercheurSimule):
        def prechercher_isrcs(self, isrcs):
            raise ValueError("réponse inattendue")

    chercheur = GroupeEnPanne({"Néons": trouvaille()})
    assert file.traiter_file(m, chercheur) is False   # file vidée, pas arrêtée
    assert sorted(s.titre for s in chercheur.cherches) == ["Marée", "Néons"]
    assert {l["statut"] for l in m.file.values()} == {"trouve", "introuvable"}


def test_fiche_d_artiste_deja_au_catalogue_pas_redemandee():
    """Lot 5d : « Kalo » a déjà la fiche MusicBrainz mb-lune (autre écriture du même artiste) ;
    après un redémarrage du serveur, rien n'est redemandé à MusicBrainz pour Lune Rousse."""
    m, ids = catalogue_simule()
    m.maj("artistes", ids["kalo"], {"musicbrainz_id": "mb-lune", "spotify_id": "spotifyLune", "deezer_id": 111})
    chercheur = ChercheurSimule({"Néons": trouvaille()})
    file.traiter_file(m, chercheur)
    assert chercheur.artistes_demandes == []
    lune = m._par_id("artistes", ids["lune"])
    assert lune["cherche_le"] and lune.get("musicbrainz_id") is None   # identifiants uniques, déjà pris


def test_artiste_au_nom_different_pas_rattache():
    m, ids = catalogue_simule()
    file.traiter_file(m, ChercheurSimule({"Néons": trouvaille(artistes=(("mb-x", "Quelqu'un d'autre"),))}))
    assert m._par_id("artistes", ids["lune"]).get("cherche_le") is None


def test_identifiant_deja_pris_par_un_autre_artiste_pas_recopie():
    m, ids = catalogue_simule()
    m.maj("artistes", ids["kalo"], {"spotify_id": "spotifyLune"})
    file.traiter_file(m, ChercheurSimule({"Néons": trouvaille()}))
    lune = m._par_id("artistes", ids["lune"])
    assert lune.get("spotify_id") is None and lune["musicbrainz_id"] == "mb-lune"


def test_musicbrainz_indisponible_on_attend_et_le_son_reste_dans_la_file():
    m, ids = catalogue_simule()
    assert file.traiter_file(m, ChercheurSimule({"Néons": MusicBrainzIndisponible()})) is False
    assert m.file[ids["neons"]]["statut"] == "en_attente"
    assert m.file[ids["neons"]]["tentatives"] == 0


def test_erreur_inattendue_trois_essais_puis_mis_de_cote():
    m, ids = catalogue_simule()
    chercheur = ChercheurSimule({"Néons": ValueError("oups"), "Marée": None})
    file.traiter_file(m, chercheur)
    assert m.file[ids["neons"]]["statut"] == "erreur"
    assert m.file[ids["neons"]]["tentatives"] == 3
    assert m.file[ids["maree"]]["statut"] == "introuvable"   # la file n'est pas bloquée


def test_un_import_qui_arrive_arrete_la_file():
    m, ids = catalogue_simule()
    chercheur = ChercheurSimule({})
    assert file.traiter_file(m, chercheur, arreter=lambda: len(chercheur.cherches) == 1, ouvriers=1) is True
    assert m.file[ids["maree"]]["statut"] == "en_attente"   # reprendra au tour suivant


def test_dates_partielles():
    assert [file._date(d) for d in ("1975", "1975-11", "1975-11-21", None, "")] == [
        "1975-01-01", "1975-11-01", "1975-11-21", None, None]
