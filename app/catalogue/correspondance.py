"""Règles de correspondance entre un son du catalogue et un enregistrement MusicBrainz.

Règles mesurées le 07/12/2026 (architecture_v2.md, « MusicBrainz comme catalogue ») :
1. par ISRC (sûr) ;
2. sinon titre et artiste nettoyés identiques, durée MusicBrainz à 30 s au plus
   au-dessus de la durée de référence et pas plus de 5 s en dessous ;
   longue traîne (sans durée de référence) : durée MusicBrainz pas plus courte
   que l'écoute la plus longue, à 5 s près ;
3. sinon titre approché : 8 caractères ou plus, un artiste en commun, durée à 5 s près.
Les lives, remix et versions accélérées ne sont jamais pris pour l'original.
On compare le nom crédité sur le son, pas seulement le nom officiel de l'artiste.

Ce module ne fait aucun appel réseau : il reçoit les réponses de MusicBrainz.
"""

import re
from collections import Counter
from dataclasses import dataclass, field

from app.historique import regles

MARGE_AU_DESSUS = 30      # secondes : durée MusicBrainz au plus ref + 30
MARGE_EN_DESSOUS = 5      # secondes : durée MusicBrainz au moins ref - 5
MARGE_APPROCHE = 5        # secondes, titre approché
TITRE_APPROCHE_MIN = 8    # caractères du titre le plus court
REPETITIONS_REFERENCE = 2  # la durée de référence doit revenir au moins 2 fois

# Versions qui ne sont pas le même son que l'original.
_MARQUEURS = re.compile(
    r"\b(live|en public|remix|mix|rmx|sped up|speed up|slowed|reverb|nightcore|"
    r"acoustic|acoustique|unplugged|instrumental|karaoke|demo|rework|cover|a cappella|acapella)\b"
)


@dataclass
class SonACherche:
    titre: str                       # titre nettoyé du catalogue
    artistes: list[str]              # artistes du son, principal en premier
    isrcs: list[str] = field(default_factory=list)
    album: str | None = None         # album vu dans l'historique
    duree_reference_s: int | None = None
    ecoute_max_s: int | None = None


@dataclass
class ArtisteMB:
    id: str
    nom: str                         # nom officiel MusicBrainz
    credite: str = ""                # nom crédité sur ce son (parfois différent)


@dataclass
class SortieMB:
    id: str
    groupe_id: str | None            # « release group » : toutes les éditions d'un album
    titre: str
    date: str | None


@dataclass
class Trouvaille:
    methode: str                     # isrc, titre, longue_traine, approche
    recording_id: str
    titre: str
    duree_s: int | None
    date_sortie: str | None          # AAAA-MM-JJ, AAAA-MM ou AAAA
    artistes: list[ArtisteMB]
    sortie: SortieMB | None


def duree_reference(secondes: list[int]) -> int | None:
    """Durée d'écoute qui revient le plus souvent parmi les écoutes valides.

    Pas l'écoute la plus longue : dans l'export Deezer, le temps d'écoute atteint
    parfois deux fois la durée du morceau. Rien si aucune durée ne revient au moins
    deux fois (trop peu d'écoutes : règle de la longue traîne).
    """
    valides = [s for s in secondes if regles.est_valide(s)]
    if not valides:
        return None
    compte = Counter(valides)
    duree, fois = max(compte.items(), key=lambda dv: (dv[1], dv[0]))
    return duree if fois >= REPETITIONS_REFERENCE else None


def marqueurs(texte: str) -> set[str]:
    return set(_MARQUEURS.findall(regles.normaliser(texte or "")))


def _titre(texte: str) -> str:
    """Titre comparé, sans les mentions de version (live, remix…), vérifiées à part :
    MusicBrainz appelle souvent un live comme l'original, avec « live » en précision."""
    titre = regles.normaliser(regles.nettoyer_titre(texte or ""))
    return re.sub(r"\s+", " ", _MARQUEURS.sub(" ", titre)).strip() or titre


def _noms_credites(enregistrement: dict) -> set[str]:
    noms = set()
    for credit in enregistrement.get("artist-credit") or []:
        noms.add(regles.normaliser(credit.get("name") or ""))
        noms.add(regles.normaliser((credit.get("artist") or {}).get("name") or ""))
    noms.discard("")
    return noms


def _duree(enregistrement: dict) -> int | None:
    longueur = enregistrement.get("length")
    return round(longueur / 1000) if longueur else None


def _meme_version(son: SonACherche, enregistrement: dict) -> bool:
    """Live, remix… d'un côté seulement : pas le même son. MusicBrainz met souvent
    « live » dans la précision (disambiguation) et garde le titre de l'original."""
    cote_mb = marqueurs(enregistrement.get("title", "")) | marqueurs(enregistrement.get("disambiguation", ""))
    return marqueurs(son.titre) == cote_mb


