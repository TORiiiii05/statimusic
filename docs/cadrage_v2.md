# Statimusic V2 — Cadrage

*Étape 2 du plan de refonte ✅ (20/11/2026). Mis à jour le 25/11/2026 avec les décisions de l'arborescence (`arborescence_v2.md`), le 26/11/2026 (délais d'export constatés), le 06/12/2026 (hébergement, règle de rapidité ; voir `architecture_v2.md`) et le 07/12/2026 (sources du catalogue, discographie reportée en V3, idées de jeu sur les paroles et de playlist mise en avant).*

## Pour qui

- D'abord : Jules et ses proches.
- Ensuite : des inconnus, le plus possible.
- Plateformes V2 : Deezer, Spotify, YouTube, YouTube Music, avec un historique fusionné quand on en utilise plusieurs. Apple Music : plus tard.
- Bonus : recruteurs qui consultent le portfolio de Jules.

## Pour quoi

Toutes ses écoutes, sur les principales plateformes, depuis toujours, gratuitement — à explorer en stats et en jeux, seul ou avec ses amis.

*Promesse et slogan : voir `plateforme_marque_v2.md`.*

## Langue

- V2 : français.
- V3 : version anglaise.

## Support

- Site responsive, conçu mobile d'abord, utilisable aussi sur ordinateur.
- Installable en PWA (manifest + service worker), ajouté en fin de développement. Mise en avant pendant le traitement de l'import, avec un tuto selon le téléphone (décidé le 02/12/2026).
- Pas d'application native.
- Parcours d'import : la demande d'export sur les plateformes se fait sur ordinateur (rappelé au-dessus des tutos, décidé le 07/12/2026) ; l'import du fichier est possible sur ordinateur et sur téléphone ; la consultation et les jeux se font surtout sur téléphone.

## Compte

- Sans compte : compte démo avec l'historique d'exemple, accès à tout le site, y compris les jeux et la comparaison (contre des amis bots).
- Compte obligatoire dès qu'on importe un historique (e-mail + mot de passe ; prénom ou pseudo pour l'affichage, décidé au lot 3). Création du compte avant le tutoriel d'export. L'historique est enregistré : pas de nouvelle analyse à chaque visite, complété au fil des nouveaux exports (Paramètres > Mes imports).
- Pas de partie de jeu sans historique importé.

## Social

- Système d'amis en V2. Ajout par lien d'invitation ou depuis le salon.
- Lien d'invitation (décidé le 15/12/2026) : un lien permanent par compte ; qui l'ouvre et clique sur « Devenir amis » est ami tout de suite, sans demande à accepter. Le lien change tout seul quand on retire un ami (sinon la personne retirée pourrait revenir). Les demandes à accepter servent à l'ajout depuis le salon.
- Partage activé au départ, annoncé avant de devenir amis. Pas de donnant-donnant : couper son partage n'empêche pas de voir les stats de ses amis (décidé le 15/12/2026).
- Le profil d'un ami suit les filtres de la personne qui regarde ; le calcul se lance à l'ouverture du profil (décidé le 15/12/2026). Aucune plateforme en commun : toutes celles de l'ami.
- Confidentialité V2 : tout ou rien (un ami voit toutes les stats).
- V3 : partage par catégorie (chiffres globaux, top artistes, top sons, top albums) ; idée à garder : masquer des éléments précis, avec un réglage « Exclure aussi des jeux » activé par défaut.

## Monétisation

- V2 : gratuite, sans publicité.
- V3 : bouton de soutien (Buy Me a Coffee).
- Prévu dès la V2 pour plus tard : champ « formule » sur le compte, emplacement possible d'un bandeau dans les maquettes.
- Fonctionnalités payantes : à trancher quand le nombre d'utilisateurs le justifie. Elles imposent de couper l'appoint Deezer (usage non commercial seulement, voir `architecture_v2.md`).

## Identité

Définie à l'étape 3 (`plateforme_marque_v2.md`). Les images (pochettes et photos d'artistes) comptent beaucoup dans l'expérience : un emplacement gris reste l'exception.

## Enjeu principal

