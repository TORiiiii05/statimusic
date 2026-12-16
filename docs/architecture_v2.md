# Statimusic V2 — Architecture technique

*Étape 9 du plan de refonte, terminée le 06/12/2026, sources du catalogue revues les 07 et 09/12/2026. Version visuelle du schéma de données : tableau blanc https://claude.ai/artifact/HNFrz5UaGDcyu7SAaaL16W. Ce fichier en est la référence texte : si l'un change, mettre l'autre à jour.*

## Hébergement (décidé le 06/12/2026)

- **Site Flask** : Heroku, offre Basic (512 Mo de mémoire, pas de mise en veille), payée par le crédit Heroku du pack étudiant GitHub (13 $ par mois ; Basic coûte 7 $ par mois au maximum). Ne pas prendre l'offre Eco, qui se met en veille.
- **Base de données, comptes, stockage de fichiers et temps réel** : Supabase, offre gratuite (500 Mo de base, 1 Go de fichiers, 200 connexions temps réel en même temps). Projet neuf pour la V2 ; rien supprimer de l'ancien compte tant que la V1 est en ligne.
- **Région** : la même région européenne pour Heroku et Supabase (RGPD, et un aller-retour plus court entre le serveur et la base). À choisir à la création selon ce que propose Heroku.
- **Échéances** : vérification étudiant GitHub acceptée le 06/12/2026 (avantages disponibles sous 3 jours). Crédit Heroku à activer au plus tard en mai 2027, la licence pro se terminant en juin 2027. Le crédit est décompté dès l'activation, même sans usage, ne se transfère pas vers un autre compte, demande une carte bancaire, et sa durée (12 ou 24 mois) est à vérifier à l'activation.
- **Écartés** : offre étudiante Infomaniak (ne fait pas tourner Python), Render et Koyeb gratuits (mise en veille), PythonAnywhere gratuit (pas de domaine perso, calcul trop limité), Firebase et Neon à la place de Supabase (perte du SQL ou services à ajouter).

## Contraintes de Heroku à respecter dans le code

- Une requête doit répondre en 30 secondes au plus : tout ce qui est long (import) tourne en arrière-plan.
- Le serveur redémarre seul une fois par jour (heure aléatoire) et à chaque mise à jour. Les fichiers enregistrés sur le serveur sont alors effacés : tout ce qui doit durer va dans Supabase.
- Éviter d'envoyer une mise à jour du site pendant une partie entre amis.

## Comptes (décidé le 06/12/2026)

- Comptes gérés par **Supabase Auth**, à la place de Flask-Login (V1). Supabase reconnaît chaque joueur et applique des règles d'accès (par exemple : seuls les joueurs d'un salon lisent ses données). Il gère aussi le mot de passe oublié et le stockage sécurisé des mots de passe.
- **Fait au lot 3 (09/12/2026)** : le serveur vérifie le mot de passe auprès de Supabase, puis garde seulement l'identifiant du compte dans le cookie de session signé de Flask (Secure, HttpOnly, SameSite=Lax, 30 jours). Le jeton Supabase ne va pas dans le navigateur ; au lot 8, les téléphones en auront besoin pour lire les salons directement (option D) : à prévoir alors. Une version de session dans la table utilisateurs déconnecte les autres appareils au changement de mot de passe, et aussi à la déconnexion (relecture du lot 3 : une copie du cookie ne sert plus après « Se déconnecter »). Les sessions Supabase ouvertes pour vérifier un mot de passe sont fermées aussitôt.
- E-mail confirmé obligatoire à l'inscription (décidé le 09/12/2026). Connexion par e-mail seulement (décidé le 10/12/2026, à la place de « identifiant ou e-mail » : on oublie vite un identifiant). Un prénom ou pseudo, pas unique, sert seulement à l'affichage. La page « Vérifie tes mails » retient l'adresse dans le cookie de session jusqu'à la confirmation, pour renvoyer le lien d'un clic. Liens des mails vers `/confirmer`, consommés seulement après un clic sur un bouton (les logiciels qui analysent les liens des mails ne les consomment pas). Modèles des mails dans `supabase/mails/`.
- Envoi des mails : Brevo, branché comme serveur d'envoi (SMTP) de Supabase (décidé le 09/12/2026). L'envoi intégré de Supabase ne sert qu'aux adresses de l'équipe du projet et n'autorise pas à modifier les mails.

## Où vivent les données (décidé le 06/12/2026)

- **Historique brut** de chaque utilisateur : un fichier .parquet dans le stockage privé de Supabase, lisible seulement par le serveur.
- **Résultats précalculés** : des tables Supabase, lues par les pages.
- **Envoi d'un export** : directement du navigateur vers le stockage privé de Supabase, avec une autorisation d'envoi pour ce seul fichier. Supabase fixe sa durée à 2 heures, sans réglage possible (décidé le 06/12/2026 : accepté pour le lot 2, avec un emplacement impossible à deviner, sans écrasement et avec une taille maximale). Décidé le 09/12/2026 (lot 3) : on garde cette autorisation plutôt que l'envoi avec la connexion de l'utilisateur, qui aurait donné son jeton Supabase au JavaScript de la page. Elle n'est donnée qu'à un compte connecté, pour un fichier rangé dans son propre dossier (`exports/<compte>/…`), et seul un fichier autorisé dans sa session peut être importé. Le fichier ne passe pas par le serveur, ce qui évite la limite des 30 secondes.

## Sources du catalogue (décidé le 07/12/2026, images le 09/12/2026)

