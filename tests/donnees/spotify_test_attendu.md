# Valeurs attendues du faux export Spotify, seul puis avec le faux export Deezer

Fichier : `export_spotify_test.zip`, fabriqué par `fabriquer_export_spotify.py` (les écoutes y sont numérotées). Tout est inventé. Format : « historique de streaming étendu » (deux fichiers audio, un fichier vidéo, un PDF).

Valeurs calculées à la main. Les tests vérifient que le site trouve exactement ces chiffres. Pour Deezer seul, voir `deezer_test_attendu.md`.

## Règles appliquées

- `ts` est l'heure de **fin** d'écoute, en UTC. L'historique garde l'heure de début : `ts` moins la durée écoutée, sans les fractions de seconde.
- Durée : millisecondes ÷ 1 000, arrondi à la seconde inférieure (29 999 ms → 29 s).
- Écartés : podcasts, livres audio, lignes sans titre, fichier vidéo.
- Featurings : les artistes d'un « (feat. …) » ou « (with …) » du titre sont ajoutés après l'artiste de l'export, séparés seulement aux virgules, comme pour Deezer (« feat. Mumford & Sons » reste un seul artiste).

## Cas piégeux et ce qui doit se passer

| Cas | Écoutes | Attendu |
|---|---|---|
| Podcast, livre audio, ligne sans titre | n°5, 6, 14 | écartés à la lecture |
| Fichier vidéo | n°22 | jamais lu |
| Doublon exact dans un fichier | n°9 = n°8 | n°9 retirée |
| Doublon entre les deux fichiers du zip | n°16 = n°10 | n°16 retirée |
| Arrondi et seuil des 10 s | n°11 (29 999 ms → 29 s) valide ; n°21 (5 000 ms) skip | (avant le lot 5d : n°11 skip, n°12 valide) |
| 0 s | n°15 | gardée, compte comme skip |
| Fraction de seconde | n°18 : fin 20:07:20, 200 500 ms | 200 s, début 20:03:59 |
| Écoute à cheval sur minuit | n°7 : fin 22:02 UTC le 02/05 | début 23:58 le 02/05 à Paris |
| Featuring dans le titre | « Feu de camp (feat. Mira Sol) » de Kalo | artistes « Kalo, Mira Sol » : même son que sur Deezer |
| « with » dans le titre | « Plage (with Kalo, DJ Opale) » d'Orage Doux | artistes « Orage Doux, Kalo, DJ Opale » ; titre nettoyé « Plage » |
| Fichier local | n°13 « Démo maison » | gardé, sans identifiant Spotify |
| Même instant sur deux plateformes | Spotify n°1 (Néons) et Deezer n°7 (Dimanche), début 30/03/2025 01:05:00 UTC | 2 écoutes : des plateformes différentes ne se comparent jamais |
| Même son sur deux plateformes | Néons, Feu de camp | un seul son dans les tops |
| Même fichier importé deux fois | tout le zip | aucun chiffre ne change |

## Spotify seul

| Indicateur | Calcul | Valeur |
|---|---|---|
| Écoutes lues | 21 lignes audio − 3 écartées | 18 |
| Doublons | n°9, n°16 | 2 |
| Écoutes gardées | 18 − 2 | 16 |
| Skips | n°15 (0 s), 21 (5 s) | 2 |
| Écoutes valides | 16 − 2 | 14 |
| Temps total | détail par son ci-dessous | 2 469 s |

| Son | Écoutes (n°) | Temps | Valides |
|---|---|---|---|
| Néons (Lune Rousse) | 1, 7, 17 (240 s) ; 21 (5 s) | 725 s | 3 |
| Brume (Orage Doux) | 2, 8, 18 (200 s) ; 12 (30 s) ; 15 (0 s) | 630 s | 4 |
| Plage (Orage Doux, Kalo, DJ Opale) | 4, 20 (240 s) ; 3 (15 s) | 495 s | 3 |
| Feu de camp (Kalo, Mira Sol) | 10, 19 (220 s) ; 11 (29 s) | 469 s | 3 |
| Démo maison (Orage Doux) | 13 (150 s) | 150 s | 1 |

Contrôle : 725 + 630 + 495 + 469 + 150 = 2 469 s.

## Deezer + Spotify : historique fusionné

### Résumé

| Indicateur | Calcul | Valeur | Affichage |
|---|---|---|---|
| Temps total | 8 539 + 2 469 | 11 008 s | 3 h 03 |
| Écoutes valides | 47 + 14 | 61 | |
| Jours | 29/03/2025 → 15/11/2025 inclus : 213 + 4 (28 au 31/10) + 15 | 232 | |
| Par jour | 11 008 ÷ 232 | 47,45 s | 47 s |
| Artistes | Lune Rousse, Kalo, Mira Sol, Orage Doux, Ciel, Mon Mari, DJ Opale | 6 | 6 |
| Sons | 8 de Deezer + Brume, Plage, Démo maison | 11 | |

### Sons

| Rang | Son | Calcul | Temps | Valides |
|---|---|---|---|---|
| 1 | Néons | 2 580 + 725 | 3 305 s | 14 |
| 2 | Feu de camp | 1 360 + 469 | 1 829 s | 11 |
| 3 | Marée | Deezer seul | 1 229 s | 7 |
| 4 | Dimanche | Deezer seul | 1 080 s | 6 |
| 5 | Escale | Deezer seul | 780 s | 5 |
| 6 | Brume | Spotify seul | 630 s | 4 |
| 7 | Néons (Live) | Deezer seul | 620 s | 3 |
| 8 | Plage | Spotify seul | 495 s | 3 |
| 9 | Sans titre | Deezer seul | 465 s | 4 |
| 10 | Feu de camp - Remix | Deezer seul | 425 s | 3 |
| 11 | Démo maison | Spotify seul | 150 s | 1 |

### Artistes

| Rang | Artiste | Calcul | Temps |
|---|---|---|---|
| 1 | Lune Rousse | 4 429 + 725 | 5 154 s |
| 2 | Kalo | 2 565 + Plage 495 + Feu de camp 469 | 3 529 s |
| 3 | Mira Sol | 2 250 + Feu de camp 469 | 2 719 s |
| 4 | Orage Doux | Brume 630 + Plage 495 + Démo maison 150 | 1 275 s |
| 5 | Ciel, Mon Mari | Deezer seul | 1 080 s |
| 6 | DJ Opale | Remix 425 + Plage 495 | 920 s |

### Albums (extrait)

| Album | Calcul | Temps |
|---|---|---|
| Ville Basse (Lune Rousse) | 2 909 + Néons Spotify 725 | 3 634 s |
| Braises (Kalo) | 2 140 + Feu de camp Spotify 469 | 2 609 s |
| Ciel Gris (Orage Doux) | Brume 630 + Plage 495 | 1 125 s |

« Démo maison » n'a pas d'album : il n'entre pas dans les albums.
