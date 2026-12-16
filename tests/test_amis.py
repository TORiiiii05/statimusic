"""Amis (lot 7) : invitations, demandes, accès au profil d'un ami, partage.

Léa a le faux export Deezer, Tom un compte sans import, Inès n'est l'amie de personne.
Base simulée (tests/comptes_faux.py) : aucune vraie donnée. Valeurs attendues :
tests/donnees/deezer_test_attendu.md.
"""

import re
from datetime import date

import pytest

from app.amis import regles
from app.envoi import preparer_faux_export
from app.imports.traitement import traiter_suivants
from app.stats import filtres
from app.stats.filtres import Filtres
from comptes_faux import creer_site
from test_comptes import client_de
from test_details import CacheFiches
from test_filtres import CacheMemoire
from test_import_reprise import EXPORTS, EXTENSIONS
from test_pages_stats import SourceMemoire, texte_de


class Monde:
    """Le site, ses trois comptes, et un navigateur par compte."""

    def __init__(self):
        self.app, self.simule, self.comptes, _ = creer_site()
        self.base, self.amis = self.simule.base, self.app.extensions["amis"]
        self.lea = self.comptes.creer("Léa", "lea@exemple.test")
        self.tom = self.comptes.creer("Tom", "tom@exemple.test")
        self.ines = self.comptes.creer("Inès", "ines@exemple.test")
        preparer_faux_export(self.simule.magasin)
        self.importer(self.lea)
        self.app.extensions.update(
            source_stats=SourceMemoire(self.simule), cache_filtres=CacheMemoire(self.simule),
            cache_fiches=CacheFiches(self.simule),
            cache_recaps=CacheMemoire(self.simule, filtres.PREFIXE_RECAP, filtres.RECAPS_GARDES))

    def importer(self, uid, plateforme="deezer"):
        chemin = f"{uid}/export{EXTENSIONS[plateforme]}"
        self.simule.stockage.fichiers[("exports", chemin)] = EXPORTS[plateforme].read_bytes()
        self.base.ajouter_import(uid, plateforme, chemin, f"export{EXTENSIONS[plateforme]}")
        traiter_suivants(self.base, self.simule.stockage, self.simule.magasin, taille_morceau=10)

    def client(self, uid=None):
        return client_de(self.app, uid)

    def lien(self, uid):
        return f"/invitation/{self.amis.code(uid)}"

    def lier(self, a, b):
        """a et b amis ; renvoie l'adresse du profil."""
        self.amis.devenir_amis(a, b)
        return f"/amis/{self.amis.avec(a, b)['id']}"

    def filtrer(self, uid, choix):
        self.base.utilisateurs[uid]["filtres"] = choix.en_json()


@pytest.fixture
def monde():
    return Monde()


def lire(reponse):
    return texte_de(reponse.get_data(as_text=True))


# Règles ----------------------------------------------------------------------------

@pytest.mark.parametrize("nom,attendu", [("Léa", "de Léa"), ("Inès", "d'Inès"), ("Élodie", "d'Élodie"),
                                         ("Hugo", "de Hugo"), ("42", "de 42")])
def test_de_ou_d_apostrophe(nom, attendu):
    assert regles.de(nom) == attendu


def test_code_long_et_jamais_le_meme():
    codes = {regles.nouveau_code() for _ in range(100)}
    assert len(codes) == 100 and all(len(c) >= 20 for c in codes)


# Invitation ------------------------------------------------------------------------

def test_ouvrir_le_lien_ne_cree_rien_le_bouton_oui(monde):
    client = monde.client(monde.tom)
    page = client.get(monde.lien(monde.lea))
    assert "Léa t'invite" in lire(page) and "vous verrez toutes les stats l'un de l'autre" in lire(page)
    assert page.headers["X-Robots-Tag"] == "noindex"
    assert not monde.amis.lignes
    for _ in range(2):   # double clic : une seule amitié
        assert client.post(monde.lien(monde.lea)).headers["Location"] == "/amis"
    assert len(monde.amis.lignes) == 1
    assert "Léa" in lire(client.get("/amis")) and "Tom" in lire(monde.client(monde.lea).get("/amis"))
    assert "Vous êtes déjà amis" in lire(client.get(monde.lien(monde.lea)))


def test_son_propre_lien_et_lien_inconnu(monde):
    client = monde.client(monde.lea)
    assert "C'est ton propre lien" in lire(client.get(monde.lien(monde.lea)))
    client.post(monde.lien(monde.lea))
    assert not monde.amis.lignes
    for code in ("x", "a" * 22, "a" * 200):
        reponse = client.get(f"/invitation/{code}")
        assert reponse.status_code == 404 and "Cette invitation n'existe plus" in lire(reponse)


