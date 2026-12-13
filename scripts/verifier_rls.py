"""Vérifie les règles d'accès (RLS) du projet Supabase V2.

Lancer depuis la racine du projet : python scripts\\verifier_rls.py
À relancer après chaque fichier SQL collé dans Supabase.

1. Avec la clé secrète (serveur) : les tables et les espaces de stockage existent,
   et les espaces sont privés.
2. Avec la clé publique seule (ce qu'a un navigateur) : on ne lit rien, on
   n'écrit rien, dans aucune table ni aucun espace de stockage.
3. Entre deux comptes (lot 3) : deux comptes temporaires sont créés, avec chacun
   un import, un résumé, un bloc de résultats et un fichier. Connecté comme l'un, on ne lit que ses
   propres lignes, aucun fichier, et on n'écrit rien. Les deux comptes et leurs
   données sont ensuite effacés.
N'affiche jamais les clés ni le contenu des tables.
"""

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from postgrest.exceptions import APIError  # noqa: E402
from supabase import create_client  # noqa: E402

from app.config import Config  # noqa: E402

TABLES = [
    "imports", "artistes", "albums", "sons", "sons_identifiants",
    "sons_artistes", "sons_albums", "resumes", "classements",
    "file_catalogue", "cache_spotify",   # lot 2b
    "utilisateurs",                      # lot 3
    "resultats",                         # lot 5a
]
# Tables où chacun lit seulement ses lignes (colonne qui désigne le compte).
TABLES_PERSONNELLES = {"utilisateurs": "id", "imports": "utilisateur_id", "resumes": "utilisateur_id",
                       "classements": "utilisateur_id", "resultats": "utilisateur_id"}
ESPACES = ["exports", "historiques"]
REFUS = {"42501", "PGRST301", "401", "403"}  # droits refusés


def verifier_serveur(problemes):
    serveur = create_client(Config.SUPABASE_URL, Config.SUPABASE_SECRET_KEY)
    for table in TABLES:
        try:
            serveur.table(table).select("*", count="exact").limit(0).execute()
        except APIError as erreur:
            problemes.append(f"table {table} introuvable avec la clé secrète ({erreur.code})")
    espaces = {e.id: e for e in serveur.storage.list_buckets()}
    for nom in ESPACES:
        if nom not in espaces:
            problemes.append(f"espace de stockage {nom} introuvable")
        elif espaces[nom].public:
            problemes.append(f"espace de stockage {nom} PUBLIC")


def verifier_visiteur(problemes):
    visiteur = create_client(Config.SUPABASE_URL, Config.SUPABASE_PUBLISHABLE_KEY)
    for table in TABLES:
        try:
            lignes = visiteur.table(table).select("*").limit(1).execute().data
            if lignes:
                problemes.append(f"{table} : le visiteur LIT des lignes")
        except APIError as erreur:
            if str(erreur.code) not in REFUS:
                problemes.append(f"{table} : lecture refusée pour une raison inattendue ({erreur.code})")
        try:
            visiteur.table(table).insert({}).execute()
            problemes.append(f"{table} : le visiteur ÉCRIT")
        except APIError as erreur:
            if str(erreur.code) not in REFUS:
                problemes.append(f"{table} : écriture refusée pour une raison inattendue ({erreur.code})")

    for nom in ESPACES:
        espace = visiteur.storage.from_(nom)
        try:
            if espace.list():
                problemes.append(f"espace {nom} : le visiteur VOIT des fichiers")
        except Exception:  # noqa: BLE001 – refus attendu
            pass
        try:
            espace.upload("verification-rls/essai.txt", b"essai")
            problemes.append(f"espace {nom} : le visiteur ENVOIE un fichier")
        except Exception:  # noqa: BLE001 – refus attendu
            pass


