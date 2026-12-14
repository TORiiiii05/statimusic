# Valeurs attendues du faux export Deezer

Fichier : `export_deezer_test.xlsx`, fabriqué par `fabriquer_export_deezer.py` (les écoutes sont numérotées dans ce script). Tout est inventé.

Valeurs calculées à la main, puis recoupées par un petit calcul indépendant du code du site. Les tests des étapes 2 et 3 vérifient que le site trouve exactement ces chiffres.

## Hypothèses

- **Dates de l'export en UTC** (à confirmer avec ton vrai fichier), affichées dans le fuseau Europe/Paris.
- Écoute valide : 10 s ou plus (seuil passé de 30 s à 10 s au lot 5d, décidé le 13/12/2026 ; valeurs refaites le 14/12/2026). Les écoutes plus courtes (skips) comptent dans le temps, pas dans le nombre d'écoutes, ni pour la date de découverte, ni pour compter un artiste. Seules les n°12 (0 s) et n°38 (5 s) restent des skips.
- Minutes par jour : temps total ÷ jours calendaires, de la première à la dernière écoute (heure de Paris).
- Durées affichées arrondies à l'unité inférieure (42,75 min → « 42 min »). **À valider.**

## Cas piégeux et ce qui doit se passer

| Cas | Écoutes | Attendu |
|---|---|---|
| Doublon exact | n°16 = n°15 | n°16 retirée : 50 lignes dans le fichier, 49 écoutes gardées |
| Même son, 4 versions | « Néons », « Néons (Single Version) », « Néons (Remastered 2025) » regroupés ; « Néons (Live) » à part | 2 sons, pas 4 |
| Remix | « Feu de camp - Remix » | son à part de « Feu de camp » |
| Featuring dans le titre | « Feu de camp (feat. Mira Sol) » | titre nettoyé « Feu de camp » |
| Plusieurs artistes | « Kalo, Mira Sol » ; « Kalo, Mira Sol, DJ Opale » | l'écoute compte en entier pour chaque artiste |
| Virgule dans un nom | « Ciel, Mon Mari » (un seul groupe) | 1 artiste, pas 2 |
| Limite des 10 s | n°21 (10 s) valide ; n°38 (5 s) skip | (avant le lot 5d : n°5, 29 s, skip ; n°6, 30 s, valide) |
| 0 s | n°12 | gardée, compte comme skip |
| Son sans ISRC | « Sans titre » de Mira Sol | gardé, reconnu comme son |
| Passage à l'heure d'été (30/03/2025) | n°4 à 00:30 UTC, n°5 à 00:59 UTC, n°6 à 01:00 UTC | 01:30, 01:59 puis 03:00 à Paris |
| Retour à l'heure d'hiver (26/10/2025) | n°43 à 00:30 UTC, n°44 à 01:30 UTC, même titre | toutes les deux à 02:30 à Paris, **pas un doublon** : 2 écoutes |
| Changement de jour | n°1 (28/03 23:10 UTC), n°22, n°48 (26/10 23:30 UTC) | 29/03, 15/06 et 27/10 à Paris |
| Écoute courte qui fait la découverte | Kalo : n°3 (Escale, 15 s, 29/03 09:04 à Paris) | découverte de Kalo le 29/03 avec Escale (le 30/03 avant le lot 5d). Un skip qui ne fait pas la découverte : tests/test_calculs_vue_defaut.py |
| Même fichier importé deux fois | tout le fichier | aucun chiffre ne change |

## Résumé

| Indicateur | Calcul | Valeur | Affichage |
|---|---|---|---|
| Écoutes gardées | 50 lignes − 1 doublon | 49 | |
| Écoutes valides | 49 − 2 skips (n°12, 38) | 47 | |
| Temps total | somme des 49 écoutes (détail par son ci-dessous) | 8 539 s | 2 h 22 |
| Jours | 29/03/2025 → 27/10/2025 inclus : 3 + 30 + 31 + 30 + 31 + 31 + 30 + 27 | 213 | |
| Par jour | 8 539 s ÷ 213 | 40,09 s | 40 s |
| Artistes | Lune Rousse, Kalo, Mira Sol, Ciel, Mon Mari, DJ Opale | 5 | 5 |
| Sons | Néons, Néons (Live), Marée, Feu de camp, Feu de camp - Remix, Dimanche, Sans titre, Escale | 8 | |

## Sons