def test_invitation_sans_compte_puis_connexion(monde):
    client = monde.client()
    page = lire(client.get(monde.lien(monde.lea)))
    assert "J'ai un compte" in page and "Pas encore de compte" in page and "Devenir amis" not in page
    assert client.post(monde.lien(monde.lea)).status_code == 401
    reponse = client.post("/connexion", data={"email": "tom@exemple.test", "mdp": "motdepasse"})
    assert reponse.headers["Location"] == monde.lien(monde.lea)
    assert not monde.amis.lignes


def test_invitation_puis_inscription(monde):
    client = monde.client()
    client.get(monde.lien(monde.lea))
    client.post("/inscription", data={"nom": "Max", "email": "max@exemple.test", "mdp": "motdepasse",
                                      "fuseau": "Europe/Paris"})
    assert "rouvre ensuite son lien" in lire(client.get("/inscription/mail"))
    client.get(f"/confirmer?token_hash={monde.comptes.dernier_jeton('confirmation')}&type=email")
    assert client.post("/confirmer").headers["Location"] == monde.lien(monde.lea)


def test_trop_de_pages_d_invitation(monde):
    client = monde.client()
    codes = [client.get("/invitation/" + "a" * 22).status_code for _ in range(61)]
    assert codes[:60] == [404] * 60 and codes[60] == 429


# Demandes (envoyées depuis le salon au lot 8) ----------------------------------------

def test_seul_le_destinataire_repond_a_une_demande(monde):
    demande = monde.amis._ajouter(monde.tom, monde.lea, "demande")
    assert "Demandes reçues 1" in lire(monde.client(monde.lea).get("/amis"))
    assert "Demandes reçues" not in lire(monde.client(monde.tom).get("/amis"))
    assert monde.client(monde.tom).get(f"/amis/{demande}").status_code == 404   # pas encore amis
    for intrus in (monde.tom, monde.ines):
        assert monde.client(intrus).post("/amis/accepter", data={"amitie": demande}).status_code == 404
    monde.client(monde.lea).post("/amis/accepter", data={"amitie": demande})
    assert monde.client(monde.tom).get(f"/amis/{demande}").status_code == 200

    autre = monde.amis._ajouter(monde.ines, monde.lea, "demande")
    monde.client(monde.lea).post("/amis/refuser", data={"amitie": autre})
    assert autre not in monde.amis.lignes


def test_le_lien_accepte_une_demande_en_attente(monde):
    demande = monde.amis._ajouter(monde.lea, monde.tom, "demande")
    monde.client(monde.tom).post(monde.lien(monde.lea))
    assert monde.amis.lignes[demande]["statut"] == "ami" and len(monde.amis.lignes) == 1


# Profil : qui voit quoi ----------------------------------------------------------------

def adresses(monde, profil):
    """Toutes les pages du profil, prises dans la liste des pages du site."""
    artiste = next(c["element_id"] for c in monde.base.classements[monde.lea]
                   if c["categorie"] == "artiste" and c["rang"] == 1)
    valeurs = {"categorie": "sons", "periode": "2025", "type_": "artiste", "element": artiste}
    amitie = profil.rsplit("/", 1)[1]
    with monde.app.test_request_context():
        from flask import url_for
        regles_ami = [r for r in monde.app.url_map.iter_rules() if r.endpoint.startswith("ami.")]
        assert len(regles_ami) == 12
        return [url_for(r.endpoint, amitie=amitie, **{a: valeurs[a] for a in r.arguments if a != "amitie"})
                for r in regles_ami]


def test_toutes_les_pages_ouvertes_a_l_ami_seulement(monde):
    profil = monde.lier(monde.tom, monde.lea)
    for adresse in adresses(monde, profil):
        assert monde.client(monde.tom).get(adresse).status_code in (200, 302), adresse
        assert monde.client(monde.ines).get(adresse).status_code == 404, adresse
        visiteur = monde.client().get(adresse)
        if adresse.endswith("/etat"):   # demandée par un script : 401, pas retenue comme page de retour
            assert visiteur.status_code == 401, adresse
        else:
            assert visiteur.headers["Location"] == "/connexion", adresse
    filtres.CALCULS.attendre()
    assert monde.client(monde.tom).get("/amis/pas-un-numero").status_code == 404


