"""Branchements de l'import sur Supabase (avec la clé secrète, côté serveur seulement).

Pas de test automatique ici (les tests n'utilisent jamais Supabase) : ces
classes font la même chose que les simulations de tests/test_import_reprise.py.
"""

from datetime import datetime, timezone

from storage3.exceptions import StorageApiError
from supabase import Client

PAQUET = 500        # lignes par envoi
PAQUET_CLES = 100   # valeurs par recherche (elles passent dans l'adresse de la requête)
PAQUET_BLOCS = 20   # blocs de résultats par envoi (un récap pèse environ 15 Ko)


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

    def mettre_a_jour(self, import_id: str, champs: dict) -> bool:
        return bool(self.client.table("imports").update(champs).eq("id", import_id).execute().data)

    def fuseau(self, utilisateur_id: str) -> str:
        from app.comptes.regles import FUSEAU_DEFAUT

        lignes = (self.client.table("utilisateurs").select("fuseau")
                  .eq("id", utilisateur_id).limit(1).execute().data)
        return lignes[0]["fuseau"] if lignes else FUSEAU_DEFAUT

    def utilisateur_existe(self, utilisateur_id: str) -> bool:
        return bool(self.utilisateurs_existants([utilisateur_id]))

    # Recalculs (app/imports/recalcul.py) -----------------------------------

    def recalculs_demandes(self) -> list[dict]:
        return (self.client.table("utilisateurs").select("id,fuseau,recalcul_demande")
                .not_.is_("recalcul_demande", "null").order("recalcul_demande").limit(50).execute().data)

    def ids_imports(self, utilisateur_id: str) -> set[str]:
        lignes = self.client.table("imports").select("id").eq("utilisateur_id", utilisateur_id).execute().data
        return {ligne["id"] for ligne in lignes}

    def terminer_recalcul(self, utilisateur_id: str, demande: str) -> None:
        (self.client.table("utilisateurs").update({"recalcul_demande": None})
         .eq("id", utilisateur_id).eq("recalcul_demande", demande).execute())

    def demander_recalcul(self, utilisateur_id: str) -> None:
        (self.client.table("utilisateurs").update({"recalcul_demande": datetime.now(timezone.utc).isoformat()})
         .eq("id", utilisateur_id).execute())

    # Données d'un utilisateur (app/comptes/donnees.py) ----------------------

    _COLONNES_IMPORT = ("id,plateforme,statut,etape,avancement,chemin_export,nom_fichier,"
                        "premiere_ecoute,derniere_ecoute,erreur,cree_le")

    def imports_utilisateur(self, utilisateur_id: str) -> list[dict]:
        return (self.client.table("imports").select(self._COLONNES_IMPORT)
                .eq("utilisateur_id", utilisateur_id).order("cree_le", desc=True).execute().data)

    def import_de(self, utilisateur_id: str, import_id: str) -> dict | None:
        lignes = (self.client.table("imports").select(self._COLONNES_IMPORT)
                  .eq("utilisateur_id", utilisateur_id).eq("id", import_id).limit(1).execute().data)
        return lignes[0] if lignes else None

    def ajouter_import(self, utilisateur_id: str, plateforme: str, chemin_export: str, nom_fichier: str | None) -> dict:
        return self.client.table("imports").insert({
            "utilisateur_id": utilisateur_id, "plateforme": plateforme,
            "chemin_export": chemin_export, "nom_fichier": nom_fichier,
        }).execute().data[0]

    def supprimer_import(self, utilisateur_id: str, import_id: str) -> dict | None:
        lignes = (self.client.table("imports").delete()
                  .eq("utilisateur_id", utilisateur_id).eq("id", import_id).execute().data)
        return lignes[0] if lignes else None

    def effacer_tables(self, utilisateur_id: str) -> None:
        for table in ("imports", "classements", "resumes", "resultats", "invitations"):
            self.client.table(table).delete().eq("utilisateur_id", utilisateur_id).execute()
        (self.client.table("amis").delete()
         .or_(f"demandeur.eq.{utilisateur_id},destinataire.eq.{utilisateur_id}").execute())

    def chemins_exports_attendus(self) -> set[str]:
        lignes = (self.client.table("imports").select("chemin_export")
                  .in_("statut", ["en_attente", "en_cours"]).execute().data)
        return {ligne["chemin_export"] for ligne in lignes if ligne["chemin_export"]}

    def utilisateurs_existants(self, ids: list[str]) -> set[str]:
        trouves = set()
        for paquet in _paquets(sorted(set(ids)), PAQUET_CLES):
            lignes = self.client.table("utilisateurs").select("id").in_("id", paquet).execute().data
            trouves |= {ligne["id"] for ligne in lignes}
        return trouves

    def remplacer_resultats(self, utilisateur_id: str, resume: dict | None, classements: list[dict],
                            blocs: dict[str, dict]) -> None:
        # Tous les blocs partent, cache des filtres compris (lot 5b) : il ne vaut plus rien.
        self.client.table("resultats").delete().eq("utilisateur_id", utilisateur_id).execute()
        self.client.table("classements").delete().eq("utilisateur_id", utilisateur_id).execute()
        if resume is None:
            self.client.table("resumes").delete().eq("utilisateur_id", utilisateur_id).execute()
            return
        maintenant = datetime.now(timezone.utc).isoformat()
        lignes_blocs = [{"utilisateur_id": utilisateur_id, "bloc": nom, "contenu": contenu, "calcule_le": maintenant}
                        for nom, contenu in blocs.items()]
        for paquet in _paquets(lignes_blocs, PAQUET_BLOCS):
            self.client.table("resultats").insert(paquet, returning="minimal").execute()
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

    def lister(self, espace: str, dossier: str) -> list[dict]:
        entrees, debut = [], 0
        while True:   # par pages de 1 000
            lot = self.client.storage.from_(espace).list(dossier or None, {"limit": 1000, "offset": debut})
            for e in lot:
                cree = e.get("created_at")
                entrees.append({
                    "nom": e["name"],
                    "dossier": e.get("id") is None,   # un dossier n'a pas d'identifiant
                    "cree_le": datetime.fromisoformat(cree) if cree else None,
                })
            if len(lot) < 1000:
                return entrees
            debut += 1000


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

    def premiers_isrcs(self, son_ids: list[int]) -> dict[int, str]:
        """Premier ISRC (ordre alphabétique, comme son_details) de chaque son qui en a un."""
        lignes = (self.client.table("sons_identifiants").select("son_id,valeur")
                  .in_("son_id", son_ids).eq("type", "isrc").order("valeur").execute().data) if son_ids else []
        premiers = {}
        for ligne in lignes:
            premiers.setdefault(ligne["son_id"], ligne["valeur"])
        return premiers

    def maj(self, table: str, element_id: int, champs: dict) -> None:
        self.client.table(table).update(champs).eq("id", element_id).execute()

    def deja_pris(self, table: str, colonne: str, valeur, sauf_id: int) -> bool:
        return bool(self.client.table(table).select("id").eq(colonne, valeur)
                    .neq("id", sauf_id).limit(1).execute().data)

    def noms_proteges(self) -> set[str]:
        """Noms d'artistes avec une virgule, ou un « x » entouré d'espaces (lot 5d)."""
        return self._noms("like", "%,%") | self._noms("ilike", "% x %")

    def _noms(self, operateur: str, motif: str) -> set[str]:
        noms, debut = set(), 0
        while True:  # par pages : Supabase renvoie 1 000 lignes au plus par requête
            requete = self.client.table("artistes").select("nom")
            lignes = (getattr(requete, operateur)("nom", motif)
                      .order("id").range(debut, debut + 999).execute().data)
            noms.update(ligne["nom"] for ligne in lignes)
            if len(lignes) < 1000:
                return noms
            debut += 1000
