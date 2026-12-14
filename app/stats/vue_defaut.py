"""Vue par défaut : tout l'historique, toutes plateformes (architecture_v2.md).

Reprend la logique de la V1 (dashboard/analytics/home.py), corrigée selon les
règles de la V2 (cadrage_v2.md) :
- le temps compte toutes les secondes, skips compris ;
- les écoutes, la date de découverte et la présence d'un artiste, d'un son ou
  d'un album dans les classements ne comptent que les écoutes valides (10 s ou plus, ou un
  son court écouté jusqu'au bout : lot 5d) ;
- un featuring compte en entier pour chaque artiste (la V1 ne les séparait pas) ;
- un son = son identifiant interne quand il est rattaché au catalogue (décidé le
  13/12/2026, lot 5a), sinon titre nettoyé + artiste principal (la V1 prenait l'ISRC) ;
- un album = titre de l'album + artiste principal ;
- minutes par jour = temps total ÷ jours calendaires de la première à la
  dernière écoute, inclus, dans le fuseau de l'utilisateur ;
- un mix YouTube (vidéo musicale de plus de 10 min) compte dans le temps total et
  dans les écoutes, mais dans aucun top (artistes, sons, albums) : il a son propre
  classement, par titre de la vidéo et chaîne (décidé le 10/12/2026).

Graphiques, skips et récaps (lot 5a) : app/stats/graphiques.py.
"""

from dataclasses import dataclass, field

import pandas as pd

from app.historique import regles

FUSEAU_DEFAUT = "Europe/Paris"
# youtube_seul : entendu seulement sur YouTube classique (nom tiré d'un titre de vidéo) ;
# la recherche du header le met en bas de ses suggestions (lot 5c, 14/12/2026).
COLONNES_CLASSEMENT = ["rang", "cle", "nom", "artistes", "secondes", "ecoutes", "decouverte_utc", "element",
                       "youtube_seul"]
_COLONNES_PAR_ARTISTE = ["artistes", "secondes", "valide", "date_utc", "locale", "plateforme"]
YOUTUBE = "youtube"
TRI_TEMPS, TRI_ECOUTES = "secondes", "ecoutes"


@dataclass(frozen=True)
class Resume:
    secondes: int              # temps total, skips compris
    jours: int                 # jours calendaires, première et dernière écoute incluses
    secondes_par_jour: float
    artistes: int              # artistes avec au moins une écoute valide
    sons: int
    ecoutes: int               # écoutes valides


@dataclass
class Classements:
    artistes: pd.DataFrame
    sons: pd.DataFrame
    albums: pd.DataFrame


@dataclass
class VueDefaut:
    resume: Resume | None      # None : aucune écoute
    artistes: pd.DataFrame
    sons: pd.DataFrame
    albums: pd.DataFrame
    mix: pd.DataFrame
    # Blocs des graphiques, des skips et des récaps (lot 5a), prêts à ranger en JSON.
    blocs: dict = field(default_factory=dict)
    # Écoutes préparées, pour les fiches des pages détail (lot 5c) ; None : aucune écoute.
    ecoutes: pd.DataFrame | None = None


def calculer(historique: pd.DataFrame, fuseau: str = FUSEAU_DEFAUT, exceptions=None) -> VueDefaut:
    """Résumé, classements complets et blocs. `exceptions` : noms d'artistes avec une virgule."""
    from app.stats import graphiques

    if historique.empty:
        vide = classement_vide()
        return VueDefaut(None, vide, vide.copy(), vide.copy(), vide.copy())

    df = preparer(historique, fuseau, exceptions)
    tous = classer_tout(df)
    mix = classer_mix(df)
    resume = resumer(df, tous)
    blocs = graphiques.calculer(df, tous)
    return VueDefaut(resume, tous.artistes, tous.sons, tous.albums, mix, blocs, df)


