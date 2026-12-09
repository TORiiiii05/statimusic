-- Statimusic V2 – lot 2 : imports, catalogue commun, résultats de la vue par défaut.
-- À coller dans Supabase > SQL Editor > Run (une seule fois).
--
-- Règles d'accès (RLS) :
--   - chaque table a la RLS activée, avec ses règles dans ce même fichier ;
--   - un utilisateur connecté lit seulement ses propres lignes ;
--   - le catalogue commun (rien de personnel) se lit par les utilisateurs connectés ;
--   - le navigateur n'écrit jamais : seul le serveur (clé secrète) écrit ;
--   - un visiteur non connecté (clé publique seule) ne lit rien et n'écrit rien.
-- Suppression d'un utilisateur : ses imports et résultats partent avec lui (cascade).

-- ============================================================
-- 1. Imports
-- ============================================================

create table public.imports (
    id uuid primary key default gen_random_uuid(),
    utilisateur_id uuid not null references auth.users (id) on delete cascade,
    plateforme text not null check (plateforme in ('deezer', 'spotify', 'youtube', 'youtube_music')),
    statut text not null default 'en_attente'
        check (statut in ('en_attente', 'en_cours', 'termine', 'erreur')),
    etape text,                          -- étape en cours, pour reprendre après un redémarrage
    avancement jsonb not null default '{}'::jsonb,  -- morceaux terminés, compteurs
    chemin_export text,                  -- fichier envoyé dans l'espace « exports »
    premiere_ecoute timestamptz,         -- période couverte : affichage seulement
    derniere_ecoute timestamptz,
    erreur text,                         -- message sans donnée personnelle
    cree_le timestamptz not null default now(),
    maj_le timestamptz not null default now()
);
create index imports_utilisateur on public.imports (utilisateur_id);
create index imports_statut on public.imports (statut) where statut in ('en_attente', 'en_cours');

alter table public.imports enable row level security;
create policy "imports : lecture de ses imports" on public.imports
    for select to authenticated using ((select auth.uid()) = utilisateur_id);

-- ============================================================
-- 2. Catalogue commun (partagé, rien de personnel)
-- ============================================================

create table public.artistes (
    id bigint generated always as identity primary key,
    cle text not null unique,            -- nom normalisé (minuscules, sans accents)
    nom text not null,
    deezer_id bigint unique,
    photo_url text,                      -- adresse seulement, jamais l'image
    nb_albums integer,
    nb_sons integer,
    cree_le timestamptz not null default now()
);

create table public.albums (
    id bigint generated always as identity primary key,
    cle text not null unique,            -- titre normalisé | artiste principal normalisé
    titre text not null,
    artiste_id bigint references public.artistes (id) on delete set null,
    deezer_id bigint unique,
    date_sortie date,
    pochette_url text,
    nb_titres integer,
    cree_le timestamptz not null default now()
);

create table public.sons (
    id bigint generated always as identity primary key,
    cle text not null unique,            -- titre nettoyé normalisé | artiste principal normalisé
    titre text not null,                 -- titre nettoyé
    artiste_principal text not null,
    duree_s integer,
    date_sortie date,
    pochette_url text,
    cree_le timestamptz not null default now()
);

-- ISRC, Deezer, Spotify, YouTube : plusieurs identifiants par son, aucun n'est la clé.
create table public.sons_identifiants (
    type text not null check (type in ('isrc', 'deezer', 'spotify', 'youtube')),
    valeur text not null,
    son_id bigint not null references public.sons (id) on delete cascade,
    primary key (type, valeur)
);
create index sons_identifiants_son on public.sons_identifiants (son_id);

create table public.sons_artistes (
    son_id bigint not null references public.sons (id) on delete cascade,
    artiste_id bigint not null references public.artistes (id) on delete cascade,
    position smallint not null default 1,  -- 1 = artiste principal
    primary key (son_id, artiste_id)
);
create index sons_artistes_artiste on public.sons_artistes (artiste_id);

