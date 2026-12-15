// Moment DVD (design_v2.md, section Logo) : le logo traverse la zone à vitesse constante et
// rebondit sur ses bords ; à chaque rebond, ses deux couleurs passent à la paire suivante.
// Jamais plus de trois changements de couleur par seconde (personnes sensibles aux flashs) :
// deux rebonds trop rapprochés (un coin) ne changent la couleur qu'une fois.
// « Réduire les animations » : le logo reste immobile au centre (CSS).
(function () {
  'use strict';
  var zone = document.querySelector('.dvd');
  if (!zone || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  var logo = zone.querySelector('.dvd__logo');
  var parts = logo.querySelectorAll('g path');   // la part de 2/3, puis celle de 1/3
  // [part de 1/3, reste]
  var PAIRES = [
    ['#FF4F8B', '#2F5BEA'], ['#FF3B30', '#1F3BD1'], ['#FFD23F', '#6A3DE8'], ['#FF6A1F', '#0F7A8A'],
    ['#C8F031', '#C2187A'], ['#FF4FA3', '#D3261F'], ['#3DE0E8', '#E5322D'], ['#FF8A3D', '#4B2BA6'],
    ['#FF6F61', '#1F5E4A'], ['#C7A6FF', '#D9541E'],
  ];
  var ECART_COULEURS = 400;   // ms au moins entre deux changements
  // px par seconde : plus vite dans un grand cadre, pour garder le même rythme
  var VITESSE_X = Math.max(95, zone.clientWidth * 0.17), VITESSE_Y = VITESSE_X * 0.74;
  var paire = 0, dernierChangement = -Infinity;
  var sensX = 1, sensY = 1, avant = null;
  var x = Math.max(0, zone.clientWidth - logo.clientWidth) * 0.3;
  var y = Math.max(0, zone.clientHeight - logo.clientHeight) * 0.4;

  function changerCouleurs(maintenant) {
    if (maintenant - dernierChangement < ECART_COULEURS) return;
    dernierChangement = maintenant;
    paire = (paire + 1) % PAIRES.length;
    parts[0].setAttribute('fill', PAIRES[paire][1]);
    parts[1].setAttribute('fill', PAIRES[paire][0]);
  }

  function avancer(maintenant) {
    // Onglet resté en arrière-plan : on repart d'où on était, sans saut.
    var duree = avant === null ? 0 : Math.min(maintenant - avant, 50) / 1000;
    avant = maintenant;
    var largeur = Math.max(0, zone.clientWidth - logo.clientWidth);
    var hauteur = Math.max(0, zone.clientHeight - logo.clientHeight);
    var rebond = false;
    x += sensX * VITESSE_X * duree;
    y += sensY * VITESSE_Y * duree;
    if (x <= 0 || x >= largeur) { sensX = x <= 0 ? 1 : -1; x = Math.min(Math.max(x, 0), largeur); rebond = true; }
    if (y <= 0 || y >= hauteur) { sensY = y <= 0 ? 1 : -1; y = Math.min(Math.max(y, 0), hauteur); rebond = true; }
    if (rebond) changerCouleurs(maintenant);
    logo.style.transform = 'translate(' + x + 'px, ' + y + 'px)';
    requestAnimationFrame(avancer);
  }

  zone.classList.add('dvd--bouge');
  requestAnimationFrame(avancer);
})();