def classement_vide() -> pd.DataFrame:
    return pd.DataFrame(columns=COLONNES_CLASSEMENT)


def preparer(historique: pd.DataFrame, fuseau: str = FUSEAU_DEFAUT, exceptions=None) -> pd.DataFrame:
    """Colonnes utiles aux calculs, une ligne par écoute (dates aussi dans le fuseau de l'utilisateur)."""
    df = historique[["date_utc", "titre", "artiste", "album", "secondes"]].copy()
    # Historiques sans ces colonnes (tests anciens) : aucun mix, plateforme inconnue, son non rattaché.
    df["mix"] = historique["mix"].fillna(False).astype(bool) if "mix" in historique else False
    df["plateforme"] = historique["plateforme"].fillna("").astype(str) if "plateforme" in historique else ""
    df["son_id"] = (historique["son_id"].astype("Int64") if "son_id" in historique
                    else pd.Series(pd.NA, index=df.index, dtype="Int64"))
    for colonne in ("titre", "artiste", "album"):
        df[colonne] = df[colonne].fillna("").astype(str).str.strip()
    df["secondes"] = df["secondes"].astype("int64")
    df["locale"] = df["date_utc"].dt.tz_convert(fuseau)

    # Calculs faits une fois par valeur distincte : bien plus rapide sur 150 000 écoutes.
    separes = {champ: regles.separer_artistes(champ, exceptions) for champ in df["artiste"].unique()}
    titres = {titre: regles.nettoyer_titre(titre) for titre in df["titre"].unique()}
    normes = {}

    def norme(texte):
        if texte not in normes:
            normes[texte] = regles.normaliser(texte)
        return normes[texte]

    # Mémoire : une même clé n'est rangée qu'une fois, partagée par toutes ses écoutes
    # (sinon chaque écoute garde sa copie du texte : des dizaines de Mo sur un gros historique).
    partagees = {}

    def cle(a, b):
        paire = (a, b)
        if paire not in partagees:
            partagees[paire] = f"{norme(a)}|{norme(b)}"
        return partagees[paire]

    df["artistes"] = df["artiste"].map(separes)
    df["principal"] = df["artistes"].map(lambda noms: noms[0] if noms else "")
    df["titre_propre"] = df["titre"].map(titres)
    # .tolist() avant de parcourir : parcourir les colonnes valeur par valeur est lent
    # (texte rangé au format Arrow), 4 fois plus pour un historique de 140 000 écoutes (lot 5b).
    principaux = df["principal"].tolist()
    df["cle_son"] = [cle(t, p) for t, p in zip(df["titre_propre"].tolist(), principaux)]
    # Un son rattaché au catalogue se reconnaît à son identifiant interne : deux titres un
    # peu différents du même son (même ISRC) ne font qu'un (relecture du lot 2, 13/12/2026).
    ids = {}
    df["groupe_son"] = [ids.setdefault(i, f"#{i}") if not pd.isna(i) else c
                        for i, c in zip(df["son_id"].tolist(), df["cle_son"].tolist())]
    df["cle_album"] = [cle(a, p) for a, p in zip(df["album"].tolist(), principaux)]
    df["cle_mix"] = [cle(t, a) for t, a in zip(df["titre"].tolist(), df["artiste"].tolist())]
    df["valide"] = ecoutes_valides(df)
    return df


COURT_MIN = 5          # en dessous, une écoute qui revient est un skip au même moment, pas une fin de son
COURT_MARGE = 2        # écart toléré avec l'écoute la plus longue (arrondis des exports)
COURT_PART = 0.5       # part des écoutes arrivées « au bout »
COURT_REPETITIONS = 2  # écoutes arrivées « au bout », au moins (comme la durée de référence du catalogue)


