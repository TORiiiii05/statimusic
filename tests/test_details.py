"""Fiches des pages détail (lot 5c) : valeurs de tests/donnees/deezer_test_attendu.md, section
« Lot 5c », et recommandations « À la même période » sur de petits historiques inventés."""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from app.historique import parquet, regles
from app.historique.construction import historique_depuis_export_deezer
from app.stats import details, filtres, vue_defaut

EXPORT = Path(__file__).parent / "donnees" / "export_deezer_test.xlsx"
EXCEPTIONS = regles.ARTISTES_AVEC_VIRGULE | {"Ciel, Mon Mari"}


@pytest.fixture(scope="module")
def ecoutes(tmp_path_factory):
    destination = tmp_path_factory.mktemp("details") / "historique.parquet"
    historique_depuis_export_deezer(EXPORT, destination, "import-test")
    return vue_defaut.preparer(parquet.lire(destination), exceptions=EXCEPTIONS)


@pytest.fixture(scope="module")
def contexte(ecoutes):
    return details.Contexte(ecoutes, ecoutes)


def noms(lignes):
    return [(l["nom"], l["secondes"]) for l in lignes]


# --- Faux export Deezer ------------------------------------------------------------

def test_fiche_artiste(contexte):
    f = contexte.fiche("artiste", "lune rousse")
    assert (f["nom"], f["rang"], f["secondes"], f["ecoutes"]) == ("Lune Rousse", 1, 4429, 21)
    assert f["decouverte"]["date_utc"] == "2025-03-28T23:10:00+00:00"   # 29/03 00:10 à Paris
    assert f["decouverte"]["son"]["nom"] == "Néons"
    assert noms(f["sons"]) == [("Néons", 2580), ("Marée", 1229), ("Néons (Live)", 620)]
    assert noms(f["albums"]) == [("Ville Basse", 2909), ("Live à la Cigale", 620),
                                 ("Ville Basse (Deluxe)", 480), ("Néons - Single", 420)]
    assert [l["rang"] for l in f["albums"]] == [1, 2, 3, 4]


def test_decouverte_avec_une_ecoute_de_15_s(contexte):
    """Kalo : n°3 (Escale, 15 s, 29/03 09:04 à Paris), valide depuis le seuil des 10 s (lot 5d)."""
    f = contexte.fiche("artiste", "kalo")
    assert f["decouverte"]["date_utc"] == "2025-03-29T08:04:00+00:00"
    assert f["decouverte"]["son"]["nom"] == "Escale"
    assert noms(f["sons"]) == [("Feu de camp", 1360), ("Escale", 780), ("Feu de camp - Remix", 425)]


def test_featuring_dans_le_top_titres(contexte):
    """Mira Sol est créditée sur Feu de camp et le remix : ils sont dans ses titres."""
    f = contexte.fiche("artiste", "mira sol")
    assert noms(f["sons"]) == [("Feu de camp", 1360), ("Sans titre", 465), ("Feu de camp - Remix", 425)]
    assert noms(f["albums"]) == [("Démos", 465)]   # albums dont elle est l'artiste principale


def test_fiche_album(contexte):
    f = contexte.fiche("album", "ville basse|lune rousse")
    assert (f["nom"], f["rang"], f["rang_artiste"], f["secondes"], f["ecoutes"]) == ("Ville Basse", 1, 1, 2909, 14)
    assert f["artiste"]["nom"] == "Lune Rousse"
    # Néons compté seulement sur cet album (7 × 240 s), pas ses autres versions.
    assert noms(f["sons"]) == [("Néons", 1680), ("Marée", 1229)]
    assert f["decouverte"]["son"]["nom"] == "Néons"
    f = contexte.fiche("album", "ville basse deluxe|lune rousse")
    assert (f["rang"], f["rang_artiste"]) == (5, 3)   # Lune Rousse : Ville Basse, Live, Deluxe


def test_fiche_son(contexte):
    f = contexte.fiche("son", "feu de camp|kalo")
    assert (f["nom"], f["rang"], f["rang_artiste"], f["secondes"], f["ecoutes"]) == ("Feu de camp", 2, 1, 1360, 8)
    assert [a["nom"] for a in f["liste_artistes"]] == ["Kalo", "Mira Sol"]
    assert f["album"]["nom"] == "Braises"
    f = contexte.fiche("son", "escale|kalo")
    assert (f["rang"], f["rang_artiste"]) == (5, 2)   # Kalo : Feu de camp, Escale, Remix


