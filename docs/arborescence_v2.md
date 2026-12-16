# Statimusic V2 — Arborescence

*Étape 4 du plan de refonte ✅ (25/11/2026), complétée pendant les wireframes (26/11/2026). Version visuelle : https://claude.ai/artifact/CPMuqoEGw646N9f9DsMfxQ — ce fichier en est la référence texte. Si l'une change, mettre l'autre à jour. Détail des écrans : `wireframes_v2.md`.*

## Navigation

- **Mobile d'abord** : header en haut, barre de 3 onglets en bas.
- **Header** : collé en haut, se cache quand on descend et revient quand on remonte. Logo (retour à Stats générales), champ de recherche « Un artiste, un son ? » (pas de page plein écran : un appui ouvre le clavier et les suggestions s'affichent sous le champ), icône Amis, icône Paramètres. Dans le compte démo : un bandeau fin sous le header, en couleur d'accent, entièrement cliquable vers Importer, comme une annonce (pas de bouton).
- **Barre du bas** : Stats · Posters · Jeux, en icônes (graphique en barres, œil, manette), toujours visible en bas de l'écran.
- **Ordinateur** : menu en haut (logo, Stats · Posters · Jeux, recherche, Amis, Paramètres), pas de barre du bas (décidé le 02/12/2026).
- On peut toujours revenir à Stats générales.
- **Retour** : ramène à la page précédente, à la même position de défilement.
- **Boutons retour** (règle du site, décidée par Jules le 15/12/2026) : un bouton retour ramène à la page d'où l'on vient, au même endroit du défilement, sauf exception logique (un formulaire validé ne compte pas). Page ouverte directement : le bouton mène à la page logique (Paramètres, Stats, Accueil…). Le texte devient « Retour » si ce n'est pas la page prévue.
- **Retour automatique** : un lien de partie ou d'invitation ouvert sans être connecté ramène, après connexion ou inscription, à la partie ou à l'invitation.
- **Vocabulaire** : les jeux ne sont jamais présentés comme réservés aux soirées (pas de « ce soir », « prochaine soirée »).

## Pages publiques (sans compte)

| Page | Contenu | Mène à |
|---|---|---|
| **Accueil public** `/` | Header : logo, Connexion, « Découvrir sans attendre » (compte démo), « Importer ton historique ». Hero (titre, phrase, CTA, capture) ; bandeau des plateformes compatibles (logos + noms : Spotify, Deezer, YouTube, YouTube Music) ; « Des stats dans tous les sens » (captures + « Découvrir sans attendre ») ; « Un son passe, à qui est-il ? » (le son roulette, inspiré de Photo Roulette, capture d'un résultat de manche) ; « Comment ça marche » en 3 blocs numérotés ; pied de page. Sur téléphone, l'image des stats est la course des artistes animée. Pas de tutos d'export sur l'accueil. Textes provisoires | Connexion, Inscription, Rejoindre une partie (pied de page), Compte démo |
| **Connexion** | E-mail, mot de passe ; mot de passe oublié (page à part : e-mail, envoi d'un lien) | Page demandée au départ, sinon Stats générales |
| **Inscription** | Prénom ou pseudo, e-mail, mot de passe, fuseau horaire (Europe/Paris par défaut). Le compte se crée avant le tutoriel d'export | Importer |
| **Rejoindre une partie** `/rejoindre`, `/rejoindre/1234` | Saisie du code à 4 chiffres (code faux : « Pas de salon en cours avec ce code »), ou arrivée par QR code / lien. Non connecté : « J'ai un compte » / « Pas encore de compte ». « Pas encore de compte » ouvre d'abord un écran qui explique que l'historique met quelques jours à arriver, sauf si on l'a déjà (« J'ai compris »), puis l'inscription. Partie déjà commencée : on entre dans le salon avec « Attends un peu que la partie se finisse, tu pourras rejoindre la prochaine » | Salon (connecté avec historique) ; Connexion ; Inscription ; Importer (connecté sans historique) |
| **Tutos d'export** | Une section par plateforme (Deezer, Spotify, YouTube, YouTube Music), écrits par Jules ; lisibles sans compte, intégrés à Importer pour les comptes connectés | Inscription |

## Pages accessibles partout

- **Mentions légales**
- **Politique de confidentialité** : inclut les cookies (V2 : cookie de session uniquement, pas de bandeau).
- **404** : « Ce titre n'existe pas dans ton historique », vinyle rayé.
- **Comment on compte tes écoutes** : les règles de calcul du cadrage en langage simple (écoute valide à partir de 10 s, skips, temps réellement écouté, mix YouTube, versions regroupées, featurings, fuseau horaire). Ton sobre. Reliée depuis les infobulles des indicateurs.

Liens dans Paramètres et en pied de page (liens en bas des pages, pas dans la barre du bas ; emplacement exact à voir).

## Entrer dans l'espace connecté

| Page | Contenu | Mène à |
|---|---|---|
| **Importer** (une seule page, ordinateur et téléphone) | Page d'arrivée d'un compte sans historique. Dépôt de plusieurs fichiers de plusieurs plateformes en une fois, liste des fichiers choisis, « Lancer l'import » ; phrase sur l'usage des données près du dépôt ; bandeau « Découvre Statimusic sans attendre » vers le compte démo ; « Comment obtenir mon historique ? » en FAQ : un tuto dépliable par plateforme (Spotify, YouTube et YouTube Music, Deezer) avec son délai, plusieurs ouverts à la fois possible. Pas de bouton « J'ai fait ma demande », pas d'état « en attente », pas de message spécial pour une invitation (décidé le 01/12/2026) | Traitement, Compte démo |
| **Traitement** | Moment DVD (vinyle qui rebondit) + progression ou temps restant. En dessous, « Une dernière manip, promis » : installer Statimusic sur l'écran d'accueil (PWA), avec le tuto du téléphone détecté (iPhone : 3 étapes par le menu Partager ; Android : bouton « Installer l'appli ») et « Plus tard ». Sur ordinateur : la section d'installation n'apparaît pas. À la fin, pour quelqu'un arrivé d'une invitation : si le salon existe encore, écran « Rejoindre le salon » / « Aller à l'accueil » ; sinon, Stats générales directement | Stats générales, Salon |
| **Compte démo** | Compte simulé, à personne, entièrement précalculé (aucun calcul ni appel API à l'entrée) : historique d'exemple, accès à tout le site, amis bots pour la comparaison et les jeux | Stats générales |

## Espace connecté

### Stats générales (accueil une fois connecté)

- **Une seule page qui défile** (décidé le 01/12/2026, remplace onglets / cartes), avec une rangée de raccourcis collée en haut : Résumé · Tops · Évolution · Habitudes · Récap (elle défile à l'horizontale si elle dépasse). Un appui fait défiler jusqu'à la section ; pas de grands titres de section, un titre par visualisation.
- **Contenu, dans l'ordre** :
  - Résumé : temps total, minutes par jour, nombre d'artistes (bientôt disponible au début).
  - Top artistes, top sons, top albums : podium à 3 (n°1 au centre, plus grand, sans contour ; nom, durée, rang), petite flèche ronde à droite, centrée en hauteur → Top complet.
  - Écoute au fil du temps : barres, bascule Années / Mois ; un appui sur une barre ouvre le récap de l'année ou du mois (avec retour au graphique).
  - Course des artistes : animée, photo de chaque artiste au bout de sa courbe ; pastilles pour choisir le nombre d'artistes (3, 5 ou 7), sans plein écran.
  - Répartition par plateforme : aires empilées dans le temps, la plateforme la plus écoutée en bas.
  - Horloge : disque à forme arrondie (trou au centre, heures écrites à l'intérieur du trou, pas de barres).
  - Artistes les plus skippés, sons les plus skippés : 5 chacun, avec le taux de skip ; « Tout voir » à droite du titre → Top skips.
  - Mix les plus écoutés : podium à 3 + « Tout voir » → page top des mix. Bloc caché si l'utilisateur n'a pas de YouTube.
  - Récap : deux colonnes, les 5 derniers mois et les 5 dernières années (le plus récent en plus gros), puis « Voir plus » (ajoute 5 éléments sur place, avec un nouveau « Voir plus » en dessous) ; chaque élément ouvre son récap. Les récaps ignorent la période mais suivent l'unité et les plateformes ; une ligne au-dessus rappelle les plateformes sélectionnées et ouvre Paramètres > Filtres (décidé le 14/12/2026).
- **Récap d'une année ou d'un mois** : temps total, minutes par jour, nombre d'artistes ; top 5 artistes, sons, albums avec « Tout voir » → top 50 ; course des artistes.
- **Période par défaut : tout l'historique** (décidé le 26/11/2026). L'écran Révélation (V3) mettra en scène le top artiste de tous les temps.
- **Filtres** dans Paramètres > Filtres, pour tout le site : période (préréglages + dates libres), minutes ↔ écoutes, plateformes. Rappel des filtres actifs sous les raccourcis (« Tout l'historique · minutes · toutes plateformes »), qui ouvre les filtres.
- **État vide** (période ou plateformes sans écoute) : « Ay caramba, pas assez de données sur la période » + bouton vers les filtres.
- **Bientôt disponible** pendant l'identification de la longue traîne : nombre d'artistes différents, part de la discographie écoutée (page artiste). Affichage : « bientôt disponible » là où il y a la place, un tiret dans les endroits étroits.
- Mène à : pages détail, Top complet, récaps.

### Recherche et pages détail

| Page | Contenu | Mène à |
|---|---|---|
| **Recherche** (champ du header, suggestions sous le champ) | Résultats par artiste, album, son. La recherche de la V1 marchait mal : pertinence des résultats à vérifier au développement | Pages détail |
| **Top complet** | Top artistes, sons, albums (liste longue), selon la période choisie. Variante filtrée sur un artiste (titres ou albums de l'artiste), ouverte par « Tout voir » sur sa page | Pages détail |
| **Top skips** | Artistes et sons les plus skippés (liste longue, taux de skip, nombre de lancements), selon la période choisie | Pages détail |
| **Détail artiste / album / son** | Contenu du lot 3 du cadrage (détail dans `wireframes_v2.md`). Suivent la période choisie dans Stats générales ; les indicateurs qui n'en dépendent pas le disent (« depuis le début de ton historique » ou infobulle). Recommandations « À la même période » en bas de page. Tout nom et toute pochette mènent à leur page | Les autres pages détail, Top complet filtré |

### Posters

- Onglet « en travaux » en V2, avec un message léger (« Les posters arrivent »). Poster « soleil » en V3.

### Jeux

| Page | Contenu | Mène à |
|---|---|---|
| **Jeux** | En haut : Créer une partie, Rejoindre avec un code. En bas, au scroll : une carte par jeu (image, description courte), puis « D'autres jeux arrivent bientôt » | Salon |
| **Salon** (indépendant du jeu ; appelé « lobby » jusqu'au 26/11/2026) | Code du salon ; QR code en haut à droite, qui passe en plein écran au toucher (avec le code et le lien copiable, seul endroit où le lien apparaît). L'hôte choisit le jeu (liste déroulante, description courte) et ses réglages (son roulette : 5, 10 ou 15 manches ; 10, 15 ou 20 s par manche). Joueurs dans l'ordre d'arrivée, l'hôte toujours en haut avec une couronne ; icône d'ami (ajouter / demande envoyée en grisé / déjà ami), absente à côté de son propre nom. Bots seulement dans le compte démo (et pendant le développement, pour les tests). Bouton « Lancer » pour l'hôte, à partir de 2 joueurs ; les autres voient « En attente que [hôte] lance la partie ». « Quitter le salon » en bas. Si l'hôte part, le joueur arrivé depuis le plus longtemps devient hôte | Choix des sons |
| **Choix des sons** (son roulette) | Plein écran. Rappel « jeu · manches · durée · joueurs ». 15 sons proposés (grille 3 × 5 : pochette, titre, artiste, croix toujours visible) ; la croix remplace le son immédiatement, sans confirmation ; « Tout changer » remplace les 15 ; « C'est bon » valide. Ensuite : « Tes sons sont prêts » et l'état de chaque joueur. Quand tout le monde a validé : compte à rebours 5 → 1 en plein écran | Partie |
| **Partie** (plein écran, sans header ni barre du bas) | Son roulette, seul jeu de la V2. Par manche : son en cours + vote, attente des autres, révélation (5 s), classement (« Continuer » pour l'hôte). Même écran pour l'hôte et les joueurs. Règles dans `jeux_temps_reel_v2.md` | Fin de partie |
| **Fin de partie** | Son le plus liké, puis « le son le plus… unique » (le plus disliké), avec leur propriétaire ; classement final avec les bonus ; « Retour au salon » et « Quitter » pour tout le monde | Salon, Jeux (quitter) |

Seul un compte avec historique peut rejoindre une partie.

### Amis

| Page | Contenu | Mène à |
|---|---|---|
| **Amis** `/amis` | Lien d'invitation à copier, demandes reçues (envoyées depuis le salon), liste d'amis. Ajout aussi depuis le salon. Retirer un ami : seulement depuis cette liste ; le lien d'invitation change alors tout seul | Profil d'un ami |
| **Invitation** `/invitation/…` | Lien d'un ami, lisible sans compte : « Léa t'invite », « Devenir amis ». Non connecté : « J'ai un compte » / « Pas encore de compte », puis retour à l'invitation | Amis ; Connexion ; Inscription |
| **Profil d'un ami** `/amis/…` | Ses stats, avec la même mise en page que Stats générales, selon les filtres de la personne qui regarde (« Comparer avec moi » en V3). Adresse : un numéro au hasard, rien de personnel. Ouvert aussi à un compte sans historique | Ses tops, skips, mix, récaps et pages détail, toujours avec ses données |

Confidentialité V2 : tout ou rien.

### Paramètres

- **Compte** : prénom ou pseudo, e-mail, mot de passe, fuseau horaire.
- **Filtres** : période, unité (minutes ou écoutes), plateformes ; s'appliquent à tout le site.
- **Mes imports** (page à part, avec retour vers Paramètres) : fichiers déjà importés (plateforme, période, date), ajouter ou mettre à jour un export, bien visible. Retirer un import : tenté en V2 (reporté en V3 si trop complexe), avec confirmation, puis l'analyse est relancée. Lien vers une page « Comment obtenir mon historique ? » qui reprend seulement les tutos d'Importer. Traitement en arrière-plan : les anciennes stats restent accessibles, avec un indicateur « mise à jour en cours ». Message : un export qui recouvre une période déjà importée ne compte pas les écoutes deux fois (dédoublonnage).
- **Confidentialité** : partage avec les amis (tout ou rien en V2).
- **Apparence** : thème (mode sombre par défaut, mode clair à décider à l'étape 7).
- Liens légaux et « Comment on compte tes écoutes ».
- Déconnexion ; Supprimer mon compte et mes données.
- **Sans historique importé** (Paramètres ouverts depuis Importer) : Filtres et Mes imports sont grisés, avec « Après ton premier import ». Le partage avec les amis reste actif : on peut le couper avant d'importer (décidé le 16/12/2026).

## Reporté en V3

- Posters.
- Écran Révélation : top artiste de tous les temps, montré une fois après le premier import (3-4 écrans). À trancher.
- Roue du blind test et duel.
- Frise des écoutes par artiste (album le plus écouté de chaque période) ; éventuellement frise des sorties.
- Évolution du top après un nouvel import (« Vald gagne 2 places »).
- Comparaison de deux artistes.
- Comparaisons : avec un ami (mode comparaison, « Comparer avec moi », artistes en commun) et entre deux périodes.
- Frise chronologique (Stats générales) ; heatmap jours de la semaine × heures.
- Hero de l'accueil : deux colonnes de captures qui défilent en continu (stats d'un côté, jeu de l'autre).
- Course des artistes en grand : un appui la fait pivoter de 90° pour la regarder téléphone à l'horizontale.
- Découvertes, Fidélité, Retours en grâce (aussi dans les récaps).
- Confidentialité par catégorie (option B) ; masquage d'éléments précis (option C, idée).
- Mail de rappel quand l'export devrait être prêt (demandera de réintroduire « J'ai fait ma demande » sur Importer).
- Masquer un import.

## À trancher aux wireframes

