# Valeurs attendues du faux export YouTube, seul puis avec les faux exports Deezer et Spotify

Fichiers : `export_youtube_test.zip` (zip Takeout, `watch-history.html` en français) et `export_youtube_test.json` (mêmes entrées, en anglais), fabriqués par `fabriquer_export_youtube.py` (les entrées y sont numérotées). Tout est inventé. Les infos de l'API YouTube sont simulées (`INFOS_API` du même script).

Valeurs calculées à la main. Les tests vérifient que le site trouve exactement ces chiffres.

## Règles appliquées

- Heures du .html : « CET » = UTC+1 toute l'année (ce qu'écrit Takeout, vérifié sur un vrai export). Le .json donne l'heure UTC, avec des millisecondes retirées à la lecture.
- Durée écoutée : le plus petit entre la durée de la vidéo (API) et le temps jusqu'à l'entrée suivante de l'historique, quelle qu'elle soit (pub, vidéo non musicale…). Dernière entrée : la durée de la vidéo.
- Durée inconnue (vidéo absente de l'API) : temps jusqu'à l'entrée suivante, plafonné à 240 s.
- Musique : YouTube Music (sauf podcast) ; chaîne « Topic » ; son déjà au catalogue ; sinon indices (catégorie Musique 2 points, thème musical 2, titre au format musical 1, durée de 1 à 10 min 1 ; musique à partir de 3). Une vidéo reconnue seulement aux indices doit avoir été vue au moins 2 fois dans l'import (décidé le 14/12/2026). Le reste n'est pas enregistré.
- Mix : vidéo musicale de plus de 10 min. Dans le temps total et les écoutes, dans aucun top.
- Artiste et titre : chaîne « Topic » = l'artiste ; sinon « Artiste - Titre (Official Video) » découpé, mentions YouTube retirées ; « feat. » ajoutés aux artistes ; « A x B » avant le tiret = deux artistes (14/12/2026).

## Cas piégeux et ce qui doit se passer

| Cas | Entrées | Attendu |
|---|---|---|
| Pub (rubrique « Informations détaillées ») | n°4 | écartée, mais coupe la n°3 : 20 s |
| Vidéo supprimée (adresse à la place du titre) | n°15 | écartée |
| Publication (« Vous avez consulté ») | n°16 | écartée |
| Vlog, tuto | n°6, 8 | pas de la musique : écartés |
| Podcast sur YouTube Music | n°11 | écarté (40 min, catégorie pas musicale) |
| Mix | n°7 « Lofi pour travailler » (1 h, YouTube Music) | mix, 2 700 s (coupé par la n°8) ; hors des tops |
| Indices seuls, vue une fois | n°5 « Nova Rive - Lumières (Official Audio) » | ignorée (règle du 14/12/2026) |
| Chaîne « Topic » | n°3, 18 Brume ; n°9 Marée ; n°10 Escale | artiste = la chaîne sans « - Topic » |
| Durée inconnue | n°10 Escale (YouTube Music) | 390 s jusqu'à la suivante, plafonnées à 240 s |
| Heure d'été | n°9 : 22:00:00 CET dans le .html | 21:00:00 UTC, comme le .json |
| Doublon exact | n°14 = n°13 | même durée (250 s), n°14 retirée |
| Mentions YouTube | « Néons (Clip officiel) », « [Official Video] », « (Official Audio) » | retirées : même son que sur Deezer et Spotify |
| Chaîne VEVO | « KaloVEVO » | non utilisée : l'artiste vient du titre « Kalo - … » |
| Couche du catalogue | n°12 « Ciel, Mon Mari - Dimanche » (catégorie Divertissement, 2 points) | ignorée seule ; reconnue si Deezer est importé avant (son déjà au catalogue) |
| Même fichier en .html puis en .json | toutes | aucune écoute ajoutée |

## YouTube seul

| Indicateur | Calcul | Valeur |
|---|---|---|
| Entrées lues | n°1 à 19 | 19 |
| Vraies vidéos | 19 − pub, supprimée, publication | 16 |
| Écartées (pas musique) | n°5, 6, 8, 11, 12 | 5 |
| Écoutes de musique | 16 − 5 | 11 |
| Doublons | n°14 | 1 |
| Écoutes gardées | 11 − 1 | 10 |
| Skips | aucun (n°3, 20 s, et n°17, 25 s : valides depuis le seuil des 10 s, lot 5d) | 0 |
| Écoutes valides | 10 (le mix compte) | 10 |
| Temps total | détail ci-dessous | 4 310 s |
| Jours | 12/04/2025 → 02/11/2025 à Paris : 19 + 31 + 30 + 31 + 31 + 30 + 31 + 2 | 205 |
| Couches | YouTube Music 3 (n°7, 9, 10), Topic 2 (n°3, 18), indices 6 (n°1, 2, 13, 14, 17, 19) | |

| Son | Entrées (durée) | Temps | Valides |
|---|---|---|---|
| Néons (Lune Rousse) | 1 (180 s, coupée par la n°2), 13 (250 s), 19 (250 s, dernière) | 680 s | 3 |
| Feu de camp (Kalo, Mira Sol) | 2 (230 s, durée de la vidéo), 17 (25 s) | 255 s | 2 |
| Escale (Kalo) | 10 (240 s, plafond) | 240 s | 1 |
| Brume (Orage Doux) | 3 (20 s), 18 (205 s) | 225 s | 2 |
| Marée (Lune Rousse) | 9 (210 s) | 210 s | 1 |
| *Mix : Lofi pour travailler - 1 heure (Chill Station)* | 7 (2 700 s) | 2 700 s | 1 |

Contrôle : 680 + 255 + 240 + 225 + 210 + 2 700 = 4 310 s.

Artistes : Lune Rousse 890 s, Kalo 495 s, Mira Sol 255 s, Orage Doux 225 s (4). Chill Station n'a que le mix : pas d'artiste. Sons : 5.

## Deezer + Spotify + YouTube (dans cet ordre)

Avec Deezer déjà importé, « Dimanche » est au catalogue : la n°12 devient une écoute (couche du catalogue), 180 s (coupée par la n°13 ; la vidéo dure 185 s). YouTube apporte alors 4 490 s et 11 écoutes valides (Lumières, vue une fois et seulement sur YouTube, reste ignorée).

| Indicateur | Calcul | Valeur |
|---|---|---|
| Temps total | 11 008 + 4 490 | 15 498 s |
| Écoutes valides | 61 + 11 | 72 |
| Jours | inchangés (29/03 → 15/11/2025) | 232 |
| Par jour | 15 498 ÷ 232 | 66,80 s |
| Artistes | les 6 | 6 |
| Sons | les 11 | 11 |

| Rang | Son | Calcul | Temps | Valides |
|---|---|---|---|---|
| 1 | Néons | 3 305 + 680 | 3 985 s | 17 |
| 2 | Feu de camp | 1 829 + 255 | 2 084 s | 13 |
| 3 | Marée | 1 229 + 210 | 1 439 s | 8 |
| 4 | Dimanche | 1 080 + 180 | 1 260 s | 7 |
| 5 | Escale | 780 + 240 | 1 020 s | 6 |
| 6 | Brume | 630 + 225 | 855 s | 6 |
| 7 | Néons (Live) | | 620 s | 3 |
| 8 | Plage | | 495 s | 3 |
| 9 | Sans titre | | 465 s | 4 |
| 10 | Feu de camp - Remix | | 425 s | 3 |
| 11 | Démo maison | | 150 s | 1 |

| Rang | Artiste | Calcul | Temps |
|---|---|---|---|
| 1 | Lune Rousse | 5 154 + 890 | 6 044 s |
| 2 | Kalo | 3 529 + 495 | 4 024 s |
| 3 | Mira Sol | 2 719 + 255 | 2 974 s |
| 4 | Orage Doux | 1 275 + 225 | 1 500 s |
| 5 | Ciel, Mon Mari | 1 080 + 180 | 1 260 s |
| 6 | DJ Opale | | 920 s |

Albums : inchangés (YouTube ne donne pas d'album).
