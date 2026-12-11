// Envoi des exports et suivi des imports (Importer, Mes imports).
// 1. chaque fichier choisi est listé avec sa plateforme, devinée sur place (rien n'est envoyé) ;
// 2. pour chaque fichier, le serveur donne une autorisation d'envoi, puis le navigateur
//    l'envoie directement dans le stockage privé ;
// 3. le serveur crée un import par fichier, puis la page suit leur avancement.
// Le serveur revérifie tout : la détection ici sert seulement à prévenir tout de suite.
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
  var TYPES = {
    xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    json: 'application/json',
    zip: 'application/zip',
    html: 'text/html',
  };
  var CODES = { Deezer: 'deezer', Spotify: 'spotify', YouTube: 'youtube' };
  var TAILLE_MAX = 50 * 1024 * 1024;   // limite du stockage gratuit de Supabase
  var FICHIERS_MAX = 10;
  var REFUS = 'Ce fichier ne correspond pas à un historique d’écoute.';
  var REFUS_GOOGLE_SANS_HISTORIQUE = 'Ce zip de Google ne contient pas ton historique YouTube. Dans Takeout, coche « YouTube et YouTube Music », avec « historique » dedans.';
  var REFUS_SPOTIFY_RAPIDE = 'C’est l’export rapide de Spotify (une seule année). Demande plutôt l’« historique de streaming étendu » : il contient tout, depuis tes débuts.';

  var champ = formulaire.fichier;
  var liste = formulaire.querySelector('.depot__liste');
  var modele = document.getElementById('depot-ligne');
  var bouton = formulaire.querySelector('button[type="submit"]');
  var suivi = document.getElementById('suivi');
  var rempli = suivi.querySelector('.suivi__rempli');
  var texte = suivi.querySelector('.suivi__texte');
  var erreur = suivi.querySelector('.message-erreur');
  var lienStats = suivi.querySelector('a');
  var choisis = [];   // { fichier, extension, plateforme, refus, ligne }
  var enCours = false;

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
    liste.hidden = !choisis.length;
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
    ligne.querySelector('.depot__nom').textContent = fichier.name;
    ligne.querySelector('.depot__plateforme').textContent = '…';
    ligne.querySelector('.depot__retirer').addEventListener('click', function () {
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
      var nomPlateforme = ligne.querySelector('.depot__plateforme');
      nomPlateforme.textContent = resultat.plateforme || '';
      nomPlateforme.hidden = !resultat.plateforme;
      if (resultat.refus) {
        ligne.querySelector('.depot__refus').hidden = false;
        ligne.querySelector('.depot__refus-texte').textContent = resultat.refus;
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
    formulaire.classList.add('depot--survol');
  });
  formulaire.addEventListener('dragleave', function () { formulaire.classList.remove('depot--survol'); });
  formulaire.addEventListener('drop', function (e) {
    e.preventDefault();
    formulaire.classList.remove('depot--survol');
    ajouterTous(e.dataTransfer.files);
  });

  // Envoi -----------------------------------------------------------------

  function envoyerJson(adresse, donnees) {
    return fetch(adresse, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': JETON },
      body: JSON.stringify(donnees || {}),
    }).then(function (reponse) {
      if (reponse.status === 429) throw new Error('Doucement ! Trop d’envois d’un coup. Réessaie plus tard.');
      if (!reponse.ok) throw new Error('Oups, souci de notre côté. Réessaie dans un instant.');
      return reponse.json();
    });
  }

  function montrerErreur(message) {
    erreur.textContent = message;
    erreur.hidden = false;
    enCours = false;
    mettreAJourBouton();
  }

  // Un fichier : autorisation, puis envoi direct dans le stockage privé.
  function envoyerFichier(element, numero, total) {
    texte.textContent = total > 1 ? 'Envoi du fichier ' + numero + ' sur ' + total : 'Envoi du fichier';
    return envoyerJson(ADRESSES.autorisation, { extension: element.extension }).then(function (autorisation) {
      return fetch(autorisation.adresse, {
        method: 'PUT',
        headers: { 'Content-Type': TYPES[element.extension] },
        body: element.fichier,
      }).then(function (reponse) {
        if (!reponse.ok) throw new Error('« ' + element.fichier.name + ' » n’est pas passé. Réessaie dans un instant.');
        return { fichier: autorisation.fichier, nom_fichier: element.fichier.name,
                 plateforme: CODES[element.plateforme] };
      });
    });
  }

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
      enCours = false;
      if (etat.erreur) {   // un des fichiers n'est pas passé, les autres oui
        erreur.textContent = etat.erreur;
        erreur.hidden = false;
      }
      mettreAJourBouton();
    } else if (etat.statut === 'erreur') {
      montrerErreur(etat.erreur);
    } else {
      setTimeout(suivre, 1500);
    }
  }

  // Retour sur la page pendant un import : le suivi reprend tout seul.
  if (suivi.dataset.reprendre) {
    suivi.hidden = false;
    enCours = true;
    mettreAJourBouton();
    texte.textContent = 'On reprend le suivi…';
    suivre();
  }

  formulaire.addEventListener('submit', function (evenement) {
    evenement.preventDefault();
    if (bouton.disabled) return;
    var aEnvoyer = choisis.slice();
    enCours = true;
    mettreAJourBouton();
    suivi.hidden = false;
    erreur.hidden = true;
    rates = 0;
    lienStats.hidden = true;
    rempli.style.width = '0%';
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
      aEnvoyer.forEach(retirer);
      enCours = true;
      mettreAJourBouton();
      suivre();
    }).catch(function (e) { montrerErreur(e.message); });
  });
})();
