"""Import YouTube et YouTube Music (Google Takeout) : lecture, API, musique, durée, mix.

Valeurs attendues : tests/donnees/youtube_test_attendu.md. Base, stockage, catalogue et
API YouTube simulés en mémoire : aucune connexion à Supabase ni à Google.
"""

import io
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

from app.historique import youtube, youtube_musique
from app.historique.detection import plateforme_du_fichier
from app.historique.erreurs import ExportInvalide
from app.historique.youtube_api import (CacheMemoire, ClientYouTube, InfosVideo, SourceYouTube, infos_depuis_api,
                                        lire_duree)
from test_import_reprise import EXPORT_YOUTUBE, UTILISATEUR, ApiYouTubeSimulee, Site

EXPORT_JSON = Path(__file__).parent / "donnees" / "export_youtube_test.json"


def utc(texte):
    return datetime.fromisoformat(texte).replace(tzinfo=timezone.utc)


def importer(*envois, api=None):
    site = Site(api_youtube=api)
    ids = [site.envoyer(plateforme=p) if isinstance(p, str) else site.envoyer(**p) for p in envois]
    assert site.tourner()
    for import_id in ids:
        assert site.base.imports[import_id]["statut"] == "termine", site.base.imports[import_id]["erreur"]
    return site, ids


def classement(site, categorie, avec_ecoutes=False):
    lignes = sorted((c for c in site.base.classements[UTILISATEUR] if c["categorie"] == categorie),
                    key=lambda c: c["rang"])
    return [(c["nom"], c["secondes"], c["ecoutes"]) if avec_ecoutes else (c["nom"], c["secondes"]) for c in lignes]


# Dates, durées, titres ---------------------------------------------------------

@pytest.mark.parametrize("texte, attendu", [
    ("19 nov. 2026, 18:01:30 CET", "2026-11-19 17:01:30"),
    ("14 juil. 2025, 22:00:00 CET", "2025-07-14 21:00:00"),     # « CET » toute l'année : UTC+1
    ("1 févr. 2024, 00:30:00 CET", "2024-01-31 23:30:00"),      # change de jour
    ("3 août 2023, 09:05:07 CEST", "2023-08-03 07:05:07"),
    ("Nov 19, 2026, 6:01:30 PM CET", "2026-11-19 17:01:30"),   # anglais (États-Unis)
    ("Jan 2, 2025, 12:15:00 AM PST", "2025-01-02 08:15:00"),
    ("19 Nov 2026, 18:01:30 GMT", "2026-11-19 18:01:30"),          # anglais (Royaume-Uni)
    ("19 Nov 2026, 18:01:30 GMT+05:30", "2026-11-19 12:31:30"),
])
def test_dates_du_html(texte, attendu):
    assert youtube.lire_date(texte) == utc(attendu)


@pytest.mark.parametrize("texte", ["19.11.2026, 18:01:30 MEZ", "Regardée à 13:02", "", "31 févr. 2025, 10:00:00 CET"])
def test_date_illisible(texte):
    assert youtube.lire_date(texte) is None


@pytest.mark.parametrize("texte, secondes", [
    ("PT4M13S", 253), ("PT1H", 3600), ("PT45S", 45), ("P1DT2H3M4S", 93784), ("P0D", None), ("", None), (None, None),
])
def test_duree_de_l_api(texte, secondes):
    assert lire_duree(texte) == secondes


def test_infos_de_l_api():
    infos = infos_depuis_api({"id": "x", "contentDetails": {"duration": "PT3M"}, "snippet": {"categoryId": "10"},
                              "topicDetails": {"topicCategories": ["https://en.wikipedia.org/wiki/Hip_hop_music"]}})
    assert infos == InfosVideo(180, "10", True)
    assert not infos_depuis_api({"topicDetails": {"topicCategories": ["https://en.wikipedia.org/wiki/Lifestyle"]}}
                                ).theme_musique
    assert infos_depuis_api({"topicDetails": {"topicCategories": ["https://en.wikipedia.org/wiki/Jazz"]}}).theme_musique


