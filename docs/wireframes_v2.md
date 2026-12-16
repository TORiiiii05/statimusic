# Statimusic V2 — Wireframes

*Étape 5 du plan de refonte (en cours depuis le 26/11/2026). Canvas des versions numériques : https://claude.ai/artifact/GcWrqq16vHGwTbgfDX219P — ce fichier dit ce qui est décidé pour chaque écran ; le canvas le montre.*

## Méthode

- Jules dessine à la main, au format téléphone, les pages dont le contenu n'est pas évident. Les pages standard (connexion, inscription, 404) et celles dont le contenu est déjà clair sont faites directement en numérique.
- Chaque wireframe envoyé est mis au propre tout de suite sur le canvas Claude Design, et relu par Jules pendant qu'il l'a en tête.
- Niveaux de gris, sans logo ni couleur (seule exception : le rouge des messages d'erreur). L'identité visuelle relève de l'étape 7.
- Étape 7 : import des écrans du canvas dans Figma (plugin html.to.design ou équivalent), comme calques de référence sous les vraies maquettes et leurs composants.
- Étape 6 : test auprès des proches à partir des versions numériques.

## Pages faites

### Salon (ex-lobby) ✅
- Code du salon en haut ; QR code en haut à droite, plein écran au toucher (avec le code et le lien `statimusic.fr/rejoindre/1234` copiable, seul endroit où le lien apparaît).
- Jeu en liste déroulante + description courte ; réglages en pastilles : manches 5 / 10 / 15, durée 10 / 15 / 20 s. Modifiables par l'hôte seulement ; les joueurs voient le jeu et les réglages en texte simple.
- « Lancer la partie » entre la description et la liste des joueurs, pour l'hôte, à partir de 2 joueurs. Les joueurs voient à la place « En attente que [hôte] lance la partie… ».
- Joueurs dans l'ordre d'arrivée, hôte en haut avec une couronne à droite du prénom. Icône d'ami : ajouter (+), demande envoyée (+ grisé), déjà ami ; aucune icône à côté de son propre nom. Retirer un ami : seulement depuis la liste d'amis.
- Bots seulement dans le compte démo (et en développement pour les tests).
- « Quitter le salon » en bas, centré, bien visible. Si l'hôte part, le joueur arrivé depuis le plus longtemps devient hôte.

### Choix des sons (son roulette) ✅
- Plein écran. Rappel en haut : « Son roulette · 10 manches · 15 s · 4 joueurs ».
- « Choisis tes sons » + phrase d'aide. 15 sons en grille 3 × 5 : pochette, titre, artiste, croix toujours visible. La croix remplace le son immédiatement, sans confirmation.
- « Tout changer » et « C'est bon », avec texte sous l'icône.
- Après validation : « Tes sons sont prêts » au centre, « En attente de Tom et Inès… », et le tableau des joueurs avec leur état. Pas de rappel des sons choisis.
- Puis compte à rebours 5 → 1 en plein écran, avant la première manche.

### Rejoindre une partie ✅
- Saisie du code (4 cases, clavier numérique), « Rejoindre », rappel qu'on peut scanner le QR code. Le bouton ne bouge pas quand l'erreur apparaît.
- Code faux : « Pas de salon en cours avec ce code ».
- Non connecté (par code, QR ou lien) : « Salon #1234 », « J'ai un compte » / « Pas encore de compte ».
- « Pas encore de compte » : écran « Pas de partie maintenant, mais la prochaine sera pour toi », délais d'export (moins d'une semaine pour Deezer, 2 jours pour Spotify), cas « tu as déjà ton fichier ? », bouton « J'ai compris » → inscription → Importer. Texte rédigé par Jules.
- Partie déjà commencée : on entre dans le salon avec « Attends un peu que la partie se finisse, tu pourras rejoindre la prochaine ».
- Arrivée par lien ou QR : pas de message, on arrive directement dans le salon.

