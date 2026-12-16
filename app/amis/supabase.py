"""Tables amis et invitations, avec Supabase (clé secrète, serveur seulement).

Chaque lecture ou action sur une amitié passe par l'utilisateur connecté : une amitié dont il
ne fait pas partie est introuvable pour lui.
"""

from datetime import datetime, timezone

from postgrest.exceptions import APIError

from app.amis.regles import nouveau_code

DEJA_LA = "23505"   # ligne refusée par un index unique

_COLONNES = "id,demandeur,destinataire,statut,amis_depuis"


class AmisSupabase:
    def __init__(self, client):
        self.client = client

    # Lien d'invitation ------------------------------------------------------------

    def code(self, uid: str) -> str:
        """Code du lien de l'utilisateur, créé à la première demande."""
        for _ in range(2):
            lignes = self.client.table("invitations").select("code").eq("utilisateur_id", uid).execute().data
            if lignes:
                return lignes[0]["code"]
            # Deux pages ouvertes en même temps : la première ligne reste, l'autre la relit.
            self.client.table("invitations").upsert(
                {"utilisateur_id": uid, "code": nouveau_code()},
                on_conflict="utilisateur_id", ignore_duplicates=True).execute()
        raise RuntimeError("lien d'invitation introuvable")

    def changer_code(self, uid: str) -> None:
        self.client.table("invitations").upsert(
            {"utilisateur_id": uid, "code": nouveau_code(), "cree_le": _maintenant()},
            on_conflict="utilisateur_id").execute()

    def invitant(self, code: str) -> dict | None:
        """{id, nom} de la personne à qui appartient ce lien."""
        lignes = self.client.table("invitations").select("utilisateur_id").eq("code", code).execute().data
        if not lignes:
            return None
        return self._comptes([lignes[0]["utilisateur_id"]]).get(lignes[0]["utilisateur_id"])

    # Amitiés ----------------------------------------------------------------------

    def _comptes(self, ids: list[str]) -> dict[str, dict]:
        if not ids:
            return {}
        lignes = (self.client.table("utilisateurs").select("id,nom,fuseau,partage_amis")
                  .in_("id", ids).execute().data)
        return {ligne["id"]: ligne for ligne in lignes}

    def _completer(self, uid: str, lignes: list[dict]) -> list[dict]:
        """Amitiés vues par `uid` : {id, statut, recue, amis_depuis, ami}."""
        autre = {l["id"]: l["destinataire"] if l["demandeur"] == uid else l["demandeur"] for l in lignes}
        comptes = self._comptes(sorted(set(autre.values())))
        return [{"id": l["id"], "statut": l["statut"], "recue": l["destinataire"] == uid,
                 "amis_depuis": l["amis_depuis"], "ami": comptes[autre[l["id"]]]}
                for l in lignes if autre[l["id"]] in comptes]

    def _siennes(self, requete, uid: str):
        return requete.or_(f"demandeur.eq.{uid},destinataire.eq.{uid}")

    def amities(self, uid: str) -> list[dict]:
        """Amis (le plus récent d'abord) et demandes."""
        lignes = (self._siennes(self.client.table("amis").select(_COLONNES), uid)
                  .order("amis_depuis", desc=True).execute().data)
        return self._completer(uid, lignes)

    def amitie(self, uid: str, amitie_id: str) -> dict | None:
        """Une amitié ou une demande, seulement si l'utilisateur en fait partie."""
        lignes = self._siennes(self.client.table("amis").select(_COLONNES).eq("id", amitie_id), uid).execute().data
        completes = self._completer(uid, lignes)
        return completes[0] if completes else None

    def avec(self, uid: str, autre: str) -> dict | None:
        """Amitié ou demande entre ces deux personnes."""
        return next((a for a in self.amities(uid) if a["ami"]["id"] == autre), None)

    def devenir_amis(self, uid: str, invitant: str) -> None:
        """Lien d'invitation : amis tout de suite. Une demande en attente devient une amitié."""
        existante = self.avec(uid, invitant)
        if existante is None:
            try:
                self.client.table("amis").insert({"demandeur": uid, "destinataire": invitant, "statut": "ami",
                                                  "amis_depuis": _maintenant()}).execute()
                return
            except APIError as erreur:
                if str(erreur.code) != DEJA_LA:
                    raise
                existante = self.avec(uid, invitant)   # deux clics en même temps
        if existante and existante["statut"] == "demande":
            self._accepter(existante["id"])

    def _accepter(self, amitie_id: str) -> None:
        (self.client.table("amis").update({"statut": "ami", "amis_depuis": _maintenant()})
         .eq("id", amitie_id).eq("statut", "demande").execute())

    def accepter(self, uid: str, amitie_id: str) -> bool:
        """Seulement par la personne qui a reçu la demande."""
        return bool(self.client.table("amis").update({"statut": "ami", "amis_depuis": _maintenant()})
                    .eq("id", amitie_id).eq("destinataire", uid).eq("statut", "demande").execute().data)

    def refuser(self, uid: str, amitie_id: str) -> bool:
        return bool(self.client.table("amis").delete()
                    .eq("id", amitie_id).eq("destinataire", uid).eq("statut", "demande").execute().data)

    def retirer(self, uid: str, amitie_id: str) -> bool:
        """Fin de l'amitié, des deux côtés."""
        return bool(self._siennes(self.client.table("amis").delete().eq("id", amitie_id).eq("statut", "ami"), uid)
                    .execute().data)


def _maintenant() -> str:
    return datetime.now(timezone.utc).isoformat()
