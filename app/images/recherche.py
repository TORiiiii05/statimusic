"""Quelle image pour chaque élément affiché (architecture_v2.md, « Sources du catalogue »).

- Pochettes (sons, albums) : Cover Art Archive (catalogue), puis Spotify, puis Deezer.
- Photos d'artistes : Spotify, puis Deezer. Artiste Spotify retrouvé par l'identifiant
  donné par MusicBrainz, sinon par un de ses sons (option A, 09/12/2026) : identifiant
  Spotify du son (appel groupé, lot 5d), sinon son ISRC ; jamais par une recherche sur le nom seul.
- Sons, albums et artistes sont cherchés en même temps (lot 5d).
- Spotify : adresse gardée 30 jours au plus dans cache_spotify (y compris « rien
  trouvé », pour ne pas redemander à chaque affichage).
- Deezer : rien ne passe par le serveur. On renvoie au navigateur de quoi demander
  l'image lui-même, dans une fenêtre isolée (option B, 09/12/2026).

Réponse pour chaque élément « type:id » : {"url": …}, {"deezer": {…}} ou {} (gris).
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Protocol

from app.historique import regles
from app.images.spotify import ClientSpotify, SpotifyIndisponible, choisir_image

journal = logging.getLogger(__name__)

TYPES = ("son", "album", "artiste")
MAX_ELEMENTS = 60     # éléments par demande du navigateur
EN_PARALLELE = 8      # recherches Spotify par ISRC lancées en même temps


class SourceImages(Protocol):
    """Catalogue et cache Spotify (Supabase sur le site, en mémoire dans les tests)."""

    def pochettes(self, table: str, ids: list[int]) -> dict[int, str]: ...
    def cache_lire(self, type_: str, ids: list[int]) -> dict[int, str | None]:
        """Entrées de moins de 30 jours : adresse, ou None si Spotify n'avait rien."""
    def cache_ecrire(self, lignes: list[dict]) -> None: ...
    def infos_sons(self, ids: list[int]) -> dict[int, dict]:
        """{titre, artiste, album, isrcs, spotify_id}"""
    def infos_albums(self, ids: list[int]) -> dict[int, dict]:
        """{titre, artiste, isrcs (de quelques-uns de ses sons)}"""
    def infos_artistes(self, ids: list[int]) -> dict[int, dict]:
        """{nom, spotify_id, deezer_id, isrcs et spotify_sons (identifiants Spotify)
        de quelques-uns de ses sons, principal d'abord}"""
    def noter_spotify_artiste(self, artiste_id: int, spotify_id: str) -> None:
        """Identifiant Spotify trouvé par ISRC, gardé dans le catalogue (sauf s'il est déjà pris)."""


def lire_elements(texte: str) -> list[tuple[str, int]]:
    """« son:12,artiste:3 » → [("son", 12), ("artiste", 3)] ; le reste est ignoré."""
    elements = []
    for morceau in (texte or "").split(","):
        type_, _, numero = morceau.strip().partition(":")
        if type_ in TYPES and numero.isdigit() and (type_, int(numero)) not in elements:
            elements.append((type_, int(numero)))
    return elements[:MAX_ELEMENTS]


def chercher(elements: list[tuple[str, int]], source: SourceImages, spotify: ClientSpotify | None,
             deezer: bool) -> dict[str, dict]:
    par_type = {t: [i for tt, i in elements if tt == t] for t in TYPES}
    reponses: dict[str, dict] = {}

    # 1. Cover Art Archive, déjà dans le catalogue.
    for type_, table in (("son", "sons"), ("album", "albums")):
        if par_type[type_]:
            for i, url in source.pochettes(table, par_type[type_]).items():
                reponses[f"{type_}:{i}"] = {"url": url}

    manquants = {t: [i for i in ids if f"{t}:{i}" not in reponses] for t, ids in par_type.items()}
    lire_infos = {"son": source.infos_sons, "album": source.infos_albums, "artiste": source.infos_artistes}

    # 2. Spotify : cache, puis appels. Les trois types en même temps : la page attend
    # le plus lent d'entre eux, plus leur somme (lot 5d).
    def un_type(type_: str) -> dict:
        ids = manquants[type_]
        infos = lire_infos[type_](ids) if ids else {}
        if spotify is not None and ids:
            _spotify(type_, ids, infos, source, spotify, reponses)
        return infos

    a_faire = [t for t in TYPES if manquants[t]]
    with ThreadPoolExecutor(max_workers=max(len(a_faire), 1)) as groupe:
        infos = dict(zip(a_faire, groupe.map(un_type, a_faire)))

    # 3. Deezer : le navigateur demandera lui-même.
    if deezer:
        for type_, ids in manquants.items():
            for i in ids:
                cle = f"{type_}:{i}"
                if cle not in reponses and (indice := _indice_deezer(type_, infos.get(type_, {}).get(i))):
                    reponses[cle] = {"deezer": indice}
    return {f"{t}:{i}": reponses.get(f"{t}:{i}", {}) for t, i in elements}


def preparer(elements: list[tuple[str, int]], source: SourceImages, spotify: ClientSpotify | None) -> None:
    """Remplit le cache Spotify d'avance (fin d'import, lot 5d) : par groupes, comme le
    navigateur les demanderait. Ce qui est déjà en cache ne coûte aucun appel."""
    elements = list(dict.fromkeys(elements))
    for debut in range(0, len(elements), MAX_ELEMENTS):
        chercher(elements[debut:debut + MAX_ELEMENTS], source, spotify, deezer=False)


