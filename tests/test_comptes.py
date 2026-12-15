"""Comptes (lot 3) : inscription, connexion, mots de passe, Paramètres, Mes imports,
suppression du compte, sécurité des pages.

Supabase Auth est simulé (tests/comptes_faux.py) : aucune vraie donnée, aucune base.
"""

import html
import re

import pytest

from app import create_app
from app.comptes import regles
from app.imports.traitement import ESPACE_EXPORTS, ESPACE_HISTORIQUES, traiter_suivants
from comptes_faux import connecter, creer_site
from test_import_reprise import REGLAGES, UTILISATEUR

ESP = " "   # espace insécable


@pytest.fixture
def site():
    """Site simulé avec deux comptes confirmés, Léa et Tom, sans import."""
    app, simule, comptes, autorisations = creer_site()
    lea = comptes.creer("Lea", "lea@exemple.test")
    tom = comptes.creer("Tom", "tom@exemple.test")
    return app, simule, comptes, autorisations, lea, tom


def client_de(app, uid=None):
    client = app.test_client()
    if uid:
        connecter(client, uid)
    return client


def texte(reponse):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", reponse.get_data(as_text=True))))


# Règles des formulaires ---------------------------------------------------------

@pytest.mark.parametrize("saisi,attendu", [
    ("  Léa ", "Léa"), ("Jules D.", "Jules D."), ("x", "x"), ("x" * 30, "x" * 30),
    ("Marie   Anne", "Marie Anne"),            # espaces en trop retirés
    ("Lé\u200ba", "Léa"),                      # caractère invisible retiré
    ("Le\u0301a", "Léa"),                      # accent écrit en deux morceaux : rassemblé
])
def test_noms_acceptes(saisi, attendu):
    assert regles.verifier_nom(saisi) == attendu


@pytest.mark.parametrize("saisi,code", [("", "nom_vide"), ("   ", "nom_vide"), ("\u200b", "nom_vide"),
                                        ("x" * 31, "nom_long")])
def test_noms_refuses(saisi, code):
    with pytest.raises(regles.ErreurCompte) as erreur:
        regles.verifier_nom(saisi)
    assert erreur.value.code == code


def test_mot_de_passe_entre_8_et_72_octets():
    assert regles.verifier_mdp("12345678") == "12345678"
    for mauvais in ("1234567", "é" * 37):
        with pytest.raises(regles.ErreurCompte):
            regles.verifier_mdp(mauvais)


def test_fuseaux_proposes():
    assert "Europe/Paris" in regles.fuseaux() and "America/Montreal" in regles.fuseaux()
    assert regles.verifier_fuseau("Europe/Paris") == "Europe/Paris"
    with pytest.raises(regles.ErreurCompte):
        regles.verifier_fuseau("Mars/Olympus")


@pytest.mark.parametrize("adresse,attendu", [
    ("/stats", "/stats"), ("/rejoindre/1234?x=1", "/rejoindre/1234?x=1"),
    ("https://pirate.test/", None), ("//pirate.test", None), ("/\\pirate.test", None),
    ("javascript:alert(1)", None), ("", None), (None, None),
])
def test_retour_apres_connexion_reste_sur_le_site(adresse, attendu):
    assert regles.page_sure(adresse) == attendu


# Inscription et confirmation --------------------------------------------------

def test_inscription_puis_confirmation_mene_a_importer(site):
    app, simule, comptes, _, _, _ = site
    client = client_de(app)
    reponse = client.post("/inscription", data={
        "nom": "Inès", "email": "Ines@Exemple.test", "mdp": "motdepasse", "fuseau": "Europe/Paris"})
    assert reponse.status_code == 302 and reponse.headers["Location"] == "/inscription/mail"
    page = texte(client.get("/inscription/mail"))
    assert "Vérifie tes mails" in page and "On a envoyé un lien à ines@exemple.test" in page

    # Pas connecté avant d'avoir cliqué sur le lien.
    reponse = client.post("/connexion", data={"email": "ines@exemple.test", "mdp": "motdepasse"})
    assert "pas encore confirmée" in texte(reponse)

    type_, adresse, jeton = comptes.mails[-1]
    assert (type_, adresse) == ("confirmation", "ines@exemple.test")   # e-mail en minuscules
    reponse = client.get(f"/confirmer?token_hash={jeton}&type=email")
    assert reponse.headers["Location"] == "/confirmer"                 # code retiré de l'adresse
    assert "Confirmer mon adresse" in texte(client.get("/confirmer"))
    assert jeton in comptes.jetons                                     # pas consommé par un simple affichage
    reponse = client.post("/confirmer")
    assert reponse.headers["Location"] == "/importer"
    assert client.get("/importer").status_code == 200
    uid = comptes._uid_par_email("ines@exemple.test")
    assert simule.base.utilisateurs[uid]["nom"] == "Inès"
    assert simule.base.utilisateurs[uid]["fuseau"] == "Europe/Paris"
    with client.session_transaction() as session:
        assert "email_a_confirmer" not in session                     # oubliée une fois confirmée


