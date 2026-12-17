/* Le texte des fichiers publics et de l'IA reste du texte, même s'il contient du HTML. */
const ouvrirSkills = (() => {
  const erreurs = {
    adresse: 'Colle une adresse GitHub en https, ou qui commence par github.com/.',
    introuvable: 'Impossible de trouver ce projet. Vérifie l’adresse ou s’il est bien public sur GitHub.',
    trop_gros: 'Ce projet contient trop de fichiers ou de texte pour être lu ici. Colle plutôt le lien direct vers le dossier du skill.',
    sans_readme: 'Aucun skill ni fichier de présentation trouvé dans ce projet.',
    illisible: 'Le fichier de présentation ou le fichier du skill n’a pas pu être lu comme du texte.',
    lecture: 'La lecture a été interrompue. Réessaie dans un moment.',
    occupe: 'Une lecture est déjà en cours. Réessaie quand elle est terminée.',
    choix: 'La liste des skills a changé ou n’est plus ouverte. Analyse de nouveau le lien.',
    fiche: 'Cette fiche n’est plus dans ta liste.'
  };
  const vide = 'Colle une adresse GitHub ci-dessus pour comprendre ce que fait un skill avant de l’utiliser.';
  const lecture = 'Lecture des fichiers en cours… Cela prend quelques secondes. Rien n’est installé sur ton PC.';
  const dateFr = new Intl.DateTimeFormat('fr', {dateStyle:'long', timeZone:'UTC'});
  const jour = d => dateFr.format(new Date(`${d}T00:00:00Z`));
  let id = '', occupe = false, attente = false, dernier = null, listeVue = '', ficheVue = '';

  function element(balise, texte) {
    const noeud = document.createElement(balise);
    if (texte) noeud.textContent = texte;
    return noeud;
  }

  function bouton(texte, action) {
    const b = element('button', texte);
    b.type = 'button';
    b.className = 'second';
    b.onclick = action;
    return b;
  }

  function message(texte, etat = '', reessayer = false) {
    $('skillsEtat').textContent = texte;
    $('skillsMessage').dataset.etat = etat;
    $('skillsMessage').hidden = !texte;
    $('skillsReessayer').hidden = !reessayer;
    $('skillsChoix').replaceChildren();
  }

  async function requete(corps) {
    const url = corps || !id ? '/skills' : `/skills?id=${encodeURIComponent(id)}`;
    const options = {headers:{'X-Argoveil-Skills':'1'}, cache:'no-store'};
    if (corps) {
      options.method = 'POST';
      options.headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(corps);
    }
    const r = await fetch(url, options);
    if (!r.ok) throw new Error();
    return r.json();
  }

  function afficherListes(d) {
    const cle = JSON.stringify([d.essayes, d.fiches]);
    if (listeVue === cle) return;
    listeVue = cle;
    const essayes = $('skillsEssayes');
    essayes.replaceChildren();
    if (d.essayes.length) {
      const liste = element('ul');
      for (const essai of d.essayes) liste.append(element('li', essai.nom));
      essayes.append(liste);
    } else {
      essayes.textContent = 'Aucun pour l’instant. Nous n’y mettons que ce que nous avons vraiment essayé.';
    }
    const personnels = $('skillsPersonnels');
    personnels.replaceChildren();
    if (!d.fiches.length) {
      personnels.textContent = 'Tu n’as encore ajouté aucune fiche.';
      return;
    }
    const liste = element('ul');
    for (const f of d.fiches) {
      const item = element('li');
      const ouvrir = bouton('', () => ouvrirFiche(f.id));
      ouvrir.append(element('q', f.nom), document.createTextNode(` · lue le ${jour(f.lu_le)}`));
      item.append(ouvrir);
      liste.append(item);
    }
    personnels.append(liste);
  }

  function afficherFiche(f, donnerFocus) {
    const carte = $('skillsFiche');
    attente = f?.etat === 'attente';
    const cle = JSON.stringify(f);
    if (ficheVue === cle) {
      if (donnerFocus && f) carte.querySelector('h2').focus();
      return;
    }
    ficheVue = cle;
    carte.hidden = !f;
    if (!f) {
      carte.replaceChildren();
      return;
    }
    const titre = element('h2');
    titre.tabIndex = -1;
    titre.append(element('q', f.nom));
    carte.replaceChildren(titre, element('p', 'Non contrôlé · Rien ne s’installe depuis cette page.'));
    if (f.grave) {
      const grave = element('p', 'Alerte importante repérée : les fichiers lus contiennent une action à examiner. Elle peut toucher ton ordinateur ou tes données. Lis les détails avant de décider.');
      grave.className = 'skills-grave';
      carte.append(grave);
    }
    const etat = element('p', attente ? 'Explication en préparation' :
      f.etat === 'echec' ? 'L’IA du PC n’a pas pu expliquer cette fiche. Tu peux demander une nouvelle lecture.' :
        'L’IA de ton PC a écrit les passages indiqués comme tels. Elle peut se tromper.');
    etat.setAttribute('role', 'status');
    carte.append(etat);
    const q = f.explication || {};
    const details = element('dl');
    const ligne = (libelle, contenu) => {
      const dd = element('dd');
      dd.append(contenu || (attente ? 'L’IA de ton PC l’écrira quand ta carte sera libre.' : 'Pas indiqué dans le texte lu.'));
      details.append(element('dt', libelle), dd);
    };
    const citation = (texte, source) => {
      if (!texte) return null;
      const bloc = element('div');
      bloc.append(element('small', source), element('blockquote', texte));
      return bloc;
    };
    const ia = texte => citation(texte, 'Explication de l’IA du PC');
    const texte = valeur => citation(valeur, 'Extrait du texte public');
    ligne('À quoi ça sert', ia(q.en_une_phrase) || texte(f.description));
    ligne(f.projet ? 'Pour qui et par où commencer' : 'Pour qui',
      ia([q.pour_qui, f.projet ? q.faisabilite : ''].filter(Boolean).join(' ')));
    const alertes = element('div');
    if (!f.alertes.length) {
      alertes.append(element('p', 'Les contrôles n’ont rien repéré dans le texte lu. Il peut rester des problèmes.'));
    } else {
      const liste = element('ul');
      for (const a of f.alertes) {
        liste.append(element('li', `${a.constat} ${a.precaution}${a.nombre > 1 ? ` (${a.nombre} endroits)` : ''}`));
      }
      alertes.append(liste);
    }
    for (const constat of f.constats || []) {
      if (constat) alertes.append(ia(constat));
    }
    if (f.projet && q.risques) alertes.append(ia(q.risques));
    ligne('Alertes trouvées', alertes);
    ligne('Ce qu’il peut faire sur le PC', ia([q.ce_que_ca_ajoute, q.donnees_qui_peuvent_sortir].filter(Boolean).join(' ')));
    ligne('Dernière mise à jour de la version lue', jour(f.modifie_le));
    ligne('Licence', texte(f.licence) || ia(q.licence_lue));
    ligne('Ce qui reste après l’avoir enlevé', ia(q.reste_apres));
    ligne('Comment l’enlever', ia(q.retrait));
    carte.append(details);
    carte.append(element('p', `Version lue le ${jour(f.lu_le)} · ${f.version}`));
    if (f.ignores) carte.append(element('p', `Fichiers ignorés pendant la lecture : ${f.ignores}.`));
    if (f.partielle) carte.append(element('p', 'L’IA n’a expliqué qu’une partie du texte lu.'));
    const actions = element('div');
    actions.className = 'actions';
    actions.append(
      bouton('Relire', () => agir({action:'relire', id:f.id}, true)),
      bouton('Supprimer la fiche', () => agir({action:'supprimer', id:f.id})),
    );
    carte.append(actions);
    if (donnerFocus && !$('pageSkills').classList.contains('cache')) titre.focus();
  }

  async function charger(focus = false) {
    const d = await requete();
    if (d.erreur) throw new Error();
    afficherListes(d);
    afficherFiche(d.fiche, focus);
  }

  async function ouvrirFiche(i) {
    if (occupe) return;
    occupe = true;
    try {
      id = i;
      message('');
      await charger(true);
    } catch {
      message(erreurs.lecture, 'erreur');
    } finally {
      occupe = false;
    }
  }

  async function agir(corps, lire = false) {
    if (occupe) return;
    occupe = true;
    const envoyer = $('skillsForm').querySelector('button');
    envoyer.disabled = true;
    dernier = corps;
    if (lire) message(lecture, 'lecture');
    try {
      const d = await requete(corps);
      if (d.erreur) {
        message(erreurs[d.erreur] || erreurs.lecture, 'erreur',
          ['introuvable', 'lecture', 'occupe'].includes(d.erreur) && lire);
        return;
      }
      if (d.choix) {
        id = '';
        afficherFiche(null);
        message('Plusieurs skills trouvés. Choisis celui que tu veux lire.');
        const liste = element('ul');
        d.choix.forEach((nom, n) => {
          const item = element('li');
          const choisir = bouton('', () => agir({action:'choisir', id:d.jeton, choix:n}, true));
          choisir.append(element('q', nom));
          item.append(choisir);
          liste.append(item);
        });
        $('skillsChoix').append(liste);
        liste.querySelector('button').focus();
        return;
      }
      id = d.id || '';
      message(d.supprime ? 'Fiche retirée de ta liste.' : '');
      await charger(!d.supprime);
      if (d.supprime) $('skillsAdresse').focus();
    } catch {
      message(erreurs.lecture, 'erreur', lire);
    } finally {
      occupe = false;
      envoyer.disabled = false;
    }
  }

  $('skillsForm').onsubmit = e => {
    e.preventDefault();
    agir({action:'lire', adresse:$('skillsAdresse').value}, true);
  };
  $('skillsReessayer').onclick = () => agir(dernier, true);

  async function actualiser() {
    if (occupe) return;
    occupe = true;
    try {
      await charger();
    } catch {
      message(erreurs.lecture, 'erreur');
    } finally {
      occupe = false;
    }
  }

  setInterval(() => {
    if (attente && !$('pageSkills').classList.contains('cache')) actualiser();
  }, 4000);

  $('skillsAdresse').addEventListener('input', () => {
    if (!occupe && !$('skillsFiche').hidden && !$('skillsMessage').hidden) message('');
    if (!occupe && !id && !$('skillsChoix').children.length) message(vide);
  });
  return actualiser;
})();
