# Statimusic V2 — Développement par lots

*Étape 10 du plan de refonte, en cours depuis le 06/12/2026. Une copie de ce fichier se trouve dans `docs/` du dépôt : si l'une change, mettre l'autre à jour.*

## Organisation du dépôt

- Dépôt `TORiiiii05/statimusic`. La V1 est gardée dans la branche `archive-v1`, comme archive (référence pour le code).
- `main` = la V2, repartie de zéro. statimusic.fr reste hors ligne jusqu'à l'étape 12 : service Render suspendu avant le premier envoi de la V2 sur `main`, pour qu'aucune version en cours ne soit mise en ligne.
- Une branche par lot (`lot-01-fondations`, `lot-02-import-deezer`…). Fusion dans `main` par une demande de fusion (pull request), après les tests automatiques de GitHub et une relecture par une session Claude Code neuve.
- `CLAUDE.md` à la racine du dépôt : règles et façon de travailler. Les documents de référence sont copiés dans `docs/` (architecture, design, wireframes, arborescence, cadrage, jeux, plateforme de marque, ce fichier).

## Déroulé d'un lot

1. `/clear`, nouvelle branche.
2. Mode plan : Claude Code lit `CLAUDE.md` et la fiche du lot, propose un plan en français simple avec un critère de fin vérifiable.
3. Jules valide, Claude Code code.
4. Claude Code donne une liste « Comment tester ». Jules teste.
5. Après validation : `CHANGELOG.md`, commit, demande de fusion, relecture par une session neuve, fusion.
6. Statut du lot mis à jour ici et dans `docs/`.

## Lots

