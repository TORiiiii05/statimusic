"""Catalogue et cache Spotify dans Supabase, pour les images (clé secrète, serveur seulement).

Pas de test automatique ici (les tests n'utilisent jamais Supabase) : même
comportement que la source simulée de tests/test_images.py.
"""

from datetime import datetime, timedelta, timezone

DUREE_CACHE = timedelta(days=30)   # conditions Spotify : cache temporaire ; 30 jours, choix de Statimusic
ISRC_PAR_ELEMENT = 3


def _limite() -> str:
    return (datetime.now(timezone.utc) - DUREE_CACHE).isoformat()


class SourceImagesSupabase:
    def __init__(self, client):
        self.client = client

    def pochettes(self, table, ids):
        lignes = (self.client.table(table).select("id,pochette_url").in_("id", ids)
                  .not_.is_("pochette_url", "null").execute().data)
        return {l["id"]: l["pochette_url"] for l in lignes}

    def cache_lire(self, type_, ids):
        lignes = (self.client.table("cache_spotify").select("element_id,image_url").eq("type", type_)
                  .in_("element_id", ids).gte("cree_le", _limite()).execute().data)
        return {l["element_id"]: l["image_url"] for l in lignes}

    def cache_ecrire(self, lignes):
        if lignes:
            maintenant = datetime.now(timezone.utc).isoformat()
            self.client.table("cache_spotify").upsert(
                [{**l, "cree_le": maintenant} for l in lignes], on_conflict="type,element_id",
                returning="minimal").execute()

    def purger_cache(self) -> None:
        """Efface les adresses Spotify de plus de 30 jours."""
        self.client.table("cache_spotify").delete().lt("cree_le", _limite()).execute()

    def infos_sons(self, ids):
        sons = self.client.table("sons").select("id,titre,artiste_principal").in_("id", ids).execute().data
        identifiants = (self.client.table("sons_identifiants").select("son_id,type,valeur")
                        .in_("son_id", ids).in_("type", ["isrc", "spotify"]).order("valeur").execute().data)
        albums = (self.client.table("sons_albums").select("son_id,albums(titre)")
                  .in_("son_id", ids).order("album_id").execute().data)
        infos = {s["id"]: {"titre": s["titre"], "artiste": s["artiste_principal"], "album": None,
                           "isrcs": [], "spotify_id": None} for s in sons}
        for l in identifiants:
            if l["son_id"] in infos:
                if l["type"] == "isrc":
                    infos[l["son_id"]]["isrcs"].append(l["valeur"])
                elif infos[l["son_id"]]["spotify_id"] is None:
                    infos[l["son_id"]]["spotify_id"] = l["valeur"]
        for l in albums:
            if l["son_id"] in infos and infos[l["son_id"]]["album"] is None and l.get("albums"):
                infos[l["son_id"]]["album"] = l["albums"]["titre"]
        return infos

    def _quelques_isrcs(self, lien_table, colonne, ids) -> dict[int, list[str]]:
        return self._quelques_identifiants(lien_table, colonne, ids)[0]

    def _quelques_identifiants(self, lien_table, colonne, ids) -> tuple[dict[int, list[str]], dict[int, list[str]]]:
        """ISRC et identifiants Spotify de quelques-uns des sons de chaque élément."""
        avec_position = lien_table == "sons_artistes"
        requete = (self.client.table(lien_table).select(f"{colonne},son_id" + (",position" if avec_position else ""))
                   .in_(colonne, ids))
        sons_par = {}
        lignes = requete.order("son_id").execute().data
        if avec_position:   # sons dont il est l'artiste principal d'abord, puis ses featurings
            lignes.sort(key=lambda l: l["position"] != 1)
        for l in lignes:
            sons_par.setdefault(l[colonne], []).append(l["son_id"])
        tous = sorted({s for sons in sons_par.values() for s in sons})
        isrcs, spotify = {}, {}
        for l in (self.client.table("sons_identifiants").select("son_id,type,valeur").in_("type", ["isrc", "spotify"])
                  .in_("son_id", tous).order("valeur").execute().data if tous else []):
            (isrcs if l["type"] == "isrc" else spotify).setdefault(l["son_id"], []).append(l["valeur"])

        def quelques(par_son):
            return {e: [v for s in sons for v in par_son.get(s, [])][:ISRC_PAR_ELEMENT] for e, sons in sons_par.items()}
        return quelques(isrcs), quelques(spotify)

    def infos_albums(self, ids):
        albums = self.client.table("albums").select("id,titre,artistes(nom)").in_("id", ids).execute().data
        isrcs = self._quelques_isrcs("sons_albums", "album_id", ids)
        return {a["id"]: {"titre": a["titre"], "artiste": (a.get("artistes") or {}).get("nom"),
                          "isrcs": isrcs.get(a["id"], [])} for a in albums}

    def infos_artistes(self, ids):
        artistes = (self.client.table("artistes").select("id,nom,spotify_id,deezer_id")
                    .in_("id", ids).execute().data)
        sans_spotify = [a["id"] for a in artistes if not a.get("spotify_id")]
        isrcs, spotify = (self._quelques_identifiants("sons_artistes", "artiste_id", sans_spotify)
                          if sans_spotify else ({}, {}))
        return {a["id"]: {"nom": a["nom"], "spotify_id": a.get("spotify_id"), "deezer_id": a.get("deezer_id"),
                          "isrcs": isrcs.get(a["id"], []), "spotify_sons": spotify.get(a["id"], [])}
                for a in artistes}

    def noter_spotify_artiste(self, artiste_id, spotify_id):
        pris = (self.client.table("artistes").select("id").eq("spotify_id", spotify_id)
                .neq("id", artiste_id).limit(1).execute().data)
        if not pris:
            self.client.table("artistes").update({"spotify_id": spotify_id}).eq("id", artiste_id).execute()
