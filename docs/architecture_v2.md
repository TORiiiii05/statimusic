# Statimusic V2 — Architecture technique

*Étape 9 du plan de refonte, terminée le 06/12/2026. Version visuelle du schéma de données : tableau blanc https://claude.ai/artifact/HNFrz5UaGDcyu7SAaaL16W. Ce fichier en est la référence texte : si l'un change, mettre l'autre à jour.*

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

## Où vivent les données (décidé le 06/12/2026)

- **Historique brut** de chaque utilisateur : un fichier .parquet dans le stockage privé de Supabase, lisible seulement par le serveur.
- **Résultats précalculés** : des tables Supabase, lues par les pages.
- **Envoi d'un export** : directement du navigateur vers le stockage privé de Supabase, avec une autorisation d'envoi pour ce seul fichier. Supabase fixe sa durée à 2 heures, sans réglage possible (décidé le 06/12/2026 : accepté pour le lot 2, avec un emplacement impossible à deviner, sans écrasement et avec une taille maximale ; au lot 3, envoi avec la connexion de l'utilisateur, limité à son propre dossier). Le fichier ne passe pas par le serveur, ce qui évite la limite des 30 secondes.

## Précalcul et filtres (décidé le 06/12/2026)

- À l'import : tous les résultats de la vue par défaut (tout l'historique, toutes plateformes).
- Un changement de filtre : calcul à la demande depuis le .parquet, puis résultat gardé dans le cache des filtres.
- Pages détail : courbes et recommandations « À la même période » précalculées pour les éléments les plus écoutés seulement (par exemple le top 200 de chaque catégorie), calculées à la demande pour les autres.
- Règle de rapidité précisée : moins d'1 seconde pour la vue par défaut et pour un filtre déjà utilisé ; quelques secondes au maximum pour un nouveau filtre, avec un indicateur de chargement. Passage possible à des tables de totaux par mois plus tard si les filtres sont trop lents.

## Import (décidé le 06/12/2026)

