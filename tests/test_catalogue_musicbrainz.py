"""Recherche des sons dans MusicBrainz : règles de correspondance et appels.

Aucune connexion à MusicBrainz : les réponses sont écrites à la main, au format
de l'API (vérifié le 09/12/2026 sur un vrai son public). Artistes et sons inventés.
"""

import pytest

from app.catalogue import correspondance as c
from app.catalogue.correspondance import SonACherche
from app.catalogue.musicbrainz import AGENT, ClientMusicBrainz, MusicBrainzIndisponible


def enregistrement(id_="rec-1", titre="Néons", duree_s=200, artistes=(("Lune Rousse", "a-1"),),
                   date="2021-03-05", sorties=(), precision=None):
    e = {
        "id": id_, "title": titre, "length": duree_s * 1000 if duree_s else None,
        "first-release-date": date,
        "artist-credit": [{"name": nom, "artist": {"id": aid, "name": nom}} for nom, aid in artistes],
        "releases": list(sorties),
    }
    if precision:
        e["disambiguation"] = precision
    return e


def sortie(id_, titre, type_="Album", secondaires=(), statut="Official", date="2021-03-05"):
    return {"id": id_, "title": titre, "status": statut, "date": date,
            "release-group": {"id": f"g-{id_}", "primary-type": type_, "secondary-types": list(secondaires)}}


def son(**kw):
    base = dict(titre="Néons", artistes=["Lune Rousse"], duree_reference_s=200)
    return SonACherche(**{**base, **kw})


# ---------- durée de référence ----------

def test_duree_de_reference_la_plus_frequente_pas_la_plus_longue():
    # Deezer compte parfois deux fois la durée du morceau : 400 s ne doit pas gagner.
    assert c.duree_reference([200, 200, 200, 400, 150, 10]) == 200


def test_pas_de_duree_de_reference_sans_repetition():
    assert c.duree_reference([200, 230]) is None
    assert c.duree_reference([8, 8, 5]) is None   # skips seulement


def test_egalite_la_plus_longue_des_deux():
    assert c.duree_reference([180, 180, 200, 200]) == 200


# ---------- règle 1 : ISRC ----------

def test_isrc_sur_meme_sans_duree():
    trouve = c.choisir(son(duree_reference_s=None), [enregistrement(duree_s=None)], [])
    assert (trouve.methode, trouve.recording_id) == ("isrc", "rec-1")


def test_isrc_prefere_le_meme_titre_et_la_meme_version():
    live = enregistrement("rec-live", precision="live, 2022-07-01")
    autre = enregistrement("rec-autre", titre="Autre chose")
    bon = enregistrement("rec-bon")
    assert c.choisir(son(), [live, autre, bon], []).recording_id == "rec-bon"


# ---------- règle 2 : titre identique ----------

@pytest.mark.parametrize("duree_mb, accepte", [
    (200, True), (230, True), (231, False), (195, True), (194, False),
])
def test_titre_identique_marges_de_duree(duree_mb, accepte):
    trouve = c.choisir(son(), [], [enregistrement(duree_s=duree_mb)])
    assert (trouve is not None) == accepte
    if accepte:
        assert trouve.methode == "titre"


def test_titre_identique_apres_nettoyage_et_sans_accents():
    trouve = c.choisir(son(titre="Neons"), [], [enregistrement(titre="Néons (Remastered 2021)")])
    assert trouve is not None


def test_nom_credite_compte_meme_si_le_nom_officiel_differe():
    e = enregistrement()
    e["artist-credit"] = [{"name": "Lune Rousse", "artist": {"id": "a-1", "name": "Lune R."}}]
    assert c.choisir(son(), [], [e]) is not None


def test_autre_artiste_refuse():
    assert c.choisir(son(), [], [enregistrement(artistes=(("Kalo", "a-2"),))]) is None


def test_sans_duree_musicbrainz_refuse():
    assert c.choisir(son(), [], [enregistrement(duree_s=None)]) is None


@pytest.mark.parametrize("titre_mb, precision", [
    ("Néons (Live)", None), ("Néons", "live, 2022"), ("Néons - Remix", None), ("Néons (Sped Up)", None),
])
def test_live_remix_accelere_jamais_pris_pour_l_original(titre_mb, precision):
    assert c.choisir(son(), [], [enregistrement(titre=titre_mb, precision=precision)]) is None


