// Suivi d'un import en cours, partagé par Traitement (js/traitement.js) et par la zone de dépôt
// (js/envoi.js, Importer et Mes imports). Le bloc #suivi donne l'adresse à interroger.
// quand.fini(etat) : import terminé. quand.erreur(message) : import raté ou suivi perdu.
window.creerSuivi = function (bloc, quand) {
  'use strict';
  var ESSAIS_MAX = 6;
  var barre = bloc.querySelector('.suivi__barre');
  var rempli = bloc.querySelector('.suivi__rempli');
  var texte = bloc.querySelector('.suivi__texte');
  var erreur = bloc.querySelector('.message-erreur');
  var lienStats = bloc.querySelector('.suivi__stats');
  var rates = 0;

  function avancer(part) {
    rempli.style.width = part + '%';
    if (barre.hasAttribute('role')) barre.setAttribute('aria-valuenow', part);
  }

  function ecrire(message) { texte.textContent = message; }

  function prevenir(message) {
    erreur.textContent = message || '';
    erreur.hidden = !message;
  }

  function echouer(message) {
    prevenir(message);
    quand.erreur(message);
  }

  // Un raté de connexion (réseau, serveur occupé) ne coupe pas le suivi : on réessaie
  // un peu plus tard. Le message n'apparaît qu'après plusieurs ratés d'affilée.
  function rater(message, definitif) {
    rates += 1;
    if (definitif || rates >= ESSAIS_MAX) {
      echouer(message || 'On n’arrive plus à suivre l’import, mais il continue sans toi. Reviens sur cette page dans quelques minutes.');
    } else {
      setTimeout(suivre, 2000 * rates);
    }
  }

  function suivre() {
    fetch(bloc.dataset.adresse, { headers: { Accept: 'application/json' } }).then(function (reponse) {
      if (reponse.status === 401) return rater('Tu as été déconnecté. Reconnecte-toi : ton import continue.', true);
      if (reponse.status === 404) return rater('Cet import n’existe plus. Il a peut-être été retiré.', true);
      if (!reponse.ok) return rater();
      return reponse.json().then(afficher, function () { rater(); });
    }, function () { rater(); });
  }

  function afficher(etat) {
    rates = 0;
    avancer(etat.part);
    ecrire(etat.texte);
    if (etat.statut === 'termine') {
      prevenir(etat.erreur);   // un des fichiers n'est pas passé, les autres oui
      lienStats.hidden = false;
      quand.fini(etat);
    } else if (etat.statut === 'erreur') {
      echouer(etat.erreur);
    } else {
      prevenir('');
      setTimeout(suivre, 1500);
    }
  }

  return {
    suivre: suivre,
    ecrire: ecrire,
    echouer: echouer,
    // Remise à zéro avant un nouvel envoi.
    preparer: function () {
      bloc.hidden = false;
      rates = 0;
      prevenir('');
      lienStats.hidden = true;
      avancer(0);
    },
  };
};
