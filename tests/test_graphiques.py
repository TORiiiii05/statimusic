"""Graphiques, skips et récaps (lot 5a) sur le faux export Deezer.

Chaque valeur vient de tests/donnees/deezer_test_attendu.md, section « Lot 5a ».
"""

from pathlib import Path

import pandas as pd
import pytest

from app.historique import parquet, regles
from app.historique.construction import historique_depuis_export_deezer
from app.stats import dessins, formats, graphiques, vue_defaut

EXPORT = Path(__file__).parent / "donnees" / "export_deezer_test.xlsx"
EXCEPTIONS = regles.ARTISTES_AVEC_VIRGULE | {"Ciel, Mon Mari"}


@pytest.fixture(scope="module")
def blocs(tmp_path_factory):
    destination = tmp_path_factory.mktemp("graphiques") / "historique.parquet"
    historique_depuis_export_deezer(EXPORT, destination, "import-test")
    return vue_defaut.calculer(parquet.lire(destination), exceptions=EXCEPTIONS).blocs


def test_evolution_par_mois(blocs):
    lignes = [(l["mois"], l["plateforme"], l["secondes"], l["ecoutes"]) for l in blocs["evolution"]["lignes"]]
    assert lignes == [
        ("2025-03", "deezer", 934, 7), ("2025-04", "deezer", 965, 6), ("2025-05", "deezer", 1180, 5),
        ("2025-06", "deezer", 840, 5), ("2025-07", "deezer", 1015, 6), ("2025-08", "deezer", 1140, 6),
        ("2025-09", "deezer", 775, 4), ("2025-10", "deezer", 1690, 8),
    ]
    assert sum(l[2] for l in lignes) == 8539


def test_horloge(blocs):
    heures = {h["heure"]: (h["secondes"], h["ecoutes"]) for h in blocs["horloge"]["heures"]}
    assert len(heures) == 24
    assert heures[0] == (920, 4)
    assert heures[1] == (269, 2)     # n°4 et n°5 (29 s : valide depuis le seuil des 10 s)
    assert heures[2] == (620, 3)     # n°43 et n°44 : 02:30 à Paris toutes les deux
    assert heures[20] == (825, 4)
    assert heures[4] == heures[5] == heures[6] == heures[7] == heures[8] == (0, 0)
    assert max(heures, key=lambda h: heures[h][0]) == 0
    assert sum(s for s, _ in heures.values()) == 8539


def test_skips(blocs):
    artistes = [(s["nom"], s["lancements"], s["skips"], round(s["taux"] * 100, 1)) for s in blocs["skips"]["artistes"]]
    # Seuls skips : n°12 (0 s, Dimanche : 7 lancements) et n°38 (5 s, Escale de Kalo).
    assert artistes == [("Kalo", 17, 1, 5.9)]
    # Néons : 11 lancements, aucun skip ; les autres sons : moins de 10 lancements.
    assert blocs["skips"]["sons"] == []


def test_liste_des_recaps(blocs):
    assert blocs["recaps"] == {
        "annees": ["2025"],
        "mois": ["2025-10", "2025-09", "2025-08", "2025-07", "2025-06", "2025-05", "2025-04", "2025-03"],
        "plateformes": ["deezer"],
    }


def test_recap_d_un_mois(blocs):
    mai = blocs["recap:2025-05"]
    assert mai["resume"] == {"secondes": 1180, "jours": 19, "secondes_par_jour": pytest.approx(1180 / 19),
                             "nb_artistes": 4, "nb_ecoutes": 5}
    assert [(l["nom"], l["secondes"], l["ecoutes"]) for l in mai["sons"]] == [
        ("Néons", 480, 2), ("Néons (Live)", 300, 1), ("Feu de camp - Remix", 200, 1), ("Marée", 200, 1),
    ]
    # Égalité parfaite (même temps, mêmes écoutes, même découverte) : ordre alphabétique de la clé.
    assert [(l["nom"], l["secondes"]) for l in mai["artistes"]] == [
        ("Lune Rousse", 980), ("DJ Opale", 200), ("Kalo", 200), ("Mira Sol", 200),
    ]
    assert [(l["nom"], l["secondes"]) for l in mai["albums"]] == [
        ("Ville Basse", 680), ("Live à la Cigale", 300), ("Feu de camp (Remixes)", 200),
    ]
    assert mai["course"]["pas"] == "jour"
    assert mai["course"]["periodes"][0] == "2025-05-01" and mai["course"]["periodes"][-1] == "2025-05-19"


def test_recap_de_l_annee_egale_la_vue_par_defaut(blocs):
    annee = blocs["recap:2025"]
    assert annee["resume"]["secondes"] == 8539 and annee["resume"]["jours"] == 213
    assert annee["resume"]["nb_artistes"] == 5 and annee["resume"]["nb_ecoutes"] == 47
    assert [l["nom"] for l in annee["artistes"]] == ["Lune Rousse", "Kalo", "Mira Sol", "Ciel, Mon Mari", "DJ Opale"]
    assert [l["secondes"] for l in annee["albums"]] == [2909, 2140, 1080, 620, 480, 465, 425, 420]