def longueurs_sons_courts(df: pd.DataFrame) -> pd.Series:
    """Sons plus courts que le seuil de l'écoute valide (intros, interludes) et leur longueur.

    Reconnus à l'historique, comme la durée de référence du catalogue : leur écoute la plus
    longue fait moins que le seuil (et au moins 5 s), et au moins la moitié des écoutes
    s'arrêtent à 2 s près au même endroit, la fin du son (décidé le 13/12/2026). Au moins 2
    écoutes arrivées au même endroit (lot 5d) : un son zappé une seule fois après 7 s n'est
    pas un son de 7 s. Mix exclus."""
    tops = df[~df["mix"]] if "mix" in df else df
    if tops.empty:
        return pd.Series(dtype="int64")
    groupes = tops["groupe_son"]
    plus_longue = tops.groupby(groupes)["secondes"].max()
    arrivees = (tops["secondes"] >= groupes.map(plus_longue) - COURT_MARGE).groupby(groupes)
    return plus_longue[(plus_longue < regles.SEUIL_ECOUTE_VALIDE) & (plus_longue >= COURT_MIN)
                       & (arrivees.mean() >= COURT_PART) & (arrivees.sum() >= COURT_REPETITIONS)]


def ecoutes_valides(df: pd.DataFrame) -> pd.Series:
    """Écoute valide : au moins le seuil (10 s, décidé le 13/12/2026), ou un son court écouté
    jusqu'au bout (sons courts comptés comme des sons classiques, décidé le 13/12/2026, lot 5d).

    Recalculé à chaque préparation depuis les secondes, pas lu dans l'historique : un
    historique importé avec l'ancien seuil suit la nouvelle règle sans être réimporté."""
    valide = df["secondes"] >= regles.SEUIL_ECOUTE_VALIDE
    courts = longueurs_sons_courts(df)
    if courts.empty:
        return valide
    longueur = df["groupe_son"].map(courts)
    au_bout = longueur.notna() & (df["secondes"] >= longueur.fillna(0) - COURT_MARGE)
    if "mix" in df:
        au_bout &= ~df["mix"]
    return valide | au_bout


def par_artiste(tops: pd.DataFrame) -> pd.DataFrame:
    """Une ligne par écoute et par artiste crédité (un featuring compte en entier pour chacun).

    Seules les colonnes utiles aux classements, à la course et aux skips sont recopiées."""
    lignes = tops[[c for c in _COLONNES_PAR_ARTISTE if c in tops]].explode("artistes")   # plateforme : parfois absente
    lignes = lignes[lignes["artistes"].notna() & (lignes["artistes"] != "")]
    cles = {nom: regles.normaliser(nom) for nom in lignes["artistes"].unique()}
    return lignes.assign(cle_artiste=lignes["artistes"].map(cles))


def classer_tout(df: pd.DataFrame, tri: str = TRI_TEMPS) -> Classements:
    """Classements artistes, sons, albums d'un ensemble d'écoutes (mix exclus).

    `tri` : « secondes » (temps d'écoute, par défaut) ou « ecoutes » (filtre « Nombre
    d'écoutes », lot 5b : écoutes valides d'abord, puis temps d'écoute)."""
    tops = df[~df["mix"]]
    sons = _classer(tops, "groupe_son", "titre_propre", artistes=("artistes", list),
                    element="son_id", cle_affichee="cle_son", tri=tri)
    albums = _classer(tops[tops["album"] != ""], "cle_album", "album", artistes=("principal", _seul), tri=tri)
    artistes = _classer(par_artiste(tops), "cle_artiste", "artistes", artistes=None, tri=tri)
    return Classements(artistes, sons, albums)


def classer_mix(df: pd.DataFrame, tri: str = TRI_TEMPS) -> pd.DataFrame:
    """Classement des mix YouTube, par titre de la vidéo et chaîne."""
    return _classer(df[df["mix"]], "cle_mix", "titre", artistes=("artiste", _seul), tri=tri)


