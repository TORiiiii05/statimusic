-- Statimusic V2 – lot 5b : filtres des stats.
-- À coller dans Supabase > SQL Editor > Run (une seule fois).
--
-- Filtres choisis par chaque utilisateur (période, unité, plateformes), en JSON.
-- Vide : la vue par défaut (tout l'historique, en temps d'écoute, toutes plateformes).
--
-- Règles d'accès (RLS) : rien ne change, la table utilisateurs les a déjà
-- (chacun lit seulement sa ligne, seul le serveur écrit).
-- Les résultats des filtres vont dans la table resultats (lot 5a), qui a déjà les siennes.

alter table public.utilisateurs add column if not exists filtres jsonb;