def test_course_par_semaine(blocs):
    course = blocs["course"]
    assert course["pas"] == "semaine"   # 213 jours : en semaines, du lundi au dimanche
    # 1re semaine : dès le premier jour écouté (samedi 29/03), puis du lundi au dimanche.
    assert course["periodes"][0] == "2025-03-29" and course["periodes"][1] == "2025-03-31"
    assert course["periodes"][-1] == "2025-10-27"
    assert len(course["periodes"]) == 32
    noms = [a["nom"] for a in course["artistes"]]
    assert noms == ["Lune Rousse", "Kalo", "Mira Sol", "Ciel, Mon Mari", "DJ Opale"]
    lune, kalo = course["artistes"][0]["cumul"], course["artistes"][1]["cumul"]
    assert lune[0] == 709 and lune[1] == 919 and lune[-1] == 4429
    assert kalo[0] == 45 and kalo[1] == 455 and kalo[-1] == 2565
    assert all(a <= b for a, b in zip(lune, lune[1:]))


# --- Petits historiques fabriqués pour les règles isolées ---------------------

def ecoute(date, titre, artiste, secondes, son_id=None, mix=False):
    return {
        "date_utc": pd.Timestamp(date, tz="UTC"), "titre": titre, "artiste": artiste, "album": "Album",
        "secondes": secondes, "valide": regles.est_valide(secondes), "son_id": son_id, "mix": mix,
        "plateforme": "spotify",
    }


def test_un_son_du_catalogue_regroupe_ses_titres_differents():
    """Même son du catalogue (même ISRC), deux titres que le nettoyage ne rapproche pas."""
    historique = pd.DataFrame([
        ecoute("2025-01-01 10:00", "Respire", "Groupe", 200, son_id=7),
        ecoute("2025-01-02 10:00", "Respire encore", "Groupe", 200, son_id=7),
        ecoute("2025-01-03 10:00", "Respire encore", "Groupe", 200, son_id=7),
        ecoute("2025-01-04 10:00", "Autre", "Groupe", 100, son_id=8),
    ])
    sons = vue_defaut.calculer(historique).sons
    assert list(sons["nom"]) == ["Respire encore", "Autre"]
    assert list(sons["secondes"]) == [600, 100]
    assert list(sons["element"]) == [7, 8]
    assert sons["cle"].iloc[0] == "respire encore|groupe"


def test_sans_identifiant_on_regroupe_par_titre_et_artiste():
    historique = pd.DataFrame([
        ecoute("2025-01-01 10:00", "Respire", "Groupe", 200),
        ecoute("2025-01-02 10:00", "Respire (Remastered)", "Groupe", 200),
    ])
    sons = vue_defaut.calculer(historique).sons
    assert list(sons["secondes"]) == [400] and pd.isna(sons["element"].iloc[0])


def test_mix_dans_l_evolution_mais_ni_dans_la_course_ni_dans_les_skips():
    historique = pd.DataFrame(
        [ecoute("2025-01-01 10:00", "Long mix", "Chaîne", 3600, mix=True)]
        + [ecoute(f"2025-01-02 1{i}:00", "Court", "Groupe", 5 if i < 3 else 100) for i in range(10)]
    )
    blocs = vue_defaut.calculer(historique, fuseau="UTC").blocs
    assert sum(l["secondes"] for l in blocs["evolution"]["lignes"]) == 3600 + 3 * 5 + 7 * 100
    assert [a["nom"] for a in blocs["course"]["artistes"]] == ["Groupe"]
    assert [(s["nom"], s["lancements"], s["skips"]) for s in blocs["skips"]["sons"]] == [("Court", 10, 3)]


def test_moins_de_10_lancements_pas_de_taux():
    historique = pd.DataFrame([ecoute(f"2025-01-02 1{i}:00", "Court", "Groupe", 3) for i in range(9)])
    assert vue_defaut.calculer(historique).blocs["skips"] == {"artistes": [], "sons": []}


@pytest.mark.parametrize("jours, pas", [(1, "jour"), (31, "jour"), (32, "semaine"), (366, "semaine"), (367, "mois")])
def test_pas_des_courbes(jours, pas):
    debut = pd.Timestamp("2024-01-01").date()
    assert graphiques.choisir_pas(debut, debut + pd.Timedelta(days=jours - 1)) == pas


# --- Course : top du moment (design_v2.md) -------------------------------------------

def test_un_artiste_sorti_du_top_reste_dans_la_course():
    """A domine le début puis s'arrête : il sort du top 2 quand B et C le dépassent."""
    historique = pd.DataFrame(
        [ecoute("2025-01-01 10:00", "a", "A", 1000)]
        + [ecoute(f"2025-01-{j:02d} 10:00", "b", "B", 300) for j in range(2, 10)]
        + [ecoute(f"2025-01-{j:02d} 11:00", "c", "C", 250) for j in range(2, 10)]
    )
    df = vue_defaut.preparer(historique, "UTC")
    bloc = graphiques.course(df, vue_defaut.classer_tout(df).artistes, nombre=2)
    assert [a["nom"] for a in bloc["artistes"]] == ["B", "C", "A"]   # A, sorti, garde sa courbe
    tops = dessins.top_du_moment(bloc["artistes"], 2)
    assert tops[0] == [2] and tops[3] == [2, 0] and tops[-1] == [0, 1]


