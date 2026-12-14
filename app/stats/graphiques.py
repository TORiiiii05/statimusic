"""Graphiques, skips et récaps de la vue par défaut (lot 5a), précalculés à l'import.

Chaque bloc est un dictionnaire prêt à ranger en JSON dans la table `resultats` :
- « evolution » : temps et écoutes par mois et par plateforme (barres Années / Mois,
  répartition par plateforme). Mix compris : ils comptent dans le temps total.
- « horloge » : temps et écoutes par heure de la journée, dans le fuseau de l'utilisateur.
- « course » : cumul du temps des 7 premiers artistes, période par période.
- « skips » : artistes et sons lancés au moins 10 fois et skippés au moins une fois.
- « recap:2025 », « recap:2025-03 » : récap d'une année ou d'un mois (3 chiffres,
  top 50 artistes, sons, albums, course de la période).
- « recaps » : liste des années et des mois qui ont un récap, plateformes de l'historique.

Règles (cadrage_v2.md) : skip = écoute de moins de 10 s (lot 5d) ; taux de skip affiché seulement
pour un titre lancé au moins 10 fois ; mix exclus des tops et des skips ; un featuring
compte pour chaque artiste. Pas des courbes : en jours jusqu'à un mois, en semaines
jusqu'à un an, en mois au-delà (cadrage_v2.md, « Courbes »).
"""

import numpy as np
import pandas as pd

from app.historique import regles
from app.stats import vue_defaut

TOP_RECAP = 50
TOP_SKIPS = 50
TOP_COURSE = 7
LANCEMENTS_MIN = 10

_FREQUENCES = {"jour": "D", "semaine": "W-SUN", "mois": "M"}   # semaine : du lundi au dimanche


def calculer(df: pd.DataFrame, tous: vue_defaut.Classements) -> dict[str, dict]:
    """Tous les blocs, à partir des écoutes préparées (vue_defaut.preparer) et de leurs classements."""
    blocs = {
        "evolution": evolution(df),
        "horloge": horloge(df),
        "course": course(df, tous.artistes),
        "skips": skips(df),
    }
    blocs.update(recaps(df))
    return blocs


# --- Évolution et horloge --------------------------------------------------------

def evolution(df: pd.DataFrame) -> dict:
    annees, mois = df["locale"].dt.year, df["locale"].dt.month
    groupes = df.groupby([annees.rename("annee"), mois.rename("mois"), "plateforme"])
    table = pd.DataFrame({"secondes": groupes["secondes"].sum(), "ecoutes": groupes["valide"].sum()}).reset_index()
    return {"lignes": [
        {"mois": f"{a:04d}-{m:02d}", "plateforme": p, "secondes": int(s), "ecoutes": int(e)}
        for a, m, p, s, e in table[["annee", "mois", "plateforme", "secondes", "ecoutes"]].itertuples(index=False)
    ]}


def horloge(df: pd.DataFrame) -> dict:
    heures = df["locale"].dt.hour.rename("heure")
    groupes = df.groupby(heures)
    secondes = groupes["secondes"].sum().reindex(range(24), fill_value=0)
    ecoutes = groupes["valide"].sum().reindex(range(24), fill_value=0)
    return {"heures": [
        {"heure": h, "secondes": int(secondes[h]), "ecoutes": int(ecoutes[h])} for h in range(24)
    ]}


# --- Course des artistes --------------------------------------------------------

def choisir_pas(debut, fin) -> str:
    """Pas de la courbe selon la durée couverte (dates de début et de fin, incluses)."""
    jours = (fin - debut).days + 1
    if jours <= 31:
        return "jour"
    if jours <= 366:
        return "semaine"
    return "mois"


def _etiquette(periode: pd.Period, pas: str, debut: pd.Timestamp) -> str:
    """Date du début de la période (jour, lundi de la semaine, ou mois). La première semaine
    commence au premier jour écouté : le récap de 2025 ne commence pas le 30 décembre 2024."""
    if pas == "mois":
        return f"{periode.year:04d}-{periode.month:02d}"
    return max(periode.start_time, debut.normalize()).strftime("%Y-%m-%d")