def _duree_acceptee(son: SonACherche, duree: int | None) -> bool:
    if duree is None:
        return False
    if son.duree_reference_s is not None:
        return son.duree_reference_s - MARGE_EN_DESSOUS <= duree <= son.duree_reference_s + MARGE_AU_DESSUS
    if son.ecoute_max_s is not None:   # longue traîne
        return duree >= son.ecoute_max_s - MARGE_EN_DESSOUS
    return False


def _titre_approche(a: str, b: str) -> bool:
    court, long = sorted((a, b), key=len)
    return len(court) >= TITRE_APPROCHE_MIN and court in long


def _ecart(son: SonACherche, enregistrement: dict) -> tuple:
    """Ordre de préférence entre plusieurs fiches acceptées du même son (MusicBrainz
    en a souvent plusieurs, dont certaines n'existent que sur des compilations) :
    l'album de l'historique, puis un vrai album, puis la sortie la plus ancienne
    (l'original, pas une réédition), puis la durée la plus proche."""
    sorties = enregistrement.get("releases") or []
    cible_album = regles.normaliser(son.album or "")
    album_historique = bool(cible_album) and any(
        regles.normaliser(s.get("title") or "") == cible_album for s in sorties)
    vrai_album = any(not ((s.get("release-group") or {}).get("secondary-types")) for s in sorties)
    duree = _duree(enregistrement)
    cible = son.duree_reference_s or son.ecoute_max_s
    ecart = abs(duree - cible) if duree is not None and cible is not None else 10**6
    return not album_historique, not vrai_album, enregistrement.get("first-release-date") or "9999", ecart


def choisir(son: SonACherche, par_isrc: list[dict], par_titre: list[dict]) -> Trouvaille | None:
    """Le bon enregistrement parmi les réponses de MusicBrainz, ou None."""
    titre = _titre(son.titre)
    principal = regles.normaliser(son.artistes[0]) if son.artistes else ""
    nos_artistes = {regles.normaliser(a) for a in son.artistes} - {""}

    # 1. ISRC : sûr. Si plusieurs enregistrements, le même titre et la même version d'abord.
    if par_isrc:
        meilleur = min(par_isrc, key=lambda e: (
            _titre(e.get("title", "")) != titre, not _meme_version(son, e), _ecart(son, e)))
        return _trouvaille("isrc", meilleur, son)

    candidats = [e for e in par_titre if _meme_version(son, e)]

    # 2. Titre et artiste identiques, durée acceptée (longue traîne comprise).
    identiques = [
        e for e in candidats
        if _titre(e.get("title", "")) == titre and principal in _noms_credites(e)
        and _duree_acceptee(son, _duree(e))
    ]
    if identiques:
        methode = "titre" if son.duree_reference_s is not None else "longue_traine"
        return _trouvaille(methode, min(identiques, key=lambda e: _ecart(son, e)), son)

    # 3. Titre approché : un artiste en commun, durée à 5 s près de la durée de référence.
    if son.duree_reference_s is not None:
        approches = [
            e for e in candidats
            if _titre_approche(_titre(e.get("title", "")), titre) and nos_artistes & _noms_credites(e)
            and _duree(e) is not None and abs(_duree(e) - son.duree_reference_s) <= MARGE_APPROCHE
        ]
        if approches:
            return _trouvaille("approche", min(approches, key=lambda e: _ecart(son, e)), son)
    return None


def _trouvaille(methode: str, enregistrement: dict, son: SonACherche) -> Trouvaille:
    artistes = []
    for credit in enregistrement.get("artist-credit") or []:
        artiste = credit.get("artist") or {}
        if artiste.get("id") and all(a.id != artiste["id"] for a in artistes):
            artistes.append(ArtisteMB(artiste["id"], artiste.get("name") or credit.get("name") or "",
                                      credit.get("name") or ""))
    return Trouvaille(
        methode=methode,
        recording_id=enregistrement["id"],
        titre=enregistrement.get("title", ""),
        duree_s=_duree(enregistrement),
        date_sortie=enregistrement.get("first-release-date") or None,
        artistes=artistes,
        sortie=choisir_sortie(enregistrement.get("releases") or [], son.album),
    )


def choisir_sortie(sorties: list[dict], album: str | None) -> SortieMB | None:
    """L'album du son : celui de l'historique s'il est dans MusicBrainz, sinon le
    premier album officiel, sans compilation ni bande originale (erreurs connues)."""
    if not sorties:
        return None
    cible = regles.normaliser(album or "")

    def rang(sortie):
        groupe = sortie.get("release-group") or {}
        nom = regles.normaliser(sortie.get("title") or "")
        secondaires = groupe.get("secondary-types") or []
        type_ = groupe.get("primary-type")
        return (
            not (cible and nom == cible),
            bool(secondaires),                                    # compilation, bande originale, live…
            {"Album": 0, "EP": 1, "Single": 2}.get(type_, 3),
            sortie.get("status") != "Official",
            sortie.get("date") or "9999",
        )

    meilleure = min(sorties, key=rang)
    groupe = meilleure.get("release-group") or {}
    return SortieMB(meilleure["id"], groupe.get("id"), meilleure.get("title") or "", meilleure.get("date") or None)
