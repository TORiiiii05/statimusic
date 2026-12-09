-- Statimusic V2 – lot 3 : comptes.
-- À coller dans Supabase > SQL Editor > Run (une seule fois).
--
-- Règles d'accès (RLS) :
--   - utilisateurs : chacun lit seulement sa propre ligne ; seul le serveur écrit ;
--   - un visiteur non connecté (clé publique seule) ne lit rien et n'écrit rien.
-- L'e-mail reste dans Supabase Auth (auth.users), sans copie ici.
-- Suppression d'un compte Supabase Auth : sa ligne part avec lui (cascade),
-- comme ses imports et ses résultats (lot 2).

-- ============================================================
-- 1. Utilisateurs
-- ============================================================

create table public.utilisateurs (
    id uuid primary key references auth.users (id) on delete cascade,
    identifiant text not null
        check (identifiant ~ '^[[:alnum:]_.-]{3,20}$'),  -- même règle que app/comptes/regles.py
    fuseau text not null default 'Europe/Paris',
    version_session integer not null default 1,  -- augmente au changement de mot de passe :
                                                 -- les autres appareils sont déconnectés
    recalcul_demande timestamptz,                -- stats à recalculer (fuseau changé, import retiré)
    cree_le timestamptz not null default now()
);
-- Identifiant unique, majuscules ignorées (« Jules » et « jules » sont le même).
create unique index utilisateurs_identifiant on public.utilisateurs (lower(identifiant));
create index utilisateurs_recalcul on public.utilisateurs (recalcul_demande)
    where recalcul_demande is not null;

alter table public.utilisateurs enable row level security;
create policy "utilisateurs : lecture de sa ligne" on public.utilisateurs
    for select to authenticated using ((select auth.uid()) = id);

revoke all on public.utilisateurs from anon, authenticated;
grant select on public.utilisateurs to authenticated;
grant all on public.utilisateurs to service_role;

-- Ligne créée à l'inscription, avec l'identifiant et le fuseau donnés par le formulaire.
-- Une inscription faite sans passer par le site (clé publique appelée directement)
-- et sans identifiant valable échoue : la ligne est obligatoire.
create function public.creer_utilisateur() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
    fuseau_choisi text := coalesce(new.raw_user_meta_data ->> 'fuseau', 'Europe/Paris');
begin
    if not exists (select 1 from pg_catalog.pg_timezone_names where name = fuseau_choisi) then
        raise exception 'fuseau horaire inconnu';
    end if;
    insert into public.utilisateurs (id, identifiant, fuseau)
    values (new.id, new.raw_user_meta_data ->> 'identifiant', fuseau_choisi);
    return new;
end $$;
revoke all on function public.creer_utilisateur() from public, anon, authenticated;

create trigger creer_utilisateur after insert on auth.users
    for each row execute function public.creer_utilisateur();

-- Comptes créés à la main avant ce lot (utilisateur de test du lot 2).
insert into public.utilisateurs (id, identifiant)
select id, 'test_' || substr(replace(id::text, '-', ''), 1, 8) from auth.users
on conflict (id) do nothing;

-- ============================================================
-- 2. Imports : nom du fichier, montré dans Mes imports
-- ============================================================

alter table public.imports add column nom_fichier text
    check (char_length(nom_fichier) <= 200);