def test_ami_retire_ne_voit_plus_rien_et_ne_peut_pas_revenir(monde):
    ancien_lien = monde.lien(monde.lea)
    profil = monde.lier(monde.tom, monde.lea)
    amitie = profil.rsplit("/", 1)[1]
    assert monde.client(monde.ines).post("/amis/retirer", data={"amitie": amitie}).status_code == 404
    assert monde.lien(monde.lea) == ancien_lien
    reponse = monde.client(monde.lea).post("/amis/retirer", data={"amitie": amitie})
    assert reponse.headers["Location"] == "/amis"
    tom = monde.client(monde.tom)
    for adresse in adresses(monde, profil):
        assert tom.get(adresse).status_code == 404, adresse
    assert tom.post(ancien_lien).status_code == 404 and not monde.amis.lignes
    assert monde.lien(monde.lea) != ancien_lien


def test_partage_coupe_rien_n_est_montre(monde):
    profil = monde.lier(monde.tom, monde.lea)
    lea, tom = monde.client(monde.lea), monde.client(monde.tom)
    assert 'aria-checked="true"' in lea.get("/parametres").get_data(as_text=True)
    lea.post("/parametres/partage", data={"partage": "0"})
    assert 'aria-checked="false"' in lea.get("/parametres").get_data(as_text=True)
    for adresse in adresses(monde, profil):
        reponse = tom.get(adresse)
        if adresse.endswith("/etat"):
            assert reponse.status_code == 403, adresse
        else:
            assert "Léa garde ses stats pour soi." in lire(reponse), adresse
            assert "Lune Rousse" not in lire(reponse), adresse
    assert "Stats non partagées" in lire(tom.get("/amis"))
    # Pas de donnant-donnant : Léa voit toujours le profil de Tom (sans import ici).
    assert "Tom n'a encore rien importé." in lire(lea.get(profil))
    lea.post("/parametres/partage", data={"partage": "1"})
    assert "Lune Rousse" in lire(tom.get(profil))


def test_partage_coupe_avant_le_premier_import(monde):
    profil = monde.lier(monde.lea, monde.tom)
    tom = monde.client(monde.tom)
    page = tom.get("/parametres").get_data(as_text=True)
    assert 'role="switch"' in page and "Après ton premier import" in page
    tom.post("/parametres/partage", data={"partage": "0"})
    monde.importer(monde.tom)
    assert "Tom garde ses stats pour soi." in lire(monde.client(monde.lea).get(profil))


def test_deconnexion_pendant_l_attente_ramene_aux_stats(monde):
    client = monde.client()
    client.get("/stats")
    assert client.get("/stats/filtre/etat").status_code == 401
    reponse = client.post("/connexion", data={"email": "lea@exemple.test", "mdp": "motdepasse"})
    assert reponse.headers["Location"] == "/stats"


def test_profil_mêmes_chiffres_que_ses_stats(monde):
    profil = monde.lier(monde.tom, monde.lea)
    siennes = monde.client(monde.lea).get("/stats").get_data(as_text=True)
    page = monde.client(monde.tom).get(profil).get_data(as_text=True)
    chiffres = r'resume__chiffre">([^<]+)<'
    assert re.findall(chiffres, page) == re.findall(chiffres, siennes) != []
    texte = texte_de(page)
    assert "Léa" in texte and "son heure" in texte and "ton heure" not in texte
    assert "lea@exemple.test" not in page and monde.lea not in page and "export.xlsx" not in page
    # Tous les liens de stats du contenu restent chez Léa.
    contenu = page[page.index("<main"):page.index("</main>")]
    assert not re.search(r'href="/stats', contenu) and f'href="{profil}/top/artistes"' in contenu


def test_textes_des_pages_d_un_ami(monde):
    profil = monde.lier(monde.tom, monde.lea)
    tom = monde.client(monde.tom)
    artiste = next(a for a in adresses(monde, profil) if re.search(r"/artiste/\d+$", a))
    html = tom.get(artiste).get_data(as_text=True)
    assert "#1 des artistes de Léa – 1 h 13" in texte_de(html) and "début de son historique" in texte_de(html)
    assert "Top complet de Léa" in lire(tom.get(f"{profil}/top/sons"))
    assert "Le récap de Léa" in lire(tom.get(f"{profil}/recap/2025"))
    for adresse in (artiste, f"{profil}/top/sons", f"{profil}/recap/2025", f"{profil}/skips/sons"):
        page = tom.get(adresse).get_data(as_text=True)
        assert not re.search(r'href="/stats', page[page.index("<main"):page.index("</main>")]), adresse


