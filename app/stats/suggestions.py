"""Recherche du header : suggestions d'artistes, d'albums et de sons (lot 5c).

Règles décidées avec Jules le 14/12/2026 :
- on cherche dans tout l'historique (classements complets), quelle que soit la période des filtres ;
- le texte tapé doit être le début d'un mot du nom (« lune » trouve « Sous la lune »,
  pas « Fortune ») ; accents, majuscules et ponctuation ignorés (regles.normaliser) ;
- un son est aussi trouvé par le nom d'un de ses artistes (featurings compris) ;
- une seule liste mélangée de 8 résultats au plus, rien si rien ne correspond ;
- ordre : nom qui commence par le texte, puis texte au début d'un autre mot, puis son
  trouvé par son artiste ; à égalité, le plus écouté d'abord ;
- jamais ce qui n'a été entendu que sur YouTube classique : son nom vient d'un titre de vidéo
  (« Vald parle de son album »), sauf pour un compte qui n'a importé que YouTube.
- seuls les éléments qui ont une page détail (identifiant du catalogue) sont proposés.

La recherche se fait dans la base (fonction rechercher_classements, migration 0010) sur
des formes déjà normalisées à l'import (colonnes nom_recherche et artistes_recherche).
`pertinence` est la même règle en Python : pour les tests et la source simulée.
tests/test_recherche_sql.py vérifie que les deux donnent les mêmes résultats (lot 5d).
"""

import unicodedata

from app.historique import regles

NOMBRE = 8
LONGUEUR_MIN = 2
LONGUEUR_MAX = 100
CATEGORIES = ("artiste", "album", "son")
ETIQUETTES = {"artiste": "Artiste", "album": "Album", "son": "Son"}
TABLES = {"album": "albums", "son": "sons"}   # pochettes du catalogue ; photos d'artistes : /images


def texte_cherche(texte: str) -> str:
    """Forme normalisée du texte tapé ; vide s'il est trop court pour chercher."""
    q = regles.normaliser((texte or "")[:LONGUEUR_MAX])
    return q if len(q) >= LONGUEUR_MIN else ""


def formes(nom: str, artistes: list[str]) -> dict:
    """Colonnes rangées avec chaque ligne de classements, pour la recherche."""
    return {"nom_recherche": regles.normaliser(nom),
            "artistes_recherche": " ".join(n for n in (regles.normaliser(a) for a in artistes) if n)}


def pertinence(categorie: str, nom_recherche: str, artistes_recherche: str, q: str) -> int | None:
    """0 : le nom commence par le texte ; 1 : un autre mot du nom ; 2 : un artiste du son. None : rien."""
    if nom_recherche.startswith(q):
        return 0
    if f" {q}" in f" {nom_recherche}":
        return 1
    if categorie == "son" and f" {q}" in f" {artistes_recherche}":
        return 2
    return None


def filtrer(lignes: list[dict], q: str, nombre: int = NOMBRE) -> list[dict]:
    """Même tri que la fonction de la base, sur des lignes de classements (tests)."""
    trouvees = []
    autres = any(not l.get("youtube_seul") for l in lignes)
    for ligne in lignes:
        if autres and ligne.get("youtube_seul"):
            continue
        if ligne["categorie"] not in CATEGORIES or ligne.get("element_id") is None:
            continue
        p = pertinence(ligne["categorie"], ligne.get("nom_recherche", ""), ligne.get("artistes_recherche", ""), q)
        if p is not None:
            trouvees.append({**ligne, "pertinence": p})
    trouvees.sort(key=lambda l: (bool(l.get("youtube_seul")), l["pertinence"], -l["secondes"], l["categorie"],
                                 l["rang"]))
    return trouvees[:nombre]


def segments(texte: str, q: str) -> list[list]:
    """Découpe `texte` pour mettre en rose les lettres tapées : [[morceau, fort], …].

    La correspondance se fait sur la forme normalisée (accents, majuscules et ponctuation
    ignorés), au début d'un mot, puis est ramenée aux lettres d'origine.
    """
    texte = unicodedata.normalize("NFC", texte)
    forme, positions = [], []
    for i, car in enumerate(texte):
        for c in regles.normaliser(car) or " ":
            if c == " " and (not forme or forme[-1] == " "):
                continue
            forme.append(c)
            positions.append(i)
    forme = "".join(forme)
    debut = 0 if forme.startswith(q) else forme.find(f" {q}") + 1
    if not q or (debut == 0 and not forme.startswith(q)):
        return [[texte, False]] if texte else []
    a, b = positions[debut], positions[debut + len(q) - 1] + 1
    return [[t, fort] for t, fort in ((texte[:a], False), (texte[a:b], True), (texte[b:], False)) if t]


def suggerer(source, utilisateur_id: str, texte: str, liens) -> list[dict]:
    """Suggestions prêtes pour le navigateur (affichées sans innerHTML, texte brut seulement)."""
    q = texte_cherche(texte)
    if not q:
        return []
    lignes = source.rechercher(utilisateur_id, q, NOMBRE)
    pochettes = {}
    for categorie, table in TABLES.items():
        ids = [l["element_id"] for l in lignes if l["categorie"] == categorie]
        if ids:
            pochettes[categorie] = source.images(table, "pochette_url", ids)
    resultats = []
    for l in lignes:
        categorie, ident, artistes = l["categorie"], l["element_id"], list(l.get("artistes") or [])
        sous_titre = "" if categorie == "artiste" else (artistes[0] if categorie == "album" and artistes
                                                         else ", ".join(artistes))
        resultats.append({
            "type": categorie,
            "etiquette": ETIQUETTES[categorie],
            "nom": segments(l["nom"], q),
            "artistes": segments(sous_titre, q) if sous_titre else [],
            "adresse": liens("detail", type_=categorie, element=ident),
            "image": pochettes.get(categorie, {}).get(ident),
            "cle_image": f"{categorie}:{ident}",
            "forme": "ronde" if categorie == "artiste" else "carree",
        })
    return resultats
