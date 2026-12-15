// Règle du site (décidée le 15/12/2026) : un bouton retour ramène à la page d'où l'on vient,
// au même endroit du défilement. L'adresse écrite dans le lien ne sert que si on ne connaît pas
// cette page (page ouverte directement, nouvel onglet).
// Le chemin parcouru est gardé le temps de l'onglet (stockage de session) : adresses des pages
// seulement, sans leurs paramètres (ils peuvent contenir un jeton). Rien n'est envoyé au serveur.
// Exception : un formulaire validé ne compte pas, sinon le retour y ramènerait.
(function () {
  'use strict';
  var CLE = 'parcours';
  var PAGES_MAX = 50;
  var ici = window.location.pathname;

  function lire() {
    try {
      var parcours = JSON.parse(window.sessionStorage.getItem(CLE));
      return Array.isArray(parcours) ? parcours : [];
    } catch (e) { return []; }
  }
  function garder(parcours) {
    try { window.sessionStorage.setItem(CLE, JSON.stringify(parcours.slice(-PAGES_MAX))); } catch (e) { /* refusé */ }
  }
  function dernier(parcours) { return parcours[parcours.length - 1]; }

  function arriver(historique) {
    var parcours = lire();
    var fin = dernier(parcours);
    if (fin && fin.formulaire) {
      if (fin.page !== ici) {
        parcours.pop();
        // Formulaire validé qui ramène à la page d'avant : même endroit, comme un retour.
        if (parcours.length && dernier(parcours).page === ici) dernier(parcours).revenir = true;
      }
      else fin.formulaire = false;   // formulaire refusé : on est toujours dessus
    }
    if (historique) {
      // Bouton précédent du navigateur : on oublie les pages vues après celle-ci.
      for (var i = parcours.length - 1; i >= 0; i -= 1) {
        if (parcours[i].page === ici) { parcours = parcours.slice(0, i + 1); break; }
      }
    }
    fin = dernier(parcours);
    if (!fin || fin.page !== ici) parcours.push({ page: ici, y: 0 });
    fin = dernier(parcours);
    var position = fin.revenir ? fin.y : null;
    fin.revenir = false;
    garder(parcours);
    if (position !== null) window.scrollTo({ top: position, behavior: 'instant' });
    preparer(parcours[parcours.length - 2]);
  }

  // Le texte du lien nomme la page prévue : ailleurs, il devient « Retour ».
  function preparer(avant) {
    document.querySelectorAll('.barre-retour').forEach(function (lien) {
      var texte = lien.querySelector('span');
      if (texte && avant && avant.page !== lien.pathname) texte.textContent = 'Retour';
    });
  }

  function revenir(evenement) {
    if (evenement.ctrlKey || evenement.metaKey || evenement.shiftKey) return;   // nouvel onglet
    var parcours = lire();
    if (parcours.length < 2 || dernier(parcours).page !== ici) return;
    evenement.preventDefault();
    parcours.pop();
    var cible = dernier(parcours);
    cible.revenir = true;
    garder(parcours);
    quitter = true;
    // Si possible, on recule vraiment dans l'historique du navigateur, sans y ajouter de page.
    if (window.navigation && window.navigation.currentEntry) {
      var entrees = window.navigation.entries();
      for (var i = window.navigation.currentEntry.index - 1; i >= 0; i -= 1) {
        if (entrees[i].url && new URL(entrees[i].url).pathname === cible.page) {
          window.navigation.traverseTo(entrees[i].key);
          return;
        }
      }
    }
    window.location.assign(cible.page);
  }

  var quitter = false;
  document.querySelectorAll('.barre-retour, [data-retour]').forEach(function (lien) {
    lien.addEventListener('click', revenir);
  });

  document.addEventListener('submit', function (evenement) {
    if (evenement.defaultPrevented || evenement.target.method !== 'post') return;
    var parcours = lire();
    if (!parcours.length) return;
    dernier(parcours).formulaire = true;
    garder(parcours);
  });

  // On note où en est le défilement en quittant la page.
  window.addEventListener('pagehide', function () {
    if (quitter) return;
    var parcours = lire();
    var fin = dernier(parcours);
    if (!fin || fin.page !== ici) return;
    fin.y = Math.round(window.scrollY);
    garder(parcours);
  });

  // Page ressortie telle quelle de la mémoire du navigateur
  window.addEventListener('pageshow', function (evenement) {
    if (!evenement.persisted) return;
    quitter = false;
    arriver(true);
  });

  var navigation = performance.getEntriesByType('navigation')[0];
  arriver(Boolean(navigation && navigation.type === 'back_forward'));
})();