def test_renvoyer_le_lien_sans_retaper_l_adresse(site):
    app, _, comptes, _, _, _ = site
    client = client_de(app)
    client.post("/inscription", data={"nom": "Inès", "email": "ines@exemple.test",
                                      "mdp": "motdepasse", "fuseau": "Europe/Paris"})
    page = client.get("/inscription/mail").get_data(as_text=True)
    assert 'name="email"' not in page and "Renvoyer le lien" in page
    assert client.post("/inscription/mail").headers["Location"] == "/inscription/mail"
    assert [m[:2] for m in comptes.mails] == [("confirmation", "ines@exemple.test")] * 2


def test_renvoyer_le_lien_depuis_un_autre_navigateur(site):
    app, _, comptes, _, _, _ = site
    comptes.inscrire("Inès", "ines@exemple.test", "motdepasse", "Europe/Paris")
    client = client_de(app)
    assert 'name="email"' in client.get("/inscription/mail").get_data(as_text=True)
    client.post("/inscription/mail", data={"email": "ines@exemple.test"})
    assert len(comptes.mails) == 2


def test_lien_de_confirmation_ne_sert_qu_une_fois(site):
    app, _, comptes, _, _, _ = site
    client = client_de(app)
    client.post("/inscription", data={"nom": "Inès", "email": "ines@exemple.test",
                                      "mdp": "motdepasse", "fuseau": "Europe/Paris"})
    jeton = comptes.dernier_jeton("confirmation")
    client.get(f"/confirmer?token_hash={jeton}&type=email")
    client.post("/confirmer")
    autre = client_de(app)
    autre.get(f"/confirmer?token_hash={jeton}&type=email")
    assert "a expiré ou a déjà servi" in texte(autre.post("/confirmer"))


@pytest.mark.parametrize("champs,message", [
    ({"nom": "  "}, "un prénom ou un pseudo suffit"),
    ({"nom": "x" * 31}, "30 caractères maximum"),
    ({"email": "pas-une-adresse"}, "a l'air bizarre"),
    ({"mdp": "court"}, "8 caractères minimum"),
    ({"fuseau": "Lune/Tranquillite"}, "Choisis un fuseau"),
])
def test_inscription_refusee(site, champs, message):
    app, _, comptes, _, _, _ = site
    donnees = {"nom": "Inès", "email": "ines@exemple.test", "mdp": "motdepasse",
               "fuseau": "Europe/Paris", **champs}
    reponse = client_de(app).post("/inscription", data=donnees)
    assert reponse.status_code == 400
    assert message in texte(reponse)
    assert 'value="motdepasse"' not in reponse.get_data(as_text=True)   # mot de passe jamais réaffiché
    assert not comptes.mails


def test_inscription_avec_une_adresse_deja_prise_ne_revele_rien(site):
    app, _, comptes, _, _, _ = site
    reponse = client_de(app).post("/inscription", data={
        "nom": "Nouveau", "email": "lea@exemple.test", "mdp": "motdepasse", "fuseau": "Europe/Paris"})
    assert reponse.headers["Location"] == "/inscription/mail"   # même page qu'une vraie inscription
    assert not comptes.mails


# Connexion et déconnexion ---------------------------------------------------------

@pytest.mark.parametrize("saisi", ["lea@exemple.test", " Lea@Exemple.test "])
def test_connexion_par_email(site, saisi):
    app, _, _, _, lea, _ = site
    client = client_de(app)
    reponse = client.post("/connexion", data={"email": saisi, "mdp": "motdepasse"})
    assert reponse.status_code == 302 and reponse.headers["Location"] == "/stats"
    with client.session_transaction() as session:
        assert session["uid"] == lea and set(session) <= {"uid", "v", "_permanent", "csrf_token"}


