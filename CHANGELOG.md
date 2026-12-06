# Journal des changements

## Lot 2 – Tranche verticale Deezer → stats (en cours)

- Faux export Deezer au vrai format (`tests/donnees/export_deezer_test.xlsx`, 50 lignes inventées) et son script de fabrication, avec les cas piégeux : skips, limite des 30 s, featurings, virgule dans un nom d'artiste, doublon, versions d'un même son, changements d'heure.
- Valeurs attendues calculées à la main (`tests/donnees/deezer_test_attendu.md`), validées par Jules.
- Règles précisées : les skips comptent dans le temps mais pas comme écoutes ; minutes par jour sur tous les jours calendaires ; durées arrondies à l'unité inférieure.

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
