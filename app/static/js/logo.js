// Logo du header : « tour et retour » au survol (design_v2.md, section Logo).
// Une animation lancée va toujours au bout, même si la souris s'en va ou revient.
// À la fin, si la souris est encore sur le logo, elle repart.
document.querySelectorAll('.header__marque').forEach(function (marque) {
  var logo = marque.querySelector('.header__logo');
  if (!logo) return;

  marque.addEventListener('mouseenter', function () {
    logo.classList.add('logo--tourne');
  });

  logo.addEventListener('animationend', function () {
    logo.classList.remove('logo--tourne');
    if (marque.matches(':hover')) {
      void logo.getBoundingClientRect(); // oblige le navigateur à repartir de zéro
      logo.classList.add('logo--tourne');
    }
  });
});
