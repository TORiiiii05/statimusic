"""Vue par défaut : tout l'historique, toutes plateformes (architecture_v2.md).

Reprend la logique de la V1 (dashboard/analytics/home.py), corrigée selon les
règles de la V2 (cadrage_v2.md) :
- le temps compte toutes les secondes, skips compris ;
- les écoutes, la date de découverte et la présence d'un artiste, d'un son ou
  d'un album dans les classements ne comptent que les écoutes valides (30 s ou plus) ;
- un featuring compte en entier pour chaque artiste (la V1 ne les séparait pas) ;
- un son = titre nettoyé + artiste principal (la V1 prenait l'ISRC) ;
- un album = titre de l'album + artiste principal ;
- minutes par jour = temps total ÷ jours calendaires de la première à la
  dernière écoute, inclus, dans le fuseau de l'utilisateur ;
- un mix YouTube (vidéo musicale de plus de 10 min) compte dans le temps total et
  dans les écoutes, mais dans aucun top (artistes, sons, albums) : il a son propre
  classement, par titre de la vidéo et chaîne (décidé le 10/12/2026).
"""

from dataclasses import dataclass

import pandas as pd

from app.historique import regles

FUSEAU_DEFAUT = "Europe/Paris"
COLONNES_CLASSEMENT = ["rang", "cle", "nom", "artistes", "secondes", "ecoutes", "decouverte_utc"]


@dataclass(frozen=True)
class Resume:
    secondes: int              # temps total, skips compris
    jours: int                 # jours calendaires, première et dernière écoute incluses
    secondes_par_jour: float
    artistes: int              # artistes avec au moins une écoute valide
    sons: int
    ecoutes: int               # écoutes valides


@dataclass
class VueDefaut:
    resume: Resume | None      # None : aucune écoute
    artistes: pd.DataFrame
    sons: pd.DataFrame
    albums: pd.DataFrame
    mix: pd.DataFrame


def calculer(historique: pd.DataFrame, fuseau: str = FUSEAU_DEFAUT, exceptions=None) -> VueDefaut:
    """Résumé et classements complets. `exceptions` : noms d'artistes avec une virgule."""
    if historique.empty:
        vide = pd.DataFrame(columns=COLONNES_CLASSEMENT)
        return VueDefaut(None, vide, vide.copy(), vide.copy(), vide.copy())

    df = _preparer(historique, exceptions)
    tops = df[~df["mix"]]
    separer = lambda champ: regles.separer_artistes(champ, exceptions)  # noqa: E731
    sons = _classer(tops, "cle_son", "titre_propre", artistes=("artiste", separer))
    albums = _classer(tops[tops["album"] != ""], "cle_album", "album", artistes=("principal", _seul))

    par_artiste = tops.explode("artistes")
    par_artiste = par_artiste[par_artiste["artistes"].notna()]
    par_artiste = par_artiste.assign(cle_artiste=par_artiste["artistes"].map(regles.normaliser))
    artistes = _classer(par_artiste, "cle_artiste", "artistes", artistes=None)
    mix = _classer(df[df["mix"]], "cle_mix", "titre", artistes=("artiste", _seul))

    return VueDefaut(_resumer(df, fuseau, artistes, sons), artistes, sons, albums, mix)


def _preparer(historique: pd.DataFrame, exceptions) -> pd.DataFrame:
    df = historique[["date_utc", "titre", "artiste", "album", "secondes", "valide"]].copy()
    # Historiques sans la colonne (tests anciens) : aucun mix.
    df["mix"] = historique["mix"].fillna(False).astype(bool) if "mix" in historique else False
    for colonne in ("titre", "artiste", "album"):
        df[colonne] = df[colonne].fillna("").astype(str).str.strip()
    df["secondes"] = df["secondes"].astype("int64")
    df["valide"] = df["valide"].astype(bool)

    # Calculs faits une fois par valeur distincte : bien plus rapide sur 150 000 écoutes.
    separes = {champ: regles.separer_artistes(champ, exceptions) for champ in df["artiste"].unique()}
    titres = {titre: regles.nettoyer_titre(titre) for titre in df["titre"].unique()}
    normes = {}

    def norme(texte):
        if texte not in normes:
            normes[texte] = regles.normaliser(texte)
        return normes[texte]

    df["artistes"] = df["artiste"].map(separes)
    df["principal"] = df["artistes"].map(lambda noms: noms[0] if noms else "")
    df["titre_propre"] = df["titre"].map(titres)
    df["cle_son"] = [f"{norme(t)}|{norme(p)}" for t, p in zip(df["titre_propre"], df["principal"])]
    df["cle_album"] = [f"{norme(a)}|{norme(p)}" for a, p in zip(df["album"], df["principal"])]
    df["cle_mix"] = [f"{norme(t)}|{norme(a)}" for t, a in zip(df["titre"], df["artiste"])]
    return df


def _plus_frequent(df: pd.DataFrame, cle: str, colonne: str) -> pd.Series:
    """Pour chaque groupe, la valeur la plus fréquente (à égalité : ordre alphabétique)."""
    comptes = pd.DataFrame({"cle": df[cle], "valeur": df[colonne]}).value_counts().reset_index(name="n")
    comptes = comptes.sort_values(["cle", "n", "valeur"], ascending=[True, False, True])
    return comptes.drop_duplicates("cle").set_index("cle")["valeur"]


def _seul(nom: str) -> list[str]:
    return [nom]


def _classer(df: pd.DataFrame, cle: str, nom: str, artistes) -> pd.DataFrame:
    """Classement complet. `artistes` : (colonne, fonction qui en tire la liste des noms)."""
    if df.empty:
        return pd.DataFrame(columns=COLONNES_CLASSEMENT)
    groupes = df.groupby(cle, sort=False)
    resultat = pd.DataFrame({
        "secondes": groupes["secondes"].sum(),
        "ecoutes": groupes["valide"].sum(),
    })
    valides = df[df["valide"]]
    resultat["decouverte_utc"] = valides.groupby(cle)["date_utc"].min()
    # Sans écoute valide, pas de découverte : l'élément n'entre pas dans le classement.
    resultat = resultat[resultat["ecoutes"] > 0]

    resultat["nom"] = _plus_frequent(df, cle, nom)
    if artistes is None:
        resultat["artistes"] = resultat["nom"].map(_seul)
    else:
        colonne, en_liste = artistes
        resultat["artistes"] = _plus_frequent(df, cle, colonne).map(en_liste)

    resultat = resultat.rename_axis("cle").reset_index()
    resultat = resultat.sort_values(
        ["secondes", "ecoutes", "decouverte_utc", "cle"], ascending=[False, False, True, True]
    ).reset_index(drop=True)
    resultat["rang"] = range(1, len(resultat) + 1)
    resultat["secondes"] = resultat["secondes"].astype("int64")
    resultat["ecoutes"] = resultat["ecoutes"].astype("int64")
    return resultat[COLONNES_CLASSEMENT]


def _resumer(df: pd.DataFrame, fuseau: str, artistes: pd.DataFrame, sons: pd.DataFrame) -> Resume:
    locales = df["date_utc"].dt.tz_convert(fuseau)
    jours = (locales.max().date() - locales.min().date()).days + 1
    secondes = int(df["secondes"].sum())
    return Resume(
        secondes=secondes,
        jours=jours,
        secondes_par_jour=secondes / jours,
        artistes=len(artistes),
        sons=len(sons),
        ecoutes=int(df["valide"].sum()),
    )