def test_profil_selon_les_filtres_de_celui_qui_regarde(monde):
    profil = monde.lier(monde.tom, monde.lea)
    monde.filtrer(monde.tom, Filtres(unite="ecoutes", plateformes=("spotify",)))
    tom = monde.client(monde.tom)
    page = tom.get(profil).get_data(as_text=True)
    assert f'data-attente="{profil}/filtre/etat"' in page
    filtres.CALCULS.attendre()
    assert tom.get(f"{profil}/filtre/etat").get_json() == {"etat": "pret"}
    texte = lire(tom.get(profil))
    # Léa n'a pas Spotify : toutes ses plateformes, et le rappel le dit.
    assert "en écoutes – toutes plateformes" in texte
    attendu = monde.base.resumes[monde.lea]["nb_ecoutes"]
    assert f"{attendu}" in re.search(r"écoutes\s+(\d+)", texte).group(1)
    # Les filtres de Léa ne changent pas.
    assert "en heures" in lire(monde.client(monde.lea).get("/stats"))


def test_fuseau_et_historique_de_l_ami_pas_les_siens(monde):
    """Léa (Deezer, Paris) vue par Tom (Spotify, Montréal), et l'inverse."""
    profil = monde.lier(monde.tom, monde.lea)
    monde.base.utilisateurs[monde.tom]["fuseau"] = "America/Montreal"
    monde.importer(monde.tom, "spotify")
    tom, lea = monde.client(monde.tom), monde.client(monde.lea)
    # Artistes de chacun : Ciel, Mon Mari seulement chez Léa, Orage Doux seulement chez Tom.
    vu_par_tom, vu_par_lea = lire(tom.get(f"{profil}/top/artistes")), lire(lea.get(f"{profil}/top/artistes"))
    assert "Ciel, Mon Mari" in vu_par_tom and "Orage Doux" not in vu_par_tom
    assert "Orage Doux" in vu_par_lea and "Ciel, Mon Mari" not in vu_par_lea

    # Le 29/03/2025 à Paris : 3 écoutes valides (deezer_test_attendu.md). À Montréal, la première
    # (28/03 à 23:10 UTC) tomberait la veille.
    monde.filtrer(monde.tom, Filtres("dates", date(2025, 3, 29), date(2025, 3, 29), "ecoutes"))
    tom.get(profil)
    filtres.CALCULS.attendre()
    chiffres = re.findall(r'resume__chiffre">([^<]+)<', tom.get(profil).get_data(as_text=True))
    assert chiffres[0] == "3"


def test_filtres_ramenent_au_profil(monde):
    profil = monde.lier(monde.tom, monde.lea)
    reponse = monde.client(monde.tom).post("/parametres/filtres", data={
        "periode": "annee", "unite": "temps", "retour": f"{profil}/top/sons"})
    assert reponse.headers["Location"] == f"{profil}/top/sons"
    reponse = monde.client(monde.tom).post("/parametres/filtres", data={"periode": "tout", "retour": "/amis/../x"})
    assert reponse.headers["Location"] == "/stats"


def test_recherche_reste_sur_son_propre_historique(monde):
    monde.lier(monde.tom, monde.lea)
    assert monde.client(monde.tom).post("/stats/recherche", json={"texte": "lune"}).get_json() == {"resultats": []}


def test_suppression_du_compte_efface_amities_et_lien(monde):
    profil = monde.lier(monde.tom, monde.lea)
    lien = monde.lien(monde.lea)
    monde.client(monde.lea).post("/parametres/supprimer", data={"mdp": "motdepasse"})
    assert not monde.amis.lignes and monde.lea not in monde.amis.codes
    tom = monde.client(monde.tom)
    assert tom.get(profil).status_code == 404 and tom.get(lien).status_code == 404
    assert "Personne pour l'instant" in lire(tom.get("/amis"))


def test_nom_piege_affiche_en_texte_brut(monde):
    monde.base.utilisateurs[monde.lea]["nom"] = "<b>Léa</b>"
    profil = monde.lier(monde.tom, monde.lea)
    for adresse in ("/amis", profil, f"{profil}/top/sons", monde.lien(monde.lea)):
        assert "<b>Léa" not in monde.client(monde.tom).get(adresse).get_data(as_text=True)


@pytest.mark.parametrize("adresse", ["/amis/accepter", "/amis/refuser", "/amis/retirer", "/parametres/partage"])
def test_actions_reservees_aux_connectes(monde, adresse):
    assert monde.client().post(adresse).status_code == 401


def test_numero_d_amitie_mal_forme(monde):
    assert monde.client(monde.tom).post("/amis/retirer", data={"amitie": "1 or 1=1"}).status_code == 404
