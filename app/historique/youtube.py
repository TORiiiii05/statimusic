"""Lecture d'un historique YouTube et YouTube Music (Google Takeout), en continu.

Formats acceptés : le .zip de Google tel quel, ou son fichier « watch-history » seul,
en .html (format proposé par défaut par Takeout) ou en .json. Dans le zip, seul
l'historique des vidéos regardées est lu : historique des recherches, commentaires,
abonnements, etc. ne sont jamais ouverts.

Le fichier n'est jamais chargé en entier : un historique de 7 ans fait 72 Mo en .html,
qui en prendraient bien plus en mémoire une fois lus. Il est lu par morceaux de texte.

Ce que donne la lecture : une ligne « brute » par entrée de l'historique, avec la date,
la plateforme (YouTube ou YouTube Music), l'identifiant de la vidéo, son titre et sa
chaîne. Toutes les entrées sont gardées à ce stade, même les pubs : la durée écoutée
d'une vidéo s'arrête à l'entrée suivante, quelle qu'elle soit (cadrage_v2.md).
`garder` dit si l'entrée peut devenir une écoute (une vraie vidéo, avec un titre).
Le tri musique / pas musique et la durée viennent ensuite (youtube_musique.py).

Heures du .html (vérifié le 10/12/2026 sur un vrai export) : écrites dans le fuseau
du compte Google avec son abréviation (« 19 nov. 2026, 18:01:30 CET »). « CET » y
vaut UTC+1 toute l'année, été compris : certaines entrées donnent aussi l'heure UTC
(« Regardée à 13:02 » pour « 14:02:15 CET » un 27 juin). Le .json donne l'heure UTC.
"""

import html
import io
import json
import re
import zipfile
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from app.historique.erreurs import ExportInvalide
from app.historique.spotify import artistes_avec_featurings

PLATEFORME = "youtube"
PLATEFORME_MUSIC = "youtube_music"
TAILLE_MORCEAU = 5000
TAILLE_LECTURE = 1024 * 1024          # caractères lus à la fois
# Au-delà, ce n'est pas un historique (ou c'est une « bombe zip »). Rien n'est extrait sur
# le disque, et la lecture en continu garde la mémoire basse quelle que soit la taille.
TAILLE_MAX_HISTORIQUE = 600 * 1024 * 1024
TAILLE_MAX_ENTREE = 256 * 1024        # une entrée du .json : quelques centaines d'octets
TAILLE_MAX_SANS_ENTREE = 10 * 1024 * 1024   # .html : texte lu sans trouver d'entrée complète
NB_MAX_FICHIERS = 5000

MESSAGE_INVALIDE = "Ce fichier ne ressemble pas à un historique YouTube."
MESSAGE_SANS_HISTORIQUE = (
    "Ce zip de Google ne contient pas ton historique YouTube. Dans Takeout, "
    "coche « YouTube et YouTube Music », avec « historique » dedans."
)
MESSAGE_LANGUE = (
    "On n'arrive pas à lire les dates de ce fichier (langue pas encore prise en charge). "
    "Refais l'export Takeout en choisissant le format JSON pour l'historique : "
    "il marche dans toutes les langues."
)

_HISTORIQUE = re.compile(r"^watch-history\.(html|json)$", re.IGNORECASE)
_ID_VIDEO = re.compile(r"[?&]v=([\w-]{11})")
SCHEMA_BRUT = pa.schema([
    ("date_utc", pa.timestamp("s", tz="UTC")),
    ("plateforme", pa.string()),
    ("video_id", pa.string()),
    ("titre_video", pa.string()),
    ("chaine", pa.string()),
    ("garder", pa.bool_()),
])
COLONNES_BRUT = SCHEMA_BRUT.names


# Dates du .html ------------------------------------------------------------

