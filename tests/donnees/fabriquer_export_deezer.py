"""Fabrique un petit export Deezer inventé, au vrai format, pour les tests.

Tout est inventé : artistes, sons, ISRC, adresses IP (plage 192.0.2.x,
réservée aux exemples). Les valeurs attendues, calculées à la main, sont dans
deezer_test_attendu.md.

Lancer depuis la racine du projet :
    .venv\\Scripts\\python tests\\donnees\\fabriquer_export_deezer.py
"""

from pathlib import Path

from openpyxl import Workbook

DOSSIER = Path(__file__).resolve().parent
FICHIER = DOSSIER / "export_deezer_test.xlsx"

FEUILLE_HISTORIQUE = "10_listeningHistory"
COLONNES = [
    "Song Title", "Artist", "ISRC", "Album Title", "IP Address",
    "Listening Time", "Platform Name", "Platform Model", "Date",
]

# Sons (titre, artiste(s), album, ISRC)
NEONS = ("Néons", "Lune Rousse", "Ville Basse", "FRZ112500001")
NEONS_SINGLE = ("Néons (Single Version)", "Lune Rousse", "Néons - Single", "FRZ112400001")
NEONS_REMASTER = ("Néons (Remastered 2025)", "Lune Rousse", "Ville Basse (Deluxe)", "FRZ112500101")
NEONS_LIVE = ("Néons (Live)", "Lune Rousse", "Live à la Cigale", "FRZ112500201")
MAREE = ("Marée", "Lune Rousse", "Ville Basse", "FRZ112500002")
FEU = ("Feu de camp (feat. Mira Sol)", "Kalo, Mira Sol", "Braises", "FRZ222500001")
FEU_REMIX = ("Feu de camp - Remix", "Kalo, Mira Sol, DJ Opale", "Feu de camp (Remixes)", "FRZ222500011")
ESCALE = ("Escale", "Kalo", "Braises", "FRZ222500002")
DIMANCHE = ("Dimanche", "Ciel, Mon Mari", "Le Salon", "FRZ332500001")
SANS_TITRE = ("Sans titre", "Mira Sol", "Démos", "")

