// Interactions de la page Stats et des récaps (lot 5a). Les graphiques sont déjà dessinés
// par le serveur : ce fichier ne fait qu'animer et réagir aux appuis.
// Avec « réduire les animations », tout change d'un coup, sans mouvement.
(function () {
  "use strict";

  const calme = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ---------- Raccourcis : celui de la section à l'écran est souligné ----------

  function raccourcis() {
    const liens = [...document.querySelectorAll(".raccourcis__lien")];
    if (!liens.length) return;
    const cibles = liens.map((lien) => document.querySelector(lien.getAttribute("href")));
    let enAttente = false;

    function suivre() {
      enAttente = false;
      let actif = 0;
      cibles.forEach((cible, i) => {
        if (cible && cible.getBoundingClientRect().top < 160) actif = i;
      });
      liens.forEach((lien, i) => {
        if (i === actif) lien.setAttribute("aria-current", "true");
        else lien.removeAttribute("aria-current");
      });
    }

    window.addEventListener("scroll", () => {
      if (!enAttente) {
        enAttente = true;
        requestAnimationFrame(suivre);
      }
    }, { passive: true });
  }

  // ---------- Bascule Années / Mois ----------

  function bascules() {
    document.querySelectorAll("[data-bascule]").forEach((bloc) => {
      const boutons = [...bloc.querySelectorAll('[role="tab"]')];
      boutons.forEach((bouton) => {
        bouton.addEventListener("click", () => {
          boutons.forEach((b) => {
            const choisi = b === bouton;
            b.setAttribute("aria-selected", String(choisi));
            // Un onglet peut montrer plusieurs blocs (liste et son « Tout voir », pages détail).
            b.getAttribute("aria-controls").split(/\s+/).forEach((id) => {
              document.getElementById(id).hidden = !choisi;
            });
          });
        });
      });
    });
  }

  // ---------- Flèche retour des pages détail : la page d'avant, si elle est du site ----------

  function retour() {
    document.querySelectorAll("[data-retour]").forEach((lien) => {
      lien.addEventListener("click", (evenement) => {
        let memeSite = false;
        try { memeSite = new URL(document.referrer).origin === window.location.origin; } catch (e) { /* aucune */ }
        if (memeSite && window.history.length > 1) {
          evenement.preventDefault();
          window.history.back();
        }
      });
    });
  }

  // ---------- Course des artistes ----------
  // Top du moment : à chaque pas, les 3, 5 ou 7 premiers ; un artiste qui sort du top
  // disparaît, celui qui entre apparaît. La première fois, la course attend un appui sur
  // « Jouer » ; ensuite (rechargement, autre visite), elle s'affiche finie, avec « Rejouer ».
  // Le navigateur retient seulement « déjà jouée » pour cette page (stockage local, aucune
  // donnée personnelle, rien n'est envoyé au serveur).

  const DUREE_COURSE = 15000; // ms (décidé le 13/12/2026)

  function lirePoints(texte) {
    return texte.trim().split(/\s+/).map((p) => p.split(",").map(Number));
  }

  function lireSegments(texte) {
    if (!texte) return [];
    return texte.split("|").map((s) => {
      const [x0, x1, couleur] = s.split(" ");
      return { x0: Number(x0), x1: Number(x1), couleur };
    });
  }

  // Hauteur de la courbe à l'abscisse x (les points vont de gauche à droite).
  function hauteurA(points, x) {
    if (x <= points[0][0]) return points[0][1];
    for (let i = 1; i < points.length; i++) {
      const [x1, y1] = points[i];
      const [x0, y0] = points[i - 1];
      if (x <= x1) return y0 + (y1 - y0) * ((x - x0) / (x1 - x0 || 1));
    }
    return points[points.length - 1][1];
  }

  function dejaJouee(cle) {
    try { return window.localStorage.getItem(cle) === "1"; } catch (e) { return true; }
  }

  function retenir(cle) {
    try { window.localStorage.setItem(cle, "1"); } catch (e) { /* stockage refusé : tant pis */ }
  }

  function course(bloc) {
    const id = bloc.id;
    const gauche = Number(bloc.dataset.gauche);
    const droite = Number(bloc.dataset.droite);
    const largeur = Number(bloc.dataset.largeur);
    const hauteur = Number(bloc.dataset.hauteur);
    const rideau = bloc.querySelector(".course__rideau");
    const jouer = bloc.querySelector("[data-jouer]");
    const rejouer = document.querySelector(`[data-rejouer="${id}"]`);
    const pastilles = document.querySelector(`[data-pastilles="${id}"]`);
    const vues = [...bloc.querySelectorAll("[data-vue]")];
    const legendes = [];
    for (let e = bloc.nextElementSibling; e && e.matches(".course__legende"); e = e.nextElementSibling) legendes.push(e);
    const photos = [...bloc.querySelectorAll(".course__photo")].map((photo) => ({
      element: photo,
      points: lirePoints(photo.dataset.points),
      segments: { 3: lireSegments(photo.dataset["segments-3"]), 5: lireSegments(photo.dataset["segments-5"]),
                  7: lireSegments(photo.dataset["segments-7"]) },
    }));
    const memoire = `statimusic:course:${window.location.pathname}:${id}`;
    let nombre = 5;
    let progression = 1;
    let animation = null;

    const donnees = JSON.parse(bloc.querySelector(".course__donnees").textContent);
    let pasAffiche = null;

    // Légende du pas en cours : le top du moment, dans l'ordre, avec le temps cumulé à ce pas.
    function legende(i) {
      const cle = `${nombre}:${i}`;
      if (cle === pasAffiche) return;
      pasAffiche = cle;
      const liste = legendes.find((l) => Number(l.dataset.vue) === nombre);
      const etape = donnees.etapes[String(nombre)][i] || [];
      if (!liste) return;
      liste.replaceChildren(...etape.map(([j, couleur, duree]) => {
        const li = document.createElement("li");
        const carre = document.createElement("span");
        carre.className = "carre";
        carre.style.background = couleur;
        const nom = document.createElement("span");
        nom.className = "course__nom";
        nom.textContent = donnees.noms[j];
        const temps = document.createElement("span");
        temps.className = "course__duree";
        temps.textContent = duree;
        li.append(carre, nom, temps);
        return li;
      }));
    }

    // Photos écartées les unes des autres (au moins ECART px), dans l'ordre de leur courbe.
    const ECART = 30;
    function ecarter(visibles) {
      const total = bloc.clientHeight || 1;
      const bas = (Number(bloc.dataset.base) / (hauteur + 20)) * 100;   // ligne de l'axe : on ne descend pas dessous
      // Pas assez de place pour toutes les photos : elles se rapprochent (en se chevauchant un peu).
      const ecart = Math.min((ECART / total) * 100, bas / Math.max(visibles.length, 1));
      visibles.sort((a, b) => a.top - b.top);
      for (let k = 1; k < visibles.length; k++) {
        visibles[k].top = Math.max(visibles[k].top, visibles[k - 1].top + ecart);
      }
      for (let k = visibles.length - 1; k >= 0; k--) {
        const limite = k === visibles.length - 1 ? bas : visibles[k + 1].top - ecart;
        visibles[k].top = Math.min(visibles[k].top, limite);
      }
    }

    function placer(p) {
      progression = p;
      const x = gauche + (droite - gauche) * p;
      rideau.setAttribute("width", String(x + 3));
      const visibles = [];
      for (const { element, points, segments } of photos) {
        const segment = segments[nombre].find((s) => s.x0 <= x + 0.01 && x <= s.x1 + 0.01);
        element.hidden = !segment;
        if (!segment) continue;
        element.style.left = `${((x + 20) / largeur) * 100}%`;
        element.style.setProperty("--couleur", segment.couleur);
        // Le dessin fait hauteur + 20 (les dates dessous) : c'est la hauteur du bloc.
        visibles.push({ element, top: (hauteurA(points, x) / (hauteur + 20)) * 100 });
      }
      ecarter(visibles);
      visibles.forEach((v) => { v.element.style.top = `${v.top}%`; });
      let i = 0;
      while (i + 1 < donnees.xs.length && donnees.xs[i + 1] <= x + 0.01) i++;
      legende(i);
    }

    function montrer(n) {
      nombre = n;
      // toggleAttribute, pas .hidden : un élément SVG n'a pas de propriété hidden (bug du 13/12/2026).
      [...vues, ...legendes].forEach((e) => e.toggleAttribute("hidden", Number(e.dataset.vue) !== n));
      placer(progression);
    }

    function animer() {
      if (animation) cancelAnimationFrame(animation);
      bloc.classList.remove("course--attente");
      if (jouer) jouer.hidden = true;
      if (calme) {
        placer(1);
        return;
      }
      if (rejouer) rejouer.hidden = true;
      const debut = performance.now();
      function image(maintenant) {
        const p = Math.min((maintenant - debut) / DUREE_COURSE, 1);
        placer(p);
        if (p < 1) {
          animation = requestAnimationFrame(image);
        } else {
          animation = null;
          retenir(memoire);
          if (rejouer) rejouer.hidden = false;
        }
      }
      placer(0);
      animation = requestAnimationFrame(image);
    }

    if (pastilles) {
      pastilles.addEventListener("click", (evenement) => {
        const bouton = evenement.target.closest("[data-nombre]");
        if (!bouton) return;
        pastilles.querySelectorAll("[data-nombre]").forEach((b) => b.setAttribute("aria-checked", String(b === bouton)));
        montrer(Number(bouton.dataset.nombre));
      });
    }
    if (rejouer) rejouer.addEventListener("click", animer);
    if (jouer) jouer.addEventListener("click", animer);

    if (calme || dejaJouee(memoire)) {
      placer(1);
      if (rejouer && !calme) rejouer.hidden = false;
    } else {
      // Première fois : rien de dessiné, seulement « Jouer ».
      bloc.classList.add("course--attente");
      placer(0);
      if (jouer) jouer.hidden = false;
    }
  }

  // ---------- Horloge : la part choisie s'élargit et s'allonge vers l'extérieur ----------

  const DUREE_HORLOGE = 240; // ms
  const ALLONGE = 16;        // px du dessin : la part choisie sort du disque
  const ELARGI = 0.6;        // la part choisie prend 60 % de place en plus, les autres se serrent

  function horloge(bloc) {
    const centre = Number(bloc.dataset.centre);
    const interieur = Number(bloc.dataset.interieur);
    const exterieur = Number(bloc.dataset.exterieur);
    const parts = [...bloc.querySelectorAll(".horloge__part")];
    const valeur = bloc.querySelector(".horloge__valeur");
    const legende = bloc.querySelector(".horloge__legende");
    let ouverte = null;    // heure ouverte, ou null
    let fixee = false;     // ouverte par un clic : reste ouverte quand la souris s'en va
    let etat = 0;          // 0 = repos, 1 = part ouverte
    let animation = null;

    function point(rayon, angle) {
      const radians = ((angle - 90) * Math.PI) / 180;
      return `${(centre + rayon * Math.cos(radians)).toFixed(2)},${(centre + rayon * Math.sin(radians)).toFixed(2)}`;
    }

    function chemin(debut, fin, rayon) {
      return `M${point(interieur, debut)} L${point(rayon, debut)} A${rayon},${rayon} 0 0 1 ${point(rayon, fin)} `
        + `L${point(interieur, fin)} A${interieur},${interieur} 0 0 0 ${point(interieur, debut)} Z`;
    }

    function dessiner(heure, t) {
      if (heure === null || t === 0) {
        parts.forEach((p, h) => p.setAttribute("d", chemin(h * 15, (h + 1) * 15, exterieur)));
        return;
      }
      const large = 15 * (1 + ELARGI * t);
      const autres = (360 - large) / 23;
      const milieu = heure * 15 + 7.5;
      let angle = milieu + large / 2;
      parts[heure].setAttribute("d", chemin(milieu - large / 2, milieu + large / 2, exterieur + ALLONGE * t));
      for (let i = 1; i < 24; i++) {
        const h = (heure + i) % 24;
        parts[h].setAttribute("d", chemin(angle, angle + autres, exterieur));
        angle += autres;
      }
    }

    function texte(heure) {
      if (heure === null) {
        valeur.textContent = valeur.dataset.valeur;
        legende.textContent = legende.dataset.legende;
      } else {
        valeur.textContent = parts[heure].dataset.part;
        legende.textContent = parts[heure].dataset.tranche;
      }
    }

    function aller(heure, cible) {
      if (animation) cancelAnimationFrame(animation);
      parts.forEach((p, h) => p.setAttribute("aria-pressed", String(fixee && h === heure)));
      if (cible === 0) texte(null);
      if (calme) {
        etat = cible;
        dessiner(heure, etat);
        if (cible === 1) texte(heure);
        return;
      }
      const depart = etat;
      const debut = performance.now();
      function image(maintenant) {
        const t = Math.min((maintenant - debut) / DUREE_HORLOGE, 1);
        const douce = 1 - (1 - t) * (1 - t);
        etat = depart + (cible - depart) * douce;
        dessiner(heure, etat);
        if (t < 1) animation = requestAnimationFrame(image);
        else if (cible === 1) texte(heure); // le centre change une fois l'animation finie
      }
      animation = requestAnimationFrame(image);
    }

    function ouvrir(heure) {
      if (ouverte !== null && ouverte !== heure) {
        etat = 0; // une autre part : on repart du disque au repos
      }
      ouverte = heure;
      aller(heure, 1);
    }

    function fermer() {
      const heure = ouverte;
      ouverte = null;
      fixee = false;
      aller(heure, 0);
    }

    function choisir(heure) {
      if (fixee && ouverte === heure) {
        fermer(); // un second clic sur la même part la referme
      } else {
        fixee = true;
        ouvrir(heure);
      }
    }

    parts.forEach((part, heure) => {
      part.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse" && !fixee) ouvrir(heure); });
      part.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse" && !fixee) fermer(); });
      part.addEventListener("click", () => choisir(heure));
      part.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          choisir(heure);
        }
      });
    });
  }

  // ---------- Récap : « Voir plus » ajoute 5 éléments sur place ----------

  function voirPlus() {
    document.querySelectorAll("[data-voir-plus]").forEach((colonne) => {
      const bouton = colonne.querySelector("[data-plus]");
      if (!bouton) return;
      bouton.addEventListener("click", () => {
        const caches = [...colonne.querySelectorAll("li[hidden]")];
        caches.slice(0, 5).forEach((li) => { li.hidden = false; });
        bouton.hidden = caches.length <= 5;
      });
    });
  }

  function demarrer() {
    raccourcis();
    bascules();
    retour();
    document.querySelectorAll("[data-course]").forEach(course);
    document.querySelectorAll("[data-horloge]").forEach(horloge);
    voirPlus();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", demarrer);
  } else {
    demarrer();
  }
})();