- En arrière-plan, sur le même serveur que le site.
- Un import à la fois (file d'attente).
- Avancement enregistré dans Supabase : un import coupé par un redémarrage reprend à l'étape où il en était.
- Par morceaux, pour tenir dans 512 Mo : un fichier après l'autre, seulement les colonnes utiles, .parquet écrit au fur et à mesure.
- Export Deezer : dates en UTC (vérifié le 06/12/2026 sur un vrai export : en semaine, le début d'écoute du matin se décale d'une heure entre l'heure d'été et l'heure d'hiver). L'historique garde les dates en UTC ; la conversion dans le fuseau de l'utilisateur se fait au calcul.
- Repli possible : un deuxième serveur Heroku réservé aux imports (environ 1 $ par mois de plus) si le site rame pendant les imports.

## Cache (décidé le 06/12/2026)

- Résultats des filtres : dans une table Supabase (survit aux redémarrages), effacés à chaque nouvel import ou retrait d'import de l'utilisateur, et à la suppression du compte.
- Fichiers du site (CSS, JavaScript, logo, polices) : gardés longtemps par le navigateur, nom changé automatiquement à chaque mise à jour.
- Pochettes et photos : seule leur adresse est stockée, l'image vient de Deezer.
- Appels à l'API Deezer : le catalogue préchargé sert de cache.
- Mode hors ligne : à voir avec la PWA, en fin de développement.

## Schéma de données (décidé le 06/12/2026)

**Identité d'un son** : chaque son regroupé (single, version album, remaster) a un **identifiant interne**. L'ISRC, l'identifiant Deezer, l'identifiant Spotify et l'identifiant de vidéo YouTube sont des identifiants parmi d'autres, rattachés au son. Cette règle remplace celle de la V1 (« l'ISRC identifie un son »).

**1. Comptes et amis** (tables)
- utilisateurs : compte Supabase Auth, identifiant, e-mail, fuseau horaire, filtres choisis, partage avec les amis, formule (prévu pour plus tard), date d'inscription.
- amis : deux utilisateurs, statut (demande ou ami), date.
- invitations : lien d'invitation de chaque utilisateur.

**2. Imports et historique**
- imports (table) : plateforme, période couverte, date, statut, avancement. La période couverte (première et dernière écoute du fichier) sert seulement à l'affichage dans Mes imports, jamais aux calculs.
- historique (fichier .parquet privé, un par utilisateur) : une ligne par écoute avec date et heure, plateforme, son reconnu ou non, titre et artiste d'origine, secondes écoutées, écoute valide, skip, mix, import d'origine.
- Le dédoublonnage ne compare que des écoutes d'une même plateforme (plateforme + date et heure + titre). Des plateformes utilisées en même temps ne se gênent pas.

**3. Catalogue commun** (tables, partagées, rien de personnel)
- sons : identifiant interne, titre nettoyé, artiste principal, durée, date de sortie, adresse de la pochette.
- identifiants des sons : ISRC, Deezer, Spotify, vidéo YouTube ; plusieurs par son.
- artistes : nom, adresse de la photo, nombre d'albums et de sons sortis.
- albums : titre, artiste, date, pochette, nombre de titres.
- liens son ↔ artistes (featurings) et son ↔ album.

**4. Résultats précalculés de la vue par défaut** (tables, par utilisateur)
- résumé : temps total, minutes par jour, nombre d'artistes (ou « bientôt disponible »).
- classements : chaque artiste, son, album et mix avec rang, minutes, écoutes, date de découverte. Sert aux podiums, aux tops complets, au haut des pages détail et à la recherche.
- skips : taux de skip, nombre de lancements.
- évolution : minutes et écoutes par mois et par plateforme (barres années/mois, répartition par plateforme).
- horloge : minutes par heure de la journée.
- course des artistes : cumul mois par mois des premiers artistes.
- récaps : chiffres clés et top 50 de chaque année et de chaque mois.
- pages détail : courbe et recommandations, pour le top 200 de chaque catégorie.
- cache des filtres : utilisateur, filtre, page, résultat.

**5. Jeux** (tables, option D de `jeux_temps_reel_v2.md`)
- profil de jeu : sons de chaque utilisateur qui peuvent sortir en partie. Lu directement dans Supabase par les téléphones, sans passer par Flask : un redémarrage du serveur ne coupe pas une partie.
- salons : code, hôte, jeu, réglages. Supprimé à la fermeture du salon.
- joueurs du salon : ordre d'arrivée, connecté ou non.
- état de la partie : manche en cours, scores, votes, likes. Supprimé à la fin de la partie.

**Compte démo** : mêmes tables, avec un utilisateur spécial et des amis bots.

**Suppression d'un compte (RGPD)** : effacement de son fichier d'historique, de ses lignes dans les familles 1, 2, 4 et 5, et de ses amitiés. Le catalogue commun reste.

## Mesures restantes

Reportées dans les lots de développement, avec le lot où chacune est faite : voir `developpement_v2.md`. Chaque résultat est ajouté ici une fois mesuré.

## Résultats des mesures

Mesuré le 06/12/2026 sur le vrai historique Deezer de Jules (8 Mo, 142 602 lignes, 99 518 écoutes valides, 11 278 sons, 6 ans), importé pour l'utilisateur de test puis effacé. Chiffres seuls, aucun contenu.

### Lot 2 – Taille du catalogue préchargé

- Préchargement de 2 000 artistes (50 sons chacun) : environ 77 000 sons.
- Après l'import de l'historique : 84 464 sons, 14 732 artistes, 43 542 albums. Tables du catalogue : **75 Mo**, soit **environ 900 octets par son**, avec sa part d'artistes, d'albums, d'identifiants et de liens. Le plus lourd : sons (23 Mo), albums (14 Mo), identifiants (12 Mo), liens son ↔ artistes (12 Mo).
- Base entière : 90 Mo sur les 500 Mo gratuits.
- Sons préchargeables : environ 110 000 pour 100 Mo. Proposition : 200 Mo au plus pour le catalogue (environ 220 000 sons), le reste pour les résultats des utilisateurs.
- **Point à surveiller** : les classements d'un gros historique pèsent aussi lourd qu'un petit catalogue. 15 456 lignes pour ce seul utilisateur, 7 Mo, soit environ 450 octets par ligne. 50 utilisateurs comme lui prendraient 350 Mo. À régler au lot 5, avec les tops complets : par exemple, seulement le haut des classements dans la base, le reste dans un fichier du stockage (1 Go gratuit).

### Lot 2 – Taux de sons trouvés sans appel API

- **35 % des sons et 39 % du temps d'écoute** de cet historique étaient déjà dans le catalogue préchargé, reconnus par titre nettoyé + artiste principal. Avec seulement les 100 artistes du classement (4 590 sons), c'était 8 % des sons et 13 % du temps.
- Pour un export Deezer, un son inconnu n'a pas besoin de l'API pour être compté : l'export donne titre, artistes, album et ISRC. L'API ne sert qu'à sa photo ou sa pochette. Les 65 % restants auront donc un emplacement gris tant qu'on ne va pas chercher leur image.
- Pour Spotify et YouTube (lot 4), le taux compte davantage : il faudra un identifiant ou une image pour les sons inconnus. Pistes : un préchargement plus large, et l'appel à l'API seulement pour les sons les plus écoutés de chacun.

### Lot 2 – Mémoire et rapidité (critère de fin du lot)

- Import complet de cet historique : 130 s (lecture 22 s, dédoublonnage 10 s, catalogue 56 s, historique 2 s, précalcul 38 s, nettoyage 2 s).
- **Mémoire maximale : 415 Mo** (149 Mo au départ, site chargé), sous la limite de 512 Mo. Pic au précalcul. Mesuré sous Windows : Heroku (Linux) compte un peu différemment. La marge (environ 100 Mo) est à revérifier sur Heroku à l'étape 12 (mise en ligne), avec un historique plus gros si possible.
- **`/stats` : 0,35 s** en médiane (0,64 s au plus), sous 1 s.

### Lot 2 – Conditions de l'API Deezer (lues le 06/12/2026)

Source : https://developers.deezer.com/termsofuse (« Last updated: 27 October 2026 »). Lecture de Claude, pas un avis juridique.

- **III.4** : pas de base séparée ni de copie locale du contenu Deezer, métadonnées comprises. Le catalogue préchargé (titres, artistes, albums, adresses des images) en est une.
- **III.2** : pas de contenu Deezer associé à des images.
- **III.1 et II.d** : usage personnel et non commercial, sans revenu.
- **III.3 et III.6** : extraits seulement par le widget Deezer ; pas de jeu basé sur les enregistrements.
- **II.i et IX** : Deezer peut retirer l'accès à tout moment.
- Ni durée de conservation ni limite d'appels chiffrée dans ce texte. Limite connue des développeurs (non écrite dans ces conditions) : 50 appels toutes les 5 secondes ; `scripts/precharger_catalogue.py` en fait 6 par seconde au plus et attend si Deezer répond « trop d'appels ».

**Décision de Jules (06/12/2026)** : garder le plan (catalogue préchargé depuis l'API Deezer, adresses des images seulement). Risque accepté : ces conditions l'interdisent en partie, et l'accès peut être retiré. Le site doit continuer à marcher sans l'API (sons reconnus par titre nettoyé + artiste principal, emplacement gris à la place des images). À revoir au lot 4 (autres plateformes) et au lot 8 (extraits pour le son roulette).

Préchargement (lot 2) : les 100 artistes du classement Deezer (le même pour tous les genres), puis leurs artistes similaires, de proche en proche ; pour chacun, ses sons les plus écoutés. Deux appels par artiste au plus. Ce top ne donne pas l'ISRC : les sons préchargés sont reconnus par leur clé (titre nettoyé + artiste principal) et par leur identifiant Deezer.
