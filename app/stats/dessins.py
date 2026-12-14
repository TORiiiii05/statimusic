"""Dessin des graphiques de la page Stats, en SVG, côté serveur (lot 5a).

Les pages s'affichent tout de suite, graphiques compris ; un peu de JavaScript
(static/js/stats.js) ajoute seulement les interactions et les animations.
Proportions et couleurs : maquettes de design_v2.md (« Stats générales »).

Unité (filtre du lot 5b) : « temps » (temps d'écoute, par défaut) ou « ecoutes »
(nombre d'écoutes valides). Elle change les valeurs dessinées et leurs libellés.
"""

import math

from app.stats import formats

TEMPS, ECOUTES = "temps", "ecoutes"

# Pas possibles des graduations, en secondes (1 min … 5 000 h).
_PAS = [60, 120, 300, 600, 900, 1200, 1800, 3600, 7200, 3 * 3600, 5 * 3600, 10 * 3600, 20 * 3600, 30 * 3600,
        50 * 3600, 100 * 3600, 200 * 3600, 300 * 3600, 500 * 3600, 1000 * 3600, 2000 * 3600, 5000 * 3600]
_PAS_ECOUTES = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000, 100000, 200000,
                500000, 1000000]
ANNEES_VISIBLES = 5   # bascule Années / Mois : 5 dernières années, 5 derniers mois (prototype validé)
MOIS_VISIBLES = 5
MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
# Couleurs : graphiques en aplats rose, bleu et crème ; palette des graphiques pour la course.
COULEURS_PLATEFORMES = ["var(--rose)", "var(--bleu)", "var(--texte)", "var(--bleu-clair)"]
COULEURS_COURSE = [f"var(--g{i})" for i in range(1, 8)]
# Dégradé de l'horloge (maquette « Horloge ») : du bleu au rose, puis un rose à peine plus clair.
DEGRADE_HORLOGE = ["#2F5BEA", "#405EE6", "#5160E0", "#6463D9", "#7865D1", "#8D66C8", "#A266BE", "#B765B4",
                   "#CA62AA", "#DB5EA1", "#F0609B", "#FC669B", "#FF6FA0"]


def champ(unite: str) -> str:
    """Colonne des valeurs dans les blocs précalculés."""
    return "ecoutes" if unite == ECOUTES else "secondes"


def quantite(valeur: float, unite: str = TEMPS) -> str:
    """« 3 h 25 » ou « 214 écoutes »."""
    return formats.ecoutes(valeur) if unite == ECOUTES else formats.duree(valeur)


def graduations(maximum: float, lignes: int = 3, unite: str = TEMPS) -> tuple[float, list[tuple[float, str]]]:
    """Haut de l'échelle et graduations (valeur, libellé), au plus `lignes` traits."""
    liste = _PAS_ECOUTES if unite == ECOUTES else _PAS
    pas = next((p for p in liste if p * lignes >= maximum), liste[-1])
    nombre = max(1, math.ceil(maximum / pas))
    libelle = formats.nombre if unite == ECOUTES else formats.duree
    return pas * nombre, [(pas * i, libelle(pas * i)) for i in range(1, nombre + 1)]


# --- Écoute au fil du temps ---------------------------------------------------------

BARRES_BASE, BARRES_HAUT = 160, 20


def _echelles(*series: list[int]) -> list[float]:
    """Haut de l'échelle (en secondes) de chaque série de barres, pour que la hauteur
    moyenne des barres soit la même dans chaque série (décidé le 13/12/2026 : passer
    d'Années à Mois ne fait pas croire qu'un mois pèse plus qu'une année), sans
    qu'aucune barre ne dépasse le haut du dessin."""
    rapports = [sum(s) / len(s) / max(s) for s in series if s and max(s) > 0]
    commun = min(rapports, default=1)   # hauteur moyenne commune, en part du dessin
    return [(sum(s) / len(s)) / commun if s and max(s) > 0 else 1 for s in series]


