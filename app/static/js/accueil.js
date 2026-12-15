// Accueil public : la course des artistes d'exemple se joue une fois, quand elle arrive à l'écran.
// Sans JavaScript, ou avec « réduire les animations », le classement final est affiché directement.
(function () {
  'use strict';
  var course = document.querySelector('.exemple-course');
  if (!course || !('IntersectionObserver' in window)) return;
  var veilleur = new IntersectionObserver(function (entrees) {
    if (!entrees.some(function (e) { return e.isIntersecting; })) return;
    veilleur.disconnect();
    course.classList.add('exemple-course--joue');
  }, { threshold: 0.5 });
  veilleur.observe(course);
})();
