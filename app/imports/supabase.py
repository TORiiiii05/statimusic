"""Branchements de l'import sur Supabase (avec la clé secrète, côté serveur seulement).

Pas de test automatique ici (les tests n'utilisent jamais Supabase) : ces
classes font la même chose que les simulations de tests/test_import_reprise.py.
"""

from datetime import datetime, timezone

from storage3.exceptions import StorageApiError
from supabase import Client

PAQUET = 500        # lignes par envoi
PAQUET_CLES = 100   # valeurs par recherche (elles passent dans l'adresse de la requête)


def _paquets(lignes: list, taille: int):
    for debut in range(0, len(lignes), taille):
        yield lignes[debut:debut + taille]


def _liste_in(valeurs) -> str:
    """Filtre « in » de PostgREST, chaque valeur entre guillemets (virgules, parenthèses…)."""
    echappees = (str(v).replace("\\", "\\\\").replace('"', '\\"') for v in valeurs)
    return "(" + ",".join(f'"{v}"' for v in echappees) + ")"


class BaseSupabase:
    def __init__(self, client: Client):
        self.client = client

    def prendre_suivant(self) -> dict | None:
        imports = self.client.table("imports")
        commence = (imports.select("*").eq("statut", "en_cours")
                    .order("cree_le").limit(1).execute().data)
        if commence:
            return commence[0]
        while True:
            attente = (imports.select("*").eq("statut", "en_attente")
                       .order("cree_le").limit(1).execute().data)
            if not attente:
                return None
            # Ne le prend que s'il est encore en attente (personne ne l'a pris entre-temps).
            pris = (imports.update({"statut": "en_cours", "maj_le": datetime.now(timezone.utc).isoformat()})
                    .eq("id", attente[0]["id"]).eq("statut", "en_attente").execute().data)
            if pris:
                return pris[0]

    def mettre_a_jour(self, import_id: str, champs: dict) -> None:
        self.client.table("imports").update(champs).eq("id", import_id).execute()

    def remplacer_resultats(self, utilisateur_id: str, resume: dict | None, classements: list[dict]) -> None:
        self.client.table("classements").delete().eq("utilisateur_id", utilisateur_id).execute()
        if resume is None:
            self.client.table("resumes").delete().eq("utilisateur_id", utilisateur_id).execute()
            return
        self.client.table("resumes").upsert({
            "utilisateur_id": utilisateur_id, **resume,
            "calcule_le": datetime.now(timezone.utc).isoformat(),
        }).execute()
        lignes = [{"utilisateur_id": utilisateur_id, **ligne} for ligne in classements]
        for paquet in _paquets(lignes, PAQUET):
            self.client.table("classements").insert(paquet, returning="minimal").execute()


class StockageSupabase:
    def __init__(self, client: Client):
        self.client = client

    def telecharger(self, espace: str, chemin: str) -> bytes | None:
        try:
            return self.client.storage.from_(espace).download(chemin)
        except StorageApiError as erreur:
            # Fichier absent : 404 « not_found » (vérifié sur le projet le 06/12/2026).
            # Toute autre erreur arrête l'import : un historique pris pour absent serait écrasé.
            if str(erreur.status) == "404" and erreur.code == "not_found":
                return None
            raise

    def deposer(self, espace: str, chemin: str, contenu: bytes) -> None:
        self.client.storage.from_(espace).upload(
            chemin, contenu, {"content-type": "application/octet-stream", "upsert": "true"},
        )

    def effacer(self, espace: str, chemins: list[str]) -> None:
        for paquet in _paquets(chemins, PAQUET_CLES):
            self.client.storage.from_(espace).remove(paquet)