_MOIS = {
    # français
    "janv": 1, "janvier": 1, "févr": 2, "fevr": 2, "février": 2, "mars": 3, "avr": 4, "avril": 4,
    "mai": 5, "juin": 6, "juil": 7, "juillet": 7, "août": 8, "aout": 8, "sept": 9, "septembre": 9,
    "oct": 10, "octobre": 10, "nov": 11, "novembre": 11, "déc": 12, "dec": 12, "décembre": 12,
    # anglais
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4,
    "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9,
    "september": 9, "october": 10, "november": 11, "december": 12,
}
# Abréviations de fuseau qu'écrit Google, en heures par rapport à UTC.
_FUSEAUX = {
    "UTC": 0, "GMT": 0, "WET": 0, "WEST": 1, "BST": 1, "CET": 1, "CEST": 2, "EET": 2, "EEST": 3,
    "MSK": 3, "IST": 5.5, "JST": 9, "KST": 9, "AEST": 10, "AEDT": 11, "NZST": 12, "NZDT": 13,
    "AST": -4, "ADT": -3, "EST": -5, "EDT": -4, "CST": -6, "CDT": -5, "MST": -7, "MDT": -6,
    "PST": -8, "PDT": -7, "AKST": -9, "AKDT": -8, "HST": -10,
}
_DATE = re.compile(
    r"^(?:(?P<j1>\d{1,2})\s+(?P<m1>[^\W\d_]+)\.?\s+(?P<a1>\d{4})"       # 19 nov. 2026 / 19 Nov 2026
    r"|(?P<m2>[^\W\d_]+)\.?\s+(?P<j2>\d{1,2}),\s+(?P<a2>\d{4})),?\s+"    # Nov 19, 2026
    r"(?P<h>\d{1,2}):(?P<mi>\d{2}):(?P<s>\d{2})\s*(?P<ampm>[AaPp]\.?[Mm]\.?)?\s+"
    r"(?P<fuseau>[A-Z]{2,5}|(?:UTC|GMT)[+-]\d{1,2}(?::?\d{2})?)$"
)
_DECALAGE = re.compile(r"^(?:UTC|GMT)([+-])(\d{1,2})(?::?(\d{2}))?$")


def _decalage(fuseau: str) -> timedelta | None:
    if fuseau in _FUSEAUX:
        return timedelta(hours=_FUSEAUX[fuseau])
    trouve = _DECALAGE.match(fuseau)
    if not trouve:
        return None
    signe = 1 if trouve.group(1) == "+" else -1
    return signe * timedelta(hours=int(trouve.group(2)), minutes=int(trouve.group(3) or 0))


def lire_date(texte: str) -> datetime | None:
    """« 19 nov. 2026, 18:01:30 CET » ou « Nov 19, 2026, 6:01:30 PM CET » → instant UTC."""
    trouve = _DATE.match(" ".join(texte.split()))
    if not trouve:
        return None
    jour = trouve.group("j1") or trouve.group("j2")
    mois = _MOIS.get((trouve.group("m1") or trouve.group("m2")).lower())
    annee = trouve.group("a1") or trouve.group("a2")
    decalage = _decalage(trouve.group("fuseau"))
    if mois is None or decalage is None:
        return None
    heure = int(trouve.group("h"))
    if trouve.group("ampm"):
        apres_midi = trouve.group("ampm")[0].lower() == "p"
        heure = heure % 12 + (12 if apres_midi else 0)
    try:
        locale = datetime(int(annee), mois, int(jour), heure, int(trouve.group("mi")), int(trouve.group("s")))
    except ValueError:
        return None
    return (locale - decalage).replace(tzinfo=timezone.utc)


# Entrées -------------------------------------------------------------------

def _espaces(texte: str) -> str:
    return " ".join(texte.split())


def _id_video(adresse: str) -> str | None:
    if "youtube.com/watch" not in adresse:
        return None
    trouve = _ID_VIDEO.search(adresse)
    return trouve.group(1) if trouve else None


def _plateforme(entete: str, adresse: str) -> str:
    if _espaces(entete).lower() == "youtube music" or "music.youtube.com" in adresse:
        return PLATEFORME_MUSIC
    return PLATEFORME