def test_couleurs_de_la_course():
    palette = ["r", "b", "c", "j"]
    # Pas 0 : 0 et 1 ; pas 1 : 1 garde sa couleur, 2 remplace 0 ; pas 2 : 0 revient.
    couleurs = dessins.couleurs_course([[0, 1], [1, 2], [0, 1]], palette)
    assert couleurs[0] == {0: "r", 1: "b"}
    assert couleurs[1][1] == "b"            # garde sa couleur
    assert couleurs[1][2] == "c"            # jamais celle de l'artiste qu'il remplace (r), jamais servie d'abord
    assert couleurs[2][0] == "j"            # c est affichée au pas 1, r sort ; j jamais servie


def test_barres_annees_et_mois_meme_hauteur_moyenne():
    annees, mois = [3600 * 100, 3600 * 300], [3600 * 5, 3600 * 20, 3600 * 35]
    ea, em = dessins._echelles(annees, mois)
    moyenne = lambda serie, echelle: sum(v / echelle for v in serie) / len(serie)  # noqa: E731
    assert moyenne(annees, ea) == pytest.approx(moyenne(mois, em))
    assert max(v / ea for v in annees) <= 1 and max(v / em for v in mois) <= 1


def test_reperes_en_mots():
    semaines = ["2025-01-01", "2025-01-06", "2025-02-03", "2025-02-10", "2025-03-03"]
    xs = [10, 20, 30, 40, 50]
    assert [r["texte"] for r in dessins.reperes_dates(semaines, xs)] == ["janv.", "févr.", "mars"]
    mois = [f"{a}-{m:02d}" for a in (2023, 2024, 2025) for m in range(1, 13)]
    assert [r["texte"] for r in dessins.reperes_dates(mois, list(range(36)))] == ["2023", "2024", "2025"]
    jours = ["2025-05-01", "2025-05-10", "2025-05-19"]
    assert [r["texte"] for r in dessins.reperes_dates(jours, [0, 1, 2])] == ["1 mai", "10 mai", "19 mai"]


def test_un_son_court_compte_comme_un_son_classique():
    """Une intro de 8 s écoutée en entier 12 fois, et un vrai son skippé à des moments variés.
    Lot 5d : les écoutes de l'intro jusqu'au bout sont valides ; elle reste hors des plus skippés."""
    historique = pd.DataFrame(
        [ecoute(f"2025-01-{j:02d} 10:00", "Intro", "Groupe", 8 if j % 3 else 7) for j in range(1, 13)]
        + [ecoute(f"2025-01-{j:02d} 11:00", "Vrai son", "Groupe", s)
           for j, s in zip(range(1, 13), [3, 12, 200, 7, 210, 1, 205, 18, 200, 9, 190, 2])]
    )
    df = vue_defaut.preparer(historique, "UTC")
    assert graphiques.sons_courts(df) == {"intro|groupe"}
    vue = vue_defaut.calculer(historique, fuseau="UTC")
    # Vrai son : 7 écoutes de 10 s ou plus ; intro : 12 écoutes jusqu'au bout (7 ou 8 s).
    assert [(n, e) for n, e in zip(vue.sons["nom"], vue.sons["ecoutes"])] == [("Vrai son", 7), ("Intro", 12)]
    assert vue.resume.ecoutes == 19
    blocs = vue.blocs["skips"]
    assert [(s["nom"], s["lancements"], s["skips"]) for s in blocs["sons"]] == [("Vrai son", 12, 5)]
    # L'artiste ne compte que le vrai son : 12 lancements, 5 skips (3, 7, 1, 9 et 2 s ; sans l'intro).
    assert [(s["nom"], s["lancements"], s["skips"]) for s in blocs["artistes"]] == [("Groupe", 12, 5)]


def test_un_son_zappe_une_fois_n_est_pas_un_son_court():
    historique = pd.DataFrame([ecoute("2025-01-01 10:00", "Zappé", "Groupe", 7),
                               ecoute("2025-01-02 10:00", "Autre", "Groupe", 200)])
    vue = vue_defaut.calculer(historique, fuseau="UTC")
    assert list(vue.sons["nom"]) == ["Autre"] and vue.resume.ecoutes == 1


def test_legende_de_la_course_pas_a_pas(blocs):
    dessin = dessins.course(blocs["course"])
    etapes = dessin["donnees"]["etapes"]["3"]
    assert len(etapes) == len(blocs["course"]["periodes"])
    noms = dessin["donnees"]["noms"]
    # À la fin : le top 3 final, dans l'ordre, avec son temps cumulé.
    assert [noms[j] for j, _, _ in etapes[-1]] == ["Lune Rousse", "Kalo", "Mira Sol"]
    assert etapes[-1][0][2] == formats.duree(4429)   # Lune Rousse : 1 h 13