def test_plateformes_pas_a_pas(contexte):
    """213 jours : par semaine, 32 semaines (comme la course) ; total = temps de l'artiste."""
    f = contexte.fiche("artiste", "lune rousse")
    assert "courbe" not in f   # retirée le 14/12/2026
    p = f["plateformes"]
    assert p["pas"] == "semaine" and len(p["periodes"]) == 32
    assert list(p["series"]) == ["deezer"]
    assert sum(p["series"]["deezer"]["secondes"]) == 4429 and sum(p["series"]["deezer"]["ecoutes"]) == 21
    assert p["series"]["deezer"]["secondes"][0] == 709


def test_discographie_sans_les_singles(contexte):
    """« Néons - Single » : « single » dans le titre."""
    f = contexte.fiche("artiste", "lune rousse")
    assert [a["nom"] for a in f["discographie"]] == ["Ville Basse", "Live à la Cigale", "Ville Basse (Deluxe)"]
    assert "Néons - Single" in [a["nom"] for a in f["albums"]]   # le Top albums les garde


def test_single_reconnu_a_son_titre():
    """Un seul son écouté sur l'album, du même titre que l'album : un single."""
    lignes = [ecoute(j, "Seum", "A", album="Seum") for j in (1, 2)]
    lignes += [ecoute(j, t, "A", album="Le Grand Album") for j in (1, 2) for t in ("Un", "Deux")]
    lignes += [ecoute(3, "Trois", "A", album="Autre Album")]   # un seul son, autre titre : gardé
    f = contexte_de(lignes).fiche("artiste", "a")
    assert sorted(a["nom"] for a in f["discographie"]) == ["Autre Album", "Le Grand Album"]


def test_fiche_sur_une_periode(ecoutes):
    """Mai 2025 : le graphique passe en jours, la découverte reste celle de tout l'historique."""
    mai = filtres.Filtres("dates", date(2025, 5, 1), date(2025, 5, 31))
    periode = filtres.filtrer(ecoutes, mai, "Europe/Paris", date(2026, 12, 13))
    ctx = details.Contexte(ecoutes, periode, bornes=mai.bornes(date(2026, 12, 13)))
    f = ctx.fiche("artiste", "lune rousse")
    assert (f["rang"], f["secondes"]) == (1, 980)
    assert f["plateformes"]["pas"] == "jour" and len(f["plateformes"]["periodes"]) == 31
    assert f["decouverte"]["date_utc"] == "2025-03-28T23:10:00+00:00"
    assert ctx.fiche("artiste", "ciel mon mari") is None   # rien d'écouté en mai


def test_fiche_en_nombre_d_ecoutes(ecoutes):
    ctx = details.Contexte(ecoutes, ecoutes, tri=vue_defaut.TRI_ECOUTES)
    f = ctx.fiche("artiste", "kalo")
    # Escale (4 écoutes) reste derrière Feu de camp (7) ; le remix (2) en dernier.
    assert [l["nom"] for l in f["sons"]] == ["Feu de camp", "Escale", "Feu de camp - Remix"]


# --- Recommandations « À la même période » ----------------------------------------------

def ecoute(jour, titre, artiste, secondes=100, album="Album", son_id=None):
    return {
        "date_utc": pd.Timestamp(f"2025-01-{jour:02d} 12:00", tz="UTC"), "titre": titre, "artiste": artiste,
        "album": album, "secondes": secondes, "valide": regles.est_valide(secondes), "son_id": son_id,
        "mix": False, "plateforme": "spotify",
    }


def contexte_de(lignes):
    df = vue_defaut.preparer(pd.DataFrame(lignes))
    return details.Contexte(df, df)