Remplace la décision du 06/12/2026 (catalogue préchargé depuis l'API Deezer), contraire aux conditions Deezer III.4 (voir « Résultats des mesures »). La qualité des images passe avant la simplicité du code et avant le risque qu'une API coupe l'accès : risque accepté par Jules le 09/12/2026.

- **Infos des sons** : MusicBrainz, dont les données principales sont sous licence CC0 (stockage et réutilisation libres). Durée, date de sortie, album, artistes crédités, identifiant MusicBrainz. Recherche par ISRC d'abord, puis par titre et artiste nettoyés, avec les règles mesurées le 07/12/2026 (voir « Résultats des mesures »).
- **Pochettes, dans cet ordre** :
  1. **Cover Art Archive** : seule l'adresse de l'image est stockée dans le catalogue, jamais l'image.
  2. **Spotify**, si Cover Art Archive n'a rien : son retrouvé par son identifiant Spotify (export Spotify) ou par son ISRC (un appel par pochette). L'adresse est gardée dans le cache Spotify, 30 jours au plus, jamais dans le catalogue commun (conditions Spotify : cache temporaire pour les performances seulement ; les 30 jours sont un choix de Statimusic, Spotify ne donne pas de durée). Pochette jamais recadrée ni recouverte. Application Spotify en mode développement, avec le compte Premium de Jules (sa seule application Spotify).
  3. **Deezer**, en dernier recours, appelé à l'affichage, rien gardé.
- **Photos d'artistes, dans cet ordre** (décidé le 09/12/2026) :
  1. **Spotify** : meilleure qualité selon Jules. Artiste retrouvé, dans cet ordre (décidé le 09/12/2026, option A) : identifiant Spotify donné par MusicBrainz ; sinon, un son de l'artiste cherché par son ISRC sur Spotify, dont on prend l'artiste ; sinon, Deezer. Jamais par une recherche sur le nom seul (la V1, branche `archive-v1`, cherchait par le nom : écarté, risque d'homonyme). L'adresse est gardée dans le cache Spotify, 30 jours au plus, hors du catalogue commun. Photo affichée en rond, comme sur Spotify.
  2. **Deezer**, si Spotify n'a rien : appelé au moment de l'affichage, rien gardé sur le serveur (conditions Deezer III.4). L'identifiant Deezer de l'artiste est pris dans MusicBrainz quand il y figure.
- **Préchargement dans le navigateur** (décidé le 09/12/2026) : une fois une page affichée, le navigateur du visiteur demande en arrière-plan la photo des artistes sur lesquels on peut cliquer (seulement ceux visibles à l'écran sur les longues listes) et télécharge l'image. Rien n'est stocké sur le serveur. La photo apparaît en fondu plutôt qu'après un rond gris.
- **Sources libres de photos écartées** après la page de test (photos vieilles, mal cadrées ou absentes) : fanart.tv, TheAudioDB, Wikimedia Commons. Last.fm écarté : son API ne renvoie plus de vraies photos. Pas de plan de secours prévu si Spotify et Deezer coupent l'accès ; piste notée : TheAudioDB (bonne photo pour 75 % du temps d'écoute testé).
- **Appels à Deezer et Spotify** : un réglage permet de couper chacun. Le site fonctionne alors sans, avec un emplacement gris.
- **Plus de préchargement depuis les classements Deezer.** Le catalogue commun se remplit au fil des imports, en arrière-plan, sons les plus écoutés d'abord, avec une file d'attente enregistrée dans Supabase qui reprend après coupure. Un son cherché une fois l'est pour tous les utilisateurs. Limite MusicBrainz : une requête par seconde. Contact demandé par MusicBrainz dans chaque requête : l'adresse publique du dépôt GitHub, pas d'e-mail (décidé le 09/12/2026).
- **Vérifié au lot 2b (09/12/2026)**, voir « Lot 2b – Spotify et Deezer » dans « Résultats des mesures » : l'application Spotify de Jules permet encore les appels groupés ; Deezer est appelé directement par le navigateur du visiteur (rien de Deezer ne passe par le serveur, la limite d'appels s'applique à chaque visiteur) ; dernier recours Deezer des pochettes : album cherché par titre et artiste, car la recherche par ISRC tombe parfois sur une compilation.
- **Images à l'affichage (lot 2b, 09/12/2026)** : la page s'affiche avec les pochettes Cover Art Archive et des emplacements gris ; le navigateur demande ensuite à `/images` les images des éléments visibles à l'écran (par groupes de 50 ; le serveur en accepte 60 au plus par demande). `/images` écrit aussi dans le catalogue l'identifiant Spotify d'un artiste trouvé par ISRC (seul le serveur écrit). Le serveur répond par une adresse (Cover Art Archive, Spotify) ou par de quoi demander l'image à Deezer. Pour l'artiste, l'option A prend d'abord ses sons d'artiste principal, puis ses featurings. Recherches Spotify par ISRC lancées 8 à la fois. Un « rien trouvé » Spotify est gardé 30 jours (sinon chaque affichage redemanderait), sauf pour un artiste dont MusicBrainz apporte ensuite l'identifiant Spotify. Mesuré sur l'historique de Jules (top 50 de chaque catégorie, 150 images) : 8 s au premier affichage, 1,2 s ensuite ; 49 photos d'artistes sur 50, toutes les pochettes trouvées (dont 9 par Deezer).
- **Images plus rapides (lot 5d, 14/12/2026)** : `/images` cherche sons, albums et artistes en même temps ; un artiste sans identifiant Spotify est retrouvé d'abord par l'identifiant Spotify d'un de ses sons (un appel groupé `/tracks?ids=` pour 50 sons), sinon par ISRC ; les images des podiums partent dans leur propre demande, avant les autres ; juste après le précalcul d'un import ou d'un recalcul, le fil de fond remplit le cache Spotify du top 50 de chaque catégorie (seulement des numéros du catalogue). Les artistes affichés sur la page Stats (top 50, course, plus skippés) passent en tête de la file du catalogue : 3 de leurs sons les plus écoutés prennent une priorité au-dessus de toutes les autres. Mesures dans « Lot 5d ».
- **Appels Deezer isolés** (décidé le 09/12/2026, option B) : le format JSONP fait tourner du code de Deezer dans la page. Ces appels se font donc dans une petite fenêtre invisible et isolée (iframe « sandbox »), qui renvoie seulement les adresses des images à la page. Le code de Deezer ne voit ni la page, ni les cookies du site. Écarté : JSONP directement dans la page. La quarantaine est aussi imposée par le serveur (en-tête Content-Security-Policy « sandbox » sur le fichier de la fenêtre, et intégration réservée à nos pages) : même ouverte directement ou intégrée par un autre site, la fenêtre reste isolée (relecture du lot 2b).
- **Zones grises acceptées par Jules le 09/12/2026** : durée du cache Spotify (30 jours, choix de Statimusic) ; clause Deezer III.2 (« pas de contenu Deezer associé à des images »), jugée incompréhensible et ignorée ; photos d'artistes Spotify en rond (la règle Spotify interdit de recadrer les pochettes, rien n'est dit pour les photos d'artistes) ; bouton de soutien (V3) à revoir au regard du non-commercial.
- **Si Statimusic devient payant** : couper les appels à Deezer et Spotify, ou obtenir un accord ; vérifier les conditions d'usage commercial de l'API MusicBrainz (les données restent sous CC0).
- **Jeux** : non résolu. Les conditions Deezer (III.3 et III.6) excluent un jeu basé sur les enregistrements, et la politique Spotify (III.2) interdit de créer un jeu, quiz compris, avec la plateforme Spotify : ni extraits, ni pochettes, ni photos Spotify dans les écrans du son roulette. Pistes à trancher au lot 8 : lecteur YouTube intégré et visible (aucune interdiction de jeu trouvée ; identifiant de vidéo et quotas à régler) ; bouton qui ouvre le son dans l'application de l'hôte, avec son propre abonnement ; images du son roulette prises seulement chez Cover Art Archive.

## Précalcul et filtres (décidé le 06/12/2026)

- À l'import : tous les résultats de la vue par défaut (tout l'historique, toutes plateformes).
- Un changement de filtre : calcul à la demande depuis le .parquet, puis résultat gardé dans le cache des filtres.
- Pages détail : courbes et recommandations « À la même période » précalculées pour les éléments les plus écoutés seulement (par exemple le top 200 de chaque catégorie), calculées à la demande pour les autres.
- Règle de rapidité précisée : moins d'1 seconde pour la vue par défaut et pour un filtre déjà utilisé ; quelques secondes au maximum pour un nouveau filtre, avec un indicateur de chargement. Passage possible à des tables de totaux par mois plus tard si les filtres sont trop lents.
- **Récaps filtrés (lot 5d, 14/12/2026)** : les récaps suivent les plateformes et l'unité choisies, jamais la période. Vue par défaut : récaps précalculés, comme avant. Avec un filtre : la liste des années et des mois est calculée avec le filtre ; la page d'un récap est calculée à la demande (même attente que les filtres), puis gardée dans resultats (bloc « recapfiltre:<période>_<unité>_<plateformes> », 10 gardés au plus par utilisateur). Les écoutes sont préparées sur tout l'historique avant d'être filtrées : une écoute est valide ou non quel que soit le filtre (sons courts).
- **Codé au lot 5b (13/12/2026)** : filtres choisis rangés dans la colonne `filtres` de la table utilisateurs (jamais dans l'adresse des pages). Un nouveau filtre est calculé en arrière-plan, un seul calcul à la fois sur le serveur ; la page montre le logo qui tourne et se recharge quand c'est prêt. Résultat (résumé, top 50 de chaque catégorie, évolution, horloge, course, skips) rangé dans la table resultats (bloc « filtre:<dates>_<unité>_<plateformes> ») ; 10 filtres gardés au plus par utilisateur. Un calcul pendant lequel l'historique change (import, recalcul) n'est pas rangé. Décidé avec Jules : « 30 derniers jours », « Cette année » et « L'année dernière » comptés à partir d'aujourd'hui, dans le fuseau de l'utilisateur ; récaps jamais filtrés (revu au lot 5d : ils suivent les plateformes et l'unité, voir plus bas) ; l'unité « Nombre d'écoutes » change les chiffres, les tops (classés par écoutes valides, puis par temps) et les graphiques, pas les skips ; seules les plateformes importées sont proposées.
- **Mesuré le 13/12/2026, en local, sur l'historique fusionné de Jules (139 000 écoutes)** : nouveau filtre sur tout l'historique 4,8 s (téléchargement 0,3 s, préparation 1,1 s, classements 0,7 s, skips 0,6 s, identifiants du catalogue 0,4 s) ; sur une année 1,2 s ; filtre déjà calculé 0,1 s. Mémoire du processus au plus 308 Mo (+170 Mo pendant le calcul). Si un import tourne en même temps (+130 Mo mesurés au lot 4b), le serveur resterait vers 440 Mo, sous les 512 Mo mais sans grande marge. La préparation des écoutes a été accélérée au passage (2,5 s → 1,1 s), ce qui profite aussi au précalcul de l'import.

## Import (décidé le 06/12/2026)

- En arrière-plan, sur le même serveur que le site.
- Un import à la fois (file d'attente).
- Avancement enregistré dans Supabase : un import coupé par un redémarrage reprend à l'étape où il en était.
- Par morceaux, pour tenir dans 512 Mo : un fichier après l'autre, seulement les colonnes utiles, .parquet écrit au fur et à mesure.
- Export Deezer : dates en UTC (vérifié le 06/12/2026 sur un vrai export : en semaine, le début d'écoute du matin se décale d'une heure entre l'heure d'été et l'heure d'hiver). L'historique garde les dates en UTC ; la conversion dans le fuseau de l'utilisateur se fait au calcul.
- Les stats n'attendent pas le catalogue : l'export donne déjà titre, artistes, album, ISRC (Deezer) et secondes écoutées. Les infos du catalogue arrivent ensuite, en arrière-plan. Les images ne ralentissent pas l'import : elles sont demandées à l'affichage (décidé le 07/12/2026).
- **Spotify (lot 4, 10/12/2026)** : historique de streaming étendu seulement (l'export rapide d'un an est refusé : heure à la minute près, il recouperait mal l'étendu). Seuls les fichiers `Streaming_History_Audio_*` sont lus ; podcasts, livres audio et vidéos écartés ; adresse IP, pays et appareil jamais lus. `ts` est l'heure de fin en UTC : l'historique garde l'heure de début (fin − durée écoutée). Les artistes d'un « feat. » ou « with » du titre sont ajoutés au champ artiste, séparés seulement aux virgules comme pour Deezer (relecture du lot 4, option A : « feat. Mumford & Sons » reste un seul artiste, « feat. X & Y » aussi). Un fichier de l'historique est plafonné à 30 Mo décompressé (relecture du lot 4 : un fichier lu prend environ quatre fois sa taille en mémoire, soit 119 Mo mesurés pour 30 Mo ; les vrais fichiers font environ 12 Mo). L'identifiant du son Spotify va dans la colonne `id_plateforme` de l'historique et dans les identifiants du son (rattachement : ISRC, puis identifiant Spotify, puis titre nettoyé + artiste principal). Mesuré sur le vrai export de Jules, en local : 23 692 écoutes, 4 s, 200 Mo au plus.
- **Plusieurs fichiers (lot 4)** : une autorisation d'envoi et un import par fichier, 10 fichiers au plus par envoi ; plateforme déduite par le serveur de l'extension autorisée, contenu revérifié à la lecture.
- **YouTube (décidé le 10/12/2026, codé au lot 4b)** : les infos de l'API YouTube Data (durée, catégorie) vont dans un cache de 30 jours au plus (conditions de l'API YouTube), comme le cache Spotify ; le temps d'écoute calculé reste dans l'historique.
- **YouTube, précisions du code (lot 4b, 10/12/2026)** :
  - On dépose le .zip de Takeout tel quel (4,8 Mo pour 7 ans d'historique, contre 72 Mo pour le `watch-history.html` seul, au-dessus des 50 Mo de l'espace d'envoi). Le .html ou le .json seul passe aussi, sous 50 Mo. Dans le zip, seul `watch-history` est lu : recherches, commentaires et abonnements ne sont jamais ouverts.
  - Un .zip ou un .json peut venir de Spotify ou de Google : le serveur reconnaît la plateforme au contenu, à la lecture. Le navigateur propose la sienne seulement pour l'affichage pendant l'attente.
  - Lecture en continu, jamais le fichier entier en mémoire. Dates du .html en français et en anglais (autre langue : message qui conseille le format JSON). Heures du .html : « CET » = UTC+1 toute l'année (vérifié sur le vrai export : certaines entrées donnent aussi l'heure UTC).
  - Nouvelle étape d'import « youtube », après la lecture : infos de l'API par paquets de 50 (4 demandes en même temps), table `cache_youtube` (serveur seulement), durée écoutée, détection par couches, mix. Les vidéos non musicales ne sont pas enregistrées (moins de données personnelles ; une règle changée demande de réimporter). Pubs (rubrique « Informations détaillées »), publications et vidéos supprimées : écartées, mais elles coupent la vidéo d'avant.
  - Quota épuisé, clé absente ou API injoignable : l'import continue avec les couches 1 à 3 et la durée plafonnée à 4 min (décidé le 10/12/2026).
  - Artiste et titre : chaîne « Topic » = l'artiste ; sinon « Artiste - Titre (Official Video) » découpé, mentions propres à YouTube retirées (Official Video, Clip officiel, Lyrics, Audio…), Live, Remix et Sped up gardés ; sinon titre de la vidéo et nom de la chaîne. L'identifiant de la vidéo est rattaché au son (type « youtube »). Un mix n'entre pas dans le catalogue.
  - Mix : compté dans le temps total et dans les écoutes du résumé (décidé le 10/12/2026), dans aucun top ; classement « mix » à part, par titre de la vidéo et chaîne.
  - Mesuré en local sur le vrai export de Jules : 66 916 entrées (7 ans), 48 634 vidéos distinctes, soit environ 975 demandes à l'API (quota : 10 000 par jour pour tout le site). Lecture 3 s, tri 4 s, 185 Mo de mémoire au plus. Sans l'API, seules 4 109 écoutes sont reconnues (YouTube Music et Topic).
  - **Import complet du vrai export (11/12/2026, avec l'API)** : 306 s, dont 259 s pour l'étape youtube (973 demandes à l'API, cache, catalogue) ; 269 Mo de mémoire au plus. 10 225 écoutes de musique gardées sur 57 139 vidéos (dont 1 051 mix), 46 914 vidéos écartées. Couches : YouTube Music 3 206, Topic 903, catalogue 5, indices 6 111. Réimport du même fichier (infos déjà en cache, aucune demande à l'API) : 197 s, dont 154 s pour l'étape youtube (lecture du cache et du catalogue par paquets de 100), 266 Mo au plus ; 42 vidéos reconnues par le catalogue cette fois. `/stats` : 0,26 s en médiane. Les 5 minutes visées pour un gros historique sont tout juste tenues au premier import : la lecture du cache et du catalogue est à accélérer si ça devient gênant. Un essai est resté bloqué 30 min sur une demande à Supabase sans réponse (incident isolé, non reproduit).

- Repli possible : un deuxième serveur Heroku réservé aux imports (environ 1 $ par mois de plus) si le site rame pendant les imports.

## Cache (décidé le 06/12/2026, revu le 09/12/2026)

- Résultats des filtres : dans une table Supabase (survit aux redémarrages), effacés à chaque nouvel import ou retrait d'import de l'utilisateur, et à la suppression du compte.
- Fichiers du site (CSS, JavaScript, logo, polices) : gardés longtemps par le navigateur, nom changé automatiquement à chaque mise à jour.
- Pochettes Cover Art Archive : adresse stockée dans le catalogue, jamais l'image.
- Pochettes et photos d'artistes Spotify : adresse gardée 30 jours au plus dans le cache Spotify, hors du catalogue.
- Pochettes et photos d'artistes Deezer : rien de stocké sur le serveur.
- Photos des artistes cliquables : préchargées par le navigateur du visiteur, qui seul les garde.
- Appels à MusicBrainz : le catalogue commun sert de cache.
- Mode hors ligne : à voir avec la PWA, en fin de développement.

## Schéma de données (décidé le 06/12/2026, catalogue revu le 09/12/2026)

**Identité d'un son** : chaque son regroupé (single, version album, remaster) a un **identifiant interne**. L'ISRC, l'identifiant MusicBrainz, l'identifiant Deezer, l'identifiant Spotify et l'identifiant de vidéo YouTube sont des identifiants parmi d'autres, rattachés au son. Cette règle remplace celle de la V1 (« l'ISRC identifie un son »).

**1. Comptes et amis** (tables)
- utilisateurs : compte Supabase Auth, prénom ou pseudo (1 à 30 caractères, pas unique), fuseau horaire, filtres choisis (lot 5), partage avec les amis (lot 7), formule (prévu pour plus tard), date d'inscription, version de session, recalcul demandé. L'e-mail reste dans Supabase Auth, sans copie (décidé au lot 3 : une copie pourrait ne plus correspondre après un changement d'adresse).
- amis : deux utilisateurs, statut (demande ou ami), date. Une seule ligne par paire ; son identifiant au hasard désigne le profil d'un ami dans les adresses (`/amis/<identifiant>`), jamais celui du compte (lot 7).
- invitations : lien d'invitation de chaque utilisateur (code de 128 bits au hasard), remplacé quand il retire un ami (lot 7).
- Stats d'un ami (lot 7) : la RLS des tables de stats ne change pas, un ami n'y lit rien directement. Le serveur vérifie à chaque page l'amitié et le partage, puis lit pour lui. Mêmes pages que Stats générales (`app/routes.py`, `page_stats`), mêmes caches, rangés avec le compte de l'ami.

**2. Imports et historique**
- imports (table) : plateforme, nom du fichier, période couverte, date, statut, avancement. La période couverte (première et dernière écoute du fichier) sert seulement à l'affichage dans Mes imports, jamais aux calculs.
- historique (fichier .parquet privé, un par utilisateur) : une ligne par écoute avec date et heure, plateforme, son reconnu ou non, titre et artiste d'origine, secondes écoutées, écoute valide, skip, mix, import d'origine, autres imports qui la contenaient.
- Le dédoublonnage ne compare que des écoutes d'une même plateforme (plateforme + date et heure + titre). Pour YouTube et YouTube Music, l'identifiant de la vidéo remplace le titre (décidé le 11/12/2026, relecture du lot 4b, option B) : le titre d'une même vidéo change selon que l'API a répondu ou non (quota épuisé, vidéo devenue introuvable), alors que son identifiant ne change jamais. Des plateformes utilisées en même temps ne se gênent pas.

**3. Catalogue commun** (tables, partagées, rien de personnel)
- sons : identifiant interne, titre nettoyé, artiste principal, durée, date de sortie, adresse de la pochette (Cover Art Archive).
- identifiants des sons : ISRC, MusicBrainz, Deezer, Spotify, vidéo YouTube ; plusieurs par son.
- artistes : nom, identifiant MusicBrainz, identifiant Spotify, identifiant Deezer (pour demander la photo ; la photo n'est jamais stockée dans le catalogue). Le nombre d'albums et de sons sortis est reporté en V3.
- albums : titre, artiste, date, pochette (Cover Art Archive), nombre de titres.
- liens son ↔ artistes (featurings) et son ↔ album.
- cache Spotify (hors catalogue) : son ou artiste, adresse de la pochette ou de la photo, date ; effacé après 30 jours au plus.
- file d'attente du catalogue (serveur seulement, rien de personnel) : son à chercher dans MusicBrainz, priorité, durée de référence et écoute la plus longue, statut, tentatives. Remplie à l'étape « catalogue » de chaque import. Priorité = secondes d'écoute du son dans l'import qui l'a le plus écouté (le maximum, pas la somme : un import repris après une coupure ne compte pas deux fois). Les durées viennent de l'import qui a le plus d'écoutes du son ; un son introuvable retourne dans la file quand un import en apporte plus. Traitée par le fil de fond, après les imports : elle s'arrête dès qu'un import arrive. 4 sons traités en même temps : MusicBrainz reste à une requête par seconde pour tous réunis, mais les lectures et écritures Supabase et les vérifications Cover Art Archive avancent pendant ce temps. MusicBrainz indisponible : pause d'une minute. Erreur inattendue sur un son : 3 essais, puis il est mis de côté. Dates de sortie partielles complétées au 1er (« 1975 » → 01/01/1975). Pochette et identifiant MusicBrainz donnés à l'album de l'historique seulement si MusicBrainz a trouvé ce même album (décidé le 09/12/2026).

**4. Résultats précalculés de la vue par défaut** (tables, par utilisateur)
- résumé : temps total, minutes par jour, nombre d'artistes (ou « bientôt disponible »).
- classements : chaque artiste, son, album et mix avec rang, minutes, écoutes, date de découverte. Sert aux podiums, aux tops complets, au haut des pages détail et à la recherche. Un son est regroupé par son identifiant interne quand il est dans le catalogue, sinon par titre nettoyé + artiste principal (décidé le 13/12/2026). Tous les classements restent dans la base (décidé le 13/12/2026, à revoir si la base gratuite se remplit).
- Fait au lot 5a : les blocs suivants (skips, évolution, horloge, course, récaps) sont rangés dans une seule table **resultats** : une ligne par utilisateur et par bloc (« evolution », « horloge », « course », « skips », « recaps », « recap:2025 », « recap:2025-03 »…), son contenu en JSON. RLS : chacun lit ses lignes, seul le serveur écrit ; effacée avec le compte. Remplacée en entier à chaque import ou recalcul.
- skips : taux de skip, nombre de lancements, pour les artistes et sons lancés au moins 10 fois et skippés au moins une fois (mix exclus, un featuring compte pour chaque artiste).
- évolution : minutes et écoutes par mois et par plateforme (barres années/mois, répartition par plateforme).
- horloge : minutes par heure de la journée.
- course des artistes : cumul de chaque artiste passé dans le top 7 à un moment de la période (la page montre le top du moment, design_v2.md), par jour (31 jours au plus), par semaine du lundi au dimanche (un an au plus) ou par mois.
- récaps : chiffres clés et top 50 de chaque année et de chaque mois.
- pages détail (fait au lot 5c) : une fiche par élément (rang, découverte, tops, discographie, temps d'écoute par plateforme pas à pas, recommandations) dans la table resultats, bloc « detail:artiste:12 », pour le top 200 de chaque catégorie (seuil confirmé par la mesure du lot 5c). Les autres, et toutes celles d'une vue filtrée, sont calculées à la demande, en arrière-plan, et gardées dans un cache à part (bloc « fiche:<filtre>:artiste:12 », 30 au plus par utilisateur, effacé à chaque import ou recalcul).
- cache des filtres : une ligne par filtre et par utilisateur dans la table resultats (bloc « filtre:… »), avec tous les blocs que les pages filtrées affichent (fait au lot 5b).

**5. Jeux** (tables, option D de `jeux_temps_reel_v2.md`)
- profil de jeu : sons de chaque utilisateur qui peuvent sortir en partie. Lu directement dans Supabase par les téléphones, sans passer par Flask : un redémarrage du serveur ne coupe pas une partie.
- salons : code, hôte, jeu, réglages. Supprimé à la fermeture du salon.
- joueurs du salon : ordre d'arrivée, connecté ou non.
- état de la partie : manche en cours, scores, votes, likes. Supprimé à la fin de la partie.

**Compte démo** : mêmes tables, avec un utilisateur spécial et des amis bots.

**Suppression d'un compte (RGPD)** : effacement de son fichier d'historique, de ses lignes dans les familles 1, 2, 4 et 5, et de ses amitiés. Le catalogue commun reste. Fait au lot 3 (`app/comptes/donnees.py`) : historique, exports envoyés, fichiers de travail, imports, résultats, puis compte Supabase Auth et ligne utilisateurs ; amitiés et lien d'invitation ajoutés au lot 7 ; jeux à y ajouter au lot 8. Un ménage horaire efface les exports abandonnés (plus de 24 h sans import) et les fichiers restés d'un compte supprimé pendant un import.

**Retrait d'un import et changement de fuseau (lot 3)** : recalcul en arrière-plan. Chaque écoute garde son import d'origine et la liste des autres imports qui la contenaient aussi (décidé le 09/12/2026, option B : sinon, retirer un vieil export ferait perdre les écoutes qu'un export plus récent contenait aussi, puisque le dédoublonnage n'en garde qu'un exemplaire). Au recalcul, une écoute reste tant qu'un de ses imports existe, puis la vue par défaut est recalculée dans le fuseau de l'utilisateur. Les anciennes stats restent affichées pendant ce temps.

## Mesures restantes

Reportées dans les lots de développement, avec le lot où chacune est faite : voir `developpement_v2.md`. Chaque résultat est ajouté ici une fois mesuré.

## Résultats des mesures

Mesuré le 06/12/2026 sur le vrai historique Deezer de Jules (8 Mo, 142 602 lignes, 99 518 écoutes valides, 11 278 sons, 6 ans), importé pour l'utilisateur de test puis effacé. Chiffres seuls, aucun contenu.

### Lot 2 – Taille du catalogue préchargé

- Préchargement de 2 000 artistes (50 sons chacun) : environ 77 000 sons.
- Après l'import de l'historique : 84 464 sons, 14 732 artistes, 43 542 albums. Tables du catalogue : **75 Mo**, soit **environ 900 octets par son**, avec sa part d'artistes, d'albums, d'identifiants et de liens. Le plus lourd : sons (23 Mo), albums (14 Mo), identifiants (12 Mo), liens son ↔ artistes (12 Mo).
- Base entière : 90 Mo sur les 500 Mo gratuits.
- Sons préchargeables : environ 110 000 pour 100 Mo. Proposition : 200 Mo au plus pour le catalogue (environ 220 000 sons), le reste pour les résultats des utilisateurs.
- **Point à surveiller** : les classements d'un gros historique pèsent aussi lourd qu'un petit catalogue. 15 456 lignes pour ce seul utilisateur, 7 Mo, soit environ 450 octets par ligne. 50 utilisateurs comme lui prendraient 350 Mo. À régler au lot 5, avec les tops complets : par exemple, seulement le haut des classements dans la base, le reste dans un fichier du stockage (1 Go gratuit). Décidé le 13/12/2026 : tout garder dans la base pour l'instant.

### Lot 2 – Taux de sons trouvés sans appel API

- **35 % des sons et 39 % du temps d'écoute** de cet historique étaient déjà dans le catalogue préchargé, reconnus par titre nettoyé + artiste principal. Avec seulement les 100 artistes du classement (4 590 sons), c'était 8 % des sons et 13 % du temps.
- Pour un export Deezer, un son inconnu n'a pas besoin de l'API pour être compté : l'export donne titre, artistes, album et ISRC. L'API ne sert qu'à sa photo ou sa pochette.
- Pour Spotify et YouTube (lot 4), le taux compte davantage : il faudra un identifiant ou une image pour les sons inconnus.

### Lot 2 – Mémoire et rapidité (critère de fin du lot)

- Import complet de cet historique : 130 s (lecture 22 s, dédoublonnage 10 s, catalogue 56 s, historique 2 s, précalcul 38 s, nettoyage 2 s).
- **Mémoire maximale : 415 Mo** (149 Mo au départ, site chargé), sous la limite de 512 Mo. Pic au précalcul. Mesuré sous Windows : Heroku (Linux) compte un peu différemment. La marge (environ 100 Mo) est à revérifier sur Heroku à l'étape 12 (mise en ligne), avec un historique plus gros si possible.
- **`/stats` : 0,35 s** en médiane (0,64 s au plus), sous 1 s.

### Lot 2 – Conditions de l'API Deezer (lues le 06/12/2026)

Source : https://developers.deezer.com/termsofuse (« Last updated: 27 October 2026 »). Lecture de Claude, pas un avis juridique.

- **III.4** : pas de base séparée ni de copie locale du contenu Deezer, métadonnées comprises. Un catalogue préchargé depuis Deezer en est une.
- **III.2** : pas de contenu Deezer associé à des images.
- **III.1 et II.d** : usage personnel et non commercial, sans revenu.
- **III.3 et III.6** : extraits seulement par le widget Deezer ; pas de jeu basé sur les enregistrements.
- **II.i et IX** : Deezer peut retirer l'accès à tout moment.
- Ni durée de conservation ni limite d'appels chiffrée dans ce texte. Limite connue des développeurs (non écrite dans ces conditions) : 50 appels toutes les 5 secondes.
- La création de nouvelles applications Deezer est fermée depuis 2024-2025 ; seule l'API publique sans clé reste utilisable.

Conséquence : voir « Sources du catalogue ».

### Conditions de l'API Spotify (lues les 06 et 09/12/2026)

Lecture de Claude, pas un avis juridique.

- Pas de base de données ni de compilation du contenu Spotify, sauf le strict nécessaire au fonctionnement ; pas de stockage illimité.
- Cache temporaire des métadonnées et des pochettes permis, seulement pour les performances. Aucune durée chiffrée.
- Mode développement (depuis février 2026) : projets personnels non commerciaux, compte Premium obligatoire, une seule application par développeur, 5 utilisateurs connectés au plus (sans effet ici : pas de connexion Spotify). Plus de récupération de plusieurs sons en un appel pour les nouvelles applications.
- Visuels non modifiés : pas de pochette recadrée ni recouverte.
- Politique développeur, III.2 : ne pas créer de jeu, quiz compris.

### MusicBrainz comme catalogue (mesuré les 06 et 07/12/2026)

Script jetable, hors du dépôt, sur l'historique Deezer de Jules (99 518 écoutes valides) et un petit export Spotify étendu (18 h). Règles du site reprises telles quelles.

- **Top 500 des sons (41 % du temps d'écoute)** : 97,2 % du temps reconnu (486 sons sur 500) : 58,0 % par ISRC, 38,8 % par titre identique, 0,4 % par titre approché. Durée et date de sortie : 96,4 %. Pochette (Cover Art Archive) : 97,0 %. Correspondances vérifiées à la main : justes, durée à 2 s près en général.
- **14 ratés du top 500** : freestyles, sons peu connus, musique classique, absents de MusicBrainz ou sans durée.
- **Sons écoutés sur Spotify (sans ISRC)** : 86,9 % (77,6 % pour ceux écoutés seulement sur Spotify). Peu de données, à prendre avec prudence.
- **Durée de référence d'un son** : la durée d'écoute qui revient le plus souvent. L'écoute la plus longue ne convient pas : dans l'export Deezer, le temps d'écoute atteint parfois deux fois la durée du morceau.
- **Règles de correspondance** : par ISRC (sûr) ; sinon titre et artiste nettoyés identiques, durée MusicBrainz à 30 s au plus de la durée de référence et pas plus de 5 s en dessous ; sinon titre approché (8 caractères ou plus, un artiste en commun, durée à 5 s près). Les lives, remix et versions accélérées ne sont jamais pris pour l'original. Comparer le nom crédité sur le son, pas seulement le nom officiel de l'artiste.
- **Longue traîne** (règle validée par Jules le 07/12/2026) : quand un son a trop peu d'écoutes pour avoir une durée de référence, il est accepté si titre et artiste nettoyés sont identiques et si la durée MusicBrainz n'est pas plus courte que l'écoute la plus longue (à 5 s près). Récupère environ 20 des 28 ratés de ce type.
- **Débit** : environ un son toutes les 2 à 3 s (730 refus pour 1 106 requêtes). Cause comprise au lot 2b (09/12/2026) : MusicBrainz refuse parfois une requête (503) même à une par seconde, et accepte la suivante. Le site ralentit après chaque refus (+ 0,5 s entre deux requêtes, jusqu'à 3 s), réaccélère doucement ensuite (- 0,1 s par requête acceptée, jamais sous 1 s), et abandonne après 5 refus de suite : la file fait alors une pause d'une minute. Une fiche d'artiste n'est demandée qu'une fois par serveur allumé.
- **Précisions du code (lot 2b, 09/12/2026)** : durée de référence = durée d'écoute qui revient au moins 2 fois (sinon règle de la longue traîne) ; titres comparés sans les mentions de version, vérifiées à part (MusicBrainz appelle souvent un live comme l'original, avec « live » en précision) ; 50 fiches demandées par recherche (un son connu en a souvent des dizaines). Entre plusieurs fiches acceptées : celle de l'album de l'historique, puis celle qui a un vrai album (pas seulement des compilations), puis la plus ancienne, puis la durée la plus proche. Album choisi : celui de l'historique s'il existe dans MusicBrainz, sinon le premier album officiel sans compilation ni bande originale. Pochette : celle de cet album, sinon une autre édition du même album.
- **Erreurs connues** : ISRC parfois rattaché à la mauvaise version, album parfois une compilation ou une bande originale, date de sortie parfois trop récente.
- **Nombre d'albums des artistes** : faux dans les deux sources sans tri (Deezer compte singles et éditions en double, MusicBrainz compte bootlegs, mixtapes et compilations). Bandeau de la discographie reporté en V3.
- **Widget Deezer** : fonctionne sur téléphone (testé par Jules). Lecteur Spotify : pas encore testé.

### Page de test des images (notée par Jules le 09/12/2026)

Page HTML locale, hors du dépôt : 100 artistes et 200 sons les plus écoutés de l'historique Deezer de Jules, notés à l'œil. Spotify n'était pas dans le test ; Jules connaît la qualité de ses images par la V1, qui n'utilisait que Spotify pour les pochettes et les photos.

- **Photos d'artistes, bonne photo en part du temps d'écoute** : Deezer 99 % (99 artistes sur 100, une seule fois la mauvaise personne) ; TheAudioDB 75 % (60 bonnes, 39 absentes) ; Wikimedia Commons 61 % (51 bonnes, 16 mal cadrées, 33 absentes) ; fanart.tv 22 % (20 bonnes, 77 absentes). Les trois sources libres réunies laissent 26 artistes sans bonne photo (16 % du temps d'écoute). Les photos libres sont souvent anciennes ou prises de loin.
- **Pochettes (107 sons notés)** : 78 identiques entre Cover Art Archive et Deezer, 11 autres versions, 4 mauvaises, 14 absentes. Les absentes viennent surtout de Deezer, qui renvoie une image vide (exemple : l'album Agartha de Vald, présent dans Cover Art Archive). Deezer, interrogé par ISRC, tombe parfois sur une compilation (8 cas sur 200, dont « Golf Hits » pour un titre de Queen) ; Cover Art Archive se trompe aussi parfois d'album. La qualité des images Cover Art Archive est très bonne.

### Lot 2b – Spotify et Deezer (vérifié le 09/12/2026)

Script jetable, hors du dépôt, sur 3 sons connus (aucune donnée de Jules).

- **Application Spotify de Jules** (créée avant février 2026) : recherche par ISRC, son, artiste (photo comprise) et album par identifiant fonctionnent. Les appels groupés (`/tracks?ids=`, `/artists?ids=`, `/albums?ids=`) fonctionnent encore pour elle ; une nouvelle application ne les aurait plus. La recherche accepte jusqu'à 20 résultats.
- **Limite d'appels Spotify** : aucun nombre publié (fenêtre glissante de 30 secondes). 60 appels à la suite (31 s) sans refus. En cas de refus (code 429), Spotify dit combien de secondes attendre : le site attend, puis réessaie.
- **Deezer depuis le navigateur** : l'API Deezer n'autorise pas les appels venant d'une autre page web, sauf au format JSONP (réponse chargée comme un petit script). Ce format fonctionne ; c'est lui que le site utilise.
- **Pochette Deezer par titre et artiste de l'album** : le bon album arrive en premier sur les 3 essais, avant les éditions spéciales.

### Lot 2b – Critères de fin (mesurés le 09/12/2026)

`scripts/mesurer_catalogue.py`, sur le vrai historique Deezer de Jules (11 278 sons), après le passage de la file sur le top 500. Totaux seulement.

- **Top 500 des sons** : 97,0 % du temps d'écoute reconnu (485 sons trouvés sur 500). Objectif : 95 %.
- **Images du top 50** : artistes 50/50 (Spotify) ; sons 50/50 (47 Cover Art Archive, 2 Spotify, 1 Deezer) ; albums 50/50 (49 Cover Art Archive, 1 Deezer).
- **Aucune donnée Deezer stockée** : 0 adresse d'image Deezer en base, colonnes photo et album Deezer supprimées.
- **Cache Spotify** : une adresse de 31 jours est effacée par la purge du fil de fond.
- **Deezer et Spotify coupés** : page Stats et images répondent, emplacements gris à la place.
- **Vitesse de la file** : environ 8 sons par minute mesurés (un son à la fois), 2 par minute pendant un moment où MusicBrainz refusait 6 requêtes sur 8. Plafond : environ 2 requêtes MusicBrainz par son (recherche, puis fiche de chaque nouvel artiste) à une par seconde, soit 30 sons par minute au mieux. Le traitement de 4 sons à la fois et le rythme qui s'adapte aux refus (ajoutés le même jour) restent à mesurer. Un historique de 11 000 sons demande donc plusieurs heures ; les stats, elles, n'attendent pas.

### Lot 4b – Détection musique YouTube (mesurée le 11/12/2026)

`scripts/etiqueter_youtube.py` puis `scripts/mesurer_youtube.py`, sur 200 vidéos tirées au hasard dans l'historique YouTube de Jules (pondérées par le nombre de vues), étiquetées à la main : 199 retenues (28 musique, 171 pas musique, 1 « je ne sais pas »). Totaux seulement.

- **Réglages de départ** : musique reconnue 27/28 vidéos (99 % des vues) ; vidéos non musicales gardées 13/171 (9 % des vues), toutes par la couche 4. Ce sont surtout des vidéos qui parlent de rap (analyses, quiz, punchlines, décryptages), classées « Musique » par YouTube, et des extraits de quelques secondes.
- **Réglages retenus** (couche 4) : aucun point pour une vidéo de moins d'1 min, ni pour un titre de format « parlé » (analyse, réaction, interview, quiz, décryptage, punchlines, documentaire, top 10…). Seuil inchangé (3 points).
- **Résultat** : musique reconnue 26/28 vidéos (**99 % des vues**) ; vidéos non musicales gardées 4/171 (**4 % des vues**). Couches 1 et 2 : aucune erreur. Les 2 sons ratés durent 45 s. Les 4 gardées à tort ont un titre sans indice de format parlé.
- **Limite** : les réglages ont été choisis sur ces mêmes 200 vidéos, donc le vrai taux d'erreur est sans doute un peu plus haut. Historique de Jules surtout rap français : à revérifier avec d'autres historiques (compte démo, amis).

### Lot 5c – Pages détail (mesurées le 13/12/2026)

`scripts/mesurer_details.py`, en local, sur l'historique fusionné de Jules (195 000 écoutes : 4 779 artistes, 6 328 albums, 15 143 sons). Durées et tailles seulement.

| Seuil | Fiches | Calcul | Poids dans la base |
|---|---|---|---|
| Top 50 | 150 | 5,5 s | 1,4 Mo |
| Top 100 | 299 | 9,5 s | 2,7 Mo |
| **Top 200 (retenu)** | 599 | 17 s | 5,0 Mo (8 Ko par fiche, 17 Ko au plus) |
| Top 400 | 1 199 | 32 s | 8,9 Mo |

- **Seuil retenu : top 200.** L'import s'allonge de 17 s (en arrière-plan) ; une page du top 200 se lit en **0,15 s**.
- **Revu le 14/12/2026** (courbe retirée, graphique par plateforme pas à pas, discographie sans singles) : 599 fiches en 14 s, 4,0 Mo (7 Ko par fiche, 12 Ko au plus) ; précalcul de l'import 434 Mo au plus ; fiche à la demande 2,5 à 4,2 s, 370 Mo au plus. Page détail complète (fiche, pochettes, dates de sortie) : environ 0,35 s une fois la connexion à Supabase ouverte.
- **Mémoire de l'import** : 426 Mo au plus pendant le précalcul, fiches comprises (415 Mo mesurés au lot 2, sans les fiches).
- **Fiche à la demande** : 4,8 s sur tout l'historique, 3,2 s sur une année. Mémoire du processus au plus 360 Mo, après trois réglages : historique brut libéré dès la préparation, mix retirés une seule fois, pas de copie des écoutes sans filtre (474 Mo avant).
- **Point à surveiller** : 5 Mo de fiches s'ajoutent aux 7 Mo de classements pour un gros historique comme celui-ci. 40 utilisateurs comme lui rempliraient la moitié de la base gratuite (500 Mo). À revoir avec le poids des classements si la base se remplit (même décision que le 13/12/2026 : tout garder pour l'instant).

### Lot 5d – Points techniques (mesurés le 14/12/2026)

En local, sur l'historique fusionné de Jules (194 000 écoutes). Totaux seulement.

- **Recherche groupée des ISRC** (`scripts/mesurer_file.py`, 4 minutes de chaque, MusicBrainz refusait environ 4 requêtes sur 10 pendant les deux mesures) : sans elle 5,3 sons par minute (1,7 requête acceptée par son) ; avec elle 20,6 sons par minute (0,6 requête acceptée par son, une requête pour 10 ISRC). Environ 3 à 4 fois plus rapide. Sons trouvés : 7 sur 7 sans regroupement, 77 sur 80 avec (3 introuvables) ; les deux mesures ne portent pas sur les mêmes sons (la file avance) et la première est courte, mais rien n'indique que le regroupement trouve moins : la requête groupée interroge le même index que la recherche d'un seul ISRC ; une réponse incomplète (plus de 100 enregistrements) est ignorée et chaque son fait alors sa propre recherche ; un ISRC sans résultat passe ensuite, comme avant, à la recherche par titre et artiste. Le paquet de 20 sons attend toujours le plus lent avant le suivant : gardé, car la recherche groupée se fait par paquet ; le gain à attendre de sa suppression est faible devant celui de la recherche groupée.
- **Fiche d'artiste MusicBrainz** : avant de la demander, la file regarde si un artiste du catalogue porte déjà cet identifiant MusicBrainz ; la fiche survit ainsi aux redémarrages.
- **Images du top 50** (`scripts/mesurer_images.py`, 150 éléments, cache Spotify vidé) : avant le lot 5d, podiums en 2,3 s et tout en 2,5 s ; avec le lot 5d, podiums en 2,0 s et tout en 2,0 s ; cache rempli à la fin de l'import en 2,6 s (arrière-plan), puis premier affichage en 0,3 s pour les podiums et 0,6 s pour tout. Les 8 s du lot 2b ne se retrouvent plus à cache vide : les identifiants Spotify des artistes, trouvés depuis, sont gardés dans le catalogue.
- **Sons écoutés seulement sur YouTube** (aucun ISRC ni identifiant Deezer ou Spotify) : 1 sur les 500 sons les plus écoutés, sans pochette. Point clos sans élargir la marge de durée : trop rare pour en valoir la peine.
- **Filtres** (`scripts/mesurer_filtres.py`) : nouveau filtre sur tout l'historique 7,8 s, sur une année 3,1 à 3,9 s, 30 derniers jours 2,7 s ; déjà calculé 0,1 s. Nouveau récap filtré (une année, une plateforme) 3,0 s, puis 0,1 s. Mémoire du processus au plus 445 Mo. L'historique a grossi depuis le lot 5b (139 000 → 194 000 écoutes) ; une lenteur ajoutée par le lot 5d a été corrigée (noms d'artistes protégés comparés un par un à chaque champ artiste : 7,3 s → 4,1 s sur une année).
- **Point à surveiller** : 445 Mo au plus pendant un calcul de filtre, pour 512 Mo sur Heroku. Un import en même temps dépasserait. À revoir avant l'étape 12 (par exemple : un seul calcul lourd à la fois, import compris).
