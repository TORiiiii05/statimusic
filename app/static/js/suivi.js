// Suivi d'un import en cours, partagé par Traitement (js/traitement.js) et par la zone de dépôt
// (js/envoi.js, Importer et Mes imports). Le bloc #suivi donne l'adresse à interroger.
// quand.fini(etat) : import terminé.
// quand.erreur(genre) : 'import' (raté), 'reseau' (suivi perdu, l'import continue),
// 'deconnecte' (l'import continue aussi), 'disparu' (import retiré) ou 'envoi' (fichiers pas partis).
window.creerSuivi = function (bloc, quand) {
  'use strict';
  var ESSAIS_MAX = 6;
  var TITRES = {
    import: 'Aïe, ça a sauté',
    reseau: 'On a perdu le fil',
    deconnecte: 'Tu as été déconnecté',
    disparu: 'Cet import n’existe plus',
    envoi: 'L’envoi n’est pas passé',
  };
  var titre = bloc.querySelector('.suivi__titre');
  var titreDepart = titre.textContent;
  var legende = bloc.querySelector('.legende');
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

  function echouer(genre, message) {
    titre.textContent = TITRES[genre];
    legende.hidden = true;
    ecrire('');
    prevenir(message);
    quand.erreur(genre);
  }

  function repartir() {
    rates = 0;
    titre.textContent = titreDepart;
    legende.hidden = false;
    prevenir('');
  }

  // Un raté de connexion (réseau, serveur occupé) ne coupe pas le suivi : on réessaie
  // un peu plus tard. Le message n'apparaît qu'après plusieurs ratés d'affilée.
  function rater() {
    rates += 1;
    if (rates >= ESSAIS_MAX) {
      echouer('reseau', 'On n’arrive plus à suivre ton import, mais il continue sans toi. Vérifie ta connexion, ou reviens sur cette page dans quelques minutes.');
    } else {
      setTimeout(suivre, 2000 * rates);
    }
  }

  function suivre() {
    fetch(bloc.dataset.adresse, { headers: { Accept: 'application/json' } }).then(function (reponse) {
      if (reponse.status === 401) return echouer('deconnecte', 'Reconnecte-toi : ton import continue sans toi.');
      if (reponse.status === 404) return echouer('disparu', 'Il a peut-être été retiré.');
      if (!reponse.ok) return rater();
      return reponse.json().then(afficher, rater);
    }, rater);
  }

  function afficher(etat) {
    rates = 0;
    avancer(etat.part);
    ecrire(etat.texte);
    if (etat.statut === 'termine') {
      titre.textContent = 'Ton historique est prêt';
      legende.hidden = true;
      ecrire('');   // le titre le dit déjà
      prevenir(etat.erreur);   // un des fichiers n'est pas passé, les autres oui
      lienStats.hidden = false;
      quand.fini(etat);
    } else if (etat.statut === 'erreur') {
      echouer('import', etat.erreur);
    } else {
      prevenir('');
      setTimeout(suivre, 1500);
    }
  }

  return {
    suivre: suivre,
    ecrire: ecrire,
    echouer: echouer,
    reessayer: function () {
      repartir();
      ecrire('On reprend le suivi…');
      suivre();
    },
    // Remise à zéro avant un nouvel envoi.
    preparer: function () {
      bloc.hidden = false;
      repartir();
      lienStats.hidden = true;
      avancer(0);
    },
  };
};
