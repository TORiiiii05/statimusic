"""Limites du nombre de demandes (essais de connexion, images…).

Compteurs en mémoire : le site tourne dans un seul processus (gunicorn.conf.py),
et un redémarrage les remet à zéro, ce qui suffit contre les essais en rafale.
Les clés (adresse IP, e-mail tapé) ne sont jamais écrites dans les journaux.
"""

import threading
import time
from collections import OrderedDict, deque


class Limiteur:
    CLES_MAX = 10_000   # mémoire bornée : au-delà, on oublie les clés restées calmes le plus longtemps

    def __init__(self, nombre: int, secondes: float):
        self.nombre = nombre
        self.secondes = secondes
        # Rangées de la moins récemment utilisée à la plus récente.
        self._essais: OrderedDict[str, deque] = OrderedDict()
        self._verrou = threading.Lock()

    def essayer(self, cle: str) -> bool:
        """Compte une demande ; False si la limite est déjà atteinte (la demande est refusée)."""
        maintenant = time.monotonic()
        with self._verrou:
            essais = self._essais.setdefault(cle, deque())
            self._essais.move_to_end(cle)
            while essais and maintenant - essais[0] > self.secondes:
                essais.popleft()
            if len(essais) >= self.nombre:
                return False
            essais.append(maintenant)
            while len(self._essais) > self.CLES_MAX:
                self._essais.popitem(last=False)
            return True


# Limites du site, par minute ou par heure.
REGLES = {
    "connexion_ip": (10, 300),          # 10 essais en 5 min par adresse IP
    "connexion_compte": (5, 300),       # 5 essais en 5 min sur une même adresse e-mail
    "mail_ip": (5, 3600),               # mails (inscription, mot de passe oublié) : 5 par heure
    "mdp_compte": (5, 300),             # mot de passe redemandé dans Paramètres
    "images": (60, 60),                 # demandes /images : 60 par minute et par personne
    "envoi": (20, 3600),                # autorisations d'envoi : 20 par heure et par personne
    "recherche": (120, 60),             # recherche du header : 120 par minute et par personne
    "amis": (60, 3600),                 # devenir amis, accepter, refuser, retirer : 60 par heure et par personne
    "invitation_ip": (60, 600),         # pages d'invitation : 60 en 10 min par adresse IP
}


def creer_limiteurs() -> dict[str, Limiteur]:
    return {nom: Limiteur(*regle) for nom, regle in REGLES.items()}
