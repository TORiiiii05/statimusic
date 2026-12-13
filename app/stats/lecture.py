"""Lecture des résultats précalculés pour les pages de stats (vue par défaut).

Rien n'est calculé à l'affichage : le résumé, les classements et les blocs
(graphiques, skips, récaps) ont été rangés par l'import (étape « precalcul »).
Les pages lisent seulement ce qu'elles montrent, puis les pochettes du catalogue
(Cover Art Archive) ; les autres images sont demandées par le navigateur à /images.

Les résultats viennent d'une « source » : Supabase sur le site, une source
simulée dans les tests (aucune connexion à Supabase). Avec un filtre (lot 5b), la
source est SourceFiltree : les résultats du filtre, gardés dans le cache des filtres.
L'unité (« temps » ou « ecoutes ») change les valeurs affichées.
"""

from dataclasses import dataclass, field
from typing import Protocol

from app.stats import dessins, formats
from app.stats.dessins import ECOUTES, TEMPS

TAILLE_PODIUM = 3
TAILLE_TOP = 50          # Top complet : « Les 50 premiers »
TAILLE_SKIPS_PAGE = 10   # page Les plus skippés
TAILLE_SKIPS_STATS = 5   # aperçu sur la page Stats
RECAPS_VISIBLES = 5      # puis « Voir plus » ajoute 5 éléments à chaque appui

# Catégories des classements : (titre du podium, titre de la page, table du catalogue,
# colonne de l'image, forme). Photos d'artistes : jamais dans le catalogue (Spotify puis
# Deezer, demandées à l'affichage). Mix YouTube : pas dans le catalogue, emplacement gris.
CATEGORIES = {
    "artiste": ("Top artistes", "Artistes", "artistes", None, "ronde"),
    "son": ("Top sons", "Sons", "sons", "pochette_url", "carree"),
    "album": ("Top albums", "Albums", "albums", "pochette_url", "carree"),
    "mix": ("Mix les plus écoutés", "Mix", None, None, "carree"),
}
# Adresses : /stats/top/artistes… (pluriel), catégories des classements au singulier.
PLURIELS = {"artistes": "artiste", "sons": "son", "albums": "album"}
SINGULIERS = {v: k for k, v in PLURIELS.items()}

PLATEFORMES = {"deezer": "Deezer", "spotify": "Spotify", "youtube": "YouTube", "youtube_music": "YouTube Music"}
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre"]
BLOCS_STATS = ["evolution", "horloge", "course", "skips", "recaps"]


class SourceStats(Protocol):
    def resume(self, utilisateur_id: str) -> dict | None: ...
    def podiums(self, utilisateur_id: str, rang_max: int) -> list[dict]:
        """Lignes de classements (toutes catégories) dont le rang va de 1 à rang_max."""
    def classement(self, utilisateur_id: str, categorie: str, rang_max: int) -> list[dict]:
        """Lignes d'une catégorie, rangs 1 à rang_max, dans l'ordre."""
    def blocs(self, utilisateur_id: str, noms: list[str]) -> dict[str, dict]:
        """Contenu des blocs demandés qui existent (graphiques, skips, récaps)."""
    def images(self, table: str, colonne: str, ids: list[int]) -> dict[int, str]:
        """Adresse de l'image de chaque élément du catalogue qui en a une."""
    def ligne_element(self, utilisateur_id: str, categorie: str, element_id: int) -> dict | None:
        """Ligne du classement complet (tout l'historique) d'un élément du catalogue :
        sa clé, pour calculer sa page détail (lot 5c). None : pas dans l'historique."""


# --- Ce que montrent les pages ---------------------------------------------------