def histoire():
    """A écouté les jours 1 à 3. B : seulement ces jours-là (lié). C : tous les jours, autant
    (gros artiste, pas lié). D : jour 3 puis 4 à 9 (surtout ailleurs). E : un seul jour avec A.

    Écoutes des autres ces jours-là : B 300, C 300, D 100, E 100 = 800 s ; en tout : B 300,
    C 1 000, D 700, E 100 = 2 100 s. B : 37,5 % ces jours-là contre 14,3 % d'habitude → lié.
    C : 37,5 % contre 47,6 % ; D : 12,5 % contre 33,3 % → non. E : un seul jour en commun → non."""
    lignes = []
    for jour in (1, 2, 3):
        lignes += [ecoute(jour, "Chanson A", "A", album="Album A"), ecoute(jour, "Chanson B", "B", album="Album B")]
    lignes.append(ecoute(1, "Chanson E", "E", album="Album E"))
    for jour in range(1, 11):
        lignes.append(ecoute(jour, "Chanson C", "C", album="Album C"))
    for jour in range(3, 10):
        lignes.append(ecoute(jour, "Chanson D", "D", album="Album D"))
    return lignes


def test_recos_garde_ce_qui_est_lie_au_meme_jour():
    recos = contexte_de(histoire()).fiche("artiste", "a")["recos"]
    assert [r["nom"] for r in recos["artistes"]] == ["B"]
    assert [r["nom"] for r in recos["sons"]] == ["Chanson B"]
    assert recos["albums"] is None


def test_recos_excluent_les_sons_de_l_artiste():
    """Sur la page d'un son de A, ni A ni ses autres sons ne sont proposés."""
    lignes = histoire() + [ecoute(j, "Autre de A", "A", album="Album A") for j in (1, 2)]
    ctx = contexte_de(lignes)
    recos = ctx.fiche("son", "chanson a|a")["recos"]
    assert [r["nom"] for r in recos["artistes"]] == ["B"]
    assert [r["nom"] for r in recos["sons"]] == ["Chanson B"]
    recos = ctx.fiche("artiste", "a")["recos"]
    assert "Autre de A" not in [r["nom"] for r in recos["sons"]]


def test_recos_d_un_album():
    recos = contexte_de(histoire()).fiche("album", "album a|a")["recos"]
    assert [r["nom"] for r in recos["albums"]] == ["Album B"]
    assert [r["nom"] for r in recos["artistes"]] == ["B"]


def test_recos_d_un_featuring_excluent_ses_artistes():
    """« A, B » : sur la page du son, ni A ni B, ni leurs sons."""
    lignes = histoire() + [ecoute(j, "Duo", "A, B", album="Album A") for j in (1, 2, 3)]
    recos = contexte_de(lignes).fiche("son", "duo|a")["recos"]
    assert recos["artistes"] == [] and recos["sons"] == []


def test_pas_de_recos_sans_assez_de_jours():
    lignes = histoire() + [ecoute(5, "Rare", "Z")]
    assert contexte_de(lignes).fiche("artiste", "z")["recos"] is None


def test_completer_pose_les_identifiants():
    f = contexte_de(histoire()).fiche("artiste", "a")
    assert details.cles_a_chercher(f)["artiste"] == {"b"}
    details.completer(f, {"artiste": {"b": 12}, "son": {"chanson b|b": 40}, "album": {"album a|a": 7}})
    assert f["recos"]["artistes"][0]["element"] == 12
    assert f["recos"]["sons"][0]["element"] == 40
    assert f["albums"][0]["element"] == 7


# --- Précalcul à l'import et fiches à la demande (faux site, aucune connexion à Supabase) ---

@pytest.fixture(scope="module")
def site():
    from app.envoi import preparer_faux_export
    from app.imports.traitement import traiter_suivants
    from test_import_reprise import Site

    site = Site()
    preparer_faux_export(site.magasin)
    site.envoyer()
    traiter_suivants(site.base, site.stockage, site.magasin, taille_morceau=10)
    return site


def ident(site, table, cle):
    return site.magasin.tables[table][cle]["id"]