### Pages détail (artiste, album, son) ✅
Communs aux trois : flèche retour et pastille de la période en haut (tout l'historique par défaut) ; la page suit la période de Stats générales, et la courbe zoome sur la période ; titre de courbe « [Nom] au fil du temps » ; découverte avec « depuis le début de ton historique » ; info qui arrive avec du retard : un tiret ; recommandations « À la même période » en bas ; tout nom ou pochette mène à sa page, sans soulignement (la façon de montrer que c'est cliquable se décide au design) ; les bascules (« Top titres / Top albums », « Tes plus écoutés / Ordre de l'album ») sont de simples onglets soulignés, discrets ; « Tout voir » au-dessus de la liste ; image du haut à la même taille sur les trois pages (220 px : photo ronde pour l'artiste, pochette carrée pour l'album et le son) ; dans les recommandations, photos d'artistes et pochettes à la même taille ; barre du bas.

- **Artiste** : photo ronde, nom, « #1 de tes artistes · 420 h » ; bandeau « 8 albums · 72 sons · 82 % écoutés » avec une barre et une infobulle « i » (tout l'historique, quelle que soit la période) ; bascule discrète « Top titres / Top albums » (5 lignes, « Tout voir » → Top complet filtré sur l'artiste) ; « Découvert le 02/02/2018 avec Seum » ; courbe ; discographie (pochette, titre, année de sortie, heures, « pas écouté ») ; « À la même période » : artistes puis sons. Pas de part des écoutes totales. Plan B si l'API est trop lente : sans bandeau, discographie limitée aux albums de l'historique.
- **Album** : pochette carrée, titre, artiste, année de sortie ; « #3 de tes albums · #1 des albums de Vald · 88 h » ; découverte avec le premier son écouté ; titres avec bascule « Tes plus écoutés / Ordre de l'album » (gardée en V2 avec le même plan B que le bandeau : retirée, avec la durée de l'album, si les appels API sont trop lents) ; courbe ; « À la même période » : artistes, sons, albums.
- **Son** : pochette, titre, artiste et album sur la même ligne, date de sortie et durée ; cartes « 12 h 40 d'écoute » et « 214 écoutes » ; « #12 de tes sons · #1 des sons de Vald » ; découverte ; courbe ; « À la même période » : artistes puis sons.

### Partie — son roulette ✅ (points ouverts ci-dessous)
- Manche : bandeau « Son roulette · Manche 3 / 10 » ; « À qui est ce son ? » ; carré neutre (icône lecture), like / dislike en haut à droite du carré ; barre de progression = minuteur ; prénoms en grille de 2 colonnes (porte ouverte à côté d'un joueur déconnecté).
- Attente : son vote en noir, les autres prénoms grisés, « En attente de … ».
- Révélation : « C'était le son de Léa », pochette, titre et artiste ; bonne réponse en noir avec une coche, son propre vote en pointillés ; passage automatique au classement après 5 s.
- Classement après chaque manche : rang, prénom, points, gain animé, triangle vers le haut ou le bas pour un changement de place (sans le nombre de places) ; « Continuer » pour l'hôte seulement.
- Bouton son on/off en haut de chaque écran de partie (barré chez les joueurs, actif chez l'hôte).
- Fin : son le plus liké (smiley aux yeux en cœur, nombre de likes, pochette, propriétaire, points gagnés) → « le son le plus… unique » (le plus disliké, smiley qui grimace, points gagnés) → classement final, « Retour au salon » et « Quitter ». Pas d'ajout d'ami en fin de partie.
- Règles de score : `jeux_temps_reel_v2.md`.

### Importer ✅
- Une seule page, ordinateur et téléphone, avec le moins de texte possible : « Importe ton historique », « Dépose un ou plusieurs fichiers : Deezer, Spotify, YouTube et YouTube Music. », zone de dépôt avec seulement « Choisir mes fichiers » et les formats (.xlsx · .json · .zip · .html). Le glisser-déposer marche sur ordinateur sans être écrit.
- Phrase sous le dépôt : « Tes données servent uniquement à calculer tes stats. Elles ne sont jamais revendues. » + lien vers la politique de confidentialité.
- Bandeau « Découvre Statimusic sans attendre » → compte démo (compte simulé, à personne, entièrement précalculé).
- « Comment obtenir mon historique ? », sous forme de FAQ : Spotify, YouTube et YouTube Music, Deezer, en tutos dépliables indépendants (on peut en ouvrir plusieurs à la fois, pour qui fait plusieurs exports) avec logo (si les règles des marques le permettent), délai, étapes numérotées, une capture d'écran, un conseil. Seul le tuto Spotify est ouvert par défaut. Textes de Jules (Spotify, Deezer) ; YouTube rédigé par Claude (format par défaut gardé, pas d'étape JSON), à vérifier sur un vrai export.
- Fichiers choisis listés avec leur plateforme détectée, puis « Lancer l'import ».
- Fichier refusé : « Aïe, le site n'aime pas trop cette musique-là » + « Ce fichier ne correspond pas à un historique d'écoute. » sur le fichier concerné ; « Lancer l'import » grisé tant qu'il n'est pas retiré (décidé : on retire le mauvais fichier, on n'importe pas seulement les bons).
- Retirés : « J'ai fait ma demande », l'état « en attente d'export », le message spécial pour une invitation.

### Stats générales ✅ (points ouverts ci-dessous)
- Header : logo, champ de recherche « Un artiste, un son ? » (suggestions sous le champ, pas de plein écran), Amis, Paramètres. Barre du bas en icônes : graphique, œil, manette.
- Une seule page avec raccourcis collés en haut (Résumé · Tops · Évolution · Habitudes · Récap ; la rangée défile à l'horizontale si elle dépasse), un titre par visualisation, pas de grands titres de section.
- Résumé : 3 chiffres (temps total, par jour, nombre d'artistes). Puis podiums top artistes / sons / albums sur le modèle de la V1 (n°1 au centre et plus grand, sans contour ; nom, durée, « #1 » mis en valeur ; petite flèche ronde à droite, centrée en hauteur, au lieu d'un « Tout voir » écrit).
- Rappel des filtres actifs sous les raccourcis, qui ouvre les filtres.
- Écoute au fil du temps (bascule Années / Mois, une barre ouvre son récap), course des artistes animée (pastilles 3 / 5 / 7, pas de plein écran), répartition par plateforme (la plus écoutée en bas), horloge en disque (forme arrondie avec contour et zone grise, trou au centre, heures 0 h · 6 h · 12 h · 18 h écrites à l'intérieur du trou), skips artistes et sons (5 chacun, taux, « Tout voir » à droite du titre → page Top skips), mix les plus écoutés (podium + « Tout voir », caché sans YouTube), récap (5 derniers mois et 5 dernières années, le plus récent en plus gros, « Voir plus » qui ajoute 5 éléments sur place à chaque appui, avec un nouveau « Voir plus » en dessous ; ligne « Plateformes : … » au-dessus, qui ouvre Paramètres > Filtres, décidé par Jules le 14/12/2026). Récap (et son top) sans écoute sur les plateformes choisies : « Rien d'écouté sur ces plateformes à cette période. Coches-en d'autres pour voir ton récap. » (validé par Jules le 14/12/2026).
- Barre du bas (téléphone) : toujours visible en bas de l'écran.
- Header (tout le site, accueil public compris) : collé en haut, il se cache quand on descend et réapparaît dès qu'on remonte ; les raccourcis de Stats générales suivent le même mouvement.
- Top skips : onglets Artistes / Sons, liste de 10 avec le nombre de lancements et le taux de skip, rappel de la règle (moins de 10 s, titres lancés au moins 10 fois).
- Compte démo : bandeau fin en couleur d'accent sous le header, entièrement cliquable vers Importer.
- État vide : « Ay caramba, pas assez de données sur la période » + bouton vers les filtres.
- Récap d'une année ou d'un mois : 3 chiffres, top 5 artistes / sons / albums (« Tout voir » → top 50), course des artistes.
- Paramètres > Filtres : période, unité, plateformes, pour tout le site.
- Ordinateur (décidé le 02/12/2026) : menu en haut (logo, Stats · Posters · Jeux, recherche, Amis, Paramètres), rangée de raccourcis collée dessous avec le rappel des filtres à droite. Contenu en grille : 3 chiffres sur une ligne, 3 podiums côte à côte, graphiques deux par deux (évolution + course, plateformes + horloge), skips artistes, skips sons et mix sur une ligne, récap en pleine largeur. Pas de barre du bas.

### Traitement ✅
- Moment DVD, barre de progression, étape en cours, puis « Compte environ 2 minutes pour un gros historique. Tu peux quitter la page, ça continue sans toi. » (pas de temps restant calculé, décidé le 14/12/2026).
- Fin : « Ton historique est prêt » et « Voir mes stats », sans ouverture automatique (décidé le 14/12/2026). Échec : « Aïe, ça a sauté », l'explication et « Retour à Importer ». Suivi perdu (réseau) : « On a perdu le fil » et « Réessayer » ; compte déconnecté : « Tu as été déconnecté » et « Me reconnecter » ; dans les deux cas l'import continue.
- Section « Une dernière manip, promis » : installer l'appli sur l'écran d'accueil. iPhone : 3 étapes (Partager → Sur l'écran d'accueil → Ajouter) + capture. Android : bouton « Installer l'appli » + solution de secours par le menu ⋮. Lien « Plus tard ».
- Sur ordinateur, la section d'installation n'apparaît pas (pas de QR code).
- Fin du traitement pour qui arrive d'une invitation : « Ton historique est prêt », « Rejoindre le salon » / « Aller à l'accueil ».

### Accueil public ✅ (ordinateur et téléphone)
- Header : logo, Connexion, « Découvrir sans attendre », « Importer ton historique » (sur téléphone : Connexion + « Importer »).
- Hero : « Explore ta musique », « Découvre ton artiste le plus écouté depuis toujours, et celui de tes amis. » (provisoires), CTA, capture à droite. V3 : deux colonnes de captures qui défilent (stats et jeu).
- Bandeau gris des plateformes compatibles : logo + nom.
- « Des stats dans tous les sens » : capture, texte, « Découvrir sans attendre », capture.
- « Un son passe, à qui est-il ? » : texte sur le son roulette (inspiré de Photo Roulette, la règle en deux phrases) + capture d'un résultat de manche.
- « Comment ça marche » : 3 blocs numérotés (demande ton historique, explore en attendant, importe tes fichiers).
- Pas de section « promesses » (retirée : elle répétait « Comment ça marche »). Sur téléphone, une seule image pour les stats : la course des artistes, animée.
- Boutons « Découvrir sans attendre » cachés jusqu'au lot 9, « Rejoindre une partie » jusqu'au lot 8 (décidé le 14/12/2026).
- Pied de page : Rejoindre une partie, lien vers Spotify (aussi dans Paramètres > À propos), Comment on compte tes écoutes, mentions légales, confidentialité.

## Décisions qui touchent d'autres pages

- **Traitement** : à la fin, pour quelqu'un arrivé d'une invitation, si le salon existe encore : « Rejoindre le salon » / « Aller à l'accueil » ; sinon Stats générales.
- **Ton** : jamais de « ce soir » ni de « soirée » dans les textes du site.
- **Stats générales** : période par défaut = tout l'historique.
- **Nouvelle page** « Comment on compte tes écoutes », depuis Paramètres et les infobulles.
- **Donnée pas encore prête** (règle pour tout le site) : « bientôt disponible » là où il y a la place (bandeau, carte), un tiret dans les endroits étroits (case de tableau, petit chiffre).

## Pages faites directement en numérique ✅ (02/12/2026)

Rangée « Autres pages » du canvas. Contenu repris de l'arborescence ; les textes marqués (C) sont proposés par Claude et restent à relire.
- **Connexion** : e-mail, mot de passe, « Mot de passe oublié ? », « Se connecter », « Créer un compte » en bas.
- **Mot de passe oublié** : e-mail, « Envoyer le lien » (C).
- **Inscription** : prénom ou pseudo (affiché sur le site, pas unique, jamais utilisé pour se connecter ; décidé le 10/12/2026), e-mail, mot de passe, fuseau horaire (Europe/Paris), ligne « En créant ton compte, tu acceptes la politique de confidentialité » (C), « Créer mon compte » → Importer.
- **Jeux** : « Créer une partie », « Rejoindre avec un code », puis une carte par jeu (son roulette : image, description courte (C)) et « D'autres jeux arrivent bientôt » (C).
- **Amis** : bloc « Invite tes amis » avec le lien et « Copier » ; demandes reçues (Accepter / Refuser) ; liste d'amis, retrait par le menu « ⋯ ». Sous le lien : « Toute personne qui a ce lien peut devenir ton ami et voir tes stats. » Sans ami : « Personne pour l'instant. Envoie ton lien, ça devrait s'arranger. » (lot 7)
- **Invitation** (lot 7) : « [Léa] t'invite », « En devenant amis, vous verrez toutes les stats l'un de l'autre. Tu peux couper ton partage quand tu veux dans Paramètres. », « Devenir amis » (sans compte : « J'ai un compte » / « Pas encore de compte »). Lien mort : « Cette invitation n'existe plus. Demande un nouveau lien. » Inscription depuis une invitation, sur « Vérifie tes mails » : « Pour l'invitation de ton ami : si tu confirmes ton adresse depuis un autre navigateur, rouvre ensuite son lien. »
- **Profil d'un ami** : son prénom en titre, puis la mise en page de Stats générales avec ses données. Les textes parlent de l'ami : « #1 des artistes de Léa », « son heure », « Le récap de Léa ». Partage coupé : « [Léa] garde ses stats pour soi. » Rien d'importé : « [Léa] n'a encore rien importé. » (lot 7)
- **Paramètres** : Compte, Stats (Filtres, Mes imports), Confidentialité (partage avec les amis, tout ou rien), Apparence (thème), À propos (Comment on compte tes écoutes, mentions légales, confidentialité), Se déconnecter, Supprimer mon compte et mes données (en rouge).
- **Comment on compte tes écoutes** : les règles du cadrage en phrases simples (10 s, skips, temps réellement écouté, mix YouTube, versions, featurings, doublons, fuseau horaire).
- **Top complet** : onglets Artistes / Sons / Albums, liste numérotée avec durée.
- **Posters** : « Les posters arrivent » + phrase courte (C).
- **404** : « Ce titre n'existe pas dans ton historique », emplacement du vinyle rayé, « Retour à mes stats ».
- **Mentions légales / confidentialité** : page vide à rédiger à l'étape 11.
- **Mes imports** (depuis Paramètres, avec flèche retour) : fichiers déjà importés (plateforme, nom du fichier, période couverte, date d'import, croix pour retirer), zone « Choisir mes fichiers » pour ajouter ou mettre à jour, phrase sur les doublons et sur les stats qui restent visibles pendant la mise à jour, lien « Comment obtenir mon historique ? ». Retirer un import (tenté en V2, sinon V3) : confirmation dans la ligne (« Retirer l'import Deezer ? Tes stats seront recalculées sans ces écoutes. » + Annuler / Retirer), puis l'analyse est relancée.
- **Paramètres sans historique** (depuis Importer, compte créé mais rien d'importé) : Filtres et Mes imports grisés avec « Après ton premier import », pas de barre du bas, retour vers Importer. Le reste (compte, partage avec les amis : on peut le couper avant d'importer, décidé le 16/12/2026, thème, liens, déconnexion, suppression) reste actif.
- **Comment obtenir mon historique ?** (depuis Mes imports, avec flèche retour) : une phrase d'intro et les trois tutos dépliables d'Importer, fermés sauf Spotify.

## Prototype cliquable ✅ (02/12/2026)

- Sur le canvas : tous les écrans sont reliés (mode Lecture).
- Mini-site pour l'étape 6 : https://claude.ai/artifact/Tx9ZZStxpDYmkcgQCbnRrP (partagé par lien). Régénéré depuis le canvas après chaque correction, même lien.
- Ce qui marche dans le mini-site :
  - « Retour » ramène à la page précédente ; le compte démo reste en mode démo (bandeau sur toutes les pages) jusqu'à l'accueil, la connexion ou l'inscription.
  - Header qui se cache et réapparaît ; raccourcis de Stats générales ; bascule Années / Mois (5 dernières années, 5 derniers mois) ; course des artistes animée (Stats générales et récap), pastilles 3 / 5 / 7 et « Rejouer ». Décidé le 13/12/2026 : la première fois, seulement un bouton principal rose « Jouer » ; la course dure 15 s ; ensuite (rechargement, autre visite), courbes finies affichées tout de suite et « Rejouer » ; onglets (pages détail, Top complet, Top skips) ; tutos dépliables sur Importer.
  - Son roulette du point de vue d'un joueur : réglages du salon, croix et « Tout changer » dans le choix des sons, attente, compte à rebours 5 → 1, minuteur de 15 s, like / dislike, attente, révélation 5 s, classement, puis fin de partie. Partie courte de 3 manches. Créer une partie = hôte (« Continuer ») ; rejoindre = joueur (enchaînement automatique, la partie démarre seule 6 s après l'arrivée dans le salon).
  - Rejoindre : le code 1234 mène au salon, tout autre code au message d'erreur. Après « J'ai un compte » et la connexion, on arrive dans le salon ; après une inscription, l'import mène à l'écran de fin de traitement avec « Rejoindre le salon ».
  - « Plus tard » souligné sur l'écran de traitement (dans le mini-site seulement, pour qu'on voie comment avancer).
- Retours du premier test (02/12/2026), corrigés : raccourcis qui ne défilaient pas, « Voir plus » des récaps qui ouvrait un récap au lieu d'allonger les colonnes, retour qui remontait en haut de Stats générales au lieu de revenir à la même position. Le titre du récap suit maintenant l'année ou le mois choisi. Reste propre au prototype : la recherche ne mène qu'à Vald.
- Limites : rien n'est enregistré ; les autres joueurs sont simulés ; seules l'accueil et Stats générales ont une version ordinateur.
- Test : en face à face (test accompagné) avec 4-5 personnes, une mission chacun, sans aider ; le lien sert en complément pour ceux qu'on ne voit pas.

## Pages restantes

Aucune : les wireframes sont terminés (02/12/2026). Les autres pages sur ordinateur reprennent la version téléphone avec le menu du haut, sans croquis à part.

## Points ouverts

- **Recommandations** : calcul « à la même période » défini au lot 5c (13/12/2026), voir `cadrage_v2.md`.
- **Accueil public** : textes provisoires (promesse fusionnée à l'étape 7).
- **Importer** : logos des plateformes, règles d'usage des marques à vérifier (étape 7).
