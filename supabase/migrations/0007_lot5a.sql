-- Statimusic V2 – lot 5a : graphiques, skips et récaps de la vue par défaut.
-- À coller dans Supabase > SQL Editor > Run (une seule fois).
--
-- Une ligne par bloc de résultats d'un utilisateur (évolution, horloge, course, skips,
-- récap d'une année ou d'un mois…), son contenu en JSON. Rangée par l'import, lue par
-- les pages de stats. Servira aussi au cache des filtres (lot 5b).
--
-- Règles d'accès (RLS) : un utilisateur connecté lit seulement ses propres lignes ;
-- seul le serveur (clé secrète) écrit ; un visiteur non connecté ne lit rien.
-- Suppression d'un utilisateur : ses résultats partent avec lui (cascade).

create table public.resultats (
    utilisateur_id uuid not null references auth.users (id) on delete cascade,
    bloc text not null,                  -- « evolution », « recap:2025 », « recap:2025-03 »…
    contenu jsonb not null,
    calcule_le timestamptz not null default now(),
    primary key (utilisateur_id, bloc)
);

alter table public.resultats enable row level security;

create policy "resultats : lecture de ses résultats" on public.resultats
    for select to authenticated using ((select auth.uid()) = utilisateur_id);

revoke all on public.resultats from anon, authenticated;
grant select on public.resultats to authenticated;
grant all on public.resultats to service_role;

-- Les comptes déjà importés n'ont pas encore ces blocs : on demande leur recalcul,
-- fait en arrière-plan par le site (comme après un changement de fuseau).
update public.utilisateurs set recalcul_demande = now();