L'export des données prend du temps : moins d'une semaine pour Deezer (qui ne prévient pas toujours par e-mail quand les données sont prêtes : il faut aller vérifier sur son compte) ; pour Spotify, l'historique complet est arrivé en moins de 2 jours à chaque export de Jules (Spotify annonce officiellement jusqu'à 30 jours). Les textes du site annoncent « moins d'une semaine » pour Deezer et « 2 jours » pour Spotify. Pendant cette attente, le visiteur peut partir. La page d'accueil publique montre concrètement ce que le site permet (captures, vidéos), et le compte démo permet d'explorer le vrai site sans rien importer.

## Données

- Un seul pipeline d'import : quel que soit l'export (Deezer `.xlsx`, Spotify `.json` / `.zip`, Google Takeout `watch-history` en `.html` (format proposé par défaut) ou en `.json`), il produit un historique propre en `.parquet`, toujours avec les mêmes colonnes, remplies correctement.
- Plusieurs fichiers de plusieurs plateformes peuvent être déposés en une fois.
- Les données manquantes sont complétées par API : durées des vidéos YouTube (API YouTube Data), identifiant de son pour Spotify et YouTube.
- Chaque son a un identifiant interne qui permet de rapprocher les écoutes entre plateformes (l'ISRC est un identifiant parmi d'autres, décidé le 06/12/2026).
- Toutes les fonctionnalités partent de cet historique.
- Les indicateurs de la vue par défaut et les recommandations sont précalculés à l'import : ces pages lisent des résultats prêts, sans recalcul à l'affichage. Les filtres sont calculés à la demande puis gardés (décidé le 06/12/2026).

### Import en 5 minutes maximum

Objectif : site utilisable 5 minutes au plus après le dépôt de l'historique (100 000 écoutes). Les stats n'attendent pas le catalogue : l'export donne déjà titres, artistes et secondes écoutées. Leviers :

1. **Catalogue commun** (décidé le 07/12/2026) : base partagée de sons et d'artistes construite avec MusicBrainz (infos des sons) et Cover Art Archive (pochettes), remplie au fil des imports, en arrière-plan. Plus de préchargement depuis les classements Deezer. Un son cherché une fois l'est pour tous les utilisateurs. Sons : identifiants, titre, artiste, album, durée, date de sortie, adresse de la pochette (jamais les images). Artistes : identifiant, nom, adresse de la photo. Détail des sources, dont l'appoint Deezer et les photos d'artistes, dans `architecture_v2.md`.
2. **Rapprochement local d'abord** : titre et artiste nettoyés comparés au catalogue ; appel API seulement pour les sons absents.
3. **Priorité aux sons les plus écoutés** : toutes plateformes confondues, les sons qui représentent l'essentiel du temps d'écoute sont identifiés en premier. Le site s'ouvre alors avec l'historique fusionné complet de toutes les plateformes. Les fonctionnalités qui demandent l'identification de tous les sons (liste dans `arborescence_v2.md`) sont signalées « bientôt disponible » et s'activent quand la longue traîne est terminée, en arrière-plan.
4. **Artistes absents du catalogue** : leur photo est récupérée en arrière-plan juste après l'ouverture du site, pas pendant l'import ni à l'affichage de la page. Si la page d'un de ces artistes est ouverte avant la fin, la photo s'affiche dès qu'elle arrive.

Mesures faites (taille du catalogue, sons trouvés, conditions Deezer, couverture MusicBrainz) : voir `architecture_v2.md`, « Résultats des mesures ».

- L'import tourne en arrière-plan : l'utilisateur peut quitter la page ou explorer le compte démo.
- Pas d'e-mail en V2 pour signaler la fin du traitement ni pour rappeler l'export.

## Règles de données

### Écoutes et durées