def _entree(date: datetime, plateforme: str, video_id: str | None, titre: str, chaine: str,
            pub: bool) -> tuple:
    titre, chaine = _espaces(titre), _espaces(chaine)
    # Vidéo supprimée depuis : Google écrit son adresse à la place du titre.
    sans_titre = not titre or titre.startswith(("http://", "https://"))
    garder = bool(video_id) and not pub and not sans_titre
    return (date.replace(microsecond=0), plateforme, video_id or "", titre, chaine, garder)


_CELLULE = '<div class="outer-cell'
_ENTETE = re.compile(r'mdl-typography--title">(.*?)<br', re.S)
_CORPS = re.compile(r'mdl-typography--body-1">(.*?)</div>', re.S)
_LEGENDE = re.compile(r'mdl-typography--caption">(.*?)</div>', re.S)
_LIEN = re.compile(r'<a href="([^"]*)">(.*?)</a>', re.S)
_BALISE = re.compile(r"<[^>]+>")


def _entree_html(cellule: str) -> tuple | None:
    """Une entrée du .html, ou None (pas d'entrée, ou date illisible : voir `lire_html`)."""
    corps = _CORPS.search(cellule)
    if not corps:
        return None
    morceaux = [html.unescape(_BALISE.sub("", m)).strip() for m in corps.group(1).split("<br>")]
    morceaux = [m for m in morceaux if m]
    if not morceaux:
        return None
    date = lire_date(morceaux[-1])
    if date is None:
        return False   # entrée bien là, mais date illisible
    entete = _ENTETE.search(cellule)
    liens = _LIEN.findall(corps.group(1))
    adresse, titre = (html.unescape(liens[0][0]), html.unescape(_BALISE.sub("", liens[0][1]))) if liens else ("", "")
    chaine = html.unescape(_BALISE.sub("", liens[1][1])) if len(liens) > 1 and "/channel/" in liens[1][0] else ""
    legende = _LEGENDE.search(cellule)
    # Une pub a une rubrique de plus dans sa légende (« Informations détaillées : Des annonces
    # Google », « Details: From Google Ads ») : on compte les rubriques, quelle que soit la langue.
    pub = bool(legende) and legende.group(1).count("<b>") >= 3
    return _entree(date, _plateforme(html.unescape(entete.group(1)) if entete else "", adresse),
                   _id_video(adresse), titre, chaine, pub)


def lire_html(texte: io.TextIOBase) -> Iterator[tuple]:
    """Entrées d'un watch-history.html, lu par morceaux de texte."""
    reste = ""
    tete = True   # le début du fichier, avant la première entrée (styles de la page)
    vues = illisibles = 0
    while True:
        bloc = texte.read(TAILLE_LECTURE)
        reste += bloc
        cellules = reste.split(_CELLULE)
        # La dernière cellule peut être coupée en deux : on la garde pour le tour suivant.
        reste = cellules.pop() if bloc else ""
        if tete and (len(cellules) > 1 or not bloc):
            cellules, tete = cellules[1:], False
        elif tete:
            reste, cellules = _CELLULE.join(cellules + [reste]), []
        for cellule in cellules:
            entree = _entree_html(cellule)
            if entree is False:
                illisibles += 1
                if illisibles >= 20 and illisibles > vues:
                    raise ExportInvalide(MESSAGE_LANGUE)
            elif entree is not None:
                vues += 1
                yield entree
        if not bloc:
            break
        if len(reste) > TAILLE_MAX_SANS_ENTREE:
            raise ExportInvalide(MESSAGE_INVALIDE)   # aucune entrée dans 10 Mo : pas un historique
    if vues == 0:
        raise ExportInvalide(MESSAGE_LANGUE if illisibles else MESSAGE_INVALIDE)


# Préfixe du titre dans le .json (« Watched X », « Vous avez regardé X »), selon la langue.
_PREFIXES_JSON = ("Watched ", "Viewed ", "Vous avez regardé ", "Vous avez consulté ", "Has visto ", "Hai guardato ", "Você assistiu a ",
                  "Assistiu a ", "Je hebt ", "Obejrzano: ")
