"""Mesures de l'import sur un vrai historique Deezer, Spotify ou YouTube (lots 2, 4 et 4b, développement).

Lancer depuis la racine du projet, `flask run` arrêté :
    .venv\\Scripts\\python scripts\\mesurer_import.py C:\\statimusic_donnees\\<ton fichier>.xlsx
    .venv\\Scripts\\python scripts\\mesurer_import.py C:\\statimusic_donnees\\my_spotify_data.zip
    .venv\\Scripts\\python scripts\\mesurer_import.py C:\\statimusic_donnees\\takeout-xxx.zip
La plateforme se reconnaît au contenu du fichier, comme sur le site. YouTube : l'API est
appelée avec YOUTUBE_API_KEY (les infos reçues vont dans le cache de 30 jours).

Ce que fait le script, pour l'utilisateur de test du projet de développement :
1. vide d'abord ses données (historique, imports, résultats) ;
2. envoie le fichier dans l'espace privé « exports » avec une autorisation pour
   ce seul fichier, comme le navigateur ;
3. fait l'import complet, en relevant la durée et la mémoire de chaque étape ;
4. ouvre /stats plusieurs fois et chronomètre l'affichage.

N'affiche que des totaux : jamais un titre, un artiste ni une date d'écoute.
Ensuite, effacer tes données avec scripts\\effacer_donnees_test.py.
Le chemin du fichier n'est écrit nulle part : il est seulement passé au script.
"""

import argparse
import statistics
import sys
import threading
import time
import uuid
from pathlib import Path

import psutil
import requests

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from app import create_app  # noqa: E402
from app.config import Config  # noqa: E402
from app.comptes.donnees import vider_utilisateur  # noqa: E402
from app.historique.detection import plateforme_du_fichier  # noqa: E402
from app.historique.youtube_api import CacheSupabase, ClientYouTube, SourceYouTube  # noqa: E402
from app.imports.supabase import BaseSupabase, MagasinSupabase, StockageSupabase  # noqa: E402
from app.imports.traitement import ESPACE_EXPORTS, ETAPES, ErreurImport, Import  # noqa: E402
from app.supabase_client import client_serveur  # noqa: E402

TYPES = {"xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
         "json": "application/json", "zip": "application/zip", "html": "text/html"}
LIMITE_MEMOIRE = 512 * 1024 * 1024
OUVERTURES_STATS = 6

SQL_TAILLE = """\
select relname as "table", n_live_tup as lignes,
       pg_size_pretty(pg_total_relation_size(relid)) as taille,
       pg_total_relation_size(relid) as octets
from pg_stat_user_tables
where schemaname = 'public'
  and relname in ('sons', 'sons_identifiants', 'sons_artistes', 'sons_albums', 'artistes', 'albums',
                  'classements', 'resultats', 'resumes', 'imports')
union all
select 'BASE ENTIÈRE', null, pg_size_pretty(pg_database_size(current_database())),
       pg_database_size(current_database())
order by 1;"""


def mo(octets: float) -> str:
    return f"{octets / 1024 / 1024:.0f} Mo"


class Memoire:
    """Mémoire du processus (comme Heroku la compte), relevée 20 fois par seconde."""

    def __init__(self):
        self.processus = psutil.Process()
        self.maximum = self.maximum_etape = self.actuelle()
        self._fini = threading.Event()
        threading.Thread(target=self._relever, daemon=True).start()

    def actuelle(self) -> int:
        return self.processus.memory_info().rss

    def _relever(self):
        while not self._fini.wait(0.05):
            valeur = self.actuelle()
            self.maximum = max(self.maximum, valeur)
            self.maximum_etape = max(self.maximum_etape, valeur)

    def nouvelle_etape(self) -> None:
        self.maximum_etape = self.actuelle()

    def arreter(self) -> None:
        self._fini.set()