def _barres(valeurs: list[tuple[str, str, str, int]], lien, echelle: float | None = None,
            unite: str = TEMPS) -> dict:
    """Barres pleines, toutes bleues (décidé le 13/12/2026 : aucune mise en avant). valeurs : (clé, libellé, 2e ligne, secondes).
    `echelle` : secondes en haut du dessin (par défaut, la plus haute barre arrondie)."""
    largeur, gauche, base, haut = 350, 52, BARRES_BASE, BARRES_HAUT
    maximum = max((v[3] for v in valeurs), default=0) or 1
    if echelle is None:
        echelle, traits = graduations(maximum, unite=unite)
    else:
        _, traits = graduations(echelle, unite=unite)
        traits = [(v, t) for v, t in traits if v <= echelle * 1.001]
    pas = (largeur - gauche) / max(len(valeurs), 1)
    epaisseur = min(58, pas * 0.64)
    barres = []
    for i, (cle, libelle, ligne2, secondes) in enumerate(valeurs):
        hauteur = (base - haut) * secondes / echelle
        x = gauche + pas * i + (pas - epaisseur) / 2
        barres.append({
            "x": round(x, 1), "y": round(base - hauteur, 1), "largeur": round(epaisseur, 1),
            "hauteur": round(hauteur, 1), "centre": round(x + epaisseur / 2, 1),
            "libelle": libelle, "ligne2": ligne2, "lien": lien(cle),
            "texte": f"{libelle} {ligne2}".strip() + f" : {quantite(secondes, unite)}",
        })
    return {"barres": barres, "traits": [{"y": round(base - (base - haut) * v / echelle, 1), "libelle": t}
                                         for v, t in traits],
            "gauche": gauche, "base": base, "largeur": largeur}


def evolution(lignes: list[dict], lien, libelle_periode, unite: str = TEMPS) -> dict:
    """Barres par année (5 dernières) et par mois (5 derniers, mois sans écoute compris)."""
    par_mois = {}
    for ligne in lignes:
        par_mois[ligne["mois"]] = par_mois.get(ligne["mois"], 0) + ligne[champ(unite)]
    par_annee = {}
    for mois, secondes in par_mois.items():
        par_annee[mois[:4]] = par_annee.get(mois[:4], 0) + secondes
    annees = sorted(par_annee)[-ANNEES_VISIBLES:]

    dernier = max(par_mois)
    a, m = int(dernier[:4]), int(dernier[5:])
    derniers = []
    for _ in range(MOIS_VISIBLES):
        derniers.append(f"{a:04d}-{m:02d}")
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)
    derniers.reverse()
    valeurs_annees = [(an, an, "", par_annee[an]) for an in annees]
    valeurs_mois = [(c, MOIS_COURTS[int(c[5:]) - 1], c[:4], par_mois.get(c, 0)) for c in derniers]
    echelle_annees, echelle_mois = _echelles([v[3] for v in valeurs_annees], [v[3] for v in valeurs_mois])
    # Un mois sans écoute n'a pas de récap : sa barre (vide) ne mène nulle part.
    return {
        "annees": _barres(valeurs_annees, lien, echelle_annees, unite),
        "mois": _barres(valeurs_mois, lambda c: lien(c) if par_mois.get(c) else None, echelle_mois, unite),
    }


# --- Repères de l'axe des abscisses ---------------------------------------------------

REPERES_MAX = 5