- **Écoute valide** : à partir de 10 s réellement écoutées (seuil passé de 30 s à 10 s au lot 5d, décidé par Jules le 13/12/2026 après comparaison avec son Wrapped Spotify). Les écoutes plus courtes sont gardées et marquées (calcul des skips). Les anciens historiques suivent la règle sans réimport : la validité est recalculée à partir des secondes.
- **Temps d'écoute** : temps réellement écouté, pas la durée du titre.
- **Durée écoutée YouTube** : estimée par le plus petit de : durée de la vidéo (API), temps jusqu'à l'écoute suivante.
- **Skip** : écoute de moins de 10 s. Le taux de skip ne s'affiche que pour les titres lancés au moins 10 fois, et skippés au moins une fois. Les sons de moins de 10 s (intros, interludes) n'entrent pas dans les plus skippés, ni pour eux ni pour leurs artistes : on les reconnaît à l'historique (écoute la plus longue sous 10 s et d'au moins 5 s, au moins 2 écoutes arrivées au bout, et au moins la moitié des écoutes qui s'arrêtent à 2 s près au même endroit, la fin du son ; décidé le 13/12/2026, garde-fou des 2 écoutes ajouté au lot 5d). Ces sons courts comptent partout comme des sons classiques (codé au lot 5d) : une écoute arrivée au bout (à 2 s près) est une écoute valide, pour le nombre d'écoutes, les classements, la découverte, la course et les recos.
- **Ce que comptent les skips** (décidé le 06/12/2026) : leurs secondes comptent dans le temps total et dans les minutes des tops ; ils ne comptent pas dans le nombre d'écoutes ; un artiste n'est compté que s'il a au moins une écoute valide. De même, un son ou un album n'entre dans les classements qu'avec au moins une écoute valide ; à égalité de temps, le plus d'écoutes passe devant, puis la découverte la plus ancienne (décidé le 06/12/2026).
- **Minutes par jour** (décidé le 06/12/2026) : temps total ÷ nombre de jours calendaires, du jour de la première écoute à celui de la dernière, inclus (la V1 divisait par les jours avec écoute).
- **Mix** : sur YouTube, une vidéo de plus de 10 min est un mix. Comptée dans le temps total, exclue de tous les tops (artistes, sons, albums, décidé le 10/12/2026), avec ses propres indicateurs. Règle non appliquée à Deezer et Spotify, qui n'ont pas de mix.

### Musique uniquement (YouTube)

Vlogs, tutos et autres vidéos non musicales sont ignorés. Détection par couches, de la plus sûre à la moins sûre :

1. Écoute venant de YouTube Music → musique (podcasts exclus).
2. Chaîne « Artiste - Topic » → musique.
3. Vidéo retrouvée dans un catalogue (recherche titre + artiste dans le catalogue commun, MusicBrainz) → musique, avec l'identifiant du son.
4. Sinon, combinaison d'indices : catégorie « Musique » ou thème musical (`topicDetails`), titre au format « Artiste - Titre (Official Video / Audio / Lyrics) », durée plausible → musique probable. Décidé le 14/12/2026 : une vidéo reconnue seulement par ces indices doit avoir été vue au moins 2 fois dans l'import (vue une seule fois : presque toujours une interview ou un sketch, environ 1 % du temps sur l'historique de Jules).
5. Sinon → ignorée.

Validation au lot 4b : Jules étiquette à la main un échantillon de 200 vidéos de son export Takeout ; mesure des sons ratés et des vidéos non musicales retenues ; réglage des couches 4 et 5.

### Regroupement et rattachement

- **Artistes d'une vidéo YouTube** (décidé le 14/12/2026) : dans un titre « A x B - Titre », « x » entouré d'espaces sépare deux artistes.
- **Versions** : single, album, remaster d'un même morceau regroupés en une seule chanson (titre nettoyé + artiste principal). Live, remix et versions accélérées restent séparés.
- **Featurings** : l'écoute compte en entier pour chaque artiste crédité.
- **Doublons** : dédoublonnage automatique sur plateforme + horodatage + titre lors d'un nouvel import (pour YouTube et YouTube Music, l'identifiant de la vidéo remplace le titre, décidé le 11/12/2026). L'utilisateur en est prévenu au moment d'ajouter un export (une période déjà importée ne compte pas deux fois). Des plateformes utilisées pendant la même période ne se gênent pas : chaque écoute garde sa plateforme.
- **Sons non reconnus** : gardés, avec le titre de la vidéo et le nom de la chaîne comme artiste.

### Temps et affichage