def envoyer(client, fichier: Path) -> str:
    """Envoi direct dans l'espace privé, sans tout charger en mémoire (comme le navigateur)."""
    extension = fichier.suffix.lower().lstrip(".")
    chemin = f"{Config.UTILISATEUR_TEST_ID}/{uuid.uuid4()}.{extension}"
    adresse = client.storage.from_(ESPACE_EXPORTS).create_signed_upload_url(chemin)["signed_url"]
    with fichier.open("rb") as contenu:
        reponse = requests.put(adresse, data=contenu, headers={"Content-Type": TYPES[extension]}, timeout=300)
    if not reponse.ok:
        raise SystemExit(f"Échec : envoi refusé par le stockage ({reponse.status_code}).")
    return chemin


def chronometrer(travail: Import, memoire: Memoire, mesures: dict) -> None:
    """Chaque étape de l'import note sa durée et sa mémoire maximale."""
    for nom_etape, attribut in zip(ETAPES, ["lecture", "tri_youtube", "dedoublonnage", "rattachement",
                                            "historique", "precalcul", "nettoyage"]):
        etape = getattr(travail, attribut)

        def chrono(etape=etape, nom_etape=nom_etape):
            memoire.nouvelle_etape()
            debut = time.perf_counter()
            etape()
            mesures[nom_etape] = (time.perf_counter() - debut, memoire.maximum_etape)

        setattr(travail, attribut, chrono)


def mesurer_stats() -> list[float]:
    app = create_app({"TESTING": True})  # sans l'ouvrier des imports
    client = app.test_client()
    # /stats demande une connexion depuis le lot 3 : session du compte de test, comme après « Se connecter ».
    with app.app_context():
        from app import services

        utilisateur = services.comptes().utilisateur(Config.UTILISATEUR_TEST_ID)
    if utilisateur is None:
        raise SystemExit("Échec : le compte de test n'existe pas dans la table utilisateurs.")
    with client.session_transaction() as session:
        session["uid"] = Config.UTILISATEUR_TEST_ID
        session["v"] = utilisateur["version_session"]
    durees = []
    for _ in range(OUVERTURES_STATS):
        debut = time.perf_counter()
        reponse = client.get("/stats")
        durees.append(time.perf_counter() - debut)
        if reponse.status_code != 200 or "Ay caramba" in reponse.get_data(as_text=True):
            raise SystemExit("Échec : /stats ne montre pas de résultats.")
    return durees


