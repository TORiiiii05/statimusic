// Header des pages connectées (design_v2.md et wireframes_v2.md, « Stats générales ») :
// collé en haut, il se cache quand on descend et réapparaît dès qu'on remonte.
// Les raccourcis de Stats générales suivent le même mouvement (CSS : .entete-cache).
(function () {
  "use strict";

  const entete = document.querySelector(".header--collant");
  if (!entete) return;
  const racine = document.documentElement;
  const SEUIL = 8; // px : ignore les tout petits mouvements
  let precedent = window.scrollY;
  let enAttente = false;

  function mesurer() {
    racine.style.setProperty("--hauteur-entete", `${entete.offsetHeight}px`);
  }

  function suivre() {
    enAttente = false;
    const position = window.scrollY;
    if (Math.abs(position - precedent) < SEUIL) return;
    // Recherche ouverte : le header reste là, avec ses suggestions.
    const descend = position > precedent && position > entete.offsetHeight
      && !entete.classList.contains("header--recherche");
    racine.classList.toggle("entete-cache", descend);
    precedent = position;
  }

  mesurer();
  window.addEventListener("resize", mesurer);
  window.addEventListener("scroll", () => {
    if (!enAttente) {
      enAttente = true;
      requestAnimationFrame(suivre);
    }
  }, { passive: true });
})();