def _reperes(etiquettes: list[str], xs: list[float]) -> list[dict]:
    """Début, milieu et fin de l'axe."""
    if not etiquettes:
        return []
    indices = sorted({0, len(etiquettes) // 2, len(etiquettes) - 1})
    ancres = {0: "start", len(etiquettes) - 1: "end"}
    return [{"x": xs[i], "texte": etiquettes[i], "ancre": ancres.get(i, "middle")} for i in indices]


def reperes_dates(dates: list[str], xs: list[float]) -> list[dict]:
    """Repères d'un axe de dates (« 2025-03 » ou « 2025-03-29 »), en mots courts.

    Un mois au plus : les jours (« 1 mai »). Jusqu'à 13 mois : le nom du mois (« janv. »),
    au début de chaque mois. Au-delà : l'année, au début de chaque année. Au plus 5 repères,
    régulièrement espacés (décidé le 13/12/2026 : pas de « 30 déc. » ni de « 01 janv. »).
    """
    if not dates:
        return []
    mois = sorted({d[:7] for d in dates})
    if len(mois) <= 1 and len(dates[0]) == 10:
        etiquettes = [f"{int(d[8:])} {MOIS_COURTS[int(d[5:7]) - 1]}" for d in dates]
        return _reperes(etiquettes, xs)
    par_annee = len(_mois_entre(mois[0], mois[-1])) > 13
    reperes, precedent = [], None
    for i, d in enumerate(dates):
        cle = d[:4] if par_annee else d[:7]
        if cle != precedent:
            texte = d[:4] if par_annee else MOIS_COURTS[int(d[5:7]) - 1]
            reperes.append((xs[i], texte))
            precedent = cle
    # Écart minimal entre deux repères : un premier mois entamé (« mars » le 29) ne colle pas au suivant.
    gauche, droite = xs[0], xs[-1]
    ecart = (droite - gauche) / (REPERES_MAX + 0.5)
    gardes = []
    for x, texte in reperes:
        if not gardes or x - gardes[-1][0] >= ecart:
            gardes.append((x, texte))
    reperes = gardes
    return [{"x": round(x, 1), "texte": t,
             "ancre": "start" if x - gauche < 12 else "end" if droite - x < 12 else "middle"}
            for x, t in reperes]


# --- Temps d'écoute par plateforme ----------------------------------------------------

def _mois_entre(premier: str, dernier: str) -> list[str]:
    a, m = int(premier[:4]), int(premier[5:7])
    fin = (int(dernier[:4]), int(dernier[5:7]))
    liste = []
    while (a, m) <= fin:
        liste.append(f"{a:04d}-{m:02d}")
        a, m = (a, m + 1) if m < 12 else (a + 1, 1)
    return liste


def plateformes(lignes: list[dict], noms: dict[str, str], unite: str = TEMPS) -> dict:
    """Aires empilées mois par mois (page Stats), la plateforme la plus écoutée en bas, avec une
    échelle en heures à gauche et les mois ou les années dessous."""
    par_mois = {}
    for ligne in lignes:
        p = ligne["plateforme"] or "autre"
        par_mois.setdefault(ligne["mois"], {})
        par_mois[ligne["mois"]][p] = par_mois[ligne["mois"]].get(p, 0) + ligne[champ(unite)]
    mois = _mois_entre(min(par_mois), max(par_mois))
    toutes = {p for valeurs in par_mois.values() for p in valeurs}
    series = {p: [par_mois.get(m, {}).get(p, 0) for m in mois] for p in toutes}
    return _aires(mois, series, noms, unite)


def plateformes_detail(bloc: dict, noms: dict[str, str], unite: str = TEMPS) -> dict:
    """Même graphique pour une page détail (lot 5c), au pas de la fiche : jours, semaines ou mois."""
    series = {p or "autre": valeurs[champ(unite)] for p, valeurs in bloc["series"].items()}
    return _aires(bloc["periodes"], series, noms, unite)


def _aires(periodes: list[str], series: dict[str, list[float]], noms: dict[str, str], unite: str) -> dict:
    """Aires empilées : une série de valeurs par plateforme, une valeur par période."""
    largeur, gauche, droite, base, haut = 350, 52, 340, 150, 20
    ordre = sorted(series, key=lambda p: (-sum(series[p]), p))
    seul = len(periodes) == 1
    if seul:   # une seule période : une bande sur toute la largeur
        periodes = periodes * 2
        series = {p: v * 2 for p, v in series.items()}
    xs = [round(gauche + (droite - gauche) * i / (len(periodes) - 1), 1) for i in range(len(periodes))]
    piles = [sum(series[p][i] for p in series) for i in range(len(periodes))]
    echelle, traits = graduations(max(piles, default=0) or 1, unite=unite)

    def y(valeur):
        return round(base - (base - haut) * valeur / echelle, 1)

    aires, dessous = [], [0] * len(periodes)
    for i, p in enumerate(ordre):
        dessus = [d + v for d, v in zip(dessous, series[p])]
        points = [f"{x},{y(v)}" for x, v in zip(xs, dessus)] + [f"{x},{y(v)}" for x, v in zip(reversed(xs), reversed(dessous))]
        aires.append({"points": " ".join(points), "couleur": COULEURS_PLATEFORMES[i % len(COULEURS_PLATEFORMES)],
                      "nom": noms.get(p, p)})
        dessous = dessus
    reperes = reperes_dates(periodes[:1] if seul else periodes, xs[:1] if seul else xs)
    return {"aires": aires, "legende": aires, "base": base, "gauche": gauche, "droite": droite,
            "traits": [{"y": y(v), "libelle": t} for v, t in traits],
            "reperes": reperes, "largeur": largeur}


# --- Course des artistes ----------------------------------------------------------------

NOMBRES_COURSE = (3, 5, 7)


def top_du_moment(artistes: list[dict], nombre: int) -> list[list[int]]:
    """À chaque pas, les indices des `nombre` premiers artistes (temps cumulé, puis clé)."""
    n = len(artistes[0]["cumul"]) if artistes else 0
    tops = []
    for i in range(n):
        presents = [j for j, a in enumerate(artistes) if a["cumul"][i] > 0]
        presents.sort(key=lambda j: (-artistes[j]["cumul"][i], artistes[j]["cle"]))
        tops.append(presents[:nombre])
    return tops


def couleurs_course(tops: list[list[int]], palette: list[str] = COULEURS_COURSE) -> list[dict[int, str]]:
    """Couleur de chaque artiste affiché, à chaque pas (design_v2.md, « Course des artistes ») :
    un artiste garde sa couleur tant qu'il reste dans le top ; celui qui entre prend la couleur
    libre utilisée il y a le plus longtemps, jamais celle d'un artiste affiché ni celle d'un
    artiste qui sort au même pas."""
    derniere = {c: -1 for c in palette}   # pas où la couleur a servi pour la dernière fois
    jamais = {c: True for c in palette}
    actuelles: dict[int, str] = {}
    resultat = []
    for i, top in enumerate(tops):
        sortants = {actuelles[j] for j in actuelles if j not in top}
        gardees = {j: actuelles[j] for j in top if j in actuelles}
        prises = set(gardees.values())
        for j in top:
            if j in gardees:
                continue
            libres = [c for c in palette if c not in prises and c not in sortants] \
                or [c for c in palette if c not in prises]
            # Jamais servie d'abord (dans l'ordre de la palette), puis la plus ancienne.
            couleur = min(libres, key=lambda c: (not jamais[c], derniere[c], palette.index(c)))
            gardees[j] = couleur
            prises.add(couleur)
        for couleur in gardees.values():
            derniere[couleur] = i
            jamais[couleur] = False
        actuelles = gardees
        resultat.append(dict(gardees))
    return resultat


def _segments(tops: list[list[int]], couleurs: list[dict[int, str]], j: int) -> list[tuple[int, int, str]]:
    """Passages d'un artiste dans le top : (premier pas, dernier pas, couleur)."""
    segments = []
    for i, top in enumerate(tops):
        if j not in top:
            continue
        couleur = couleurs[i][j]
        if segments and segments[-1][1] == i - 1 and segments[-1][2] == couleur:
            segments[-1] = (segments[-1][0], i, couleur)
        else:
            segments.append((i, i, couleur))
    return segments


def course(bloc: dict, unite: str = TEMPS) -> dict:
    """Courbes du top du moment pour 3, 5 et 7 artistes ; la photo de chaque artiste suit
    le bout de sa courbe tant qu'il est dans le top."""
    largeur, hauteur, gauche, droite, base, haut = 350, 200, 10, 300, 176, 20
    periodes, artistes = bloc["periodes"], bloc["artistes"]
    n = len(periodes)
    maximum = max((max(a["cumul"]) for a in artistes if a["cumul"]), default=0) or 1
    xs = [gauche + (droite - gauche) * (i / (n - 1) if n > 1 else 1) for i in range(n)]

    def point(j, i):
        return (xs[i], base - (base - haut) * artistes[j]["cumul"][i] / maximum)

    def texte(points):
        return " ".join(f"{round(x, 1)},{round(y, 1)}" for x, y in points)

    vues, photos, etapes = {}, {}, {}
    for nombre in NOMBRES_COURSE:
        tops = top_du_moment(artistes, nombre)
        couleurs = couleurs_course(tops)
        lignes = []
        for j in sorted({j for top in tops for j in top}):
            for debut, fin, couleur in _segments(tops, couleurs, j):
                # La courbe part du pas d'avant : un artiste qui entre arrive de plus bas.
                depart = max(debut - 1, 0)
                points = [point(j, i) for i in range(depart, fin + 1)]
                if n == 1:
                    points = [(gauche, base)] + points
                lignes.append({"couleur": couleur, "points": texte(points)})
                photos.setdefault(j, {})
                photos[j].setdefault(nombre, []).append(
                    f"{round(points[0][0], 1)} {round(points[-1][0], 1)} {couleur}")
        finale = tops[-1] if tops else []
        vues[nombre] = {
            "nombre": nombre, "lignes": lignes,
            "legende": [{"nom": artistes[j]["nom"], "couleur": couleurs[-1][j],
                         "duree": quantite(artistes[j]["cumul"][-1], unite)} for j in finale],
        }
        # Légende de chaque pas, pour qu'elle suive l'animation : [artiste, couleur, durée] dans l'ordre du top.
        etapes[str(nombre)] = [[[j, couleurs[i][j], quantite(artistes[j]["cumul"][i], unite)] for j in top]
                               for i, top in enumerate(tops)]

    liste_photos = []
    for j, par_nombre in sorted(photos.items()):
        courbe = [point(j, i) for i in range(n)]
        if n == 1:
            courbe = [(gauche, base)] + courbe
        fin_x, fin_y = courbe[-1]
        # Position et couleur finales (graphique entier) pour 5 artistes : ce qu'affiche la page sans JavaScript.
        finale5 = par_nombre.get(5, [])
        visible = bool(finale5) and float(finale5[-1].split(" ")[1]) >= round(fin_x, 1)
        liste_photos.append({
            "artiste": artistes[j], "points": texte(courbe),
            "segments": {k: "|".join(v) for k, v in par_nombre.items()},
            "photo_x": round((fin_x + 20) / largeur * 100, 2), "photo_y": round(fin_y / (hauteur + 20) * 100, 2),
            "couleur": finale5[-1].split(" ", 2)[2] if visible else "var(--texte)", "visible": visible,
        })
    donnees = {"xs": [round(x, 1) for x in xs], "noms": [a["nom"] for a in artistes], "etapes": etapes}
    return {"vues": [vues[k] for k in NOMBRES_COURSE], "photos": liste_photos, "donnees": donnees,
            "base": base, "gauche": gauche,
            "droite": droite, "largeur": largeur, "hauteur": hauteur,
            "reperes": reperes_dates(periodes, [round(x, 1) for x in xs]) if n > 1 else []}


# --- Horloge -----------------------------------------------------------------------------

def _hex(couleur: str) -> tuple[int, int, int]:
    return tuple(int(couleur[i:i + 2], 16) for i in (1, 3, 5))


def couleur_horloge(part: float) -> str:
    """Couleur d'une heure selon son temps d'écoute (0 = le moins, 1 = l'heure la plus écoutée).

    Légère courbe en S (pente 4), puis le dégradé de la maquette, mélangé entre ses étapes.
    """
    sigmoide = lambda t: 1 / (1 + math.exp(-4 * (t - 0.5)))  # noqa: E731
    t = (sigmoide(part) - sigmoide(0)) / (sigmoide(1) - sigmoide(0))
    t = min(max(t, 0.0), 1.0) * (len(DEGRADE_HORLOGE) - 1)
    i = min(int(t), len(DEGRADE_HORLOGE) - 2)
    a, b = _hex(DEGRADE_HORLOGE[i]), _hex(DEGRADE_HORLOGE[i + 1])
    f = t - i
    return "#" + "".join(f"{round(x + (y - x) * f):02X}" for x, y in zip(a, b))


CENTRE, RAYON_INTERIEUR, RAYON_EXTERIEUR, RAYON_HEURES = 240, 62, 182, 206


def part_horloge(heure: int, debut: float | None = None, fin: float | None = None,
                 exterieur: float = RAYON_EXTERIEUR) -> str:
    """Chemin SVG d'une part : de `debut` à `fin` (en degrés, 0 = minuit en haut)."""
    debut = heure * 15 if debut is None else debut
    fin = (heure + 1) * 15 if fin is None else fin

    def point(rayon, angle):
        radians = math.radians(angle - 90)
        return f"{CENTRE + rayon * math.cos(radians):.2f},{CENTRE + rayon * math.sin(radians):.2f}"

    return (f"M{point(RAYON_INTERIEUR, debut)} L{point(exterieur, debut)} "
            f"A{exterieur},{exterieur} 0 0 1 {point(exterieur, fin)} "
            f"L{point(RAYON_INTERIEUR, fin)} A{RAYON_INTERIEUR},{RAYON_INTERIEUR} 0 0 0 {point(RAYON_INTERIEUR, debut)} Z")


def horloge(heures: list[dict], unite: str = TEMPS) -> dict | None:
    secondes = [h[champ(unite)] for h in sorted(heures, key=lambda h: h["heure"])]
    total, maximum = sum(secondes), max(secondes, default=0)
    if not total:
        return None
    top = secondes.index(maximum)
    parts = []
    for h, s in enumerate(secondes):
        part = s / total
        parts.append({
            "heure": h, "chemin": part_horloge(h), "couleur": couleur_horloge(s / maximum),
            "part": f"{part * 100:.1f}".replace(".", ",") + f"{formats.ESPACE}%",
            "tranche": f"{h}{formats.ESPACE}h – {(h + 1) % 24}{formats.ESPACE}h",
        })
    return {
        "parts": parts, "ton_heure": f"{top}{formats.ESPACE}h", "degrade": ", ".join(DEGRADE_HORLOGE),
        "centre": CENTRE, "rayon_interieur": RAYON_INTERIEUR, "rayon_exterieur": RAYON_EXTERIEUR,
        "reperes": [
            {"texte": f"0{formats.ESPACE}h", "x": CENTRE, "y": CENTRE - RAYON_HEURES + 4, "ancre": "middle"},
            {"texte": f"6{formats.ESPACE}h", "x": CENTRE + RAYON_HEURES - 6, "y": CENTRE + 5, "ancre": "start"},
            {"texte": f"12{formats.ESPACE}h", "x": CENTRE, "y": CENTRE + RAYON_HEURES + 8, "ancre": "middle"},
            {"texte": f"18{formats.ESPACE}h", "x": CENTRE - RAYON_HEURES + 6, "y": CENTRE + 5, "ancre": "end"},
        ],
    }
