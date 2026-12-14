"""Lecture du faux export Spotify (historique étendu).

Valeurs attendues : tests/donnees/spotify_test_attendu.md.
"""

import json
import zipfile
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from app.historique import parquet, spotify
from app.historique.dedoublonnage import Dedoublonneur
from app.historique.erreurs import ExportInvalide

EXPORT = Path(__file__).parent / "donnees" / "export_spotify_test.zip"
PARIS = ZoneInfo("Europe/Paris")


def lire_tout(source=EXPORT, taille=spotify.TAILLE_MORCEAU):
    return pd.concat(spotify.lire_morceaux(source, "import-test", taille), ignore_index=True)


def dedoublonne():
    return Dedoublonneur().filtrer(lire_tout())


def ecoute(tableau, titre, debut_utc):
    ligne = tableau[(tableau["titre"] == titre) & (tableau["date_utc"] == pd.Timestamp(debut_utc, tz="UTC"))]
    assert len(ligne) == 1, (titre, debut_utc)
    return ligne.iloc[0]


def test_lit_seulement_les_ecoutes_de_musique():
    tableau = lire_tout()
    assert len(tableau) == 18   # 21 lignes audio − podcast, livre audio, ligne sans titre
    assert not (tableau["titre"] == "").any()
    assert set(tableau["plateforme"]) == {"spotify"}


def test_memes_colonnes_que_deezer_sans_adresse_ip():
    tableau = lire_tout()
    assert set(tableau.columns) == set(parquet.COLONNES)
    # Aucune trace des adresses IP (192.0.2.x), du pays ni de l'appareil du faux export.
    textes = [str(v) for v in tableau.to_numpy().ravel()]
    assert not any("192.0.2." in t or t in ("FR", "android") for t in textes)


def test_meme_resultat_quelle_que_soit_la_taille_des_morceaux():
    pd.testing.assert_frame_equal(lire_tout(taille=4), lire_tout())


def test_bilan_apres_dedoublonnage():
    tableau = dedoublonne()
    assert len(tableau) == 16
    assert (int(tableau["valide"].sum()), int(tableau["skip"].sum())) == (14, 2)
    assert tableau["secondes"].sum() == 2469


def test_doublon_entre_deux_fichiers_du_zip_retire():
    tableau = dedoublonne()
    feu = tableau[tableau["titre"] == "Feu de camp (feat. Mira Sol)"]
    assert sorted(feu["secondes"]) == [29, 220, 220]


def test_heure_de_debut_et_secondes():
    tableau = lire_tout()
    # ts 20:07:20, 200 500 ms → 200 s, début 20:03:59
    assert ecoute(tableau, "Brume", "2025-08-10 20:03:59")["secondes"] == 200
    # 29 999 ms → 29 s (arrondi à la seconde inférieure) : valide depuis le seuil des 10 s
    feu = ecoute(tableau, "Feu de camp (feat. Mira Sol)", "2025-06-05 09:03:40")
    assert feu["secondes"] == 29 and bool(feu["valide"])
    assert bool(ecoute(tableau, "Néons", "2025-11-15 19:04:05")["skip"])   # 5 s
    assert bool(ecoute(tableau, "Brume", "2025-07-01 07:00:00")["skip"])   # 0 s


def test_ecoute_a_cheval_sur_minuit_comptee_le_jour_du_debut():
    debut = ecoute(lire_tout(), "Néons", "2025-05-02 21:58:00")["date_utc"].tz_convert(PARIS)
    assert debut.strftime("%d/%m %H:%M") == "02/05 23:58"


def test_featurings_du_titre_ajoutes_aux_artistes():
    tableau = lire_tout()
    artistes = dict(zip(tableau["titre"], tableau["artiste"]))
    assert artistes["Feu de camp (feat. Mira Sol)"] == "Kalo, Mira Sol"
    assert artistes["Plage (with Kalo, DJ Opale)"] == "Orage Doux, Kalo, DJ Opale"
    assert artistes["Brume"] == "Orage Doux"


