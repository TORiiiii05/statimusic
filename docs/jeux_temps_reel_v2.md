# Jeux en temps réel (son roulette) : discussion du 20/11/2026

Ce document garde la trace d'une discussion sur la partie technique du **son roulette** (et des futurs jeux multijoueurs) et sur la façon de l'organiser par rapport à Statimusic. L'organisation technique est choisie depuis le 06/12/2026 : **option D**, sans serveur de jeu (voir plus bas).

## Rappel du besoin

- Jeu de soirée façon Photo Roulette : un téléphone hôte joue le son, chaque joueur vote sur son propre téléphone, tout doit se mettre à jour en temps réel.
- Un prototype Flask séparé existe déjà (`sites_internet\son-roulette`) : manches de 15 s, nombre de sons réglable, mode test avec bots.

## Décidé à l'arborescence (24-25/11/2026)

- **Jeux V2** : son roulette seulement (décidé le 27/11/2026). Roue du blind test et duel en V3.
- **Historique obligatoire** : un compte sans historique ne peut pas rejoindre une partie. Il arrive sur la page Importer (sans message spécial : celui qui l'a invité lui explique le fonctionnement ; la personne qui n'a pas de compte lit l'explication avant de s'inscrire).
- **Rejoindre** : code à 4 chiffres, QR code affiché sur l'écran de l'hôte, ou lien `statimusic.fr/rejoindre/1234`. Le QR code contient le lien, le lien contient le code. Un joueur non connecté choisit « J'ai un compte » ou « Pas encore de compte », puis revient automatiquement au salon.
- **Salon indépendant du jeu** (appelé « lobby » jusqu'au 26/11/2026) : l'hôte choisit le jeu (avec sa description) et ses réglages ; ajout de bots possible ; après une partie, retour au salon pour rejouer ou changer de jeu sans recréer de partie. Dans la machine à états : un état « salon » auquel on revient après chaque fin de partie.
- **Amis** : icône « ajouter en ami » à côté de chaque joueur du salon (pas en fin de partie, décidé le 01/12/2026).
- **Choix des sons (son roulette)** : en début de partie, chaque joueur voit les sons proposés, peut en retirer ou tout retirer au hasard (reroll). Aucun son n'est joué sans que son propriétaire l'ait vu. Le but n'est jamais de mettre quelqu'un mal à l'aise avec ses écoutes.
- **Écran de partie** : plein écran, sans header ni barre du bas. Le téléphone de l'hôte joue les sons, affiche les questions et sert aussi à voter.

## Décidé aux wireframes (26/11/2026)

- **Lobby renommé « Salon »** dans tout le site.
- **Réglages du son roulette** : 5, 10 ou 15 manches ; durée d'une manche de 10, 15 ou 20 s. Modifiables par l'hôte seulement.
- **Minimum 2 joueurs** pour lancer une partie.
- **Ordre des joueurs** : ordre d'arrivée dans le salon, l'hôte toujours en haut (couronne).
- **Succession de l'hôte** : si l'hôte quitte le salon, le joueur arrivé depuis le plus longtemps devient hôte automatiquement.
- **Hôte qui part en pleine manche** (décidé le 06/12/2026) : le nouvel hôte relance la manche depuis le début, avec le même son (tout le monde l'a entendu en même temps, dans la même pièce). Les votes de cette manche sont effacés. Les scores des manches précédentes sont gardés.
- **Bots** : uniquement dans le compte démo pour les utilisateurs ; gardés pendant le développement pour les tests.
- **Rejoindre une partie déjà commencée** : on entre dans le salon et on attend la partie suivante.
- **Choix des sons** : 15 sons proposés (au lieu de 16) ; retirer un son le remplace immédiatement, sans confirmation ; « Tout changer » remplace les 15 ; une fois validés, les sons restent cachés et l'écran montre qui on attend.
- **Compte à rebours** 5 → 1 en plein écran après le choix des sons, avant la première manche.
- **Fin du traitement d'un import** : pour quelqu'un arrivé d'une invitation, proposer « Rejoindre le salon » si le salon existe encore (simple recherche du code parmi les salons ouverts).
- **Ton** : ne jamais présenter les jeux comme réservés aux soirées.

## Règles de la partie de son roulette (27/11/2026)

- **Déroulé d'une manche** : son en cours + vote (« À qui est ce son ? ») → attente des autres → révélation (pochette, titre, bonne réponse mise en valeur, le son continue de jouer) → passage automatique au classement au bout de 5 s → classement animé (gains de points, changements de place) → l'hôte appuie sur « Continuer ». Les joueurs n'ont pas de bouton sur le classement.
- **Vote** : on peut voter pour son propre son (on peut se tromper sur le sien, c'est voulu). Pas de vote = pas de point.
- **Points d'une bonne réponse** : le joueur le plus rapide à donner la bonne réponse gagne 10 points ; les autres bonnes réponses perdent 1 point par tranche de 2 secondes après la sienne, au minimum 5 points.
- **Likes / dislikes** : un bouton dans le coin du carré du son, séparé du vote. On ne peut pas liker ni disliker ses propres sons.
- **Bonus de fin** : seul le son le plus liké (ou les sons ex aequo) rapporte des points à son propriétaire : nombre de likes × multiplicateur. Multiplicateur des likes = nombre de manches ÷ 5 (5 manches : × 1, 10 : × 2, 15 : × 3). Le son le plus disliké **rapporte** aussi des points à son propriétaire, présenté comme « le son le plus… unique » avec un smiley qui grimace (dents serrées) : nombre de dislikes × multiplicateur (5 manches : × 0,5 ; 10 : × 1 ; 15 : × 1,5), résultat arrondi à l'entier supérieur (3 dislikes × 0,5 = 1,5 → 2 points).
- **Son** : il ne joue que sur le téléphone de l'hôte. Chaque écran de partie a un bouton son on/off (haut-parleur barré ou non) : barré par défaut chez les joueurs, actif chez l'hôte. Si l'hôte part, le son passe sur le téléphone du nouvel hôte.
- **Égalités** : ex aequo (même rang) dans tous les classements.
- **Fin de partie** : son le plus liké (smiley aux yeux en cœur) → « le son le plus… unique » (le plus disliké) → classement final (avec les bonus), « Retour au salon » et « Quitter » pour tout le monde. Pas d'ajout d'ami ici : il se fait dans le salon, et par le lien d'invitation de la page Amis.
- **Classements** : un triangle vers le haut ou vers le bas pour qui a gagné ou perdu des places, sans le nombre de places.
- **Déconnexion** : icône de porte ouverte à côté du joueur ; si c'est l'hôte, un nouvel hôte est désigné automatiquement. Les sons d'un joueur parti passent quand même.

## Ce qu'il faut comprendre (le « pourquoi c'est différent »)

- Une app web classique fonctionne par requête/réponse : le navigateur demande, le serveur répond, et le serveur ne peut jamais parler en premier. Un jeu multijoueur a besoin que le serveur **prévienne** les téléphones (début de manche, nouveaux votes, révélation).
- Trois techniques possibles :
  - **Polling** : chaque téléphone demande l'état toutes les secondes. Simple, ça suffit pour 4 à 10 joueurs.
  - **SSE** : le serveur envoie des messages dans un seul sens. Peu utilisé pour les jeux.
  - **WebSockets** (Socket.IO / Flask-SocketIO) : connexion ouverte dans les deux sens. C'est le standard des jeux type Kahoot, et Socket.IO gère tout seul la reconnexion.
- Le code de partie est indépendant de la technique : c'est l'identifiant du salon, quelle que soit la façon de mettre les écrans à jour.
- Flask **peut** faire du temps réel (Flask-SocketIO). La difficulté vient de l'hébergement : les workers gunicorn classiques bloquent sur les connexions ouvertes, l'état en mémoire n'est pas partagé entre plusieurs workers, et les offres gratuites se mettent en veille. Avec l'option D retenue, Flask ne fait pas de temps réel.
- Points nouveaux, quelle que soit la technique :
  - penser le jeu comme une **machine à états** (salon → choix des sons → compte à rebours → son + vote → révélation → classement → manche suivante → son le plus liké → son le plus disliké → classement final → salon), avec l'hôte comme seule source de vérité ;
  - gérer les **déconnexions** (téléphone en veille, perte du wifi) ;
  - sur mobile, l'**audio** ne peut démarrer qu'après un geste de l'utilisateur (bouton « Lancer » côté hôte) ;
  - **source des extraits** : l'API Deezer fournit des aperçus de 30 s ; Spotify a supprimé les siens pour les nouvelles apps fin 2024 (à vérifier au moment de coder).

## Méthode de travail (décidé)

- Jules ne code pas et n'ouvre pas les fichiers : l'IA écrit tout le code, Jules teste et fait des retours. Le JavaScript côté client ne pose aucun problème.
- Risque identifié : les bugs du temps réel sont intermittents et dépendent du timing et de l'appareil, donc difficiles à décrire avec « ça marche pas ». Pour que la méthode tienne :
  1. **Jules garde la main sur la spec** : la machine à états, ce que voit chaque écran dans chaque état, les événements échangés, les cas limites (un joueur part, l'hôte se déconnecte, personne ne vote).
  2. **Reproduire sans 6 amis** : mode simulation (hôte + N joueurs dans des onglets, bots qui votent au hasard) et tests automatiques qui jouent des parties entières. À demander à l'IA **avant** le jeu lui-même.
  3. **Retours précis** : appareil, état de la partie, action faite, résultat attendu, résultat observé, et logs lisibles (« joueur X a voté en manche 3 ») à copier.
- Savoir expliquer l'architecture (même sans connaître le code) reste utile pour les entretiens.

Ordre proposé : spec → tests + mode simulation → jeu → tests sur vrais téléphones en wifi local → mise en ligne.

## Organisation Statimusic / son roulette : option D choisie le 06/12/2026

| Option | Principe | Pour | Contre |
|---|---|---|---|
| **A. Tout dans Statimusic** | Une app Flask + Flask-SocketIO, jeux dans `/jeux` | Un site, un login, un déploiement | Contraintes temps réel imposées à tout le site ; imports pandas et parties sur les mêmes 512 Mo ; un bug casse tout |
| **B. Deux apps, une base** | `statimusic.fr` (stats) + `jeux.statimusic.fr` (Flask-SocketIO), même Supabase | Chaque app a sa config ; les pannes restent isolées ; évolutions séparées | Deux déploiements ; login partagé à prévoir |
| **C. Jeu indépendant** | Produit à part, jouable sans compte, avec import direct | Porte d'entrée virale vers Statimusic | Pipeline d'import dupliqué ; contredit « compte obligatoire » ; deux marques à faire vivre. Écartée le 23/11/2026 (une seule marque) |
| **D. Sans serveur de jeu** ✅ | Pages dans Statimusic, temps réel via **Supabase Realtime** ; le téléphone de l'hôte tient l'état de la partie | Aucun serveur de jeu à héberger ; le serveur Flask ne s'occupe que des stats ; un gros import ne fait pas ramer une partie | Logique du jeu en JS côté navigateur ; triche possible (sans importance entre amis) ; reprise par un nouvel hôte à prévoir |

**Fonctionnement retenu (option D)** :
- Le téléphone de l'hôte fait l'arbitre : il connaît la manche en cours, compte les points et décide du passage à l'étape suivante.
- Les autres téléphones envoient leurs votes par Supabase Realtime, et l'hôte renvoie à tout le monde ce qu'il faut afficher. Un vote arrive en général en une fraction de seconde.
- L'état de la partie (manche en cours, scores) est enregistré dans Supabase à chaque étape, pour qu'un nouvel hôte puisse reprendre la partie. Il est supprimé à la fin de la partie : aucune donnée inutile n'est gardée.
- Limites de l'offre gratuite de Supabase vérifiées le 06/12/2026 : 200 connexions temps réel en même temps, largement suffisant. Un projet gratuit est mis en pause après une semaine sans activité.
- L'option B reste la solution de repli si des jeux à distance ou plus ambitieux arrivent (1v1 à distance, classements, parties qui durent).

Dans l'arborescence (`arborescence_v2.md`), les jeux sont un onglet de la barre du bas de Statimusic. Le son roulette est vu comme la **porte d'entrée** principale vers Statimusic, en différé : on découvre en jouant chez un ami, on importe, on joue à la partie suivante.

## Principe à retenir dès le cadrage : le « profil de jeu »

**Les jeux ne lisent jamais le .parquet et ne lancent jamais pandas**. Statimusic précalcule pour chaque utilisateur un profil de jeu (top N sons : ISRC, titre, artiste, pochette, URL de l'extrait) rangé dans une table Supabase. Tous les jeux (son roulette, quiz, blind test, 1v1) lisent cette table. C'est le **contrat** entre la partie stats et la partie jeux : tant que la table garde la même forme, chaque côté peut évoluer seul. Ça colle aussi avec l'objectif du précalcul (pages en moins d'1 s).

## Idées de jeu

- **Sélection variée des sons** (idée de Jules, 26/11/2026, à étudier) : choisir automatiquement les sons proposés à chaque joueur en variant au maximum les genres, plutôt qu'au hasard dans son top. Pourquoi : si une seule personne écoute du rap, chaque son de rap la désigne et le jeu devient trop facile ; ses sons pop rendent la partie plus difficile à deviner, donc plus drôle. Obstacle : le projet n'a pas encore de source de genres (cadrage, « Plus tard »). Version possible sans genres : varier les artistes (pas deux sons du même artiste) et mélanger sons très et moins écoutés. Calcul fait au moment du profil de jeu, à l'import. Taille du réservoir (top 1000 ou moins) et source des genres à trancher à l'étape 9.
- **Likes / dislikes et écran de fin de partie** (idée du 23/11/2026) : pendant la partie, chaque joueur peut liker ou disliker le son qui passe. À la fin, un écran façon générique affiche le son le plus liké et le plus disliké, avec la personne à qui il appartient. Pourquoi : on voit le même son associé à la même personne une deuxième fois, ce qui renforce le souvenir de la partie. À intégrer à la machine à états (un état « fin de partie / générique » après la dernière manche).

## Prochaines étapes

- Écrire la spec du son roulette (états, événements, écrans, cas limites) pour la donner à Claude Code.
- Vérifier au moment voulu : disponibilité des extraits Deezer.
