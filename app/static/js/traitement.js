// Page Traitement : suit l'import (js/suivi.js) et propose d'installer l'appli selon le téléphone.
(function () {
  'use strict';
  var bloc = document.getElementById('suivi');
  var titre = bloc.querySelector('.suivi__titre');
  var attente = bloc.querySelector('.traitement__attente');
  var section = document.querySelector('.installation');

  window.creerSuivi(bloc, {
    fini: function () {
      titre.textContent = 'Ton historique est prêt';
      attente.hidden = true;
      bloc.querySelector('.suivi__texte').textContent = '';   // le titre le dit déjà
    },
    erreur: function () {
      titre.textContent = 'Aïe, ça a sauté';
      attente.hidden = true;
      bloc.querySelector('.suivi__texte').textContent = '';
      bloc.querySelector('.traitement__retour').hidden = false;
      section.hidden = true;   // d'abord réussir l'import
    },
  }).suivre();

  // Installation : rien sur ordinateur, ni si le site est déjà ouvert depuis l'écran d'accueil.
  // Un iPad récent se présente comme un Mac, mais avec un écran tactile.
  var agent = navigator.userAgent;
  var iphone = /iPhone|iPad|iPod/.test(agent) || (/Macintosh/.test(agent) && navigator.maxTouchPoints > 1);
  var appareil = iphone ? 'iphone' : (/Android/.test(agent) ? 'android' : null);
  var dejaInstalle = navigator.standalone || window.matchMedia('(display-mode: standalone)').matches;
  if (!appareil || dejaInstalle) return;
  section.querySelector('[data-appareil="' + appareil + '"]').hidden = false;
  section.querySelector('[data-plus-tard]').addEventListener('click', function () { section.hidden = true; });
  section.hidden = false;
})();
