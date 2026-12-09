-- Statimusic V2 – lot 3 : connexion par e-mail seulement (décision du 10/12/2026).
-- À coller dans Supabase > SQL Editor > Run (une seule fois), après 0003_lot3.sql.
--
-- L'identifiant devient un simple « prénom ou pseudo » affiché sur le site :
-- pas unique, jamais utilisé pour se connecter.
-- Règles d'accès (RLS) de la table utilisateurs : inchangées (0003_lot3.sql).

drop index if exists public.utilisateurs_identifiant;
alter table public.utilisateurs drop constraint if exists utilisateurs_identifiant_check;
alter table public.utilisateurs rename column identifiant to nom;
-- Même règle que app/comptes/regles.py : 1 à 30 caractères, sans espace autour.
alter table public.utilisateurs add constraint utilisateurs_nom_check
    check (char_length(nom) between 1 and 30 and nom = btrim(nom));

-- Ligne créée à l'inscription, avec le nom et le fuseau donnés par le formulaire.
-- Sans nom valable (inscription faite sans passer par le site), l'inscription échoue.
create or replace function public.creer_utilisateur() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
    fuseau_choisi text := coalesce(new.raw_user_meta_data ->> 'fuseau', 'Europe/Paris');
begin
    if not exists (select 1 from pg_catalog.pg_timezone_names where name = fuseau_choisi) then
        raise exception 'fuseau horaire inconnu';
    end if;
    insert into public.utilisateurs (id, nom, fuseau)
    values (new.id, new.raw_user_meta_data ->> 'nom', fuseau_choisi);
    return new;
end $$;
revoke all on function public.creer_utilisateur() from public, anon, authenticated;