@pytest.mark.parametrize(("artiste", "titre", "attendu"), [
    ("Kalo", "Feu de camp", "Kalo"),
    ("Kalo", "Feu de camp (feat. Kalo)", "Kalo"),
    ("Kalo", "Feu de camp [ft. Mira Sol, Opale]", "Kalo, Mira Sol, Opale"),
    ("Kalo", "Feu de camp (Remix)", "Kalo"),
    ("", "Feu de camp (feat. Mira Sol)", "Mira Sol"),
    # Coupure aux virgules seulement, comme pour Deezer : un groupe n'est jamais coupé en deux.
    ("Kalo", "Feu de camp (feat. Mumford & Sons)", "Kalo, Mumford & Sons"),
    ("Kalo", "Feu de camp (with Simon and Garfunkel)", "Kalo, Simon and Garfunkel"),
])
def test_artistes_avec_featurings(artiste, titre, attendu):
    assert spotify.artistes_avec_featurings(artiste, titre) == attendu


def test_identifiant_spotify_garde_isrc_vide():
    tableau = lire_tout()
    ids = dict(zip(tableau["titre"], tableau["id_plateforme"]))
    assert ids["Néons"] == "0000000000000000000001"
    assert pd.isna(ids["Démo maison"])   # fichier local
    assert tableau["isrc"].isna().all()
    assert not tableau["mix"].any()


def test_un_fichier_json_seul_est_accepte(tmp_path):
    with zipfile.ZipFile(EXPORT) as archive:
        contenu = archive.read("Spotify Extended Streaming History/Streaming_History_Audio_2025_1.json")
    seul = tmp_path / "Streaming_History_Audio_2025_1.json"
    seul.write_bytes(contenu)
    assert len(lire_tout(seul)) == 6


def _zip(tmp_path, fichiers):
    chemin = tmp_path / "export.zip"
    with zipfile.ZipFile(chemin, "w") as archive:
        for nom, contenu in fichiers.items():
            archive.writestr(nom, contenu)
    return chemin


EXPORT_RAPIDE = json.dumps([{"endTime": "2025-03-30 01:09", "artistName": "Kalo",
                             "trackName": "Escale", "msPlayed": 190000}])


def test_export_rapide_refuse_avec_un_message_qui_dit_quoi_demander(tmp_path):
    seul = tmp_path / "StreamingHistory_music_0.json"
    seul.write_text(EXPORT_RAPIDE, encoding="utf-8")
    with pytest.raises(ExportInvalide, match="historique de streaming étendu"):
        lire_tout(seul)
    archive = _zip(tmp_path, {"Spotify Account Data/StreamingHistory_music_0.json": EXPORT_RAPIDE})
    with pytest.raises(ExportInvalide, match="historique de streaming étendu"):
        lire_tout(archive)


@pytest.mark.parametrize("contenu", [b"pas du json", b'{"ts": 1}', b'[{"titre": "x"}]', b"\xff\xfe\x00"])
def test_json_qui_n_est_pas_un_historique_spotify(tmp_path, contenu):
    faux = tmp_path / "autre.json"
    faux.write_bytes(contenu)
    with pytest.raises(ExportInvalide, match="export Spotify"):
        lire_tout(faux)


def test_zip_sans_historique_audio_refuse(tmp_path):
    archive = _zip(tmp_path, {"photos/vacances.json": "[]",
                              "Spotify Extended Streaming History/Streaming_History_Video_2025.json": "[]"})
    with pytest.raises(ExportInvalide, match="export Spotify"):
        lire_tout(archive)


def test_un_xlsx_n_est_pas_un_export_spotify():
    with pytest.raises(ExportInvalide):
        lire_tout(Path(__file__).parent / "donnees" / "export_deezer_test.xlsx")


def test_fichier_trop_gros_une_fois_decompresse(tmp_path, monkeypatch):
    # « Bombe zip » : la taille décompressée est plafonnée, même si le zip annonce moins.
    monkeypatch.setattr(spotify, "TAILLE_MAX_JSON", 1000)
    archive = _zip(tmp_path, {"Streaming_History_Audio_2025_0.json": "[" + " " * 5000 + "]"})
    with pytest.raises(ExportInvalide):
        lire_tout(archive)


def test_plafond_d_un_fichier_sous_la_memoire_du_serveur():
    # Un fichier lu prend environ deux fois sa taille en mémoire (relecture du lot 4).
    assert spotify.TAILLE_MAX_JSON <= 30 * 1024 * 1024


def test_historique_vide_aucune_ecoute(tmp_path):
    archive = _zip(tmp_path, {"Streaming_History_Audio_2025_0.json": "[]"})
    assert list(spotify.lire_morceaux(archive, "x")) == []
