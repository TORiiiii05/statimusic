// Envoi des exports et suivi des imports (Importer, Mes imports).
// 1. chaque fichier choisi est listé avec sa plateforme, devinée sur place (rien n'est envoyé) ;
// 2. pour chaque fichier, le serveur donne une autorisation d'envoi, puis le navigateur
//    l'envoie directement dans le stockage privé ;
// 3. le serveur crée un import par fichier, puis la page Traitement suit leur avancement
//    (Importer), ou le suivi continue sur place (Mes imports) : js/suivi.js.
// Le serveur revérifie tout : la détection ici sert seulement à prévenir tout de suite.
(function () {
  var script = document.currentScript;
  var formulaire = document.getElementById('envoi');
  if (!formulaire) return;
  var ADRESSES = {
    autorisation: script.dataset.autorisation,
    lancer: script.dataset.lancer,
    traitement: script.dataset.traitement,
  };
  var JETON = document.querySelector('meta[name="csrf-token"]').content;
  var TYPES = {
    xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    json: 'application/json',
    zip: 'application/zip',
    html: 'text/html',
  };
  var CODES = { Deezer: 'deezer', Spotify: 'spotify', YouTube: 'youtube' };
  var TAILLE_MAX = 50 * 1024 * 1024;   // limite du stockage gratuit de Supabase
  var FICHIERS_MAX = 10;
  var SOUCI = 'Oups, souci de notre côté. Réessaie dans un instant.';
  var REFUS = 'Ce fichier ne correspond pas à un historique d’écoute. Retire-le pour continuer.';
  var REFUS_GOOGLE_SANS_HISTORIQUE = 'Ce zip de Google ne contient pas ton historique YouTube. Dans Takeout, coche « YouTube et YouTube Music », avec « historique » dedans.';
  var REFUS_SPOTIFY_RAPIDE = 'C’est l’export rapide de Spotify (une seule année). Demande plutôt l’« historique de streaming étendu » : il contient tout, depuis tes débuts.';

  var champ = formulaire.fichier;
  var zone = formulaire.querySelector('.depot');
  var blocChoisis = formulaire.querySelector('.choisis');
  var liste = formulaire.querySelector('.choisis__liste');
  var modele = document.getElementById('depot-ligne');
  var bouton = formulaire.querySelector('button[type="submit"]');
  var blocSuivi = document.getElementById('suivi');
  var choisis = [];   // { fichier, extension, plateforme, refus, ligne }
  var enCours = false;

  function liberer() {
    enCours = false;
    mettreAJourBouton();
  }
  var suivi = window.creerSuivi(blocSuivi, { fini: liberer, erreur: liberer });

  // Détection ------------------------------------------------------------

  function extension(nom) {
    var point = nom.lastIndexOf('.');
    var ext = point < 0 ? '' : nom.slice(point + 1).toLowerCase();
    return ext === 'htm' ? 'html' : ext;
  }

  function lireTexte(morceau) {
    return new Promise(function (ok) {
      var lecteur = new FileReader();
      lecteur.onload = function () { ok(String(lecteur.result || '')); };
      lecteur.onerror = function () { ok(''); };
      lecteur.readAsText(morceau);
    });
  }

  // Renvoie { plateforme } ou { refus }.
  function detecter(fichier) {
    var ext = extension(fichier.name);
    if (fichier.size > TAILLE_MAX) {
      var conseil = {
        zip: ' Spotify : ouvre le zip et dépose plutôt ses fichiers .json, ils passent un par un. Google : refais l’export en ne cochant que l’historique YouTube.',
        html: ' Dépose plutôt le .zip de Google tel quel : il est bien plus léger.',
      };
      return Promise.resolve({ refus: 'Fichier trop lourd : 50 Mo au plus.' + (conseil[ext] || '') });
    }
    if (ext === 'html') return Promise.resolve({ plateforme: 'YouTube' });
    if (ext === 'xlsx') return Promise.resolve({ plateforme: 'Deezer' });
    if (ext === 'json') {
      return lireTexte(fichier.slice(0, 64 * 1024)).then(function (debut) {
        if (debut.indexOf('"ms_played"') >= 0) return { plateforme: 'Spotify' };
        if (debut.indexOf('"msPlayed"') >= 0) return { refus: REFUS_SPOTIFY_RAPIDE };
        if (debut.indexOf('"titleUrl"') >= 0 || debut.indexOf('"header"') >= 0) return { plateforme: 'YouTube' };
        return { refus: REFUS };
      });
    }
    if (ext === 'zip') {
      // Les noms des fichiers d'un zip sont écrits en clair à sa fin (sommaire) : pas besoin de le décompresser.
      return lireTexte(fichier.slice(Math.max(0, fichier.size - 256 * 1024))).then(function (fin) {
        if (fin.indexOf('Streaming_History_Audio_') >= 0) return { plateforme: 'Spotify' };
        if (fin.indexOf('StreamingHistory') >= 0) return { refus: REFUS_SPOTIFY_RAPIDE };
        if (fin.indexOf('watch-history.') >= 0) return { plateforme: 'YouTube' };
        if (fin.indexOf('Takeout/') >= 0) return { refus: REFUS_GOOGLE_SANS_HISTORIQUE };
        return { refus: REFUS };
      });
    }
    return Promise.resolve({ refus: REFUS });
  }

  // Liste des fichiers choisis ---------------------------------------------

  function mettreAJourBouton() {
    var refuse = choisis.some(function (c) { return c.refus || !c.plateforme; });
    bouton.disabled = enCours || !choisis.length || refuse;
    blocChoisis.hidden = !choisis.length;
  }

  function retirer(element) {
    choisis = choisis.filter(function (c) { return c !== element; });
    element.ligne.remove();
    mettreAJourBouton();
  }

  function ajouter(fichier) {
    var dejaLa = choisis.some(function (c) {
      return c.fichier.name === fichier.name && c.fichier.size === fichier.size;
    });
    if (dejaLa) return;
    var ligne = modele.content.firstElementChild.cloneNode(true);
    var element = { fichier: fichier, extension: extension(fichier.name), ligne: ligne };
    ligne.querySelector('.choisis__nom').textContent = fichier.name;
    ligne.querySelector('.choisis__plateforme').textContent = '…';
    ligne.querySelector('.choisis__retirer').setAttribute('aria-label', 'Retirer ' + fichier.name);
    ligne.querySelector('.choisis__retirer').addEventListener('click', function () {
      if (!enCours) retirer(element);
    });
    choisis.push(element);
    liste.appendChild(ligne);
    var verdict = choisis.length > FICHIERS_MAX
      ? Promise.resolve({ refus: FICHIERS_MAX + ' fichiers au plus par envoi.' })
      : detecter(fichier);
    verdict.then(function (resultat) {
      element.plateforme = resultat.plateforme;
      element.refus = resultat.refus;
      var nomPlateforme = ligne.querySelector('.choisis__plateforme');
      nomPlateforme.textContent = resultat.plateforme || '';
      nomPlateforme.hidden = !resultat.plateforme;
      if (resultat.refus) {
        ligne.classList.add('choisis__ligne--refusee');
        ligne.querySelector('.choisis__refus').hidden = false;
        ligne.querySelector('.choisis__refus-texte').textContent = resultat.refus;
      }
      mettreAJourBouton();
    });
    mettreAJourBouton();
  }

  function ajouterTous(fichiers) {
    if (enCours) return;
    Array.prototype.forEach.call(fichiers || [], ajouter);
  }

  champ.addEventListener('change', function () {
    ajouterTous(champ.files);
    champ.value = '';   // on peut rechoisir le même fichier après l'avoir retiré
  });

  // Glisser-déposer sur ordinateur (marche sans être écrit, wireframes_v2.md).
  formulaire.addEventListener('dragover', function (e) {
    e.preventDefault();
    zone.classList.add('depot--survol');
  });
  formulaire.addEventListener('dragleave', function () { zone.classList.remove('depot--survol'); });
  formulaire.addEventListener('drop', function (e) {
    e.preventDefault();
    zone.classList.remove('depot--survol');
    ajouterTous(e.dataTransfer.files);
  });

  // Envoi -----------------------------------------------------------------

  // Erreur dont le message est écrit pour la personne ; les autres (en anglais) ne s'affichent pas.
  function souci(message) {
    var erreur = new Error(message);
    erreur.lisible = true;
    return erreur;
  }

  function demander(adresse, options) {
    return fetch(adresse, options).catch(function () {
      throw souci('La connexion a coupé pendant l’envoi. Vérifie ton réseau, puis relance l’import.');
    });
  }

  function envoyerJson(adresse, donnees) {
    return demander(adresse, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': JETON },
      body: JSON.stringify(donnees || {}),
    }).then(function (reponse) {
      if (reponse.status === 401) throw souci('Tu as été déconnecté. Reconnecte-toi, puis relance l’import.');
      if (reponse.status === 429) throw souci('Doucement ! Trop d’envois d’un coup. Réessaie plus tard.');
      if (!reponse.ok) throw souci(SOUCI);
      return reponse.json();
    });
  }

  // Un fichier : autorisation, puis envoi direct dans le stockage privé.
  function envoyerFichier(element, numero, total) {
    suivi.ecrire(total > 1 ? 'Envoi du fichier ' + numero + ' sur ' + total : 'Envoi du fichier');
    return envoyerJson(ADRESSES.autorisation, { extension: element.extension }).then(function (autorisation) {
      return demander(autorisation.adresse, {
        method: 'PUT',
        headers: { 'Content-Type': TYPES[element.extension] },
        body: element.fichier,
      }).then(function (reponse) {
        if (!reponse.ok) throw souci('« ' + element.fichier.name + ' » n’est pas passé. Réessaie dans un instant.');
        return { fichier: autorisation.fichier, nom_fichier: element.fichier.name,
                 plateforme: CODES[element.plateforme] };
      });
    });
  }

  // Retour sur la page pendant un import : le suivi reprend tout seul.
  if (blocSuivi.dataset.reprendre) {
    suivi.preparer();
    enCours = true;
    mettreAJourBouton();
    suivi.ecrire('On reprend le suivi…');
    suivi.suivre();
  }

  formulaire.addEventListener('submit', function (evenement) {
    evenement.preventDefault();
    if (bouton.disabled) return;
    var aEnvoyer = choisis.slice();
    enCours = true;
    mettreAJourBouton();
    suivi.preparer();
    var fauxExport = formulaire.faux_export ? formulaire.faux_export.checked : false;

    // Un fichier après l'autre : un gros envoi à la fois passe mieux sur un téléphone.
    var envoyes = [];
    aEnvoyer.reduce(function (precedent, element, i) {
      return precedent.then(function () {
        return envoyerFichier(element, i + 1, aEnvoyer.length).then(function (envoye) { envoyes.push(envoye); });
      });
    }, Promise.resolve()).then(function () {
      return envoyerJson(ADRESSES.lancer, { fichiers: envoyes, faux_export: fauxExport });
    }).then(function () {
      if (ADRESSES.traitement) {
        window.location.assign(ADRESSES.traitement);
        return;
      }
      aEnvoyer.forEach(retirer);
      enCours = true;
      mettreAJourBouton();
      suivi.suivre();
    }).catch(function (e) { suivi.echouer('envoi', e.lisible ? e.message : SOUCI); });
  });
})();
