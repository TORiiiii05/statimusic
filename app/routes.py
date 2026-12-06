"""Pages du site."""

from flask import Blueprint, render_template

pages = Blueprint("pages", __name__)

# Palette des graphiques (design_v2.md), affichée sur la page provisoire.
PALETTE = [f"--g{i}" for i in range(1, 13)]


@pages.route("/")
def accueil():
    return render_template("provisoire.html", palette=PALETTE)
