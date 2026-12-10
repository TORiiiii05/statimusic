"""Fabrique un petit export Spotify « historique étendu » inventé, au vrai format, pour les tests.

Tout est inventé : artistes, sons, identifiants Spotify, adresses IP (plage 192.0.2.x,
réservée aux exemples). Certains sons sont aussi dans le faux export Deezer, pour tester
la fusion. Valeurs attendues, calculées à la main : spotify_test_attendu.md.

Lancer depuis la racine du projet :
    .venv\\Scripts\\python tests\\donnees\\fabriquer_export_spotify.py
"""

import json
import zipfile
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
FICHIER = DOSSIER / "export_spotify_test.zip"
RACINE = "Spotify Extended Streaming History/"

# Sons : (titre, artiste, album, identifiant Spotify ou None pour un fichier local)
NEONS = ("Néons", "Lune Rousse", "Ville Basse", "0000000000000000000001")          # aussi sur Deezer
FEU = ("Feu de camp (feat. Mira Sol)", "Kalo", "Braises", "0000000000000000000002")  # aussi sur Deezer
BRUME = ("Brume", "Orage Doux", "Ciel Gris", "0000000000000000000003")
PLAGE = ("Plage (with Kalo & DJ Opale)", "Orage Doux", "Ciel Gris", "0000000000000000000004")
DEMO = ("Démo maison", "Orage Doux", None, None)                                     # fichier local

# Écoutes : (n°, fin d'écoute « ts » en UTC, son, millisecondes écoutées).
# Spécial : PODCAST, LIVRE_AUDIO, SANS_INFOS (aucun titre).
PODCAST, LIVRE_AUDIO, SANS_INFOS = "podcast", "livre audio", "sans infos"
FICHIER_A = [
    (1, "2025-03-30T01:09:00Z", NEONS, 240000),    # début 01:05:00, même instant qu'une écoute Deezer
    (2, "2025-04-10T18:03:20Z", BRUME, 200000),
    (3, "2025-04-10T18:03:40Z", PLAGE, 15000),     # skip
    (4, "2025-04-10T18:07:40Z", PLAGE, 240000),
    (5, "2025-04-11T07:20:00Z", PODCAST, 1200000),     # écarté
    (6, "2025-04-12T07:20:00Z", LIVRE_AUDIO, 900000),  # écarté
    (7, "2025-05-02T22:02:00Z", NEONS, 240000),    # début 23:58 le 02/05 à Paris, fin le 03/05
    (8, "2025-05-02T22:05:20Z", BRUME, 200000),
    (9, "2025-05-02T22:05:20Z", BRUME, 200000),    # doublon exact de la n°8
    (10, "2025-06-05T09:03:40Z", FEU, 220000),
    (11, "2025-06-05T09:04:10Z", FEU, 29999),      # 29 s : skip (limite)
    (12, "2025-06-05T09:04:40Z", BRUME, 30000),    # 30 s : valide (limite)
    (13, "2025-06-20T12:02:30Z", DEMO, 150000),    # fichier local : pas d'identifiant Spotify
    (14, "2025-06-21T12:00:00Z", SANS_INFOS, 100000),  # écarté
    (15, "2025-07-01T07:00:00Z", BRUME, 0),        # 0 s
]
FICHIER_B = [
    (16, "2025-06-05T09:03:40Z", FEU, 220000),     # aussi dans le fichier A (n°10) : doublon
    (17, "2025-08-10T20:04:00Z", NEONS, 240000),
    (18, "2025-08-10T20:07:20Z", BRUME, 200500),   # 200,5 s : 200 s, début 20:03:59
    (19, "2025-09-01T10:03:40Z", FEU, 220000),
    (20, "2025-11-15T19:04:00Z", PLAGE, 240000),   # 20:00 le 15/11 à Paris
    (21, "2025-11-15T19:04:10Z", NEONS, 5000),     # skip ; dernière écoute
]
VIDEOS = [(22, "2025-05-05T10:00:00Z", PODCAST, 600000)]   # fichier vidéo : jamais lu


def entree(numero, ts, son, ms):
    """Une ligne, avec tous les champs du vrai format (dont ceux que le site ne lit jamais)."""
    ligne = {
        "ts": ts, "platform": "android", "ms_played": ms, "conn_country": "FR",
        "ip_addr": f"192.0.2.{numero}", "master_metadata_track_name": None,
        "master_metadata_album_artist_name": None, "master_metadata_album_album_name": None,
        "spotify_track_uri": None, "episode_name": None, "episode_show_name": None,
        "spotify_episode_uri": None, "audiobook_title": None, "audiobook_uri": None,
        "audiobook_chapter_uri": None, "audiobook_chapter_title": None,
        "reason_start": "trackdone", "reason_end": "trackdone", "shuffle": False,
        "skipped": ms < 30000, "offline": False, "offline_timestamp": None, "incognito_mode": False,
    }
    if son == PODCAST:
        ligne.update(episode_name="Épisode inventé", episode_show_name="Podcast inventé",
                     spotify_episode_uri="spotify:episode:0000000000000000000009")
    elif son == LIVRE_AUDIO:
        ligne.update(audiobook_title="Livre inventé", audiobook_chapter_title="Chapitre 1",
                     audiobook_uri="spotify:audiobook:0000000000000000000008")
    elif son != SANS_INFOS:
        titre, artiste, album, identifiant = son
        ligne.update(master_metadata_track_name=titre, master_metadata_album_artist_name=artiste,
                     master_metadata_album_album_name=album,
                     spotify_track_uri=f"spotify:track:{identifiant}" if identifiant else None)
    return ligne


def _json(ecoutes):
    return json.dumps([entree(*e) for e in ecoutes], ensure_ascii=False, indent=1)


def fabriquer(fichier: Path = FICHIER) -> Path:
    with zipfile.ZipFile(fichier, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(RACINE, "")
        archive.writestr(RACINE + "Streaming_History_Audio_2025_0.json", _json(FICHIER_A))
        archive.writestr(RACINE + "Streaming_History_Audio_2025_1.json", _json(FICHIER_B))
        archive.writestr(RACINE + "Streaming_History_Video_2025.json", _json(VIDEOS))
        archive.writestr(RACINE + "ReadMeFirst_ExtendedStreamingHistory.pdf", b"%PDF-1.4 faux")
    return fichier


if __name__ == "__main__":
    chemin = fabriquer()
    print(f"Fichier fabriqué : {chemin.name} ({len(FICHIER_A) + len(FICHIER_B)} lignes audio)")
