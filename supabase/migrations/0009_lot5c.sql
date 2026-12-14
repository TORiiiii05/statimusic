-- Statimusic V2 – lot 5c : pages détail artiste, album et son.
-- À coller dans Supabase > SQL Editor > Run (une seule fois).
--
-- Pas de nouvelle table : les fiches des pages détail vont dans la table resultats
-- (lot 5a), qui a déjà ses règles d'accès (RLS) : chacun lit seulement ses lignes,
-- seul le serveur écrit.
--   « detail:artiste:12 » : fiche précalculée à l'import (les 200 premiers de chaque catégorie) ;
--   « fiche:<filtre>:artiste:12 » : fiche calculée à la demande (30 au plus par utilisateur).

-- Retrouver vite un élément du classement par son identifiant du catalogue
-- (adresse d'une page détail : /stats/artiste/12).
create index if not exists classements_element
    on public.classements (utilisateur_id, categorie, element_id);

-- Les comptes déjà importés n'ont pas encore de fiches : on demande leur recalcul,
-- fait en arrière-plan par le site (comme après un changement de fuseau).
update public.utilisateurs set recalcul_demande = now();
