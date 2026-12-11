# CLAUDE.md — Statimusic V2

Ce fichier est lu au début de chaque session. Il donne le contexte du projet, les règles à respecter et la façon de travailler avec Jules.

## Le projet

Statimusic transforme l'historique d'écoute (Deezer, Spotify, YouTube, YouTube Music) en statistiques et en jeux entre amis (son roulette). La V2 repart de zéro. Site en français, tutoiement, mobile first, installable en PWA.

Les décisions sont dans `docs/`. C'est la seule référence : ne rien inventer qui les contredise. Si une information manque ou si deux documents se contredisent, demander à Jules.

| Fichier | Quand le lire |
|---|---|
| `docs/developpement_v2.md` | Toujours : liste des lots, lot en cours, critères de fin |
| `docs/architecture_v2.md` | Hébergement, schéma de données, import, précalcul, cache |
| `docs/design_v2.md` | Toute interface : couleurs, typos, espacements, composants, variables CSS. Seule source pour le style |
| `docs/wireframes_v2.md` | Structure et textes de chaque page |
| `docs/arborescence_v2.md` | Liste des pages et navigation |
| `docs/cadrage_v2.md` | Périmètre, plateformes, règles de calcul |
| `docs/jeux_temps_reel_v2.md` | Jeux et temps réel (option D, sans serveur de jeu) |
| `docs/plateforme_marque_v2.md` | Ton des textes |

Lire seulement les documents utiles au lot en cours. Si `docs/wireframes_v2.md` et `docs/design_v2.md` se contredisent, `design_v2.md` gagne : il est plus récent (section « Maquettes »).

## Pile technique

- Python, Flask, Jinja, HTML/CSS, JavaScript léger. Pas de React ni de framework front.
- pandas et pyarrow pour l'historique (.parquet).
- Supabase : base PostgreSQL, Supabase Auth, stockage de fichiers, temps réel. Projet neuf pour la V2, région européenne.
- Hébergement : Heroku Basic avec gunicorn. Développement d'abord en local.
- Tests : pytest, lancés par GitHub Actions.
- Poste de Jules : Windows, PowerShell, VS Code. Donner les commandes pour PowerShell.

## Contraintes d'hébergement (dans tout le code)

- 512 Mo de mémoire : import par morceaux, seulement les colonnes utiles, .parquet écrit au fur et à mesure.
- Une requête répond en 30 secondes au plus : tout ce qui est long tourne en arrière-plan.
- Le serveur redémarre au moins une fois par jour et ses fichiers sont alors effacés : tout ce qui doit durer va dans Supabase. Un import coupé reprend à l'étape où il en était.
- Rapidité : moins d'1 seconde pour la vue par défaut et pour un filtre déjà utilisé ; quelques secondes au plus pour un nouveau filtre, avec un indicateur de chargement.

## Règles de données (ne pas y déroger)

- Chaque son a un identifiant interne. L'ISRC et les identifiants Deezer, Spotify et YouTube sont rattachés au son ; aucun n'est la clé.
- Le champ artiste peut contenir plusieurs artistes : toujours les séparer avant de compter ou de filtrer.
- Les durées d'écoute sont stockées en secondes.
- Le dédoublonnage ne compare que des écoutes d'une même plateforme (plateforme + date et heure + titre ; pour YouTube et YouTube Music, l'identifiant de la vidéo remplace le titre, décidé le 11/12/2026).
- La période couverte d'un import sert seulement à l'affichage, jamais aux calculs.
- Les indicateurs ont été audités en V1 (branche `archive-v1`) : reprendre leur logique et les tester contre des valeurs attendues.

## Sécurité et données personnelles

Jules n'est pas développeur et n'a pas de formation en sécurité. Signale de toi-même tout point de sécurité ou légal (RGPD, cookies, mentions légales), expliqué simplement, sans attendre qu'il pose la question.