@pytest.mark.parametrize("saisi,mdp", [("lea@exemple.test", "mauvais-mdp"), ("Lea", "motdepasse"),
                                        ("inconnu@exemple.test", "motdepasse"), ("", "")])
def test_connexion_refusee_avec_le_meme_message(site, saisi, mdp):
    app = site[0]
    reponse = client_de(app).post("/connexion", data={"email": saisi, "mdp": mdp})
    assert reponse.status_code == 400
    assert "E-mail ou mot de passe incorrect." in texte(reponse)


def test_trop_d_essais_de_connexion(site):
    app = site[0]
    client = client_de(app)
    for _ in range(5):
        client.post("/connexion", data={"email": "lea@exemple.test", "mdp": "mauvais-mdp"})
    # Même le bon mot de passe attend : sinon on pourrait essayer sans fin.
    reponse = client.post("/connexion", data={"email": "lea@exemple.test", "mdp": "motdepasse"})
    assert "Trop d'essais" in texte(reponse)


def test_retour_a_la_page_demandee_apres_connexion(site):
    app = site[0]
    client = client_de(app)
    assert client.get("/parametres/imports").headers["Location"] == "/connexion"
    reponse = client.post("/connexion", data={"email": "lea@exemple.test", "mdp": "motdepasse"})
    assert reponse.headers["Location"] == "/parametres/imports"


def test_pas_de_retour_vers_un_autre_site(site):
    app = site[0]
    client = client_de(app)
    with client.session_transaction() as session:
        session["apres_connexion"] = "https://pirate.test/"
    reponse = client.post("/connexion", data={"email": "lea@exemple.test", "mdp": "motdepasse"})
    assert reponse.headers["Location"] == "/stats"


def test_deconnexion(site):
    app, _, _, _, lea, _ = site
    client = client_de(app, lea)
    copie = client_de(app, lea)                # même cookie, ailleurs (copie volée, autre appareil)
    assert client.get("/parametres").status_code == 200
    assert client.post("/deconnexion").headers["Location"] == "/"
    assert client.get("/parametres").status_code == 302
    assert copie.get("/parametres").status_code == 302     # la copie ne sert plus


def test_limiteur_oublie_les_cles_calmes_les_plus_anciennes(monkeypatch):
    from app.limites import Limiteur

    monkeypatch.setattr(Limiteur, "CLES_MAX", 3)
    limiteur = Limiteur(1, 300)
    for cle in ("a", "b", "c"):
        assert limiteur.essayer(cle)
    assert not limiteur.essayer("a")           # « a » redevient la plus récente
    assert limiteur.essayer("d")               # 4 clés : « b », la plus calme, est oubliée
    assert list(limiteur._essais) == ["c", "a", "d"]
    assert not limiteur.essayer("a")           # « a » reste bloquée


def test_compte_supprime_ailleurs_deconnecte(site):
    app, _, comptes, _, lea, _ = site
    client = client_de(app, lea)
    comptes.supprimer_compte(lea)
    assert client.get("/parametres").status_code == 302


@pytest.mark.parametrize("adresse", ["/stats", "/importer", "/parametres", "/parametres/nom",
                                     "/parametres/email", "/parametres/mot-de-passe", "/parametres/fuseau",
                                     "/parametres/imports", "/parametres/supprimer"])
def test_pages_reservees_aux_connectes(site, adresse):
    assert client_de(site[0]).get(adresse).headers["Location"] == "/connexion"


@pytest.mark.parametrize("adresse", ["/envoi/autorisation", "/envoi/lancer", "/parametres/imports/retirer",
                                     "/parametres/supprimer", "/parametres/fuseau"])
def test_actions_refusees_sans_connexion(site, adresse):
    reponse = client_de(site[0]).post(adresse, json={})
    assert reponse.status_code in (302, 401)
    assert reponse.headers.get("Location", "/connexion") == "/connexion"


def test_accueil_connecte_mene_aux_stats(site):
    app, _, _, _, lea, _ = site
    assert client_de(app, lea).get("/").headers["Location"] == "/stats"
    assert client_de(app).get("/").status_code == 200


# Mot de passe oublié ------------------------------------------------------------

def test_mot_de_passe_oublie_meme_reponse_compte_ou_pas(site):
    app, _, comptes, _, _, _ = site
    reponses = [texte(client_de(app).post("/mot-de-passe-oublie", data={"email": e}))
                for e in ("lea@exemple.test", "personne@exemple.test")]
    assert reponses[0] == reponses[1]
    assert "un lien vient de partir" in reponses[0]
    assert [m[:2] for m in comptes.mails] == [("recuperation", "lea@exemple.test")]