def _creer_compte(serveur, nom):
    """Compte confirmé, avec un import, un résumé, un bloc de résultats et un fichier d'historique."""
    email = f"verif-rls-{uuid.uuid4().hex[:12]}@example.com"
    mdp = uuid.uuid4().hex
    uid = serveur.auth.admin.create_user({
        "email": email, "password": mdp, "email_confirm": True,
        "user_metadata": {"nom": f"rls_{nom}", "fuseau": "Europe/Paris"},
    }).user.id
    serveur.table("imports").insert({"utilisateur_id": uid, "plateforme": "deezer", "statut": "termine"}).execute()
    serveur.table("resumes").insert({"utilisateur_id": uid, "secondes": 1, "jours": 1, "secondes_par_jour": 1,
                                     "nb_artistes": 1, "nb_sons": 1, "nb_ecoutes": 1}).execute()
    serveur.table("resultats").insert({"utilisateur_id": uid, "bloc": "horloge", "contenu": {"heures": []}}).execute()
    serveur.storage.from_("historiques").upload(f"{uid}/verification-rls.txt", b"essai")
    return uid, email, mdp


def verifier_entre_comptes(problemes):
    from app.comptes.donnees import vider_utilisateur

    serveur = create_client(Config.SUPABASE_URL, Config.SUPABASE_SECRET_KEY)
    comptes = []
    try:
        comptes = [_creer_compte(serveur, "a"), _creer_compte(serveur, "b")]
        a, b = comptes
        for (uid, email, mdp), (autre, _, _) in ((a, b), (b, a)):
            client = create_client(Config.SUPABASE_URL, Config.SUPABASE_PUBLISHABLE_KEY)
            client.auth.sign_in_with_password({"email": email, "password": mdp})
            for table, colonne in TABLES_PERSONNELLES.items():
                lignes = client.table(table).select(colonne).execute().data
                if any(ligne[colonne] != uid for ligne in lignes):
                    problemes.append(f"{table} : un compte LIT les lignes d'un autre")
                if not lignes and table != "classements":
                    problemes.append(f"{table} : un compte ne lit pas ses propres lignes")
                try:
                    client.table(table).update({colonne: autre}).eq(colonne, uid).execute()
                    if client.table(table).select(colonne).eq(colonne, autre).execute().data:
                        problemes.append(f"{table} : un compte MODIFIE des lignes")
                except APIError as erreur:
                    if str(erreur.code) not in REFUS:
                        problemes.append(f"{table} : modification refusée pour une raison inattendue ({erreur.code})")
            for espace, dossier in (("historiques", autre), ("historiques", uid), ("exports", uid)):
                try:
                    if client.storage.from_(espace).list(dossier):
                        problemes.append(f"espace {espace} : un compte VOIT des fichiers")
                except Exception:  # noqa: BLE001 – refus attendu
                    pass
                try:
                    client.storage.from_(espace).upload(f"{dossier}/intrus.txt", b"essai")
                    problemes.append(f"espace {espace} : un compte ENVOIE un fichier")
                except Exception:  # noqa: BLE001 – refus attendu
                    pass
            try:
                client.storage.from_("historiques").download(f"{autre}/verification-rls.txt")
                problemes.append("historiques : un compte TÉLÉCHARGE le fichier d'un autre")
            except Exception:  # noqa: BLE001 – refus attendu
                pass
    finally:
        for uid, _, _ in comptes:
            vider_utilisateur(serveur, uid)
            serveur.auth.admin.delete_user(uid)


def main():
    if not (Config.SUPABASE_URL and Config.SUPABASE_SECRET_KEY and Config.SUPABASE_PUBLISHABLE_KEY):
        print("Échec : SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY ou SUPABASE_SECRET_KEY manque dans .env.")
        return 1
    problemes = []
    verifier_serveur(problemes)
    verifier_visiteur(problemes)
    verifier_entre_comptes(problemes)
    if problemes:
        print("Problèmes trouvés :")
        for probleme in problemes:
            print(f"  - {probleme}")
        return 1
    print(f"OK : {len(TABLES)} tables et {len(ESPACES)} espaces de stockage.")
    print("Avec la clé publique seule : aucune lecture, aucune écriture.")
    print("Entre deux comptes : chacun lit seulement ses lignes, aucun fichier, aucune écriture.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
