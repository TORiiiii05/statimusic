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

    def noms_avec_virgule(self) -> set[str]:
        noms, debut = set(), 0
        while True:  # par pages : Supabase renvoie 1 000 lignes au plus par requête
            lignes = (self.client.table("artistes").select("nom").like("nom", "%,%")
                      .order("id").range(debut, debut + 999).execute().data)
            noms.update(ligne["nom"] for ligne in lignes)
            if len(lignes) < 1000:
                return noms
            debut += 1000
