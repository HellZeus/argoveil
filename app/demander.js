const dessinerConseils = (() => {
  const etats = ['recue', 'cherche', 'attente', 'choisit', 'finie', 'pas_trouve', 'arretee'];
  const nomEtat = k => etats.includes(k) ? t('demander.etat.' + k) : '';
  const risques = ['sante', 'animal', 'electricite', 'gaz', 'chimie', 'feu'];
  const ouvert = q => ['recue', 'cherche', 'attente', 'choisit'].includes(q.etat);
  const cle = q => q.id || q.jeton;
  const liste = (lignes, type = 'ul') => lignes?.length
    ? `<${type}>${lignes.map(x => `<li>${esc(x)}</li>`).join('')}</${type}>` : '';
  let selection = '', conseil = null, occupe = false;

  function questions(q) {
    return `<form id="conseilReponses"><h3>${esc(t('demander.questions'))}</h3>${q.questions.map((x, i) => `
      <fieldset class="sujet"><legend>${esc(x.texte)}</legend>
        <div class="actions">${x.choix.filter(v => v && !['je ne sais pas', t('demander.jeNeSaisPas').toLowerCase()].includes(v.trim().toLowerCase())).map(v =>
          `<label class="conseilChoix"><input type="radio" name="choix${i}" value="${esc(v)}">${esc(v)}</label>`).join('')}
          <label class="conseilChoix"><input type="radio" name="choix${i}" value="">${esc(t('demander.jeNeSaisPas'))}</label>
        </div>
        <label for="conseilAutre${i}">${esc(t('demander.autre'))}</label>
        <input type="text" id="conseilAutre${i}" name="autre${i}" maxlength="160" data-autre="${i}" autocomplete="off">
      </fieldset>`).join('')}<button>${esc(t('demander.continuer'))}</button></form>`;
  }

  function resultat(q) {
    const r = q.resultat, fiche = r.a_suivre;
    const cites = new Set([r.choix, ...(r.autres || [])].flatMap(x => x.preuves || []));
    const source = id => (q.sources || []).find(s => s.id === id) || {};
    const lienSource = s => lien(s.url, s.titre || s.site || t('demander.lireSource'));
    const paragraphe = t => t ? `<p>${esc(t)}</p>` : '';
    return `<h3>${esc(t(q.genre === 'savoir' ? 'demander.maReponse' : 'demander.pourToi'))} : ${esc(r.choix.nom)}</h3>${paragraphe(r.choix.pourquoi)}
      ${r.a_verifier?.length ? `<h3>${esc(t('demander.aVerifier'))}</h3>${liste(r.a_verifier)}` : ''}
      ${fiche ? `<section class="fait"><h3>${esc(t('demander.fiche'))}</h3>
        ${fiche.materiel?.length ? `<h4>${esc(t('demander.materiel'))}</h4>${liste(fiche.materiel)}` : ''}
        ${fiche.etapes?.length ? `<h4>${esc(t('demander.etapes'))}</h4>${liste(fiche.etapes, 'ol')}` : ''}
        <div class="actions">${lienSource(source(fiche.source))}<button type="button" class="second" data-conseil-action="copier">${esc(t('demander.copier'))}</button></div></section>` : ''}
      ${r.autres?.length ? `<h3>${esc(t('demander.autresSolutions'))}</h3>${r.autres.slice(0, 2).map(x =>
        `<div class="fait"><h4>${esc(x.nom)}</h4>${paragraphe(x.quand)}${x.defaut ? `<p>${t('demander.defaut', {texte: esc(x.defaut)})}</p>` : ''}</div>`).join('')}` : ''}
      ${r.changerait ? `<h3>${esc(t('demander.changerait'))}</h3>${paragraphe(r.changerait)}` : ''}
      ${r.professionnel ? `<h3>${esc(t('demander.professionnel'))}</h3>${paragraphe(r.professionnel)}` : ''}
      ${paragraphe(['solide', 'probable', 'faible'].includes(r.confiance) ? t('demander.confiance', {texte: t('demander.conf.' + r.confiance)}) : '')}
      <details><summary>${esc(t('demander.preuves'))}</summary>${(q.preuves || []).filter(p => cites.has(p.id)).map(p => {
        const s = source(p.source);
        return `<div class="fait">${paragraphe(p.texte)}${p.citation ? `<blockquote>${esc(p.citation)}</blockquote>` : ''}
          ${lienSource(s)} ${s.officielle ? `<span class="badge verifie">${esc(t('demander.officielle'))}</span>` : ''}</div>`;
      }).join('')}</details>`;
  }

  function dessiner() {
    const demandes = E?.conseils || [];
    conseil = demandes.find(q => cle(q) === selection) || demandes[0] || null;
    selection = conseil ? cle(conseil) : '';
    const q = conseil, av = q?.avancement || {};
    const pause = q && ouvert(q) && (E.pause_main || E.etat === 'pause' ||
      E.etat.startsWith('attente de ton accord') || E.etat.startsWith('reprise dans'));
    $('conseilPause').classList.toggle('cache', !pause);
    $('conseilActuel').classList.toggle('cache', !q);
    poser('conseilListe', demandes.length ? `<ul>${demandes.map(x =>
      `<li><button type="button" class="second" data-conseil-id="${esc(cle(x))}"${cle(x) === selection ? ' aria-current="true"' : ''}>
        ${esc(x.demande)}<span class="detail"> · ${esc(nomEtat(x.etat))}</span></button></li>`).join('')}</ul>`
      : `<p>${esc(t('demander.aucune'))}</p>`);
    if (!q) {
      poser('conseilContenu', '');
      return;
    }
    poser('conseilTitre', esc(q.demande));
    poser('conseilNumero', q.id ? t('demander.numero', {n: esc(q.id.replace(/^D0*/, ''))}) : '');
    const recherche = ['recue', 'cherche', 'choisit'].includes(q.etat);
    const danger = q.etat === 'finie' && q.resultat?.danger;
    const urgence = risques.includes(q.risque) ? (q.risque === 'animal'
      ? t('demander.urgenceAnimal')
      : t('demander.urgence')) : '';
    poser('conseilDanger', [danger, urgence].filter(Boolean).map(t => `<p class="skills-grave">${esc(t)}</p>`).join(''));
    poser('conseilEtape', esc(av.texte && recherche ? av.texte : nomEtat(q.etat)));
    const total = Number(av.total) || 0;
    const fait = Math.max(0, Math.min(Number(av.fait) || 0, total));
    poser('conseilAvance', recherche ? `<progress aria-label="${esc(t('demander.avancement'))}"${total > 0
      ? ` max="${esc(total)}" value="${esc(fait)}"` : ''}></progress><p>${esc(t('demander.reduire'))}</p>` : '');
    poser('conseilContenu', q.etat === 'attente' ? questions(q) : q.etat === 'finie' && q.resultat?.choix ? resultat(q)
      : q.etat === 'pas_trouve' && q.manque ? `<p>${esc(q.manque)}</p>` : '');
    poser('conseilActions', q.id ? `${ouvert(q) ? `<button type="button" class="second" data-conseil-action="arreter">${esc(t('demander.arreter'))}</button>` : ''}
      <button type="button" class="second" data-conseil-action="effacer">${esc(t('demander.effacer'))}</button>` : '');
  }

  async function envoyer(corps, bouton) {
    if (occupe) return;
    occupe = bouton.disabled = true;
    $('conseilMessage').textContent = t('demander.envoi');
    try {
      const rep = await fetch('/conseil', {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(corps)
      });
      if (!rep.ok) throw new Error();
      const d = await rep.json();
      if (d.erreur) {
        $('conseilMessage').textContent = d.erreur;
        return;
      }
      E = d;
      if (corps.demande) {
        selection = '';
        $('conseilQuestion').value = '';
      }
      dessiner();
      $('conseilMessage').textContent = t(corps.effacer ? 'demander.effacee' : 'demander.transmise');
      ($('conseilActuel').classList.contains('cache') ? $('conseilQuestion') : $('conseilTitre')).focus();
    } catch {
      $('conseilMessage').textContent = t('demander.pasDeReponse');
    } finally {
      occupe = bouton.disabled = false;
    }
  }

  $('conseilForm').onsubmit = e => {
    e.preventDefault();
    envoyer({demande: $('conseilQuestion').value.trim()}, e.submitter || e.target.querySelector('button'));
  };
  $('conseilExemples').onclick = e => {
    const b = e.target.closest('button');
    if (!b) return;
    $('conseilQuestion').value = b.textContent.trim();
    $('conseilQuestion').focus();
  };
  $('conseilListe').onclick = e => {
    const b = e.target.closest('[data-conseil-id]');
    if (!b) return;
    selection = b.dataset.conseilId;
    poser('conseilContenu', '');
    dessiner();
    $('conseilTitre').focus();
  };
  $('conseilContenu').oninput = e => {
    const f = e.target.form;
    if (!f) return;
    if (e.target.matches('[data-autre]') && e.target.value.trim()) {
      const radio = f.elements[`choix${e.target.dataset.autre}`];
      if (radio instanceof RadioNodeList) radio.forEach(b => { b.checked = false; });
      else radio.checked = false;
    } else if (e.target.type === 'radio') {
      f.elements[`autre${e.target.name.slice(5)}`].value = '';
    }
  };
  $('conseilContenu').onsubmit = e => {
    e.preventDefault();
    const champs = new FormData(e.target);
    envoyer({id: conseil.id, reponses: conseil.questions.map((_, i) =>
      champs.get(`autre${i}`).trim() || champs.get(`choix${i}`) || '')}, e.submitter || e.target.querySelector('button'));
  };
  $('conseilActuel').onclick = async e => {
    const b = e.target.closest('[data-conseil-action]');
    if (!b) return;
    const action = b.dataset.conseilAction;
    if (action === 'copier') {
      const fiche = conseil.resultat.a_suivre;
      const s = conseil.sources.find(x => x.id === fiche.source);
      const texte = [conseil.resultat.choix.nom, t('demander.materiel'), ...fiche.materiel, t('demander.etapes'),
        ...fiche.etapes.map((t, i) => `${i + 1}. ${t}`), s?.url].filter(Boolean).join('\n');
      try {
        await navigator.clipboard.writeText(texte);
        $('conseilMessage').textContent = t('demander.copiee');
      } catch {
        $('conseilMessage').textContent = t('demander.copieEchec');
      }
      return;
    }
    if (action === 'effacer' && !confirm(t('demander.confirmer'))) return;
    envoyer({[action]: conseil.id}, b);
  };
  $('conseilReprendre').onclick = () => api('/reprendre', {}).then(() => window.dessiner?.());
  return dessiner;
})();
