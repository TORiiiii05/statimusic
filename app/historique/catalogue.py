"""Rattachement des écoutes au catalogue commun (architecture_v2.md, schéma 3).

Un son = titre nettoyé + artiste principal (sa « clé »). L'ISRC et les autres
identifiants sont rattachés au son ; aucun n'est la clé. Pour chaque écoute :
1. son déjà connu par son ISRC → ce son ;
2. sinon, son déjà connu par sa clé → ce son ;
3. sinon, le son est créé dans le catalogue.
Les artistes (séparés) et l'album (titre + artiste principal) sont créés et
liés au son de la même façon.

Le catalogue est rangé dans un « magasin » : Supabase sur le site, un magasin
en mémoire dans les tests (aucune connexion à Supabase).
"""

from collections import Counter
from dataclasses import dataclass
from typing import Protocol

import pandas as pd

from app.historique import regles


class MagasinCatalogue(Protocol):
    def ids_par_identifiants(self, type_: str, valeurs: list[str]) -> dict[str, int]: ...
    def ids_par_cles(self, table: str, cles: list[str]) -> dict[str, int]: ...
    def creer(self, table: str, lignes: list[dict]) -> None:
        """Ajoute les lignes dont la clé n'existe pas encore (les autres sont ignorées)."""
    def ajouter_identifiants(self, lignes: list[dict]) -> None:
        """Ajoute les identifiants pas encore connus (type, valeur, son_id)."""
    def lier(self, table: str, lignes: list[dict]) -> None:
        """Ajoute les liens pas encore connus (sons_artistes ou sons_albums)."""
    def noms_avec_virgule(self) -> set[str]:
        """Noms d'artistes du catalogue qui contiennent une virgule (« Tyler, The Creator »)."""


@dataclass
class Rattachement:
    sons: int = 0                # sons distincts de l'historique
    sons_trouves: int = 0        # déjà dans le catalogue avant l'import
    secondes: int = 0
    secondes_trouvees: int = 0   # temps d'écoute des sons déjà connus

    @property
    def taux_sons(self) -> float:
        return self.sons_trouves / self.sons if self.sons else 0.0

    @property
    def taux_temps(self) -> float:
        return self.secondes_trouvees / self.secondes if self.secondes else 0.0


_COLONNES_SON = ["titre", "artiste", "album", "isrc"]


def rattacher(historique: pd.DataFrame, magasin: MagasinCatalogue, exceptions=None):
    """Renvoie (historique avec son_id rempli, Rattachement)."""
    resultat = historique.copy()
    if resultat.empty:
        return resultat, Rattachement()

    cles_lignes = resultat[_COLONNES_SON].fillna("").astype(str)
    combos = cles_lignes.drop_duplicates()
    combos = combos[combos["titre"].str.strip() != ""]

    infos = []
    for titre, champ_artiste, album, isrc in combos.itertuples(index=False):
        artistes = regles.separer_artistes(champ_artiste, exceptions)
        principal = artistes[0] if artistes else ""
        titre_propre = regles.nettoyer_titre(titre)
        infos.append({
            "combo": (titre, champ_artiste, album, isrc),
            "cle": f"{regles.normaliser(titre_propre)}|{regles.normaliser(principal)}",
            "titre_propre": titre_propre,
            "principal": principal,
            "artistes": artistes,
            "album": album.strip(),
            "cle_album": f"{regles.normaliser(album)}|{regles.normaliser(principal)}",
            "isrc": isrc.strip(),
        })

    # 1 et 2 : sons déjà connus
    par_isrc = magasin.ids_par_identifiants("isrc", sorted({i["isrc"] for i in infos if i["isrc"]}))
    par_cle = magasin.ids_par_cles("sons", sorted({i["cle"] for i in infos}))
    for info in infos:
        info["son_id"] = par_isrc.get(info["isrc"]) or par_cle.get(info["cle"])
    connus = {i["cle"] for i in infos if i["son_id"] is not None}

    # 3 : sons nouveaux (titre affiché = version nettoyée la plus fréquente)
    nouveaux = {}
    for info in infos:
        if info["son_id"] is None:
            nouveaux.setdefault(info["cle"], Counter())[(info["titre_propre"], info["principal"])] += 1
    if nouveaux:
        magasin.creer("sons", [
            {"cle": cle, "titre": titre, "artiste_principal": principal}
            for cle, versions in nouveaux.items()
            for (titre, principal) in [min(versions, key=lambda v: (-versions[v], v))]
        ])
        crees = magasin.ids_par_cles("sons", sorted(nouveaux))
        for info in infos:
            if info["son_id"] is None:
                info["son_id"] = crees[info["cle"]]

    magasin.ajouter_identifiants([
        {"type": "isrc", "valeur": i["isrc"], "son_id": i["son_id"]} for i in infos if i["isrc"]
    ])
    _rattacher_artistes_et_albums(infos, magasin)

    # son_id de chaque écoute
    vers_id = {info["combo"]: info["son_id"] for info in infos}
    resultat["son_id"] = pd.array(
        [vers_id.get(c) for c in cles_lignes.itertuples(index=False, name=None)], dtype="Int64"
    )

    cle_par_id = {}
    for info in infos:
        cle_par_id.setdefault(info["son_id"], info["cle"])
    secondes_par_son = resultat.groupby("son_id")["secondes"].sum()
    bilan = Rattachement(
        sons=len(secondes_par_son),
        secondes=int(resultat["secondes"].sum()),
    )
    for son_id, secondes in secondes_par_son.items():
        if cle_par_id[son_id] in connus:
            bilan.sons_trouves += 1
            bilan.secondes_trouvees += int(secondes)
    return resultat, bilan


