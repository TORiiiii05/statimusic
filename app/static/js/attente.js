// Nouveau filtre en cours de calcul (lot 5b) : demande l'état toutes les secondes,
// puis recharge la page quand les stats sont prêtes (ou pour montrer l'erreur).
// Rien dans l'adresse demandée : le serveur connaît les filtres du compte connecté.
(function () {
  "use strict";

  const bloc = document.querySelector("[data-attente]");
  if (!bloc) return;
  const adresse = bloc.getAttribute("data-attente");

  function verifier() {
    fetch(adresse, { credentials: "same-origin", cache: "no-store" })
      .then((reponse) => {
        if (reponse.ok) return reponse.json();
        // Plus d'accès (ami qui a coupé son partage, déconnexion) : la page rechargée l'explique.
        return { etat: [401, 403, 404].includes(reponse.status) ? "ferme" : "en_cours" };
      })
      .then((donnees) => {
        if (donnees.etat === "en_cours") window.setTimeout(verifier, 1000);
        else window.location.reload();
      })
      .catch(() => window.setTimeout(verifier, 3000));   // réseau coupé : on réessaie, moins souvent
  }

  window.setTimeout(verifier, 1000);
})();