def test_nouveau_mot_de_passe_par_le_lien_deconnecte_les_autres_appareils(site):
    app, _, comptes, _, lea, _ = site
    ancien_appareil = client_de(app, lea)
    client = client_de(app)
    client.post("/mot-de-passe-oublie", data={"email": "lea@exemple.test"})
    jeton = comptes.dernier_jeton("recuperation")
    assert client.get(f"/confirmer?token_hash={jeton}&type=recovery").headers["Location"] == "/mot-de-passe/nouveau"
    assert "Nouveau mot de passe" in texte(client.get("/mot-de-passe/nouveau"))
    assert "8 caractères minimum" in texte(client.post("/mot-de-passe/nouveau", data={"mdp": "court"}))
    reponse = client.post("/mot-de-passe/nouveau", data={"mdp": "nouveau-mdp"})
    assert reponse.headers["Location"] == "/stats"
    assert comptes.comptes[lea]["mdp"] == "nouveau-mdp"
    assert client.get("/parametres").status_code == 200            # connecté sur cet appareil
    assert ancien_appareil.get("/parametres").status_code == 302   # déconnecté ailleurs


def test_lien_de_mot_de_passe_perime(site):
    client = client_de(site[0])
    client.get("/confirmer?token_hash=jeton-invente&type=recovery")
    reponse = client.post("/mot-de-passe/nouveau", data={"mdp": "nouveau-mdp"})
    assert "a expiré ou a déjà servi" in texte(reponse)
    assert "Demander un nouveau lien" in texte(reponse)


# Paramètres -----------------------------------------------------------------------

def test_page_parametres_sans_historique(site):
    app, _, _, _, lea, _ = site
    page = texte(client_de(app, lea).get("/parametres"))
    for attendu in ("Lea", "lea@exemple.test", "Europe/Paris", "Après ton premier import",
                    "Se déconnecter", "Supprimer mon compte et mes données"):
        assert attendu in page, attendu
    assert "motdepasse" not in page


def test_changer_de_prenom_ou_pseudo(site):
    app, simule, _, _, lea, _ = site
    client = client_de(app, lea)
    assert "un prénom ou un pseudo suffit" in texte(client.post("/parametres/nom", data={"nom": " "}))
    # Pas unique : Léa peut s'appeler Tom, comme l'autre compte.
    assert client.post("/parametres/nom", data={"nom": "Tom"}).status_code == 302
    assert simule.base.utilisateurs[lea]["nom"] == "Tom"
    assert "Tom" in texte(client.get("/parametres"))


def test_changer_d_email_demande_le_mot_de_passe_et_deux_liens(site):
    app, _, comptes, _, lea, _ = site
    client = client_de(app, lea)
    reponse = client.post("/parametres/email", data={"email": "lea2@exemple.test", "mdp": "mauvais"})
    assert "Mot de passe incorrect." in texte(reponse) and not comptes.mails
    client.post("/parametres/email", data={"email": "lea2@exemple.test", "mdp": "motdepasse"})
    assert comptes.comptes[lea]["email"] == "lea@exemple.test"          # rien ne change avant les liens
    ancien, nouveau = [j for t, _, j in comptes.mails if t == "changement_email"]
    client.get(f"/confirmer?token_hash={ancien}&type=email_change")
    assert "Plus qu'un lien" in texte(client.post("/confirmer"))
    client.get(f"/confirmer?token_hash={nouveau}&type=email_change")
    assert client.post("/confirmer").headers["Location"] == "/parametres"
    assert comptes.comptes[lea]["email"] == "lea2@exemple.test"


def test_changer_de_mot_de_passe_garde_cet_appareil(site):
    app, _, comptes, _, lea, _ = site
    client, ailleurs = client_de(app, lea), client_de(app, lea)
    assert "Mot de passe incorrect." in texte(client.post("/parametres/mot-de-passe",
                                                          data={"mdp": "faux", "nouveau": "nouveau-mdp"}))
    reponse = client.post("/parametres/mot-de-passe", data={"mdp": "motdepasse", "nouveau": "nouveau-mdp"})
    assert reponse.headers["Location"] == "/parametres"
    assert comptes.comptes[lea]["mdp"] == "nouveau-mdp"
    assert client.get("/parametres").status_code == 200
    assert ailleurs.get("/parametres").status_code == 302