def main() -> int:
    parametres = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parametres.add_argument("fichier", type=Path,
                            help="export Deezer (.xlsx), Spotify ou Google Takeout (.zip, .json, .html)")
    options = parametres.parse_args()

    if not Config.OUTILS_DEV or not Config.UTILISATEUR_TEST_ID:
        print("Échec : OUTILS_DEV=1 et UTILISATEUR_TEST_ID doivent être remplis dans .env.")
        return 1
    if not options.fichier.is_file():
        print("Échec : fichier introuvable.")
        return 1
    if options.fichier.suffix.lower().lstrip(".") not in TYPES:
        print("Échec : extension inconnue (.xlsx, .zip, .json ou .html).")
        return 1
    plateforme = plateforme_du_fichier(options.fichier)
    uid = Config.UTILISATEUR_TEST_ID
    client = client_serveur()
    en_cours = (client.table("imports").select("id").in_("statut", ["en_attente", "en_cours"])
                .limit(1).execute().data)
    if en_cours:
        print("Échec : un import attend déjà ou est en cours. Laisse-le finir (ou vide l'utilisateur de test).")
        return 1

    print(f"Fichier {plateforme} : {mo(options.fichier.stat().st_size)}")
    vider_utilisateur(client, uid)
    chemin = envoyer(client, options.fichier)
    client.table("imports").insert({
        "utilisateur_id": uid, "plateforme": plateforme, "chemin_export": chemin,
    }).execute()
    print("Fichier envoyé, import lancé.\n")

    base = BaseSupabase(client)
    imp = base.prendre_suivant()
    memoire = Memoire()
    depart = memoire.actuelle()
    travail = Import(imp, base, StockageSupabase(client), MagasinSupabase(client),
                     youtube=SourceYouTube(CacheSupabase(client), ClientYouTube(Config.YOUTUBE_API_KEY)))
    mesures = {}
    chronometrer(travail, memoire, mesures)
    debut = time.perf_counter()
    try:
        travail.traiter()
    except ErreurImport as erreur:
        travail.noter(statut="erreur", erreur=str(erreur))
        print(f"Import arrêté : {erreur}")
        return 1
    except Exception as erreur:  # noqa: BLE001
        # Seulement le type : le message pourrait contenir un titre ou un artiste.
        travail.noter(statut="erreur", erreur="Échec pendant la mesure.")
        print(f"Import arrêté à l'étape {travail.imp.get('etape')} ({type(erreur).__name__}).")
        return 1
    total = time.perf_counter() - debut
    memoire.arreter()

    print("Étapes (durée, mémoire maximale du processus) :")
    for etape in ETAPES:
        duree, pic = mesures[etape]
        print(f"  {etape:<14} {duree:7.1f} s  {mo(pic):>7}")
    pic = max(memoire.maximum, getattr(memoire.processus.memory_info(), "peak_wset", 0))
    print(f"Import complet : {total:.1f} s")
    print(f"Mémoire : {mo(depart)} au départ (site chargé), {mo(pic)} au maximum "
          f"-> {'sous' if pic < LIMITE_MEMOIRE else 'AU-DESSUS de'} la limite de 512 Mo")

    av = travail.avancement
    if "youtube" in av:
        yt = av["youtube"]
        print(f"\nYouTube : {yt['entrees']} entrées, {yt['videos']} vidéos, {yt['musique']} écoutes de musique "
              f"({yt['mix']} mix, {yt['sans_duree']} sans durée), {yt['ignorees']} vidéos écartées")
        print(f"  couches : {yt['couches']}")
        print(f"  API : {yt['api_demandees']} vidéos demandées, {yt['api_demandes']} demandes (unités de quota)"
              f"{', QUOTA ÉPUISÉ' if yt['quota_epuise'] else ''}{', PAS DE CLÉ' if yt['sans_api'] else ''}")
    print(f"\nLignes lues {av['lues']}, gardées {av['gardees']}, doublons retirés {av['doublons']}, "
          f"écoutes valides {av['valides']}, skips {av['skips']}")
    cat = av["catalogue"]
    taux_sons = cat["sons_trouves"] / cat["sons"] if cat["sons"] else 0
    taux_temps = cat["secondes_trouvees"] / cat["secondes"] if cat["secondes"] else 0
    print(f"Sons distincts {cat['sons']}, déjà dans le catalogue {cat['sons_trouves']} "
          f"({taux_sons:.0%} des sons, {taux_temps:.0%} du temps d'écoute)")
    resume = client.table("resumes").select("nb_ecoutes,nb_artistes,nb_sons,jours").eq(
        "utilisateur_id", uid).execute().data[0]
    print(f"Résumé : {resume['nb_ecoutes']} écoutes, {resume['nb_artistes']} artistes, "
          f"{resume['nb_sons']} sons, {resume['jours']} jours")
    lignes = (client.table("classements").select("rang", count="exact")
              .eq("utilisateur_id", uid).limit(0).execute().count)
    print(f"Classements : {lignes} lignes")
    catalogue = {t: client.table(t).select("cle", count="exact").limit(0).execute().count
                 for t in ("sons", "artistes", "albums")}
    print("Catalogue après l'import : " + ", ".join(f"{n} {t}" for t, n in catalogue.items()))

    durees = mesurer_stats()
    autres = durees[1:]
    print(f"\n/stats : {durees[0]:.2f} s à la première ouverture (connexion), puis "
          f"{statistics.median(autres):.2f} s en médiane (max {max(autres):.2f} s) "
          f"-> {'sous' if statistics.median(autres) < 1 else 'AU-DESSUS de'} 1 s")

    print("\nTaille du catalogue : colle ceci dans Supabase > SQL Editor > Run, et envoie-moi le tableau :\n")
    print(SQL_TAILLE)
    print("\nPuis efface tes données : .venv\\Scripts\\python scripts\\effacer_donnees_test.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