def test_un_live_trouve_son_live():
    trouve = c.choisir(son(titre="Néons (Live)"), [], [enregistrement(titre="Néons", precision="live")])
    assert trouve is not None


def test_plusieurs_candidats_la_duree_la_plus_proche():
    loin = enregistrement("rec-loin", duree_s=225)
    proche = enregistrement("rec-proche", duree_s=201)
    assert c.choisir(son(), [], [loin, proche]).recording_id == "rec-proche"


def test_plusieurs_fiches_l_original_pas_la_compilation_recente():
    compil = enregistrement("rec-compil", duree_s=200, date="2023-08-11",
                            sorties=[sortie("s-c", "Hits 2023", secondaires=["Compilation"])])
    original = enregistrement("rec-orig", duree_s=205, date="1975-10-31", sorties=[sortie("s-o", "Opéra")])
    reedition = enregistrement("rec-reed", duree_s=200, date="2011-01-01", sorties=[sortie("s-r", "Opéra")])
    assert c.choisir(son(), [], [compil, reedition, original]).recording_id == "rec-orig"


def test_plusieurs_fiches_celle_de_l_album_de_l_historique_d_abord():
    autre = enregistrement("rec-autre", date="2010", sorties=[sortie("s-a", "Premier album")])
    du_bon_album = enregistrement("rec-bon", date="2021", sorties=[sortie("s-b", "Ville Basse")])
    assert c.choisir(son(album="Ville Basse"), [], [autre, du_bon_album]).recording_id == "rec-bon"


# ---------- longue traîne ----------

@pytest.mark.parametrize("duree_mb, accepte", [(240, True), (214, True), (213, False)])
def test_longue_traine(duree_mb, accepte):
    s = son(duree_reference_s=None, ecoute_max_s=219)
    trouve = c.choisir(s, [], [enregistrement(duree_s=duree_mb)])
    assert (trouve is not None) == accepte
    if accepte:
        assert trouve.methode == "longue_traine"


def test_ni_reference_ni_ecoute_refuse():
    assert c.choisir(son(duree_reference_s=None), [], [enregistrement()]) is None


# ---------- règle 3 : titre approché ----------

def test_titre_approche():
    s = son(titre="Feu de camp", artistes=["Kalo", "Mira Sol"])
    e = enregistrement(titre="Feu de camp au bord de l'eau", duree_s=203, artistes=(("Mira Sol", "a-3"),))
    assert c.choisir(s, [], [e]).methode == "approche"


@pytest.mark.parametrize("titre_mb, duree_mb", [
    ("Feu de camp au bord de l'eau", 206),   # plus de 5 s d'écart
    ("Feu", 200),                            # titre trop court
])
def test_titre_approche_refuse(titre_mb, duree_mb):
    s = son(titre="Feu de camp", artistes=["Kalo"])
    e = enregistrement(titre=titre_mb, duree_s=duree_mb, artistes=(("Kalo", "a-2"),))
    assert c.choisir(s, [], [e]) is None


def test_titre_approche_demande_une_duree_de_reference():
    s = son(titre="Feu de camp", artistes=["Kalo"], duree_reference_s=None, ecoute_max_s=200)
    e = enregistrement(titre="Feu de camp au bord de l'eau", duree_s=200, artistes=(("Kalo", "a-2"),))
    assert c.choisir(s, [], [e]) is None


# ---------- album et artistes ----------

def test_album_de_l_historique_d_abord():
    sorties = [sortie("s-best", "Best Of", secondaires=["Compilation"], date="2010"),
               sortie("s-album", "Ville Basse", date="2021"),
               sortie("s-single", "Néons", type_="Single", date="2020")]
    trouve = c.choisir(son(album="Ville basse"), [enregistrement(sorties=sorties)], [])
    assert trouve.sortie.id == "s-album"
    assert trouve.sortie.groupe_id == "g-s-album"


def test_sinon_premier_album_officiel_sans_compilation_ni_bande_originale():
    sorties = [sortie("s-bo", "Le Film", secondaires=["Soundtrack"], date="2019"),
               sortie("s-best", "Best Of", secondaires=["Compilation"], date="2018"),
               sortie("s-single", "Néons", type_="Single", date="2020"),
               sortie("s-album", "Ville Basse", date="2021")]
    assert c.choisir(son(album="Inconnu"), [enregistrement(sorties=sorties)], []).sortie.id == "s-album"