def test_changer_de_fuseau_demande_un_recalcul(site, monkeypatch):
    from app.imports import ouvrier

    reveils = []
    monkeypatch.setattr(ouvrier, "signaler", lambda: reveils.append(1))
    app, simule, _, _, lea, _ = site
    client = client_de(app, lea)
    client.post("/parametres/fuseau", data={"fuseau": "America/Montreal"})
    assert simule.base.utilisateurs[lea]["fuseau"] == "America/Montreal"
    assert simule.base.utilisateurs[lea]["recalcul_demande"] and reveils
    assert client.post("/parametres/fuseau", data={"fuseau": "Nulle/Part"}).status_code == 400


# Envoi d'un export -------------------------------------------------------------------

@pytest.fixture
def sans_ouvrier(monkeypatch):
    from app.imports import ouvrier

    monkeypatch.setattr(ouvrier, "signaler", lambda: None)


def autoriser(client, extension="xlsx"):
    return client.post("/envoi/autorisation", json={"extension": extension}).get_json()


def lancer(client, *fichiers, **autres):
    corps = {"fichiers": [{"fichier": f, "nom_fichier": f"mon_export.{f.rsplit('.', 1)[1]}"} for f in fichiers]}
    return client.post("/envoi/lancer", json={**corps, **autres})


def test_envoi_dans_le_dossier_du_compte(site, sans_ouvrier):
    app, simule, _, autorisations, lea, _ = site
    client = client_de(app, lea)
    reponse = autoriser(client)
    (espace, chemin), = autorisations.autorisations
    assert espace == ESPACE_EXPORTS
    assert re.fullmatch(rf"{lea}/[0-9a-f-]{{36}}\.xlsx", chemin)
    assert reponse["adresse"].endswith(f"{chemin}?token=jeton")
    assert reponse["fichier"] == chemin.split("/")[1]   # l'identifiant du compte ne va pas au navigateur
    assert lancer(client, reponse["fichier"]).get_json() == {"ok": True}
    imp, = simule.base.imports.values()
    assert (imp["utilisateur_id"], imp["chemin_export"], imp["nom_fichier"]) == (lea, chemin, "mon_export.xlsx")
    assert imp["plateforme"] == "deezer"
    assert client.get("/envoi/suivi").get_json()["texte"] == "Dans la file d'attente"
    # Une autorisation ne sert qu'une fois.
    assert lancer(client, reponse["fichier"]).status_code == 400


def test_plusieurs_fichiers_un_import_chacun(site, sans_ouvrier):
    app, simule, _, autorisations, lea, _ = site
    client = client_de(app, lea)
    deezer = autoriser(client, "xlsx")["fichier"]
    spotify_zip = autoriser(client, "zip")["fichier"]
    spotify_json = autoriser(client, "json")["fichier"]
    assert lancer(client, deezer, spotify_zip, spotify_json).get_json() == {"ok": True}
    imports = sorted(simule.base.imports.values(), key=lambda i: i["cree_le"])
    assert [(i["plateforme"], i["chemin_export"].rsplit(".", 1)[1]) for i in imports] == [
        ("deezer", "xlsx"), ("spotify", "zip"), ("spotify", "json")]
    assert all(i["chemin_export"].startswith(f"{lea}/") for i in imports)
    assert client.get("/envoi/suivi").get_json()["texte"] == "Fichier 1 sur 3 : Dans la file d'attente"


def test_plateforme_devinee_par_le_navigateur_seulement_si_possible(site, sans_ouvrier):
    """Lot 4b : .zip et .json peuvent venir de Google. Le navigateur propose, pour l'affichage
    pendant l'attente ; le serveur tranche à la lecture, d'après le contenu."""
    app, simule, _, _, lea, _ = site
    client = client_de(app, lea)
    html, zip_google, json_spotify, xlsx, zip_bizarre = (
        autoriser(client, e)["fichier"] for e in ("html", "zip", "json", "xlsx", "zip"))
    corps = {"fichiers": [
        {"fichier": html, "nom_fichier": "watch-history.html"},
        {"fichier": zip_google, "nom_fichier": "takeout.zip", "plateforme": "youtube"},
        {"fichier": json_spotify, "nom_fichier": "a.json", "plateforme": "spotify"},
        {"fichier": xlsx, "nom_fichier": "deezer.xlsx", "plateforme": "youtube"},     # impossible
        {"fichier": zip_bizarre, "nom_fichier": "b.zip", "plateforme": "deezer"},     # impossible
    ]}
    assert client.post("/envoi/lancer", json=corps).get_json() == {"ok": True}
    imports = sorted(simule.base.imports.values(), key=lambda i: i["cree_le"])
    assert [i["plateforme"] for i in imports] == ["youtube", "youtube", "spotify", "deezer", "spotify"]


