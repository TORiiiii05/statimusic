// Page Amis : « Copier » le lien d'invitation, « Annuler » referme le menu d'un ami.
(function () {
  "use strict";

  document.querySelectorAll("[data-copier]").forEach((bouton) => {
    const champ = document.getElementById(bouton.dataset.copier);
    const texte = bouton.textContent;

    function dire(message) {
      bouton.textContent = message;
      window.setTimeout(() => { bouton.textContent = texte; }, 2000);
    }
    bouton.addEventListener("click", () => {
      champ.select();   // copie à la main possible si le navigateur refuse
      if (!navigator.clipboard) return;
      navigator.clipboard.writeText(champ.value).then(() => dire("Copié"), () => {});
    });
  });

  document.querySelectorAll("[data-fermer]").forEach((bouton) => {
    bouton.addEventListener("click", () => { bouton.closest("details").open = false; });
  });
})();