- **Fuseau horaire** : toutes les dates converties dans le fuseau de l'utilisateur, choisi à l'inscription (Europe/Paris par défaut). Pas d'infobulle sur les visuels horaires (décidé le 02/12/2026) : le fuseau est choisi à l'inscription et modifiable dans Paramètres.
- **Nuit** : de 21 h à 6 h.
- **Date de découverte** : première écoute valide dans l'historique, affichée avec la mention « depuis le début de ton historique ».
- **Affichage des durées** : secondes en dessous d'1 min ; minutes seules sans heure complète ; « 3 h 25 » en dessous de 10 h ; heures seules à partir de 10 h, y compris pour les gros totaux (jamais en jours). Arrondi à l'unité inférieure (42,75 min → « 42 min »), décidé le 06/12/2026. Heure pile : « 3 h » ; minutes sur deux chiffres : « 3 h 05 ».
- **Unité par défaut** : minutes. Bascule possible vers le nombre d'écoutes.
- **Période par défaut** : tout l'historique (décidé le 26/11/2026).

## Contraintes

- Gratuit. Hébergement (décidé le 06/12/2026) : Flask sur Heroku Basic grâce au crédit Heroku du pack étudiant GitHub, Supabase en offre gratuite, même région européenne pour les deux. Détails et échéances dans `architecture_v2.md`.
- Pas de date butoir : tout est fait proprement, design compris, étape par étape.
- Rapidité (précisée le 06/12/2026) : la vue par défaut et tout filtre déjà utilisé affichent leur contenu principal en moins d'1 seconde (LCP < 1 s sur mobile) ; un nouveau filtre prend quelques secondes au maximum, avec un indicateur de chargement. Les éléments secondaires (pochettes, photos) peuvent arriver après. Heroku Basic ne se met pas en veille, ce qui rend l'objectif tenable.
- Mémoire : 512 Mo sur Heroku Basic. Un gros historique est traité par morceaux à l'import.
- Import : site utilisable 5 minutes maximum après le dépôt de l'historique.
- Données personnelles d'inconnus : mentions légales, politique de confidentialité et suppression des données obligatoires.

## Fonctionnalités V2

Développées par lots, dans cet ordre.

### Lot 1 — Import, compte, données

- Import Deezer, Spotify, YouTube, YouTube Music, plusieurs fichiers en une fois.
- Historique fusionné toutes plateformes.
- Catalogue commun de sons et d'artistes (MusicBrainz, Cover Art Archive), rempli en arrière-plan.
- Répartition des écoutes par plateforme dans le temps.
- Suivi de la progression pendant l'import.
- Tutoriels d'export par plateforme (rédigés par Jules).
- Ajout et mise à jour d'exports depuis Paramètres > Mes imports, traités en arrière-plan. Retrait d'un import tenté en V2 (confirmation, puis nouvelle analyse).
- Compte, déconnexion, suppression du compte et des données.
- Compte démo avec amis bots.
- Mentions légales, politique de confidentialité.

### Lot 2 — Vue d'ensemble (Stats générales, une seule page avec raccourcis)

- Recherche dans le header (règles décidées le 14/12/2026) : dans tout l'historique, quelle que soit la période ; texte au début d'un mot du nom, accents, majuscules et ponctuation ignorés ; un son est aussi trouvé par ses artistes (featurings compris) ; une liste mélangée de 8 résultats au plus, moins s'il y en a moins, « Rien dans ton historique pour ça. » s'il n'y a rien ; ordre : nom qui commence par le texte, puis autre mot du nom, puis son trouvé par son artiste, à égalité le plus écouté ; jamais ce qui n'a été entendu que sur YouTube classique (noms tirés de titres de vidéos), sauf pour un compte qui n'a importé que YouTube ; filtres dans Paramètres (période avec préréglages et dates libres, minutes (défaut) ↔ écoutes, plateformes).
- Tops artistes, sons, albums (podium à 3), et pages « top complet ».
- Temps d'écoute total ; minutes moyennes par jour ; nombre d'artistes différents.
- Écoute au fil des années et des mois (même visualisation, bascule), avec accès au récap de chaque année ou mois.
- Course des artistes animée, avec choix du nombre d'artistes (3, 5, 7) : une session de développement maximum pour l'animation ; si elle n'aboutit pas, courbe fixe en V2 et animation plus tard. V3 : version pivotée à 90° pour le téléphone à l'horizontale.
- Répartition des écoutes par plateforme.
- Écoute au cours de la journée (horloge).
- Artistes et sons les plus skippés.
- Mix les plus écoutés (avec page top des mix).
- Récap de n'importe quelle année ou n'importe quel mois : chiffres clés, top 5 (top 50 en « Tout voir »), course des artistes. Ignore la période choisie, suit l'unité et les plateformes.
- Reportés en V3 : frise chronologique, Découvertes / Fidélité / Retours en grâce, comparaison entre périodes, heatmap jours × heures.

