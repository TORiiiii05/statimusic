// Images demandées après l'affichage de la page (architecture_v2.md, « Sources du catalogue »).
//
// Chaque emplacement gris qui porte data-image="artiste:12" est demandé au serveur
// (/images) quand il arrive à l'écran (seulement ceux visibles sur les longues listes).
// Le serveur répond par une adresse (Cover Art Archive, Spotify) ou par de quoi
// demander l'image à Deezer. Deezer est appelé dans une fenêtre invisible et isolée
// (option B, 09/12/2026) : son code ne voit ni la page ni les cookies du site.
// L'image est téléchargée en arrière-plan, puis apparaît en fondu à la place du gris.
//
// Lot 5c : l'adresse de chaque image trouvée est gardée le temps de l'onglet (stockage de
// session du navigateur, effacé à sa fermeture, rien n'est envoyé au serveur). Une image déjà
// vue s'affiche donc tout de suite sur la page suivante, sans redemander /images.
// Les emplacements data-precharger (cachés) ne s'affichent pas : leur image est seulement
// téléchargée d'avance (photo des artistes d'un son, déjà là en arrivant sur leur page).
//
// Lot 5d : les images des podiums partent dans leur propre demande, avant les autres :
// petite, elle revient sans attendre les longues listes.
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
  const enTete = new Set(); // clés d'images de podium

  // ---------- affichage ----------

  // ---------- mémoire de l'onglet ----------

  const MEMOIRE = "image:";

  function retenue(cle) {
    try { return window.sessionStorage.getItem(MEMOIRE + cle); } catch (e) { return null; }
  }

  function retenir(cle, adresse) {
    try { window.sessionStorage.setItem(MEMOIRE + cle, adresse); } catch (e) { /* stockage refusé ou plein */ }
  }

  function trouvee(cle, adresse) {
    retenir(cle, adresse);
    emplacements(cle).forEach((e) => afficher(e, adresse));
  }

  function afficher(emplacement, adresse, sansFondu) {
    if (emplacement.hasAttribute("data-precharger")) {
      new Image().src = adresse; // seulement téléchargée : le navigateur la garde pour la page suivante
      return;
    }
    const image = new Image();
    image.alt = "";
    image.referrerPolicy = "no-referrer";
    image.onload = () => {
      // « marche__image--vide » → « marche__image--apparition », de même pour « vignette--vide »
      image.className = emplacement.className.replace(/--vide\b/g, sansFondu ? "" : "--apparition");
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
          trouvee(cle, adresse);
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
    const toutes = [...enAttente];
    enAttente = new Set();
    // Podiums d'abord, dans leur propre demande ; puis le reste par groupes de 50 :
    // le serveur n'en traite pas plus par demande.
    const podiums = toutes.filter((cle) => enTete.has(cle));
    const cles = toutes.filter((cle) => !enTete.has(cle));
    if (podiums.length) envoyerGroupe(podiums.slice(0, GROUPE));
    cles.push(...podiums.slice(GROUPE));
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
        trouvee(cle, reponse.url);
      } else if (reponse.deezer && CADRE_DEEZER) {
        demanderDeezer(cle, reponse.deezer);
      }
    }
  }

  function demander(cle) {
    enAttente.add(cle);
    if (!minuterie) minuterie = setTimeout(envoyer, ATTENTE_GROUPE);
  }

  const vus = new Set();
  let observateur = null;

  // Emplacements d'une partie de la page (toute la page au chargement ; suggestions de la
  // recherche du header ensuite, par window.imagesStatimusic.brancher).
  function brancher(racine) {
    if (!observateur) {
      observateur = new IntersectionObserver((entrees) => {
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
    }
    racine.querySelectorAll("[data-image]").forEach((e) => {
      const cle = e.dataset.image;
      if (e.closest(".podium")) enTete.add(cle);
      const adresse = retenue(cle);
      if (adresse) {
        afficher(e, adresse, true); // déjà trouvée dans cet onglet : tout de suite, sans fondu
      } else if (e.hasAttribute("data-precharger")) {
        if (!vus.has(cle)) {
          vus.add(cle);
          demander(cle); // caché : pas d'observateur, demandé tout de suite
        }
      } else {
        observateur.observe(e);
      }
    });
  }

  function demarrer() {
    brancher(document);
  }

  window.imagesStatimusic = { brancher: brancher };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", demarrer);
  } else {
    demarrer();
  }
})();
