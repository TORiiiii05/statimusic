"""Rattachement des écoutes au catalogue commun (architecture_v2.md, schéma 3).

Un son = titre nettoyé + artiste principal (sa « clé »). L'ISRC et les autres
identifiants sont rattachés au son ; aucun n'est la clé. Pour chaque écoute :
1. son déjà connu par son ISRC → ce son ;
2. sinon, son déjà connu par son identifiant chez la plateforme (son Spotify, vidéo
   YouTube) → ce son ;
3. sinon, son déjà connu par sa clé → ce son ;
4. sinon, le son est créé dans le catalogue.
Un même son écouté sur plusieurs plateformes a la même clé : il est le même son.
Les artistes (séparés) et l'album (titre + artiste principal) sont créés et
liés au son de la même façon.

Le catalogue est rangé dans un « magasin » : Supabase sur le site, un magasin
en mémoire dans les tests (aucune connexion à Supabase).
"""

import re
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
    def noms_proteges(self) -> set[str]:
        """Noms d'artistes du catalogue à ne pas couper : avec une virgule (« Tyler, The Creator »)
        ou un « x » entouré d'espaces (titres de vidéos YouTube « A x B », lot 5d)."""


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


_COLONNES_SON = ["titre", "artiste", "album", "isrc", "plateforme", "id_plateforme"]
# Type d'identifiant du catalogue pour la colonne id_plateforme de chaque plateforme.
TYPE_IDENTIFIANT = {"spotify": "spotify", "youtube": "youtube", "youtube_music": "youtube"}


def rattacher(historique: pd.DataFrame, magasin: MagasinCatalogue, exceptions=None):
    """Renvoie (historique avec son_id rempli, Rattachement)."""
    resultat = historique.copy()
    if resultat.empty:
        return resultat, Rattachement()

    # reindex : un tableau sans plateforme ou sans id_plateforme (ancien historique) les lit vides.
    cles_lignes = resultat.reindex(columns=_COLONNES_SON).astype(object).fillna("").astype(str)
    combos = cles_lignes.drop_duplicates()
    combos = combos[combos["titre"].str.strip() != ""]

    infos = []
    for titre, champ_artiste, album, isrc, plateforme, id_plateforme in combos.itertuples(index=False):
        artistes = regles.separer_artistes(champ_artiste, exceptions)
        principal = artistes[0] if artistes else ""
        titre_propre = regles.nettoyer_titre(titre)
        infos.append({
            "combo": (titre, champ_artiste, album, isrc, plateforme, id_plateforme),
            "cle": f"{regles.normaliser(titre_propre)}|{regles.normaliser(principal)}",
            "titre_propre": titre_propre,
            "principal": principal,
            "artistes": artistes,
            "album": album.strip(),
            "cle_album": f"{regles.normaliser(album)}|{regles.normaliser(principal)}",
            "isrc": isrc.strip(),
            "identifiant": (TYPE_IDENTIFIANT[plateforme], id_plateforme.strip())
            if plateforme in TYPE_IDENTIFIANT and id_plateforme.strip() else None,
        })

    # 1 et 2 : sons déjà connus
    par_isrc = magasin.ids_par_identifiants("isrc", sorted({i["isrc"] for i in infos if i["isrc"]}))
    par_identifiant = {}
    for type_ in sorted({i["identifiant"][0] for i in infos if i["identifiant"]}):
        valeurs = sorted({i["identifiant"][1] for i in infos if i["identifiant"] and i["identifiant"][0] == type_})
        par_identifiant.update({(type_, v): son for v, son in magasin.ids_par_identifiants(type_, valeurs).items()})
    par_cle = magasin.ids_par_cles("sons", sorted({i["cle"] for i in infos}))
    for info in infos:
        info["son_id"] = (par_isrc.get(info["isrc"]) or par_identifiant.get(info["identifiant"])
                          or par_cle.get(info["cle"]))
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
    ] + [
        {"type": i["identifiant"][0], "valeur": i["identifiant"][1], "son_id": i["son_id"]}
        for i in infos if i["identifiant"]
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
        self.file = {}   # son_id → ligne de la file d'attente du catalogue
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

    def noms_proteges(self):
        return {ligne["nom"] for ligne in self.tables["artistes"].values()
                if "," in ligne["nom"] or re.search(r"\s[xX]\s", ligne["nom"])}

    # File d'attente du catalogue (app/catalogue/file.py) -----------------

    def _par_id(self, table, element_id):
        return next((l for l in self.tables[table].values() if l["id"] == element_id), None)

    def file_lire(self, son_ids):
        return {i: dict(self.file[i]) for i in son_ids if i in self.file}

    def file_ecrire(self, lignes):
        for ligne in lignes:
            self.file[ligne["son_id"]] = dict(ligne)

    def file_prochains(self, nombre):
        attente = [l for l in self.file.values() if l["statut"] == "en_attente"]
        return [dict(l) for l in sorted(attente, key=lambda l: (-l["priorite"], l["son_id"]))[:nombre]]

    def file_noter(self, son_id, champs):
        self.file[son_id].update(champs)

    def son_details(self, son_id):
        son = self._par_id("sons", son_id)
        if son is None:
            return None
        liens = sorted((l for l in self.liens["sons_artistes"].values() if l["son_id"] == son_id),
                       key=lambda l: l["position"])
        artistes = [self._par_id("artistes", l["artiste_id"]) for l in liens]
        albums = [self._par_id("albums", l["album_id"])
                  for l in self.liens["sons_albums"].values() if l["son_id"] == son_id]
        return {
            "titre": son["titre"],
            "artistes": [{"id": a["id"], "nom": a["nom"], "cherche_le": a.get("cherche_le")} for a in artistes],
            "isrcs": sorted(v for (t, v), s in self.identifiants.items() if t == "isrc" and s == son_id),
            "albums": [{"id": a["id"], "titre": a["titre"], "pochette_url": a.get("pochette_url"),
                        "musicbrainz_id": a.get("musicbrainz_id"), "date_sortie": a.get("date_sortie")}
                       for a in sorted(albums, key=lambda a: a["id"])],
        }

    def premiers_isrcs(self, son_ids):
        premiers = {}
        for (t, v), s in sorted(self.identifiants.items()):
            if t == "isrc" and s in son_ids:
                premiers.setdefault(s, v)
        return premiers

    def maj(self, table, element_id, champs):
        self._par_id(table, element_id).update(champs)

    def deja_pris(self, table, colonne, valeur, sauf_id):
        return any(l.get(colonne) == valeur and l["id"] != sauf_id for l in self.tables[table].values())