_SUFFIXES_JSON = (" angesehen", " bekeken")


def _titre_json(titre: str) -> str:
    titre = _espaces(titre)
    for prefixe in _PREFIXES_JSON:
        if titre.startswith(prefixe):
            return titre[len(prefixe):]
    for suffixe in _SUFFIXES_JSON:
        if titre.endswith(suffixe):
            return titre[: -len(suffixe)]
    return titre


def _entree_json(objet) -> tuple | None:
    if not isinstance(objet, dict):
        return None
    try:
        date = datetime.fromisoformat(str(objet.get("time", "")).replace("Z", "+00:00"))
    except ValueError:
        return None
    date = date.replace(tzinfo=timezone.utc) if date.tzinfo is None else date.astimezone(timezone.utc)
    adresse = str(objet.get("titleUrl") or "")
    sous_titres = objet.get("subtitles") if isinstance(objet.get("subtitles"), list) else []
    chaine = next((str(s.get("name") or "") for s in sous_titres if isinstance(s, dict)), "")
    return _entree(date, _plateforme(str(objet.get("header") or ""), adresse), _id_video(adresse),
                   _titre_json(str(objet.get("title") or "")), chaine, bool(objet.get("details")))


def lire_json(texte: io.TextIOBase) -> Iterator[tuple]:
    """Entrées d'un watch-history.json (une liste d'objets), décodées une à une."""
    decodeur = json.JSONDecoder()
    tampon, position, debut, fin_fichier = "", 0, True, False
    vues = 0

    def remplir() -> bool:
        nonlocal tampon, position, fin_fichier
        bloc = texte.read(TAILLE_LECTURE)
        if not bloc:
            fin_fichier = True
            return False
        tampon = tampon[position:] + bloc
        position = 0
        return True

    def sauter_blancs() -> None:
        nonlocal position
        while True:
            while position < len(tampon) and tampon[position] in " \t\r\n,﻿":
                position += 1
            if position < len(tampon) or not remplir():
                return

    sauter_blancs()
    if position >= len(tampon) or tampon[position] != "[":
        raise ExportInvalide(MESSAGE_INVALIDE)
    position += 1
    while True:
        sauter_blancs()
        if position >= len(tampon):
            raise ExportInvalide(MESSAGE_INVALIDE)   # liste jamais fermée
        if tampon[position] == "]":
            break
        try:
            objet, suite = decodeur.raw_decode(tampon, position)
        except json.JSONDecodeError as erreur:
            if len(tampon) - position > TAILLE_MAX_ENTREE or (not remplir() and fin_fichier):
                raise ExportInvalide(MESSAGE_INVALIDE) from erreur
            continue
        position = suite
        if debut:
            debut = False
            if not isinstance(objet, dict) or "time" not in objet or not ("titleUrl" in objet or "header" in objet):
                raise ExportInvalide(MESSAGE_INVALIDE)
        entree = _entree_json(objet)
        if entree is not None:
            vues += 1
            yield entree
    if vues == 0 and not debut:
        raise ExportInvalide(MESSAGE_INVALIDE)


# Fichiers ------------------------------------------------------------------

class _Borne(io.RawIOBase):
    """Lit un flux binaire en refusant d'aller au-delà de TAILLE_MAX_HISTORIQUE."""

    def __init__(self, flux):
        self.flux, self.lus = flux, 0

    def readable(self):
        return True

    def readinto(self, tampon):
        donnees = self.flux.read(len(tampon))
        self.lus += len(donnees)
        if self.lus > TAILLE_MAX_HISTORIQUE:
            raise ExportInvalide(MESSAGE_INVALIDE)
        tampon[: len(donnees)] = donnees
        return len(donnees)


def _texte(flux) -> io.TextIOWrapper:
    return io.TextIOWrapper(io.BufferedReader(_Borne(flux)), encoding="utf-8", errors="replace")