@pytest.mark.parametrize("titre, chaine, attendu", [
    ("Lune Rousse - Néons (Clip officiel)", "Lune Rousse", ("Lune Rousse", "Néons")),
    ("Kalo - Feu de camp (feat. Mira Sol) [Official Video]", "KaloVEVO", ("Kalo, Mira Sol", "Feu de camp (feat. Mira Sol)")),
    ("Brume", "Orage Doux - Topic", ("Orage Doux", "Brume")),
    ("Néons (Live)", "Lune Rousse - Topic", ("Lune Rousse", "Néons (Live)")),
    ("Kalo ft. Mira Sol - Escale (Lyrics)", "Paroles FR", ("Kalo, Mira Sol", "Escale")),
    ("Nova Rive - Lumières (Remix) | Official Music Video", "Nova Rive", ("Nova Rive", "Lumières (Remix)")),
    ("Lumières (Sped Up)", "NovaRiveVEVO", ("NovaRive", "Lumières (Sped Up)")),
    ("Ma semaine à Lyon | VLOG", "Julie Voyage", ("Julie Voyage", "Ma semaine à Lyon")),
    # « x » entre deux artistes (14/12/2026) ; pas dans le titre, ni sans espaces.
    ("Kalo x Mira Sol - Escale", "Kalo", ("Kalo, Mira Sol", "Escale")),
    ("KALO X MIRA SOL - Escale x Braises", "Kalo", ("KALO, MIRA SOL", "Escale x Braises")),
    ("Malcolm X - Discours", "Archives", ("Malcolm X", "Discours")),
])
def test_artiste_et_titre_d_une_video(titre, chaine, attendu):
    assert youtube.artiste_et_titre(titre, chaine) == attendu


def test_un_nom_d_artiste_avec_un_x_n_est_pas_coupe():
    """Lot 5d : « Duo x Trio » est un artiste du catalogue (un seul nom) ; Kalo reste à part."""
    proteges = youtube.noms_avec_x({"Tyler, The Creator", "Duo x Trio"})
    assert proteges == ["Duo x Trio"]
    assert youtube.artiste_et_titre("Duo x Trio - Escale", "Duo", proteges) == ("Duo x Trio", "Escale")
    assert youtube.artiste_et_titre("DUO X TRIO x Kalo - Escale", "Duo", proteges) == ("Duo x Trio, Kalo", "Escale")
    assert youtube.artiste_et_titre("Duo x Triolet - Escale", "Duo", proteges) == ("Duo, Triolet", "Escale")


def test_ecart_jusqu_a_l_entree_suivante_strictement_plus_tardive():
    dates = pd.Series(pd.to_datetime(["2025-01-01 10:00:00", "2025-01-01 10:03:00", "2025-01-01 10:03:00",
                                      "2025-01-01 10:10:00"], utc=True).astype("datetime64[s, UTC]"))
    assert youtube_musique.ecarts(dates).tolist()[:3] == [180, 420, 420]
    assert pd.isna(youtube_musique.ecarts(dates).iloc[3])


def test_points_des_indices():
    assert youtube_musique.points_indices("Nova Rive - Lumières (Official Audio)", InfosVideo(200, "10", False)) == 4
    assert youtube_musique.points_indices("Ciel, Mon Mari - Dimanche", InfosVideo(185, "24", False)) == 2
    assert youtube_musique.points_indices("Réparer un vélo", InfosVideo(420, "26", False)) == 1
    assert youtube_musique.points_indices("Lofi - 1 heure", InfosVideo(3600, "10", True)) == 5
    assert youtube_musique.points_indices("Lofi", None) == 0


@pytest.mark.parametrize("titre", [
    "PNL - Bené (ANALYSE)", "Analyse de rimes : Kalo ft. Mira Sol - Escale", "LE PREMIER QUIZZ RAP !",
    "Featurings : qui est le plus prisé ? #Décryptage", "Kalo en 10 Punchlines !", "Lune Rousse - Néons (Réaction)",
    "TOP 10 des sons de l'été", "Interview de Kalo",
])
def test_format_parle_jamais_musique_probable(titre):
    """Réglé sur les 200 vidéos étiquetées : YouTube classe « Musique » ce qui parle de musique."""
    assert youtube_musique.points_indices(titre, InfosVideo(250, "10", True)) == 0


def test_moins_d_une_minute_jamais_musique_probable():
    assert youtube_musique.points_indices("Kalo - Escale (Clip officiel)", InfosVideo(59, "10", True)) == 0
    assert youtube_musique.points_indices("Kalo - Escale (Clip officiel)", InfosVideo(60, "10", True)) == 6


# Lecture des fichiers ------------------------------------------------------------