def course(df: pd.DataFrame, artistes: pd.DataFrame, nombre: int = TOP_COURSE, valeur: str = "secondes") -> dict:
    """Cumul du temps d'écoute, pas à pas, de chaque artiste qui a été dans le top `nombre`
    à un moment de la période (design_v2.md : le top du moment, pas le top final).

    Les artistes sont rangés selon leur place à la fin. La page choisit ensuite, à chaque
    pas, les 3, 5 ou 7 premiers (app/stats/dessins.py).
    `valeur` : « secondes » (temps d'écoute) ou « valide » (nombre d'écoutes, filtre du lot 5b).
    """
    naives = df["locale"].dt.tz_localize(None)
    debut, fin = naives.min(), naives.max()
    pas = choisir_pas(debut.date(), fin.date())
    frequence = _FREQUENCES[pas]
    periodes = pd.period_range(debut.to_period(frequence), fin.to_period(frequence), freq=frequence)
    resultat = {"pas": pas, "periodes": [_etiquette(p, pas, debut) for p in periodes], "artistes": []}

    lignes = vue_defaut.par_artiste(df[~df["mix"]])
    if lignes.empty:
        return resultat
    lignes_periodes = lignes["locale"].dt.tz_localize(None).dt.to_period(frequence)
    table = (lignes.groupby([lignes["cle_artiste"], lignes_periodes.rename("periode")])[valeur].sum()
             .unstack(fill_value=0).reindex(columns=periodes, fill_value=0).cumsum(axis=1))
    table = table.sort_index()   # à égalité de temps : ordre alphabétique de la clé

    valeurs = table.to_numpy()
    candidats = set()
    for i in range(valeurs.shape[1]):
        colonne = valeurs[:, i]
        premiers = np.argsort(-colonne, kind="stable")[:nombre]   # stable : à égalité, ordre de la clé
        candidats.update(table.index[j] for j in premiers if colonne[j] > 0)
    finale = table.iloc[:, -1]
    ordre = sorted(candidats, key=lambda c: (-finale[c], c))

    noms = dict(zip(artistes["cle"], artistes["nom"]))
    manquants = [c for c in ordre if c not in noms]
    if manquants:   # artiste sans écoute valide (que des skips) : son nom le plus fréquent
        gardees = lignes[lignes["cle_artiste"].isin(manquants)]
        noms.update(vue_defaut._plus_frequent(gardees, "cle_artiste", "artistes").to_dict())
    for cle in ordre:
        resultat["artistes"].append({
            "cle": cle, "nom": noms[cle], "element": None, "cumul": [int(v) for v in table.loc[cle]],
        })
    return resultat


# --- Skips ----------------------------------------------------------------------

def _plus_skippes(lignes: pd.DataFrame, cle: str, nom: str, artistes: str | None,
                  element: str | None = None, cle_affichee: str | None = None) -> list[dict]:
    if lignes.empty:
        return []
    groupes = lignes.groupby(cle, sort=False)
    table = pd.DataFrame({"lancements": groupes.size(), "skips": (~lignes["valide"]).groupby(lignes[cle]).sum()})
    table = table[(table["lancements"] >= LANCEMENTS_MIN) & (table["skips"] > 0)]
    if table.empty:
        return []
    gardees = lignes[lignes[cle].isin(table.index)]
    table["nom"] = vue_defaut._plus_frequent(gardees, cle, nom)
    table["artistes"] = (vue_defaut._plus_frequent(gardees, cle, artistes).map(list) if artistes
                         else table["nom"].map(lambda n: [n]))
    table["element"] = gardees.groupby(cle)[element].first() if element else None
    table["affichee"] = vue_defaut._plus_frequent(gardees, cle, cle_affichee) if cle_affichee else table.index
    table["taux"] = table["skips"] / table["lancements"]
    table = table.rename_axis("groupe").reset_index()
    table = table.sort_values(["taux", "lancements", "groupe"], ascending=[False, False, True]).head(TOP_SKIPS)
    return [
        {"rang": rang, "cle": t.affichee, "nom": t.nom, "artistes": list(t.artistes),
         "element": None if pd.isna(t.element) else int(t.element),
         "lancements": int(t.lancements), "skips": int(t.skips), "taux": float(t.taux)}
        for rang, t in enumerate(table.itertuples(index=False), start=1)
    ]