@dataclass
class Element:
    """Un artiste, un son, un album ou un mix dans un podium ou une liste."""
    rang: int
    nom: str
    duree: str
    artiste: str | None       # artiste principal d'un son ou d'un album
    image: str | None         # pochette du catalogue ; sinon emplacement gris, rempli par le navigateur
    element: str | None = None  # « artiste:12 » : le navigateur demande l'image à /images
    valeur: str | None = None   # taux de skip (« 18 % »)
    note: str | None = None     # « 4 skips sur 17 lancements »
    compte: str | None = None   # « 4/17 » (aperçu des skips)

    @property
    def rang_texte(self) -> str:
        return f"{self.rang:02d}"

    @property
    def detail(self) -> str:
        """Sous le nom d'un podium : « Vald – 41 h », sinon la durée (ou la note des skips)."""
        if self.artiste:
            return f"{self.artiste} – {self.duree}" if self.duree else self.artiste
        return self.duree or self.note or ""


@dataclass
class Podium:
    titre: str
    forme: str                # « ronde » (artistes) ou « carree » (sons, albums, mix)
    marches: list[Element]
    lien: str | None = None   # « Tout voir »


@dataclass
class Chiffre:
    valeur: str
    legende: str


@dataclass
class Periode:
    cle: str                  # « 2025 » ou « 2025-03 »
    libelle: str              # « 2025 » ou « Mars 2025 »


@dataclass
class Recaps:
    plateformes: str          # « Plateformes : Deezer – Spotify »
    mois: list[Periode]
    annees: list[Periode]


@dataclass
class PageStats:
    chiffres: list[Chiffre]
    podiums: list[Podium]
    unite: str = TEMPS
    evolution: dict | None = None
    course: dict | None = None
    plateformes: dict | None = None
    horloge: dict | None = None
    skips_artistes: list[Element] = field(default_factory=list)
    skips_sons: list[Element] = field(default_factory=list)
    mix: Podium | None = None
    recaps: Recaps | None = None


@dataclass
class PageTop:
    titre: str
    onglets: list[tuple[str, str, bool]]   # (libellé, adresse, actif)
    forme: str
    lignes: list[Element]


@dataclass
class PageRecap:
    periode: Periode
    annee: str
    mois: str | None
    chiffres: list[Chiffre]
    podiums: list[Podium]
    course: dict | None


# --- Petites mises en forme ------------------------------------------------------

def libelle_periode(cle: str) -> str:
    """« 2025 » → « 2025 » ; « 2025-03 » → « Mars 2025 »."""
    if len(cle) == 4:
        return cle
    annee, mois = cle.split("-")
    return f"{MOIS[int(mois) - 1].capitalize()} {annee}"


def texte_plateformes(codes: list[str]) -> str:
    noms = [PLATEFORMES.get(c, c) for c in codes]
    return "Plateformes : " + " – ".join(noms) if noms else ""


def pourcentage(part: float) -> str:
    """0,235 → « 24 % » (arrondi à l'unité la plus proche)."""
    return f"{int(part * 100 + 0.5)}{formats.ESPACE}%"


def _chiffres(resume: dict, unite: str = TEMPS) -> list[Chiffre]:
    if unite == ECOUTES:
        jours = resume.get("jours") or (resume["secondes"] / resume["secondes_par_jour"]
                                        if resume.get("secondes_par_jour") else 1)
        return [
            Chiffre(formats.nombre(resume["nb_ecoutes"]), "écoutes"),
            Chiffre(formats.moyenne(resume["nb_ecoutes"] / jours), "par jour"),
            Chiffre(formats.nombre(resume["nb_artistes"]), "artistes"),
        ]
    return [
        Chiffre(formats.duree(resume["secondes"]), "temps total"),
        Chiffre(formats.duree(resume["secondes_par_jour"]), "par jour"),
        Chiffre(formats.nombre(resume["nb_artistes"]), "artistes"),
    ]


def _artiste(categorie: str, ligne: dict) -> str | None:
    """Artiste principal d'un son ou d'un album (maquette des podiums : « Vald – 41 h »)."""
    artistes = ligne.get("artistes") or []
    return artistes[0] if categorie in ("son", "album") and artistes else None