### Lot 3 — Pages détail

**Artiste** : photo ; classement parmi ses artistes ; temps d'écoute ; top titres et top albums (bascule) ; date de découverte et premier son écouté ; courbe du temps d'écoute ; albums de l'artiste présents dans l'historique (année de sortie, temps d'écoute). Reportés en V3 (décidé le 07/12/2026) : bandeau nombre d'albums et de sons sortis, part de la discographie écoutée et discographie complète, car aucune source ne donne un nombre d'albums fiable sans un tri à tester. Retirés : part des écoutes totales. Reporté en V3 : frise des écoutes (album le plus écouté par période).

**Album** : durée ; date de sortie ; date de découverte ; temps d'écoute ; écoutes dans le temps ; titres triés par écoute ou dans l'ordre de l'album ; classement parmi tous ses albums ; classement parmi les albums de l'artiste. Plan B si les appels API sont trop lents : retirer l'ordre de l'album et la durée de l'album. Décidé le 13/12/2026 : plan B appliqué (seulement « Tes plus écoutés », pas de durée de l'album).

**Son** : pochette ; durée ; date de sortie ; album ; artistes ; date de découverte ; temps d'écoute ; nombre d'écoutes ; courbe dans le temps ; classement parmi tous ses sons ; classement parmi les sons de l'artiste.

**Recommandations sur chaque page « À la même période »** (décidé le 26/11/2026) : uniquement dans l'historique de l'utilisateur, pour naviguer dans le site. Ce que l'utilisateur écoutait pendant les mêmes périodes que l'élément affiché (avant comme après, pas seulement dans la même session). Artiste et son : artistes + sons ; album : artistes + sons + albums. Précalculées à l'import pour les éléments les plus écoutés, à la demande pour les autres (voir `architecture_v2.md`). Calcul à définir au lot 5 ; piste : comparer l'écoute mois par mois et corriger par la popularité, pour que les artistes les plus écoutés n'apparaissent pas partout. L'ancienne règle (enchaînements dans une session, lift) est remplacée.
Calcul décidé le 13/12/2026 (lot 5c) : on prend les jours où l'élément a été écouté ; pour chaque candidat, p = sa part de l'écoute ces jours-là, q = sa part habituelle ; score p × log(p/q), gardé seulement si p > q et au moins 2 jours en commun. L'écoute de l'élément lui-même est retirée des deux parts. Exclus : l'élément, ses artistes, leurs sons et albums (pas les sons de l'artiste sur sa propre page) ; les mix. 10 artistes et 10 sons (et 10 albums sur une page album). Les recommandations suivent la période choisie ; trop peu de jours : « Pas encore assez d'écoutes pour te proposer quelque chose. »

