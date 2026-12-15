// Page Traitement : suit l'import (js/suivi.js) et propose d'installer l'appli selon le téléphone.
(function () {
  'use strict';
  var bloc = document.getElementById('suivi');
  var section = document.querySelector('.installation');
  var reessayer = bloc.querySelector('.traitement__reessayer');
  var reconnecter = bloc.querySelector('.traitement__reconnecter');
  var retour = bloc.querySelector('.traitement__retour');

  var suivi = window.creerSuivi(bloc, {
    fini: function () {},
    erreur: function (genre) {
      // Suivi perdu ou compte déconnecté : l'import continue, pas de retour à Importer.
      reessayer.hidden = genre !== 'reseau';
      reconnecter.hidden = genre !== 'deconnecte';
      retour.hidden = genre !== 'import' && genre !== 'disparu';
      if (!retour.hidden) section.hidden = true;   // d'abord réussir l'import
    },
  });
  reessayer.addEventListener('click', function () {
    reessayer.hidden = true;
    suivi.reessayer();
  });
  suivi.suivre();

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