def _rattacher_artistes_et_albums(infos: list[dict], magasin: MagasinCatalogue) -> None:
    noms = {}
    for info in infos:
        for nom in info["artistes"]:
            noms.setdefault(regles.normaliser(nom), nom)
    noms.pop("", None)
    if noms:
        magasin.creer("artistes", [{"cle": cle, "nom": nom} for cle, nom in noms.items()])
    artistes = magasin.ids_par_cles("artistes", sorted(noms))

    liens_artistes = {}
    for info in infos:
        for position, nom in enumerate(info["artistes"], start=1):
            artiste_id = artistes.get(regles.normaliser(nom))
            if artiste_id is not None:
                liens_artistes.setdefault((info["son_id"], artiste_id), position)
    magasin.lier("sons_artistes", [
        {"son_id": s, "artiste_id": a, "position": p} for (s, a), p in liens_artistes.items()
    ])

    albums = {}
    for info in infos:
        if info["album"]:
            albums.setdefault(info["cle_album"], {
                "cle": info["cle_album"],
                "titre": info["album"],
                "artiste_id": artistes.get(regles.normaliser(info["principal"])),
            })
    if albums:
        magasin.creer("albums", list(albums.values()))
    ids_albums = magasin.ids_par_cles("albums", sorted(albums))
    liens_albums = sorted({(i["son_id"], ids_albums[i["cle_album"]]) for i in infos if i["album"]})
    magasin.lier("sons_albums", [{"son_id": s, "album_id": a} for s, a in liens_albums])


class MagasinMemoire:
    """Catalogue en mémoire, pour les tests. Même comportement que les tables Supabase."""

    def __init__(self):
        self.tables = {"sons": {}, "artistes": {}, "albums": {}}
        self.identifiants = {}
        self.liens = {"sons_artistes": {}, "sons_albums": {}}
        self._prochain = 1

    def ids_par_identifiants(self, type_, valeurs):
        return {v: self.identifiants[(type_, v)] for v in valeurs if (type_, v) in self.identifiants}

    def ids_par_cles(self, table, cles):
        lignes = self.tables[table]
        return {c: lignes[c]["id"] for c in cles if c in lignes}

    def creer(self, table, lignes):
        for ligne in lignes:
            if ligne["cle"] not in self.tables[table]:
                self.tables[table][ligne["cle"]] = {**ligne, "id": self._prochain}
                self._prochain += 1

    def ajouter_identifiants(self, lignes):
        for ligne in lignes:
            self.identifiants.setdefault((ligne["type"], ligne["valeur"]), ligne["son_id"])

    def lier(self, table, lignes):
        for ligne in lignes:
            cle = tuple(v for k, v in ligne.items() if k != "position")
            self.liens[table].setdefault(cle, ligne)

    def noms_avec_virgule(self):
        return {ligne["nom"] for ligne in self.tables["artistes"].values() if "," in ligne["nom"]}
