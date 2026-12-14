// Recherche du header « Un artiste, un son ? » (lot 5c, design_v2.md « Recherche »).
//
// Suggestions sous le champ dès 2 lettres : une liste mélangée de 8 au plus (artistes,
// albums, sons), lettres tapées en rose. Le texte part en POST vers le serveur, jamais
// dans l'adresse. Tout est écrit en texte brut (textContent) : un nom ne peut pas
// injecter de code dans la page.
// Sur téléphone, le champ prend la place du header (flèche retour, contour rose, croix).
(function () {
  "use strict";

  const racine = document.querySelector("[data-recherche]");
  if (!racine) return;
  const entete = racine.closest(".header");
  const saisie = racine.querySelector(".recherche__saisie");
  const effacer = racine.querySelector(".recherche__effacer");
  const retour = racine.querySelector(".recherche__retour");
  const liste = racine.querySelector(".recherche__resultats");
  const ADRESSE = racine.dataset.adresse;
  const JETON = document.querySelector('meta[name="csrf-token"]').content;
  const ATTENTE = 150;      // ms sans frappe avant de chercher
  const LONGUEUR_MIN = 2;

  const MESSAGES = {
    vide: "Rien dans ton historique pour ça.",
    trop: "Doucement, tu tapes plus vite que ton ombre. Réessaie dans un instant.",
    erreur: "Oups, la recherche fait des siennes. Réessaie dans un instant.",
  };

  let minuterie = null;
  let numero = 0;           // seule la réponse à la dernière frappe est affichée
  let enCours = null;
  let active = -1;

  // ---------- ouverture et fermeture (téléphone : mode recherche) ----------

  function ouvrir() {
    entete.classList.add("header--recherche");
    document.documentElement.classList.remove("entete-cache");
  }

  function fermer() {
    entete.classList.remove("header--recherche");
    cacherListe();
  }

  function cacherListe() {
    liste.hidden = true;
    saisie.setAttribute("aria-expanded", "false");
    saisie.removeAttribute("aria-activedescendant");
    active = -1;
  }

  // ---------- affichage ----------

  function morceaux(parent, segments) {
    for (const [texte, fort] of segments) {
      if (fort) {
        const b = document.createElement("strong");
        b.className = "suggestion__fort";
        b.textContent = texte;
        parent.appendChild(b);
      } else {
        parent.appendChild(document.createTextNode(texte));
      }
    }
  }

  function image(resultat) {
    const forme = `suggestion__image suggestion__image--${resultat.forme}`;
    let adresse = resultat.image;
    if (!adresse) {
      try { adresse = window.sessionStorage.getItem("image:" + resultat.cle_image); } catch (e) { adresse = null; }
    }
    if (adresse) {
      const img = document.createElement("img");
      img.className = forme;
      img.alt = "";
      img.referrerPolicy = "no-referrer";
      img.src = adresse;
      return img;
    }
    const vide = document.createElement("span");
    vide.className = `${forme} suggestion__image--vide`;
    vide.dataset.image = resultat.cle_image;  // rempli par js/images.js s'il est sur la page
    return vide;
  }

  function message(texte) {
    liste.replaceChildren();
    const p = document.createElement("p");
    p.className = "recherche__message";
    p.textContent = texte;
    liste.appendChild(p);
    liste.hidden = false;
    saisie.setAttribute("aria-expanded", "false");
  }

  function afficher(resultats) {
    active = -1;
    saisie.removeAttribute("aria-activedescendant");
    if (!resultats.length) {
      message(MESSAGES.vide);
      return;
    }
    liste.replaceChildren();
    resultats.forEach((r, i) => {
      const lien = document.createElement("a");
      lien.className = "suggestion";
      lien.id = `suggestion-${i}`;
      lien.href = r.adresse;
      lien.setAttribute("role", "option");
      lien.tabIndex = -1;
      lien.appendChild(image(r));
      const texte = document.createElement("span");
      texte.className = "suggestion__texte";
      const nom = document.createElement("span");
      nom.className = "suggestion__nom";
      morceaux(nom, r.nom);
      const type = document.createElement("span");
      type.className = "suggestion__type";
      type.appendChild(document.createTextNode(r.etiquette));
      if (r.artistes.length) {
        type.appendChild(document.createTextNode(" – "));
        morceaux(type, r.artistes);
      }
      texte.append(nom, type);
      lien.appendChild(texte);
      liste.appendChild(lien);
    });
    liste.hidden = false;
    saisie.setAttribute("aria-expanded", "true");
    if (window.imagesStatimusic) window.imagesStatimusic.brancher(liste);
  }

  // ---------- recherche ----------

  function chercher() {
    const texte = saisie.value.trim();
    if (enCours) enCours.abort();
    if (texte.length < LONGUEUR_MIN) {
      cacherListe();
      return;
    }
    const ici = ++numero;
    enCours = new AbortController();
    fetch(ADRESSE, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": JETON },
      body: JSON.stringify({ texte: texte }),
      signal: enCours.signal,
    }).then((reponse) => {
      if (reponse.status === 429) throw new Error(MESSAGES.trop);
      if (!reponse.ok) throw new Error(MESSAGES.erreur);
      return reponse.json();
    }).then((donnees) => {
      if (ici === numero) afficher(donnees.resultats || []);
    }).catch((erreur) => {
      if (erreur.name === "AbortError" || ici !== numero) return;
      message(erreur.message === MESSAGES.trop ? MESSAGES.trop : MESSAGES.erreur);
    });
  }

  function suggestions() {
    return liste.querySelectorAll(".suggestion");
  }

  function choisir(i) {
    const toutes = suggestions();
    if (!toutes.length) return;
    active = (i + toutes.length) % toutes.length;
    toutes.forEach((s, j) => s.setAttribute("aria-selected", j === active ? "true" : "false"));
    saisie.setAttribute("aria-activedescendant", toutes[active].id);
    toutes[active].scrollIntoView({ block: "nearest" });
  }

  // ---------- événements ----------

  saisie.addEventListener("focus", () => {
    ouvrir();
    if (saisie.value.trim().length >= LONGUEUR_MIN && liste.childElementCount) {
      liste.hidden = false;
      saisie.setAttribute("aria-expanded", suggestions().length ? "true" : "false");
    }
  });

  saisie.addEventListener("input", () => {
    effacer.hidden = !saisie.value;
    clearTimeout(minuterie);
    minuterie = setTimeout(chercher, ATTENTE);
  });

  saisie.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      choisir(active + 1);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      choisir(active - 1);
    } else if (e.key === "Enter") {
      e.preventDefault();
      const toutes = suggestions();
      if (toutes.length) window.location.href = toutes[Math.max(active, 0)].href; // Entrée : la première
    } else if (e.key === "Escape") {
      fermer();
      saisie.blur();
    }
  });

  effacer.addEventListener("click", () => {
    saisie.value = "";
    effacer.hidden = true;
    numero++;
    if (enCours) enCours.abort();
    cacherListe();
    saisie.focus();
  });

  retour.addEventListener("click", () => {
    fermer();
    saisie.blur();
  });

  // Appui ailleurs sur la page : les suggestions se ferment.
  document.addEventListener("pointerdown", (e) => {
    if (!racine.contains(e.target)) fermer();
  });
})();
