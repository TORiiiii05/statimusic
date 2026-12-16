"""Simulation de Supabase Auth et de la table utilisateurs, pour les tests.

Fait la même chose que app/comptes/supabase.py (ComptesSupabase), en mémoire :
aucune connexion à Supabase, aucune vraie donnée. Les « mails » envoyés sont
gardés dans `mails` pour que les tests cliquent sur leurs liens.
"""

import copy
import itertools

from app import create_app
from app.amis.regles import nouveau_code
from app.comptes.regles import ErreurCompte
from test_import_reprise import Site


class FauxComptes:
    def __init__(self, base):
        self.base = base                  # BaseMemoire : table utilisateurs partagée
        self.comptes = {}                 # uid → {email, mdp, confirme, email_attente}
        self.jetons = {}                  # jeton → (uid, type, détail)
        self.mails = []                   # (type, adresse, jeton)
        self._numeros = itertools.count(1)

    # Aide aux tests -----------------------------------------------------------

    def creer(self, nom, email, mdp="motdepasse", confirme=True, fuseau="Europe/Paris"):
        uid = f"00000000-0000-4000-8000-{next(self._numeros):012d}"
        self.comptes[uid] = {"email": email, "mdp": mdp, "confirme": confirme, "email_attente": None}
        self.base.utilisateurs[uid] = self.base.nouvel_utilisateur(uid, nom, fuseau)
        return uid

    def dernier_jeton(self, type_):
        return next(j for t, _, j in reversed(self.mails) if t == type_)

    def _envoyer(self, type_, adresse, uid, detail=None):
        jeton = f"jeton-{len(self.mails) + 1}"
        self.jetons[jeton] = (uid, type_, detail)
        self.mails.append((type_, adresse, jeton))

    def _uid_par_email(self, email):
        return next((u for u, c in self.comptes.items() if c["email"] == email), None)

    # Table utilisateurs ---------------------------------------------------------

    def utilisateur(self, uid):
        ligne = self.base.utilisateurs.get(uid)
        return copy.deepcopy(ligne) if ligne else None

    def modifier(self, uid, champs):
        self.base.utilisateurs[uid].update(champs)

    def deconnecter_partout(self, uid):
        self.base.utilisateurs[uid]["version_session"] += 1
        return self.base.utilisateurs[uid]["version_session"]

    # Supabase Auth ----------------------------------------------------------------

    def email(self, uid):
        return self.comptes.get(uid, {}).get("email")

    def inscrire(self, nom, email, mdp, fuseau):
        if self._uid_par_email(email):
            return    # comme Supabase : rien ne se passe, rien n'est dit
        uid = self.creer(nom, email, mdp, confirme=False, fuseau=fuseau)
        self._envoyer("confirmation", email, uid)

    def renvoyer_confirmation(self, email):
        uid = self._uid_par_email(email)
        if uid and not self.comptes[uid]["confirme"]:
            self._envoyer("confirmation", email, uid)

    def verifier_mdp(self, email, mdp):
        uid = self._uid_par_email(email)
        if not uid or self.comptes[uid]["mdp"] != mdp:
            raise ErreurCompte("identifiants_incorrects")
        if not self.comptes[uid]["confirme"]:
            raise ErreurCompte("email_non_confirme")
        return uid

    def _prendre(self, jeton, types):
        lien = self.jetons.pop(jeton, None)
        if lien is None or lien[1] not in types or lien[0] not in self.comptes:
            raise ErreurCompte("lien_invalide")
        return lien

    def confirmer(self, jeton, type_):
        uid, type_lien, detail = self._prendre(jeton, {"confirmation", "changement_email"})
        compte = self.comptes[uid]
        if type_lien == "confirmation":
            compte["confirme"] = True
            return uid
        compte["email_attente"]["liens"].discard(detail)
        if compte["email_attente"]["liens"]:
            return None
        compte["email"] = compte["email_attente"]["adresse"]
        compte["email_attente"] = None
        return uid

    def envoyer_lien_mdp(self, email):
        uid = self._uid_par_email(email)
        if uid:
            self._envoyer("recuperation", email, uid)

    def mdp_par_lien(self, jeton, mdp):
        uid, _, _ = self._prendre(jeton, {"recuperation"})
        if mdp == self.comptes[uid]["mdp"]:
            raise ErreurCompte("meme_mdp")
        self.comptes[uid]["mdp"] = mdp
        return uid

    def verifier_mdp_de(self, uid, mdp):
        if self.comptes.get(uid, {}).get("mdp") != mdp:
            raise ErreurCompte("mdp_incorrect", "mdp")

    def changer_mdp(self, uid, ancien, nouveau):
        self.verifier_mdp_de(uid, ancien)
        if nouveau == ancien:
            raise ErreurCompte("meme_mdp")
        self.comptes[uid]["mdp"] = nouveau

    def changer_email(self, uid, mdp, nouvel_email):
        self.verifier_mdp_de(uid, mdp)
        compte = self.comptes[uid]
        compte["email_attente"] = {"adresse": nouvel_email, "liens": {"ancienne", "nouvelle"}}
        self._envoyer("changement_email", compte["email"], uid, "ancienne")
        self._envoyer("changement_email", nouvel_email, uid, "nouvelle")

    def supprimer_compte(self, uid):
        # Comme la cascade de la base : sa ligne, ses imports et ses résultats partent avec lui.
        del self.comptes[uid]
        self.base.utilisateurs.pop(uid, None)
        self.base.effacer_tables(uid)


