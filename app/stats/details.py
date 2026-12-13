"""Pages détail artiste, album et son (lot 5c) : une « fiche » par élément, prête à ranger en JSON.

Une fiche contient tout ce qu'affiche la page (wireframes_v2.md, design_v2.md) :
- rang dans la période (et, pour un son ou un album, rang parmi ceux de son artiste
  principal), temps et nombre d'écoutes ;
- découverte : première écoute valide, toujours sur tout l'historique (cadrage_v2.md) ;
- artiste : top titres et albums ; album : ses titres les plus écoutés ; son : ses artistes
  et son album ;
- courbe au fil du temps (pas en jours, semaines ou mois, comme la course) et temps
  d'écoute par plateforme (ajouté par Jules le 13/12/2026) ;
- recommandations « À la même période » (décidé le 13/12/2026) : ce qui pèse nettement plus
  les jours où l'élément a été écouté qu'en temps normal (même jour, avant comme après).
  Score = part ces jours-là × log(part ces jours-là ÷ part habituelle) : un son entendu un
  seul jour, ou un gros artiste présent tous les jours, ne ressort pas. Au moins 2 jours en
  commun. Exclus : l'élément lui-même, ses artistes, les sons et albums de ses artistes,
  les mix. Elles suivent la période choisie.

Les fiches du top de chaque catégorie sont précalculées à l'import (vue par défaut) ; les
autres, et toutes celles d'une vue filtrée, sont calculées à la demande (app/stats/filtres.py).
"""

from datetime import date

import numpy as np
import pandas as pd

from app.historique import regles
from app.stats import graphiques, vue_defaut

ARTISTE, ALBUM, SON = "artiste", "album", "son"
TYPES = (ARTISTE, ALBUM, SON)
SEUIL_PRECALCUL = 200   # fiches précalculées par catégorie (architecture_v2.md), à ajuster après mesure
TAILLE_COURTE = 10      # lignes gardées dans une fiche précalculée (page : 5, discographie : 10)
TAILLE_COMPLETE = 50    # « Tout voir » : les 50 premiers, comme le Top complet
RECOS = 10              # deux rangées de 5
JOURS_MIN = 2           # jours en commun pour recommander ; jours d'écoute pour en proposer