| # | Lot | Contenu | Critère de fin | Statut |
|---|---|---|---|---|
| 1 | Fondations | Ancien code retiré de `main` (gardé dans `archive-v1`). Structure Flask, `requirements.txt`, configuration par variables d'environnement, `.env.example`, `.gitignore`. Connexion au projet Supabase V2 (région européenne). Variables CSS de `design_v2.md`, polices, gabarit de base, page provisoire. pytest et un premier test. GitHub Actions lance les tests à chaque demande de fusion. `CHANGELOG.md`, `README.md` | La page provisoire s'affiche en local avec les couleurs et typos du design ; les tests passent sur GitHub | Fait (06/12/2026) |
| 2 | Tranche verticale Deezer → stats | Envoi d'un export Deezer vers le stockage privé, import en arrière-plan par morceaux avec reprise après coupure, catalogue commun et identifiant interne des sons, historique .parquet, précalcul de la vue par défaut, page Stats générales basique. Utilisateur de test créé à la main dans Supabase (les comptes arrivent au lot 3). Règles d'accès (RLS) sur chaque table créée. Données de test : un petit export Deezer inventé (une cinquantaine d'écoutes avec les cas piégeux, valeurs attendues calculées à la main) dans le dépôt ; l'historique complet de Jules reste en local, jamais sur GitHub, et sert seulement aux mesures de mémoire et de vitesse | Les chiffres du fichier de test égalent les valeurs attendues ; vue par défaut en moins d'1 s ; un historique complet s'importe sans dépasser 512 Mo ; un import coupé reprend | Fait (06/12/2026) ; remplissage du catalogue à refaire au lot 2b |
| 2b | Catalogue et images | Remplacer le préchargement depuis l'API Deezer par le catalogue décrit dans `architecture_v2.md` (« Sources du catalogue ») : MusicBrainz par ISRC puis titre et artiste (avec la règle de la longue traîne validée le 07/12/2026), identifiants MusicBrainz, Spotify et Deezer des artistes. Pochettes : Cover Art Archive, puis Spotify, puis Deezer. Photos d'artistes : Spotify, puis Deezer, en reprenant la recherche d'artistes Spotify de la V1 (branche `archive-v1`). Cache Spotify de 30 jours au plus, hors catalogue ; Deezer appelé à l'affichage, rien stocké. Préchargement par le navigateur des photos des artistes cliquables, apparition en fondu. Un réglage pour couper Deezer et un pour couper Spotify. File d'attente en arrière-plan dans Supabase, sons les plus écoutés d'abord, une requête par seconde vers MusicBrainz. Retirer du catalogue les données venues de Deezer | Sur l'historique de Jules : au moins 95 % du temps d'écoute du top 500 reconnu, pochettes et photos affichées pour le top 50 des artistes ; aucune donnée Deezer stockée ; adresses Spotify effacées après 30 jours ; préchargement des photos en place sur la page Stats (la photo déjà affichée en arrivant sur la page d'un artiste depuis la page d'un son se vérifie au lot 5, quand ces pages existent, décidé le 09/12/2026) ; site utilisable avec Deezer et Spotify coupés | Fait (09/12/2026) |
| 3 | Comptes | Supabase Auth : inscription, connexion, mot de passe oublié, Paramètres, Mes imports, suppression du compte et de ses données | Parcours complet testé ; un utilisateur ne peut pas lire les données d'un autre | Fait (10/12/2026) |
| 4 | Spotify et fusion | Import Spotify (historique étendu seulement, décidé le 10/12/2026), dépôt de plusieurs fichiers à la fois, fusion des historiques. Lot coupé en deux le 10/12/2026 | Un historique Deezer + Spotify donne les bons totaux ; un même son ne compte qu'une fois ; réimport sans doublon ; vrai export Spotify sous 512 Mo | Fait (10/12/2026) |
| 4b | YouTube et YouTube Music | Import Google Takeout (.html par défaut, .json), API YouTube Data (cache de 30 jours, décidé le 10/12/2026), détection musique par couches, durée estimée, règle des mix (exclus de tous les tops, décidé le 10/12/2026) | Un historique Deezer + Spotify + YouTube donne les bons totaux ; mesure des 200 vidéos étiquetées | Fait (11/12/2026) |
| 5 | Stats complètes | Toutes les vues de Stats générales, filtres et cache des filtres, recherche, tops complets, plus skippés, récaps, pages détail (sans le bandeau de la discographie, reporté en V3) | Toutes les maquettes de stats reproduites ; nouveau filtre en quelques secondes au plus, filtre déjà utilisé en moins d'1 s | À faire |
| 6 | Pages publiques et import | Accueil public, Importer, Comment obtenir mon historique, Traitement (moment DVD), Comment on compte tes écoutes, 404 | Pages conformes aux maquettes, sur téléphone et ordinateur | À faire |
| 7 | Amis | Invitations, demandes, liste, profil d'un ami, partage | Deux comptes de test deviennent amis et voient ce qui est partagé, rien de plus | À faire |
| 8 | Son roulette | Profil de jeu, salons, temps réel Supabase, toutes les étapes d'une partie et ses variantes. Rien de Spotify ni de Deezer dans les écrans du jeu (conditions des deux plateformes) : source des extraits et des images à trancher d'abord | Partie complète à plusieurs téléphones ; un redémarrage du serveur ne coupe pas la partie | À faire |
| 9 | Finitions | Compte démo et amis bots, PWA, exports du logo (favicon, icônes), mode hors ligne à décider | Site installable sur téléphone ; compte démo jouable | À faire |

Les mentions légales, la politique de confidentialité et la vérification de la suppression des données relèvent de l'étape 11.

## Points reportés des relectures

| Point | Lot |
|---|---|
| Durée de cache d'un an : ne pas l'appliquer aux fichiers propres à un utilisateur (export de données, etc.) | Quand un tel téléchargement arrive |
| Cookies de connexion protégés (Secure, HttpOnly, SameSite) et en-têtes de sécurité des pages | 3 (fait) |
| Adresse `/images` (lot 2b) réservée aux utilisateurs connectés, comme les pages de stats, et limitée en nombre de demandes par personne : sinon un seul compte pourrait épuiser le quota de l'application Spotify, que Spotify pourrait alors bloquer pour tous (relecture du lot 2b). En-têtes de sécurité : autoriser les images de coverartarchive.org, archive.org, i.scdn.co et dzcdn.net, et la fenêtre isolée Deezer | 3 (fait : 60 demandes par minute et par personne) |
| Limite des 30 secondes d'Heroku : une demande `/images` (60 éléments, jusqu'à 3 recherches Spotify chacun) pourrait la dépasser si Spotify devient très lent. Abandonner la demande au bout d'environ 20 secondes (emplacements gris) (relecture du lot 2b ; 8 s mesurées au premier affichage) | 3 (fait) |
| Images chargées depuis des sites extérieurs (Cover Art Archive, Spotify, Deezer) : le navigateur du visiteur contacte ces sites, qui voient son adresse IP. Décidé le 06/12/2026 pour Deezer, étendu le 07/12/2026 à toutes les sources : le dire dans la politique de confidentialité ; décision définitive en l'écrivant. Écartés pour l'instant : images servies par notre serveur, images affichées après accord | Étape 11 |
| Poids des classements d'un gros historique (7 Mo pour un utilisateur, voir architecture_v2.md, « Résultats des mesures ») : garder seulement le haut des classements dans la base ? | 5 |
| Lecteurs intégrés (Deezer, Spotify, YouTube) : cookies tiers, consentement à demander avant de les charger | 8 et étape 11 |
| Catalogue commun lisible par tous les connectés : les sons inconnus d'un import y entrent, y compris d'éventuels fichiers personnels (MP3 envoyés sur Deezer). Décidé le 06/12/2026 : le dire dans la politique de confidentialité (option A). Écartés : laisser hors du catalogue les sons sans identifiant public, réserver la lecture du catalogue au serveur (relecture du lot 2) | Étape 11 |
| Envois abandonnés (fichier envoyé, import jamais lancé) : ménage régulier de l'espace `exports` (relecture du lot 2) | 3 (fait : toutes les heures, exports de plus de 24 h) |
| Service d'envoi des mails : Brevo branché sur Supabase au lot 3 (09/12/2026, entreprise française, serveurs en Europe). Brevo reçoit les adresses e-mail des inscrits : à citer comme sous-traitant dans la politique de confidentialité | Étape 11 |
| Comptes jamais confirmés : leur adresse reste prise (une nouvelle inscription avec la même adresse n'envoie rien). Les effacer après quelques jours ? (lot 3) | Avant l'étape 12 |
| Lien « politique de confidentialité » de l'inscription et d'Importer : page encore vide (lot 3) | Étape 11 |
| Import qui fait tomber le serveur (mémoire dépassée) : il reprend à chaque redémarrage et bloque les autres. Compter les reprises et le passer en erreur après 3 tentatives (relecture du lot 2) | Avant l'étape 12 |
| Conditions de l'API YouTube : dire dans la politique de confidentialité que le site utilise les services de l'API YouTube, avec un lien vers les règles de confidentialité de Google (lot 4b) | Étape 11 |
| Quota de l'API YouTube : 10 000 unités par jour pour tout le site, environ 1 000 pour un gros historique. Demander une hausse à Google (gratuit, sur dossier) ; en attendant, un import après le quota épuisé ne reconnaît que YouTube Music et les chaînes « Topic » (lot 4b) | Avant l'étape 12 |
| Conditions de l'API YouTube (lues le 11/12/2026, lecture de Claude, pas un avis juridique) : interdit de « créer des données ou indicateurs dérivés » des données de l'API, de les « mélanger avec d'autres données » ou de « déduire la catégorie d'une vidéo » sans autorisation de Google (exigée depuis le 01/06/2026). Le lot 4b le fait : temps d'écoute calculé avec la durée des vidéos, tri musique / pas musique avec la catégorie. Demander cette autorisation à Google ou revoir la méthode (lot 4b) | Avant l'étape 12 |
| Images YouTube pour les artistes et sons trouvés seulement sur YouTube (miniature de la vidéo, photo de la chaîne) : écartées pour l'instant (option C, décidée le 11/12/2026). Règles YouTube : source « YouTube » indiquée à côté de chaque image, miniature jamais recadrée, 30 jours au plus, pas de mélange avec d'autres données. À revoir une fois la question des données dérivées tranchée (lot 4b) | 5 |
| Tuto YouTube : conseiller de ne cocher que l'historique YouTube dans Takeout (l'export entier contient commentaires, abonnements, recherches, et peut dépasser 50 Mo) (lot 4b) | 6 |
| Sons écoutés seulement sur YouTube : MusicBrainz les retrouve moins bien (un clip est souvent plus long que le morceau, la règle de durée le refuse). Sans effet sur les totaux ; à revoir si des pochettes manquent (lot 4b) | 5 |
| Tops sons regroupés par titre nettoyé + artiste principal, pas par l'identifiant interne du son : deux écoutes au même ISRC mais aux titres un peu différents comptent pour deux sons (relecture du lot 2) | 5 |