- Ne jamais lire, afficher ni modifier `.env`. Les noms des variables attendues vont dans `.env.example`, sans valeurs ; Jules remplit `.env` lui-même.
- Ne jamais commiter `.env`, `*.xlsx`, `data.json`, `venv/` ni un vrai fichier d'historique. Vérifier `.gitignore` avant chaque commit.
- Règles d'accès Supabase (RLS) activées sur chaque table dès sa création, avec leurs règles dans le même changement. Aucune table sans RLS.
- La clé secrète (service) de Supabase reste sur le serveur. Le navigateur n'a que la clé publique.
- Stockage des historiques privé. Envoi depuis le navigateur avec une autorisation pour ce seul fichier, rangé dans le dossier du compte connecté (Supabase la fixe à 2 heures, décidé le 09/12/2026).
- Aucune donnée personnelle dans les adresses (URL) ni dans les journaux (logs).
- Suppression d'un compte : effacer tout ce que liste `docs/architecture_v2.md`.
- Les tests automatiques n'utilisent ni vraies données personnelles ni la base de production.

## Git

- `main` = la V2. La V1 est dans `archive-v1`, qui sert d'archive et de référence : ne jamais la modifier.
- Rien n'est en ligne avant l'étape 12 : ne rien déployer.
- Une branche par lot : `lot-01-fondations`, `lot-02-import-deezer`…
- Commit après chaque étape qui marche, **seulement après l'accord explicite de Jules**. Mettre à jour `CHANGELOG.md` avant chaque commit.
- Fusion dans `main` par une demande de fusion (pull request) sur GitHub, une fois les tests passés et la relecture faite.
- Messages de commit courts, en français.

## Tests

- Pendant un lot : lancer seulement les tests du module modifié. Ne pas relancer toute la suite après chaque changement.
- La suite complète tourne sur GitHub à chaque demande de fusion.
- Chaque calcul a un test avec une valeur attendue.

## Textes du site

- Les textes validés sont dans `docs/wireframes_v2.md` : les reprendre tels quels.
- Messages d'erreur et textes d'attente : tu peux les rédiger dans le ton de `docs/plateforme_marque_v2.md` (tutoiement, léger, drôle sans être gênant), puis les montrer à Jules.
- Pas de point centré (·) comme séparateur : un tiret si besoin.

## Travailler avec Jules

Jules ne lit pas le code. Son rôle : valider les plans, tester, faire des retours. Pas d'exercices sur ce projet.

Déroulé de chaque lot :
1. Lire ce fichier et la fiche du lot dans `docs/developpement_v2.md`.
2. Proposer un plan en français simple : ce qui sera fait, ce que Jules devra faire lui-même (créer un projet, coller une clé dans `.env`…), le critère de fin. Poser les questions avant de coder.
3. Coder après validation. Expliquer chaque notion nouvelle en une ou deux phrases, pas chaque ligne.
4. Finir par une liste « Comment tester » : commandes à lancer, pages à ouvrir, quoi cliquer, résultat attendu.
5. Après validation de Jules : `CHANGELOG.md`, commit, push, demande de fusion. Mettre à jour le statut du lot dans `docs/developpement_v2.md` et rappeler à Jules de reporter le changement dans le projet claude.ai.

Si une décision des documents semble mauvaise ou impossible à tenir, le dire franchement avec 2 ou 3 options, leurs pour et contre, et ton avis. Ne pas trancher à sa place.

## Guider Jules dans Claude Code

Jules découvre Claude Code dans VS Code : il n'a jamais utilisé les commandes comme `/clear` ni le mode plan. Rappelle-lui la bonne manipulation au moment où elle sert, en une ou deux lignes, en te basant sur l'interface actuelle de l'extension (vérifie-la plutôt que de deviner) :
- passer en mode plan avant un lot, et en sortir pour coder ;
- `/clear` entre deux lots ou deux tâches sans lien, pour repartir d'une conversation vide ;
- accepter ou refuser une modification de fichier proposée ;
- interrompre (Échap) et revenir en arrière sur des changements ;
- ouvrir une session neuve pour la relecture avant fusion ;
- proposer `/compact` ou `/clear` quand la conversation devient longue.

Pas de cours : un rappel court au bon moment. Arrêter un rappel quand Jules dit qu'il l'a compris.

## Relecture avant fusion

Avant chaque fusion dans `main`, une session neuve, qui n'a pas écrit le code, relit les changements de la branche : sécurité (RLS, clés, données personnelles), règles de données, tests. Elle donne ses remarques à Jules en français simple.