def test_plateforme_devinee_bizarre_refusee_sans_planter(site, sans_ouvrier):
    app, simule, _, _, lea, _ = site
    client = client_de(app, lea)
    fichier = autoriser(client, "zip")["fichier"]
    corps = {"fichiers": [{"fichier": fichier, "nom_fichier": "a.zip", "plateforme": ["youtube"]}]}
    assert client.post("/envoi/lancer", json=corps).get_json() == {"ok": True}
    imp, = simule.base.imports.values()
    assert imp["plateforme"] == "spotify"   # valeur par défaut : le contenu tranchera à la lecture


@pytest.mark.parametrize("extension", ["htm", "exe", "pdf", "", None, "../xlsx", "xlsx/../x"])
def test_extension_inconnue_refusee(site, sans_ouvrier, extension):
    app, _, _, autorisations, lea, _ = site
    client = client_de(app, lea)
    assert client.post("/envoi/autorisation", json={"extension": extension}).status_code == 400
    assert not autorisations.autorisations


def test_seul_un_fichier_autorise_dans_cette_session_peut_etre_importe(site, sans_ouvrier):
    app, simule, _, _, lea, tom = site
    client_lea, client_tom = client_de(app, lea), client_de(app, tom)
    fichier_tom = autoriser(client_tom)["fichier"]
    fichier_lea = autoriser(client_lea)["fichier"]
    assert lancer(client_lea, fichier_tom).status_code == 400
    assert lancer(client_lea, "../" + fichier_lea).status_code == 400
    assert lancer(client_lea, fichier_lea, fichier_lea).status_code == 400       # deux fois le même
    assert lancer(client_lea, fichier_lea, fichier_tom).status_code == 400       # un seul mauvais : rien
    assert not simule.base.imports
    assert lancer(client_lea, fichier_lea).status_code == 200


def test_dix_fichiers_au_plus_par_envoi(site, sans_ouvrier):
    app, simule, _, _, lea, _ = site
    app.extensions["limiteurs"]["envoi"].essayer = lambda *_: True
    client = client_de(app, lea)
    fichiers = [autoriser(client)["fichier"] for _ in range(11)]
    assert lancer(client, *fichiers).status_code == 400
    assert lancer(client, fichiers[0]).status_code == 400   # seules les 10 dernières autorisations comptent
    assert lancer(client, *fichiers[1:]).status_code == 200
    assert len(simule.base.imports) == 10


def test_envoi_en_json_seulement(site, sans_ouvrier):
    client = client_de(site[0], site[4])
    assert client.post("/envoi/autorisation", data={"x": "1"}).status_code == 415
    autoriser(client)
    for contenu in ("{pas du json", "[1, 2]", "null", '{"fichiers": []}', '{"fichiers": "x"}',
                    '{"fichiers": [1]}', '{"fichiers": [{"fichier": 3}]}'):
        assert client.post("/envoi/lancer", data=contenu, content_type="application/json").status_code == 400


def test_faux_export_seulement_avec_les_outils_de_dev(site, sans_ouvrier):
    app, simule, _, _, lea, _ = site
    client = client_de(app, lea)
    lancer(client, autoriser(client)["fichier"], faux_export=True)
    assert not simule.magasin.tables.get("artistes")


def test_suivi_de_plusieurs_fichiers():
    from app.envoi import etat_envoi

    def imp(statut, etape=None, erreur=None, nom="a.zip"):
        return {"statut": statut, "etape": etape, "erreur": erreur, "nom_fichier": nom, "avancement": {}}

    en_cours = etat_envoi([imp("termine"), imp("en_cours", "catalogue"), imp("en_attente")])
    assert en_cours["statut"] == "en_cours"
    assert en_cours["texte"] == "Fichier 2 sur 3 : Reconnaissance des sons"
    # Un fichier en erreur, les autres passés : c'est prêt, avec l'erreur du fichier concerné.
    fin = etat_envoi([imp("termine"), imp("erreur", erreur="Ce fichier ne ressemble pas à un export Spotify.",
                                           nom="photo.zip")])
    assert (fin["statut"], fin["texte"]) == ("termine", "C'est prêt !")
    assert fin["erreur"] == "« photo.zip » : Ce fichier ne ressemble pas à un export Spotify."
    assert etat_envoi([imp("erreur", erreur="x"), imp("erreur", erreur="y")])["statut"] == "erreur"
    assert etat_envoi([imp("termine")])["texte"] == "C'est prêt !"