def test_le_zip_html_et_le_json_donnent_les_memes_entrees():
    html = list(youtube.entrees(EXPORT_YOUTUBE))
    json_ = list(youtube.entrees(EXPORT_JSON))
    assert len(html) == 19
    assert html == json_
    assert html[-1] == (utc("2025-04-12 18:00:00"), "youtube", "neons000001",
                        "Lune Rousse - Néons (Clip officiel)", "Lune Rousse", True)


def test_ce_qui_ne_peut_pas_etre_une_ecoute():
    par_numero = list(reversed(list(youtube.entrees(EXPORT_YOUTUBE))))   # n°1 à 19
    pub, supprimee, publication = par_numero[3], par_numero[14], par_numero[15]
    assert (pub[2], pub[5]) == ("pub00000001", False)
    assert (supprimee[2], supprimee[5]) == ("supprime001", False)
    assert (publication[2], publication[5]) == ("", False)
    assert sum(e[5] for e in par_numero) == 16
    assert [e[1] for e in par_numero[8:11]] == ["youtube_music"] * 3


def test_lecture_par_petits_morceaux_de_texte(monkeypatch):
    """Une entrée coupée en deux entre deux lectures est recollée."""
    attendu = list(youtube.entrees(EXPORT_YOUTUBE))
    for taille in (7, 100, 997):
        monkeypatch.setattr(youtube, "TAILLE_LECTURE", taille)
        assert list(youtube.entrees(EXPORT_YOUTUBE)) == attendu
        assert list(youtube.entrees(EXPORT_JSON)) == attendu


def test_le_reste_du_zip_n_est_jamais_lu(tmp_path):
    with zipfile.ZipFile(EXPORT_YOUTUBE) as archive:
        noms = archive.namelist()
    assert any("Historique des recherches" in n for n in noms)
    assert youtube.nom_historique_dans_zip(noms).endswith("historique/watch-history.html")


def test_html_seul(tmp_path):
    with zipfile.ZipFile(EXPORT_YOUTUBE) as archive:
        contenu = archive.read("Takeout/YouTube et YouTube Music/historique/watch-history.html")
    fichier = tmp_path / "watch-history.html"
    fichier.write_bytes(contenu)
    assert list(youtube.entrees(fichier)) == list(youtube.entrees(EXPORT_YOUTUBE))


def zip_avec(tmp_path, fichiers: dict) -> Path:
    chemin = tmp_path / "export.zip"
    with zipfile.ZipFile(chemin, "w") as archive:
        for nom, contenu in fichiers.items():
            archive.writestr(nom, contenu)
    return chemin


def test_zip_google_sans_historique(tmp_path):
    chemin = zip_avec(tmp_path, {"Takeout/YouTube et YouTube Music/abonnements/abonnements.csv": "a,b\n"})
    assert plateforme_du_fichier(chemin) == "youtube"
    with pytest.raises(ExportInvalide, match="ne contient pas ton historique YouTube"):
        list(youtube.entrees(chemin))


@pytest.mark.parametrize("contenu", [
    b"<html><body>rien</body></html>", b'{"pas": "une liste"}', b"[1, 2, 3]", b'[{"time": "x"', b"",
])
def test_fichier_qui_n_est_pas_un_historique(tmp_path, contenu):
    fichier = tmp_path / "watch-history.html"
    fichier.write_bytes(contenu)
    with pytest.raises(ExportInvalide):
        list(youtube.entrees(fichier))


def test_langue_inconnue_conseille_le_json(tmp_path):
    cellule = ('<div class="outer-cell"><p class="mdl-typography--title">YouTube<br></p>'
               '<div class="content-cell mdl-typography--body-1">Angesehen <a href="https://www.youtube.com/'
               'watch?v=abcdefghijk">X</a><br>19.11.2026, 18:01:30 MEZ<br></div></div>')
    fichier = tmp_path / "watch-history.html"
    fichier.write_text("<html>" + cellule * 30 + "</html>", encoding="utf-8")
    with pytest.raises(ExportInvalide, match="format JSON"):
        list(youtube.entrees(fichier))


def test_bombe_zip_refusee(tmp_path, monkeypatch):
    monkeypatch.setattr(youtube, "TAILLE_MAX_HISTORIQUE", 1000)
    with pytest.raises(ExportInvalide):
        list(youtube.entrees(EXPORT_YOUTUBE))