def test_l_import_range_les_fiches(site):
    from test_import_reprise import UTILISATEUR

    blocs = site.base.blocs[UTILISATEUR]
    lune = blocs[details.bloc_precalcule("artiste", ident(site, "artistes", "lune rousse"))]
    assert (lune["nom"], lune["rang"], lune["secondes"]) == ("Lune Rousse", 1, 4429)
    assert all(s["element"] is not None for s in lune["sons"])
    assert all(a["element"] is not None for a in lune["albums"])
    fiches = [b for b in blocs if b.startswith(details.PREFIXE_PRECALCUL)]
    assert len(fiches) == 5 + 8 + 8   # tous les artistes, albums et sons (moins de 200)
    son = next(b for b in fiches if b.startswith("detail:son:") and blocs[b]["nom"] == "Feu de camp")
    assert [a["element"] for a in blocs[son]["liste_artistes"]] == [
        ident(site, "artistes", "kalo"), ident(site, "artistes", "mira sol")]


def test_seuil_des_fiches_precalculees(ecoutes):
    vue = vue_defaut.calculer(ecoutes.drop(columns=[c for c in ecoutes if c not in (
        "date_utc", "titre", "artiste", "album", "secondes", "valide", "mix", "plateforme", "son_id")]),
        exceptions=EXCEPTIONS)
    classements = vue_defaut.Classements(vue.artistes, vue.sons, vue.albums)
    ids = {"artiste": {c: i for i, c in enumerate(vue.artistes["cle"], 1)},
           "album": {c: i for i, c in enumerate(vue.albums["cle"], 1)},
           "son": {c: i for i, c in enumerate(vue.sons["cle"], 1)}}
    blocs = details.precalculer(vue.ecoutes, classements, ids, seuil=2)
    assert sorted(blocs) == ["detail:album:1", "detail:album:2", "detail:artiste:1", "detail:artiste:2",
                             "detail:son:1", "detail:son:2"]


class CacheFiches:
    """Cache des fiches à la demande, rangé avec les blocs de l'utilisateur."""

    def __init__(self, site):
        self.site = site

    def version(self, utilisateur_id):
        return "v1"

    def lire(self, utilisateur_id, cle):
        return self.site.base.blocs.get(utilisateur_id, {}).get(details.PREFIXE_DEMANDE + cle)

    def ranger(self, utilisateur_id, cle, contenu):
        import json

        self.site.base.blocs.setdefault(utilisateur_id, {})[details.PREFIXE_DEMANDE + cle] = json.loads(json.dumps(contenu))

    def effacer(self, utilisateur_id, cle):
        self.site.base.blocs.get(utilisateur_id, {}).pop(details.PREFIXE_DEMANDE + cle, None)


def test_fiche_a_la_demande(site):
    from test_import_reprise import UTILISATEUR

    cache = CacheFiches(site)
    jour = date(2026, 12, 13)
    kalo = ident(site, "artistes", "kalo")
    mai = filtres.Filtres("dates", date(2025, 5, 1), date(2025, 5, 31))
    assert details.calculer_et_ranger(UTILISATEUR, "Europe/Paris", mai, jour, "artiste", kalo, "kalo",
                                      site.stockage, site.magasin, cache)
    fiche = cache.lire(UTILISATEUR, details.cle_demande(mai.cle(jour), "artiste", kalo))["fiche"]
    assert (fiche["element"], fiche["secondes"], fiche["plateformes"]["pas"]) == (kalo, 200, "jour")   # le remix
    assert [s["nom"] for s in fiche["sons"]] == ["Feu de camp - Remix"]
    assert fiche["sons"][0]["element"] is not None

    # Rien d'écouté sur la période : fiche vide, gardée quand même (pas de calcul à chaque visite).
    vide = filtres.Filtres("dates", date(2024, 1, 1), date(2024, 12, 31))
    details.calculer_et_ranger(UTILISATEUR, "Europe/Paris", vide, jour, "artiste", kalo, "kalo",
                               site.stockage, site.magasin, cache)
    assert cache.lire(UTILISATEUR, details.cle_demande(vide.cle(jour), "artiste", kalo)) == {"fiche": None}


def test_fiche_d_un_son_a_la_demande(site):
    """Un son du catalogue se retrouve par son identifiant dans l'historique."""
    historique = site.historique()
    neons = int(historique.loc[historique["titre"] == "Néons", "son_id"].iloc[0])
    contenu = details.calculer(historique, filtres.Filtres(), "Europe/Paris", date(2026, 12, 13), EXCEPTIONS,
                               "son", neons, "neons|lune rousse")
    assert (contenu["fiche"]["nom"], contenu["fiche"]["secondes"]) == ("Néons", 2580)
