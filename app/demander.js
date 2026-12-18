const dessinerConseils = (() => {
  const etats = {
    recue: 'Question reçue',
    cherche: 'Recherche en cours',
    attente: 'À toi de répondre',
    choisit: 'Je compare les solutions',
    finie: 'Réponse prête',
    pas_trouve: 'Pas de réponse trouvée',
    arretee: 'Recherche arrêtée'
  };
  const confiance = {
    solide: 'Plusieurs sources différentes disent pareil.',
    probable: 'Les sources vont dans le même sens. Il reste des points à vérifier.',
    faible: 'Les sources donnent peu de certitudes.'
  };
  const risques = ['sante', 'animal', 'electricite', 'gaz', 'chimie', 'feu'];
  const ouvert = q => ['recue', 'cherche', 'attente', 'choisit'].includes(q.etat);
  const cle = q => q.id || q.jeton;
  const liste = (lignes, type = 'ul') => lignes?.length
    ? `<${type}>${lignes.map(x => `<li>${esc(x)}</li>`).join('')}</${type}>` : '';
  let selection = '', conseil = null, occupe = false;

  function questions(q) {
    return `<form id="conseilReponses"><h3>Quelques questions pour choisir</h3>${q.questions.map((x, i) => `
      <fieldset class="sujet"><legend>${esc(x.texte)}</legend>
        <div class="actions">${x.choix.filter(v => v && v.trim().toLowerCase() !== 'je ne sais pas').map(v =>
          `<label class="conseilChoix"><input type="radio" name="choix${i}" value="${esc(v)}">${esc(v)}</label>`).join('')}
          <label class="conseilChoix"><input type="radio" name="choix${i}" value="">Je ne sais pas</label>
        </div>
        <label for="conseilAutre${i}">Autre</label>
        <input type="text" id="conseilAutre${i}" name="autre${i}" maxlength="160" data-autre="${i}" autocomplete="off">
      </fieldset>`).join('')}<button>Continuer</button></form>`;
  }

  function resultat(q) {
    const r = q.resultat, fiche = r.a_suivre;
    const cites = new Set([r.choix, ...(r.autres || [])].flatMap(x => x.preuves || []));
    const source = id => (q.sources || []).find(s => s.id === id) || {};
    const lienSource = s => lien(s.url, s.titre || s.site || 'Lire la source');
    const paragraphe = t => t ? `<p>${esc(t)}</p>` : '';
    return `<h3>${q.genre === 'savoir' ? 'Ma réponse' : 'Pour toi, je prends'} : ${esc(r.choix.nom)}</h3>${paragraphe(r.choix.pourquoi)}
      ${r.a_verifier?.length ? `<h3>Ce qu’il faut vérifier</h3>${liste(r.a_verifier)}` : ''}
      ${fiche ? `<section class="fait"><h3>La fiche à suivre</h3>
        ${fiche.materiel?.length ? `<h4>Ce qu’il te faut</h4>${liste(fiche.materiel)}` : ''}
        ${fiche.etapes?.length ? `<h4>Étapes</h4>${liste(fiche.etapes, 'ol')}` : ''}
        <div class="actions">${lienSource(source(fiche.source))}<button type="button" class="second" data-conseil-action="copier">Copier</button></div></section>` : ''}
      ${r.autres?.length ? `<h3>Les autres bonnes solutions</h3>${r.autres.slice(0, 2).map(x =>
        `<div class="fait"><h4>${esc(x.nom)}</h4>${paragraphe(x.quand)}${x.defaut ? `<p>Défaut&nbsp;: ${esc(x.defaut)}</p>` : ''}</div>`).join('')}` : ''}
      ${r.changerait ? `<h3>Ce qui changerait mon choix</h3>${paragraphe(r.changerait)}` : ''}
      ${r.professionnel ? `<h3>Quand appeler un professionnel</h3>${paragraphe(r.professionnel)}` : ''}
      ${paragraphe(Object.hasOwn(confiance, r.confiance) ? `Confiance : ${confiance[r.confiance]}` : '')}
      <details><summary>Voir les preuves</summary>${(q.preuves || []).filter(p => cites.has(p.id)).map(p => {
        const s = source(p.source);
        return `<div class="fait">${paragraphe(p.texte)}${p.citation ? `<blockquote>${esc(p.citation)}</blockquote>` : ''}
          ${lienSource(s)} ${s.officielle ? '<span class="badge verifie">source officielle</span>' : ''}</div>`;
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
        ${esc(x.demande)}<span class="detail"> · ${esc(etats[x.etat])}</span></button></li>`).join('')}</ul>`
      : '<p>Aucune demande pour le moment.</p>');
    if (!q) {
      poser('conseilContenu', '');
      return;
    }
    poser('conseilTitre', esc(q.demande));
    poser('conseilNumero', q.id ? `Demande n° ${esc(q.id.replace(/^D0*/, ''))}` : '');
    const recherche = ['recue', 'cherche', 'choisit'].includes(q.etat);
    const danger = q.etat === 'finie' && q.resultat?.danger;
    const urgence = risques.includes(q.risque) ? (q.risque === 'animal'
      ? "Si c'est urgent ou si un animal est en danger, n'attends pas : appelle un vétérinaire."
      : "Si c'est urgent ou si quelqu'un est en danger, n'attends pas : appelle le 112 (Europe) ou un professionnel.") : '';
    poser('conseilDanger', [danger, urgence].filter(Boolean).map(t => `<p class="skills-grave">${esc(t)}</p>`).join(''));
    poser('conseilEtape', esc(av.texte && recherche ? av.texte : etats[q.etat]));
    const total = Number(av.total) || 0;
    const fait = Math.max(0, Math.min(Number(av.fait) || 0, total));
    poser('conseilAvance', recherche ? `<progress aria-label="Avancement de la recherche"${total > 0
      ? ` max="${esc(total)}" value="${esc(fait)}"` : ''}></progress><p>Tu peux réduire la fenêtre, je continue. Si tu la fermes, je reprends à sa réouverture.</p>` : '');
    poser('conseilContenu', q.etat === 'attente' ? questions(q) : q.etat === 'finie' && q.resultat?.choix ? resultat(q)
      : q.etat === 'pas_trouve' && q.manque ? `<p>${esc(q.manque)}</p>` : '');
    poser('conseilActions', q.id ? `${ouvert(q) ? '<button type="button" class="second" data-conseil-action="arreter">Arrêter</button>' : ''}
      <button type="button" class="second" data-conseil-action="effacer">Effacer</button>` : '');
  }

  async function envoyer(corps, bouton) {
    if (occupe) return;
    occupe = bouton.disabled = true;
    $('conseilMessage').textContent = 'Envoi en cours…';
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
      $('conseilMessage').textContent = corps.effacer ? 'Demande effacée.' : 'Demande transmise.';
      ($('conseilActuel').classList.contains('cache') ? $('conseilQuestion') : $('conseilTitre')).focus();
    } catch {
      $('conseilMessage').textContent = 'Argoveil ne répond pas. Regarde tes demandes avant de réessayer.';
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
      const texte = [conseil.resultat.choix.nom, 'Ce qu’il te faut', ...fiche.materiel, 'Étapes',
        ...fiche.etapes.map((t, i) => `${i + 1}. ${t}`), s?.url].filter(Boolean).join('\n');
      try {
        await navigator.clipboard.writeText(texte);
        $('conseilMessage').textContent = 'Fiche copiée.';
      } catch {
        $('conseilMessage').textContent = 'La copie a échoué. Tu peux sélectionner le texte de la fiche.';
      }
      return;
    }
    if (action === 'effacer' && !confirm('Effacer cette demande et sa réponse ?')) return;
    envoyer({[action]: conseil.id}, b);
  };
  $('conseilReprendre').onclick = () => api('/reprendre', {}).then(() => window.dessiner?.());
  return dessiner;
})();