# Un utilisateur ne peut rien atteindre d'un autre --------------------------------------

def test_lea_ne_voit_ni_ne_retire_les_imports_de_tom(site, sans_ouvrier):
    app, simule, _, _, lea, tom = site
    import_tom = simule.base.creer_import(f"{tom}/a.xlsx", utilisateur=tom, nom_fichier="export_de_tom.xlsx")
    client = client_de(app, lea)
    assert "export_de_tom" not in texte(client.get("/parametres/imports"))
    assert client.post("/parametres/imports/retirer", data={"import_id": import_tom}).status_code == 404
    assert import_tom in simule.base.imports
    with client.session_transaction() as session:
        session["envoi_imports"] = [import_tom]     # même en forçant son numéro dans la session
    assert client.get("/envoi/suivi").status_code == 404


def test_session_modifiee_refusee(site):
    """Un cookie de session modifié (signature invalide) ne connecte personne."""
    app, _, _, _, lea, _ = site
    client = client_de(app, lea)
    cookie = client.get_cookie("session")
    client.set_cookie("session", cookie.value[:-3] + "abc")
    assert client.get("/parametres").status_code == 302


def test_stats_de_chacun(site_importe_pour_lea):
    app, lea, tom = site_importe_pour_lea
    assert f"2{ESP}h{ESP}22" in texte(client_de(app, lea).get("/stats"))
    assert client_de(app, tom).get("/stats").headers["Location"] == "/importer"


@pytest.fixture
def site_importe_pour_lea():
    """Le faux export importé pour Léa (comme test_pages_stats), Tom sans rien."""
    from test_import_reprise import Site
    from test_pages_stats import SourceMemoire

    simule = Site()
    simule.envoyer()
    traiter_suivants(simule.base, simule.stockage, simule.magasin, **REGLAGES)
    app, _, comptes, _ = creer_site(simule)
    comptes.comptes[UTILISATEUR] = {"email": "lea@exemple.test", "mdp": "motdepasse", "confirme": True,
                                    "email_attente": None}
    tom = comptes.creer("Tom", "tom@exemple.test")
    app.extensions["source_stats"] = SourceMemoire(simule)
    return app, UTILISATEUR, tom


# Mes imports et retrait ---------------------------------------------------------------

def test_mes_imports(site_importe_pour_lea):
    app, lea, _ = site_importe_pour_lea
    page = texte(client_de(app, lea).get("/parametres/imports"))
    assert "Deezer" in page and "Retirer l'import Deezer" in page
    assert re.search(r"Du \d\d/\d\d/\d{4} au \d\d/\d\d/\d{4} – importé le 09/12/2026", page)
    assert "ne compte pas les écoutes deux fois" in page


def test_retirer_un_import(site_importe_pour_lea, sans_ouvrier):
    app, lea, _ = site_importe_pour_lea
    simule = app.extensions["base"]
    import_id, = simule.imports
    client = client_de(app, lea)
    reponse = client.post("/parametres/imports/retirer", data={"import_id": import_id})
    assert reponse.headers["Location"] == "/parametres/imports"
    assert not simule.imports and simule.utilisateurs[lea]["recalcul_demande"]
    assert "Mise à jour en cours" in texte(client.get("/parametres/imports"))


# Suppression du compte -------------------------------------------------------------------

