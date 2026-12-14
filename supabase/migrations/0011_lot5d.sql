-- Statimusic V2 – lot 5d : points techniques.
-- À coller dans Supabase > SQL Editor > Run (une seule fois).
--
-- Pas de nouvelle table.
--
-- Seuil du skip passé de 30 s à 10 s, sons courts comptés comme des sons classiques
-- (décidé le 13/12/2026) : le site recalcule l'écoute valide à partir des secondes de
-- l'historique, sans réimport. Les résultats déjà rangés suivent l'ancienne règle : on
-- demande leur recalcul, fait en arrière-plan par le site (comme après un changement de fuseau).
update public.utilisateurs set recalcul_demande = now();