create table public.sons_albums (
    son_id bigint not null references public.sons (id) on delete cascade,
    album_id bigint not null references public.albums (id) on delete cascade,
    primary key (son_id, album_id)
);
create index sons_albums_album on public.sons_albums (album_id);

alter table public.artistes enable row level security;
alter table public.albums enable row level security;
alter table public.sons enable row level security;
alter table public.sons_identifiants enable row level security;
alter table public.sons_artistes enable row level security;
alter table public.sons_albums enable row level security;

create policy "artistes : lecture par les connectés" on public.artistes
    for select to authenticated using (true);
create policy "albums : lecture par les connectés" on public.albums
    for select to authenticated using (true);
create policy "sons : lecture par les connectés" on public.sons
    for select to authenticated using (true);
create policy "sons_identifiants : lecture par les connectés" on public.sons_identifiants
    for select to authenticated using (true);
create policy "sons_artistes : lecture par les connectés" on public.sons_artistes
    for select to authenticated using (true);
create policy "sons_albums : lecture par les connectés" on public.sons_albums
    for select to authenticated using (true);

-- ============================================================
-- 3. Résultats précalculés de la vue par défaut (par utilisateur)
-- ============================================================

create table public.resumes (
    utilisateur_id uuid primary key references auth.users (id) on delete cascade,
    secondes bigint not null,            -- temps total, skips compris
    jours integer not null,
    secondes_par_jour double precision not null,
    nb_artistes integer not null,
    nb_sons integer not null,
    nb_ecoutes integer not null,         -- écoutes valides
    calcule_le timestamptz not null default now()
);

create table public.classements (
    utilisateur_id uuid not null references auth.users (id) on delete cascade,
    categorie text not null check (categorie in ('artiste', 'son', 'album', 'mix')),
    rang integer not null,
    cle text not null,
    nom text not null,
    artistes text[] not null default '{}',
    element_id bigint,                   -- identifiant dans le catalogue, si rattaché
    secondes bigint not null,
    ecoutes integer not null,
    decouverte timestamptz,
    primary key (utilisateur_id, categorie, rang)
);
create index classements_cle on public.classements (utilisateur_id, categorie, cle);

alter table public.resumes enable row level security;
alter table public.classements enable row level security;

create policy "resumes : lecture de son résumé" on public.resumes
    for select to authenticated using ((select auth.uid()) = utilisateur_id);
create policy "classements : lecture de ses classements" on public.classements
    for select to authenticated using ((select auth.uid()) = utilisateur_id);

-- ============================================================
-- 4. Droits : en plus de la RLS, personne d'autre que le serveur n'écrit
-- ============================================================

revoke all on public.imports, public.artistes, public.albums, public.sons,
    public.sons_identifiants, public.sons_artistes, public.sons_albums,
    public.resumes, public.classements
    from anon, authenticated;

grant select on public.imports, public.artistes, public.albums, public.sons,
    public.sons_identifiants, public.sons_artistes, public.sons_albums,
    public.resumes, public.classements
    to authenticated;

grant all on public.imports, public.artistes, public.albums, public.sons,
    public.sons_identifiants, public.sons_artistes, public.sons_albums,
    public.resumes, public.classements
    to service_role;
grant usage, select on all sequences in schema public to service_role;

-- ============================================================
-- 5. Espaces de stockage privés
-- ============================================================
-- Aucune règle sur storage.objects pour ces deux espaces : ni le navigateur ni
-- un visiteur ne peut y lire, lister ou écrire. Le navigateur envoie un export
-- seulement avec une autorisation d'envoi pour un seul fichier, donnée par le serveur.

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values
    ('exports', 'exports', false, 52428800,   -- 50 Mo, maximum de l'offre gratuite
     array['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet']),
    ('historiques', 'historiques', false, 52428800, null);