class Contexte:
    """Écoutes préparées d'une période, partagées par les fiches de plusieurs éléments.

    `tout` : toutes les écoutes préparées (vue_defaut.preparer), pour la découverte.
    `periode` : celles de la période et des plateformes choisies (préparées aussi).
    `classements` : ceux de la période (vue_defaut.classer_tout), recalculés s'ils manquent.
    `bornes` : premier et dernier jour de la courbe ; sinon, ceux des écoutes de la période.
    """

    def __init__(self, tout: pd.DataFrame, periode: pd.DataFrame, tri: str = vue_defaut.TRI_TEMPS,
                 classements: vue_defaut.Classements | None = None,
                 bornes: tuple[date | None, date | None] = (None, None)):
        self.tri = tri
        self.tout = tout
        self.df = periode[~periode["mix"]].reset_index(drop=True)
        self.classements = classements if classements is not None else vue_defaut.classer_tout(periode, tri)
        locales = periode["locale"].dt.tz_localize(None)
        debut, fin = bornes
        self.debut = pd.Timestamp(debut) if debut else locales.min().normalize()
        self.fin = pd.Timestamp(fin) if fin else locales.max().normalize()
        self._lignes_artistes = None
        self._decouvertes = None
        self._codes = None
        self._index = None

    # --- Outils partagés --------------------------------------------------------------

    @property
    def lignes_artistes(self) -> pd.DataFrame:
        """Une ligne par écoute et par artiste crédité (index = numéro de l'écoute dans self.df)."""
        if self._lignes_artistes is None:
            self._lignes_artistes = vue_defaut.par_artiste(self.df)
        return self._lignes_artistes

    def index(self) -> dict:
        """Lignes des classements par clé : artistes et albums par clé, sons par groupe."""
        if self._index is None:
            c = self.classements
            sons = c.sons.assign(groupe=[f"#{e}" if not pd.isna(e) else k for e, k in zip(c.sons["element"], c.sons["cle"])])
            artistes_sons = [frozenset(regles.normaliser(a) for a in noms) for noms in sons["artistes"]]
            self._index = {
                ARTISTE: {cle: i for i, cle in enumerate(c.artistes["cle"])},
                ALBUM: {cle: i for i, cle in enumerate(c.albums["cle"])},
                SON: {g: i for i, g in enumerate(sons["groupe"])},
                "sons": sons,
                "artistes_sons": artistes_sons,
                "principal_albums": [regles.normaliser(noms[0]) if noms else "" for noms in c.albums["artistes"]],
            }
        return self._index

    def ligne(self, type_: str, cle: str) -> dict | None:
        """Ligne du classement de la période (None : rien d'écouté sur la période)."""
        idx = self.index()
        position = idx[type_].get(cle)
        if position is None:
            return None
        table = idx["sons"] if type_ == SON else (self.classements.artistes if type_ == ARTISTE else self.classements.albums)
        return _element_de(table.iloc[position])

    # --- Fiche --------------------------------------------------------------------------

    def fiche(self, type_: str, cle: str, taille: int = TAILLE_COURTE) -> dict | None:
        """Fiche d'un élément. `cle` : clé de l'artiste ou de l'album, groupe du son (« #12 »).
        None : l'élément n'a aucune écoute valide sur la période."""
        principale = self.ligne(type_, cle)
        if principale is None:
            return None
        ecoutes = self._ecoutes_de(type_, cle)
        fiche = {
            "type": type_, "cle": principale["cle"], "nom": principale["nom"],
            "artistes": principale["artistes"], "element": principale["element"],
            "rang": principale["rang"], "secondes": principale["secondes"], "ecoutes": principale["ecoutes"],
            "decouverte": self._decouverte(type_, cle),
            "courbe": self._courbe(self.df[ecoutes]),
            "plateformes": graphiques.evolution(self.df[ecoutes]),
            "recos": self._recos(type_, cle, ecoutes),
        }
        if type_ == ARTISTE:
            fiche["sons"] = self._sons_de_artiste(regles.normaliser(principale["nom"]))[:taille]
            fiche["albums"] = self._albums_de_artiste(regles.normaliser(principale["nom"]))[:taille]
        elif type_ == ALBUM:
            fiche.update(self._fiche_album(principale, ecoutes, taille))
        else:
            fiche.update(self._fiche_son(principale, ecoutes))
        return fiche

    # --- Écoutes d'un élément -----------------------------------------------------------

    def _ecoutes_de(self, type_: str, cle: str) -> np.ndarray:
        """Masque des écoutes de l'élément dans self.df."""
        if type_ == SON:
            return (self.df["groupe_son"] == cle).to_numpy()
        if type_ == ALBUM:
            return (self.df["cle_album"] == cle).to_numpy()
        lignes = self.lignes_artistes
        masque = np.zeros(len(self.df), dtype=bool)
        masque[lignes.index[lignes["cle_artiste"] == cle].to_numpy()] = True
        return masque

    def _decouverte(self, type_: str, cle: str) -> dict | None:
        """Première écoute valide de tout l'historique : date (UTC) et son écouté."""
        if self._decouvertes is None:
            valides = self.tout[~self.tout["mix"] & self.tout["valide"]].sort_values("date_utc", kind="stable")
            par_artiste = vue_defaut.par_artiste(valides)
            self._decouvertes = {
                SON: valides.drop_duplicates("groupe_son").set_index("groupe_son"),
                ALBUM: valides.drop_duplicates("cle_album").set_index("cle_album"),
                ARTISTE: valides.loc[par_artiste.drop_duplicates("cle_artiste").index]
                .set_axis(par_artiste.drop_duplicates("cle_artiste")["cle_artiste"]),
            }
        table = self._decouvertes[type_]
        if cle not in table.index:
            return None
        e = table.loc[cle]
        return {
            "date_utc": e["date_utc"].isoformat(),
            "son": {"nom": e["titre_propre"], "cle": e["cle_son"],
                    "element": None if pd.isna(e["son_id"]) else int(e["son_id"])},
        }

    # --- Listes ---------------------------------------------------------------------------

    def _sons_de_artiste(self, cle_artiste: str) -> list[dict]:
        idx = self.index()
        rangs = [i for i, noms in enumerate(idx["artistes_sons"]) if cle_artiste in noms]
        return _renumeroter(idx["sons"].iloc[rangs])

    def _albums_de_artiste(self, cle_artiste: str) -> list[dict]:
        idx = self.index()
        rangs = [i for i, p in enumerate(idx["principal_albums"]) if p == cle_artiste]
        return _renumeroter(self.classements.albums.iloc[rangs])

    def _fiche_album(self, principale: dict, ecoutes: np.ndarray, taille: int) -> dict:
        principal = principale["artistes"][0] if principale["artistes"] else ""
        cle_principal = regles.normaliser(principal)
        albums = self._albums_de_artiste(cle_principal)
        sons = vue_defaut._classer(self.df[ecoutes], "groupe_son", "titre_propre", artistes=("artistes", list),
                                   element="son_id", cle_affichee="cle_son", tri=self.tri)
        return {
            "artiste": self._artiste(principal),
            "rang_artiste": _rang_parmi(albums, principale["cle"]),
            "sons": graphiques.lignes_classement(sons, taille),
        }

    def _fiche_son(self, principale: dict, ecoutes: np.ndarray) -> dict:
        noms = principale["artistes"]
        cle_principal = regles.normaliser(noms[0]) if noms else ""
        sons = self._sons_de_artiste(cle_principal)
        albums = self.df.loc[ecoutes & (self.df["album"] != "").to_numpy(), ["cle_album", "album"]]
        album = None
        if len(albums):
            cle_album = albums["cle_album"].value_counts().sort_index().idxmax()
            ligne = self.ligne(ALBUM, cle_album)
            album = ({"nom": ligne["nom"], "cle": ligne["cle"], "element": ligne["element"]} if ligne
                     else {"nom": albums.loc[albums["cle_album"] == cle_album, "album"].iloc[0],
                           "cle": cle_album, "element": None})
        return {
            "liste_artistes": [self._artiste(nom) for nom in noms],
            "rang_artiste": _rang_parmi(sons, principale["cle"]),
            "album": album,
        }

    def _artiste(self, nom: str) -> dict:
        ligne = self.ligne(ARTISTE, regles.normaliser(nom))
        if ligne is None:
            return {"nom": nom, "cle": regles.normaliser(nom), "element": None}
        return {"nom": ligne["nom"], "cle": ligne["cle"], "element": ligne["element"]}

    # --- Courbe -----------------------------------------------------------------------------

    def _courbe(self, ecoutes: pd.DataFrame) -> dict:
        """Temps et écoutes de l'élément, pas par pas, du premier au dernier jour de la période."""
        pas = graphiques.choisir_pas(self.debut.date(), self.fin.date())
        frequence = graphiques._FREQUENCES[pas]
        periodes = pd.period_range(self.debut.to_period(frequence), self.fin.to_period(frequence), freq=frequence)
        dates = ecoutes["locale"].dt.tz_localize(None).dt.to_period(frequence)
        groupes = ecoutes.groupby(dates.rename("periode"))
        secondes = groupes["secondes"].sum().reindex(periodes, fill_value=0)
        valides = groupes["valide"].sum().reindex(periodes, fill_value=0)
        return {
            "pas": pas,
            "periodes": [graphiques._etiquette(p, pas, self.debut) for p in periodes],
            "secondes": [int(v) for v in secondes],
            "ecoutes": [int(v) for v in valides],
        }

    # --- Recommandations ---------------------------------------------------------------

    def _preparer_codes(self) -> dict:
        """Tableaux numériques des écoutes : une fiche se calcule alors en quelques millisecondes."""
        if self._codes is None:
            df = self.df
            jours, _ = pd.factorize(df["locale"].dt.date)
            sons, noms_sons = pd.factorize(df["groupe_son"])
            albums, noms_albums = pd.factorize(df["cle_album"].where(df["album"] != ""))
            lignes = self.lignes_artistes
            artistes, noms_artistes = pd.factorize(lignes["cle_artiste"])
            ecoute = lignes.index.to_numpy()
            principal = df.groupby(albums)["principal"].first() if len(df) else pd.Series(dtype=object)
            cles_artistes = {cle: i for i, cle in enumerate(noms_artistes)}
            self._codes = {
                "jours": jours, "nb_jours": int(jours.max()) + 1 if len(jours) else 0,
                "secondes": df["secondes"].to_numpy(dtype=float), "valide": df["valide"].to_numpy(),
                SON: sons, ALBUM: albums, "artistes": artistes, "ecoute": ecoute,
                "noms": {SON: list(noms_sons), ALBUM: list(noms_albums), ARTISTE: list(noms_artistes)},
                "cles_artistes": cles_artistes,
                # artiste principal de chaque album (code d'artiste, -1 s'il n'est crédité nulle part)
                "principal_album": np.array([cles_artistes.get(regles.normaliser(principal.get(i, "")), -1)
                                             for i in range(len(noms_albums))], dtype=int),
            }
        return self._codes

    def _recos(self, type_: str, cle: str, ecoutes: np.ndarray) -> dict | None:
        """10 artistes et 10 sons (et 10 albums sur la page d'un album) liés au même jour.
        None : l'élément a été écouté moins de JOURS_MIN jours sur la période."""
        c = self._preparer_codes()
        jours_element = np.unique(c["jours"][ecoutes & c["valide"]])
        if len(jours_element) < JOURS_MIN:
            return None
        ces_jours = np.zeros(c["nb_jours"], dtype=bool)
        ces_jours[jours_element] = True
        autres = ~ecoutes
        dedans = ces_jours[c["jours"]] & autres

        # Artistes de l'élément : eux, leurs sons et leurs albums sont exclus.
        if type_ == ARTISTE:
            exclus = {c["cles_artistes"][cle]}
        elif type_ == ALBUM:
            exclus = {int(c["principal_album"][c["noms"][ALBUM].index(cle)])} - {-1}
        else:
            exclus = set(c["artistes"][np.isin(c["ecoute"], np.flatnonzero(ecoutes))].tolist())
        exclus_arr = np.fromiter(exclus, dtype=int) if exclus else np.array([], dtype=int)
        lignes_exclues = np.isin(c["artistes"], exclus_arr)
        sons_exclus = set(c[SON][c["ecoute"][lignes_exclues]].tolist())
        albums_exclus = set(np.flatnonzero(np.isin(c["principal_album"], exclus_arr)).tolist())

        total_dedans = c["secondes"][dedans].sum()
        total = c["secondes"][autres].sum()
        if total_dedans <= 0 or total <= 0:
            return {"artistes": [], "sons": [], "albums": [] if type_ == ALBUM else None}

        def classer(codes, ecoute_de_ligne, exclure, type_reco):
            valides = codes >= 0
            d = dedans[ecoute_de_ligne] & valides
            a = autres[ecoute_de_ligne] & valides
            n = len(c["noms"][type_reco])
            temps_dedans = np.bincount(codes[d], weights=c["secondes"][ecoute_de_ligne[d]], minlength=n)
            temps = np.bincount(codes[a], weights=c["secondes"][ecoute_de_ligne[a]], minlength=n)
            v = d & c["valide"][ecoute_de_ligne]
            paires = np.unique(c["jours"][ecoute_de_ligne[v]].astype(np.int64) * n + codes[v])
            jours_communs = np.bincount(paires % n, minlength=n)
            p, q = temps_dedans / total_dedans, temps / total
            gardes = (jours_communs >= JOURS_MIN) & (p > q) & (q > 0)
            gardes[list(exclure)] = False
            candidats = np.flatnonzero(gardes)
            scores = p[candidats] * np.log(p[candidats] / q[candidats])
            ordre = sorted(zip(-scores, [c["noms"][type_reco][i] for i in candidats]))
            resultat = []
            for _, nom in ordre:
                ligne = self.ligne(type_reco, nom)
                if ligne is not None:
                    resultat.append({k: ligne[k] for k in ("cle", "nom", "artistes", "element")})
                if len(resultat) == RECOS:
                    break
            return resultat

        tout = np.arange(len(self.df))
        return {
            "artistes": classer(c["artistes"], c["ecoute"], exclus, ARTISTE),
            "sons": classer(c[SON], tout, sons_exclus, SON),
            # Les écoutes de l'élément lui-même ne comptent jamais (`autres`) : il ne peut pas sortir.
            "albums": classer(c[ALBUM], tout, albums_exclus, ALBUM) if type_ == ALBUM else None,
        }


