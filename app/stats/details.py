"""Pages détail artiste, album et son (lot 5c) : une « fiche » par élément, prête à ranger en JSON.

Une fiche contient tout ce qu'affiche la page (wireframes_v2.md, design_v2.md) :
- rang dans la période (et, pour un son ou un album, rang parmi ceux de son artiste
  principal), temps et nombre d'écoutes ;
- découverte : première écoute valide, toujours sur tout l'historique (cadrage_v2.md) ;
- artiste : top titres et albums ; album : ses titres les plus écoutés ; son : ses artistes
  et son album ;
- temps d'écoute par plateforme (ajouté par Jules le 13/12/2026), pas à pas (jours, semaines
  ou mois, comme la course) ; la courbe « … au fil du temps » a été retirée le 14/12/2026 ;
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
    `bornes` : premier et dernier jour du graphique ; sinon, ceux des écoutes de la période.
    """

    def __init__(self, tout: pd.DataFrame, periode: pd.DataFrame, tri: str = vue_defaut.TRI_TEMPS,
                 classements: vue_defaut.Classements | None = None,
                 bornes: tuple[date | None, date | None] = (None, None)):
        self.tri = tri
        self.tout = tout
        # Sans mix ni trou dans la numérotation, aucune copie : 195 000 écoutes pèsent lourd (512 Mo).
        if periode["mix"].any() or not isinstance(periode.index, pd.RangeIndex) or periode.index.start != 0:
            self.df = periode[~periode["mix"]].reset_index(drop=True)
        else:
            self.df = periode
        # Colonnes du graphique par plateforme : filtrer peu de colonnes est bien plus rapide.
        self.petit = self.df[["locale", "secondes", "valide", "plateforme"]]
        self.classements = classements if classements is not None else vue_defaut.classer_tout(periode, tri)
        locales = periode["locale"].dt.tz_localize(None)
        debut, fin = bornes
        self.debut = pd.Timestamp(debut) if debut else locales.min().normalize()
        self.fin = pd.Timestamp(fin) if fin else locales.max().normalize()
        self._decouvertes = None
        self._codes = None
        self._index = None

    # --- Outils partagés --------------------------------------------------------------

    def index(self) -> dict:
        """Lignes des classements, et leur position par clé (artistes et albums) ou par groupe (sons).
        Pour chaque artiste : positions de ses sons et de ses albums dans les classements."""
        if self._index is None:
            c = self.classements
            groupes = [f"#{e}" if not pd.isna(e) else k for e, k in zip(c.sons["element"], c.sons["cle"])]
            sons_de, albums_de = {}, {}
            for position, noms in enumerate(c.sons["artistes"]):
                for cle in {regles.normaliser(a) for a in noms}:
                    sons_de.setdefault(cle, []).append(position)
            for position, noms in enumerate(c.albums["artistes"]):
                if noms:
                    albums_de.setdefault(regles.normaliser(noms[0]), []).append(position)
            self._index = {
                ARTISTE: {cle: i for i, cle in enumerate(c.artistes["cle"])},
                ALBUM: {cle: i for i, cle in enumerate(c.albums["cle"])},
                SON: {g: i for i, g in enumerate(groupes)},
                "tables": {ARTISTE: _lignes(c.artistes), ALBUM: _lignes(c.albums), SON: _lignes(c.sons)},
                "sons_de": sons_de, "albums_de": albums_de,
            }
        return self._index

    def ligne(self, type_: str, cle: str) -> dict | None:
        """Ligne du classement de la période (None : rien d'écouté sur la période)."""
        idx = self.index()
        position = idx[type_].get(cle)
        return None if position is None else dict(idx["tables"][type_][position])

    # --- Fiche --------------------------------------------------------------------------

    def fiche(self, type_: str, cle: str, taille: int = TAILLE_COURTE) -> dict | None:
        """Fiche d'un élément. `cle` : clé de l'artiste ou de l'album, groupe du son (« #12 »).
        None : l'élément n'a aucune écoute valide sur la période."""
        principale = self.ligne(type_, cle)
        if principale is None:
            return None
        ecoutes = self._ecoutes_de(type_, cle)
        les_siennes = self.petit[ecoutes]
        fiche = {
            "type": type_, "cle": principale["cle"], "nom": principale["nom"],
            "artistes": principale["artistes"], "element": principale["element"],
            "rang": principale["rang"], "secondes": principale["secondes"], "ecoutes": principale["ecoutes"],
            "decouverte": self._decouverte(type_, cle),
            "plateformes": self._plateformes(les_siennes),
            "recos": self._recos(type_, cle, ecoutes),
        }
        if type_ == ARTISTE:
            nom = regles.normaliser(principale["nom"])
            fiche["sons"] = self._liste(SON, self.index()["sons_de"].get(nom, []), taille)
            albums = self.index()["albums_de"].get(nom, [])
            fiche["albums"] = self._liste(ALBUM, albums, taille)
            # Discographie : sans les singles (décidé par Jules le 14/12/2026).
            fiche["discographie"] = self._liste(ALBUM, [p for p in albums if not self._single(p)], taille)
        elif type_ == ALBUM:
            fiche.update(self._fiche_album(principale, ecoutes, taille))
        else:
            fiche.update(self._fiche_son(principale, cle, ecoutes))
        return fiche

    # --- Écoutes d'un élément -----------------------------------------------------------

    def _ecoutes_de(self, type_: str, cle: str) -> np.ndarray:
        """Masque des écoutes de l'élément dans self.df (comparaison de nombres, pas de textes)."""
        c = self._preparer_codes()
        code = c["codes"][type_].get(cle, -2)
        if type_ != ARTISTE:
            return c[type_] == code
        masque = np.zeros(len(self.df), dtype=bool)
        masque[c["ecoute"][c["artistes"] == code]] = True
        return masque

    def _decouverte(self, type_: str, cle: str) -> dict | None:
        """Première écoute valide de tout l'historique : date (UTC) et son écouté."""
        if self._decouvertes is None:
            colonnes = ["date_utc", "titre_propre", "cle_son", "son_id", "groupe_son", "cle_album", "artistes"]
            valides = (self.tout.loc[~self.tout["mix"] & self.tout["valide"], colonnes]
                       .sort_values("date_utc", kind="stable"))
            premiers = vue_defaut.par_artiste(valides.assign(secondes=0, valide=True, locale=valides["date_utc"]))
            premiers = premiers.drop_duplicates("cle_artiste")
            garder = colonnes[:4]
            self._decouvertes = {
                SON: valides.drop_duplicates("groupe_son").set_index("groupe_son")[garder],
                ALBUM: valides.drop_duplicates("cle_album").set_index("cle_album")[garder],
                ARTISTE: valides.loc[premiers.index, garder].set_axis(premiers["cle_artiste"]),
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

    def _liste(self, type_: str, positions: list[int], taille: int) -> list[dict]:
        """Premières lignes d'une partie du classement, renumérotées à partir de 1."""
        table = self.index()["tables"][type_]
        return [dict(table[p], rang=rang) for rang, p in enumerate(positions[:taille], start=1)]

    def _rang_parmi(self, type_: str, positions: list[int], cle: str) -> int | None:
        position = self.index()[type_].get(cle)
        return positions.index(position) + 1 if position in positions else None

    def _fiche_album(self, principale: dict, ecoutes: np.ndarray, taille: int) -> dict:
        principal = principale["artistes"][0] if principale["artistes"] else ""
        albums = self.index()["albums_de"].get(regles.normaliser(principal), [])
        sons = vue_defaut._classer(self.df[ecoutes], "groupe_son", "titre_propre", artistes=("artistes", list),
                                   element="son_id", cle_affichee="cle_son", tri=self.tri)
        return {
            "artiste": self._artiste(principal),
            "rang_artiste": self._rang_parmi(ALBUM, albums, principale["cle"]),
            "sons": graphiques.lignes_classement(sons, taille),
        }

    def _fiche_son(self, principale: dict, groupe: str, ecoutes: np.ndarray) -> dict:
        noms = principale["artistes"]
        sons = self.index()["sons_de"].get(regles.normaliser(noms[0]) if noms else "", [])
        c = self._preparer_codes()
        albums = c[ALBUM][ecoutes]
        album = None
        if (albums >= 0).any():
            # L'album le plus écouté de ce son (à égalité : ordre alphabétique de la clé).
            comptes = pd.Series(albums[albums >= 0]).value_counts()
            cle_album = min(c["noms"][ALBUM][i] for i in comptes.index[comptes == comptes.max()])
            ligne = self.ligne(ALBUM, cle_album)
            album = {"nom": ligne["nom"], "cle": ligne["cle"], "element": ligne["element"]} if ligne else None
        return {
            "liste_artistes": [self._artiste(nom) for nom in noms],
            "rang_artiste": self._rang_parmi(SON, sons, groupe),
            "album": album,
        }

    def _artiste(self, nom: str) -> dict:
        ligne = self.ligne(ARTISTE, regles.normaliser(nom))
        if ligne is None:
            return {"nom": nom, "cle": regles.normaliser(nom), "element": None}
        return {"nom": ligne["nom"], "cle": ligne["cle"], "element": ligne["element"]}

    def _single(self, position: int) -> bool:
        """Album de l'historique qui est sans doute un single : « single » dans son titre, ou un
        seul son écouté dessus, qui porte le même titre que l'album (« Seum » sur « Seum »).
        Le catalogue ne connaît pas le type des albums (nb_titres jamais rempli)."""
        idx = self.index()
        if "singles" not in idx:
            # Avec les tableaux de nombres (pas de copie des écoutes : mémoire de l'import).
            c = self._preparer_codes()
            albums, sons = c[ALBUM], c[SON]
            avec = np.flatnonzero(albums >= 0)
            n_sons, n_albums = max(len(c["noms"][SON]), 1), len(c["noms"][ALBUM])
            paires = np.unique(albums[avec].astype(np.int64) * n_sons + sons[avec])
            nb_sons = np.bincount(paires // n_sons, minlength=n_albums)
            _, premieres = np.unique(albums[avec], return_index=True)   # une écoute par album
            titres = self.df["titre_propre"].to_numpy()[avec[premieres]]
            titre_de = dict(zip(np.unique(albums[avec]).tolist(), titres))
            idx["singles"] = {}
            for cle, nom in zip(self.classements.albums["cle"], self.classements.albums["nom"]):
                code = c["codes"][ALBUM].get(cle)
                idx["singles"][cle] = "single" in regles.normaliser(nom).split() or (
                    code is not None and nb_sons[code] == 1
                    and regles.normaliser(regles.nettoyer_titre(nom)) == regles.normaliser(titre_de[code]))
        return idx["singles"].get(idx["tables"][ALBUM][position]["cle"], False)

    # --- Temps d'écoute par plateforme ------------------------------------------------------

    def _plateformes(self, ecoutes: pd.DataFrame) -> dict:
        """Temps et écoutes de l'élément par plateforme, pas par pas (jours jusqu'à un mois,
        semaines jusqu'à un an, mois au-delà), du premier au dernier jour de la période.
        Seul graphique dans le temps des pages détail (la courbe « … au fil du temps » a été
        retirée par Jules le 14/12/2026 : elle répétait celui-ci avec moins d'informations)."""
        pas = graphiques.choisir_pas(self.debut.date(), self.fin.date())
        frequence = graphiques._FREQUENCES[pas]
        periodes = pd.period_range(self.debut.to_period(frequence), self.fin.to_period(frequence), freq=frequence)
        dates = ecoutes["locale"].dt.tz_localize(None).dt.to_period(frequence).rename("periode")
        series = {}
        for plateforme, partie in ecoutes.groupby(ecoutes["plateforme"].rename("p")):
            groupes = partie.groupby(dates[partie.index])
            series[plateforme] = {
                "secondes": [int(v) for v in groupes["secondes"].sum().reindex(periodes, fill_value=0)],
                "ecoutes": [int(v) for v in groupes["valide"].sum().reindex(periodes, fill_value=0)],
            }
        return {"pas": pas, "periodes": [graphiques._etiquette(p, pas, self.debut) for p in periodes],
                "series": series}

    # --- Recommandations ---------------------------------------------------------------

    def _preparer_codes(self) -> dict:
        """Tableaux numériques des écoutes, préparés une fois : une fiche se calcule ensuite
        en quelques millisecondes (600 fiches à l'import)."""
        if self._codes is None:
            df = self.df
            jours, _ = pd.factorize(df["locale"].dt.date)
            sons, noms_sons = pd.factorize(df["groupe_son"])
            albums, noms_albums = pd.factorize(df["cle_album"].where(df["album"] != ""))
            lignes = vue_defaut.par_artiste(df)
            artistes, noms_artistes = pd.factorize(lignes["cle_artiste"])
            ecoute = lignes.index.to_numpy()
            del lignes
            principal = df.groupby(albums)["principal"].first() if len(df) else pd.Series(dtype=object)
            codes = {
                SON: {cle: i for i, cle in enumerate(noms_sons)},
                ALBUM: {cle: i for i, cle in enumerate(noms_albums)},
                ARTISTE: {cle: i for i, cle in enumerate(noms_artistes)},
            }
            secondes = df["secondes"].to_numpy(dtype=float)
            self._codes = {
                "jours": jours, "nb_jours": int(jours.max()) + 1 if len(jours) else 0,
                "secondes": secondes, "valide": df["valide"].to_numpy(),
                SON: sons, ALBUM: albums, "artistes": artistes, "ecoute": ecoute,
                "noms": {SON: list(noms_sons), ALBUM: list(noms_albums), ARTISTE: list(noms_artistes)},
                "codes": codes,
                # artiste principal de chaque album (code d'artiste, -1 s'il n'est crédité nulle part)
                "principal_album": np.array([codes[ARTISTE].get(regles.normaliser(principal.get(i, "")), -1)
                                             for i in range(len(noms_albums))], dtype=int),
                # temps de chaque artiste, son et album sur toute la période
                "totaux": {
                    ARTISTE: np.bincount(artistes, weights=secondes[ecoute], minlength=len(noms_artistes)),
                    SON: np.bincount(sons, weights=secondes, minlength=len(noms_sons)),
                    ALBUM: np.bincount(albums[albums >= 0], weights=secondes[albums >= 0],
                                       minlength=len(noms_albums)),
                },
                "total": secondes.sum(),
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
        dedans = ces_jours[c["jours"]] & ~ecoutes
        lignes_element = ecoutes[c["ecoute"]]   # lignes artiste des écoutes de l'élément

        # Artistes de l'élément : eux, leurs sons et leurs albums sont exclus.
        if type_ == ARTISTE:
            exclus = np.array([c["codes"][ARTISTE][cle]])
        elif type_ == ALBUM:
            exclus = np.array([c["principal_album"][c["codes"][ALBUM][cle]]])
            exclus = exclus[exclus >= 0]
        else:
            exclus = np.unique(c["artistes"][lignes_element])
        lignes_exclues = np.isin(c["artistes"], exclus)
        sons_exclus = np.unique(c[SON][c["ecoute"][lignes_exclues]])
        albums_exclus = np.flatnonzero(np.isin(c["principal_album"], exclus))

        total_dedans = c["secondes"][dedans].sum()
        total = c["total"] - c["secondes"][ecoutes].sum()
        if total_dedans <= 0 or total <= 0:
            return {"artistes": [], "sons": [], "albums": [] if type_ == ALBUM else None}

        def classer(type_reco, codes, ecoute_de_ligne, de_l_element, exclure):
            n = len(c["noms"][type_reco])
            d = dedans[ecoute_de_ligne] & (codes >= 0)
            temps_dedans = np.bincount(codes[d], weights=c["secondes"][ecoute_de_ligne[d]], minlength=n)
            # Temps habituel, sans les écoutes de l'élément (un featuring y compte pour les deux).
            e = de_l_element & (codes >= 0)
            temps = c["totaux"][type_reco] - np.bincount(codes[e], weights=c["secondes"][ecoute_de_ligne[e]],
                                                        minlength=n)
            v = d & c["valide"][ecoute_de_ligne]
            paires = np.unique(c["jours"][ecoute_de_ligne[v]].astype(np.int64) * n + codes[v])
            jours_communs = np.bincount(paires % n, minlength=n)
            p, q = temps_dedans / total_dedans, temps / total
            gardes = (jours_communs >= JOURS_MIN) & (p > q) & (q > 0)
            gardes[exclure] = False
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
            "artistes": classer(ARTISTE, c["artistes"], c["ecoute"], lignes_element, exclus),
            "sons": classer(SON, c[SON], tout, ecoutes, sons_exclus),
            # Les écoutes de l'élément lui-même ne comptent jamais (`dedans`) : il ne peut pas sortir.
            "albums": classer(ALBUM, c[ALBUM], tout, ecoutes, albums_exclus) if type_ == ALBUM else None,
        }


# --- Outils ------------------------------------------------------------------------------

def _lignes(table: pd.DataFrame) -> list[dict]:
    """Classement → une ligne par élément, au format des fiches."""
    return [
        {"rang": int(l.rang), "cle": l.cle, "nom": l.nom, "artistes": list(l.artistes),
         "secondes": int(l.secondes), "ecoutes": int(l.ecoutes),
         "element": None if pd.isna(l.element) else int(l.element)}
        for l in table.itertuples(index=False)
    ]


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
    for element in (fiche.get("albums") or []) + (fiche.get("discographie") or []):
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
    for element in (fiche.get("albums") or []) + (fiche.get("discographie") or []):
        noter(element, ALBUM)
    for element in fiche.get("liste_artistes") or []:
        noter(element, ARTISTE)
    noter(fiche.get("artiste"), ARTISTE)
    noter(fiche.get("album"), ALBUM)
    if fiche.get("decouverte"):
        noter(fiche["decouverte"]["son"], SON)
    return cles


# --- Précalcul à l'import et calcul à la demande ------------------------------------------

PREFIXE_PRECALCUL = "detail:"   # « detail:artiste:12 » : vue par défaut, rangé par l'import
PREFIXE_DEMANDE = "fiche:"      # « fiche:<clé du filtre>:artiste:12 » : cache des fiches à la demande
FICHES_GARDEES = 30             # par utilisateur, à part des 10 filtres (pour ne pas les chasser)


def bloc_precalcule(type_: str, element: int) -> str:
    return f"{PREFIXE_PRECALCUL}{type_}:{element}"


def cle_demande(cle_filtre: str, type_: str, element: int) -> str:
    return f"{cle_filtre}:{type_}:{element}"


def precalculer(ecoutes: pd.DataFrame, classements: vue_defaut.Classements, ids: dict[str, dict],
                seuil: int = SEUIL_PRECALCUL) -> dict[str, dict]:
    """Fiches des `seuil` premiers de chaque catégorie (vue par défaut), par bloc.
    `ids` : identifiants du catalogue retrouvés par clé ({catégorie : {clé : id}})."""
    ctx = Contexte(ecoutes, ecoutes, classements=classements)
    blocs = {}
    for type_, table in ((ARTISTE, classements.artistes), (ALBUM, classements.albums), (SON, classements.sons)):
        for ligne in table.head(seuil).itertuples(index=False):
            dans_historique = None if pd.isna(ligne.element) else int(ligne.element)
            element = dans_historique if dans_historique is not None else ids.get(type_, {}).get(ligne.cle)
            if element is None:   # pas dans le catalogue : pas de page
                continue
            cle = groupe_son(dans_historique) if type_ == SON and dans_historique is not None else ligne.cle
            fiche = ctx.fiche(type_, cle)
            if fiche is None:
                continue
            fiche["element"] = element
            blocs[bloc_precalcule(type_, element)] = completer(fiche, ids)
    return blocs


def cle_dans_ecoutes(ecoutes: pd.DataFrame, type_: str, element: int, cle: str) -> str:
    """Clé de l'élément dans les écoutes préparées : un son du catalogue présent dans
    l'historique se reconnaît à son identifiant, le reste à sa clé du classement."""
    if type_ == SON and (ecoutes["son_id"] == element).any():
        return groupe_son(element)
    return cle


def calculer(historique: pd.DataFrame, choix, fuseau: str, jour: date, exceptions,
             type_: str, element: int, cle: str) -> dict:
    """Fiche complète (listes de 50 pour « Tout voir ») d'un élément selon les filtres choisis.
    {"fiche": None} : rien d'écouté sur la période (état vide)."""
    from app.stats import filtres

    tout = vue_defaut.preparer(historique, fuseau, exceptions)
    del historique
    # Les mix ne comptent ni dans les pages détail ni dans la découverte : retirés une fois pour
    # toutes, avant les classements (sinon les écoutes existent deux fois en mémoire).
    if tout["mix"].any():
        tout = tout[~tout["mix"]].reset_index(drop=True)
    # Tout l'historique, toutes plateformes : pas de copie des écoutes.
    debut, fin = choix.bornes(jour)
    periode = tout if debut is None and fin is None and not choix.plateformes else filtres.filtrer(tout, choix, fuseau, jour)
    if periode.empty:
        return {"fiche": None}
    tri = vue_defaut.TRI_ECOUTES if choix.unite == filtres.ECOUTES else vue_defaut.TRI_TEMPS
    ctx = Contexte(tout, periode, tri, bornes=choix.bornes(jour))
    fiche = ctx.fiche(type_, cle_dans_ecoutes(tout, type_, element, cle), taille=TAILLE_COMPLETE)
    if fiche is not None:
        fiche["element"] = element
    return {"fiche": fiche}


def completer_depuis_catalogue(contenu: dict, magasin) -> None:
    fiche = contenu.get("fiche")
    if fiche is None:
        return
    tables = {ARTISTE: "artistes", ALBUM: "albums", SON: "sons"}
    ids = {c: (magasin.ids_par_cles(tables[c], sorted(cles)) if cles else {})
           for c, cles in cles_a_chercher(fiche).items()}
    completer(fiche, ids)


def calculer_et_ranger(utilisateur_id: str, fuseau: str, choix, jour: date, type_: str, element: int,
                       cle: str, stockage, magasin, cache) -> bool:
    """Fiche à la demande, rangée dans le cache des fiches (même circuit que les filtres)."""
    from app.stats import filtres

    def calcul(charger, exceptions):
        contenu = calculer(charger(), choix, fuseau, jour, exceptions, type_, element, cle)
        completer_depuis_catalogue(contenu, magasin)
        return contenu

    return filtres.ranger_calcul(utilisateur_id, cle_demande(choix.cle(jour), type_, element), calcul,
                                 stockage, magasin, cache, "fiche")