## Mesures reportées de l'étape 9

| Mesure | Lot |
|---|---|
| Taille du catalogue préchargé | 2 (fait) |
| Taux de sons trouvés sans appel API | 2 (fait) |
| Conditions de l'API Deezer | 2 (fait) |
| Couverture MusicBrainz et Cover Art Archive | 2b (fait le 07/12/2026) |
| Page de test visuelle des photos d'artistes et des pochettes | 2b (fait le 09/12/2026, voir architecture_v2.md) |
| Limite d'appels de l'API Spotify ; appels encore permis à l'application Spotify de Jules (récupération groupée de la V1) ; appel de Deezer depuis le navigateur du visiteur ; dernier recours Deezer des pochettes par titre et artiste | 2b (fait le 09/12/2026) |
| Validation de la détection musique YouTube sur 200 vidéos | 4b (fait le 11/12/2026) |
| Seuil des pages détail précalculées (top 200 ou autre) | 5 |
| Calcul des recommandations « À la même période » | 5 |
| Taille du réservoir du profil de jeu | 8 |
| Source des extraits et des images du son roulette : conditions Deezer (III.3, III.6) et Spotify (III.2, pas de jeu) ; pistes : lecteur YouTube visible, ouverture du son dans l'application de l'hôte, images Cover Art Archive seulement | 8 |

Chaque résultat de mesure est reporté dans `architecture_v2.md`.
