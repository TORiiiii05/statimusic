// Images demandées après l'affichage de la page (architecture_v2.md, « Sources du catalogue »).
//
// Chaque emplacement gris qui porte data-image="artiste:12" est demandé au serveur
// (/images) quand il arrive à l'écran (seulement ceux visibles sur les longues listes).
// Le serveur répond par une adresse (Cover Art Archive, Spotify) ou par de quoi
// demander l'image à Deezer. Deezer est appelé dans une fenêtre invisible et isolée
// (option B, 09/12/2026) : son code ne voit ni la page ni les cookies du site.
// L'image est téléchargée en arrière-plan, puis apparaît en fondu à la place du gris.
(function () {
  "use strict";

  const script = document.currentScript;
  const ADRESSE = script.dataset.adresse;
  const CADRE_DEEZER = script.dataset.cadreDeezer || null;
  const IMAGES_DEEZER = /^https:\/\/[a-z0-9-]+\.dzcdn\.net\//;
  const ATTENTE_GROUPE = 50; // ms : les emplacements visibles ensemble partent en une demande
  const GROUPE = 50;         // éléments par demande au serveur (il en accepte 60 au plus)

  let enAttente = new Set();
  let minuterie = null;

  // ---------- affichage ----------

  function afficher(emplacement, adresse) {
    const image = new Image();
    image.alt = "";
    image.referrerPolicy = "no-referrer";
    image.onload = () => {
      // « marche__image--vide » → « marche__image--apparition », de même pour « vignette--vide »
      image.className = emplacement.className.replace(/--vide\b/g, "--apparition");
      emplacement.replaceWith(image);
    };
    image.src = adresse; // téléchargée en arrière-plan ; le gris reste tant qu'elle n'est pas là
  }

  function emplacements(cle) {
    return document.querySelectorAll(`[data-image="${CSS.escape(cle)}"]`);
  }

  // ---------- Deezer, dans une fenêtre isolée ----------

  let cadre = null;
  let cadrePret = null;
  const demandesDeezer = new Map();
  let numero = 0;

  function cadreDeezer() {
    if (!cadrePret) {
      cadre = document.createElement("iframe");
      cadre.hidden = true;
      cadre.setAttribute("sandbox", "allow-scripts"); // sans allow-same-origin : isolée de la page
      cadre.referrerPolicy = "no-referrer";
      cadre.src = CADRE_DEEZER;
      cadrePret = new Promise((pret) => cadre.addEventListener("load", pret, { once: true }));
      document.body.appendChild(cadre);
      window.addEventListener("message", (evenement) => {
        if (!cadre || evenement.source !== cadre.contentWindow) return;
        const { id, adresse } = evenement.data || {};
        const cle = demandesDeezer.get(id);
        demandesDeezer.delete(id);
        if (cle && typeof adresse === "string" && IMAGES_DEEZER.test(adresse)) {
          emplacements(cle).forEach((e) => afficher(e, adresse));
        }
      });
    }
    return cadrePret;
  }

  async function demanderDeezer(cle, indice) {
    await cadreDeezer();
    const id = ++numero;
    demandesDeezer.set(id, cle);
    // Opaque : la fenêtre isolée n'a pas d'origine propre, d'où « * ». Rien de personnel n'y part.
    cadre.contentWindow.postMessage({ id, indice }, "*");
  }

  // ---------- demandes au serveur ----------

  function envoyer() {
    minuterie = null;
    const cles = [...enAttente];
    enAttente = new Set();
    // Par groupes de 50 : le serveur n'en traite pas plus par demande.
    for (let debut = 0; debut < cles.length; debut += GROUPE) {
      envoyerGroupe(cles.slice(debut, debut + GROUPE));
    }
  }

  async function envoyerGroupe(cles) {
    let reponses;
    try {
      const reponse = await fetch(`${ADRESSE}?e=${encodeURIComponent(cles.join(","))}`,
        { credentials: "same-origin" });
      if (!reponse.ok) return;
      reponses = await reponse.json();
    } catch (erreur) {
      return; // le gris reste : rien de grave
    }
    for (const cle of cles) {
      const reponse = reponses[cle] || {};
      if (reponse.url) {
        emplacements(cle).forEach((e) => afficher(e, reponse.url));
      } else if (reponse.deezer && CADRE_DEEZER) {
        demanderDeezer(cle, reponse.deezer);
      }
    }
  }

  function demander(cle) {
    enAttente.add(cle);
    if (!minuterie) minuterie = setTimeout(envoyer, ATTENTE_GROUPE);
  }

  function demarrer() {
    const vus = new Set();
    const observateur = new IntersectionObserver((entrees) => {
      for (const entree of entrees) {
        if (!entree.isIntersecting) continue;
        observateur.unobserve(entree.target);
        const cle = entree.target.dataset.image;
        if (!vus.has(cle)) {
          vus.add(cle);
          demander(cle);
        }
      }
    }, { rootMargin: "200px" }); // un peu avant d'arriver à l'écran
    document.querySelectorAll("[data-image]").forEach((e) => observateur.observe(e));
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", demarrer);
  } else {
    demarrer();
  }
})();