| Rang | Son | Écoutes (n°) | Temps | Écoutes valides | Découverte (Paris) |
|---|---|---|---|---|---|
| 1 | Néons (Lune Rousse) | 1, 4, 14, 15, 36, 42, 47 (240 s) ; 24, 26 (240 s, remaster) ; 8, 31 (210 s, single) | 9 × 240 + 2 × 210 = 2 580 s → 43 min | 11 | 29/03/2025 00:10 |
| 2 | Feu de camp (Kalo, Mira Sol) | 9, 20, 28, 34, 43, 44 (220 s) ; 6 (30 s) ; 21 (10 s) | 6 × 220 + 30 + 10 = 1 360 s → 22 min | 8 | 30/03/2025 03:00 |
| 3 | Marée (Lune Rousse) | 2, 18, 25, 35, 41, 48 (200 s) ; 5 (29 s) | 6 × 200 + 29 = 1 229 s → 20 min | 7 | 29/03/2025 09:00 |
| 4 | Dimanche (Ciel, Mon Mari) | 7, 11, 22, 30, 37, 45 (180 s) ; 12 (0 s) | 1 080 s → 18 min | 6 | 30/03/2025 03:05 |
| 5 | Escale (Kalo) | 10, 23, 32, 46 (190 s) ; 3 (15 s) ; 38 (5 s) | 4 × 190 + 20 = 780 s → 13 min | 5 | 29/03/2025 09:04 |
| 6 | Néons (Live) (Lune Rousse) | 19, 49 (300 s) ; 33 (20 s) | 620 s → 10 min | 3 | 19/05/2025 00:00 |
| 7 | Sans titre (Mira Sol) | 13, 27, 40 (150 s) ; 50 (15 s) | 465 s → 7 min | 4 | 20/04/2025 22:00 |
| 8 | Feu de camp - Remix (Kalo, Mira Sol, DJ Opale) | 17, 39 (200 s) ; 29 (25 s) | 425 s → 7 min | 3 | 10/05/2025 09:30 |

Contrôle : 2 580 + 1 360 + 1 229 + 1 080 + 780 + 620 + 465 + 425 = 8 539 s.

## Artistes

| Rang | Artiste | Sons comptés | Temps | Écoutes valides | Découverte (Paris) |
|---|---|---|---|---|---|
| 1 | Lune Rousse | Néons, Néons (Live), Marée | 2 580 + 620 + 1 229 = 4 429 s → 1 h 13 | 21 | 29/03/2025 00:10 |
| 2 | Kalo | Feu de camp, Remix, Escale | 1 360 + 425 + 780 = 2 565 s → 42 min | 16 | 29/03/2025 09:04 |
| 3 | Mira Sol | Feu de camp, Remix, Sans titre | 1 360 + 425 + 465 = 2 250 s → 37 min | 15 | 30/03/2025 03:00 |
| 4 | Ciel, Mon Mari | Dimanche | 1 080 s → 18 min | 6 | 30/03/2025 03:05 |
| 5 | DJ Opale | Remix | 425 s → 7 min | 3 | 10/05/2025 09:30 |

## Albums

Un album = titre de l'album + artiste principal (le premier crédité). Les versions d'un même son restent rattachées à leur propre album.

| Rang | Album | Calcul | Temps | Écoutes valides | Découverte (Paris) |
|---|---|---|---|---|---|
| 1 | Ville Basse (Lune Rousse) | Néons 7 × 240 + Marée 1 229 | 2 909 s → 48 min | 14 | 29/03/2025 00:10 |
| 2 | Braises (Kalo) | Feu de camp 1 360 + Escale 780 | 2 140 s → 35 min | 13 | 29/03/2025 09:04 |
| 3 | Le Salon (Ciel, Mon Mari) | Dimanche | 1 080 s → 18 min | 6 | 30/03/2025 03:05 |
| 4 | Live à la Cigale (Lune Rousse) | | 620 s | 3 | 19/05/2025 00:00 |
| 5 | Ville Basse (Deluxe) (Lune Rousse) | 2 × 240 | 480 s | 2 | 20/06/2025 18:04 |
| 6 | Démos (Mira Sol) | | 465 s | 4 | 20/04/2025 22:00 |
| 7 | Feu de camp (Remixes) (Kalo) | | 425 s | 3 | 10/05/2025 09:30 |
| 8 | Néons - Single (Lune Rousse) | 2 × 210 | 420 s | 2 | 05/04/2025 20:00 |

## Lot 5a : graphiques, skips et récaps

Valeurs vérifiées par tests/test_graphiques.py. Heures et jours dans le fuseau de Paris. Le temps compte toutes les écoutes (skips compris) ; « écoutes » = écoutes valides (10 s ou plus).

### Écoute au fil du temps (par mois, Deezer)

| Mois | Temps | Écoutes |
|---|---|---|
| 2025-03 | 934 s | 7 |
| 2025-04 | 965 s | 6 |
| 2025-05 | 1 180 s | 5 |
| 2025-06 | 840 s | 5 |
| 2025-07 | 1 015 s | 6 |
| 2025-08 | 1 140 s | 6 |
| 2025-09 | 775 s | 4 |
| 2025-10 | 1 690 s | 8 |

Contrôle : total 8 539 s.

### Horloge

