"""Règles de données communes à toutes les plateformes (cadrage_v2.md).

- Écoute valide : 10 s ou plus réellement écoutées ; en dessous, c'est un skip (seuil passé
  de 30 s à 10 s, décidé le 13/12/2026, lot 5d). Les sons courts écoutés jusqu'au bout sont
  aussi valides : app/stats/vue_defaut.py, ecoutes_valides.
- Le champ artiste peut contenir plusieurs artistes : toujours les séparer.
- Versions d'un même morceau (single, album, remaster) regroupées en un seul son
  (titre nettoyé + artiste principal). Live, remix, versions accélérées : à part.
"""

import re
import unicodedata

SEUIL_ECOUTE_VALIDE = 10  # secondes

# Artistes dont le nom contient une virgule : on ne les coupe pas.
# Liste à compléter quand on en rencontre (le catalogue Deezer aidera plus tard).
ARTISTES_AVEC_VIRGULE = {
    "Tyler, The Creator",
    "Earth, Wind & Fire",
    "Crosby, Stills, Nash & Young",
    "Crosby, Stills & Nash",
    "Emerson, Lake & Palmer",
    "Blood, Sweat & Tears",
    "Peter, Bjorn and John",
    "Me, Myself and I",
}

# Mentions retirées du titre : elles désignent la même chanson.
_MENTIONS_MEME_SON = re.compile(
    r"""^(
        (\d{4}\s+)?remaster(ed)?(\s+\d{4})?(\s+version)?
      | (single|album|radio)\s+(version|edit)
      | radio\s+edit
      | original\s+version
    )$""",
    re.IGNORECASE | re.VERBOSE,
)
_FEAT = re.compile(r"^(feat\.?|ft\.?|featuring|with)\s", re.IGNORECASE)
_ENTRE_PARENTHESES = re.compile(r"\s*[\(\[]([^\)\]]*)[\)\]]")
_FEAT_SANS_PARENTHESES = re.compile(r"\s+(feat\.|ft\.|featuring)\s.*$", re.IGNORECASE)
_SUFFIXE_TIRET = re.compile(r"\s+-\s+([^-]+)$")


def est_valide(secondes: int) -> bool:
    return secondes >= SEUIL_ECOUTE_VALIDE


def separer_artistes(champ: str, exceptions=None) -> list[str]:
    """« Kalo, Mira Sol » → ["Kalo", "Mira Sol"], sans couper « Tyler, The Creator »."""
    if not champ:
        return []
    exceptions = ARTISTES_AVEC_VIRGULE if exceptions is None else exceptions
    texte = champ.strip()
    proteges = {}
    # Seuls les noms avec une virgule risquent d'être coupés ; et seulement s'ils sont dans le
    # champ (test rapide avant l'expression régulière : la liste du catalogue peut être longue).
    en_minuscules = texte.lower()
    utiles = [nom for nom in exceptions if "," in nom and nom.lower() in en_minuscules]
    for i, nom in enumerate(sorted(utiles, key=len, reverse=True)):
        motif = re.compile(r"(?<![^,\s])" + re.escape(nom) + r"(?![^,\s])", re.IGNORECASE)
        if motif.search(texte):
            jeton = f"\x00{i}\x00"
            texte = motif.sub(jeton, texte)
            proteges[jeton] = nom
    artistes = []
    for morceau in texte.split(","):
        morceau = morceau.strip()
        for jeton, nom in proteges.items():
            morceau = morceau.replace(jeton, nom)
        if morceau and morceau not in artistes:
            artistes.append(morceau)
    return artistes


def nettoyer_titre(titre: str) -> str:
    """Titre affiché du son : sans « Remastered », « Single Version », « feat. »…

    « Feu de camp (feat. Mira Sol) » → « Feu de camp » ;
    « Néons (Live) » et « Feu de camp - Remix » restent tels quels.
    """
    if not titre:
        return ""

    def retirer_si_meme_son(correspondance):
        contenu = correspondance.group(1).strip()
        if _MENTIONS_MEME_SON.match(contenu) or _FEAT.match(contenu + " "):
            return ""
        return correspondance.group(0)

    propre = _ENTRE_PARENTHESES.sub(retirer_si_meme_son, titre.strip())
    propre = _FEAT_SANS_PARENTHESES.sub("", propre)
    suffixe = _SUFFIXE_TIRET.search(propre)
    if suffixe and _MENTIONS_MEME_SON.match(suffixe.group(1).strip()):
        propre = propre[: suffixe.start()]
    propre = re.sub(r"\s+", " ", propre).strip()
    return propre or titre.strip()


_FIN_ALPHABET_LATIN = "\u0250"  # au-delà : grec, cyrillique, japonais, coréen…


def normaliser(texte: str) -> str:
    """Forme de comparaison : minuscules, sans ponctuation, sans accents sur les lettres latines.

    Les lettres de tous les alphabets sont gardées (japonais, coréen, cyrillique…) :
    sinon tous les titres écrits dans ces alphabets auraient la même clé, vide.
    Seuls les accents des lettres latines sont retirés (é → e) ; ailleurs ils
    changent le mot (が n'est pas か), donc ils restent.
    """
    lettres = []
    for car in unicodedata.normalize("NFKD", texte):
        if unicodedata.combining(car) and lettres and lettres[-1] < _FIN_ALPHABET_LATIN:
            continue
        lettres.append(car)
    propre = unicodedata.normalize("NFC", "".join(lettres)).casefold()
    return re.sub(r"[\W_]+", " ", propre).strip()


def cle_son(titre: str, champ_artiste: str, exceptions=None) -> str:
    """Clé de regroupement d'un son : titre nettoyé + artiste principal."""
    artistes = separer_artistes(champ_artiste, exceptions)
    principal = artistes[0] if artistes else ""
    return f"{normaliser(nettoyer_titre(titre))}|{normaliser(principal)}"