def _identifiant(ligne: dict):
    """Identifiant du catalogue : « element_id » dans les classements, « element » dans les blocs."""
    return ligne.get("element_id", ligne.get("element"))


def _images(source: SourceStats, categorie: str, lignes: list[dict]) -> dict[int, str]:
    _, _, table, colonne, _ = CATEGORIES[categorie]
    ids = sorted({_identifiant(l) for l in lignes if _identifiant(l) is not None})
    return source.images(table, colonne, ids) if ids and colonne else {}


def _quantite(ligne: dict, unite: str) -> str:
    if unite == ECOUTES and "ecoutes" in ligne:
        return formats.ecoutes(ligne["ecoutes"])
    return formats.duree(ligne["secondes"]) if "secondes" in ligne else ""


def elements(source: SourceStats, categorie: str, lignes: list[dict], note=None, valeur=None,
             compte=None, unite: str = TEMPS) -> list[Element]:
    """Lignes de classement → éléments affichables, avec leur image ou leur emplacement gris."""
    images = _images(source, categorie, lignes)
    resultat = []
    for numero, ligne in enumerate(lignes, start=1):
        ident = _identifiant(ligne)
        demande = f"{categorie}:{ident}" if ident is not None and categorie != "mix" else None
        resultat.append(Element(
            rang=ligne.get("rang", numero),
            nom=ligne["nom"],
            duree=_quantite(ligne, unite),
            artiste=_artiste(categorie, ligne),
            image=images.get(ident),
            element=demande,
            valeur=valeur(ligne) if valeur else None,
            note=note(ligne) if note else None,
            compte=compte(ligne) if compte else None,
        ))
    return resultat


def _podium(source, categorie, lignes, lien=None, titre=None, unite=TEMPS) -> Podium | None:
    haut = sorted(lignes, key=lambda l: l["rang"])[:TAILLE_PODIUM]
    if not haut:
        return None
    titre_podium, _, _, _, forme = CATEGORIES[categorie]
    return Podium(titre or titre_podium, forme, elements(source, categorie, haut, unite=unite), lien)


# --- Page Stats générales ----------------------------------------------------------

def lire(source: SourceStats, utilisateur_id: str | None, liens=None, unite: str = TEMPS) -> PageStats | None:
    """Ce qu'affiche la page Stats. None : aucune écoute (état vide).

    `liens` : fonction (nom, **valeurs) → adresse, pour ne pas dépendre de Flask ici.
    """
    if not utilisateur_id:
        return None
    resume = source.resume(utilisateur_id)
    if resume is None or not resume.get("nb_ecoutes"):
        return None
    liens = liens or (lambda nom, **v: None)

    lignes = source.podiums(utilisateur_id, TAILLE_PODIUM)
    podiums = []
    for categorie in ("artiste", "son", "album"):
        podium = _podium(source, categorie, [l for l in lignes if l["categorie"] == categorie],
                         lien=liens("top", categorie=SINGULIERS[categorie]), unite=unite)
        if podium:
            podiums.append(podium)
    page = PageStats(_chiffres(resume, unite), podiums, unite)
    page.mix = _podium(source, "mix", [l for l in lignes if l["categorie"] == "mix"], lien=liens("mix"),
                       unite=unite)

    blocs = source.blocs(utilisateur_id, BLOCS_STATS)
    if "evolution" in blocs:
        lignes_evolution = blocs["evolution"]["lignes"]
        if lignes_evolution:
            page.evolution = dessins.evolution(lignes_evolution, lambda cle: liens("recap", periode=cle),
                                               libelle_periode, unite)
            page.plateformes = dessins.plateformes(lignes_evolution, PLATEFORMES, unite)
    if "horloge" in blocs:
        page.horloge = dessins.horloge(blocs["horloge"]["heures"], unite)
    if "course" in blocs:
        page.course = course(source, blocs["course"], unite)
    if "skips" in blocs:
        skips = blocs["skips"]
        page.skips_artistes = _skips(source, "artiste", skips["artistes"][:TAILLE_SKIPS_STATS])
        page.skips_sons = _skips(source, "son", skips["sons"][:TAILLE_SKIPS_STATS])
    if "recaps" in blocs:
        r = blocs["recaps"]
        page.recaps = Recaps(texte_plateformes(r["plateformes"]),
                             [Periode(c, libelle_periode(c)) for c in r["mois"]],
                             [Periode(c, libelle_periode(c)) for c in r["annees"]])
    return page


