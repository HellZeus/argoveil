/* Le logiciel et le site utilisent le même ciel et les mêmes fiches. */
const $ = id => document.getElementById(id);
const esc = t => String(t ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const fr = n => Number(n).toLocaleString(LANGUE === 'en' ? 'en-US' : 'fr-FR');
const pluriel = n => n > 1 ? 's' : '';
const nombreDe = (cle, n) => t(cle + ((LANGUE === 'en' ? n !== 1 : n > 1) ? '.autres' : '.un'), {n: fr(n)});
/* Textes lus à chaque accès : ils suivent la langue courante. */
const STATUTS = {};
for (const k of ['verifie', 'probable', 'montre', 'conflit', 'non_verifie', 'faux', 'en_attente']) {
  Object.defineProperty(STATUTS, k, {get: () => t('savoir.statut.' + k), enumerable: true});
}
if ($('docAjout')) Object.defineProperty(STATUTS, 'document_prive', {get: () => t('savoir.statut.document_prive'), enumerable: true});
const libelleStatut = s => Object.hasOwn(STATUTS, s) ? STATUTS[s] : s || t('savoir.statutInconnu');
const nomTheme = th => {
  const nom = String(th || t('savoir.divers')).replaceAll('-', ' ').replace(/\b(video|modeles|velo|mecanique|ia|3d)\b/g, m => t('savoir.mot.' + m));
  return nom.charAt(0).toUpperCase() + nom.slice(1);
};
/* À rappeler si la langue change. */
function remplirStatuts(base = '') {
  // dans le logiciel, chaque partie de la base n'a que ses propres fiabilités
  const visible = k => !$('docAjout') || base === 'commune' || (['verifie', 'document_prive'].includes(k) ? base !== 'averifier' : k === 'neuf' || base === 'averifier' && k !== 'en_attente');
  const sel = $('rStatut');
  while (sel.options.length > 1) sel.remove(1);
  sel.insertAdjacentHTML('beforeend', [...Object.entries(STATUTS), ['neuf', t('savoir.statutNeuf')], ['perdu', t('savoir.statutPerdu')]].filter(([k]) => visible(k)).map(([k, n]) =>
    `<option value="${esc(k)}">${esc(n)}</option>`).join(''));
}
remplirStatuts();

const lien = (u, texte, classe = '') => /^https?:\/\//i.test(u || '') ?
  `<a class="${esc(classe)}" href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(texte)}</a>` : '';
const jourFr = j => {
  const d = /^(\d{4})-(\d\d)-(\d\d)$/.exec(j || '');
  return d ? `${d[3]}/${d[2]}/${d[1]}` : '';
};
const quand = f => jourFr(f.date) ?
  t('savoir.quand.' + (f.statut === 'document_prive' ? 'lu' : f.statut === 'verifie' ? 'verifie' : f.remplace_par ? 'remplace' : 'controle'), {date: jourFr(f.date)}) : '';
const anciennes = f => !(f.anciennes || []).length ? '' :
  `<details><summary>${esc(nombreDe('savoir.anciennes', f.anciennes.length))}</summary>${f.anciennes.map(a => {
    const au = esc(jourFr(a.au) || t('savoir.ancienne.jourInconnu'));
    const debut = jourFr(a.du) ? t('savoir.ancienne.remplaceVerifie', {du: esc(jourFr(a.du)), au}) : t('savoir.ancienne.remplace', {au});
    return `<p class="detail">${t('savoir.ancienne.ligne', {debut, texte: esc(a.texte), lien: lien(a.preuve, t('savoir.ancienne.preuve'))})}</p>`;
  }).join('')}</details>`;

function projet(f) {
  const p = f.projet;
  if (!p) return '';
  const etat = ['introuvable', 'remplace', 'archive', 'renomme'].includes(p.etat) ? t('savoir.projet.' + p.etat, {nom: p.nom}) : '';
  const version = p.version && (p.depuis ?
    t('savoir.projet.sortie', {version: p.version, le: jourFr(p.version_le) ? t('savoir.projet.le', {date: jourFr(p.version_le)}) : ''}) :
    t('savoir.projet.derniere', {version: p.version}));
  return [etat, ['introuvable', 'remplace'].includes(p.etat) ? '' : version].filter(Boolean)
    .map(x => `<div class="detail">${t('savoir.projet.ligne', {texte: esc(x)})}</div>`).join('');
}
function auMoment(s) {
  const m = /^(?:(\d+):)?(\d+):(\d+)/.exec(s.minutage || '');
  const u = s.url || '';
  if (!m || !/^https:\/\/(www\.)?(youtube\.com|youtu\.be)\//i.test(u)) return u;
  const url = new URL(u);
  url.searchParams.set('t', `${(+m[1] || 0) * 3600 + +m[2] * 60 + +m[3]}s`);
  return url.href;
}
const ICONES_STATUT = {
  verifie: 'M3 8l3 3 7-7',
  probable: 'M8 3a5 5 0 1 0 0 10 5 5 0 0 0 0-10Zm0 2v3l2 1',
  montre: 'M5 3l8 5-8 5z',
  conflit: 'M8 2l6 11H2zM8 6v3m0 2v.1',
  non_verifie: 'M8 3a5 5 0 1 0 0 10 5 5 0 0 0 0-10Z',
  faux: 'M4 4l8 8m0-8-8 8'
};
const nomSource = (url, repli) => /^https?:\/\//i.test(url || '') && URL.canParse(url)
  ? new URL(url).hostname.replace(/^www\./i, '') : repli;

/* Ouvre la page sur la phrase citée, surlignée par le navigateur (« #:~:text= »). Phrase introuvable ou site qui le refuse : la page s'ouvre, sans surlignage. */
function surPhrase(url, citation) {
  const morceau = String(citation || '').split(/[*_`#|<>[\]…\n]+/).map(m => m.trim().split(/\s+/)).sort((a, b) => b.length - a.length)[0];
  if (morceau.length < 3 || String(url).includes(':~:')) return url;
  const code = mots => encodeURIComponent(mots.join(' ')).replaceAll('-', '%2D');
  return `${url}${url.includes('#') ? '' : '#'}:~:text=${morceau.length > 12 ? `${code(morceau.slice(0, 5))},${code(morceau.slice(-5))}` : code(morceau)}`;
}
/* Note de contrôle → « Confirmé par SITE : « phrase » » (« Appuyé par » si seulement « Probable »), un par source. Seulement pour « Vérifié » et « Probable », et seulement si
   chaque morceau de la note a la forme [niveau] adresse : … Citation : « … » (cycle/qwen_verif.py, conclure). Sinon null : la phrase
   savoir.raison.STATUT est affichée à la place, et la note reste lisible en entier dans « Détail du contrôle ». */
const PREUVE_NOTE = /^\[(?:officielle|reconnue|autre)\] (https?:\/\/\S+) : [^«]*?Citation(?: de la page)? : « ([\s\S]*?) »$/;
function sourcesConfirmees(note, statut) {
  if (statut !== 'verifie' && statut !== 'probable') return null;
  const morceaux = String(note || '').replace(/^Une seule source, pas officielle : /, '').split(/ ; (?=\[(?:officielle|reconnue|autre)\] https?:\/\/)/);
  const lues = morceaux.map(m => PREUVE_NOTE.exec(m)).map(m => m && {site: nomSource(m[1], ''), citation: m[2], url: m[1]});
  return lues.every(x => x && x.site) ? lues : null;
}
/* Preuve d'un fait en phrases simples ; la note brute est gardée dans un détail. */
function preuveFait(f, statut) {
  const note = String(f.note || '').trim(), sources = sourcesConfirmees(note, statut);
  return (sources ? sources.map(x => `<p class="detail">${esc(t(statut === 'verifie' ? 'savoir.confirmePar' : 'savoir.appuyePar', x))}</p>`).join('') : `<p class="detail">${esc(t('savoir.raison.' + statut))}</p>`)
    + (note ? `<details class="controle"><summary>${esc(t('savoir.detailControle'))}</summary><p class="detail">${esc(note)}</p></details>` : '');
}
const statutDe = f => (f.source || {}).document_prive || f.statut === 'document_prive' ? 'document_prive' : Object.hasOwn(STATUTS, f.statut) ? f.statut : 'non_verifie';
/* Vérifié, mais seulement par la page d'où vient le fait (une documentation lue) : dit autrement que recoupé ailleurs. */
const sansAncre = u => String(u || '').split('#')[0].replace(/\/$/, '');
const parSonOrigine = f => statutDe(f) === 'verifie' && !!f.preuve && sansAncre(f.preuve) === sansAncre((f.source || {}).url)
  && !recoupe(f);
/* Une page de preuve sur un autre site que celui d'où vient le fait. */
const recoupe = f => [f.preuve, ...(sourcesConfirmees(String(f.note || '').trim(), 'verifie') || []).map(x => x.url)]
  .some(u => nomSource(u, '') && nomSource(u, '') !== nomSource((f.source || {}).url, ''));
function badge(f) {
  const s = statutDe(f);
  return `<span class="badge ${esc(s)}"><svg aria-hidden="true" focusable="false" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="${esc(ICONES_STATUT[s] || ICONES_STATUT.non_verifie)}"/></svg>${esc(s === 'verifie' ? t(recoupe(f) ? 'savoir.statut.recoupe' : parSonOrigine(f) ? 'savoir.statut.origine' : 'savoir.statut.verifie') : libelleStatut(s === 'document_prive' ? s : f.statut))}</span>`;
}
/* Sans titre : le titre et le statut sont déjà dans la ligne de la liste. */
function carteFait(f, avecTitre = true) {
  const s = f.source || {};
  const statut = statutDe(f), prive = statut === 'document_prive';
  const origine = /^doc_/.test(s.video || '') ? t('savoir.origine.page') : t('savoir.origine.video');
  const citee = (sourcesConfirmees(String(f.note || '').trim(), statut) || []).find(x => x.url === f.preuve);
  const preuve = f.preuve === s.url && !citee ? '' : lien(surPhrase(f.preuve, citee?.citation), `${t('savoir.preuve')} · ${nomSource(f.preuve, t('savoir.sourceWeb'))}`);
  const moment = !/^doc_/.test(s.video || '') && auMoment(s) !== s.url && /^(?:\d+:)?\d+:\d+/.exec(s.minutage || '')?.[0];
  const actions = prive ? '' : moment ? lien(auMoment(s), '▶ ' + t('savoir.voirA', {m: moment}), 'moment') + preuve : preuve + lien(auMoment(s), `${origine} · ${nomSource(s.url, t('savoir.sourceOriginale'))}`);
  return `<article class="fait" data-id="${esc(f.id || '')}">${avecTitre ? `${badge(f)}<h3>${esc(f.sujet)}</h3>` : ''}
    <p>${esc(f.texte)}</p>${/^C/.test(f.id) && f.original ? `<p class="detail">${esc(t('savoir.traduit'))} <span lang="en">${esc(f.original)}</span></p>` : ''}
    ${preuveFait(f, statut)}${parSonOrigine(f) ? `<p class="detail">${esc(t('savoir.origineP'))}</p>` : ''}
    <div class="detail">${f.categorie_nom ? esc(f.categorie_nom) + ' · ' : ''}${esc(nomTheme(f.theme))}${s.minutage ? ' · ' + esc(t('savoir.minutage', {minutage: s.minutage})) : ''}${esc(quand(f))}${f.commune ? ' · ' + esc(t('savoir.baseCommune')) : ''}${f.perdu && !f.remplace_par ? ` · <b>${esc(t('savoir.plusConfirme'))}</b>` : ''}${f.par_sens ? ' · ' + esc(t('savoir.memeSens')) : f.proche ? ' · ' + esc(t('savoir.partie')) : ''}</div>
    ${prive ? `<details><summary>${esc(t('savoir.citation'))} · ${esc(s.nom || t('savoir.document'))}</summary><p style="white-space:pre-wrap">${esc(s.citation)}</p></details>` : ''}
    ${actions ? `<div class="actions">${actions}</div>` : ''}
    ${projet(f)}${anciennes(f)}</article>`;
}
async function lireJSON(url) {
  const rep = await fetch(url, {cache: 'no-store'});
  if (!rep.ok) throw new Error();
  return rep.json();
}

/* Pendant la frappe : une demande à la fois, la dernière saisie gagne ; « Chercher » l'annule. */
function auFil(champ, chercher) {
  let attente = 0, voulu = false, occupe = false;
  const partir = async () => {
    voulu = true;
    if (occupe) return;
    occupe = true;
    while (voulu) {
      voulu = false;
      const q = champ.value.trim();
      if (!q || q.length > 2) await chercher(q).catch(() => {});
    }
    occupe = false;
  };
  champ.addEventListener('input', () => { clearTimeout(attente); attente = setTimeout(partir, 300); });
  champ.form.addEventListener('submit', () => { clearTimeout(attente); voulu = false; });
}

/* Les places, les sous-sujets et les liens viennent de /ciel. */
/* La couleur dit si on peut s'y fier, comme dans la liste : or = vérifié. */
const COULEUR_STATUT = {verifie: '#F5A623', probable: '#7CC4FA', montre: '#6EE7B7', conflit: '#F58A8A', document_prive: '#F2F6FC'};
const couleurDe = p => COULEUR_STATUT[p.statut] || '#A3B1C6';
const PAGE = 30;
const CIEL = {
  base: '', pts: [], themes: [], par: new Map(),  // base : '' = celle de la personne, 'commune' = la base commune
  vue: {x: 0, y: 0, z: 1}, tout: {x: 0, y: 0, z: 1}, cadre: null,
  sous: null, maxi: PAGE, feux: null, partiels: new Set(),
  recherche: {q: '', statut: '', theme: '', categorie: '', libelle: '', sous: null, total: null, ids: null}, stats: null,
  choisie: null, survol: null, vise: null, message: '', erreurCiel: '', chargement: 0
};
const toile = $('toile'), dessin = toile.getContext('2d');
const choixTheme = () => CIEL.themes.find(t => t.nom === CIEL.recherche.categorie);

let numR = 0, valideR = null;  // valideR : mots déjà cherchés en entier ; null pendant la frappe
/* La seconde demande remet les résultats en ordre si le classement est prêt. */
async function chercher(classer = false, frappe = false) {
  const n = ++numR;
  const q = $('rQ').value.trim();
  if (!classer) valideR = frappe && q ? null : q;
  const statut = $('rStatut').value, theme = $('rTheme').value;
  const categorie = $('rCategorie').value, sous = categorie ? CIEL.sous : null;
  const liste = $('rFaits');
  if (!classer) { fermerEtoile(false); liste.setAttribute('aria-busy', 'true'); }
  try {
    const r = await lireJSON('/chercher?' + new URLSearchParams({q, statut, theme, categorie, sous: sous ?? '', maxi: CIEL.maxi, classer: classer ? '1' : '', base: CIEL.base, mots: frappe && q ? '1' : ''}));
    if (n !== numR) return;
    if (classer && (r.a_classer || !$('etoile').hidden || liste.contains(document.activeElement) || document.querySelector('.savoir-defile').scrollTop > 40)) { CIEL.message = ''; return bilanCiel(); }
    $('rTheme').innerHTML = `<option value="">${esc(t('savoir.tous'))}</option>` + r.themes.map(t =>
      `<option value="${esc(t)}">${esc(nomTheme(t))}</option>`).join('');
    $('rTheme').value = r.themes.includes(theme) ? theme : '';
    $('rCategorie').innerHTML = `<option value="">${esc(t('savoir.toutes'))}</option>` + Object.entries(r.categories).map(([k, v]) =>
      `<option value="${esc(k)}">${esc(v)}</option>`).join('');
    $('rCategorie').value = Object.hasOwn(r.categories, categorie) ? categorie : '';
    const avant = CIEL.recherche, reste = r.total - r.faits.length;
    CIEL.recherche = {q, statut, theme: $('rTheme').value, categorie: $('rCategorie').value,
      libelle: r.categories[categorie] || '', sous, total: r.total, ids: q || theme ? r.ids : null};
    CIEL.partiels = new Set(r.partiels || []);
    const filtre = q || statut || theme || categorie;
    const vide = r.base_vide ?? (!filtre && !r.total);
    CIEL.message = r.commune_vide ? t('savoir.communeVide') : vide ? t('savoir.baseVide')
      : r.total ? ''
      : filtre ? t('savoir.aucunResultat') : t($('docAjout') && !CIEL.base ? 'savoir.rienVerifie' : 'savoir.aucunFait');
    liste.innerHTML = r.faits.length ?
      `<ol role="list">${r.faits.map((f, i) => `<li data-id="${esc(f.id)}"><details${i ? '' : ' open'}>
        <summary><span>${esc(f.sujet || String(f.texte || '').slice(0, 80) || t('savoir.sansTitre'))}</span>${badge(f)}${f.sujet && f.texte ? `<span class="debut">${esc(f.texte)}</span>` : ''}</summary>${carteFait(f, false)}
      </details></li>`).join('')}</ol>${reste > 0 ? `<button type="button" class="second" id="rSuite">${esc(t('savoir.suite', {n: fr(reste)}))}</button>` : ''}` : '';
    if (r.a_classer && r.total) CIEL.message = t('savoir.classement');
    if (frappe && q && !r.base_vide && !r.commune_vide) CIEL.message = t(r.total ? 'savoir.frappe' : 'a.frappeRien');
    allumer(avant.categorie !== CIEL.recherche.categorie || avant.sous !== sous);
    if (r.a_classer) setTimeout(() => { if (n === numR) chercher(true); }, 700);
  } catch {
    if (n !== numR) return;
    if (classer) { CIEL.message = ''; return bilanCiel(); }
    $('rSuite')?.remove();
    CIEL.message = t('savoir.rechercheEchouee') +
      (liste.querySelector('li') ? ' ' + t('savoir.anciensAffiches') : '');
    bilanCiel();
  } finally {
    if (n === numR) liste.removeAttribute('aria-busy');
  }
}
function neuve(frappe = false) { CIEL.maxi = PAGE; document.querySelector('.savoir-defile').scrollTop = 0; return chercher(false, frappe === true); }
$('rFaits').onclick = async e => {
  if (e.target.id !== 'rSuite') return;
  const boite = document.querySelector('.savoir-defile'), haut = boite.scrollTop, n = CIEL.maxi;
  CIEL.maxi += PAGE;
  await chercher(false, valideR === null);
  boite.scrollTop = haut;
  const li = $('rFaits').querySelectorAll('li')[n];
  if (li) { li.tabIndex = -1; li.focus({preventScroll: true}); }
};

function bilanCiel() {
  const {q, statut, theme, categorie, libelle, sous, total} = CIEL.recherche, stats = CIEL.stats;
  const faits = nombreDe('savoir.fait', total ?? 0);
  const filtre = q || statut || theme || categorie;
  const n = stats?.n ?? (!filtre ? total : null);
  const ou = categorie && (sous != null && choixTheme()?.sous[sous]?.nom || libelle) || (theme ? nomTheme(theme) : '');
  const nombre = q ? t('savoir.pourRecherche', {faits, q}) + (ou ? ` · ${ou}` : '') : ou ? t('savoir.ouFaits', {ou, faits}) :
    statut ? `${faits} · ${statut === 'perdu' ? t('savoir.statutPerdu') : statut === 'neuf' ? t('savoir.statutNeuf') : libelleStatut(statut)}` :
    n == null ? '' : nombreDe('savoir.etoile', n);
  if ($('cNombre').textContent !== nombre) $('cNombre').textContent = nombre;
  $('cEffacer').hidden = !(filtre || $('rQ').value.trim());
  const categories = CIEL.themes.filter(t => t.pts.length).length;
  $('cDetail').textContent = stats?.n && !filtre ?
    `${nombreDe('savoir.verifiee', stats.verifies)} · ${nombreDe('savoir.categorie', categories)} · ${nombreDe('savoir.source', stats.sources)}${stats.neuf && stats.neuf < stats.n ? ` · ${t('savoir.dePlus', {n: fr(stats.neuf)})}` : ''}` : '';
  $('rBilan').textContent = CIEL.message || CIEL.erreurCiel;
}
function allumer(recadrer, nouveauCiel = false) {
  const {ids, statut} = CIEL.recherche;
  CIEL.feux = ids ? new Set(ids) : statut && statut !== 'perdu' ? new Set(CIEL.pts.filter(p => statut === 'neuf' ? p.neuf : p.statut === statut).map(p => p.id)) : null;
  listeSujets();
  filtresRapides();
  bilanCiel();
  disposer(nouveauCiel);
  if (recadrer) cadrer();
  peindre();
}

/* Boutons rapides pour le filtre Fiabilité. */
function filtresRapides() {
  const n = {neuf: 0, verifie: 0, en_attente: 0, conflit: 0};
  for (const p of CIEL.pts) { if (p.neuf) n.neuf++; if (Object.hasOwn(n, p.statut)) n[p.statut]++; }
  const voir = Object.entries({neuf: t('savoir.statutNeuf'), verifie: STATUTS.verifie, en_attente: STATUTS.en_attente, conflit: STATUTS.conflit}).filter(([k]) => n[k] && n[k] < CIEL.pts.length);
  const actif = $('cBoutons').contains(document.activeElement) && document.activeElement.dataset.f;
  $('cBoutons').hidden = !voir.length;
  $('cBoutons').innerHTML = voir.map(([k, nom]) => `<button type="button" class="second" data-f="${k}" aria-pressed="${CIEL.recherche.statut === k}">${nom} · ${fr(n[k])}</button>`).join('');
  if (actif) $('cBoutons').querySelector(`[data-f="${actif}"]`)?.focus({preventScroll: true});
}
$('cBoutons').onclick = e => {
  const b = e.target.closest('button');
  if (b) { $('rStatut').value = $('rStatut').value === b.dataset.f ? '' : b.dataset.f; neuve(); }
};

function repousserEtoiles(pts) {
  if (pts.length < 2) return;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const p of pts) {
    x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x);
    y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y);
  }
  // Même grille et même adoucissement que cycle/ciel_places.py.
  const taille = 28, cote = Math.max(x1 - x0, y1 - y0) / taille + 1e-6;
  const grille = new Map(), adoucissement = (cote / 2) ** 2 + 10.5 ** 2;
  for (const p of pts) {
    const cle = Math.floor((p.x - x0) / cote) + taille * Math.floor((p.y - y0) / cote);
    const caseCiel = grille.get(cle) || {x: 0, y: 0, n: 0};
    caseCiel.x += p.x;
    caseCiel.y += p.y;
    caseCiel.n++;
    grille.set(cle, caseCiel);
  }
  const centres = [...grille.values()];
  for (const c of centres) { c.x /= c.n; c.y /= c.n; }
  // Les places portent déjà la répulsion du serveur. On applique son supplément une fois.
  const supplement = 2.4 * .25;
  for (const p of pts) {
    let fx = 0, fy = 0;
    for (const c of centres) {
      const dx = p.x - c.x, dy = p.y - c.y;
      const force = c.n / (dx * dx + dy * dy + adoucissement);
      fx += dx * force;
      fy += dy * force;
    }
    p.x += fx * supplement;
    p.y += fy * supplement;
  }
}

/* Chaque catégorie a sa place : les plus grandes au milieu, les autres autour sans se toucher. Dedans, les faits gardent leur disposition. */
function separer(themes) {
  const poses = [];
  for (const t of themes.filter(t => t.pts.length).sort((a, b) => b.pts.length - a.pts.length)) {
    const cx = t.pts.reduce((n, p) => n + p.x, 0) / t.pts.length, cy = t.pts.reduce((n, p) => n + p.y, 0) / t.pts.length;
    const loin = t.pts.map(p => Math.hypot(p.x - cx, p.y - cy)), bord = [...loin].sort((a, b) => a - b)[Math.floor(t.pts.length * .95)] || 1;
    const r = 12 + 22 * t.pts.length ** .3;
    let x = 0, y = 0;
    for (let d = 0, a = 0; poses.some(q => Math.hypot(q.x - x, q.y - y) < q.r + r + 34); a += .35) {
      if (a > 6.3) { a = 0; d += 8; }
      x = 1.25 * d * Math.cos(a); y = d * Math.sin(a);
    }
    poses.push({x, y, r});
    for (const p of t.pts) { p.x = x + (p.x - cx) * r / bord; p.y = y + (p.y - cy) * r / bord; }
  }
}

async function chargerCiel() {
  const n = ++CIEL.chargement;
  let d;
  try {
    d = await lireJSON('/ciel' + (CIEL.base ? '?base=' + CIEL.base : ''));
  } catch {
    if (n !== CIEL.chargement) return;
    CIEL.erreurCiel = t('savoir.cielErreur');
    bilanCiel();
    return;
  }
  if (n !== CIEL.chargement) return;
  CIEL.erreurCiel = '';
  fermerEtoile(false);
  arreterSurvol();
  CIEL.survol = null;
  CIEL.themes = d.themes.map((t, i) => ({
    ...t, i,
    pts: [], sous: t.sous.map(nom => ({nom, pts: []}))
  }));
  const semaine = new Date(Date.now() - 7 * 864e5).toISOString().slice(0, 10);
  // /ciel reprend l’indice de catégorie de la place [x, y, catégorie, sous-sujet].
  CIEL.pts = d.etoiles.map(([id, indiceCategorie, statut, sujet, , jour, x, y, s]) => {
    const sur = statut === 'verifie', moyen = statut === 'probable' || statut === 'montre';
    const p = {id, t: CIEL.themes[indiceCategorie], s, statut, sujet, neuf: jour > semaine, x, y, v: [], a: 1, force: sur ? 1 : moyen ? .85 : .7};
    p.t.pts.push(p);
    p.t.sous[s]?.pts.push(p);
    return p;
  });
  repousserEtoiles(CIEL.pts);
  separer(CIEL.themes);
  CIEL.par = new Map(CIEL.pts.map(p => [p.id, p]));
  for (const [a, b] of d.liens) {
    const p = CIEL.pts[a], q = CIEL.pts[b];
    p.v.push(q); q.v.push(p);
  }
  const classees = [...CIEL.pts].sort((a, b) => b.v.length - a.v.length);
  const maxLiens = classees[0]?.v.length || 1;
  // Un groupe sans vrai nom (« Groupe 3 ») prend ici le titre de son étoile la plus reliée : affichage seulement, rien n'est enregistré.
  for (const t of CIEL.themes) {
    const pris = new Set(t.sous.map(s => s.nom));
    for (const s of t.sous) {
      if (!/^Groupe \d+$/.test(s.nom)) continue;
      const p = [...s.pts].sort((a, b) => b.v.length - a.v.length).find(p => p.sujet && !pris.has(p.sujet));
      if (p) pris.add(s.nom = p.sujet);
    }
  }
  const taille = Math.max(1, Math.min(1.8, Math.sqrt(8000 / Math.max(1, classees.length))));  // moins d'étoiles : elles sont plus grosses
  for (const p of classees) p.r = taille * (1.2 + .4 * p.v.length / maxLiens);
  for (const t of CIEL.themes) {
    for (const groupe of [t, ...t.sous]) {
      const {pts} = groupe;
      if (!pts.length) continue;
      groupe.x = pts.reduce((n, p) => n + p.x, 0) / pts.length;
      groupe.y = pts.reduce((n, p) => n + p.y, 0) / pts.length;
      const rayons = pts.map(p => Math.hypot(p.x - groupe.x, p.y - groupe.y));
      groupe.r = groupe === t ? rayons.reduce((max, r) => Math.max(max, r), 0) + 8
        : rayons.sort((a, b) => a - b)[Math.floor(pts.length * .92)] + 12;
    }
  }
  // La figure d'une catégorie : dans chacune de 7 directions, son étoile la plus sûre puis la plus reliée.
  for (const t of CIEL.themes) {
    const choisies = [];
    for (const p of t.pts) {
      const k = Math.floor((Math.atan2(p.y - t.y, p.x - t.x) / Math.PI + 1) * 3.4999), q = choisies[k];
      if (!q || p.force > q.force || (p.force === q.force && p.v.length > q.v.length)) choisies[k] = p;
    }
    t.figure = choisies.filter(Boolean);
    for (const p of t.figure) { p.figure = true; p.r = taille * (2.6 + 1.6 * p.v.length / maxLiens); }
  }
  CIEL.stats = {neuf: CIEL.pts.filter(p => p.neuf).length, n: CIEL.pts.length, verifies: CIEL.pts.filter(p => p.statut === 'verifie').length, sources: d.videos};
  toile.setAttribute('aria-label', CIEL.pts.length ? t('savoir.carte', {n: fr(CIEL.pts.length)}) : t('savoir.cielVide'));
  allumer(false, true);
}

const choix = () => { const t = choixTheme(); return t ? {t, s: CIEL.recherche.sous} : null; };
const eclaire = () => CIEL.survol || choix();
const dansZone = (p, z) => p.t === z.t && (z.s == null || p.s === z.s);
const trouves = pts => CIEL.feux ? pts.reduce((n, p) => n + CIEL.feux.has(p.id), 0) : pts.length;

function lumiere(p, zone, proches) {
  if (proches) return proches.has(p) ? 1 : .08;
  const trouve = !CIEL.feux || CIEL.feux.has(p.id);
  if (zone) return dansZone(p, zone) ? (trouve ? 1 : .3) : .12;
  return trouve ? (CIEL.partiels.has(p.id) ? .78 : 1) : .12;
}

const espaceCiel = toile.parentElement, tete = document.querySelector('.ciel-tete');
function disposer(force = false) {
  if (!toile.clientWidth) return;
  const haut = Math.ceil(espaceCiel.getBoundingClientRect().top + window.scrollY);
  const positionCiel = `${haut}px`;
  if (espaceCiel.style.getPropertyValue('--haut-ciel') !== positionCiel) {
    espaceCiel.style.setProperty('--haut-ciel', positionCiel);
  }
  const l = toile.clientWidth, h = toile.clientHeight;
  if (!l || !h) return;
  const c = {l, h, gauche: 0, droite: l, haut: getComputedStyle(tete).position === 'absolute' ? 80 : 0, bas: h, dpr: Math.min(2, window.devicePixelRatio || 1)};
  const avant = CIEL.cadre;
  if (!force && avant && Object.keys(c).every(k => c[k] === avant[k])) return;
  c.etirement = 1;
  CIEL.cadre = c;
  const largeur = Math.round(l * c.dpr), hauteur = Math.round(h * c.dpr);
  if (toile.width !== largeur) toile.width = largeur;
  if (toile.height !== hauteur) toile.height = hauteur;
  if (CIEL.pts.length) {
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (const p of CIEL.pts) {
      x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x);
      y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y);
    }
    const vueEnsemble = CIEL.vue.x === CIEL.tout.x && CIEL.vue.y === CIEL.tout.y && CIEL.vue.z === CIEL.tout.z;
    const largeurCible = Math.max(1, Math.min(.82 * l, l - 80));
    const hauteurCible = Math.max(1, Math.min(.82 * h, h - 80 - c.haut));
    const zx = largeurCible / Math.max(16, x1 - x0);
    const zy = hauteurCible / Math.max(16, y1 - y0);
    c.etirement = Math.max(.65, Math.min(2.4, zx / zy));
    CIEL.tout = {x: (x0 + x1) / 2, y: (y0 + y1) / 2, z: Math.min(zx / c.etirement, zy)};
    if (force || !avant || avant.l !== l || (vueEnsemble && !CIEL.choisie)) cadrer();
  }
  peindre();
}
function viser(vers) {
  CIEL.vue = {...vers};
  peindre();
}
function cadrer() {
  const z = choix(), o = z && (z.t.sous[z.s]?.pts.length ? z.t.sous[z.s] : z.t), g = CIEL.cadre;
  if (g) viser(o ? {x: o.x, y: o.y, z: Math.min(CIEL.tout.z * 14, Math.max(8, CIEL.tout.z), Math.min(g.l / g.etirement, g.h) / (o.r * 2.15))} : CIEL.tout);
}

let image = null;
function peindre() {
  if (!document.hidden && image == null && toile.clientWidth) image = requestAnimationFrame(dessinerCiel);
}
function projection() {
  const g = CIEL.cadre, v = CIEL.vue;
  return {
    X: p => (p.x - v.x) * v.z * g.etirement + (g.gauche + g.droite) / 2,
    Y: p => (p.y - v.y) * v.z + (g.haut + g.bas) / 2
  };
}
function dessinerCiel() {
  image = null;
  const g = CIEL.cadre, c = dessin;
  if (!g || !toile.clientWidth) return;
  const zone = eclaire(), foyer = CIEL.vise || CIEL.choisie, {X, Y} = projection();
  const proches = foyer ? new Set([foyer, ...foyer.v]) : null;
  const dedans = (x, y, m) => x >= -m && x <= g.l + m && y >= -m && y <= g.h + m;
  c.setTransform(g.dpr, 0, 0, g.dpr, 0, 0);
  c.clearRect(0, 0, g.l, g.h);
  c.save();
  for (const p of CIEL.pts) p.a = lumiere(p, zone, proches);

  // Au repos, seulement la figure de chaque catégorie. Les liens n'apparaissent que pour l'étoile pointée ou choisie.
  const tracerLiens = () => {
    c.lineWidth = 1.2; c.lineCap = 'round'; c.globalAlpha = .65; c.strokeStyle = '#A9BCD6';
    for (const q of foyer.v) { c.beginPath(); c.moveTo(X(foyer), Y(foyer)); c.lineTo(X(q), Y(q)); c.stroke(); }
  };
  const tracerFigures = () => {
    for (const t of CIEL.themes) {
      const ici = zone?.t === t;
      c.globalAlpha = zone && !ici ? .2 : CIEL.feux ? .35 : .75; c.strokeStyle = ici ? '#F5A623' : '#5A78A8'; c.lineWidth = ici ? 1.4 : 1;
      c.beginPath(); t.figure.forEach((p, i) => c[i ? 'lineTo' : 'moveTo'](X(p), Y(p))); c.stroke();
    }
  };
  // Une forme par statut, pour ne pas compter sur la couleur seule.
  const tracerEtoile = p => {
    const x = X(p), y = Y(p);
    if (!dedans(x, y, 14)) return;
    const r = p.r * (proches?.has(p) && p !== foyer ? 1.3 : 1);
    c.fillStyle = c.strokeStyle = couleurDe(p);
    if (p.figure) { c.globalAlpha = .13 * p.a; c.beginPath(); c.arc(x, y, r * 2.6, 0, Math.PI * 2); c.fill(); }
    c.globalAlpha = foyer ? p.a : p.a * p.force;
    c.beginPath();
    if (p.figure) {
      const z = r * 1.8, w = z * .34;
      for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4, d = i % 2 ? w : z; c.lineTo(x + Math.sin(a) * d, y - Math.cos(a) * d); }
    } else if (p.statut === 'montre') { c.moveTo(x - r, y - r * 1.2); c.lineTo(x + r * 1.4, y); c.lineTo(x - r, y + r * 1.2); }
    else if (p.statut === 'conflit') { c.moveTo(x, y - r * 1.4); c.lineTo(x + r * 1.3, y + r); c.lineTo(x - r * 1.3, y + r); }
    else c.arc(x, y, r, 0, Math.PI * 2);
    if (p.figure || Object.hasOwn(COULEUR_STATUT, p.statut)) c.fill(); else { c.lineWidth = .9; c.stroke(); }
    if (p.statut === 'probable' && r > 1.4) { c.fillStyle = '#09111F'; c.beginPath(); c.arc(x, y, r * .45, 0, Math.PI * 2); c.fill(); }  // « Probable » : un cœur sombre, comme dans la légende
  };

  if (proches) {
    for (const p of CIEL.pts) if (!proches.has(p)) tracerEtoile(p);
    nommer(c, g, X, Y, zone, foyer);
    tracerLiens();
    proches.forEach(tracerEtoile);
  } else {
    tracerFigures();
    CIEL.pts.forEach(tracerEtoile);
    nommer(c, g, X, Y, zone, foyer);
  }
  if (foyer && dedans(X(foyer), Y(foyer), 14)) {
    c.globalAlpha = 1; c.strokeStyle = '#F2F6FC'; c.lineWidth = 1.5;
    c.beginPath(); c.arc(X(foyer), Y(foyer), foyer.r + 3, 0, Math.PI * 2); c.stroke();
  }
  c.restore();
  const zoom = CIEL.vue.z / CIEL.tout.z, niveau = zoom >= 4 ? 2 : zoom >= 1.8 || choix() ? 1 : 0;
  $('aiguille').style.transform = `rotate(${Math.round(-50 + 100 * Math.max(0, Math.min(1, Math.log(zoom) / Math.log(8))))}deg)`;
  [...$('cNiveaux').children].forEach((b, i) => b.setAttribute('aria-current', String(i === niveau)));
}

function nommer(c, g, X, Y, zone, foyer) {
  const pris = g.l < 700 ? [] : [{x: 0, y: g.h - 130, l: 270, h: 130}, {x: g.l - 165, y: g.h - 140, l: 165, h: 140}];  // la boussole et la légende
  const zoom = CIEL.vue.z / CIEL.tout.z;
  const largeurMax = g.droite - g.gauche - 8;
  const police = taille => `${taille}px "Space Grotesk", "Segoe UI", sans-serif`;
  c.save();
  c.shadowColor = '#09111F';
  c.shadowOffsetY = g.dpr;
  c.shadowBlur = 6 * g.dpr;
  c.textAlign = 'left'; c.textBaseline = 'middle';

  const ecrire = (nom, compteur, x, centresY, taille, alpha) => {
    if (!nom || alpha <= .02 || largeurMax < 48) return false;
    c.font = police(11);
    const largeCompteur = compteur ? c.measureText(compteur).width + 8 : 0;
    const dispo = Math.min(260, largeurMax) - 20 - largeCompteur;
    if (dispo < 20) return false;
    c.font = police(taille);
    let libelle = nom;
    if (c.measureText(libelle).width > dispo) {
      const lettres = Array.from(nom);
      do { lettres.pop(); libelle = lettres.join('') + '…'; }
      while (lettres.length && c.measureText(libelle).width > dispo);
    }
    const l = 20 + c.measureText(libelle).width + largeCompteur, h = taille + 8;
    if (x + l / 2 < g.gauche || x - l / 2 > g.droite) return false;
    const a = Math.max(g.gauche + 4, Math.min(g.droite - 4 - l, x - l / 2));
    const b = centresY.map(y => y - h / 2).find(y => y >= g.haut + 2 && y + h <= g.bas - 2 &&
      !pris.some(r => a < r.x + r.l + 3 && a + l + 3 > r.x && y < r.y + r.h + 3 && y + h + 3 > r.y));
    if (b == null) return false;
    pris.push({x: a, y: b, l, h});
    c.globalAlpha = alpha;
    c.fillStyle = '#F2F6FC';
    c.fillText(libelle, a + 10, b + h / 2);
    if (compteur) {
      c.font = police(11); c.fillStyle = '#A9BCD6';
      c.fillText(compteur, a + l - 10 - largeCompteur + 8, b + h / 2);
    }
    return true;
  };

  const categorieAlpha = Math.max(0, Math.min(1, (3.5 - zoom) / 1.5));
  const pres = choix()?.t;
  if (categorieAlpha > .02) {
    const compteur = pts => CIEL.feux ? `${fr(trouves(pts))}/${fr(pts.length)}` : fr(pts.length);
    const max = Math.max(1, ...CIEL.themes.map(t => t.pts.length));
    const taillePour = n => 11 + Math.round(4 * Math.sqrt((n - 1) / Math.max(1, max - 1)));
    const categories = [...CIEL.themes].sort((a, b) => b.pts.length - a.pts.length);
    for (const t of categories) {
      if (!t.pts.length) continue;
      const alpha = categorieAlpha * (foyer ? .08 : zone && zone.t !== t ? .35 : 1);
      if (t === pres && t.sous.length > 1) continue;
      const x = X(t), taille = taillePour(t.pts.length), n = compteur(t.pts);
      if (x < g.gauche || x > g.droite || Y(t) < g.haut || Y(t) > g.bas) continue;
      const y = Math.min(Y(t) + t.r * CIEL.vue.z + taille, g.bas - taille - 24);  // sous la constellation
      const policeNom = `600 ${police(taille)}`;
      c.font = police(taille);
      const largeurNombre = c.measureText(n).width;
      c.font = policeNom;
      const nom = t.libelle, h = 2 * taille + 8;
      const l = Math.min(largeurMax, Math.max(c.measureText(nom).width, largeurNombre) + 8);
      if (l <= 8) continue;
      const a = Math.max(g.gauche + 4, Math.min(g.droite - 4 - l, x - l / 2));
      const b = [0, -1, 1, -2, 2].map(d => y - h / 2 + d * (h + 4)).find(y =>
        y >= g.haut + 2 && y + h <= g.bas - 2 &&
        !pris.some(r => a < r.x + r.l + 3 && a + l + 3 > r.x && y < r.y + r.h + 3 && y + h + 3 > r.y));
      if (b == null) continue;
      pris.push({x: a, y: b, l, h});
      c.textAlign = 'center';
      c.globalAlpha = alpha;
      c.fillStyle = '#F2F6FC';
      c.fillText(nom, a + l / 2, b + (taille + 4) / 2, l - 8);
      c.font = police(taille);
      c.fillStyle = '#A9BCD6';
      c.fillText(n, a + l / 2, b + h - (taille + 4) / 2, l - 8);
    }
    c.textAlign = 'left';
  }
  // Comme sur une carte : catégories de loin, sous-sujets en s'approchant, puis les étoiles.
  const sousAlpha = foyer ? .08 : pres ? 1 : Math.max(0, Math.min(1, (zoom - 1.3) / .5));
  if (sousAlpha > .02 && (!foyer || pres)) {
    const groupes = (pres ? [pres] : CIEL.themes).flatMap(t => t.sous.length > 1
      ? t.sous.filter((s, j) => s.pts.length && (!pres || zone?.s == null || zone.s === j)) : []).sort((a, b) => b.pts.length - a.pts.length);
    for (const s of groupes) {
      if (X(s) > g.gauche && X(s) < g.droite && Y(s) > g.haut && Y(s) < g.bas) ecrire(s.nom, '', X(s), [Y(s), Y(s) - 20, Y(s) + 20], 13, sousAlpha);
    }
  }
  const etoileAlpha = Math.max(0, Math.min(1, (zoom - 2.5) / 1.5));
  if (etoileAlpha > .02) {
    const visibles = CIEL.pts.filter(p => p.a >= .78 && X(p) >= g.gauche && X(p) <= g.droite && Y(p) >= g.haut && Y(p) <= g.bas);
    visibles.sort((a, b) => Number(b === foyer) - Number(a === foyer) || b.r - a.r);
    let n = 0;
    for (const p of visibles) {
      const y = Y(p), d = p.r + 12;
      if (ecrire(p.sujet, '', X(p), [y + d, y - d], 11, etoileAlpha) && ++n === 12) break;
    }
  }
  c.restore();
}

/* ---------- La liste des catégories du ciel ---------- */
function listeSujets() {
  const c = choix(), boite = $('sujets');
  const bouton = (t, s, nom, pts) => {
    const n = trouves(pts);
    return `<li><button type="button" data-theme="${t.i}"${s == null ? '' : ` data-s="${s}"`} class="${n ? '' : 'vide'}" aria-pressed="${c?.t === t && c.s === s}">${esc(nom)}<span>${fr(n)}</span></button>`;
  };
  const sous = t => t.sous.length < 2 ? '' : `<ul>${t.sous.map((s, j) => s.pts.length ? bouton(t, j, s.nom, s.pts) + '</li>' : '').join('')}</ul>`;
  const actif = boite.contains(document.activeElement) && document.activeElement.dataset;
  const gauche = [...boite.querySelectorAll(':scope > ul')].map(ul => ul.scrollLeft);
  const haut = boite.scrollTop;
  const T = CIEL.themes.filter(t => t.pts.length && (!c || t === c.t));
  boite.parentNode.hidden = !T.length;
  boite.innerHTML = `<ul>${T.map(t => bouton(t, null, t.libelle, t.pts) + '</li>').join('')}</ul>${c ? sous(c.t) : ''}`;
  boite.scrollTop = haut;
  boite.querySelectorAll(':scope > ul').forEach((ul, i) => { ul.scrollLeft = gauche[i] || 0; });
  if (actif) boite.querySelector(`[data-theme="${actif.theme}"]${actif.s == null ? ':not([data-s])' : `[data-s="${actif.s}"]`}`)?.focus({preventScroll: true});
}
function choisir(t, s = null) {
  const select = $('rCategorie');
  if (t && ![...select.options].some(o => o.value === t.nom)) select.add(new Option(t.libelle, t.nom));
  select.value = t?.nom || '';
  CIEL.sous = s;
  CIEL.survol = null;
  return neuve();
}
function reculer() {
  const c = choix();
  if (c) choisir(c.s == null ? null : c.t);
}
{
  const lu = b => ({t: CIEL.themes[b.dataset.theme], s: b.dataset.s == null ? null : +b.dataset.s}), boite = $('sujets');
  const eclairer = z => { if (z?.t !== CIEL.survol?.t || z?.s !== CIEL.survol?.s) { CIEL.survol = z; peindre(); } };
  boite.addEventListener('pointerover', e => { const b = e.target.closest('button'); if (e.pointerType === 'mouse') eclairer(b ? lu(b) : null); });
  boite.addEventListener('pointerleave', () => eclairer(null));
  boite.addEventListener('focusin', e => { if (e.target.matches('button:focus-visible')) eclairer(lu(e.target)); });
  boite.addEventListener('focusout', () => eclairer(null));
  boite.onclick = e => {
    const b = e.target.closest('button');
    if (!b) return;
    const z = lu(b), c = choix();
    if (c?.t === z.t && c.s === z.s) reculer(); else choisir(z.t, z.s);
  };
}
const pointer = p => { if (CIEL.vise !== p) { CIEL.vise = p; peindre(); } };
{
  const boite = document.querySelector('.savoir-defile');
  boite.addEventListener('pointerover', e => { const a = e.target.closest('[data-id]'); if (e.pointerType === 'mouse') pointer(a && CIEL.par.get(a.dataset.id) || null); });
  boite.addEventListener('pointerleave', () => pointer(null));
}

const tailleCiel = new ResizeObserver(() => disposer());
tailleCiel.observe(toile);
document.querySelectorAll('#appli > header, #appli > section, .savoir-intro, .ciel-tete, .savoir-liste')
  .forEach(el => tailleCiel.observe(el));
window.addEventListener('resize', () => disposer());
document.fonts.addEventListener('loadingdone', peindre);
document.addEventListener('visibilitychange', () => {
  if (document.hidden) {
    if (image != null) cancelAnimationFrame(image);
    image = null;
  } else {
    disposer();
    peindre();
  }
});

/* ---------- Souris, doigts, clavier ---------- */
const position = e => { const r = toile.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
function monde([a, b]) {
  const g = CIEL.cadre, v = CIEL.vue;
  return {x: (a - (g.gauche + g.droite) / 2) / (v.z * g.etirement) + v.x, y: (b - (g.haut + g.bas) / 2) / v.z + v.y};
}
const dansCiel = ([x, y]) => CIEL.cadre && x >= 0 && x < CIEL.cadre.l && y >= 0 && y < CIEL.cadre.h;
function proche(m, rayon) {
  if (!dansCiel(m)) return null;
  const o = monde(m), zone = choix();
  let min = (rayon / CIEL.vue.z) ** 2, p = null;
  for (const q of CIEL.pts) {
    const d = (((q.x - o.x) * CIEL.cadre.etirement) ** 2 + (q.y - o.y) ** 2) * (q.figure ? .45 : 1);  // les grandes étoiles se visent de plus loin
    if (d < min && (!zone || q.t === zone.t) && (!CIEL.feux || CIEL.feux.has(q.id))) { min = d; p = q; }
  }
  return p;
}
function partie(m) {
  if (!dansCiel(m)) return null;
  const o = monde(m), actif = choix()?.t;
  const t = actif && Math.hypot(actif.x - o.x, actif.y - o.y) < actif.r ? actif :
    CIEL.themes.find(t => t.pts.length && Math.hypot(t.x - o.x, t.y - o.y) < t.r);
  if (!t || actif !== t || t.sous.length < 2) return t && {t, s: null};
  const [d, s] = t.sous.map((s, j) => [s.pts.length ? Math.hypot(s.x - o.x, s.y - o.y) / s.r : 9, j]).sort((a, b) => a[0] - b[0])[0];
  return {t, s: d < 1.1 ? s : null};
}
function zoomer(k, m) {
  const g = CIEL.cadre, v = CIEL.vue;
  if (!g || !CIEL.pts.length) return false;
  m ||= [(g.gauche + g.droite) / 2, (g.haut + g.bas) / 2];
  const z = Math.max(CIEL.tout.z * .8, Math.min(Math.max(CIEL.tout.z * 22, 8), v.z * k)), a = monde(m);
  if (!Number.isFinite(z) || z === v.z) return false;
  v.z = z;
  const b = monde(m);
  v.x += a.x - b.x; v.y += a.y - b.y;
  peindre();
  return true;
}
function deplacer(dx, dy) {
  if (!CIEL.cadre || (!dx && !dy)) return;
  CIEL.vue.x -= dx / (CIEL.vue.z * CIEL.cadre.etirement);
  CIEL.vue.y -= dy / CIEL.vue.z;
  peindre();
}
function arreterSurvol() {
  $('bulle').classList.add('cache');
  toile.classList.remove('vise');
  pointer(null);
}
{
  const doigts = new Map();
  let glisse = false;
  toile.addEventListener('wheel', e => {
    if (e.deltaY && zoomer(Math.exp(-e.deltaY * .0016), position(e))) { e.preventDefault(); arreterSurvol(); }
  }, {passive: false});
  toile.onpointerdown = e => {
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    glisse = doigts.size > 0;
    doigts.set(e.pointerId, position(e));
    toile.setPointerCapture(e.pointerId);
    arreterSurvol();
  };
  toile.onpointermove = e => {
    const m = position(e), a = doigts.get(e.pointerId);
    if (a) {
      if (!glisse && Math.hypot(m[0] - a[0], m[1] - a[1]) < 5) return;
      glisse = true;
      toile.classList.add('prise');
      if (doigts.size === 2) {
        const b = [...doigts].find(([id]) => id !== e.pointerId)[1], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
        if (d > 0) zoomer(Math.hypot(m[0] - b[0], m[1] - b[1]) / d, [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]);
      }
      deplacer((m[0] - a[0]) / doigts.size, (m[1] - a[1]) / doigts.size);
      doigts.set(e.pointerId, m);
      return;
    }
    if (e.pointerType !== 'mouse' || !CIEL.cadre) return;
    const p = proche(m, 9), b = $('bulle'), g = CIEL.cadre;
    if (p && p !== CIEL.vise) {
      b.innerHTML = `${esc(p.sujet)}<small>${esc(p.t.libelle)} · ${esc(libelleStatut(p.statut))} · ${esc(nombreDe('savoir.proche', p.v.length))}</small>`;
    }
    pointer(p);
    toile.classList.toggle('vise', !!(p || partie(m)));
    b.classList.toggle('cache', !p);
    if (p) {
      b.style.left = `${Math.max(8, Math.min(m[0] + 14, g.l - b.offsetWidth - 8))}px`;
      b.style.top = `${Math.max(8, Math.min(m[1] + 14, g.h - b.offsetHeight - 8))}px`;
    }
  };
  toile.onpointerup = toile.onpointercancel = toile.onlostpointercapture = e => {
    if (!doigts.delete(e.pointerId)) return;
    if (!doigts.size) toile.classList.remove('prise');
    if (e.type !== 'pointerup' || doigts.size || glisse) return;
    const m = position(e), z = partie(m), souris = e.pointerType === 'mouse', c = choix();
    const p = proche(m, souris ? 9 : 12);
    if (p) ouvrirEtoile(p, true);
    else if (z && (z.t !== c?.t || z.s !== c.s)) choisir(z.t, z.s);
  };
  toile.onpointerleave = arreterSurvol;
}

let numFait = 0;
async function ouvrirEtoile(p, depuisCiel = false) {
  const n = ++numFait;
  const panneauSousCiel = matchMedia('(width < 1100px)').matches;
  const voir = () => { if (panneauSousCiel && !depuisCiel) $('etoile').scrollIntoView({block: 'nearest'}); };
  CIEL.choisie = p;
  arreterSurvol();
  $('etoileTitre').textContent = p.t.sous.length > 1 && p.t.sous[p.s]?.nom || p.t.libelle;
  $('etoileContenu').textContent = t('savoir.chargementFait');
  $('etoile').hidden = false;
  disposer();
  const g = CIEL.cadre;
  if (g) {
    const {X, Y} = projection(), a = X(p), b = Y(p);
    if (a < g.gauche + 20 || a > g.droite - 20 || b < g.haut + 20 || b > g.bas - 20) {
      viser({x: p.x, y: p.y, z: Math.max(CIEL.vue.z, CIEL.tout.z * 2.5)});
    }
  }
  document.querySelector('.savoir-defile').scrollTop = 0;
  (depuisCiel && panneauSousCiel ? toile : $('etoileFermer')).focus({preventScroll: true});
  voir();
  peindre();
  try {
    const r = await lireJSON('/fait?' + new URLSearchParams({id: p.id, base: CIEL.base}));
    if (n !== numFait) return;
    if (r.faits.length) {
      $('etoileContenu').innerHTML = r.faits.map(f => carteFait(f)).join('') + (p.v.length ? `<h3 class="voisines">${esc(p.v.length > 1 ? t('savoir.voisines.autres', {n: p.v.length}) : t('savoir.voisines.un'))}</h3><ul class="voisines">${p.v.map(q =>
        `<li data-id="${esc(q.id)}"><button type="button" class="second">${esc(q.sujet)}<small>${esc(q.t.libelle)} · ${esc(libelleStatut(q.statut))}</small></button></li>`).join('')}</ul>` : '');
    } else $('etoileContenu').textContent = t('savoir.nonDispo');
  } catch {
    if (n !== numFait) return;
    $('etoileContenu').textContent = t('savoir.nonCharge');
  }
  if (n === numFait) voir();
}
$('etoileContenu').onclick = e => { const p = CIEL.par.get(e.target.closest('.voisines [data-id]')?.dataset.id); if (p) ouvrirEtoile(p); };
function fermerEtoile(rendreFocus = true) {
  if ($('etoile').hidden) return;
  ++numFait;
  $('etoile').hidden = true;
  $('etoileContenu').textContent = '';
  CIEL.choisie = null;
  arreterSurvol();
  disposer();
  if (rendreFocus) toile.focus({preventScroll: matchMedia('(width >= 1100px)').matches});
  peindre();
}
function montrerFiltres(ouverts) {
  $('rFiltres').hidden = !ouverts;
  $('rFiltresBouton').setAttribute('aria-expanded', String(ouverts));
}
$('rFiltresBouton').onclick = () => montrerFiltres($('rFiltres').hidden);
$('formR').onsubmit = e => { e.preventDefault(); neuve(); };
if ($('aQ')) auFil($('rQ'), async q => { if (q !== valideR) await neuve(true); });  // pas sur le site : il ne cherche que par les mots, avec une limite par minute
$('rStatut').onchange = $('rTheme').onchange = neuve;
$('rCategorie').onchange = () => { CIEL.sous = null; neuve(); };
$('rQ').oninput = () => {
  const {q, theme, statut, categorie} = CIEL.recherche;
  $('cEffacer').hidden = !(q || theme || statut || categorie || $('rQ').value.trim());
};
$('cEffacer').onclick = () => {
  $('rQ').value = $('rStatut').value = $('rTheme').value = '';
  montrerFiltres(false);
  $('rQ').focus({preventScroll: true});
  choisir(null);
  cadrer();
};
$('cPlus').onclick = () => zoomer(1.5);
$('cMoins').onclick = () => zoomer(1 / 1.5);
$('cTout').onclick = () => { if (choix()) choisir(null); else cadrer(); };
$('cSujet').onclick = () => { if (choix()) cadrer(); else zoomer(2.4 * CIEL.tout.z / CIEL.vue.z); };
$('cEtoile').onclick = () => zoomer(5 * CIEL.tout.z / CIEL.vue.z);
$('etoileFermer').onclick = () => fermerEtoile();

toile.addEventListener('keydown', e => {
  const fleches = {ArrowLeft: [36, 0], ArrowRight: [-36, 0], ArrowUp: [0, 36], ArrowDown: [0, -36]};
  if (e.altKey || e.ctrlKey || e.metaKey) return;
  if (Object.hasOwn(fleches, e.key)) deplacer(...fleches[e.key]);
  else if (e.key === '+' || e.key === '=') zoomer(1.5);
  else if (e.key === '-') zoomer(1 / 1.5);
  else if (e.key === 'Home') $('cTout').click();
  else return;
  e.preventDefault();
});
document.addEventListener('keydown', e => {
  if (e.key !== 'Escape' || !toile.clientWidth) return;
  if (!$('etoile').hidden) fermerEtoile();
  else if (!$('rFiltres').hidden) {
    montrerFiltres(false);
    $('rFiltresBouton').focus();
  } else if (choix()) reculer();
  else return;
  e.preventDefault();
});
