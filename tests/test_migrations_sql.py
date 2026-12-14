"""Vérifications du SQL sans base : aucune table sans RLS, aucune écriture pour le navigateur."""

import re
from pathlib import Path

import pytest

MIGRATIONS = sorted((Path(__file__).parent.parent / "supabase" / "migrations").glob("*.sql"))


def sans_commentaires(sql):
    return re.sub(r"--[^\n]*", "", sql)


@pytest.fixture(params=MIGRATIONS, ids=lambda p: p.name)
def sql(request):
    return sans_commentaires(request.param.read_text(encoding="utf-8")).lower()


def test_il_y_a_des_migrations():
    assert MIGRATIONS
    assert re.findall(r"create table", tout_le_sql())


def test_fonctions_de_la_base_jamais_ouvertes_au_navigateur():
    sql = tout_le_sql()
    for fonction in re.findall(r"create (?:or replace )?function ([\w.]+)", sql):
        # Avec ou sans paramètres : « f() » ou « f(uuid, text, integer) ».
        assert re.search(rf"revoke all on function {re.escape(fonction)}\([\w ,]*\) from public, anon, authenticated",
                         sql), fonction


def test_chaque_table_a_la_rls(sql):
    # Une migration peut ne créer aucune table (0004 modifie seulement une colonne).
    for table in re.findall(r"create table (?:if not exists )?([\w.]+)", sql):
        assert f"alter table {table} enable row level security" in sql, f"{table} sans RLS"


def test_chaque_table_a_au_moins_une_regle(sql):
    for table in re.findall(r"create table (?:if not exists )?([\w.]+)", sql):
        assert re.search(rf"create policy [^;]* on {re.escape(table)}\b", sql), f"{table} sans règle"


def test_le_navigateur_ne_fait_que_lire(sql):
    regles = re.findall(r"create policy [^;]*;", sql)
    for regle in regles:
        assert re.search(r"\bfor select\b", regle), regle
    assert not re.search(r"\bto (anon|public)\b", sql)
    assert not re.search(r"grant (?:all|insert|update|delete)[^;]* to [^;]*\b(anon|authenticated)\b", sql)


def tout_le_sql():
    return "\n".join(sans_commentaires(p.read_text(encoding="utf-8")).lower() for p in MIGRATIONS)


def test_aucune_image_deezer_dans_le_catalogue():
    """Lot 2b : photos jamais stockées, plus d'identifiant d'album Deezer (conditions Deezer III.4)."""
    sql = tout_le_sql()
    assert re.search(r"alter table public\.artistes[^;]*drop column photo_url", sql)
    assert re.search(r"alter table public\.albums[^;]*drop column deezer_id", sql)


def test_file_et_cache_reserves_au_serveur():
    sql = tout_le_sql()
    for table in ("public.file_catalogue", "public.cache_spotify"):
        assert not re.search(rf"grant [^;]*{re.escape(table)}[^;]* to [^;]*authenticated", sql)
        assert re.search(rf"create policy [^;]* on {re.escape(table)}\s[^;]*using \(false\)", sql)


def test_espaces_de_stockage_prives(sql):
    espaces = re.search(r"insert into storage\.buckets[^;]*;", sql)
    if espaces:
        assert ", true" not in espaces.group(0)
