-- Statimusic V2 – lot 5c : recherche du header (« Un artiste, un son ? »).
-- À coller dans Supabase > SQL Editor > Run (une seule fois).
--
-- Pas de nouvelle table : la recherche lit la table classements (RLS du lot 2 :
-- chacun lit seulement ses lignes, seul le serveur écrit).

-- Formes simplifiées des noms (sans accents, majuscules ni ponctuation), écrites à l'import :
-- la recherche compare le texte tapé à elles, sans rien recalculer.
alter table public.classements
    add column if not exists nom_recherche text not null default '',
    add column if not exists artistes_recherche text not null default '',
    -- Entendu seulement sur YouTube classique : nom tiré d'un titre de vidéo, pas proposé.
    add column if not exists youtube_seul boolean not null default false;

-- Suggestions d'un utilisateur : le texte (déjà simplifié par le serveur) doit être le
-- début d'un mot du nom, ou d'un artiste pour un son. Ordre : nom qui commence par le
-- texte, puis autre mot du nom, puis son trouvé par son artiste ; puis le plus écouté.
-- Jamais ce qui n'a été entendu que sur YouTube classique (youtube_seul : titres de vidéos),
-- sauf pour un compte qui n'a rien d'autre (décidé le 14/12/2026).
-- Même règle en Python : app/stats/suggestions.py (pertinence, filtrer).
create or replace function public.rechercher_classements(cherche_pour uuid, texte text, nombre integer default 8)
returns table (categorie text, rang integer, nom text, artistes text[], element_id bigint, secondes bigint,
               pertinence integer)
language sql
stable
set search_path = ''
as $$
    select c.categorie, c.rang, c.nom, c.artistes, c.element_id, c.secondes, p.pertinence
    from public.classements c
    cross join lateral (select case
        when c.nom_recherche like texte || '%' then 0
        when ' ' || c.nom_recherche like '% ' || texte || '%' then 1
        when c.categorie = 'son' and ' ' || c.artistes_recherche like '% ' || texte || '%' then 2
    end as pertinence) p
    where c.utilisateur_id = cherche_pour
      and c.categorie in ('artiste', 'album', 'son')
      and c.element_id is not null
      and length(texte) >= 2
      and p.pertinence is not null
      and (not c.youtube_seul or not exists (
          select 1 from public.classements a where a.utilisateur_id = cherche_pour and not a.youtube_seul))
    order by c.youtube_seul, p.pertinence, c.secondes desc, c.categorie, c.rang
    limit least(greatest(nombre, 1), 20);
$$;

-- Seul le serveur (clé secrète) peut l'appeler : depuis un navigateur, personne ne peut
-- chercher dans les classements d'un autre compte.
revoke all on function public.rechercher_classements(uuid, text, integer) from public, anon, authenticated;
grant execute on function public.rechercher_classements(uuid, text, integer) to service_role;

-- Les comptes déjà importés n'ont pas encore ces formes : on demande leur recalcul,
-- fait en arrière-plan par le site.
update public.utilisateurs set recalcul_demande = now();