def test_suppression_du_compte_efface_tout(site_importe_pour_lea):
    app, lea, tom = site_importe_pour_lea
    base, stockage, comptes = app.extensions["base"], app.extensions["stockage"], app.extensions["comptes"]
    # Un envoi abandonné et un historique de Tom, qui doit rester.
    stockage.fichiers[(ESPACE_EXPORTS, f"{lea}/abandonne.xlsx")] = b"x"
    stockage.fichiers[(ESPACE_HISTORIQUES, f"{tom}/historique.parquet")] = b"x"
    client = client_de(app, lea)
    assert "Mot de passe incorrect." in texte(client.post("/parametres/supprimer", data={"mdp": "faux"}))
    assert lea in comptes.comptes

    reponse = client.post("/parametres/supprimer", data={"mdp": "motdepasse"})
    assert reponse.headers["Location"] == "/"
    assert lea not in comptes.comptes and lea not in base.utilisateurs
    assert not any(lea in chemin for _, chemin in stockage.fichiers)
    assert lea not in base.resumes and lea not in base.classements
    assert not [i for i in base.imports.values() if i["utilisateur_id"] == lea]
    assert (ESPACE_HISTORIQUES, f"{tom}/historique.parquet") in stockage.fichiers
    assert tom in comptes.comptes
    assert client.get("/parametres").status_code == 302


# Sécurité commune -----------------------------------------------------------------------

def test_formulaire_sans_jeton_csrf_refuse():
    app, _, comptes, _ = creer_site(WTF_CSRF_ENABLED=True)
    comptes.creer("Lea", "lea@exemple.test")
    client = app.test_client()
    assert client.post("/connexion", data={"email": "lea@exemple.test", "mdp": "motdepasse"}).status_code == 400
    page = client.get("/connexion").get_data(as_text=True)
    jeton = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    reponse = client.post("/connexion", data={"email": "lea@exemple.test", "mdp": "motdepasse", "csrf_token": jeton})
    assert reponse.headers["Location"] == "/stats"


def test_cookie_de_session_protege(site):
    app = site[0]
    client = client_de(app)
    reponse = client.post("/connexion", data={"email": "lea@exemple.test", "mdp": "motdepasse"})
    cookie = reponse.headers["Set-Cookie"]
    for drapeau in ("Secure", "HttpOnly", "SameSite=Lax", "Expires="):
        assert drapeau in cookie, drapeau


def test_en_tetes_de_securite():
    reponse = create_app({"TESTING": True, "SECRET_KEY": "x", "SUPABASE_URL": "https://projet.supabase.co"}
                         ).test_client().get("/")
    csp = reponse.headers["Content-Security-Policy"]
    assert "script-src 'self';" in csp and "unsafe-inline" not in csp.split("style-src-attr")[0]
    assert "frame-ancestors 'none'" in csp and "form-action 'self'" in csp
    assert "connect-src 'self' https://projet.supabase.co" in csp
    for source in ("https://coverartarchive.org", "https://archive.org", "https://*.archive.org", "https://i.scdn.co",
                   "https://*.dzcdn.net"):
        assert source in csp
    assert reponse.headers["X-Content-Type-Options"] == "nosniff"
    assert reponse.headers["X-Frame-Options"] == "DENY"
    assert reponse.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert reponse.headers["Cache-Control"] == "private, no-store"


def test_aucun_script_dans_les_pages():
    """Seuls nos fichiers .js tournent (CSP script-src 'self') : aucun script écrit dans une page.

    Seule exception : un bloc de données JSON (type="application/json"), que le navigateur
    n'exécute jamais (données de la course des artistes, lot 5a). Rien d'autre dans sa balise."""
    from pathlib import Path

    for gabarit in (Path(__file__).parent.parent / "app" / "templates").rglob("*.html"):
        html = gabarit.read_text(encoding="utf-8")
        for balise in re.findall(r"<script(?![^>]*\bsrc=)[^>]*>", html):
            assert re.fullmatch(r'<script type="application/json"( class="[a-z_-]+")?>', balise), \
                (gabarit.name, balise)
        assert not re.search(r"\son[a-z]+=", html), gabarit.name


def test_retour_sur_importer_pendant_un_import_reprend_le_suivi(site):
    app, simule, _, _, lea, _ = site
    client = client_de(app, lea)
    assert client.get("/importer").status_code == 200
    imp = simule.base.ajouter_import(lea, "deezer", f"{lea}/export.xlsx", "export.xlsx")
    with client.session_transaction() as session:
        session["envoi_imports"] = [imp["id"]]
    reponse = client.get("/importer")   # la page Traitement prend la suite (lot 6)
    assert reponse.status_code == 302 and reponse.headers["Location"].endswith("/importer/traitement")
    assert "data-reprendre" in client.get("/parametres/imports").get_data(as_text=True)
    simule.base.imports[imp["id"]]["statut"] = "termine"
    assert client.get("/importer").status_code == 200
