"""Fabrique un petit export Google Takeout inventé (historique YouTube), au vrai format, pour les tests.

Tout est inventé : vidéos, chaînes, identifiants. Certains sons sont aussi dans les faux
exports Deezer et Spotify, pour tester la fusion. Valeurs attendues, calculées à la
main : youtube_test_attendu.md.

Deux fichiers, avec exactement les mêmes entrées :
- export_youtube_test.zip : le zip de Takeout tel quel, avec watch-history.html en
  français (format proposé par défaut), et d'autres fichiers qui ne doivent jamais être lus ;
- export_youtube_test.json : watch-history.json seul, en anglais (heures UTC).

Les infos que donnerait l'API YouTube pour ces vidéos sont dans INFOS_API (simulée dans
les tests : aucun appel réseau).

Lancer depuis la racine du projet :
    .venv\\Scripts\\python tests\\donnees\\fabriquer_export_youtube.py
"""

import html
import json
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
FICHIER_ZIP = DOSSIER / "export_youtube_test.zip"
FICHIER_JSON = DOSSIER / "export_youtube_test.json"
RACINE = "Takeout/YouTube et YouTube Music/"

# Vidéos : identifiant → (titre, chaîne). Chaîne vide : aucune (pub, vidéo supprimée).
VIDEOS = {
    "neons000001": ("Lune Rousse - Néons (Clip officiel)", "Lune Rousse"),
    "feu00000001": ("Kalo - Feu de camp (feat. Mira Sol) [Official Video]", "KaloVEVO"),
    "brume000001": ("Brume", "Orage Doux - Topic"),
    "maree000001": ("Marée", "Lune Rousse - Topic"),
    "escale00001": ("Escale", "Kalo - Topic"),
    "vlog0000001": ("Ma semaine à Lyon | VLOG", "Julie Voyage"),
    "tuto0000001": ("Réparer un vélo en 5 minutes", "Atelier Vélo"),
    "lofi0000001": ("Lofi pour travailler - 1 heure", "Chill Station"),
    "nova0000001": ("Nova Rive - Lumières (Official Audio)", "Nova Rive"),
    "dimanche001": ("Ciel, Mon Mari - Dimanche", "Les Sessions du Toit"),
    "podcast0001": ("Épisode 12 : la musique et le cerveau", "Podcast Science"),
    "pub00000001": ("Google Ads generated auto-trimmed video", ""),
}
# Ce que dirait l'API : durée (s), catégorie (« 10 » = Musique), thème musical.
# « escale00001 » est absente : vidéo supprimée depuis, l'API ne la connaît plus.
INFOS_API = {
    "neons000001": (250, "10", True),
    "feu00000001": (230, "10", True),
    "brume000001": (205, "10", True),
    "maree000001": (210, "10", True),
    "vlog0000001": (900, "22", False),
    "tuto0000001": (420, "26", False),
    "lofi0000001": (3600, "10", True),
    "nova0000001": (200, "10", False),
    "dimanche001": (185, "24", False),
    "podcast0001": (2400, "27", False),
}

YT, YTM = "YouTube", "YouTube Music"
PUB, SUPPRIMEE, PUBLICATION = "pub", "supprimée", "publication"