@pytest.mark.parametrize("nom, contenu, plateforme", [
    ("a.zip", {"Spotify Extended Streaming History/Streaming_History_Audio_2025.json": "[]"}, "spotify"),
    ("a.zip", {"Takeout/YouTube et YouTube Music/historique/watch-history.json": "[]"}, "youtube"),
    ("a.json", b'[{"ts": "2025", "ms_played": 1}]', "spotify"),
    ("a.json", b'[{"header": "YouTube", "title": "Watched x", "time": "2025"}]', "youtube"),
    ("a.html", b"<html></html>", "youtube"),
])
def test_plateforme_reconnue_au_contenu(tmp_path, nom, contenu, plateforme):
    if isinstance(contenu, dict):
        chemin = zip_avec(tmp_path, contenu)
    else:
        chemin = tmp_path / nom
        chemin.write_bytes(contenu)
    assert plateforme_du_fichier(chemin) == plateforme


# Import complet : YouTube seul -----------------------------------------------------

@pytest.fixture(scope="module")
def seul():
    return importer("youtube")


def test_youtube_seul_avancement(seul):
    site, (import_id,) = seul
    imp = site.base.imports[import_id]
    assert imp["plateforme"] == "youtube"
    av = imp["avancement"]
    assert (av["lues"], av["doublons"], av["gardees"], av["valides"], av["skips"]) == (19, 1, 10, 10, 0)   # n°3 (20 s) et n°17 (25 s) : valides depuis le seuil des 10 s
    yt = av["youtube"]
    assert (yt["entrees"], yt["videos"], yt["musique"], yt["ignorees"], yt["mix"], yt["sans_duree"]) == (
        19, 16, 11, 5, 1, 1)
    # n°5 « Lumières » : indices seuls et vue une seule fois, donc ignorée (14/12/2026).
    assert yt["couches"] == {"youtube_music": 3, "topic": 2, "catalogue": 0, "indices": 6}
    assert (imp["premiere_ecoute"], imp["derniere_ecoute"]) == ("2025-04-12T18:00:00+00:00", "2025-11-02T08:04:00+00:00")


def test_youtube_seul_resume(seul):
    site, _ = seul
    resume = site.base.resumes[UTILISATEUR]
    assert (resume["secondes"], resume["jours"], resume["nb_ecoutes"]) == (4310, 205, 10)
    assert (resume["nb_sons"], resume["nb_artistes"]) == (5, 4)


def test_youtube_seul_classements(seul):
    site, _ = seul
    assert classement(site, "son", True) == [
        ("Néons", 680, 3), ("Feu de camp", 255, 2), ("Escale", 240, 1), ("Brume", 225, 2),
        ("Marée", 210, 1)]
    assert classement(site, "artiste") == [
        ("Lune Rousse", 890), ("Kalo", 495), ("Mira Sol", 255), ("Orage Doux", 225)]
    assert classement(site, "album") == []


def test_le_mix_compte_dans_le_temps_mais_dans_aucun_top(seul):
    site, _ = seul
    mix, = [c for c in site.base.classements[UTILISATEUR] if c["categorie"] == "mix"]
    assert (mix["nom"], mix["artistes"], mix["secondes"], mix["ecoutes"], mix["element_id"]) == (
        "Lofi pour travailler - 1 heure", ["Chill Station"], 2700, 1, None)
    noms = {c["nom"] for c in site.base.classements[UTILISATEUR] if c["categorie"] != "mix"}
    assert "Chill Station" not in noms and "Lofi pour travailler - 1 heure" not in noms
    historique = site.historique()
    assert historique["mix"].sum() == 1
    assert historique.loc[historique["mix"], "son_id"].isna().all()   # pas dans le catalogue
    assert "lofi pour travailler 1 heure|chill station" not in site.magasin.tables["sons"]


def test_historique_youtube(seul):
    site, _ = seul
    h = site.historique().sort_values("date_utc").reset_index(drop=True)
    assert len(h) == 10
    assert set(h["plateforme"]) == {"youtube", "youtube_music"}
    assert (h["album"] == "").all() and h["isrc"].isna().all()
    maree = h[h["titre"] == "Marée"].iloc[0]
    assert (maree["date_utc"], maree["plateforme"], maree["secondes"], maree["id_plateforme"]) == (
        pd.Timestamp("2025-07-14 21:00:00", tz="UTC"), "youtube_music", 210, "maree000001")
    # Rien de ce qui n'est pas de la musique n'est enregistré.
    assert not set(h["id_plateforme"]) & {"vlog0000001", "tuto0000001", "podcast0001", "pub00000001", "supprime001",
                                           "nova0000001"}   # Lumières : indices seuls, vue une fois


