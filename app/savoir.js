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
function remplirStatuts() {
  const sel = $('rStatut');
  while (sel.options.length > 1) sel.remove(1);
  sel.insertAdjacentHTML('beforeend', Object.entries(STATUTS).map(([k, n]) =>
    `<option value="${esc(k)}">${esc(n)}</option>`).join('') + `<option value="neuf">${esc(t('savoir.statutNeuf'))}</option><option value="perdu">${esc(t('savoir.statutPerdu'))}</option>`);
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

function carteFait(f, avecTitre = true) {
  const s = f.source || {};
  const prive = s.document_prive || f.statut === 'document_prive';
  const statut = prive ? 'document_prive' : Object.hasOwn(STATUTS, f.statut) ? f.statut : 'non_verifie';
  const origine = /^doc_/.test(s.video || '') ? t('savoir.origine.page') : t('savoir.origine.video');
  const preuve = f.preuve === s.url ? '' : lien(f.preuve, `${t('savoir.preuve')} · ${nomSource(f.preuve, t('savoir.sourceWeb'))}`);
  const actions = prive ? '' : preuve + lien(auMoment(s), `${origine} · ${nomSource(s.url, t('savoir.sourceOriginale'))}`, 'video');
  return `<article class="fait" data-id="${esc(f.id || '')}"><span class="badge ${esc(statut)}"><svg aria-hidden="true" focusable="false" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="${esc(ICONES_STATUT[statut] || ICONES_STATUT.non_verifie)}"/></svg>${esc(libelleStatut(prive ? statut : f.statut))}</span>${avecTitre ? `<h3>${esc(f.sujet)}</h3>` : ''}
    <p>${esc(f.texte)}</p>
    <p class="detail">${esc(f.note || t('savoir.raison.' + statut))}</p>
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

/* Les places, les sous-sujets et les liens viennent de /ciel. */
const COULEURS = ['#ff6b6b', '#5b8cff', '#2dd4bf', '#fbbf24', '#c084fc'];
const COULEUR_CATEGORIE = {
  ia: COULEURS[0], 'jeux-video': COULEURS[1], 'creation-3d': COULEURS[2],
  informatique: COULEURS[3], 'musique-son': COULEURS[4]
};
const PAGE = 30;
const CIEL = {
  pts: [], themes: [], par: new Map(),
  vue: {x: 0, y: 0, z: 1}, tout: {x: 0, y: 0, z: 1}, cadre: null,
  sous: null, maxi: PAGE, feux: null, partiels: new Set(),
  recherche: {q: '', statut: '', theme: '', categorie: '', libelle: '', sous: null, total: null, ids: null}, stats: null,
  choisie: null, survol: null, vise: null, message: '', erreurCiel: '', chargement: 0
};
const toile = $('toile'), dessin = toile.getContext('2d');
const choixTheme = () => CIEL.themes.find(t => t.nom === CIEL.recherche.categorie);

let numR = 0;
/* La seconde demande remet les résultats en ordre si le classement est prêt. */
async function chercher(classer = false) {
  const n = ++numR;
  const q = $('rQ').value.trim(), statut = $('rStatut').value, theme = $('rTheme').value;
  const categorie = $('rCategorie').value, sous = categorie ? CIEL.sous : null;
  const liste = $('rFaits');
  if (!classer) { fermerEtoile(false); liste.setAttribute('aria-busy', 'true'); }
  try {
    const r = await lireJSON('/chercher?' + new URLSearchParams({q, statut, theme, categorie, sous: sous ?? '', maxi: CIEL.maxi, classer: classer ? '1' : ''}));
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
    CIEL.message = vide ? t('savoir.baseVide')
      : r.total ? ''
      : filtre ? t('savoir.aucunResultat') : t('savoir.aucunFait');
    liste.innerHTML = r.faits.length ?
      `<ol role="list">${r.faits.map(f => `<li data-id="${esc(f.id)}"><details>
        <summary>${esc(f.sujet || t('savoir.sansTitre'))}</summary>${carteFait(f, false)}
      </details></li>`).join('')}</ol>${reste > 0 ? `<button type="button" class="second" id="rSuite">${esc(t('savoir.suite', {n: fr(reste)}))}</button>` : ''}` : '';
    if (r.a_classer && r.total) CIEL.message = t('savoir.classement');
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
function neuve() { CIEL.maxi = PAGE; document.querySelector('.savoir-defile').scrollTop = 0; return chercher(); }
$('rFaits').onclick = async e => {
  if (e.target.id !== 'rSuite') return;
  const boite = document.querySelector('.savoir-defile'), haut = boite.scrollTop, n = CIEL.maxi;
  CIEL.maxi += PAGE;
  await chercher();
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
  document.querySelector('.savoir-vue').classList.toggle('cote', !!filtre && total > 0);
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
  const n = {neuf: 0, verifie: 0, conflit: 0};
  for (const p of CIEL.pts) { if (p.neuf) n.neuf++; if (Object.hasOwn(n, p.statut)) n[p.statut]++; }
  const voir = Object.entries({neuf: t('savoir.statutNeuf'), verifie: STATUTS.verifie, conflit: STATUTS.conflit}).filter(([k]) => n[k] && n[k] < CIEL.pts.length);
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

async function chargerCiel() {
  const n = ++CIEL.chargement;
  let d;
  try {
    d = await lireJSON('/ciel');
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
    ...t, i, couleur: Object.hasOwn(COULEUR_CATEGORIE, t.nom)
      ? COULEUR_CATEGORIE[t.nom] : COULEURS[t.c % COULEURS.length] || COULEURS[0],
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
  for (const p of classees) p.r = 1.2 + .4 * p.v.length / maxLiens;
  const nbHalos = Math.max(1, Math.floor(classees.length * .03));
  for (const p of classees.slice(0, nbHalos)) {
    if (!p.v.length) break;
    p.halo = true;
    p.r = 1.6 + 3.9 * (p.v.length / maxLiens) ** 2;
  }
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

const espaceCiel = toile.parentElement;
function disposer(force = false) {
  if (!toile.clientWidth) return;
  const haut = Math.ceil(espaceCiel.getBoundingClientRect().top + window.scrollY);
  const positionCiel = `${haut}px`;
  if (espaceCiel.style.getPropertyValue('--haut-ciel') !== positionCiel) {
    espaceCiel.style.setProperty('--haut-ciel', positionCiel);
  }
  const l = toile.clientWidth, h = toile.clientHeight;
  if (!l || !h) return;
  const c = {l, h, gauche: 0, droite: l, haut: 0, bas: h, dpr: Math.min(2, window.devicePixelRatio || 1)};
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
    const hauteurCible = Math.max(1, Math.min(.82 * h, h - 80));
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

const halos = new Map();
function halo(couleur) {
  if (!halos.has(couleur)) {
    const k = document.createElement('canvas');
    k.width = k.height = 48;
    const c = k.getContext('2d'), d = c.createRadialGradient(24, 24, 0, 24, 24, 24);
    d.addColorStop(0, couleur);
    d.addColorStop(.4, couleur + 'B3');
    d.addColorStop(1, couleur + '00');
    c.fillStyle = d;
    c.fillRect(0, 0, 48, 48);
    halos.set(couleur, k);
  }
  return halos.get(couleur);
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

  // Au repos, aucun trait : une lueur par sous-sujet. Les liens n'apparaissent que pour l'étoile pointée ou choisie.
  const tracerLueurs = () => {
    for (const t of CIEL.themes) {
      const image = halo(t.couleur);
      t.sous.forEach((s, j) => {
        if (!s.pts.length) return;
        const eteint = foyer || (zone && (zone.t !== t || (zone.s != null && zone.s !== j)));
        const h = s.r * 1.5 * CIEL.vue.z, l = h * g.etirement;
        if (X(s) + l < 0 || X(s) - l > g.l || Y(s) + h < 0 || Y(s) - h > g.h) return;
        c.globalAlpha = eteint || CIEL.feux ? .04 : .16;
        c.drawImage(image, X(s) - l, Y(s) - h, l * 2, h * 2);
      });
    }
  };
  const tracerLiens = () => {
    c.lineWidth = 1.2; c.lineCap = 'round'; c.globalAlpha = .65;
    for (const q of foyer.v) {
      c.strokeStyle = q.t.couleur;
      c.beginPath(); c.moveTo(X(foyer), Y(foyer)); c.lineTo(X(q), Y(q)); c.stroke();
    }
  };
  const tracerEtoile = p => {
    const x = X(p), y = Y(p);
    if (!dedans(x, y, 14)) return;
    const r = p.r * (proches?.has(p) && p !== foyer ? 1.3 : 1);
    if (p.halo) {
      const h = r + 4;
      c.globalAlpha = .26 * p.a;
      c.drawImage(halo(p.t.couleur), x - h, y - h, h * 2, h * 2);
    }
    c.globalAlpha = foyer ? p.a : p.a * p.force;
    c.fillStyle = p.t.couleur;
    c.beginPath(); c.arc(x, y, r, 0, Math.PI * 2); c.fill();
    if (p.statut === 'verifie') {
      c.fillStyle = '#f8fafc';
      c.beginPath(); c.arc(x, y, r * .4, 0, Math.PI * 2); c.fill();
    }
  };

  tracerLueurs();
  if (proches) {
    for (const p of CIEL.pts) if (!proches.has(p)) tracerEtoile(p);
    nommer(c, g, X, Y, zone, foyer);
    tracerLiens();
    proches.forEach(tracerEtoile);
  } else {
    CIEL.pts.forEach(tracerEtoile);
    nommer(c, g, X, Y, zone, foyer);
  }
  if (foyer && dedans(X(foyer), Y(foyer), 14)) {
    c.globalAlpha = 1; c.strokeStyle = '#f8fafc'; c.lineWidth = 1.5;
    c.beginPath(); c.arc(X(foyer), Y(foyer), foyer.r + 3, 0, Math.PI * 2); c.stroke();
  }
  c.restore();
}

function nommer(c, g, X, Y, zone, foyer) {
  const pris = [], zoom = CIEL.vue.z / CIEL.tout.z;
  const largeurMax = g.droite - g.gauche - 8;
  const police = taille => `${taille}px "Segoe UI", sans-serif`;
  c.save();
  c.shadowColor = '#060913';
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
    c.fillStyle = '#f8fafc';
    c.fillText(libelle, a + 10, b + h / 2);
    if (compteur) {
      c.font = police(11); c.fillStyle = '#cbd5e1';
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
      const x = X(t), y = Y(t);
      if (x < g.gauche || x > g.droite || y < g.haut || y > g.bas) continue;
      const taille = taillePour(t.pts.length), n = compteur(t.pts);
      const policeNom = `700 ${police(taille)}`;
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
      c.fillStyle = '#f8fafc';
      c.fillText(nom, a + l / 2, b + (taille + 4) / 2, l - 8);
      c.font = police(taille);
      c.fillStyle = '#cbd5e1';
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
    return `<li><button type="button" data-theme="${t.i}"${s == null ? '' : ` data-s="${s}"`} class="${n ? '' : 'vide'}" style="--c:${t.couleur}" aria-pressed="${c?.t === t && c.s === s}">${s == null ? '<i></i>' : ''}${esc(nom)}<span>${fr(n)}</span></button>`;
  };
  const sous = t => t.sous.length < 2 ? '' : `<ul>${t.sous.map((s, j) => s.pts.length ? bouton(t, j, s.nom, s.pts) + '</li>' : '').join('')}</ul>`;
  const actif = boite.contains(document.activeElement) && document.activeElement.dataset;
  const gauche = [...boite.querySelectorAll(':scope > ul')].map(ul => ul.scrollLeft);
  const haut = boite.scrollTop;
  const T = CIEL.themes.filter(t => t.pts.length);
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
document.querySelectorAll('#appli > header, #appli > nav, #appli > section, .savoir-intro, .ciel-tete, .savoir-liste')
  .forEach(el => tailleCiel.observe(el));
window.addEventListener('resize', () => disposer());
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
    const d = ((q.x - o.x) * CIEL.cadre.etirement) ** 2 + (q.y - o.y) ** 2;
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
    const r = await lireJSON('/fait?' + new URLSearchParams({id: p.id}));
    if (n !== numFait) return;
    if (r.faits.length) {
      $('etoileContenu').innerHTML = r.faits.map(carteFait).join('') + (p.v.length ? `<h3 class="voisines">${esc(p.v.length > 1 ? t('savoir.voisines.autres', {n: p.v.length}) : t('savoir.voisines.un'))}</h3><ul class="voisines">${p.v.map(q =>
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
