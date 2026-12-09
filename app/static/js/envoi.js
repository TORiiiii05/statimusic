// Envoi d'un export et suivi de l'import (Importer, Mes imports).
// 1. le serveur donne une autorisation d'envoi pour un seul fichier ;
// 2. le navigateur envoie le fichier directement dans le stockage privé ;
// 3. le serveur crée l'import, puis la page suit son avancement.
(function () {
  var script = document.currentScript;
  var formulaire = document.getElementById('envoi');
  if (!formulaire) return;
  var ADRESSES = {
    autorisation: script.dataset.autorisation,
    lancer: script.dataset.lancer,
    suivi: script.dataset.suivi,
  };
  var JETON = document.querySelector('meta[name="csrf-token"]').content;
  var TYPE_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
  var champ = formulaire.fichier;
  var nomChoisi = formulaire.querySelector('.depot__fichier');
  var bouton = formulaire.querySelector('button[type="submit"]');
  var suivi = document.getElementById('suivi');
  var rempli = suivi.querySelector('.suivi__rempli');
  var texte = suivi.querySelector('.suivi__texte');
  var erreur = suivi.querySelector('.message-erreur');
  var lienStats = suivi.querySelector('a');

  function envoyerJson(adresse, donnees) {
    return fetch(adresse, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': JETON },
      body: JSON.stringify(donnees || {}),
    }).then(function (reponse) {
      if (reponse.status === 429) throw new Error('Doucement ! Trop d’envois d’un coup. Réessaie plus tard.');
      if (!reponse.ok) throw new Error('Oups, souci de notre côté. Réessaie dans un instant.');
      return reponse.json();
    });
  }

  function montrerErreur(message) {
    erreur.textContent = message;
    erreur.hidden = false;
    bouton.disabled = false;
  }

  function choisir(fichier) {
    if (!fichier) return;
    var dt = new DataTransfer();
    dt.items.add(fichier);
    champ.files = dt.files;
    nomChoisi.textContent = fichier.name;
    nomChoisi.hidden = false;
    bouton.disabled = false;
  }

  champ.addEventListener('change', function () { choisir(champ.files[0]); });

  // Glisser-déposer sur ordinateur (marche sans être écrit, wireframes_v2.md).
  formulaire.addEventListener('dragover', function (e) {
    e.preventDefault();
    formulaire.classList.add('depot--survol');
  });
  formulaire.addEventListener('dragleave', function () { formulaire.classList.remove('depot--survol'); });
  formulaire.addEventListener('drop', function (e) {
    e.preventDefault();
    formulaire.classList.remove('depot--survol');
    choisir(e.dataTransfer.files[0]);
  });

  // Un raté de connexion (réseau, serveur occupé) ne coupe pas le suivi : on réessaie
  // un peu plus tard. Le message n'apparaît qu'après plusieurs ratés d'affilée.
  var ESSAIS_MAX = 6;
  var rates = 0;

  function rater(message, definitif) {
    rates += 1;
    if (definitif || rates >= ESSAIS_MAX) {
      montrerErreur(message || 'On n’arrive plus à suivre l’import, mais il continue sans toi. Reviens sur cette page dans quelques minutes.');
    } else {
      setTimeout(suivre, 2000 * rates);
    }
  }

  function suivre() {
    fetch(ADRESSES.suivi, { headers: { Accept: 'application/json' } }).then(function (reponse) {
      if (reponse.status === 401) return rater('Tu as été déconnecté. Reconnecte-toi : ton import continue.', true);
      if (reponse.status === 404) return rater('Cet import n’existe plus. Il a peut-être été retiré.', true);
      if (!reponse.ok) return rater();
      return reponse.json().then(afficher, function () { rater(); });
    }, function () { rater(); });
  }

  function afficher(etat) {
    rates = 0;
    erreur.hidden = true;
    rempli.style.width = etat.part + '%';
    texte.textContent = etat.texte;
    if (etat.statut === 'termine') {
      lienStats.hidden = false;
      bouton.disabled = !champ.files[0];
    } else if (etat.statut === 'erreur') {
      montrerErreur(etat.erreur);
    } else {
      setTimeout(suivre, 1500);
    }
  }

  // Retour sur la page pendant un import : le suivi reprend tout seul.
  if (suivi.dataset.reprendre) {
    suivi.hidden = false;
    bouton.disabled = true;
    texte.textContent = 'On reprend le suivi…';
    suivre();
  }

  formulaire.addEventListener('submit', function (evenement) {
    evenement.preventDefault();
    var fichier = champ.files[0];
    if (!fichier) return;
    bouton.disabled = true;
    suivi.hidden = false;
    erreur.hidden = true;
    rates = 0;
    lienStats.hidden = true;
    rempli.style.width = '0%';
    texte.textContent = 'Envoi du fichier';
    var fauxExport = formulaire.faux_export ? formulaire.faux_export.checked : false;

    envoyerJson(ADRESSES.autorisation).then(function (autorisation) {
      return fetch(autorisation.adresse, {
        method: 'PUT',
        headers: { 'Content-Type': TYPE_XLSX },
        body: fichier,
      });
    }).then(function (reponse) {
      if (!reponse.ok) throw new Error('Le fichier n’est pas passé (format .xlsx, 50 Mo au plus).');
      return envoyerJson(ADRESSES.lancer, { nom_fichier: fichier.name, faux_export: fauxExport });
    }).then(suivre).catch(function (e) { montrerErreur(e.message); });
  });
})();