def resumer(df: pd.DataFrame, tous: Classements) -> Resume:
    locales = df["locale"]
    jours = (locales.max().date() - locales.min().date()).days + 1
    secondes = int(df["secondes"].sum())
    return Resume(
        secondes=secondes,
        jours=jours,
        secondes_par_jour=secondes / jours,
        artistes=len(tous.artistes),
        sons=len(tous.sons),
        ecoutes=int(df["valide"].sum()),
    )


def _plus_frequent(df: pd.DataFrame, cle: str, colonne: str) -> pd.Series:
    """Pour chaque groupe, la valeur la plus fréquente (à égalité : ordre alphabétique)."""
    valeurs = df[colonne]
    if len(valeurs) and isinstance(valeurs.iloc[0], list):
        valeurs = valeurs.map(tuple)   # une liste ne se compte pas
    comptes = pd.DataFrame({"cle": df[cle], "valeur": valeurs}).value_counts().reset_index(name="n")
    comptes = comptes.sort_values(["cle", "n", "valeur"], ascending=[True, False, True])
    return comptes.drop_duplicates("cle").set_index("cle")["valeur"]


def _seul(nom: str) -> list[str]:
    return [nom]


def _classer(df: pd.DataFrame, cle: str, nom: str, artistes, element: str | None = None,
             cle_affichee: str | None = None, tri: str = TRI_TEMPS) -> pd.DataFrame:
    """Classement complet.

    `artistes` : (colonne, fonction qui en tire la liste des noms), ou None (le nom lui-même).
    `element` : colonne de l'identifiant du catalogue, s'il est connu dans l'historique.
    `cle_affichee` : colonne gardée comme clé du résultat (la plus fréquente du groupe).
    `tri` : « secondes » ou « ecoutes » ; à égalité, l'autre, puis la découverte, puis la clé.
    """
    if df.empty:
        return classement_vide()
    groupes = df.groupby(cle, sort=False)
    resultat = pd.DataFrame({
        "secondes": groupes["secondes"].sum(),
        "ecoutes": groupes["valide"].sum(),
    })
    valides = df[df["valide"]]
    resultat["decouverte_utc"] = valides.groupby(cle)["date_utc"].min()
    # Sans écoute valide, pas de découverte : l'élément n'entre pas dans le classement.
    resultat = resultat[resultat["ecoutes"] > 0]
    if resultat.empty:   # un tableau vide prendrait l'index de la colonne ajoutée ensuite
        return classement_vide()

    resultat["nom"] = _plus_frequent(df, cle, nom)
    if artistes is None:
        resultat["artistes"] = resultat["nom"].map(_seul)
    else:
        colonne, en_liste = artistes
        resultat["artistes"] = _plus_frequent(df, cle, colonne).map(en_liste)
    resultat["element"] = groupes[element].first() if element else pd.NA
    if "plateforme" in df:
        resultat["youtube_seul"] = ~df["plateforme"].ne(YOUTUBE).groupby(df[cle], sort=False).any()
    else:
        resultat["youtube_seul"] = False
    affichee = _plus_frequent(df, cle, cle_affichee) if cle_affichee else None

    resultat = resultat.rename_axis("cle").reset_index()
    ordre = ["ecoutes", "secondes"] if tri == TRI_ECOUTES else ["secondes", "ecoutes"]
    resultat = resultat.sort_values(
        [*ordre, "decouverte_utc", "cle"], ascending=[False, False, True, True]
    ).reset_index(drop=True)
    if affichee is not None:
        resultat["cle"] = resultat["cle"].map(affichee)
    resultat["rang"] = range(1, len(resultat) + 1)
    resultat["secondes"] = resultat["secondes"].astype("int64")
    resultat["ecoutes"] = resultat["ecoutes"].astype("int64")
    resultat["element"] = resultat["element"].astype("Int64")
    resultat["youtube_seul"] = resultat["youtube_seul"].astype(bool)
    return resultat[COLONNES_CLASSEMENT]
