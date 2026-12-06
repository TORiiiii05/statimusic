# Statimusic V2

Statimusic transforme ton historique d'écoute (Deezer, Spotify, YouTube, YouTube Music) en statistiques et en jeux entre amis.

Le code de la V1 est conservé dans la branche `archive-v1`. Les décisions de la V2 sont dans `docs/`, les règles de travail dans `CLAUDE.md`.

## Lancer le site en local (Windows, PowerShell)

```powershell
# Une seule fois : environnement Python hors OneDrive
python -m venv C:\Users\Utilisateur\venvs\statimusic_v2

# À chaque session
C:\Users\Utilisateur\venvs\statimusic_v2\Scripts\Activate.ps1
pip install -r requirements-dev.txt

# Une seule fois : copier .env.example en .env et le remplir
Copy-Item .env.example .env

python scripts\verifier_supabase.py   # vérifie la connexion à Supabase
flask --app wsgi run --debug          # site sur http://127.0.0.1:5000
pytest                                # tests
```

## Pile

Python 3.12, Flask, Jinja, HTML/CSS. Supabase (base, comptes, stockage, temps réel). Hébergement prévu sur Heroku (gunicorn). Tests avec pytest, lancés par GitHub Actions.

Polices Anton et Archivo sous licence SIL Open Font License 1.1 (`app/static/fonts/`).
