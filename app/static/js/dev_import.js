// Page de développement /dev/import : envoi d'un export et suivi de l'import.
// 1. le serveur donne une autorisation d'envoi pour un seul fichier ;
// 2. le navigateur envoie le fichier directement dans le stockage privé ;
// 3. le serveur crée l'import, puis la page suit son avancement.
(function () {
  var formulaire = document.getElementById('envoi');
  if (!formulaire) return;
  var suivi = document.getElementById('suivi');
  var rempli = suivi.querySelector('.suivi__rempli');
  var texte = suivi.querySelector('.suivi__texte');
  var erreur = suivi.querySelector('.message-erreur');
  var lienStats = suivi.querySelector('a');
  var TYPE_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';

  function envoyerJson(adresse, donnees) {
    return fetch(adresse, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(donnees || {}),
    }).then(function (reponse) {
      if (!reponse.ok) throw new Error('Le serveur a répondu ' + reponse.status + '.');
      return reponse.json();
    });
  }

  function montrerErreur(message) {
    erreur.textContent = message;
    erreur.hidden = false;
    formulaire.querySelector('button').disabled = false;
  }

  function suivre() {
    fetch('/dev/import/suivi').then(function (reponse) {
      if (!reponse.ok) throw new Error('Suivi impossible (' + reponse.status + ').');
      return reponse.json();
    }).then(function (etat) {
      rempli.style.width = etat.part + '%';
      texte.textContent = etat.texte;
      if (etat.statut === 'termine') {
        lienStats.hidden = false;
      } else if (etat.statut === 'erreur') {
        montrerErreur(etat.erreur);
      } else {
        setTimeout(suivre, 1000);
      }
    }).catch(function (e) { montrerErreur(e.message); });
  }

  formulaire.addEventListener('submit', function (evenement) {
    evenement.preventDefault();
    var fichier = formulaire.fichier.files[0];
    if (!fichier) return;
    formulaire.querySelector('button').disabled = true;
    suivi.hidden = false;
    erreur.hidden = true;
    lienStats.hidden = true;
    rempli.style.width = '0%';
    texte.textContent = 'Envoi du fichier';

    envoyerJson('/dev/import/autorisation').then(function (autorisation) {
      return fetch(autorisation.adresse, {
        method: 'PUT',
        headers: { 'Content-Type': TYPE_XLSX },
        body: fichier,
      });
    }).then(function (reponse) {
      if (!reponse.ok) throw new Error('Envoi refusé par le stockage (' + reponse.status + ').');
      return envoyerJson('/dev/import/lancer', { faux_export: formulaire.faux_export.checked });
    }).then(suivre).catch(function (e) { montrerErreur(e.message); });
  });
})();
