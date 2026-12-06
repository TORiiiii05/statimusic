# Journal des changements

## Lot 1 – Fondations (en cours)

- Ancien code de la V1 retiré de `main` (conservé dans la branche `archive-v1`).
- Structure Flask (`app/`), configuration par variables d'environnement, `.env.example`, `.gitignore`.
- Connexion au projet Supabase V2 et script de vérification `scripts/verifier_supabase.py`.
- Variables CSS de `design_v2.md`, polices Anton et Archivo hébergées sur le site, gabarit de base avec header et logo, page provisoire.
- Logo du header : « tour et retour » au survol, toujours joué jusqu'au bout, relancé si la souris est encore dessus ; même couleur au repos et pendant l'animation.
- Adresse des fichiers CSS qui change à chaque modification (cache navigateur d'un an).
- pytest et premiers tests ; GitHub Actions lance les tests à chaque demande de fusion.
- `README.md`, `Procfile` et `.python-version` préparés pour Heroku (rien n'est déployé).