def _skips(source, categorie, lignes) -> list[Element]:
    return elements(source, categorie, lignes,
                    note=lambda l: f"{formats.nombre(l['skips'])} skips sur {formats.nombre(l['lancements'])} lancements",
                    valeur=lambda l: pourcentage(l["taux"]),
                    compte=lambda l: f"{formats.nombre(l['skips'])}/{formats.nombre(l['lancements'])}")


def course(source: SourceStats, bloc: dict, unite: str = TEMPS) -> dict | None:
    """Course des artistes : courbes du top du moment, et photos au bout des courbes."""
    if not bloc.get("artistes"):
        return None
    dessin = dessins.course(bloc, unite)
    photos = elements(source, "artiste", [p["artiste"] for p in dessin["photos"]])
    for p, photo in zip(dessin["photos"], photos):
        p["photo"] = photo
    return dessin


# --- Top complet, mix, skips ------------------------------------------------------

def lire_top(source: SourceStats, utilisateur_id: str, categorie: str, liens, unite: str = TEMPS) -> PageTop:
    lignes = source.classement(utilisateur_id, categorie, TAILLE_TOP)
    onglets = [(CATEGORIES[c][1], liens("top", categorie=SINGULIERS[c]), c == categorie)
               for c in ("artiste", "son", "album")]
    return PageTop("Top complet", onglets, CATEGORIES[categorie][4],
                   elements(source, categorie, lignes, unite=unite))


def lire_mix(source: SourceStats, utilisateur_id: str, unite: str = TEMPS) -> PageTop:
    lignes = source.classement(utilisateur_id, "mix", TAILLE_TOP)
    return PageTop("Mix les plus écoutés", [], "carree", elements(source, "mix", lignes, unite=unite))


def lire_skips(source: SourceStats, utilisateur_id: str, categorie: str, liens) -> PageTop | None:
    blocs = source.blocs(utilisateur_id, ["skips"])
    if "skips" not in blocs:
        return None
    lignes = blocs["skips"][SINGULIERS[categorie]][:TAILLE_SKIPS_PAGE]
    onglets = [(CATEGORIES[c][1], liens("skips", categorie=SINGULIERS[c]), c == categorie) for c in ("artiste", "son")]
    return PageTop("Les plus skippés", onglets, CATEGORIES[categorie][4], _skips(source, categorie, lignes))


# --- Récaps -----------------------------------------------------------------------

def lire_recap(source: SourceStats, utilisateur_id: str, cle: str, liens) -> PageRecap | None:
    blocs = source.blocs(utilisateur_id, [f"recap:{cle}"])
    bloc = blocs.get(f"recap:{cle}")
    if bloc is None:
        return None
    podiums = []
    for categorie in ("artiste", "son", "album"):
        lignes = bloc[SINGULIERS[categorie]]
        podium = _podium(source, categorie, lignes, lien=liens("recap_top", periode=cle,
                                                                categorie=SINGULIERS[categorie]))
        if podium:
            podiums.append(podium)
    annee, _, mois = cle.partition("-")
    return PageRecap(Periode(cle, libelle_periode(cle)), annee, MOIS[int(mois) - 1].capitalize() if mois else None,
                     _chiffres(bloc["resume"]), podiums, course(source, bloc["course"]))