def _lire_flux(flux, format_: str) -> Iterator[tuple]:
    texte = _texte(flux)
    yield from (lire_json(texte) if format_ == "json" else lire_html(texte))


def nom_historique_dans_zip(noms: list[str]) -> str | None:
    """Le fichier watch-history d'un zip Takeout (le .html d'abord s'il y a les deux)."""
    trouves = [n for n in noms if _HISTORIQUE.match(PurePosixPath(n).name)]
    return min(trouves, key=lambda n: (not n.lower().endswith(".html"), n)) if trouves else None


def entrees(source: Path) -> Iterator[tuple]:
    """Toutes les entrées de l'historique, dans l'ordre du fichier (le plus récent d'abord)."""
    if zipfile.is_zipfile(source):
        try:
            archive = zipfile.ZipFile(source)
        except (zipfile.BadZipFile, OSError) as erreur:
            raise ExportInvalide(MESSAGE_INVALIDE) from erreur
        with archive:
            infos = archive.infolist()
            if len(infos) > NB_MAX_FICHIERS:
                raise ExportInvalide(MESSAGE_INVALIDE)
            nom = nom_historique_dans_zip([i.filename for i in infos if not i.is_dir()])
            if nom is None:
                raise ExportInvalide(MESSAGE_SANS_HISTORIQUE)
            if archive.getinfo(nom).file_size > TAILLE_MAX_HISTORIQUE:
                raise ExportInvalide(MESSAGE_INVALIDE)
            try:
                with archive.open(nom) as flux:
                    yield from _lire_flux(flux, nom.rsplit(".", 1)[1].lower())
            except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, EOFError) as erreur:
                raise ExportInvalide(MESSAGE_INVALIDE) from erreur   # zip abîmé ou chiffré
        return
    with open(source, "rb") as flux:
        debut = flux.read(1024).lstrip(b"\xef\xbb\xbf \t\r\n")
        flux.seek(0)
        yield from _lire_flux(flux, "json" if debut.startswith(b"[") else "html")


def lire_brut(source: Path | str, taille: int = TAILLE_MORCEAU) -> Iterator[pd.DataFrame]:
    """Entrées brutes par morceaux de « taille » lignes (voir SCHEMA_BRUT)."""
    paquet = []
    for entree in entrees(Path(source)):
        paquet.append(entree)
        if len(paquet) >= taille:
            yield vers_tableau_brut(paquet)
            paquet = []
    if paquet:
        yield vers_tableau_brut(paquet)


def vers_tableau_brut(paquet: list[tuple]) -> pd.DataFrame:
    tableau = pd.DataFrame(paquet, columns=COLONNES_BRUT)
    tableau["date_utc"] = pd.to_datetime(tableau["date_utc"], utc=True).astype("datetime64[s, UTC]")
    tableau["garder"] = tableau["garder"].astype(bool)
    return tableau


def brut_en_octets(tableau: pd.DataFrame) -> bytes:
    tampon = io.BytesIO()
    pq.write_table(pa.Table.from_pandas(tableau[COLONNES_BRUT], schema=SCHEMA_BRUT, preserve_index=False),
                   tampon, compression="zstd")
    return tampon.getvalue()


def brut_depuis_octets(contenu: bytes) -> pd.DataFrame:
    return pq.read_table(io.BytesIO(contenu)).to_pandas()


# Artiste et titre d'une vidéo ----------------------------------------------