# --- Outils ------------------------------------------------------------------------------

def _element_de(ligne: pd.Series) -> dict:
    return {
        "rang": int(ligne["rang"]), "cle": ligne["cle"], "nom": ligne["nom"],
        "artistes": list(ligne["artistes"]), "secondes": int(ligne["secondes"]), "ecoutes": int(ligne["ecoutes"]),
        "element": None if pd.isna(ligne["element"]) else int(ligne["element"]),
    }


def _renumeroter(table: pd.DataFrame) -> list[dict]:
    lignes = [_element_de(l) for _, l in table.iterrows()]
    for rang, ligne in enumerate(lignes, start=1):
        ligne["rang"] = rang
    return lignes


def _rang_parmi(lignes: list[dict], cle: str) -> int | None:
    return next((l["rang"] for l in lignes if l["cle"] == cle), None)


def groupe_son(element: int) -> str:
    """Groupe d'un son du catalogue dans les écoutes préparées."""
    return f"#{element}"


def completer(fiche: dict, ids: dict[str, dict]) -> dict:
    """Identifiant du catalogue des artistes et albums de la fiche (pour leurs pages et images).
    `ids` : {« artiste » | « album » | « son » : {clé : identifiant}}."""
    def poser(element, categorie):
        if element is not None and element.get("element") is None:
            element["element"] = ids.get(categorie, {}).get(element["cle"])

    for categorie, liste in ((ARTISTE, "artistes"), (SON, "sons"), (ALBUM, "albums")):
        for element in (fiche.get("recos") or {}).get(liste) or []:
            poser(element, categorie)
    for element in fiche.get("sons") or []:
        poser(element, SON)
    for element in fiche.get("albums") or []:
        poser(element, ALBUM)
    for element in fiche.get("liste_artistes") or []:
        poser(element, ARTISTE)
    poser(fiche.get("artiste"), ARTISTE)
    poser(fiche.get("album"), ALBUM)
    if fiche.get("decouverte"):
        poser(fiche["decouverte"]["son"], SON)
    return fiche


def cles_a_chercher(fiche: dict) -> dict[str, set]:
    """Clés des éléments de la fiche dont l'identifiant du catalogue manque."""
    cles = {ARTISTE: set(), ALBUM: set(), SON: set()}

    def noter(element, categorie):
        if element is not None and element.get("element") is None:
            cles[categorie].add(element["cle"])

    for categorie, liste in ((ARTISTE, "artistes"), (SON, "sons"), (ALBUM, "albums")):
        for element in (fiche.get("recos") or {}).get(liste) or []:
            noter(element, categorie)
    for element in fiche.get("sons") or []:
        noter(element, SON)
    for element in fiche.get("albums") or []:
        noter(element, ALBUM)
    for element in fiche.get("liste_artistes") or []:
        noter(element, ARTISTE)
    noter(fiche.get("artiste"), ARTISTE)
    noter(fiche.get("album"), ALBUM)
    if fiche.get("decouverte"):
        noter(fiche["decouverte"]["son"], SON)
    return cles