def lire_recap_top(source: SourceStats, utilisateur_id: str, cle: str, categorie: str, liens) -> PageTop | None:
    bloc = source.blocs(utilisateur_id, [f"recap:{cle}"]).get(f"recap:{cle}")
    if bloc is None:
        return None
    onglets = [(CATEGORIES[c][1], liens("recap_top", periode=cle, categorie=SINGULIERS[c]), c == categorie)
               for c in ("artiste", "son", "album")]
    return PageTop(f"Top {libelle_periode(cle)}", onglets, CATEGORIES[categorie][4],
                   elements(source, categorie, bloc[SINGULIERS[categorie]]))


# --- Filtres (lot 5b) ------------------------------------------------------------

class SourceFiltree:
    """Résultats d'un filtre (cache des filtres), lus comme ceux de la vue par défaut.

    Récaps (qui ne suivent jamais les filtres) et images : demandés à la source d'origine.
    """

    def __init__(self, source: SourceStats, contenu: dict):
        self.source = source
        self.contenu = contenu

    def _lignes(self, categorie, rang_max):
        return [dict(l, categorie=categorie) for l in self.contenu.get("classements", {}).get(categorie, [])
                if l["rang"] <= rang_max]

    def resume(self, utilisateur_id):
        return self.contenu.get("resume")

    def podiums(self, utilisateur_id, rang_max):
        return [l for c in CATEGORIES for l in self._lignes(c, rang_max)]

    def classement(self, utilisateur_id, categorie, rang_max):
        return self._lignes(categorie, rang_max)

    def blocs(self, utilisateur_id, noms):
        from app.stats.filtres import BLOCS

        resultat = {n: self.contenu[n] for n in noms if n in BLOCS and self.contenu.get(n) is not None}
        autres = [n for n in noms if n not in BLOCS]
        if autres:
            resultat.update(self.source.blocs(utilisateur_id, autres))
        return resultat

    def images(self, table, colonne, ids):
        return self.source.images(table, colonne, ids)

    def ligne_element(self, utilisateur_id, categorie, element_id):
        return self.source.ligne_element(utilisateur_id, categorie, element_id)


# --- Supabase ---------------------------------------------------------------------

class SourceSupabase:
    """Lecture avec la clé secrète, côté serveur, pour l'utilisateur affiché seulement."""

    def __init__(self, client):
        self.client = client

    def resume(self, utilisateur_id):
        lignes = (self.client.table("resumes").select("secondes,secondes_par_jour,nb_artistes,nb_ecoutes")
                  .eq("utilisateur_id", utilisateur_id).limit(1).execute().data)
        return lignes[0] if lignes else None

    def podiums(self, utilisateur_id, rang_max):
        return (self.client.table("classements").select("categorie,rang,nom,artistes,element_id,secondes")
                .eq("utilisateur_id", utilisateur_id).lte("rang", rang_max)
                .order("categorie").order("rang").execute().data)

    def classement(self, utilisateur_id, categorie, rang_max):
        return (self.client.table("classements").select("categorie,rang,nom,artistes,element_id,secondes")
                .eq("utilisateur_id", utilisateur_id).eq("categorie", categorie).lte("rang", rang_max)
                .order("rang").execute().data)

    def blocs(self, utilisateur_id, noms):
        lignes = (self.client.table("resultats").select("bloc,contenu")
                  .eq("utilisateur_id", utilisateur_id).in_("bloc", noms).execute().data)
        return {ligne["bloc"]: ligne["contenu"] for ligne in lignes}

    def images(self, table, colonne, ids):
        lignes = (self.client.table(table).select(f"id,{colonne}")
                  .in_("id", ids).not_.is_(colonne, "null").execute().data)
        return {ligne["id"]: ligne[colonne] for ligne in lignes}

    def ligne_element(self, utilisateur_id, categorie, element_id):
        lignes = (self.client.table("classements").select("categorie,rang,cle,nom,artistes,element_id")
                  .eq("utilisateur_id", utilisateur_id).eq("categorie", categorie).eq("element_id", element_id)
                  .order("rang").limit(1).execute().data)
        return lignes[0] if lignes else None
