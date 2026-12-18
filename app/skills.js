/* Le texte des fichiers publics et de l'IA reste du texte, même s'il contient du HTML. */
const ouvrirSkills = (() => {
  const codesErreur = ['adresse', 'introuvable', 'trop_gros', 'sans_readme', 'illisible', 'lecture', 'occupe', 'choix', 'fiche'];
  const erreur = c => t('skills.erreur.' + (codesErreur.includes(c) ? c : 'lecture'));
  const jour = d => new Intl.DateTimeFormat(LANGUE === 'en' ? 'en' : 'fr', {dateStyle:'long', timeZone:'UTC'}).format(new Date(`${d}T00:00:00Z`));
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
    const cle = JSON.stringify([d.essayes, d.fiches, LANGUE]);
    if (listeVue === cle) return;
    listeVue = cle;
    const essayes = $('skillsEssayes');
    essayes.replaceChildren();
    if (d.essayes.length) {
      const liste = element('ul');
      for (const essai of d.essayes) liste.append(element('li', essai.nom));
      essayes.append(liste);
    } else {
      essayes.textContent = t('skills.aucunEssaye');
    }
    const personnels = $('skillsPersonnels');
    personnels.replaceChildren();
    if (!d.fiches.length) {
      personnels.textContent = t('skills.aucuneFiche');
      return;
    }
    const liste = element('ul');
    for (const f of d.fiches) {
      const item = element('li');
      const ouvrir = bouton('', () => ouvrirFiche(f.id));
      ouvrir.append(element('q', f.nom), document.createTextNode(t('skills.lueLe', {date: jour(f.lu_le)})));
      item.append(ouvrir);
      liste.append(item);
    }
    personnels.append(liste);
  }

  function afficherFiche(f, donnerFocus) {
    const carte = $('skillsFiche');
    attente = f?.etat === 'attente';
    const cle = JSON.stringify([f, LANGUE]);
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
    carte.replaceChildren(titre, element('p', t('skills.nonControle')));
    if (f.grave) {
      const grave = element('p', t('skills.grave'));
      grave.className = 'skills-grave';
      carte.append(grave);
    }
    const etat = element('p', attente ? t('skills.enPreparation') :
      f.etat === 'echec' ? t('skills.echec') : t('skills.iaPeutSeTromper'));
    etat.setAttribute('role', 'status');
    carte.append(etat);
    const q = f.explication || {};
    const details = element('dl');
    const ligne = (libelle, contenu) => {
      const dd = element('dd');
      dd.append(contenu || (attente ? t('skills.ecritePlusTard') : t('skills.pasIndique')));
      details.append(element('dt', libelle), dd);
    };
    const citation = (texte, source) => {
      if (!texte) return null;
      const bloc = element('div');
      bloc.append(element('small', source), element('blockquote', texte));
      return bloc;
    };
    const ia = texte => citation(texte, t('skills.explicationIa'));
    const texte = valeur => citation(valeur, t('skills.extraitPublic'));
    ligne(t('skills.aQuoiSert'), ia(q.en_une_phrase) || texte(f.description));
    ligne(f.projet ? t('skills.pourQuiCommencer') : t('skills.pourQui'),
      ia([q.pour_qui, f.projet ? q.faisabilite : ''].filter(Boolean).join(' ')));
    const alertes = element('div');
    if (!f.alertes.length) {
      alertes.append(element('p', t('skills.rienRepere')));
    } else {
      const liste = element('ul');
      for (const a of f.alertes) {
        liste.append(element('li', `${a.constat} ${a.precaution}${a.nombre > 1 ? t('skills.endroits', {n: a.nombre}) : ''}`));
      }
      alertes.append(liste);
    }
    for (const constat of f.constats || []) {
      if (constat) alertes.append(ia(constat));
    }
    if (f.projet && q.risques) alertes.append(ia(q.risques));
    ligne(t('skills.alertes'), alertes);
    ligne(t('skills.cePeutFaire'), ia([q.ce_que_ca_ajoute, q.donnees_qui_peuvent_sortir].filter(Boolean).join(' ')));
    ligne(t('skills.derniereMaj'), jour(f.modifie_le));
    ligne(t('skills.licence'), texte(f.licence) || ia(q.licence_lue));
    ligne(t('skills.resteApres'), ia(q.reste_apres));
    ligne(t('skills.commentEnlever'), ia(q.retrait));
    carte.append(details);
    carte.append(element('p', t('skills.versionLue', {date: jour(f.lu_le), version: f.version})));
    if (f.ignores) carte.append(element('p', t('skills.ignores', {n: f.ignores})));
    if (f.partielle) carte.append(element('p', t('skills.partielle')));
    const actions = element('div');
    actions.className = 'actions';
    actions.append(
      bouton(t('skills.relire'), () => agir({action:'relire', id:f.id}, true)),
      bouton(t('skills.supprimer'), () => agir({action:'supprimer', id:f.id})),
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
      message(erreur('lecture'), 'erreur');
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
    if (lire) message(t('skills.lectureEnCours'), 'lecture');
    try {
      const d = await requete(corps);
      if (d.erreur) {
        message(erreur(d.erreur), 'erreur',
          ['introuvable', 'lecture', 'occupe'].includes(d.erreur) && lire);
        return;
      }
      if (d.choix) {
        id = '';
        afficherFiche(null);
        message(t('skills.plusieurs'));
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
      message(d.supprime ? t('skills.retiree') : '');
      await charger(!d.supprime);
      if (d.supprime) $('skillsAdresse').focus();
    } catch {
      message(erreur('lecture'), 'erreur', lire);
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
      message(erreur('lecture'), 'erreur');
    } finally {
      occupe = false;
    }
  }

  setInterval(() => {
    if (attente && !$('pageSkills').classList.contains('cache')) actualiser();
  }, 4000);

  $('skillsAdresse').addEventListener('input', () => {
    if (!occupe && !$('skillsFiche').hidden && !$('skillsMessage').hidden) message('');
    if (!occupe && !id && !$('skillsChoix').children.length) message(t('skills.vide'));
  });
  return actualiser;
})();
