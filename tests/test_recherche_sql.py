"""Recherche du header : la fonction de la base (rechercher_classements) et sa copie Python
(app/stats/suggestions.py) donnent les mêmes résultats (relecture du lot 5c, fait au lot 5d).

La fonction est lue telle quelle dans la migration et exécutée dans un vrai PostgreSQL :
celui de GitHub Actions (service « postgres » de .github/workflows/tests.yml), jamais la base
du site. Sans la variable POSTGRES_TEST_URL (poste de Jules), ces tests sont sautés.
"""

import os
import re
import uuid
from pathlib import Path
from urllib.parse import urlparse

import pytest

from app.stats import suggestions
from test_recherche import ligne

URL = os.environ.get("POSTGRES_TEST_URL")
pytestmark = pytest.mark.skipif(not URL, reason="pas de PostgreSQL de test (POSTGRES_TEST_URL)")

MIGRATION = Path(__file__).resolve().parents[1] / "supabase" / "migrations" / "0010_lot5c_recherche.sql"

# Seulement les colonnes lues par la fonction (la vraie table : migrations 0001 et 0010).
TABLE = """
create table public.classements (
    utilisateur_id uuid not null,
    categorie text not null,
    rang integer not null,
    nom text not null,
    artistes text[] not null default '{}',
    element_id bigint,
    secondes bigint not null,
    nom_recherche text not null default '',
    artistes_recherche text not null default '',
    youtube_seul boolean not null default false
)
"""

YOUTUBE = [
    dict(ligne("artiste", "Vald parle de son album", 1521), youtube_seul=True),
    dict(ligne("son", "VALD EXPLOSE TOUS LES RECORDS", 900, ["JOSS"]), youtube_seul=True),
    ligne("son", "Désaccordé", 50_000, ["Vald"]),
    ligne("son", "Rappel", 40_000, ["Vald", "Damso"], rang=2),
    ligne("artiste", "Vald", 1_800_155),
]

# (lignes d'un compte, texte tapé) : mêmes cas que tests/test_recherche.py.
CAS = [
    ([ligne("artiste", "Beyoncé", 100), ligne("son", "Ça va pas", 50, ["Zed"])], "BEYONCÉ"),
    ([ligne("artiste", "Beyoncé", 100), ligne("son", "Ça va pas", 50, ["Zed"])], "ca va"),
    ([ligne("son", "Sous la lune", 10, ["A"]), ligne("son", "Fortune", 99, ["B"], rang=2),
      ligne("artiste", "Lune Rousse", 5)], "lune"),
    ([ligne("son", "Sous la lune", 10, ["A"]), ligne("son", "Fortune", 99, ["B"], rang=2)], "une"),
    ([ligne("son", "Feu de camp", 1360, ["Kalo", "Mira Sol"]), ligne("son", "La mira", 10, ["Zed"], rang=2),
      ligne("artiste", "Mira Sol", 2250), ligne("album", "Mirage", 5, ["Ciel"])], "mira"),
    ([ligne("son", "Feu de camp", 1360, ["Kalo", "Mira Sol"]),
      ligne("album", "Braises", 2140, ["Kalo", "Mira Sol"])], "mira sol"),
    ([ligne("son", f"Néon {i}", i, ["A"], rang=i) for i in range(12)], "neon"),
    ([ligne("mix", "Néon mix", 999), dict(ligne("son", "Néon perdu", 999, ["A"]), element_id=None)], "neon"),
    ([ligne("artiste", "Égalité", 100, rang=2), ligne("son", "Égalité", 100, ["A"]),
      ligne("album", "Égalité", 100, ["A"])], "egalite"),   # même temps : catégorie, puis rang
    (YOUTUBE, "vald"),
    ([dict(l, youtube_seul=True) for l in YOUTUBE], "vald"),   # compte qui n'a importé que YouTube
]


def fonction_de_la_migration() -> str:
    texte = MIGRATION.read_text(encoding="utf-8")
    trouve = re.search(r"create or replace function public\.rechercher_classements.*?\$\$;", texte, re.S)
    assert trouve, "fonction rechercher_classements introuvable dans la migration"
    return trouve.group(0)


@pytest.fixture(scope="module")
def connexion():
    psycopg = pytest.importorskip("psycopg")
    # Garde-fou : seulement une base sur la machine qui lance les tests, jamais celle du site.
    assert urlparse(URL).hostname in ("localhost", "127.0.0.1"), "POSTGRES_TEST_URL doit être locale"
    with psycopg.connect(URL, autocommit=True) as conn:
        conn.execute("drop table if exists public.classements cascade")
        conn.execute(TABLE)
        conn.execute(fonction_de_la_migration())
        yield conn
        conn.execute("drop function if exists public.rechercher_classements(uuid, text, integer)")
        conn.execute("drop table if exists public.classements")


def dans_la_base(conn, lignes, q, nombre):
    compte = uuid.uuid4()
    with conn.cursor() as cur:
        for l in lignes:
            cur.execute(
                "insert into public.classements (utilisateur_id, categorie, rang, nom, artistes, element_id, secondes,"
                " nom_recherche, artistes_recherche, youtube_seul) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (compte, l["categorie"], l["rang"], l["nom"], l["artistes"], l["element_id"], l["secondes"],
                 l["nom_recherche"], l["artistes_recherche"], l.get("youtube_seul", False)))
        # Un autre compte, qui aurait tout trouvé : jamais dans les résultats.
        cur.execute("insert into public.classements (utilisateur_id, categorie, rang, nom, element_id, secondes,"
                    " nom_recherche) values (%s, 'artiste', 1, 'Intrus', 1, 999999, %s)",
                    (uuid.uuid4(), q))
        cur.execute("select categorie, nom, pertinence from public.rechercher_classements(%s, %s, %s)",
                    (compte, q, nombre))
        return [tuple(r) for r in cur.fetchall()]


@pytest.mark.parametrize("lignes, texte", CAS)
def test_meme_resultat_dans_la_base_et_en_python(connexion, lignes, texte):
    q = suggestions.texte_cherche(texte)
    python = [(l["categorie"], l["nom"], l["pertinence"]) for l in suggestions.filtrer(lignes, q)]
    assert dans_la_base(connexion, lignes, q, suggestions.NOMBRE) == python


def test_texte_trop_court_rien_dans_la_base(connexion):
    assert dans_la_base(connexion, [ligne("artiste", "Kalo", 10)], "k", 8) == []
