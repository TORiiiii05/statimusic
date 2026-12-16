# Journal des changements

## Lot 7 – Amis (16/12/2026)

- Page Amis (icône dans le header) : lien d'invitation permanent à copier, demandes reçues (elles arriveront du salon, lot 8), liste d'amis, retrait avec confirmation.
- Lien d'invitation `/invitation/<code>` : amis tout de suite, après un clic sur « Devenir amis » (ouvrir le lien ne crée rien). Sans compte : connexion ou inscription, puis retour à l'invitation. Le lien change tout seul quand on retire un ami.
- Profil d'un ami `/amis/<numéro de l'amitié>` : toutes ses pages de stats (tops, skips, mix, récaps, pages détail), selon les filtres de la personne qui regarde. Même code que ses propres stats (`page_stats` dans `app/routes.py`) ; amitié et partage vérifiés à chaque demande.
- Paramètres > Confidentialité : interrupteur « Partage avec les amis », activé au départ, effet immédiat.
- `supabase/migrations/0012_lot7.sql` : tables amis et invitations avec leurs règles d'accès, colonne partage_amis. Règles des tables de stats inchangées.
- Suppression du compte : amitiés et lien effacés.
- Une page d'attente de calcul se recharge si l'accès est perdu entre-temps (`attente.js`).
- `scripts/verifier_rls.py` : amis et invitations, avec un troisième compte.
- Tests : `tests/test_amis.py`.
- Corrections après relecture : le partage se coupe même avant le premier import ; une déconnexion pendant une page d'attente mène à la connexion, puis aux stats ; « Vérifie tes mails » rappelle de rouvrir l'invitation si l'adresse est confirmée dans un autre navigateur ; test de deux amis avec des fuseaux et des historiques différents.

## Lot 6 – Pages publiques et import (15/12/2026)

- Accueil public (`accueil.html`) à la place de la page provisoire : aperçus dessinés en code avec des chiffres inventés, course des artistes animée une fois quand elle arrive à l'écran. Un compte connecté va toujours sur ses stats.
- Pied de page : partout sur ordinateur, seulement sur l'accueil public sur téléphone. Lien vers Spotify aussi dans Paramètres > À propos.
- Importer complet : tutos d'export dépliables (Spotify ouvert), fichiers choisis encadrés, deux colonnes sur ordinateur. Page « Comment obtenir mon historique », lisible sans compte, avec les mêmes tutos.
- Page Traitement `/importer/traitement` : logo qui rebondit et change de couleurs (au plus 3 fois par seconde, immobile si les animations sont réduites), avancement, bouton « Voir mes stats » à la fin, étapes d'installation selon le téléphone. Importer y renvoie pendant un import. Mes imports garde son suivi sur place ; code commun dans `static/js/suivi.js`.
- « Comment on compte tes écoutes » (8 règles), page 404, pages Mentions légales et Confidentialité (texte à l'étape 11). Plus aucun lien vide.
- Cachés en attendant leur lot : compte démo et bouton « Installer l'appli » (lot 9), « Rejoindre une partie » (lot 8). Captures des tutos et de l'iPhone : emplacements gris.
- Boutons retour de tout le site : ils ramènent à la page d'où l'on vient, au même endroit du défilement (`static/js/retour.js`).
- Après le premier test de Jules : cadre visible et plus grand autour du logo de Traitement ; vraie capture de la page Stats sur l'accueil (`static/img/accueil-stats.webp`, photos libres de droits).
- En développement, un style ou un script modifié est pris en compte sans relancer le site.
- Corrections après relecture : le header sans compte tient sur les téléphones de 320 à 375 px ; suivi d'import perdu (réseau, déconnexion) distingué d'un import raté, avec « Réessayer » ou « Me reconnecter » ; messages d'un envoi raté en français ; page 404 sans menu pour un compte sans historique.
- Tests : `tests/test_pages_publiques.py`.

## Lot 5d – Stats complètes : points techniques (14/12/2026)

- Seuil du skip à 10 s (au lieu de 30 s) : moins de 10 s est un skip, 10 s ou plus une écoute valide, partout. La validité est recalculée à partir des secondes : les anciens historiques suivent la règle sans réimport. `supabase/migrations/0011_lot5d.sql` demande le recalcul de tous les comptes. Valeurs attendues des tests refaites (`tests/donnees/*_attendu.md`).
- Sons courts (intros, interludes de 5 à 10 s) comptés comme des sons classiques : une écoute arrivée au bout (à 2 s près) est une écoute valide (écoutes, classements, découverte, course, recos). Toujours hors des plus skippés. Garde-fou : au moins 2 écoutes arrivées au bout.
- Récaps filtrés : ils suivent les plateformes et l'unité de Paramètres > Filtres, jamais la période. Page d'un récap filtré calculée à la demande (logo qui tourne), puis gardée (10 au plus) ; état vide si rien n'a été écouté sur ces plateformes à cette période. La ligne « Plateformes : … » de la section Récap ouvre Paramètres > Filtres (demandé par Jules).
- Réimport juste après un retrait : les écoutes des imports retirés sont enlevées avant le dédoublonnage, les nouvelles lignes remplacent bien les anciennes.
- Recherche : la fonction de la base (`rechercher_classements`) est testée dans un vrai PostgreSQL sur GitHub Actions (`tests/test_recherche_sql.py`, sauté en local).
- « A x B » dans les titres de vidéos YouTube : les noms du catalogue contenant « x » ne sont plus coupés.
- File du catalogue : recherche MusicBrainz groupée des ISRC (10 par requête), environ 3 à 4 fois plus rapide (`scripts/mesurer_file.py`) ; fiche d'artiste MusicBrainz lue dans le catalogue quand il la connaît déjà ; les sons des artistes affichés sur la page Stats (top 50, course, plus skippés) passent en tête de file.
- Images : sons, albums et artistes cherchés en même temps ; artiste retrouvé par l'identifiant Spotify d'un de ses sons (appel groupé) ; images des podiums demandées d'abord ; cache Spotify du top 50 rempli juste après l'import. Top 50 affiché en 0,6 s après un import (`scripts/mesurer_images.py`).
- Sons seulement YouTube : 1 sur les 500 plus écoutés, point clos. Images YouTube : écartées, revues avant l'étape 12.
- Lenteur corrigée : pour séparer les artistes, seuls les noms protégés qui contiennent une virgule sont encore comparés au champ artiste. Filtres et récap filtré mesurés (`scripts/mesurer_filtres.py`) : voir architecture_v2.md, « Lot 5d ».
- Corrections après relecture : fins de ligne de `app/imports/ouvrier.py` ; une erreur inattendue de la recherche groupée ne bloque plus la file (chaque son cherché seul) ; pas de calcul de récap filtré pour une période sans écoute (404, ou état vide tout de suite si la liste des récaps du filtre est connue) ; sons trouvés avec et sans regroupement reportés dans architecture_v2.md ; texte de l'état vide d'un récap ajouté à wireframes_v2.md.

## Lot 5c – Stats complètes : recherche et pages détail (14/12/2026)

- Étape 1 : calcul des pages détail artiste, album et son (`app/stats/details.py`). Rang (et rang parmi les sons ou albums de l'artiste), temps et écoutes, découverte sur tout l'historique, top titres et albums, titres d'un album, courbe au fil du temps (jours, semaines ou mois), temps d'écoute par plateforme, recommandations « À la même période ». Les recommandations portent sur le même jour et suivent la période choisie (décidé le 13/12/2026). Elles excluent l'élément, ses artistes et leurs sons et albums. Il faut au moins 2 jours en commun.
- Tests : `tests/test_details.py`, valeurs attendues dans `tests/donnees/deezer_test_attendu.md` (section « Lot 5c »).
- Étape 2 : fiches des 200 premiers artistes, albums et sons précalculées à l'import et au recalcul (table resultats, bloc « detail:… »). Les autres, et toutes celles d'une vue filtrée, sont calculées à la demande en arrière-plan, sur le même circuit que les filtres, et gardées à part (bloc « fiche:… », 30 au plus par utilisateur).
- `supabase/migrations/0009_lot5c.sql` : index pour retrouver un élément par son identifiant du catalogue ; recalcul demandé pour les comptes existants. Pas de nouvelle table : RLS de resultats déjà en place.
- Calcul à la demande des filtres et des fiches : l'historique brut est libéré dès que les écoutes sont préparées.
- Étape 3 : pages détail `/stats/artiste/<id>`, `/stats/album/<id>`, `/stats/son/<id>` (identifiant du catalogue, rien de personnel dans l'adresse). Contenu :
  - flèche retour et pastille de période ; image de 220 px, nom, rang (« #1 de tes artistes – 1 h 13 ») ;
  - Top titres / Top albums avec « Tout voir » (Top complet filtré sur l'artiste), discographie, titres d'un album, cartes d'un son ;
  - découverte, courbe « … au fil du temps », temps d'écoute par plateforme (caché avec une seule plateforme), « À la même période ».
  
  Mise en page à deux colonnes sur ordinateur. Logo qui tourne pendant un calcul à la demande. État vide si rien n'a été écouté sur la période.
- Tout nom ou pochette mène à sa page détail (podiums, listes, skips, récaps) : nom en rose et image éclaircie au survol.
- Photo déjà affichée en arrivant sur la page d'un artiste depuis celle d'un son : les adresses d'images trouvées sont gardées le temps de l'onglet (stockage de session du navigateur), et la page d'un son télécharge d'avance la photo de ses artistes.
- Graphique « Temps d'écoute par plateforme » partagé entre Stats et les pages détail. Pochettes d'une page détail lues en une demande par table (page lue en 0,35 s environ).
- Retours de Jules (14/12/2026) :
  - la page Filtres ramène à la page d'où l'on vient (flèche retour et « Appliquer »), seulement une page de stats du site ;
  - discographie sans les singles (« single » dans le titre, ou un seul son écouté, du même titre que l'album) ;
  - courbe « … au fil du temps » retirée : le temps d'écoute par plateforme passe au même pas (jours, semaines ou mois) et s'affiche même avec une seule plateforme ;
  - cartes d'un son : chiffre au-dessus du libellé.
- `scripts/mesurer_details.py`. Mesuré sur l'historique de Jules (195 000 écoutes) : 600 fiches en 17 s et 5 Mo, page précalculée lue en 0,15 s, fiche à la demande en 3 à 5 s (360 Mo au plus), import à 426 Mo au plus.
- Étape 4 : recherche du header « Un artiste, un son ? » (loupe, croix pour effacer ; sur téléphone, le champ prend la place du header avec flèche retour et contour rose). Règles décidées avec Jules le 14/12/2026 :
  - tout l'historique, quelle que soit la période des filtres ; début des mots seulement, accents, majuscules et ponctuation ignorés ;
  - un son est aussi trouvé par ses artistes (featurings compris) ;
  - une liste mélangée de 8 résultats au plus (étiquette Artiste, Album ou Son), moins s'il y en a moins, « Rien dans ton historique pour ça. » s'il n'y a rien ; lettres tapées en rose ;
  - ordre : nom qui commence par le texte, puis autre mot du nom, puis son trouvé par son artiste ; à égalité le plus écouté ;
  - jamais ce qui n'a été entendu que sur YouTube classique (titres de vidéos), sauf pour un compte qui n'a importé que YouTube.
- Texte cherché envoyé en POST (`/stats/recherche`), jamais dans l'adresse ni les journaux ; 120 demandes par minute et par personne ; suggestions écrites en texte brut.
- `supabase/migrations/0010_lot5c_recherche.sql` : noms simplifiés et marque « seulement YouTube » dans classements, fonction `rechercher_classements` réservée au serveur, recalcul demandé. Pas de nouvelle table.
- Lecture de YouTube (retours de Jules, 14/12/2026) : une vidéo reconnue seulement aux indices et vue une seule fois est ignorée (presque toujours une interview ou un sketch), sauf si le catalogue la reconnaît ; « A x B » avant le tiret d'un titre de vidéo donne deux artistes. Faux export YouTube : le mix passe sur YouTube Music, « Lumières » (vue une fois) est ignorée ; valeurs attendues mises à jour.
- Tests : `tests/test_recherche.py` (accents, majuscules, début des mots, featurings, ordre, YouTube, route POST, limite).

Après relecture :
- Règle YouTube « vue une seule fois » : deux copies d'une même entrée de l'export (même seconde) comptent pour une seule vue (une interview recopiée dans l'export passait le seuil). Test ajouté.
- Commentaire des limites de demandes remis en place.
- Notés : limite par personne des pages détail à la demande (avant l'étape 12), test de la fonction de recherche de la base et exceptions de « A x B » (5d).

## Lot 5b – Stats complètes : filtres (13/12/2026)

- Page Paramètres › Filtres (`/parametres/filtres`, maquette « Filtres ») : période (tout l'historique, 30 derniers jours, cette année, l'année dernière, dates choisies), unité (temps d'écoute ou nombre d'écoutes), plateformes (seulement celles importées, au moins une). Filtres rangés sur le compte, jamais dans l'adresse des pages.
- `supabase/migrations/0008_lot5b.sql` : colonne `filtres` de la table utilisateurs (RLS déjà en place).
- Calcul d'un filtre à la demande, en arrière-plan, un seul à la fois sur le serveur (`app/stats/filtres.py`) ; résultat gardé dans la table resultats (10 filtres au plus par utilisateur), effacé à chaque import, retrait d'import, recalcul et à la suppression du compte. Un calcul pendant lequel l'historique change n'est pas gardé.
- Stats, Top complet, Les plus skippés et Mix suivent les filtres ; les récaps jamais (revu au lot 5d : plateformes et unité). Unité « Nombre d'écoutes » : chiffres, tops (classés par écoutes valides, puis par temps) et graphiques en écoutes ; skips inchangés.
- Attente d'un nouveau filtre (logo qui tourne, page rechargée quand c'est prêt), message et « Réessayer » si le calcul échoue, rappel des filtres cliquable, état vide « Ay caramba » avec « Changer les filtres ».
- Préparation des écoutes accélérée (2,5 s → 1,1 s sur 139 000 écoutes), au profit des filtres et du précalcul de l'import.
- `scripts/mesurer_filtres.py`. Mesuré sur l'historique fusionné de Jules : nouveau filtre 4,8 s au plus, filtre déjà utilisé 0,1 s, +170 Mo de mémoire pendant le calcul.
- Tests : `tests/test_filtres.py` (périodes, fuseau, unité, plateformes, cache, pages), valeurs calculées à la main sur les faux exports.

Après relecture :
- Dates choisies refusées avant le 01/01/2000 ou après aujourd'hui (une année comme 0001 ou 9999 faisait échouer le calcul à chaque essai).
- Plateformes plus importées (import retiré) ignorées par le filtre : plus de page vide ni de page Filtres sans case cochée.
- Un filtre rangé juste après qu'un import a rangé ses résultats est effacé (il avait été calculé sur l'ancien historique).
- Notés pour le 5d : seuil du skip à 10 s, récaps filtrés par plateforme (décidés par Jules le 13/12/2026). Noté pour la V3 : filtre « Wrapped » d'une année.

## Lot 5a – Stats complètes : vue par défaut (13/12/2026)

- Lot 5 coupé en quatre (décidé le 13/12/2026) : 5a vue par défaut, 5b filtres, 5c recherche et pages détail, 5d points techniques reportés.
- Nouveaux calculs à l'import et au recalcul (`app/stats/graphiques.py`) : écoute au fil du temps (par mois et par plateforme), horloge (24 heures), course des artistes (par jour, semaine ou mois selon la durée), les plus skippés (10 lancements et 1 skip au moins, mix exclus), récap de chaque année et de chaque mois (chiffres, top 50, course).
- Sons des tops regroupés par identifiant interne quand ils sont dans le catalogue, sinon par titre nettoyé + artiste principal (décidé le 13/12/2026). Tous les classements restent dans la base (décidé le 13/12/2026).
- `supabase/migrations/0007_lot5a.sql` : table `resultats` (un bloc JSON par utilisateur et par graphique ou récap), RLS dans le même fichier, effacée avec le compte ; recalcul demandé pour les comptes existants. `scripts/verifier_rls.py` vérifie la nouvelle table.
- Page Stats complète, dessinée par le serveur (SVG) : raccourcis, chiffres, podiums avec « Tout voir », écoute au fil du temps (Années / Mois, une barre ouvre son récap), course des artistes animée (3 / 5 / 7, Rejouer), répartition par plateforme, horloge, plus skippés, mix (caché sans YouTube), liste des récaps avec « Voir plus ».
- Nouvelles pages : Top complet (artistes, sons, albums), Les plus skippés, top des mix, récap d'une année ou d'un mois et son top 50, page provisoire Posters.
- Navigation des pages connectées : barre du bas sur téléphone, menu du haut sur ordinateur (Jeux grisé jusqu'au lot 8), en-tête qui se cache en descendant.
- Tests : valeurs attendues du lot 5a (`tests/donnees/deezer_test_attendu.md`, `tests/test_graphiques.py`), pages de stats (`tests/test_pages_stats.py`).

Après les premiers retours de Jules (13/12/2026) :
- Course des artistes : top du moment, comme prévu par design_v2.md (un artiste peut entrer, passer n°1 puis sortir ; règle des couleurs) ; pastilles 3 / 5 / 7 réparées ; bouton rose « Jouer » à la première visite, course de 15 s, puis courbes finies et « Rejouer » ; repères en mois (« janv. ») ou en années ; la première semaine commence au premier jour écouté.
- Écoute au fil du temps : même hauteur moyenne des barres en Années et en Mois.
- « Temps d'écoute par plateforme » (ancien « Répartition par plateforme ») avec une échelle en heures et un axe ; « Horloge des écoutes ».
- Aperçu des plus skippés : nombre de skips sur le nombre de lancements (« 6/23 »).
- Récap d'un mois : marge entre le mois et l'année.
- Écoute au fil du temps : toutes les barres en bleu, plus de barre mise en avant.
- Course des artistes : photos écartées les unes des autres (fin et animation) et posées au bon niveau ; la légende suit l'animation (top du moment et temps cumulé à chaque pas), cachée avant le premier « Jouer ».
- Plus skippés : les sons de moins de 30 s (intros, interludes) n'y comptent plus, ni pour leurs artistes.
- Mémoire du précalcul divisée par deux (clés partagées, featurings séparés sur les seules colonnes utiles) : +98 Mo au lieu de +188 Mo sur un gros historique inventé.

Après relecture :
- Test « aucun script dans les pages » : accepte seulement les blocs de données JSON (jamais exécutés), refuse toujours tout vrai script.

## Lot 4b – YouTube et YouTube Music (11/12/2026)

- Import Google Takeout (`app/historique/youtube.py`) : le .zip de Google tel quel, ou `watch-history` seul en .html ou .json. Lecture en continu, jamais le fichier entier en mémoire. Dans le zip, seul l'historique des vidéos regardées est lu (recherches, commentaires, abonnements jamais ouverts). Dates du .html en français et en anglais ; « CET » = UTC+1 toute l'année (vérifié sur le vrai export). Pubs, publications et vidéos supprimées écartées.
- Plateforme d'un .zip ou d'un .json reconnue au contenu par le serveur, à la lecture (`app/historique/detection.py`) ; le navigateur propose la sienne seulement pour l'affichage.
- Nouvelle étape d'import « youtube » : infos des vidéos par l'API YouTube Data (`app/historique/youtube_api.py`, clé dans un en-tête, jamais dans l'adresse), table `cache_youtube` de 30 jours (serveur seulement, RLS) ; durée écoutée = plus petit entre la durée de la vidéo et le temps jusqu'à l'entrée suivante (4 min au plus si la durée est inconnue) ; détection musique par couches (`app/historique/youtube_musique.py`) ; vidéos non musicales jamais enregistrées. Quota épuisé ou clé absente : l'import continue sans l'API.
- Artiste et titre d'une vidéo : chaîne « Topic », ou « Artiste - Titre (Official Video) » découpé, mentions YouTube retirées. Identifiant de la vidéo rattaché au son.
- Mix (vidéo musicale de plus de 10 min) : dans le temps total et les écoutes, dans aucun top, classement « mix » à part, hors du catalogue.
- Importer : YouTube et YouTube Music acceptés (.html en plus) ; messages pour un .html trop lourd et un zip Google sans historique.
- `supabase/migrations/0006_lot4b.sql` : .html accepté dans `exports`, table `cache_youtube`. Ménage horaire du cache YouTube.
- Détection mesurée sur 200 vidéos étiquetées par Jules (`scripts/etiqueter_youtube.py`, `scripts/mesurer_youtube.py`) : couche 4 réglée (rien sous 1 min, rien pour un titre de format « parlé »). 99 % des vues de musique reconnues, 4 % de vues non musicales gardées.
- `scripts/mesurer_import.py` : YouTube, et /stats ouverte avec le compte de test connecté. Vrai export de Jules (66 916 entrées) : 306 s au premier import (973 demandes à l'API), 197 s au réimport, 269 Mo de mémoire au plus.
- Tests : faux export Takeout inventé, en .html et en .json (`tests/donnees/fabriquer_export_youtube.py`, valeurs attendues dans `youtube_test_attendu.md`), `tests/test_lecture_youtube.py` (lecture, API simulée, cache, quota, coupure à chaque étape), fusion Deezer + Spotify + YouTube.

Après relecture :
- Doublons YouTube et YouTube Music reconnus par plateforme + instant + identifiant de la vidéo, plus par le titre (décidé le 11/12/2026, option B) : un réimport avec puis sans l'API (ou l'inverse) ne compte plus rien deux fois. Règle reportée dans `CLAUDE.md`, `architecture_v2.md` et `cadrage_v2.md`.
- Une plateforme proposée par le navigateur dans un format inattendu ne fait plus planter le lancement de l'import.
- Plus aucun fichier de travail oublié quand un import YouTube coupé reprend avec le quota épuisé.
- Tests de ces trois cas.

## Lot 4 – Spotify, plusieurs fichiers, fusion (10/12/2026)

Après relecture :
- Fichier de l'historique Spotify plafonné à 30 Mo (au lieu de 100) et mémoire libérée plus tôt pendant la lecture : un fichier piégé ne peut plus faire planter le serveur en boucle. Pire cas mesuré : + 119 Mo pour un fichier inventé de 30 Mo.
- Featurings coupés seulement aux virgules, comme pour Deezer (option A) : « feat. Mumford & Sons » reste un seul artiste.
- Zip de plus de 50 Mo : le message propose de déposer ses fichiers .json un par un.

Du lot :
- Lot 4 coupé en deux (décidé le 10/12/2026) : Spotify, dépôt de plusieurs fichiers et fusion ici ; YouTube, YouTube Music et règle des mix au lot 4b.
- Import Spotify, historique étendu seulement (`app/historique/spotify.py`) : zip ou .json seul, seuls les fichiers `Streaming_History_Audio_*` lus, podcasts, livres audio et vidéos écartés. Adresse IP, pays et appareil jamais lus. Heure de début gardée (fin − durée écoutée). Featurings du titre (« feat. », « with ») ajoutés aux artistes. Export rapide d'un an refusé avec un message qui dit quoi demander. Taille décompressée plafonnée (« bombe zip »), rien extrait sur le disque.
- Historique : colonne `id_plateforme` (identifiant du son Spotify) ; les anciens historiques se relisent avec une colonne vide.
- Catalogue : rattachement par ISRC, puis identifiant Spotify, puis titre nettoyé + artiste principal. L'identifiant Spotify est rattaché au son, il n'en est pas la clé. Un même son sur Deezer et Spotify compte une fois dans les tops.
- Importer et Mes imports : plusieurs fichiers à la fois (10 au plus), listés avec leur plateforme détectée ; fichier refusé signalé, « Lancer l'import » grisé tant qu'il n'est pas retiré. Une autorisation d'envoi par fichier, plateforme déduite par le serveur ; un import par fichier, suivi « Fichier 2 sur 3 : … ».
- `supabase/migrations/0005_lot4.sql` : l'espace privé `exports` accepte aussi .json et .zip. Aucune nouvelle table.
- `scripts/mesurer_import.py` accepte un export Spotify. Mesuré sur le vrai export de Jules (en local) : 23 692 écoutes lues, 4 s, 200 Mo de mémoire au plus.
- Tests : faux export Spotify inventé (`tests/donnees/fabriquer_export_spotify.py`, valeurs attendues dans `spotify_test_attendu.md`), `tests/test_lecture_spotify.py`, `tests/test_fusion_plateformes.py` (totaux fusionnés, ordre des imports, réimport, coupure à chaque étape), envoi de plusieurs fichiers.

## Lot 3 – Comptes (10/12/2026)

Après relecture :
- « Se déconnecter » déconnecte aussi les autres appareils : une copie du cookie ne sert plus.
- Sessions Supabase ouvertes pour vérifier un mot de passe fermées aussitôt (plus d'accumulation dans Supabase Auth).
- Compteurs anti-rafale : au-delà de 10 000 clés, les plus calmes sont oubliées (avant, rien n'était jamais effacé).

Du lot :
- `supabase/migrations/0003_lot3.sql` : table `utilisateurs` (fuseau, version de session, recalcul demandé), créée à l'inscription par Supabase, RLS (chacun lit sa ligne, seul le serveur écrit) ; nom du fichier dans `imports`.
- Inscription avec e-mail confirmé, connexion par e-mail, prénom ou pseudo affiché (pas unique ; `0004_lot3_nom.sql` remplace l'identifiant du début du lot), page « Vérifie tes mails » qui retient l'adresse pour renvoyer le lien d'un clic, déconnexion, mot de passe oublié (`app/comptes/`). Liens des mails consommés seulement après un clic ; modèles des mails dans `supabase/mails/`.
- Paramètres : prénom ou pseudo, e-mail (mot de passe redemandé, deux liens), mot de passe (autres appareils déconnectés), fuseau (stats recalculées), version « sans historique ». Lignes des lots suivants grisées.
- Mes imports : cartes des imports, ajout d'un export, retrait d'un import avec confirmation dans la ligne. Recalcul en arrière-plan (`app/imports/recalcul.py`) ; un import retiré pendant son traitement s'arrête et efface ses fichiers.
- Historique : chaque écoute garde aussi les autres imports qui la contenaient (option B). Retirer un vieil export garde les écoutes qu'un export plus récent contient aussi. Les historiques déjà enregistrés se relisent sans changement.
- Suppression du compte : historique, exports, fichiers de travail, imports, résultats, puis compte Supabase Auth.
- Importer provisoire (page d'arrivée d'un nouveau compte) ; la page de dev `/dev/import` est retirée. Exports rangés dans le dossier du compte.
- Stats et `/images` réservées aux connectés, sur le compte connecté. `/images` limité à 60 demandes par minute et par personne, abandonné après 20 s (emplacements gris).
- Sécurité : cookie de session Secure, HttpOnly, SameSite=Lax ; jeton anti-formulaire forgé (Flask-WTF) ; en-têtes de sécurité (CSP avec les sites d'images, interdiction d'intégrer nos pages, nosniff, Referrer-Policy) ; limites d'essais (connexion, mails, mot de passe).
- Ménage horaire : exports abandonnés depuis plus de 24 h, fichiers restés d'un compte supprimé.
- Connexion à Supabase en HTTP/1.1, partagée par tous les fils (`app/supabase_client.py`) : en HTTP/2, un import et le suivi de la page en même temps coupaient la connexion (RemoteProtocolError).
- Suivi de l'import : quelques ratés tolérés avant d'afficher une erreur ; reprise du suivi en revenant sur Importer ou Mes imports ; éléments cachés vraiment cachés (règle `[hidden]`).
- `scripts/verifier_rls.py` : vérification entre deux comptes temporaires (chacun ne lit que ses lignes, aucun fichier).
- Tests : `tests/test_comptes.py`, `tests/test_recalcul.py` (Supabase Auth simulé, aucune vraie donnée).

## Lot 2b – Catalogue et images (09/12/2026)

Après relecture :
- Fenêtre Deezer mise en quarantaine par le serveur (en-tête « sandbox », intégration réservée à nos pages), même ouverte directement ou intégrée par un autre site. Testé.
- Images demandées par groupes de 50 : sur une longue liste, celles après la 60e seraient restées grises.
- Commentaires alignés sur le code (priorité de la file) ; deux points notés pour le lot 3 (limite de demandes sur `/images`, demande abandonnée après 20 s).

- Nouvelles sources du catalogue décidées (MusicBrainz, Cover Art Archive, Spotify, Deezer à l'affichage), à la place du préchargement Deezer contraire à ses conditions : `docs/architecture_v2.md`.
- Recherche des artistes Spotify sans recherche par nom (option A) ; contact MusicBrainz = adresse du dépôt.
- Vérifications : appels groupés Spotify encore permis pour l'application de Jules, pas de refus sur 60 appels à la suite ; Deezer appelable depuis le navigateur au format JSONP ; pochette Deezer de dernier recours par titre et artiste de l'album. Appels Deezer faits dans une fenêtre isolée (option B).
- `.env.example` : `SPOTIFY_CLIENT_ID` et `SPOTIFY_CLIENT_SECRET`.
- Points reportés des relectures : 4 lignes du lot 2 remises.
- `supabase/migrations/0002_lot2b.sql` : plus de photo ni d'identifiant d'album Deezer dans le catalogue ; identifiants MusicBrainz et Spotify ; file d'attente du catalogue et cache Spotify, réservés au serveur (RLS, aucune lecture par le navigateur).
- `scripts/precharger_catalogue.py` retiré ; `scripts/effacer_donnees_test.py` vide aussi le cache Spotify ; `scripts/verifier_rls.py` vérifie les deux nouvelles tables.
- Page Stats : photos d'artistes plus lues dans le catalogue (emplacement gris jusqu'à l'étape des images).
- Recherche MusicBrainz (`app/catalogue/`) : règles de correspondance mesurées le 07/12 (ISRC, titre identique, longue traîne, titre approché ; lives et remix jamais pris pour l'original), choix de la fiche et de l'album (l'original plutôt qu'une compilation), pochette Cover Art Archive (adresse seulement), identifiants Spotify et Deezer des artistes ; une requête par seconde, nouvel essai après un refus. 43 tests sans connexion.
- `scripts/chercher_son.py` : cherche un son dans MusicBrainz sans rien écrire dans la base.
- File d'attente du catalogue (`app/catalogue/file.py`) : remplie à chaque import (sans changer le résultat si l'import est repris), traitée en arrière-plan après les imports, sons les plus écoutés d'abord ; durée, date de sortie, pochette, identifiants MusicBrainz, Spotify et Deezer rangés dans le catalogue. Reprend après un redémarrage. 21 tests.
- `scripts/etat_file.py` : avancement de la file et part du temps d'écoute reconnue (totaux seulement).
- Images à l'affichage (`app/images/`, `/images`, `static/js/images.js`) : pochettes Cover Art Archive, puis Spotify, puis Deezer ; photos d'artistes Spotify (identifiant MusicBrainz, sinon option A par ISRC), puis Deezer. Cache Spotify de 30 jours, effacé par le fil de fond. Deezer appelé par le navigateur dans une fenêtre isolée (`static/deezer/cadre.html`). Images demandées seulement pour les éléments visibles, apparition en fondu. Réglages `IMAGES_SPOTIFY` et `IMAGES_DEEZER` pour couper chaque source. 20 tests.
- Réponse de `/images` gardée par le navigateur seulement si toutes les images sont trouvées (sinon redemandée à la page suivante).
- Podiums : nom sur une seule ligne, coupé par « … » s'il est trop long (nom complet au survol).
- File du catalogue plus rapide : 4 sons traités en même temps, MusicBrainz toujours à une requête par seconde ; rythme qui ralentit après un refus de MusicBrainz et réaccélère ensuite ; fiche d'un artiste demandée une seule fois.
- `scripts/mesurer_catalogue.py` : mesure de fin du lot 2b (totaux seulement). Résultats : 97,0 % du temps d'écoute du top 500 reconnu, images pour tout le top 50 (artistes, sons, albums), aucune donnée Deezer stockée, purge Spotify vérifiée, site utilisable sans Spotify ni Deezer.

## Lot 2 – Tranche verticale Deezer → stats (06/12/2026)

- Faux export Deezer au vrai format (`tests/donnees/export_deezer_test.xlsx`, 50 lignes inventées) et son script de fabrication, avec les cas piégeux : skips, limite des 30 s, featurings, virgule dans un nom d'artiste, doublon, versions d'un même son, changements d'heure.
- Valeurs attendues calculées à la main (`tests/donnees/deezer_test_attendu.md`), validées par Jules.
- Règles précisées : les skips comptent dans le temps mais pas comme écoutes ; minutes par jour sur tous les jours calendaires ; durées arrondies à l'unité inférieure.
- Lecture d'un export Deezer par morceaux (`app/historique/deezer.py`) : seulement 6 colonnes gardées, jamais l'adresse IP ni l'appareil ; dates en UTC (vérifié sur un vrai export).
- Règles de données (`app/historique/regles.py`) : seuil des 30 s, séparation des artistes (avec les noms qui contiennent une virgule), titre nettoyé et regroupement des versions d'un même son.
- Dédoublonnage plateforme + instant UTC + titre, y compris avec un historique déjà importé ; historique .parquet écrit au fur et à mesure.
- Faux export : secondes écrites en texte, comme dans le vrai.
- Calculs de la vue par défaut (`app/stats/vue_defaut.py`) : résumé (temps total, minutes par jour, nombre d'artistes) et classements complets des artistes, sons et albums (rang, temps, écoutes, date de découverte), logique de la V1 corrigée (featurings séparés, son = titre nettoyé + artiste principal).
- Mise en forme des durées (`app/stats/formats.py`) : « 45 s », « 42 min », « 2 h 22 », « 152 h », arrondi à l'unité inférieure, espaces insécables.
- Règles précisées : un son ou un album sans écoute valide n'entre pas dans les classements ; égalités départagées par les écoutes puis la découverte.
- Tables Supabase du lot 2 (`supabase/migrations/0001_lot2.sql`) : imports, catalogue commun (sons, identifiants, artistes, albums, liens), résumé et classements ; espaces de stockage privés `exports` et `historiques`. RLS sur chaque table : chacun ne lit que ses lignes, catalogue en lecture pour les connectés, aucune écriture depuis le navigateur ; tout part avec l'utilisateur supprimé.
- `scripts/verifier_rls.py` : vérifie qu'avec la clé publique seule on ne lit et n'écrit rien ; un test refuse toute table sans RLS.
- Rattachement des écoutes au catalogue (`app/historique/catalogue.py`) : par ISRC, sinon titre nettoyé + artiste principal, sinon création ; artistes, albums et liens ; taux de sons déjà connus (mesure de l'étape 7).
- Import en arrière-plan (`app/imports/`) : lecture par morceaux déposés dans le stockage, dédoublonnage avec l'historique existant, catalogue, historique .parquet, précalcul du résumé et des classements, puis effacement de l'export et des fichiers de travail. Étape et avancement notés dans la table imports : un import coupé reprend où il en était. Un import à la fois, dans l'ordre d'arrivée ; une erreur ne bloque pas les suivants et ne note aucun titre ni artiste.
- Serveur : un seul processus et 4 fils (`gunicorn.conf.py`) ; l'ouvrier des imports tourne dans un fil à part.
- `tests/test_import_reprise.py` : une coupure avant chaque action donne le même résultat qu'un import d'un coup ; réimporter le même fichier ne change rien (base et stockage simulés).
- `scripts/importer_test.py` : importe le faux export dans Supabase pour l'utilisateur de test (options `--lent`, `--reprendre`, `--vider`).
- Fichier qui n'est pas un classeur Excel : message « Ce fichier ne ressemble pas à un export Deezer. ».
- Clés de comparaison : les lettres de tous les alphabets sont gardées (japonais, coréen, cyrillique…) ; avant, ces titres avaient tous la même clé vide.
- Page `/stats` (vue par défaut) : rappel des filtres, résumé en 3 chiffres encadrés, podiums top artistes, sons et albums (n°1 au centre), photos et pochettes du catalogue ou emplacement gris, état vide « Ay caramba ». Affiche l'utilisateur de test jusqu'au lot 3. Trois podiums côte à côte sur ordinateur.
- Page de développement `/dev/import` (seulement avec `OUTILS_DEV=1`, sinon introuvable) : le navigateur envoie l'export directement dans l'espace privé avec une autorisation pour un seul fichier, au nom impossible à deviner, sans droit d'écraser ; suivi de l'avancement de l'import.
- Noms d'artistes avec une virgule : liste fixe + ceux déjà dans le catalogue, relevés au début de chaque import et gardés en cas de reprise. Le faux export ajoute « Ciel, Mon Mari » au catalogue avant son import.
- `tests/test_pages_stats.py` : la page affiche les valeurs attendues du faux export, état vide, page d'envoi introuvable sans `OUTILS_DEV`.
- `scripts/precharger_catalogue.py` : catalogue rempli depuis l'API publique de Deezer (artistes du classement puis leurs artistes similaires, et leurs sons les plus écoutés), adresses des photos et pochettes seulement, 6 appels par seconde au plus, relançable sans doublon.
- `scripts/mesurer_import.py` : import complet d'un vrai historique pour l'utilisateur de test, avec durée et mémoire de chaque étape, taux de sons déjà connus et temps d'affichage de `/stats` ; n'affiche que des totaux.
- `scripts/effacer_donnees_test.py` : efface les données de l'utilisateur de test, les envois abandonnés et tout le catalogue de développement (traces du vrai historique et du faux export comprises).
- `scripts/importer_test.py --vider` efface aussi les fichiers de travail laissés par un import coupé.
- Conditions de l'API Deezer et décision de garder le préchargement notées dans `architecture_v2.md`.
- Mesures sur un vrai historique (142 602 lignes) dans `architecture_v2.md` : import en 130 s, mémoire maximale 415 Mo, `/stats` en 0,35 s ; catalogue d'environ 900 octets par son ; 35 % des sons (39 % du temps) trouvés dans le catalogue préchargé.
- Points reportés (`developpement_v2.md`) : photos Deezer à signaler dans la politique de confidentialité (étape 11) ; poids des classements d'un gros historique (lot 5).
- Après relecture :
  - un import en erreur efface aussi l'export envoyé et ses fichiers de travail (y compris un morceau déposé juste avant une panne) ;
  - le dédoublonnage et le précalcul ne relisent que les colonnes utiles de l'historique (4 et 6 sur 12) ;
  - `/dev/import/lancer` répond 400 à un contenu mal formé au lieu de planter ;
  - `.gitignore` n'autorise plus que le faux export de `tests/donnees` par son nom exact, et bloque le dossier `mesure/` ;
  - phrases en double retirées de `cadrage_v2.md` ;
  - points reportés : titres personnels dans le catalogue commun à signaler dans la politique de confidentialité (étape 11), ménage des envois abandonnés (lot 3), limite de reprises d'un import (avant l'étape 12), tops sons par identifiant interne (lot 5).
- Nouvelles bibliothèques : requests (API Deezer) ; psutil (mesure de la mémoire, développement seulement).

## Lot 1 – Fondations (06/12/2026)

- Ancien code de la V1 retiré de `main` (conservé dans la branche `archive-v1`).
- Structure Flask (`app/`), configuration par variables d'environnement, `.env.example`, `.gitignore`.
- Connexion au projet Supabase V2 et script de vérification `scripts/verifier_supabase.py`.
- Variables CSS de `design_v2.md`, polices Anton et Archivo hébergées sur le site, gabarit de base avec header et logo, page provisoire.
- Logo du header : « tour et retour » au survol, toujours joué jusqu'au bout, relancé si la souris est encore dessus ; même couleur au repos et pendant l'animation.
- Adresse des fichiers CSS qui change à chaque modification (cache navigateur d'un an).
- pytest et premiers tests ; GitHub Actions lance les tests à chaque demande de fusion.
- Après relecture : `.gitignore` bloque aussi les exports Spotify et YouTube, les .zip et .csv ; les tests n'utilisent jamais le vrai `.env` ; les tests ne tournent plus deux fois par envoi.
- `README.md`, `Procfile` et `.python-version` préparés pour Heroku (rien n'est déployé).