**Discographie** (page artiste, décidé le 14/12/2026) : sans les singles (« single » dans le titre, ou un seul son écouté, du même titre que l'album).

**Seuil des pages détail précalculées** (décidé le 13/12/2026, mesuré le 14/12/2026) : les 200 premiers artistes, albums et sons de la vue par défaut, précalculés à l'import ; les autres et toute vue filtrée, à la demande (quelques secondes).

**Courbes** (retirées le 14/12/2026 : elles répétaient le graphique « Temps d'écoute par plateforme » avec moins d'information ; ce graphique passe au même pas, jours, semaines ou mois, et s'affiche même avec une seule plateforme) : de la première écoute à la fin de l'historique ; avec une période plus courte, la courbe zoome sur la période, en jours (un mois ou moins), en semaines (jusqu'à un an), en mois au-delà.

### Lot 4 — Social

- Système d'amis (lien d'invitation, salon).
- Profil d'un ami : ses stats, même mise en page que Stats générales.
- Reporté en V3 : mode comparaison avec un ami (temps total, tops, artistes en commun, horloge) et bouton « Comparer avec moi ».

### Lot 5 — Jeux

- Tous les jeux musicaux font entendre des extraits des sons. Source à trancher au lot 8 de développement : le widget Deezer fonctionne, mais les conditions Deezer excluent un jeu basé sur les enregistrements (voir `architecture_v2.md`).
- Format écran partagé : le téléphone de l'hôte joue les extraits, affiche les questions et sert aussi à voter ; les joueurs rejoignent avec un code à 4 chiffres, un QR code ou un lien, et répondent sur leur téléphone, en temps réel, dans la même pièce.
- Salon indépendant du jeu : l'hôte choisit le jeu et ses réglages, et peut enchaîner plusieurs jeux sans recréer de partie ; bots dans le compte démo.
- Jeu V2 : son roulette seulement (règles et organisation technique dans `jeux_temps_reel_v2.md`). Roue du blind test (son au hasard parmi le top 1000) en V3.

## Plus tard

- Import Apple Music.
- V3 : version anglaise ; bouton de soutien.
- V3 : poster « soleil » (dégradé de pochettes), réglable : période, nombre de pochettes, format (story, carré, A4). Onglet Posters « en travaux » en V2.
- V3 : écran Révélation du top artiste de tous les temps, après le premier import (à trancher).
- V3 : évolution du top après un nouvel import.
- V3 : comparaison de deux artistes ; comparaison avec un ami et entre périodes.
- V3 : confidentialité par catégorie, masquage d'éléments précis.
- V3 : mail de rappel quand l'export devrait être prêt (consentement explicite requis).
- V3 : masquer un import. Retirer un import est tenté en V2 (avec confirmation et nouvelle analyse), reporté en V3 si trop complexe.
- V3 : roue du blind test.
- V3 : jeu « Complète les paroles » (idée du 07/12/2026). À vérifier avant de le prévoir : les paroles sont protégées par le droit d'auteur, il faut une source qui accorde le droit de les afficher (API de paroles sous licence, souvent payante ou limitée à des extraits).
- V3 : playlist mise en avant (idée du 07/12/2026) : chaque utilisateur choisit une playlist de sons à faire écouter à ses amis, affichée sur son profil ; ses amis peuvent noter ou commenter chaque son. À préciser : comment écouter sans connexion aux plateformes (liens vers Spotify, Deezer ou YouTube grâce aux identifiants du catalogue), et qui voit les notes et commentaires.
- V3 : bandeau de la discographie sur la page artiste (nombre d'albums et de sons sortis, part écoutée), avec un tri des sorties MusicBrainz à tester (sorties officielles, sans compilations ni lives).
- V3 : filtre « Wrapped 2026 » (ou d'une autre année, et l'équivalent pour Deezer, YouTube…) (idée de Jules, 13/12/2026) : retrouver exactement les chiffres du résumé de fin d'année de la plateforme, puis explorer son historique à partir de là. À vérifier avant de le prévoir : la période couverte par chaque résumé (celui de Spotify s'arrête avant la fin de l'année, à une date qu'il ne publie pas) et ses règles de calcul, qui ne sont pas publiques. Sans elles, les chiffres s'approcheront du Wrapped sans l'égaler.
- Duel de blind test.
- Questionnaire sur soi ou sur un ami (dont « artiste de la nuit », « ta dernière obsession », « devine ton son n°1 »).
- Alphabet des artistes à deviner.
- Affiche de festival et autres visuels partageables.
- Followers / fans d'un artiste.
- Filtre par genre (source des genres à trouver ; servirait aussi à la sélection variée des sons du son roulette, voir `jeux_temps_reel_v2.md`).
- Âge moyen des sons.
- Carte des pays d'origine des artistes.
- Mesure d'audience.

## Abandonné

- Import SoundCloud (pas d'export d'historique connu).
- Correction des données par l'utilisateur.
- Calendrier heatmap des jours écoutés.
- Records (plus longue série, son le plus écouté en un jour…).
- Comparaison avec tous les utilisateurs.
- Score mainstream / originalité.
- Chat IA / « roast ».
- Connexion Spotify en direct.
- Catalogue préchargé depuis les classements Deezer (07/12/2026 : contraire aux conditions de l'API Deezer).
- Publicité en V2, poster payant.
- Application native.
