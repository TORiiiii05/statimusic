-- Statimusic V2 – lot 7 : amis, liens d'invitation, partage des stats.
-- À coller dans Supabase > SQL Editor > Run (une seule fois).
--
-- Règles d'accès (RLS) :
--   - amis : chacun lit seulement les amitiés et demandes dont il fait partie ;
--   - invitations : chacun lit seulement son propre lien ;
--   - seul le serveur (clé secrète) écrit ; un visiteur non connecté ne lit rien ;
--   - les tables de stats ne changent pas : un ami n'y lit toujours rien directement.
--     C'est le serveur qui montre les stats d'un ami, après avoir vérifié l'amitié et
--     le partage à chaque page.
-- Suppression d'un compte : ses amitiés et son lien partent avec lui (cascade).

-- ============================================================
-- 1. Amitiés et demandes
-- ============================================================

create table public.amis (
    id uuid primary key default gen_random_uuid(),   -- au hasard : c'est lui qu'on voit dans les adresses
    demandeur uuid not null references public.utilisateurs (id) on delete cascade,
    destinataire uuid not null references public.utilisateurs (id) on delete cascade,
    statut text not null check (statut in ('demande', 'ami')),
    cree_le timestamptz not null default now(),
    amis_depuis timestamptz,             -- vide tant que la demande attend
    check (demandeur <> destinataire),
    check ((statut = 'ami') = (amis_depuis is not null))
);
-- Une seule ligne par paire, dans un sens ou dans l'autre.
create unique index amis_paire on public.amis (least(demandeur, destinataire), greatest(demandeur, destinataire));
create index amis_demandeur on public.amis (demandeur);
create index amis_destinataire on public.amis (destinataire);

alter table public.amis enable row level security;
create policy "amis : lecture de ses amitiés" on public.amis
    for select to authenticated using ((select auth.uid()) in (demandeur, destinataire));

-- ============================================================
-- 2. Lien d'invitation : un par utilisateur
-- ============================================================

create table public.invitations (
    utilisateur_id uuid primary key references public.utilisateurs (id) on delete cascade,
    code text not null unique check (char_length(code) >= 20),
    cree_le timestamptz not null default now()
);

alter table public.invitations enable row level security;
create policy "invitations : lecture de son lien" on public.invitations
    for select to authenticated using ((select auth.uid()) = utilisateur_id);

revoke all on public.amis, public.invitations from anon, authenticated;
grant select on public.amis, public.invitations to authenticated;
grant all on public.amis, public.invitations to service_role;

-- ============================================================
-- 3. Partage des stats avec ses amis : tout ou rien
-- ============================================================
-- Activé au départ (décidé le 15/12/2026), annoncé avant de devenir amis.

alter table public.utilisateurs add column partage_amis boolean not null default true;