# Entrées : (n°, instant UTC, service, vidéo ou cas spécial). Ordre chronologique ici ;
# Takeout les écrit de la plus récente à la plus ancienne.
ENTREES = [
    (1, "2025-04-12 18:00:00", YT, "neons000001"),
    (2, "2025-04-12 18:03:00", YT, "feu00000001"),
    (3, "2025-04-12 18:07:00", YT, "brume000001"),   # coupée par la pub : 20 s
    (4, "2025-04-12 18:07:20", YT, PUB),
    (5, "2025-04-12 18:07:50", YT, "nova0000001"),
    (6, "2025-04-12 18:30:00", YT, "vlog0000001"),
    (7, "2025-04-12 18:45:00", YTM, "lofi0000001"),  # mix (YouTube Music), coupé au bout de 45 min
    (8, "2025-04-12 19:30:00", YT, "tuto0000001"),
    (9, "2025-07-14 21:00:00", YTM, "maree000001"),  # heure d'été : 22:00 CET dans le .html
    (10, "2025-07-14 21:03:30", YTM, "escale00001"),  # durée inconnue : plafond de 4 min
    (11, "2025-07-14 21:10:00", YTM, "podcast0001"),
    (12, "2025-07-14 21:50:00", YT, "dimanche001"),
    (13, "2025-07-14 21:53:00", YT, "neons000001"),
    (14, "2025-07-14 21:53:00", YT, "neons000001"),   # doublon exact de la n°13
    (15, "2025-07-14 21:57:10", YT, SUPPRIMEE),
    (16, "2025-07-14 22:00:00", YT, PUBLICATION),
    (17, "2025-11-02 08:00:00", YT, "feu00000001"),
    (18, "2025-11-02 08:00:25", YT, "brume000001"),
    (19, "2025-11-02 08:04:00", YT, "neons000001"),   # dernière entrée : durée de la vidéo
]

_MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def instant(texte: str) -> datetime:
    return datetime.fromisoformat(texte).replace(tzinfo=timezone.utc)


def adresse(video_id: str, service: str) -> str:
    domaine = "music.youtube.com" if service == YTM else "www.youtube.com"
    return f"https://{domaine}/watch?v={video_id}"


# .html (français) ------------------------------------------------------------

def date_html(moment: datetime) -> str:
    """Comme Takeout : heure du compte avec l'abréviation du fuseau, UTC+1 « CET » toute l'année."""
    locale = moment + timedelta(hours=1)
    return f"{locale.day} {_MOIS[locale.month - 1]} {locale.year}, {locale:%H:%M:%S} CET"


def _cellule(service: str, corps: str, pub: bool = False) -> str:
    legende = "<b>Produits\xa0:</b><br>&emsp;YouTube<br>"
    if pub:
        legende += "<b>Informations détaillées\xa0:</b><br>&emsp;Des annonces Google<br>"
    legende += ("<b>Que fait cette information ici\xa0?</b><br>&emsp;Cette activité a été enregistrée sur "
                "votre compte Google en raison de l'activation des paramètres suivants\xa0:&nbsp;Historique "
                "des vidéos regardées sur YouTube.&nbsp;Vous pouvez contrôler ces paramètres "
                '<a href="https://myaccount.google.com/activitycontrols">ici</a>.')
    entete = service.replace(" ", "\xa0")
    return (
        '<div class="outer-cell mdl-cell mdl-cell--12-col mdl-shadow--2dp"><div class="mdl-grid">'
        f'<div class="header-cell mdl-cell mdl-cell--12-col"><p class="mdl-typography--title">{entete}<br></p></div>'
        f'<div class="content-cell mdl-cell mdl-cell--6-col mdl-typography--body-1">{corps}</div>'
        '<div class="content-cell mdl-cell mdl-cell--6-col mdl-typography--body-1 mdl-typography--text-right"></div>'
        f'<div class="content-cell mdl-cell mdl-cell--12-col mdl-typography--caption">{legende}</div>'
        "</div></div>"
    )


