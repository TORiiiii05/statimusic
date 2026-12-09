// Mes imports : « Annuler » referme la confirmation de retrait.
document.querySelectorAll('[data-annuler]').forEach(function (bouton) {
  bouton.addEventListener('click', function () {
    bouton.closest('details').open = false;
  });
});