_TOPIC = re.compile(r"\s+-\s+Topic$", re.IGNORECASE)
_VEVO = re.compile(r"\s*VEVO$", re.IGNORECASE)
# Mentions propres à YouTube, qui ne changent pas le son. Live, remix, sped up, etc. restent.
_BRUIT = (
    r"(?:(?:official|officiel(?:le)?)\s+)?(?:music\s+|hd\s+|4k\s+)?"
    r"(?:video|vid[ée]o|clip|audio|lyrics?|lyric\s+video|visuali[sz]er|music\s+video)"
    r"(?:\s+(?:officiel(?:le)?|official))?(?:\s+(?:hd|4k|hq))?"
    r"|paroles?|lyrics?|audio|hd|hq|4k|mv|m/v|clip|official|officiel"
)
_BRUIT_ENTRE_PARENTHESES = re.compile(r"\s*[\(\[]\s*(?:" + _BRUIT + r")\s*[\)\]]", re.IGNORECASE)
_BARRE = re.compile(r"\s+[|｜].*$")
_TIRET = re.compile(r"\s+[-–—]\s+")
_FEAT_ARTISTE = re.compile(r"\s+(?:feat\.?|ft\.?|featuring)\s+", re.IGNORECASE)
# « Vald x Porco Rosso - Aulnay sous bois » : collaboration, courante dans les titres de vidéos
# (décidé le 14/12/2026). Seulement un « x » entouré d'espaces, dans un titre découpé au tiret.
_X_ARTISTES = re.compile(r"\s+[xX×]\s+")


def est_topic(chaine: str) -> bool:
    return bool(_TOPIC.search(chaine or ""))


def nom_de_chaine(chaine: str) -> str:
    """« Orage Doux - Topic » → « Orage Doux » ; « KaloVEVO » → « Kalo »."""
    return _VEVO.sub("", _TOPIC.sub("", chaine or "")).strip()


def nettoyer_titre_video(titre: str) -> str:
    """Retire « (Official Video) », « [Clip officiel] », « | Lyrics »… sans toucher au reste."""
    propre = _BRUIT_ENTRE_PARENTHESES.sub("", titre or "")
    propre = _BARRE.sub("", propre)
    return " ".join(propre.split()) or " ".join((titre or "").split())


def noms_avec_x(exceptions) -> list[str]:
    """Noms d'artistes protégés qui contiennent un « x » entouré d'espaces, les plus longs d'abord."""
    return sorted((n for n in (exceptions or ()) if _X_ARTISTES.search(n)), key=len, reverse=True)


def _separer_x(texte: str, proteges: list[str]) -> str:
    """« A x B » → « A, B », sauf dans un nom protégé (catalogue ou liste fixe, lot 5d)."""
    jetons = {}
    for i, nom in enumerate(proteges):
        motif = re.compile(r"(?<!\S)" + re.escape(nom) + r"(?!\S)", re.IGNORECASE)
        if motif.search(texte):
            jeton = f"\x00{i}\x00"
            texte = motif.sub(jeton, texte)
            jetons[jeton] = nom
    texte = _X_ARTISTES.sub(", ", texte)
    for jeton, nom in jetons.items():
        texte = texte.replace(jeton, nom)
    return texte


def artiste_et_titre(titre_video: str, chaine: str, proteges: list[str] = ()) -> tuple[str, str]:
    """(champ artiste, titre) d'un son écouté sur YouTube.

    - chaîne « Artiste - Topic » (fiches automatiques de YouTube) : la chaîne est l'artiste ;
    - titre « Artiste - Titre (Official Video) » : découpé au premier tiret ; « A x B » : deux artistes,
      sauf si « A x B » est un nom protégé (`proteges` : noms_avec_x des exceptions) ;
    - sinon : le titre de la vidéo et le nom de la chaîne (règle « sons non reconnus »).
    Les « feat. » de l'artiste ou du titre s'ajoutent au champ artiste, séparés aux virgules.
    """
    if est_topic(chaine):
        artiste, titre = nom_de_chaine(chaine), " ".join(titre_video.split())
    else:
        propre = nettoyer_titre_video(titre_video)
        morceaux = _TIRET.split(propre, maxsplit=1)
        if len(morceaux) == 2 and morceaux[0].strip() and morceaux[1].strip():
            artiste, titre = _separer_x(morceaux[0].strip(), proteges), morceaux[1].strip()
        else:
            artiste, titre = nom_de_chaine(chaine), propre
    artiste = ", ".join(a.strip() for a in _FEAT_ARTISTE.split(artiste) if a.strip())
    return artistes_avec_featurings(artiste, titre), titre