def test_infos_du_son_et_artistes_credites():
    e = enregistrement(artistes=(("Lune Rousse", "a-1"), ("Kalo", "a-2"), ("Lune Rousse", "a-1")))
    trouve = c.choisir(son(), [e], [])
    assert (trouve.duree_s, trouve.date_sortie) == (200, "2021-03-05")
    assert [(a.id, a.nom) for a in trouve.artistes] == [("a-1", "Lune Rousse"), ("a-2", "Kalo")]
    assert trouve.sortie is None


# ---------- appels à MusicBrainz et Cover Art Archive ----------

class Reponse:
    def __init__(self, code=200, donnees=None):
        self.status_code = code
        self._donnees = donnees or {}

    def json(self):
        return self._donnees

    def raise_for_status(self):
        raise RuntimeError(self.status_code)


class SessionSimulee:
    def __init__(self, reponses):
        self.reponses = list(reponses)
        self.appels = []

    def get(self, adresse, params=None, headers=None, timeout=None, allow_redirects=True):
        self.appels.append({"adresse": adresse, "params": params or {}, "headers": headers or {}})
        return self.reponses.pop(0)


class Horloge:
    def __init__(self):
        self.t = 0.0
        self.attentes = []

    def __call__(self):
        return self.t

    def attendre(self, secondes):
        self.attentes.append(round(secondes, 3))
        self.t += secondes


def client(reponses):
    horloge = Horloge()
    session = SessionSimulee(reponses)
    return ClientMusicBrainz(session, attendre=horloge.attendre, horloge=horloge), session, horloge


def test_contact_dans_chaque_requete_et_pas_d_e_mail():
    mb, session, _ = client([Reponse(200, {"recordings": []})])
    mb.chercher_par_isrc("FRAB12100001")
    agent = session.appels[0]["headers"]["User-Agent"]
    assert agent == AGENT and "github.com" in agent and "@" not in agent


def test_une_requete_par_seconde_au_plus():
    mb, _, horloge = client([Reponse(200, {"recordings": []})] * 3)
    for _ in range(3):
        mb.chercher_par_isrc("FRAB12100001")
    assert horloge.attentes == [1.0, 1.0]


def test_refus_temporaire_on_ralentit_puis_on_reaccelere():
    mb, session, horloge = client([Reponse(503), Reponse(503), Reponse(200, {"recordings": [{"id": "r"}]}),
                                   Reponse(200, {"recordings": []})])
    assert mb.chercher_par_isrc("FRAB12100001") == [{"id": "r"}]
    assert len(session.appels) == 3
    assert horloge.attentes == [1.5, 2.0]          # + 0,5 s par refus
    mb.chercher_par_isrc("FRAB12100001")
    assert horloge.attentes[-1] == 1.9             # - 0,1 s par requête acceptée


def test_jamais_plus_lent_que_3_s_ni_plus_rapide_que_1_s():
    mb, _, horloge = client([Reponse(503)] * 5 + [Reponse(503)] * 5)
    for _ in range(2):
        with pytest.raises(MusicBrainzIndisponible):
            mb.chercher_par_isrc("FRAB12100001")
    assert max(horloge.attentes) == 3.0
    mb, _, horloge = client([Reponse(200, {"recordings": []})] * 4)
    for _ in range(4):
        mb.chercher_par_isrc("FRAB12100001")
    assert horloge.attentes == [1.0, 1.0, 1.0]


def test_fiche_d_un_artiste_lue_une_seule_fois():
    liens = {"relations": [{"url": {"resource": "https://www.deezer.com/artist/27"}}]}
    mb, session, _ = client([Reponse(200, liens)])
    assert mb.identifiants_artiste("a-1") == (None, 27)
    assert mb.identifiants_artiste("a-1") == (None, 27)
    assert len(session.appels) == 1


def test_musicbrainz_indisponible_apres_5_refus():
    mb, _, _ = client([Reponse(503)] * 5)
    with pytest.raises(MusicBrainzIndisponible):
        mb.chercher_par_isrc("FRAB12100001")


def test_isrc_mal_forme_aucun_appel():
    mb, session, _ = client([])
    assert mb.chercher_par_isrc("pas un isrc") == []
    assert session.appels == []


