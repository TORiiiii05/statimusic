-- Statimusic V2 – lot 2b : catalogue sans données Deezer, file d'attente, cache Spotify.
-- À coller dans Supabase > SQL Editor > Run (une seule fois), APRÈS avoir vidé le
-- catalogue avec scripts\effacer_donnees_test.py (il ne contient que des données
-- venues de Deezer et des traces de tes imports).
--
-- Sources du catalogue (architecture_v2.md) :
--   - infos des sons : MusicBrainz (CC0) ; pochettes : Cover Art Archive (adresse seulement) ;
--   - photos d'artistes : jamais stockées dans le catalogue ;
--   - Spotify : adresses gardées 30 jours au plus, dans le cache Spotify, hors catalogue ;
--   - Deezer : rien de stocké, sauf l'identifiant Deezer d'un artiste donné par MusicBrainz.
--
-- Règles d'accès (RLS) : les deux nouvelles tables sont réservées au serveur.
-- Leur seule règle ne laisse rien lire au navigateur (using false).

-- ============================================================
-- 1. Catalogue : identifiants MusicBrainz et Spotify, plus d'images Deezer
-- ============================================================

alter table public.artistes
    drop column photo_url,               -- la photo n'est jamais stockée dans le catalogue
    drop column nb_albums,               -- reporté en V3
    drop column nb_sons,
    add column musicbrainz_id uuid unique,
    add column spotify_id text unique,
    add column cherche_le timestamptz;   -- identifiants cherchés (MusicBrainz, Spotify) ; vide = pas encore
comment on column public.artistes.deezer_id is
    'Identifiant Deezer donné par MusicBrainz, pour demander la photo à l''affichage';

alter table public.albums
    drop column deezer_id,
    add column musicbrainz_id uuid unique;   -- sortie (release) MusicBrainz
comment on column public.albums.pochette_url is 'Adresse Cover Art Archive, jamais l''image';

alter table public.sons
    add column cherche_le timestamptz;   -- recherche MusicBrainz faite ; vide = pas encore
comment on column public.sons.pochette_url is 'Adresse Cover Art Archive, jamais l''image';

alter table public.sons_identifiants drop constraint sons_identifiants_type_check;
alter table public.sons_identifiants add constraint sons_identifiants_type_check
    check (type in ('isrc', 'musicbrainz', 'deezer', 'spotify', 'youtube'));

-- ============================================================
-- 2. File d'attente des sons à chercher dans MusicBrainz (serveur seulement)
-- ============================================================
-- Remplie après chaque import, traitée en arrière-plan, sons les plus écoutés
-- d'abord ; reprend après un redémarrage. Rien de personnel : ni utilisateur, ni date.

create table public.file_catalogue (
    son_id bigint primary key references public.sons (id) on delete cascade,
    priorite bigint not null default 0,          -- secondes d'écoute dans l'import qui l'a le plus écouté
    duree_reference_s integer,                   -- durée d'écoute qui revient le plus souvent
    ecoute_max_s integer,                        -- écoute la plus longue (règle de la longue traîne)
    nb_ecoutes integer not null default 0,       -- écoutes qui ont servi à ces deux durées
    statut text not null default 'en_attente'
        check (statut in ('en_attente', 'trouve', 'introuvable', 'erreur')),
    tentatives smallint not null default 0,
    cherche_le timestamptz,
    cree_le timestamptz not null default now()
);
create index file_catalogue_a_traiter on public.file_catalogue (priorite desc)
    where statut = 'en_attente';

alter table public.file_catalogue enable row level security;
create policy "file_catalogue : serveur seulement" on public.file_catalogue
    for select to authenticated using (false);

-- ============================================================
-- 3. Cache Spotify (serveur seulement), effacé après 30 jours au plus
-- ============================================================
-- Conditions Spotify : cache temporaire pour les performances seulement.
-- image_url vide = Spotify n'a rien trouvé (évite de redemander à chaque affichage).

create table public.cache_spotify (
    type text not null check (type in ('son', 'album', 'artiste')),
    element_id bigint not null,                  -- identifiant dans le catalogue
    image_url text,
    cree_le timestamptz not null default now(),
    primary key (type, element_id)
);
create index cache_spotify_date on public.cache_spotify (cree_le);

alter table public.cache_spotify enable row level security;
create policy "cache_spotify : serveur seulement" on public.cache_spotify
    for select to authenticated using (false);

-- ============================================================
-- 4. Droits : seul le serveur lit et écrit ces deux tables
-- ============================================================

revoke all on public.file_catalogue, public.cache_spotify from anon, authenticated;
grant all on public.file_catalogue, public.cache_spotify to service_role;
