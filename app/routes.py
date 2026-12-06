"""Pages du site."""

import time

from flask import Blueprint, current_app, render_template

from app.stats import lecture

pages = Blueprint("pages", __name__)

# Palette des graphiques (design_v2.md), affichée sur la page provisoire.
PALETTE = [f"--g{i}" for i in range(1, 13)]


@pages.route("/")
def accueil():
    return render_template("provisoire.html", palette=PALETTE)


def source_stats() -> lecture.SourceStats:
    """Supabase sur le site ; les tests posent une source simulée dans app.extensions."""
    source = current_app.extensions.get("source_stats")
    if source is None:
        from app.supabase_client import client_serveur

        source = lecture.SourceSupabase(client_serveur())
    return source


@pages.route("/stats")
def stats():
    # Jusqu'au lot 3 (comptes), la page montre l'utilisateur de test de .env.
    debut = time.perf_counter()
    page = lecture.lire(source_stats(), current_app.config.get("UTILISATEUR_TEST_ID"))
    duree = time.perf_counter() - debut
    return render_template("stats.html", page=page,
                           duree_lecture=duree if current_app.config.get("OUTILS_DEV") else None)