def _spotify(type_: str, ids: list[int], infos: dict[int, dict], source: SourceImages,
             spotify: ClientSpotify, reponses: dict) -> None:
    deja = source.cache_lire(type_, ids)
    if type_ == "artiste":
        # « Rien trouvé » ne vaut plus si MusicBrainz a apporté depuis l'identifiant Spotify.
        deja = {i: u for i, u in deja.items() if u or not (infos.get(i) or {}).get("spotify_id")}
    for i, url in deja.items():
        if url:
            reponses[f"{type_}:{i}"] = {"url": url}
    a_chercher = [i for i in ids if i not in deja and i in infos]
    if not a_chercher:
        return
    try:
        trouves = {"son": _sons_spotify, "album": _albums_spotify, "artiste": _artistes_spotify}[type_](
            a_chercher, infos, source, spotify)
    except SpotifyIndisponible:
        return   # rien en cache : on redemandera au prochain affichage
    source.cache_ecrire([{"type": type_, "element_id": i, "image_url": trouves.get(i)} for i in a_chercher])
    for i, url in trouves.items():
        if url:
            reponses[f"{type_}:{i}"] = {"url": url}


def _premier_par_isrc(spotify: ClientSpotify, isrcs: list[str]) -> dict | None:
    for isrc in isrcs[:3]:
        if son := spotify.son_par_isrc(isrc):
            return son
    return None


def _par_isrc(spotify: ClientSpotify, isrcs_par_element: dict[int, list[str]]) -> dict[int, dict | None]:
    """Recherches par ISRC en parallèle : la page attend moins au premier affichage."""
    if not isrcs_par_element:
        return {}
    ids = list(isrcs_par_element)
    with ThreadPoolExecutor(max_workers=EN_PARALLELE) as groupe:
        sons = groupe.map(lambda i: _premier_par_isrc(spotify, isrcs_par_element[i]), ids)
        return dict(zip(ids, sons))


def _sons_spotify(ids, infos, source, spotify) -> dict[int, str | None]:
    connus = {i: infos[i]["spotify_id"] for i in ids if infos[i].get("spotify_id")}
    groupes = spotify.sons(list(connus.values())) if connus else {}
    par_isrc = _par_isrc(spotify, {i: infos[i]["isrcs"] for i in ids if i not in connus})
    trouves = {}
    for i in ids:
        son = groupes.get(connus[i]) if i in connus else par_isrc.get(i)
        trouves[i] = choisir_image(((son or {}).get("album") or {}).get("images"))
    return trouves


def _albums_spotify(ids, infos, source, spotify) -> dict[int, str | None]:
    trouves = {}
    par_isrc = _par_isrc(spotify, {i: infos[i]["isrcs"] for i in ids})
    for i in ids:
        album = (par_isrc.get(i) or {}).get("album") or {}
        # Le son peut venir d'une autre édition : on garde la pochette seulement si c'est le même album.
        meme = regles.normaliser(album.get("name") or "") == regles.normaliser(infos[i]["titre"])
        trouves[i] = choisir_image(album.get("images")) if meme else None
    return trouves


def _meme_artiste(son: dict | None, nom: str) -> str | None:
    """Identifiant Spotify de l'artiste du son qui porte ce nom."""
    nom = regles.normaliser(nom)
    return next((a["id"] for a in (son or {}).get("artists") or []
                 if a.get("id") and regles.normaliser(a.get("name") or "") == nom), None)


def _artistes_spotify(ids, infos, source, spotify) -> dict[int, str | None]:
    spotify_ids = {i: infos[i]["spotify_id"] for i in ids if infos[i].get("spotify_id")}
    # Option A : un de ses sons (principal d'abord, sinon un featuring) ; on prend l'artiste
    # Spotify de ce son qui porte le même nom. Jamais par le nom seul.
    # a. Sons dont Spotify a donné l'identifiant : un appel groupé pour 50 sons (lot 5d).
    sons_connus = {i: infos[i].get("spotify_sons") or [] for i in ids if i not in spotify_ids}
    groupes = spotify.sons([s for liste in sons_connus.values() for s in liste]) if any(sons_connus.values()) else {}
    for i, liste in sons_connus.items():
        if trouve := next((a for s in liste if (a := _meme_artiste(groupes.get(s), infos[i]["nom"]))), None):
            spotify_ids[i] = trouve
            source.noter_spotify_artiste(i, trouve)
    # b. Sinon, par ISRC, une recherche par son.
    par_isrc = _par_isrc(spotify, {i: infos[i]["isrcs"] for i in ids if i not in spotify_ids})
    for i, son in par_isrc.items():
        if trouve := _meme_artiste(son, infos[i]["nom"]):
            spotify_ids[i] = trouve
            source.noter_spotify_artiste(i, trouve)
    profils = spotify.artistes(list(spotify_ids.values())) if spotify_ids else {}
    return {i: choisir_image((profils.get(spotify_ids.get(i)) or {}).get("images")) for i in ids}


def _indice_deezer(type_: str, info: dict | None) -> dict | None:
    if not info:
        return None
    if type_ == "artiste":
        return {"artiste": info["deezer_id"]} if info.get("deezer_id") else None
    if type_ == "album":
        return {"album": info["titre"], "de": info["artiste"]} if info.get("artiste") else None
    if info.get("album"):   # son : l'album par titre et artiste (l'ISRC tombe parfois sur une compilation)
        return {"album": info["album"], "de": info["artiste"]}
    return {"titre": info["titre"], "de": info["artiste"]}