def test_identifiant_de_la_video_rattache_au_son(seul):
    site, _ = seul
    neons = site.magasin.tables["sons"]["neons|lune rousse"]["id"]
    assert site.magasin.identifiants[("youtube", "neons000001")] == neons
    assert ("youtube", "lofi0000001") not in site.magasin.identifiants


def test_le_json_apres_le_html_n_ajoute_rien(seul):
    site, _ = importer("youtube")
    avant = (site.base.resumes[UTILISATEUR], classement(site, "son", True), len(site.historique()))
    second = site.envoyer(contenu=EXPORT_JSON.read_bytes(), plateforme="youtube", extension=".json")
    assert site.tourner()
    av = site.base.imports[second]["avancement"]
    assert site.base.imports[second]["plateforme"] == "youtube"
    assert (av["lues"], av["gardees"], av["doublons"]) == (19, 0, 11)
    assert (site.base.resumes[UTILISATEUR], classement(site, "son", True), len(site.historique())) == avant


def test_une_plateforme_mal_devinee_est_corrigee_a_la_lecture():
    site = Site()
    import_id = site.base.creer_import(f"{UTILISATEUR}/envoi.zip", "spotify")
    site.stockage.fichiers[("exports", f"{UTILISATEUR}/envoi.zip")] = EXPORT_YOUTUBE.read_bytes()
    assert site.tourner()
    imp = site.base.imports[import_id]
    assert (imp["statut"], imp["plateforme"]) == ("termine", "youtube")


def test_infos_de_l_api_gardees_en_cache():
    site, _ = importer("youtube")
    demandees = sorted(i for paquet in site.api_youtube.demandes for i in paquet)
    assert demandees == sorted(set(demandees))   # chaque vidéo demandée une seule fois
    assert len(site.api_youtube.demandes) == 1   # 11 vidéos : un seul paquet de 50
    assert "supprime001" not in demandees and "pub00000001" not in demandees
    assert site.cache_youtube.lignes["escale00001"] == InfosVideo(duree=None)   # inconnue, gardée quand même
    site.envoyer(plateforme="youtube")
    assert site.tourner()
    assert len(site.api_youtube.demandes) == 1   # tout venait du cache


def test_quota_epuise_l_import_continue_sans_l_api():
    site, (import_id,) = importer("youtube", api=ApiYouTubeSimulee(quota_epuise=True))
    yt = site.base.imports[import_id]["avancement"]["youtube"]
    assert yt["quota_epuise"] is True
    # Sans infos : seulement YouTube Music et les chaînes Topic, durées plafonnées à 4 min.
    assert yt["couches"] == {"youtube_music": 4, "topic": 2, "catalogue": 0, "indices": 0}
    assert yt["sans_duree"] == 6
    assert site.base.resumes[UTILISATEUR]["secondes"] == 20 + 215 + 240 + 210 + 240 + 240   # n°7 : 240 s


def test_sans_cle_api_aucune_demande():
    source = SourceYouTube(CacheMemoire(), ClientYouTube(None))
    infos, bilan = source.infos(["neons000001"])
    assert infos == {} and bilan.sans_api and bilan.demandes == 0


def test_la_cle_api_passe_dans_un_en_tete_jamais_dans_l_adresse():
    class Session:
        def get(self, adresse, **options):
            self.adresse, self.options = adresse, options

            class Reponse:
                status_code = 200

                @staticmethod
                def raise_for_status():
                    pass

                @staticmethod
                def json():
                    return {"items": [{"id": "neons000001", "contentDetails": {"duration": "PT4M10S"}}]}

            return Reponse()

    session = Session()
    infos = ClientYouTube("cle-secrete", session).paquet(["neons000001", "inconnue001"])
    assert infos == {"neons000001": InfosVideo(250), "inconnue001": InfosVideo(None)}
    assert "cle-secrete" not in session.adresse and "cle-secrete" not in str(session.options["params"])
    assert session.options["headers"] == {"X-Goog-Api-Key": "cle-secrete"}