def sons_courts(df: pd.DataFrame) -> set:
    """Sons plus courts que le seuil (intros, interludes) : vue_defaut.longueurs_sons_courts.
    Leurs écoutes jusqu'au bout sont valides ; ils restent hors des plus skippés."""
    return set(vue_defaut.longueurs_sons_courts(df).index)


def skips(df: pd.DataFrame) -> dict:
    """Plus skippés. Les sons courts n'y comptent pas, ni pour eux ni pour leurs artistes."""
    tops = df[~df["mix"]]
    tops = tops[~tops["groupe_son"].isin(sons_courts(tops))]
    return {
        "artistes": _plus_skippes(vue_defaut.par_artiste(tops), "cle_artiste", "artistes", None),
        "sons": _plus_skippes(tops, "groupe_son", "titre_propre", "artistes",
                              element="son_id", cle_affichee="cle_son"),
    }


# --- Récaps ---------------------------------------------------------------------

def lignes_classement(classement: pd.DataFrame, nombre: int) -> list[dict]:
    return [
        {"rang": int(l.rang), "cle": l.cle, "nom": l.nom, "artistes": list(l.artistes),
         "secondes": int(l.secondes), "ecoutes": int(l.ecoutes),
         "element": None if pd.isna(l.element) else int(l.element)}
        for l in classement.head(nombre).itertuples(index=False)
    ]


def recap(df: pd.DataFrame, tri: str = vue_defaut.TRI_TEMPS) -> dict:
    """Récap d'une période : 3 chiffres, top 50 de chaque catégorie, course.

    `tri` : « ecoutes » quand l'unité choisie est le nombre d'écoutes (récaps filtrés, lot 5d)."""
    tous = vue_defaut.classer_tout(df, tri)
    r = vue_defaut.resumer(df, tous)
    return {
        "resume": {"secondes": r.secondes, "jours": r.jours, "secondes_par_jour": r.secondes_par_jour,
                   "nb_artistes": r.artistes, "nb_ecoutes": r.ecoutes},
        "artistes": lignes_classement(tous.artistes, TOP_RECAP),
        "sons": lignes_classement(tous.sons, TOP_RECAP),
        "albums": lignes_classement(tous.albums, TOP_RECAP),
        "course": course(df, tous.artistes, valeur="valide" if tri == vue_defaut.TRI_ECOUTES else "secondes"),
    }


def periode_du_recap(df: pd.DataFrame, cle: str) -> pd.DataFrame:
    """Écoutes d'une année (« 2025 ») ou d'un mois (« 2025-03 »), dans le fuseau de l'utilisateur."""
    annee, _, mois = cle.partition("-")
    garde = df["locale"].dt.year == int(annee)
    if mois:
        garde &= df["locale"].dt.month == int(mois)
    return df[garde]


def liste_recaps(df: pd.DataFrame, plateformes: list[str] | None = None) -> dict:
    """Années et mois écoutés (les plus récents d'abord) et plateformes, pour la section Récap.
    `plateformes` : celles choisies dans les filtres ; par défaut, celles de l'historique."""
    annees = df["locale"].dt.year
    mois = annees * 100 + df["locale"].dt.month
    return {
        "annees": sorted((f"{a:04d}" for a in annees.unique()), reverse=True),
        "mois": sorted((f"{c // 100:04d}-{c % 100:02d}" for c in mois.unique()), reverse=True),
        "plateformes": plateformes if plateformes is not None else sorted(p for p in df["plateforme"].unique() if p),
    }


def recaps(df: pd.DataFrame) -> dict[str, dict]:
    """Un bloc par année et par mois écoutés, et la liste de ces périodes (les plus récentes d'abord)."""
    blocs = {}
    annees = df["locale"].dt.year
    mois = annees * 100 + df["locale"].dt.month
    for annee, partie in df.groupby(annees, sort=False):
        blocs[f"recap:{annee:04d}"] = recap(partie)
    for code, partie in df.groupby(mois, sort=False):
        blocs[f"recap:{code // 100:04d}-{code % 100:02d}"] = recap(partie)
    blocs["recaps"] = liste_recaps(df)
    return blocs