def entree_html(numero: int, moment: str, service: str, video: str) -> str:
    quand = instant(moment)
    date = date_html(quand)
    if video == PUBLICATION:
        corps = ('Vous avez consulté\xa0<a href="https://www.youtube.com/post/UgkxInvente000">Nouveau clip '
                 'vendredi !</a><br><a href="https://www.youtube.com/channel/UCinvente0000000000001">Lune Rousse'
                 f"</a><br>{date}<br>")
        return _cellule(service, corps)
    if video == SUPPRIMEE:
        lien = adresse("supprime001", service)
        return _cellule(service, f'Vous avez regardé\xa0<a href="{lien}">{lien}</a><br>{date}<br>')
    titre, chaine = VIDEOS[video]
    corps = f'Vous avez regardé\xa0<a href="{adresse(video, service)}">{html.escape(titre)}</a><br>'
    if video == "pub00000001":
        corps += f"Regardée à {quand:%H:%M}<br>{date}<br>"
        return _cellule(service, corps, pub=True)
    corps += (f'<a href="https://www.youtube.com/channel/UCinvente{numero:013d}">{html.escape(chaine)}</a><br>'
              f"{date}<br>")
    return _cellule(service, corps)


def _video(entree):
    return "pub00000001" if entree[3] == PUB else entree[3]


def fabriquer_html() -> str:
    styles = "html{color:rgba(0,0,0,.87)}" * 400   # le vrai fichier commence par de longs styles
    cellules = "".join(entree_html(n, m, s, _video((n, m, s, v))) for n, m, s, v in reversed(ENTREES))
    return ("<html><head><title>Mon historique d&#39;activité</title>"
            f'<style type="text/css">{styles}</style></head><body><div class="mdl-grid">'
            f"{cellules}</div></body></html>")


# .json (anglais) -------------------------------------------------------------

def entree_json(numero: int, moment: str, service: str, video: str) -> dict:
    temps = instant(moment).strftime("%Y-%m-%dT%H:%M:%S") + f".{numero * 37 % 1000:03d}Z"
    commun = {"header": service, "products": ["YouTube"], "activityControls": ["YouTube watch history"],
              "time": temps}
    if video == PUBLICATION:
        return {**commun, "title": "Viewed Nouveau clip vendredi !",
                "titleUrl": "https://www.youtube.com/post/UgkxInvente000",
                "subtitles": [{"name": "Lune Rousse", "url": "https://www.youtube.com/channel/UCinvente0000000000001"}]}
    if video == SUPPRIMEE:
        lien = adresse("supprime001", service)
        return {**commun, "title": f"Watched {lien}", "titleUrl": lien}
    titre, chaine = VIDEOS[video]
    ligne = {**commun, "title": f"Watched {titre}", "titleUrl": adresse(video, service)}
    if video == "pub00000001":
        ligne["details"] = [{"name": "From Google Ads"}]
    else:
        ligne["subtitles"] = [{"name": chaine, "url": f"https://www.youtube.com/channel/UCinvente{numero:013d}"}]
    return ligne


def fabriquer_json() -> str:
    return json.dumps([entree_json(n, m, s, _video((n, m, s, v))) for n, m, s, v in reversed(ENTREES)],
                      ensure_ascii=False, indent=2)


def fabriquer(fichier_zip: Path = FICHIER_ZIP, fichier_json: Path = FICHIER_JSON) -> tuple[Path, Path]:
    with zipfile.ZipFile(fichier_zip, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("Takeout/archive_browser.html", "<html>Sommaire de l'archive</html>")
        archive.writestr(RACINE + "historique/watch-history.html", fabriquer_html())
        # Jamais lus par le site (ils feraient échouer les tests s'ils l'étaient).
        archive.writestr(RACINE + "historique/Historique des recherches.html",
                         _cellule(YT, f"Vous avez recherché\xa0<a href=\"https://www.youtube.com/results?"
                                      f"search_query=x\">x</a><br>{date_html(instant('2025-05-01 10:00:00'))}<br>"))
        archive.writestr(RACINE + "abonnements/abonnements.csv", "ID de la chaîne,URL de la chaîne,Titre\n")
    fichier_json.write_text(fabriquer_json(), encoding="utf-8")
    return fichier_zip, fichier_json


if __name__ == "__main__":
    zip_, json_ = fabriquer()
    print(f"Fichiers fabriqués : {zip_.name}, {json_.name} ({len(ENTREES)} entrées)")