def test_coupure_a_chaque_action_d_un_import_youtube():
    reference = Site()
    reference.envoyer(plateforme="youtube")
    assert reference.tourner()
    attendu = reference.resultat()
    for coupure in range(reference.pannes.actions):
        site = Site()
        site.envoyer(plateforme="youtube")
        assert not site.tourner(coupure_a=coupure), coupure
        assert site.tourner(), coupure          # redémarrage : l'import reprend
        assert site.resultat() == attendu, f"coupure avant l'action {coupure}"


# Relecture du lot 4b : doublons reconnus par l'identifiant de la vidéo (option B) ------

def test_youtube_doublons_par_identifiant_de_video_pas_par_titre():
    from app.historique.dedoublonnage import cles

    instant = pd.Timestamp("2025-07-14 21:00:00", tz="UTC")
    tableau = pd.DataFrame({
        "plateforme": ["youtube_music", "youtube_music", "spotify", "spotify"],
        "date_utc": [instant] * 4,
        "titre": ["Kalo - Long Voyage (Official Video)", "Long Voyage", "Néons", "Néons (Remaster)"],
        "id_plateforme": ["longvoyage1", "longvoyage1", "0000000000000000000001", "0000000000000000000001"],
    })
    resultat = list(cles(tableau))
    assert resultat[0] == resultat[1]   # même vidéo, titre différent : doublon
    assert resultat[2] != resultat[3]   # Spotify : toujours plateforme + instant + titre


def sans_doublon_de_video(site):
    h = site.historique()
    videos = h[h["plateforme"].isin(["youtube", "youtube_music"])]
    assert not videos.duplicated(["plateforme", "date_utc", "id_plateforme"]).any()


def test_reimport_avec_puis_sans_l_api_ne_compte_rien_deux_fois():
    site, _ = importer("youtube")
    site.api_youtube.quota_epuise = True
    site.cache_youtube.lignes.clear()
    second = site.envoyer(plateforme="youtube")
    assert site.tourner()
    av = site.base.imports[second]["avancement"]
    # Seul le podcast de YouTube Music entre : sans l'API, rien ne dit que ce n'est pas de la musique.
    assert av["gardees"] == 1
    sans_doublon_de_video(site)


def test_reimport_sans_puis_avec_l_api_ne_compte_rien_deux_fois():
    site, _ = importer("youtube", api=ApiYouTubeSimulee(quota_epuise=True))
    site.api_youtube.quota_epuise = False
    site.envoyer(plateforme="youtube")
    assert site.tourner()
    sans_doublon_de_video(site)


def test_quota_epuise_apres_une_coupure_aucun_fichier_de_travail_ne_reste():
    reference = Site()
    reference.envoyer(plateforme="youtube")
    assert reference.tourner()
    for coupure in range(reference.pannes.actions):
        site = Site()
        import_id = site.envoyer(plateforme="youtube")
        if site.tourner(coupure_a=coupure):
            continue
        site.api_youtube.quota_epuise = True   # le quota s'épuise pendant la coupure
        site.cache_youtube.lignes.clear()
        assert site.tourner(), coupure
        restes = [c for (_, c) in site.stockage.fichiers if f"/imports/{import_id}/" in c]
        assert not restes, f"coupure avant l'action {coupure} : {restes}"


class MagasinVide:
    """Catalogue qui ne reconnaît rien (couche 3 sans effet)."""
    def ids_par_identifiants(self, type_, valeurs):
        return {}

    def ids_par_cles(self, table, cles):
        return {}


def test_vue_une_fois_aux_indices_meme_recopiee_dans_l_export():
    """Relecture du lot 5c : deux copies d'une entrée (même seconde) ne font pas deux vues."""
    def entree(video, quand):
        return {"date_utc": pd.Timestamp(quand, tz="UTC"), "garder": True, "video_id": video,
                "titre_video": "Kalo - Escale (Clip officiel)", "chaine": "Kalo", "plateforme": "youtube"}
    infos = {v: InfosVideo(200, "10", True) for v in ("copie000001", "revue000001")}
    brut = pd.DataFrame([
        entree("copie000001", "2025-04-12 18:00:00"), entree("copie000001", "2025-04-12 18:00:00"),  # recopiée
        entree("revue000001", "2025-04-13 18:00:00"), entree("revue000001", "2025-04-14 18:00:00"),  # vraiment revue
    ])
    ecoutes, bilan = youtube_musique.convertir(brut, infos, MagasinVide(), "import-1")
    assert set(ecoutes["id_plateforme"]) == {"revue000001"}
    assert bilan.ignorees == 2 and bilan.couches["indices"] == 2
