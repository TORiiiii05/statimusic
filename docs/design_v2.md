# Statimusic V2 — Design

*Étape 7 du plan de refonte. Relu et validé par Jules le 04/12/2026. Référence visuelle : planche « Direction 2 retenue » du canvas https://claude.ai/artifact/6aRG3VbUaqTSHKE4TCsRJS (retenue le 04/12/2026). Ce document est la seule source pour le code : une valeur absente d'ici n'est pas inventée, elle est ajoutée ici d'abord.*

## Principes

- Une affiche sérigraphiée sur fond sombre : deux encres (rose et bleu), une police étroite très grasse, des bordures nettes.
- Le caractère vient des titres, des chiffres et du visuel de l'accueil. Les pages de stats restent sobres et lisibles : on ne s'y perd jamais.
- Pas d'ombre, pas de dégradé, pas de flou, pas d'emoji. Liste complète de ce qu'on évite : `plateforme_marque_v2.md`, section « Territoire visuel ».
- Pas de surtitre, pas de petites étiquettes décoratives, pas de point centré (·) : un tiret à la place.

## Couleurs

| Variable | Valeur | Usage |
| --- | --- | --- |
| `--fond` | `#121212` | Fond de toutes les pages |
| `--texte` | `#F2EEE6` | Texte principal, bordures, bouton principal |
| `--texte-doux` | `#B9B4AB` | Légendes, durées, onglets inactifs, axes des graphiques |
| `--rose` | `#FF4F8B` | Ce qui est mis en avant : le n°1, l'onglet actif, l'icône active, le bouton Importer du header, la valeur forte d'un graphique, un mot du titre de l'accueil |
| `--bleu` | `#2F5BEA` | Surfaces : visuel tramé de l'accueil, barres des graphiques, blocs pleins |
| `--bleu-clair` | `#7D9BFF` | Le bleu quand il sert de texte sur le fond sombre |
| `--sur-couleur` | `#121212` | Texte posé sur le rose, le crème ou un bloc plein |

Règles :
- Le bleu `#2F5BEA` ne sert jamais pour du texte sur le fond sombre (pas assez lisible) : on prend `--bleu-clair`.
- Le rose marque une seule chose par zone. Si tout est rose, plus rien ne ressort.
- Les pochettes et les photos d'artistes sont toujours en vraies couleurs sur le site. Sur les maquettes, elles sont remplacées par des aplats rose, bleu ou crème.
- Blocs pleins de couleur (une section entière en rose ou en bleu) : un ou deux par page au plus, seulement sur l'accueil, le compte à rebours des jeux et la révélation du top.

Palette des graphiques et des joueurs (planche « Palette des graphiques et des joueurs » du canvas des maquettes), dans cet ordre pour les séries :

| # | Variable | Valeur | Usage |
| --- | --- | --- | --- |
| 1 | `--g1` | `#FF4F8B` rose | 1re série : le n°1, la valeur mise en avant |
| 2 | `--g2` | `#7D9BFF` bleu clair | 2e série |
| 3 | `--g3` | `#F2EEE6` crème | 3e série |
| 4 | `--g4` | `#FFD23F` jaune | 4e série |
| 5 | `--g5` | `#FF8A3D` orange | 5e série |
| 6 | `--g6` | `#3DE0E8` cyan | 6e série |
| 7 | `--g7` | `#C7A6FF` lilas | 7e série |
| 8 | `--g8` | `#9BE35A` pomme | 8e série |
| 9 | `--g9` | `#B04CFF` violet | 9e série |
| 10 | `--g10` | `#2F5BEA` bleu (= `--bleu`) | 10e série |
| 11 | `--g11` | `#F23B3B` rouge | 11e série |
| 12 | `--g12` | `#FFB3D1` rose pâle | 12e série |

Douze couleurs (décidé le 05/12/2026), pour la course des artistes et les joueurs du son roulette. Les cinq dernières sont des teintes vives choisies pour rester les plus différentes possible des sept premières, sans vert Spotify ; toutes dépassent le contraste minimal des éléments graphiques sur le fond sombre (3:1).

