-- Statimusic V2 – lot 4 : import Spotify, plusieurs fichiers à la fois.
-- À coller dans Supabase > SQL Editor > Run (une seule fois), après 0004_lot3_nom.sql.
--
-- L'espace privé « exports » accepte aussi les exports Spotify (.json, .zip).
-- Il reste privé, à 50 Mo par fichier au plus (maximum de l'offre gratuite) : aucune
-- règle sur storage.objects, le navigateur n'y envoie qu'avec une autorisation d'envoi
-- pour un seul fichier, donnée par le serveur (voir 0001_lot2.sql).
-- Aucune nouvelle table, donc aucune nouvelle règle d'accès (RLS).

update storage.buckets
set allowed_mime_types = array[
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',   -- Deezer (.xlsx)
    'application/json',                                                    -- Spotify (.json)
    'application/zip'                                                      -- Spotify (.zip)
]
where id = 'exports';