def test_recherche_par_titre_echappe_les_guillemets():
    mb, session, _ = client([Reponse(200, {"recordings": []})])
    mb.chercher_par_titre('Le "grand" soir', "Kalo")
    assert session.appels[0]["params"]["query"] == 'recording:"Le \\"grand\\" soir" AND artist:"Kalo"'


def test_par_isrc_d_abord_puis_par_titre():
    mb, session, _ = client([Reponse(200, {"recordings": []}),
                             Reponse(200, {"recordings": [enregistrement()]})])
    trouve = mb.chercher(son(isrcs=["FRAB12100001"]))
    assert trouve.methode == "titre"
    assert [a["params"]["query"] for a in session.appels] == [
        "isrc:FRAB12100001", 'recording:"Néons" AND artist:"Lune Rousse"']


def test_recherche_groupee_des_isrc():
    """Lot 5d : une requête pour plusieurs ISRC ; chaque son lit ensuite sa part, sans requête.
    Un ISRC sans réponse dans la recherche groupée : rien à chercher de plus pour lui."""
    neons = dict(enregistrement(), isrcs=["FRAB12100001"])
    maree = dict(enregistrement("rec-2", "Marée"), isrcs=["frab12100002", "FRAB12100099"])
    mb, session, _ = client([Reponse(200, {"count": 2, "recordings": [neons, maree]}),
                             Reponse(200, {"recordings": [enregistrement()]})])
    mb.prechercher_isrcs(["FRAB12100001", "FRAB12100002", "FRAB12100003", "pas un isrc"])
    assert session.appels[0]["params"]["query"] == "isrc:FRAB12100001 OR isrc:FRAB12100002 OR isrc:FRAB12100003"
    assert session.appels[0]["params"]["limit"] == 100
    assert mb.chercher(son(isrcs=["FRAB12100001"])).recording_id == "rec-1"
    assert mb.chercher_par_isrc("FRAB12100002") == [maree]
    assert mb.chercher_par_isrc("FRAB12100003") == []
    assert len(session.appels) == 1
    mb.chercher_par_isrc("FRAB12100001")   # déjà lue : nouvelle requête, comme avant
    assert len(session.appels) == 2


def test_recherche_groupee_tronquee_chacun_cherche_seul():
    mb, session, _ = client([Reponse(200, {"count": 150, "recordings": [enregistrement()] * 100}),
                             Reponse(200, {"recordings": []})])
    mb.prechercher_isrcs(["FRAB12100001", "FRAB12100002"])
    mb.chercher_par_isrc("FRAB12100001")
    assert [a["params"]["query"] for a in session.appels][-1] == "isrc:FRAB12100001"


def test_identifiants_spotify_et_deezer_de_l_artiste():
    liens = {"relations": [
        {"url": {"resource": "https://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi"}},
        {"url": {"resource": "https://www.deezer.com/artist/1477045"}},
        {"url": {"resource": "https://www.deezer.com/fr/artist/27"}},
        {"url": {"resource": "https://fr.wikipedia.org/wiki/Exemple"}},
    ]}
    mb, session, _ = client([Reponse(200, liens)])
    assert mb.identifiants_artiste("a-1") == ("4tZwfgrHOc3mvqYlEYSvVi", 27)
    assert session.appels[0]["params"]["inc"] == "url-rels"


def test_deux_liens_spotify_aucun_n_est_sur():
    liens = {"relations": [{"url": {"resource": "https://open.spotify.com/artist/" + "A" * 22}},
                           {"url": {"resource": "https://open.spotify.com/artist/" + "B" * 22}}]}
    mb, _, _ = client([Reponse(200, liens)])
    assert mb.identifiants_artiste("a-1") == (None, None)


def test_pochette_de_la_sortie_sinon_de_l_album():
    s = c.SortieMB("s-1", "g-1", "Ville Basse", None)
    mb, session, _ = client([Reponse(404), Reponse(307)])
    assert mb.pochette(s) == "https://coverartarchive.org/release-group/g-1/front-500"
    mb, _, _ = client([Reponse(307)])
    assert mb.pochette(s) == "https://coverartarchive.org/release/s-1/front-500"
    mb, _, _ = client([Reponse(404), Reponse(404)])
    assert mb.pochette(s) is None