- **Course des artistes** : on montre le top 7 du moment à chaque instant, pas l'évolution du top 7 final ; un artiste peut monter, passer n°1, puis sortir du classement. Un artiste garde sa couleur tant qu'il reste dans le top 7. Celui qui entre prend la couleur libre utilisée il y a le plus longtemps : jamais celle d'un artiste affiché, ni celle de l'artiste qu'il remplace.
- **Joueurs du son roulette** : couleurs `--g2` à `--g12` dans l'ordre d'arrivée dans le salon, sans le rose (réservé à l'accent). Donc 11 joueurs au plus par salon.

Les plus proches sont le rose et le rouge, puis le bleu clair et le lilas : chaque série garde donc aussi une étiquette ou une photo au bout de sa ligne, pour ne jamais se fier à la couleur seule. Les aplats (barres, horloge) gardent `--bleu` et `--rose`.

Lisibilité vérifiée : rose sur fond, texte sombre sur rose, crème sur bleu et texte doux sur fond dépassent tous le seuil d'accessibilité pour le texte courant.

## Typographie

- **Anton** (une seule graisse) : tous les titres et tous les chiffres, en capitales.
- **Archivo** (400, 600, 800) : textes, boutons, onglets, légendes.
- Les deux polices sont libres (licence OFL). Elles sont hébergées sur statimusic.fr en `.woff2`, limitées aux caractères latins, avec `font-display: swap`. Aucun chargement depuis Google (RGPD : ça transmettrait l'adresse IP des visiteurs).

Tailles sur téléphone :

| Variable | Police | Taille / interligne | Usage |
| --- | --- | --- | --- |
| `--t-hero` | Anton | 76 px / 0.92 | Titre de l'accueil |
| `--t-titre` | Anton | 38 px / 1 | Titre de page, titre d'une section forte (jeux de l'accueil) |
| `--t-section` | Anton | 26 px / 1 | Titre de section (« Top artistes ») |
| `--t-chiffre-l` | Anton | 40 px | Grand chiffre isolé (visuel de l'accueil) |
| `--t-chiffre` | Anton | 30 px | Chiffres du résumé |
| `--t-rang-1` | Anton | 28 px | Rang 01 du podium |
| `--t-rang` | Anton | 18 px | Rangs 02, 03 |
| `--t-intro` | Archivo 400 | 18 px / 1.4 | Phrase sous un grand titre |
| `--t-texte` | Archivo 400 | 16 px / 1.5 | Texte courant |
| `--t-bouton` | Archivo 800 | 17 px, capitales, espacement 0.04em | Bouton principal |
| `--t-petit` | Archivo 600 | 14 px | Onglets, liens du header, petit bouton |
| `--t-legende` | Archivo 400 | 13 px | Légendes de chiffres, durées, rappel des filtres |
| `--t-axe` | Archivo 400 | 12 px | Axes des graphiques |

- Les rangs s'écrivent toujours sur deux chiffres : 01, 02, 03.
- Les durées : « 1 240 h », « 2 h 10 », avec une espace insécable entre le nombre et l'unité.
- Les tailles sur ordinateur sont fixées en appliquant le style aux écrans ordinateur (accueil, Stats générales).

## Espacements et formes

| Variable | Valeur | Usage |
| --- | --- | --- |
| `--e-1` | 4 px | Entre un chiffre et sa légende |
| `--e-2` | 8 px | Entre éléments serrés |
| `--e-3` | 14 px | Entre les éléments d'un même bloc |
| `--e-4` | 20 px | Marges gauche et droite sur téléphone |
| `--e-5` | 28 px | Entre deux sections |
| `--e-6` | 76 px | Entre deux rangées de sections sur ordinateur (Stats générales) |
| `--bordure` | 2 px solide `--texte` | Header, champ, tableaux de chiffres, bas des graphiques, barre du bas |
| `--soulignement` | 3 px solide `--rose` | Onglet actif |

- Angles droits partout. Seuls les éléments ronds par nature le restent : photos d'artistes, bouton flèche, logo.
- Texture : la trame de points (points de 1,6 px tous les 9 px, couleur `--fond`) sert seulement au visuel de l'accueil.

## Composants

- **Sélection de texte** : fond `--rose`, texte `--sur-couleur` (`::selection`), à la place du bleu du navigateur.
- **Header** : logo + « STATIMUSIC » en Anton 22 px, bordure basse. À droite : « Connexion » (lien) et « IMPORTER » (petit bouton rose, texte `--sur-couleur`). Une fois connecté : champ de recherche à la place.
- **Bouton principal** : fond `--texte`, texte `--sur-couleur`, `--t-bouton`, 16 px de marge intérieure, pleine largeur sur téléphone, angles droits. Un seul par écran ; les autres actions prennent le bouton secondaire.
- **Bouton secondaire** : même taille, même police et même marge que le bouton principal, fond `--fond`, contour 2 px `--texte`, texte `--texte` (« Découvrir sans attendre »). La bordure de 2 px est comprise dans la hauteur, pour que les deux boutons aient exactement la même taille.
- **Champ de recherche** : bordure 2 px, loupe à gauche, texte d'exemple « Un artiste, un son ? ».
- **Onglets** (Résumé, Tops, Évolution, Habitudes, Récap) : texte `--t-petit`, actif souligné en rose, inactifs en `--texte-doux`, bordure basse 2 px, défilement horizontal si ça dépasse.
- **Rappel des filtres** : `--t-legende` en `--texte-doux`, séparé par un tiret (« Tout l'historique – en heures »).
- **Résumé en 3 chiffres** : grille de 3 colonnes encadrée, séparées par des traits verticaux. Chiffre en `--t-chiffre`, légende en dessous. Couleurs : crème, rose, bleu clair.
- **Titre de section** : `--t-section`, avec à droite le lien « Tout voir » suivi d'une petite flèche, quand la section mène à une liste complète.
- **Podium** : centré sur la page, n°1 au centre (photo 104 px), n°2 à gauche (78 px), n°3 à droite (72 px), alignés en bas. Le « Tout voir » est dans le titre de la section, pas à côté du podium. Sous chaque photo : rang en Anton (01 en rose), nom en Archivo 800, durée en `--t-legende`. Le nom tient sur une seule ligne : trop long, il est coupé par « … » (nom complet au survol) (décidé le 09/12/2026). Les images qui arrivent après l'affichage (Spotify, Deezer) apparaissent en fondu à la place de l'emplacement gris.
- **Horloge (heures d'écoute)** : un « vinyle des heures ». Disque de 24 parts séparées par un fin écart, minuit en haut, sans sillons ; chaque part va du `--bleu` (heure peu écoutée) au `--rose` puis à un rose à peine plus clair `#FF6FA0` pour les heures les plus écoutées, selon son temps d'écoute réel, avec un mélange perceptuel (OKLab) et une légère courbe en S (pente 4). L'ensemble reste dans le bleu et le rose des autres graphiques ; l'éclaircissement ne touche que le haut de l'échelle (au-delà de 75 % du maximum) ; centre noir avec l'heure la plus écoutée en Anton rose et « ton heure » dessous ; 0 h, 6 h, 12 h, 18 h juste autour du disque, assez loin pour que la part agrandie ne les touche pas et assez de marge pour ne jamais être coupés ; le disque occupe presque toute la largeur de la colonne ; légende « peu – beaucoup » avec le dégradé, à droite du titre « Horloge », alignée sur le bas du titre.
  - **Interaction** (survol sur ordinateur, toucher sur téléphone) : la part choisie s'élargit et s'allonge vers l'extérieur (le bord intérieur ne bouge pas) en 0,24 s, et pousse légèrement les autres parts autour du disque. Une fois l'animation finie, le centre remplace « 21 h – ton heure » par la part d'écoute de cette heure (« 9,3 % ») et la tranche horaire (« 21 h – 22 h »). Pas d'infobulle. Un clic ou un toucher fixe la part ouverte : on peut ensuite déplacer la souris ailleurs sans qu'elle se referme. Un clic sur une autre part la fixe à la place ; un second clic sur la même la referme. L'interaction existe sur les pages Stats téléphone et ordinateur. Avec « réduire les animations », le changement est immédiat.
- **Graphique en barres** : barres pleines sans arrondi, en bleu, la valeur mise en avant en rose, ligne de base 2 px, années en `--t-axe`.
- **Barre du bas** (téléphone) : 72 px, bordure haute, trois icônes de 26 px (stats, posters, jeux), l'active en rose.
- **Visuel de l'accueil** (revu par Jules le 15/12/2026) : bloc bleu tramé autour d'une vraie capture du site, encadrée en crème : les 3 chiffres et le podium des artistes de la page Stats, sans header ni menu. Chiffres inventés, photos libres de droits créditées dans les mentions légales.
- **Icônes** : au trait de 2 px, bouts arrondis, style de la bibliothèque libre Lucide (licence ISC). Manette pour les jeux, œil pour les posters, barres pour les stats.

## Logo

Retenu le 04/12/2026 (planche « Logo final – sans point (retenu) » du canvas des directions de style), d'après le croquis de Jules : un vinyle coupé en deux parts, rose (un tiers, en haut à droite) et bleu (le reste), légèrement décalées comme deux encres mal calées. Deux reflets épais de longueur moyenne dans chaque part, une étiquette sombre au centre, sans point, à toutes les tailles.

- Utilisé seul (header, chargement, 404) ou à gauche de « STATIMUSIC » en Anton.
- Taille minimale avec ses reflets lisibles : 32 px.
- Le décalage des couleurs utilise `mix-blend-mode: screen` sur le groupe des deux parts.
- **Animations retenues** (planches « Logo – animations » et « Logo – animation 1 rapide : durée du retour ») :
  - **Tour et retour** : le logo fait un tour en grossissant (échelle 1,22) en 1,12 s, revient en arrière en 0,6 s, puis marque une pause de 0,4 s (2,12 s au total, courbe `cubic-bezier(.5, 0, .3, 1)`).
  - **Rotation continue** : un tour en 3 s, vitesse constante, pour les chargements.
  - Les deux s'arrêtent quand l'appareil est réglé sur « réduire les animations » (`prefers-reduced-motion`).
  - Moments : tour et retour au survol du logo et sur la 404 ; rotation continue pendant les chargements.
- **Moment DVD** (attente du traitement de l'import) : le logo, sans rotation, traverse la zone d'attente à vitesse constante et rebondit sur ses bords. À chaque rebond, ses deux couleurs passent à la paire suivante de cette liste, dans l'ordre et en boucle (paires testées sur le canvas, harmonieuses entre elles) :

  | # | Couleur 1 (part de 1/3) | Couleur 2 (reste) |
  | --- | --- | --- |
  | 1 | `#FF4F8B` rose | `#2F5BEA` bleu (couleurs du site) |
  | 2 | `#FF3B30` rouge | `#1F3BD1` outremer |
  | 3 | `#FFD23F` jaune | `#6A3DE8` violet |
  | 4 | `#FF6A1F` orange | `#0F7A8A` bleu canard |
  | 5 | `#C8F031` citron | `#C2187A` magenta |
  | 6 | `#FF4FA3` rose fluo | `#D3261F` rouge |
  | 7 | `#3DE0E8` cyan | `#E5322D` rouge |
  | 8 | `#FF8A3D` orange | `#4B2BA6` violet profond |
  | 9 | `#FF6F61` corail | `#1F5E4A` vert sapin |
  | 10 | `#C7A6FF` lilas | `#D9541E` orange brûlé |

  Vitesse modérée, pour qu'un changement de couleur ne survienne jamais plus de trois fois par seconde (au-delà, risque pour les personnes sensibles aux flashs). Avec « réduire les animations » : logo immobile au centre, la barre de progression suffit.

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200" role="img" aria-label="Statimusic">
<g style="mix-blend-mode: screen">
<path d="M100,100 L177.94,145.0 A90,90 0 1 1 100.0,10.0 Z" fill="#2F5BEA" transform="translate(-5 4)">
</path>
<path d="M100,100 L100.0,10.0 A90,90 0 0 1 177.94,145.0 Z" fill="#FF4F8B" transform="translate(5 -4)">
</path>
</g>
<path d="M126.0,54.97 A52,52 0 0 1 152.0,100.0" fill="none" stroke="#121212" stroke-width="8" stroke-linecap="round">
</path>
<path d="M134.0,41.11 A68,68 0 0 1 168.0,100.0" fill="none" stroke="#121212" stroke-width="8" stroke-linecap="round">
</path>
<path d="M74.0,145.03 A52,52 0 0 1 48.0,100.0" fill="none" stroke="#121212" stroke-width="8" stroke-linecap="round">
</path>
<path d="M66.0,158.89 A68,68 0 0 1 32.0,100.0" fill="none" stroke="#121212" stroke-width="8" stroke-linecap="round">
</path>
<circle cx="100" cy="100" r="24" fill="#121212">
</circle>
</svg>
```

## Maquettes

Canvas : https://claude.ai/artifact/5T3GeWCkGe36GiANksjytf. Aperçu sur téléphone : https://claude.ai/artifact/LQQqR6coadSaPrfw74pR1z. Ce qui change par rapport à `wireframes_v2.md` :

- **Accueil public (téléphone)** : « Découvrir sans attendre » en bouton secondaire ; bandeau des plateformes avec les noms écrits en Anton (Spotify, Deezer, YouTube, YouTube Music) sur une seule ligne, sans logos ; section jeux en bloc rose plein avec le titre « Devine qui écoute quoi. » ; étapes de « Comment ça marche » numérotées 01, 02, 03. Étapes (décidé le 05/12/2026, descriptions à relire) : 01 « Demande ton historique », 02 « Importe tes fichiers », 03 « Profite » (stats et son roulette avec ses potes). Le compte démo n'est plus une étape : le bouton « Découvrir sans attendre » suffit.
- **Accueil public (ordinateur)** : header avec « Découvrir sans attendre » (bouton secondaire) et « Importer ton historique » (bouton rose) ; haut de page en deux colonnes, titre à gauche avec les deux boutons, visuel tramé à droite ; section stats en trois colonnes (aperçu du podium, texte, aperçu de la course des artistes) ; section jeux en bloc rose pleine largeur avec l'aperçu d'une manche à droite ; « Comment ça marche » en trois cases côte à côte.
- **Stats générales (téléphone)** : raccourcis en onglets soulignés ; résumé en trois chiffres encadrés ; podiums 01 02 03 (photos rondes pour les artistes, pochettes carrées pour les sons, albums et mix) ; bascule Années / Mois soulignée ; pastilles 3 / 5 / 7 carrées, l'active pleine ; graphiques en aplats rose, bleu et crème, palette des graphiques pour la course des artistes ; podiums centrés, « Tout voir » à droite du titre ; récap avec la période la plus récente en bloc crème.
- **Stats générales (ordinateur)** : header plus grand que sur téléphone (logo 46 px, nom en 32 px, menu en 17 px, recherche plus large), sur toute la largeur de l'écran avec 28 px de marge, hors de la grille du contenu, trait plein sous lui ; menu Stats – Posters – Jeux avec l'onglet actif souligné en rose ; pas de rangée de raccourcis sur ordinateur (seulement sur téléphone) ; rappel des filtres en haut à gauche du contenu, au-dessus des trois chiffres ; trois chiffres sur une ligne ; trois podiums côte à côte ; graphiques deux par deux (évolution et course, plateformes et horloge) ; skips artistes, skips sons et mix sur une ligne ; récap en pleine largeur ; pas de barre du bas.
- **Son roulette – partie (téléphone, en cours de validation)** : bandeau du haut « Son roulette – Manche 3 / 10 » avec le bouton son à droite, sans header ni barre du bas. Chaque joueur a une couleur de la palette, de `--g2` à `--g12` dans l'ordre d'arrivée, sans le rose réservé à l'accent (11 joueurs au plus), montrée par un petit carré à côté du prénom dans la grille de vote, la révélation et les classements ; un prénom choisi prend sa couleur en fond avec le texte en `--sur-couleur`. Pendant la manche, le carré du son montre le logo en rotation continue, avec like et dislike en haut à droite (actif = fond rose). Minuteur = barre rose avec les secondes restantes. Bloc plein : seulement le compte à rebours, en bleu ; tout le reste de la partie sur fond sombre (révélation comprise : un fond rose plein fatigue les yeux). Révélation : « C'était le son de Léa » avec le prénom dans la couleur du joueur ; bonne réponse en case crème avec une coche, son propre vote en pointillés crème avec « ton vote », les autres prénoms estompés. Après son vote, le joueur voit son choix en couleur et les autres prénoms estompés, sans texte « En attente de … ». Classements : rang en Anton (n°1 en rose), gain en rose, triangle crème (monte) ou gris (descend). Fins de partie : titre sur une hauteur fixe de deux lignes, centré entre le smiley et la pochette, pour que la pochette soit au même endroit sur les deux écrans ; smiley aux yeux en cœur sur rond rose, smiley qui grimace sur rond bleu clair, nombre de likes ou dislikes et points gagnés.
- **Son roulette – avant la partie (téléphone, en cours de validation)** :
  - *Rejoindre une partie* : barre du haut avec flèche retour, titre « Entre le code », quatre grandes cases carrées (contour crème, chiffres en Anton 44 px, case en cours de saisie en contour rose), « Rejoindre » en bouton principal, rappel du QR code dessous. Code faux : message sous les cases avec bordure et icône d'alerte roses, dans une zone de hauteur fixe pour que le bouton ne bouge pas.
  - *Salon* : barre du haut « Salon », sans header ni barre du bas ; « Code du salon » puis le code en Anton 76 px à gauche, QR code crème à droite. Hôte : jeu en liste déroulante (contour crème, nom en Anton), description, réglages en pastilles carrées (choisie = fond crème), « Lancer la partie » en bouton principal. Joueur : jeu et réglages en texte, « En attente que Léa lance la partie… » dans un cadre. Liste « Joueurs 6 » : carré de couleur du joueur dès l'arrivée, prénom, couronne jaune pour l'hôte, « toi » à côté de son nom, icône d'ami à droite (ajouter, demande envoyée estompée, déjà ami en gris). « Quitter le salon » en lien souligné en bas.
  - *Choix des sons* : bandeau « Son roulette – 10 manches – 15 s – 6 joueurs », « Choisis tes sons » et une phrase d'aide, grille de 3 colonnes (pochette carrée, croix dans un carré sombre de 40 px en haut à droite, titre, artiste), barre fixe en bas avec « Tout changer » (secondaire) et « C'est bon » (principal) côte à côte.
  - *Sons prêts* : logo en rotation continue, « Tes sons sont prêts », puis la liste des joueurs avec leur état (« Prêt » en crème, « Choisit… » en gris), sans phrase « En attente de … ».
- **Logos des plateformes** (décidé le 05/12/2026) : aucun logo de Spotify, Deezer ou YouTube sur le site, seulement leurs noms écrits. Leurs règles interdisent de recolorer les logos dans nos couleurs, et YouTube demande une autorisation pour tout usage du sien.
- **Importer (téléphone)** : header simple (logo, « STATIMUSIC », Paramètres), sans barre du bas tant que rien n'est importé. Titre, phrase des plateformes, zone de dépôt en pointillés crème avec une icône d'envoi, « Choisir mes fichiers » en bouton principal et les formats séparés par un large espace, sans tiret ni point ; phrase sur les données avec le lien souligné ; bandeau du compte démo encadré (titre en Anton, phrase, flèche) ; « Comment obtenir mon historique ? » en lignes séparées par des traits : nom de la plateforme en Anton, délai dessous, + ou − à droite ; ouvert, étapes numérotées 01 à 06 en rose, emplacement de capture gris, conseil avec un trait rose à gauche. Fichiers choisis : une ligne encadrée par fichier (nom, plateforme dessous, croix), puis « Lancer l'import ». Fichier refusé : ligne encadrée en rose avec l'icône d'alerte, « Aïe, le site n'aime pas trop cette musique-là » et l'explication ; « Lancer l'import » à 40 % d'opacité tant qu'il n'est pas retiré.
- **Importer (ordinateur)** : deux colonnes, à gauche le titre en 56 px, le dépôt, les fichiers et la phrase sur les données ; à droite le bandeau démo en premier (bien visible), puis les tutos.
- **Traitement** : moment DVD en haut, dans un grand cadre aux bords visibles (2 px crème ; jusqu'à 1 120 px de large et 600 px de haut sur ordinateur ; décidé le 15/12/2026), le logo seul, sans trace de son trajet, « Analyse de ton historique… » en Anton, barre rose, phrase d'attente ; trait crème puis « Une dernière manip, promis » : iPhone = 3 étapes numérotées et une capture, Android = « Installer l'appli » en bouton principal et la solution de secours ; « Plus tard » en lien souligné. Fin pour qui arrive d'une invitation : logo, « Ton historique est prêt » et la phrase sur le salon, centrés avec 32 px de marge sur les côtés, « Rejoindre le salon » (principal) et « Aller à l'accueil » (secondaire) en bas.
- **Éléments cliquables vers une page détail** (tout le site, décidé le 05/12/2026) : rien au repos, pas de soulignement ; au survol, le nom passe en `--rose` et la photo ou la pochette s'éclaircit légèrement.
- **Pages détail (téléphone)** : header connecté et barre du bas comme Stats générales ; flèche retour à gauche et pastille de période encadrée à droite (« Tout l'historique » avec un chevron) ; haut de page centré sur fond sombre : photo ronde (artiste) ou pochette carrée (album, son) de 220 px, nom en Anton 44 px, rang en `--texte-doux` avec le « #1 » en Anton rose. Titres de section en Anton 26 px, « Tout voir » à droite du titre ; bascules en onglets soulignés en rose ; listes numérotées (rang en Anton, n°1 en rose, pochette de 48 px, titre, durée à droite, « pas écouté » en gris). Découverte en phrase avec la date en gras et le premier son cliquable. Courbe « … au fil du temps » retirée le 14/12/2026 (remplacée par le graphique « Temps d'écoute par plateforme », comme sur Stats générales). « À la même période » : rangées de 5 (photos rondes pour les artistes, pochettes carrées pour les sons et albums), noms centrés en 12 px sur deux lignes au plus.
  - *Artiste* : bandeau encadré « 8 albums – 72 sons » et « 82 % écoutés » (chiffre en Anton rose, icône « i »), barre rose dessous ; Top titres / Top albums ; découverte ; temps d'écoute par plateforme ; discographie (sans rang, année de sortie sous le titre).
  - *Album* : artiste cliquable et année sous le titre ; « #3 de tes albums – #1 des albums de Vald – 88 h » ; Tes plus écoutés (sans « Ordre de l'album », plan B du 13/12/2026) ; recommandations artistes, sons et albums.
  - *Son* : artiste et album cliquables, date de sortie et durée ; deux cartes encadrées « 12 h 40 d'écoute » et « 214 écoutes » (chiffre en Anton 34 px, au-dessus du libellé, décidé le 14/12/2026) ; rangs centrés dessous ; découverte ; temps d'écoute par plateforme ; recommandations.
- **Pages détail (ordinateur)** : haut de page en ligne, photo de 260 px à gauche, nom en Anton 96 px, rang et bandeau à droite ; puis deux colonnes : top et découverte à gauche, courbe à droite ; discographie à gauche, recommandations à droite. Album et son suivent la même mise en page.
- **Champs de formulaire** : libellé en Archivo 600 14 px au-dessus, champ de 52 px de haut encadré 2 px `--texte`, texte 16 px ; champ actif = contour rose. Liste déroulante : même cadre avec un chevron à droite. Interrupteur : rectangle de 52 × 30 px à angles droits, curseur carré ; activé = fond rose, curseur sombre à droite.
- **Connexion, mot de passe oublié, inscription** : header simple (logo et « STATIMUSIC »), titre en Anton, champs, bouton principal, puis un trait et le lien vers l'autre page (« Pas encore de compte ? Créer un compte »), centré.
- **Paramètres** : barre du haut avec flèche retour ; sections Compte, Stats, Confidentialité, Apparence, À propos avec titre en Anton 26 px et lignes de 60 px séparées par des traits (libellé, valeur en gris à droite, chevron) ; partage avec les amis en interrupteur avec la phrase « Tout ou rien » ; « Se déconnecter » avec son icône ; « Supprimer mon compte et mes données » en bouton à contour et texte roses, sans nouvelle couleur. Sans historique : phrase d'explication en haut avec un trait rose, lignes Filtres et Mes imports à 40 % avec « Après ton premier import » (partage toujours actif, décidé le 16/12/2026), pas de barre du bas.
- **Supprimer le compte** : écran de confirmation, titre « Supprimer ton compte ? », liste de ce qui est effacé, rappel que les exports restent chez la personne ; « Annuler » en bouton principal, « Supprimer définitivement » en bouton à contour rose (textes proposés par Claude, à relire).
- **Mes imports** : une carte encadrée par import (plateforme en Anton, nom du fichier, période et date d'import, croix pour retirer), zone de dépôt d'Importer, phrase sur les doublons, lien « Comment obtenir mon historique ? ». Cette dernière page reprend les tutos d'Importer, sans dépôt.
- **Typographie française** : espace insécable avant « ? », « ! » et « : » pour qu'ils ne passent jamais seuls à la ligne.
- **Pages des stats (téléphone)** : header connecté, barre « Stats » avec flèche retour, titre en Anton.
  - *Top complet* : rappel des filtres, onglets Artistes / Sons / Albums soulignés en rose, lignes de 64 px comme les pages détail (rang en Anton, n°1 en rose, image de 48 px, nom, durée), « Les 50 premiers » en bas.
  - *Les plus skippés* : onglets Artistes / Sons, nombre de lancements sous le nom, taux de skip en Anton à droite (le premier en rose), règle de calcul en note avec un trait rose.
  - *Récap d'une année ou d'un mois* : haut de page en bloc bleu plein avec « Ton récap » et l'année en Anton 150 px, les trois chiffres encadrés en crème dans le bloc ; puis podiums des tops avec « Tout voir » et la course des artistes avec ses pastilles 3 / 5 / 7.
  - *Recherche* : le champ prend la place du header (flèche retour, contour rose, croix pour effacer) ; lettres tapées en rose dans les noms. Décidé le 14/12/2026 (remplace les groupes Artistes, Albums, Sons) : une seule liste mélangée de 8 suggestions au plus, chacune avec son image de 44 px (ronde pour un artiste) et une étiquette grise « Artiste », « Album – Vald » ou « Son – Kalo, Mira Sol » ; sur ordinateur, liste encadrée de 420 px sous le champ.
  - *Filtres* : page à part (décidé le 05/12/2026) avec « Ils s'appliquent à tout le site. » ; Période en boutons radio ronds (point rose), Unité en deux segments (« Temps d'écoute » / « Nombre d'écoutes », choisi = fond crème), Plateformes en cases carrées (cochée = fond rose et coche sombre), « Appliquer » en bouton principal fixé en bas.
  - *Compte démo* : bandeau rose plein sous le header, texte sombre « Compte démo – importe ton historique pour voir le tien » avec une flèche, entièrement cliquable.
  - *État vide* : raccourcis et rappel des filtres gardés ; logo estompé, « Ay caramba » en Anton, phrase d'explication, « Changer les filtres » en bouton secondaire.
- **Pages courtes (téléphone)** :
  - *Jeux* : titre, « Créer une partie » (principal) et « Rejoindre avec un code » (secondaire), puis une carte encadrée par jeu (décidé le 05/12/2026), sobre : nom du jeu en Anton et description, sans image ni aplat de couleur ; « D'autres jeux arrivent bientôt. » centré dessous.
  - *Amis* : cadre « Invite tes amis » avec le lien et un petit bouton « Copier » ; « Demandes reçues 1 » avec « Accepter » (petit principal) et « Refuser » (petit secondaire) ; « Tes amis 3 » en lignes avec rond à l'initiale et menu « ⋯ ». Petit bouton : 40 px de haut, Archivo 800 14 px en capitales.
  - *Profil d'un ami* : flèche retour « Amis », rond de 76 px avec l'initiale en Anton (pas de photo de profil sur le site ; couleur tirée de la palette, toujours la même pour un ami ; 48 px dans les listes ; lot 7) et prénom en Anton 44 px, puis la page Stats générales avec ses données.
  - *Posters* : grille penchée de 9 aplats de couleur, « Les posters arrivent », phrase d'attente.
  - *404* : « 4 », le logo avec une rayure sombre, « 4 » en Anton 170 px ; au chargement, le logo fait son « tour et retour » et accroche sur la rayure ; « Ce titre n'existe pas dans ton historique » en Anton, « Retour à mes stats » en bouton principal.
  - *Comment on compte tes écoutes* : liste numérotée 01 à 08 (numéro rose en Anton, titre en gras, une ou deux phrases en gris), séparée par des traits.
  - *Mentions légales et confidentialité* : même gabarit (barre retour, titre), texte à rédiger à l'étape 11.
- **Son roulette – variantes** :
  - *Rejoindre sans être connecté* : header simple, « Salon » puis le code en Anton 96 px, « Pour jouer, connecte-toi » en Anton ; « J'ai un compte » (principal), « Pas encore de compte » (secondaire), phrase de retour au salon dessous.
  - *Pas encore de compte* : titre en Anton, texte de Jules (sans le détail des délais par plateforme), conseil « Tu as déjà ton fichier ? » avec un trait rose, « J'ai compris » en bas.
  - *Salon, partie déjà commencée* : à la place du bouton, cadre avec le logo en rotation et « Attends un peu que la partie se finisse, tu pourras rejoindre la prochaine. » ; les joueurs en jeu portent « En partie », le nouveau venu « Attend ».
  - *QR code en plein écran* : fond sombre, croix pour fermer en haut à droite, « Scanne pour rejoindre le salon » en Anton, QR de 252 px sur carré crème, code en Anton 76 px, lien avec « Copier », « Touche n'importe où pour revenir au salon. » en bas.
  - *Classement côté joueur* : comme celui de l'hôte, sans bouton.
  - *Joueur déconnecté* (partout : manche, classements, salon) : carré de couleur et prénom à 40 %, icône de porte ouverte grise à côté du prénom ; ses points restent affichés.
- **Fond de page** : `--fond` aussi sur `html` et `body`, pour qu'aucune bande claire n'apparaisse sous le contenu quand la page est plus haute que lui.
- **Pied de page (tout le site)** : trait pleine largeur, logo et « STATIMUSIC », second trait pleine largeur, puis deux colonnes « Menu » et « Légal » (Mentions légales, Confidentialité), et « © 2026 Statimusic » en bas. Sur ordinateur : trois colonnes (logo, menu, légal). Le menu s'adapte : pages publiques = Importer ton historique, Découvrir sans attendre, Rejoindre une partie, Comment on compte tes écoutes ; pages connectées = Stats, Posters, Jeux, Rejoindre une partie, Comment on compte tes écoutes. Sur téléphone, pas de pied de page sur les pages connectées (Stats, pages détail, Importer… : tout est dans Paramètres) ; il reste sur l'accueil public et sur toutes les pages ordinateur.
- **Header ordinateur (toutes les pages)** : sur toute la largeur de l'écran avec 28 px de marge, hors de la grille du contenu ; logo 46 px, nom en 32 px, liens en 17 px, boutons en 16 px.

## Variables CSS

```css
:root {
  --fond: #121212;
  --texte: #F2EEE6;
  --texte-doux: #B9B4AB;
  --rose: #FF4F8B;
  --bleu: #2F5BEA;
  --bleu-clair: #7D9BFF;
  --sur-couleur: #121212;
  --g1: #FF4F8B;
  --g2: #7D9BFF;
  --g3: #F2EEE6;
  --g4: #FFD23F;
  --g5: #FF8A3D;
  --g6: #3DE0E8;
  --g7: #C7A6FF;
  --g8: #9BE35A;
  --g9: #B04CFF;
  --g10: #2F5BEA;
  --g11: #F23B3B;
  --g12: #FFB3D1;

  --police-titre: 'Anton', 'Arial Narrow', sans-serif;
  --police-texte: 'Archivo', Arial, sans-serif;

  --t-hero: 76px;
  --t-titre: 38px;
  --t-section: 26px;
  --t-chiffre-l: 40px;
  --t-chiffre: 30px;
  --t-rang-1: 28px;
  --t-rang: 18px;
  --t-intro: 18px;
  --t-texte: 16px;
  --t-bouton: 17px;
  --t-petit: 14px;
  --t-legende: 13px;
  --t-axe: 12px;

  --e-1: 4px;
  --e-2: 8px;
  --e-3: 14px;
  --e-4: 20px;
  --e-5: 28px;
  --e-6: 76px;

  --bordure: 2px solid var(--texte);
  --soulignement: 3px solid var(--rose);
}
```

## États et erreurs

- **Erreurs** : pas de couleur supplémentaire. Le message reste en `--texte`, avec une bordure et une icône d'alerte en `--rose`.
- **États des éléments cliquables** (décidé le 05/12/2026) : focus au clavier = contour 2 px `--rose` décalé de 2 px ; désactivé = opacité 40 %. Survol : bouton principal en fond `--rose` (texte `--sur-couleur`), bouton secondaire avec contour et texte `--rose`, noms et pochettes comme indiqué plus haut. Appui : le bouton descend de 2 px. Transitions de 0,15 s, coupées avec « réduire les animations ».

## Ordinateur

- Pages riches (accueil, Stats générales, Importer, pages détail) : grille de 1 120 px centrée, 32 px de marge, comme sur leurs maquettes.
- Toutes les autres pages (compte, Paramètres, Jeux, Amis, tops, récap, son roulette…) : la mise en page téléphone dans une colonne centrée de 640 px, avec le header ordinateur et le pied de page (décidé le 05/12/2026).

## Au moment du code

- **Logo** : exports favicon et icônes de l'appli installée, générés à partir du SVG.