class MagasinSupabase:
    """Catalogue commun dans les tables Supabase (même comportement que MagasinMemoire)."""

    CONFLITS = {"sons_artistes": "son_id,artiste_id", "sons_albums": "son_id,album_id"}

    def __init__(self, client: Client):
        self.client = client

    def _chercher(self, table: str, colonne: str, valeurs: list[str], filtres=()) -> dict[str, int]:
        trouves = {}
        for paquet in _paquets(sorted(set(valeurs)), PAQUET_CLES):
            requete = self.client.table(table).select(f"{colonne},{'son_id' if table == 'sons_identifiants' else 'id'}")
            for col, val in filtres:
                requete = requete.eq(col, val)
            for ligne in requete.filter(colonne, "in", _liste_in(paquet)).execute().data:
                trouves[ligne[colonne]] = ligne["son_id" if table == "sons_identifiants" else "id"]
        return trouves

    def ids_par_identifiants(self, type_: str, valeurs: list[str]) -> dict[str, int]:
        return self._chercher("sons_identifiants", "valeur", valeurs, filtres=[("type", type_)])

    def ids_par_cles(self, table: str, cles: list[str]) -> dict[str, int]:
        return self._chercher(table, "cle", cles)

    def _ajouter(self, table: str, lignes: list[dict], conflit: str) -> None:
        for paquet in _paquets(lignes, PAQUET):
            self.client.table(table).upsert(
                paquet, on_conflict=conflit, ignore_duplicates=True, returning="minimal",
            ).execute()

    def creer(self, table: str, lignes: list[dict]) -> None:
        self._ajouter(table, lignes, "cle")

    def ajouter_identifiants(self, lignes: list[dict]) -> None:
        self._ajouter("sons_identifiants", lignes, "type,valeur")

    def lier(self, table: str, lignes: list[dict]) -> None:
        self._ajouter(table, lignes, self.CONFLITS[table])

    # File d'attente du catalogue (app/catalogue/file.py) -----------------

    _COLONNES_FILE = "son_id,priorite,duree_reference_s,ecoute_max_s,nb_ecoutes,statut,tentatives"

    def file_lire(self, son_ids: list[int]) -> dict[int, dict]:
        lignes = {}
        for paquet in _paquets(sorted(set(son_ids)), PAQUET_CLES):
            for ligne in (self.client.table("file_catalogue").select(self._COLONNES_FILE)
                          .in_("son_id", paquet).execute().data):
                lignes[ligne["son_id"]] = ligne
        return lignes

    def file_ecrire(self, lignes: list[dict]) -> None:
        for paquet in _paquets(lignes, PAQUET):
            self.client.table("file_catalogue").upsert(
                paquet, on_conflict="son_id", returning="minimal").execute()

    def file_prochains(self, nombre: int) -> list[dict]:
        return (self.client.table("file_catalogue").select(self._COLONNES_FILE)
                .eq("statut", "en_attente").order("priorite", desc=True).order("son_id")
                .limit(nombre).execute().data)

    def file_noter(self, son_id: int, champs: dict) -> None:
        self.client.table("file_catalogue").update(champs).eq("son_id", son_id).execute()

    def son_details(self, son_id: int) -> dict | None:
        son = self.client.table("sons").select("titre").eq("id", son_id).limit(1).execute().data
        if not son:
            return None
        artistes = (self.client.table("sons_artistes").select("position,artistes(id,nom,cherche_le)")
                    .eq("son_id", son_id).order("position").execute().data)
        isrcs = (self.client.table("sons_identifiants").select("valeur")
                 .eq("son_id", son_id).eq("type", "isrc").order("valeur").execute().data)
        albums = (self.client.table("sons_albums")
                  .select("album_id,albums(id,titre,pochette_url,musicbrainz_id,date_sortie)")
                  .eq("son_id", son_id).order("album_id").execute().data)
        return {
            "titre": son[0]["titre"],
            "artistes": [l["artistes"] for l in artistes if l.get("artistes")],
            "isrcs": [l["valeur"] for l in isrcs],
            "albums": [l["albums"] for l in albums if l.get("albums")],
        }

    def maj(self, table: str, element_id: int, champs: dict) -> None:
        self.client.table(table).update(champs).eq("id", element_id).execute()

    def deja_pris(self, table: str, colonne: str, valeur, sauf_id: int) -> bool:
        return bool(self.client.table(table).select("id").eq(colonne, valeur)
                    .neq("id", sauf_id).limit(1).execute().data)

    def noms_avec_virgule(self) -> set[str]:
        noms, debut = set(), 0
        while True:  # par pages : Supabase renvoie 1 000 lignes au plus par requête
            lignes = (self.client.table("artistes").select("nom").like("nom", "%,%")
                      .order("id").range(debut, debut + 999).execute().data)
            noms.update(ligne["nom"] for ligne in lignes)
            if len(lignes) < 1000:
                return noms
            debut += 1000
