"""Réglages de gunicorn (serveur Heroku), lus automatiquement au démarrage.

Un seul processus pour tenir dans 512 Mo, et 4 fils pour servir plusieurs pages
à la fois. L'import tourne dans un fil à part de ce même processus.
"""

workers = 1
threads = 4


def post_worker_init(worker):
    from app.imports import ouvrier

    ouvrier.demarrer()
