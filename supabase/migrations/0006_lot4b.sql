-- Statimusic V2 – lot 4b : import YouTube et YouTube Music (Google Takeout).
-- À coller dans Supabase > SQL Editor > Run (une seule fois), après 0005_lot4.sql.
--
-- 1. L'espace privé « exports » accepte aussi le watch-history.html seul. Le .zip de Google
--    et le .json passent déjà (Spotify, lot 4). Toujours 50 Mo par fichier au plus.
-- 2. Cache des infos de l'API YouTube Data (durée, catégorie, thème musical) : 30 jours
--    au plus (conditions de l'API YouTube), effacé par le ménage horaire du serveur.
--    Rien de personnel : seulement des identifiants de vidéos publiques et leurs infos.
--    Lu et écrit seulement par le serveur (RLS activée, aucune lecture pour le navigateur).

-- ============================================================
-- 1. Espace des exports
-- ============================================================

update storage.buckets
set allowed_mime_types = array[
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',   -- Deezer (.xlsx)
    'application/json',                                                    -- Spotify, YouTube (.json)
    'application/zip',                                                     -- Spotify, Google Takeout (.zip)
    'text/html'                                                            -- YouTube (.html)
]
where id = 'exports';

-- ============================================================
-- 2. Cache YouTube
-- ============================================================

-- duree vide = vidéo inconnue de l'API (supprimée, privée) : gardé pour ne pas la redemander.
create table public.cache_youtube (
    video_id text primary key check (video_id ~ '^[A-Za-z0-9_-]{11}$'),
    duree integer check (duree is null or duree > 0),   -- secondes
    categorie text,                                     -- « 10 » = Musique
    theme_musique boolean not null default false,
    cree_le timestamptz not null default now()
);
create index cache_youtube_date on public.cache_youtube (cree_le);

alter table public.cache_youtube enable row level security;
create policy "cache_youtube : serveur seulement" on public.cache_youtube
    for select to authenticated using (false);

revoke all on public.cache_youtube from anon, authenticated;
grant all on public.cache_youtube to service_role;
