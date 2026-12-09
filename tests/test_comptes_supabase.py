"""ComptesSupabase sans réseau : les demandes à Supabase Auth passent par un faux serveur."""

import httpx
import pytest
from supabase import create_client
from supabase.lib.client_options import SyncClientOptions

from app.comptes.regles import ErreurCompte
from app.comptes.supabase import ComptesSupabase

UID = "00000000-0000-4000-8000-000000000001"
SESSION = {"access_token": "jeton-a", "refresh_token": "jeton-r", "token_type": "bearer",
           "expires_in": 3600, "expires_at": 9_999_999_999,
           "user": {"id": UID, "aud": "authenticated", "app_metadata": {}, "user_metadata": {},
                    "created_at": "2026-12-10T00:00:00Z"}}


@pytest.fixture
def comptes():
    demandes = []

    def repondre(requete):
        demandes.append((requete.method, requete.url.path, dict(requete.url.params)))
        if requete.url.path.endswith("/token"):
            corps = requete.read().decode()
            if "mauvais" in corps:
                return httpx.Response(400, json={"error_code": "invalid_credentials", "msg": "x"})
            return httpx.Response(200, json=SESSION)
        if requete.url.path.endswith("/logout"):
            return httpx.Response(204)
        return httpx.Response(404, json={})

    transport = httpx.MockTransport(repondre)
    objet = ComptesSupabase(None, "https://exemple.supabase.co", "cle-publique")
    objet._visiteur = lambda: create_client(
        "https://exemple.supabase.co", "cle-publique",
        options=SyncClientOptions(persist_session=False, auto_refresh_token=False,
                                  httpx_client=httpx.Client(transport=transport)))
    return objet, demandes, transport


def test_session_supabase_fermee_apres_la_connexion(comptes, monkeypatch):
    objet, demandes, transport = comptes
    import supabase_auth._sync.gotrue_base_api as api

    # Le client Auth crée son propre client HTTP : il passe lui aussi par le faux serveur.
    origine = api.SyncGoTrueBaseAPI.__init__

    def avec_faux_serveur(self, *args, **kwargs):
        kwargs["http_client"] = httpx.Client(transport=transport)
        origine(self, *args, **kwargs)

    monkeypatch.setattr(api.SyncGoTrueBaseAPI, "__init__", avec_faux_serveur)
    assert objet.verifier_mdp("lea@exemple.test", "motdepasse") == UID
    chemins = [(m, c) for m, c, _ in demandes]
    assert ("POST", "/auth/v1/token") in chemins
    assert ("POST", "/auth/v1/logout") in chemins                   # session fermée…
    assert [p for m, c, p in demandes if c.endswith("/logout")] == [{"scope": "local"}]   # …elle seule

    demandes.clear()
    with pytest.raises(ErreurCompte) as erreur:
        objet.verifier_mdp("lea@exemple.test", "mauvais")
    assert erreur.value.code == "identifiants_incorrects"
    assert not any(c.endswith("/logout") for _, c, _ in demandes)   # rien à fermer