# Écoutes : (n°, date et heure UTC, son, secondes écoutées).
# Les numéros servent au détail du calcul dans deezer_test_attendu.md.
ECOUTES = [
    (1, "2025-03-28 23:10:00", NEONS, 240),       # 1re écoute : 29/03 à Paris
    (2, "2025-03-29 08:00:00", MAREE, 200),
    (3, "2025-03-29 08:04:00", ESCALE, 15),       # skip
    (4, "2025-03-30 00:30:00", NEONS, 240),       # passage à l'heure d'été
    (5, "2025-03-30 00:59:00", MAREE, 29),        # skip (limite)
    (6, "2025-03-30 01:00:00", FEU, 30),          # valide (limite), 03:00 à Paris
    (7, "2025-03-30 01:05:00", DIMANCHE, 180),
    (8, "2025-04-05 18:00:00", NEONS_SINGLE, 210),
    (9, "2025-04-05 18:04:00", FEU, 220),
    (10, "2025-04-05 18:08:00", ESCALE, 190),
    (11, "2025-04-12 09:00:00", DIMANCHE, 180),
    (12, "2025-04-12 09:03:00", DIMANCHE, 0),     # 0 s
    (13, "2025-04-20 20:00:00", SANS_TITRE, 150),
    (50, "2025-04-20 20:03:00", SANS_TITRE, 15),  # skip
    (14, "2025-05-01 12:00:00", NEONS, 240),
    (15, "2025-05-01 12:04:00", NEONS, 240),
    (16, "2025-05-01 12:04:00", NEONS, 240),      # doublon exact de la n°15
    (17, "2025-05-10 07:30:00", FEU_REMIX, 200),
    (18, "2025-05-10 07:34:00", MAREE, 200),
    (19, "2025-05-18 22:00:00", NEONS_LIVE, 300), # 19/05 à Paris
    (20, "2025-06-01 10:00:00", FEU, 220),
    (21, "2025-06-01 10:04:00", FEU, 10),         # skip
    (22, "2025-06-14 22:30:00", DIMANCHE, 180),   # 15/06 à Paris
    (23, "2025-06-20 16:00:00", ESCALE, 190),
    (24, "2025-06-20 16:04:00", NEONS_REMASTER, 240),
    (25, "2025-07-04 19:00:00", MAREE, 200),
    (26, "2025-07-04 19:04:00", NEONS_REMASTER, 240),
    (27, "2025-07-04 19:08:00", SANS_TITRE, 150),
    (28, "2025-07-14 11:00:00", FEU, 220),
    (29, "2025-07-14 11:04:00", FEU_REMIX, 25),   # skip
    (30, "2025-07-21 21:00:00", DIMANCHE, 180),
    (31, "2025-08-02 15:00:00", NEONS_SINGLE, 210),
    (32, "2025-08-02 15:04:00", ESCALE, 190),
    (49, "2025-08-02 15:08:00", NEONS_LIVE, 300),
    (33, "2025-08-09 09:00:00", NEONS_LIVE, 20),  # skip
    (34, "2025-08-16 17:00:00", FEU, 220),
    (35, "2025-08-23 13:00:00", MAREE, 200),
    (36, "2025-09-03 08:00:00", NEONS, 240),
    (37, "2025-09-03 08:04:00", DIMANCHE, 180),
    (38, "2025-09-12 18:00:00", ESCALE, 5),       # skip
    (39, "2025-09-12 18:01:00", FEU_REMIX, 200),
    (40, "2025-09-20 20:00:00", SANS_TITRE, 150),
    (41, "2025-10-05 10:00:00", MAREE, 200),
    (42, "2025-10-05 10:04:00", NEONS, 240),
    (43, "2025-10-26 00:30:00", FEU, 220),        # 02:30 à Paris (heure d'été)
    (44, "2025-10-26 01:30:00", FEU, 220),        # 02:30 à Paris (heure d'hiver) : pas un doublon
    (45, "2025-10-26 01:35:00", DIMANCHE, 180),
    (46, "2025-10-26 15:00:00", ESCALE, 190),
    (47, "2025-10-26 15:04:00", NEONS, 240),
    (48, "2025-10-26 23:30:00", MAREE, 200),      # dernière écoute : 27/10 à Paris
]

APPAREILS = [("android", "Pixel 7"), ("web", "Firefox"), ("ios", "iPhone 13")]


def fabriquer(fichier: Path = FICHIER) -> Path:
    classeur = Workbook()
    infos = classeur.active
    infos.title = "1_infosCompte"
    infos.append(["Champ", "Valeur"])
    infos.append(["Pseudo", "utilisateur_invente"])
    infos.append(["Pays", "FR"])

    favoris = classeur.create_sheet("4_favoriteSongs")
    favoris.append(["Song Title", "Artist", "ISRC"])
    favoris.append([NEONS[0], NEONS[1], NEONS[3]])

    feuille = classeur.create_sheet(FEUILLE_HISTORIQUE)
    feuille.append(COLONNES)
    # Comme le vrai export : écoutes de la plus récente à la plus ancienne.
    for numero, date, (titre, artiste, album, isrc), secondes in sorted(
        ECOUTES, key=lambda e: e[1], reverse=True
    ):
        plateforme, modele = APPAREILS[numero % len(APPAREILS)]
        # Comme le vrai export : toutes les cases sont du texte, secondes comprises.
        feuille.append([
            titre, artiste, isrc, album, f"192.0.2.{numero}",
            str(secondes), plateforme, modele, date,
        ])

    classeur.save(fichier)
    return fichier


if __name__ == "__main__":
    chemin = fabriquer()
    print(f"Fichier fabriqué : {chemin.name} ({len(ECOUTES)} lignes)")