0 h : 920 s, 4 écoutes (l'heure la plus écoutée) – 1 h : 269 s, 2 écoutes (n°4 et n°5 : 29 s, valide depuis le seuil des 10 s) – 2 h : 620 s, 3 écoutes (n°43 et n°44 à 02:30) – 20 h : 825 s, 4 écoutes – de 4 h à 8 h : rien. Total des 24 heures : 8 539 s.

### Les plus skippés

Lancements = écoutes valides + skips. Taux calculé seulement à partir de 10 lancements et d'au moins 1 skip.

| Rang | Artiste | Lancements | Skips | Taux |
|---|---|---|---|---|
| 1 | Kalo | 17 | 1 (n°38) | 5,9 % (affiché 6 %) |

Mira Sol (15 lancements) et Lune Rousse (21) n'ont plus de skip ; Ciel, Mon Mari (n°12, 0 s) n'a que 7 lancements.

Sons : aucun (Néons a 11 lancements et aucun skip ; les autres sons ont moins de 10 lancements).

### Récap de mai 2025

1 180 s sur 19 jours (du 01/05 au 19/05, première et dernière écoute du mois), 4 artistes, 5 écoutes.

- Sons : Néons 480 s (2 écoutes), Néons (Live) 300 s, Feu de camp - Remix 200 s, Marée 200 s.
- Artistes : Lune Rousse 980 s, puis DJ Opale, Kalo et Mira Sol à 200 s chacun (égalité parfaite : ordre alphabétique).
- Albums : Ville Basse 680 s, Live à la Cigale 300 s, Feu de camp (Remixes) 200 s.
- Course : par jour, du 01/05 au 19/05.

### Récap de 2025

Égal à la vue par défaut : 8 539 s, 213 jours, 5 artistes, 47 écoutes ; mêmes classements.

### Course des artistes

213 jours, donc par semaine (du lundi au dimanche) : 32 semaines, la première commençant au premier jour écouté (samedi 29/03/2025), puis du lundi 31/03/2025 au lundi 27/10/2025. Artistes passés dans le top 7 à un moment (top du moment, design_v2.md), rangés selon leur place finale : Lune Rousse, Kalo, Mira Sol, Ciel, Mon Mari, DJ Opale. Cumul de Lune Rousse : 709 s, 919 s… 4 429 s ; de Kalo : 45 s, 455 s… 2 565 s.

## Lot 5c : pages détail

Valeurs vérifiées par tests/test_details.py. Les tops d'une page détail reprennent les lignes du classement complet (temps, écoutes), renumérotées à partir de 1.

### Lune Rousse (artiste)

- #1 de tes artistes, 4 429 s, 21 écoutes.
- Découverte : 29/03/2025 00:10 (Paris) avec Néons.
- Top titres : Néons 2 580 s, Marée 1 229 s, Néons (Live) 620 s.
- Albums (artiste principale) : Ville Basse 2 909 s, Live à la Cigale 620 s, Ville Basse (Deluxe) 480 s, Néons - Single 420 s.
- Courbe : par semaine, 32 semaines (comme la course), première semaine 709 s, total 4 429 s.
- Mai 2025 seulement : #1, 980 s, courbe par jour (31 jours), découverte inchangée (29/03/2025). Ciel, Mon Mari n'a rien en mai : pas de fiche.

### Kalo et Mira Sol (featurings)

- Kalo : découvert le 29/03/2025 09:04 avec Escale (n°3, 15 s : valide depuis le seuil des 10 s). Titres : Feu de camp 1 360 s, Escale 780 s, Feu de camp - Remix 425 s.
- Mira Sol, créditée sur Feu de camp et le remix : Feu de camp 1 360 s, Sans titre 465 s, Feu de camp - Remix 425 s. Albums : Démos seulement (les autres ont Kalo pour artiste principal).

### Ville Basse (album)

- #1 de tes albums, #1 des albums de Lune Rousse, 2 909 s, 14 écoutes.
- Titres : Néons 1 680 s (7 × 240 s, seulement les écoutes sur cet album), Marée 1 229 s.
- Ville Basse (Deluxe) : #5 de tes albums, #3 des albums de Lune Rousse.

### Feu de camp (son)

- #2 de tes sons, #1 des sons de Kalo, 1 360 s, 8 écoutes ; artistes Kalo et Mira Sol ; album Braises.
- Escale : #5 de tes sons, #2 des sons de Kalo.

### Recommandations « À la même période »

Calculées sur un petit historique inventé (tests/test_details.py, `histoire`), plus lisible que l'export : A écouté les jours 1 à 3 ; B seulement ces jours-là ; C tous les jours (1 à 10) ; D le jour 3 puis du 4 au 9 ; E un seul jour avec A. 100 s par écoute.

| Artiste | Ces jours-là (sans A) | En tout (sans A) | Part ces jours-là | Part habituelle | Proposé ? |
|---|---|---|---|---|---|
| B | 300 s | 300 s | 37,5 % | 14,3 % | oui |
| C | 300 s | 1 000 s | 37,5 % | 47,6 % | non (pas plus que d'habitude) |
| D | 100 s | 700 s | 12,5 % | 33,3 % | non |
| E | 100 s | 100 s | 12,5 % | 4,8 % | non (un seul jour en commun) |

Totaux : 800 s ces jours-là, 2 100 s en tout. Sur la page d'un son, ses artistes et leurs autres sons ne sont jamais proposés.