class FauxAmis:
    """Tables amis et invitations, en mémoire : mêmes règles que app/amis/supabase.py."""

    def __init__(self, base):
        self.base = base
        self.codes = {}                   # uid → code du lien
        self.lignes = {}                  # amitie_id → {id, demandeur, destinataire, statut, amis_depuis}
        self._numeros = itertools.count(1)
        base.faux_amis = self             # effacés avec le compte (BaseMemoire.effacer_tables)

    def code(self, uid):
        return self.codes.setdefault(uid, nouveau_code())

    def changer_code(self, uid):
        self.codes[uid] = nouveau_code()

    def _compte(self, uid):
        return {k: self.base.utilisateurs[uid][k] for k in ("id", "nom", "fuseau", "partage_amis")}

    def invitant(self, code):
        return next((self._compte(u) for u, c in self.codes.items() if c == code), None)

    def _vue(self, uid, l):
        autre = l["destinataire"] if l["demandeur"] == uid else l["demandeur"]
        return {"id": l["id"], "statut": l["statut"], "recue": l["destinataire"] == uid,
                "amis_depuis": l["amis_depuis"], "ami": self._compte(autre)}

    def amities(self, uid):
        lignes = [l for l in self.lignes.values() if uid in (l["demandeur"], l["destinataire"])]
        return [self._vue(uid, l) for l in sorted(lignes, key=lambda l: l["amis_depuis"] or "~", reverse=True)]

    def amitie(self, uid, amitie_id):
        return next((a for a in self.amities(uid) if a["id"] == amitie_id), None)

    def avec(self, uid, autre):
        return next((a for a in self.amities(uid) if a["ami"]["id"] == autre), None)

    def _ajouter(self, demandeur, destinataire, statut):
        amitie_id = f"{next(self._numeros):08x}-0000-4000-9000-000000000000"
        self.lignes[amitie_id] = {"id": amitie_id, "demandeur": demandeur, "destinataire": destinataire,
                                  "statut": statut,
                                  "amis_depuis": self.base._maintenant() if statut == "ami" else None}
        return amitie_id

    def devenir_amis(self, uid, invitant):
        existante = self.avec(uid, invitant)
        if existante is None:
            self._ajouter(uid, invitant, "ami")
        elif existante["statut"] == "demande":
            self.lignes[existante["id"]].update(statut="ami", amis_depuis=self.base._maintenant())

    def _demande_recue(self, uid, amitie_id):
        l = self.lignes.get(amitie_id)
        return l if l and l["destinataire"] == uid and l["statut"] == "demande" else None

    def accepter(self, uid, amitie_id):
        l = self._demande_recue(uid, amitie_id)
        if l:
            l.update(statut="ami", amis_depuis=self.base._maintenant())
        return bool(l)

    def refuser(self, uid, amitie_id):
        return bool(self._demande_recue(uid, amitie_id) and self.lignes.pop(amitie_id))

    def retirer(self, uid, amitie_id):
        a = self.amitie(uid, amitie_id)
        return bool(a and a["statut"] == "ami" and self.lignes.pop(amitie_id))

    def effacer(self, uid):
        self.codes.pop(uid, None)
        self.lignes = {i: l for i, l in self.lignes.items() if uid not in (l["demandeur"], l["destinataire"])}


class FauxStockageSupabase:
    """Autorisations d'envoi seulement (create_signed_upload_url)."""

    def __init__(self):
        self.autorisations = []
        self.storage = self

    def from_(self, espace):
        self.espace = espace
        return self

    def create_signed_upload_url(self, chemin):
        self.autorisations.append((self.espace, chemin))
        return {"signed_url": f"https://stockage.exemple.test/{chemin}?token=jeton"}


def creer_site(site=None, **reglages):
    """Site Flask branché sur un site simulé : (application, site, comptes, autorisations)."""
    site = site or Site()
    comptes = FauxComptes(site.base)
    app = create_app({"TESTING": True, "SECRET_KEY": "cle-de-test", "WTF_CSRF_ENABLED": False, **reglages})
    autorisations = FauxStockageSupabase()
    app.extensions.update(comptes=comptes, amis=FauxAmis(site.base), base=site.base, stockage=site.stockage, magasin=site.magasin,
                          supabase_envoi=autorisations)
    return app, site, comptes, autorisations


def connecter(client, uid, version=1):
    """Ouvre une session comme après une connexion réussie."""
    with client.session_transaction() as session:
        session["uid"] = uid
        session["v"] = version
