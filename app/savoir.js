/* Le logiciel et le site utilisent le même ciel et les mêmes fiches. */
const $ = id => document.getElementById(id);
const esc = t => String(t ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const fr = n => Number(n).toLocaleString('fr-FR');
const pluriel = n => n > 1 ? 's' : '';
const STATUTS = {verifie: 'Vérifié', probable: 'Probable', montre: 'Montré en vidéo', conflit: 'En conflit', non_verifie: 'Non vérifié', faux: 'Faux', en_attente: 'En attente de validation'};
if ($('docAjout')) STATUTS.document_prive = 'Tiré de ton document';
const libelleStatut = s => Object.hasOwn(STATUTS, s) ? STATUTS[s] : s || 'Statut inconnu';
const nomTheme = t => {
  const mots = {video: 'vidéo', modeles: 'modèles', velo: 'vélo', mecanique: 'mécanique', ia: 'IA', '3d': '3D'};
  const nom = String(t || 'divers').replaceAll('-', ' ').replace(/\b(video|modeles|velo|mecanique|ia|3d)\b/g, m => mots[m]);
  return nom.charAt(0).toUpperCase() + nom.slice(1);
};
$('rStatut').insertAdjacentHTML('beforeend', Object.entries(STATUTS).map(([k, n]) =>
  `<option value="${esc(k)}">${esc(n)}</option>`).join('') + '<option value="neuf">Nouveau cette semaine</option><option value="perdu">Plus confirmé ou remplacé</option>');

const lien = (u, texte, classe = '') => /^https?:\/\//i.test(u || '') ?
  `<a class="${esc(classe)}" href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(texte)}</a>` : '';
const jourFr = j => {
  const d = /^(\d{4})-(\d\d)-(\d\d)$/.exec(j || '');
  return d ? `${d[3]}/${d[2]}/${d[1]}` : '';
};
const quand = f => jourFr(f.date) ?
  ` · ${f.statut === 'document_prive' ? 'lu' : f.statut === 'verifie' ? 'vérifié' : f.remplace_par ? 'remplacé' : 'contrôlé'} le ${jourFr(f.date)}` : '';
const anciennes = f => !(f.anciennes || []).length ? '' :
  `<details><summary>${f.anciennes.length > 1 ? `${esc(fr(f.anciennes.length))} anciennes versions` : 'Ancienne version'}</summary>${f.anciennes.map(a =>
    `<p class="detail">${jourFr(a.du) ? `Vérifié le ${esc(jourFr(a.du))}, r` : 'R'}emplacé le ${esc(jourFr(a.au) || 'jour inconnu')} : ${esc(a.texte)} ${lien(a.preuve, 'Ancienne preuve')}</p>`).join('')}</details>`;

function projet(f) {
  const p = f.projet;
  if (!p) return '';
  const etats = {introuvable: 'ce projet a disparu de GitHub', remplace: 'un autre projet a pris cette adresse. Sois prudent.', archive: 'projet archivé, il n’évolue plus', renomme: `projet devenu ${p.nom}`};
  const etat = Object.hasOwn(etats, p.etat) ? etats[p.etat] : '';
  const version = p.version && (p.depuis ?
    `version ${p.version} sortie${jourFr(p.version_le) ? ` le ${jourFr(p.version_le)}` : ''} après ce contrôle. Le contrôle va être refait.` :
    `dernière version ${p.version}`);
  return [etat, ['introuvable', 'remplace'].includes(p.etat) ? '' : version].filter(Boolean)
    .map(t => `<div class="detail">GitHub : ${esc(t)}</div>`).join('');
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
function carteFait(f) {
  const s = f.source || {};
  const prive = s.document_prive || f.statut === 'document_prive';
  const statut = prive ? 'document_prive' : Object.hasOwn(STATUTS, f.statut) ? f.statut : 'non_verifie';
  const actions = prive ? '' : lien(f.preuve, 'Voir la preuve') +
    lien(auMoment(s), /^doc_/.test(s.video || '') ? 'Voir la page' : 'Voir la vidéo', 'video');
  return `<article class="fait" data-id="${esc(f.id || '')}"><span class="badge ${esc(statut)}"><svg aria-hidden="true" focusable="false" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="${esc(ICONES_STATUT[statut] || ICONES_STATUT.non_verifie)}"/></svg>${esc(libelleStatut(prive ? statut : f.statut))}</span><h3>${esc(f.sujet)}</h3>
    <p>${esc(f.texte)}</p><div class="detail">${f.categorie_nom ? esc(f.categorie_nom) + ' · ' : ''}${esc(nomTheme(f.theme))}${s.minutage ? ' · à ' + esc(s.minutage) : ''}${esc(quand(f))}${f.commune ? ' · base commune' : ''}${f.perdu && !f.remplace_par ? ' · <b>n’est plus confirmé</b>' : ''}${f.par_sens ? ' · même sens, avec d’autres mots' : f.proche ? ' · seulement une partie de tes mots' : ''}</div>
    ${prive ? `<details><summary>Citation du document</summary><p class="detail">${esc(s.nom)}</p><p style="white-space:pre-wrap">${esc(s.citation)}</p></details>` : ''}
    ${actions ? `<div class="actions">${actions}</div>` : ''}
    ${projet(f)}${anciennes(f)}${f.note ? `<details><summary>Pourquoi ce statut</summary><p class="detail">${esc(f.note)}</p></details>` : ''}</article>`;
}
async function lireJSON(url) {
  const rep = await fetch(url, {cache: 'no-store'});
  if (!rep.ok) throw new Error();
  return rep.json();
}

/* ---------- Le ciel : places, sous-sujets et vrais liens viennent de /ciel ---------- */
const COULEURS = ['#8FA6FF', '#FF8A7A', '#FFC861', '#5AD6A0', '#FF9BD2', '#D3A871', '#63D2F0', '#C08BFF', '#B7E05A', '#A4ACD0', '#FFB4A3', '#A8D0FF', '#EBD67A', '#DAB7FA', '#CBD5E1'];
const PAGE = 30;
const CIEL = {
  pts: [], themes: [], liens: [], par: new Map(),
  vue: {x: 0, y: 0, z: 1}, tout: {x: 0, y: 0, z: 1}, but: null, cadre: null,
  sous: null, maxi: PAGE, feux: null, partiels: new Set(),
  recherche: {q: '', statut: '', theme: '', categorie: '', libelle: '', sous: null, total: null, ids: null}, stats: null,
  choisie: null, survol: null, vise: null, message: '', erreurCiel: '', chargement: 0
};
const toile = $('toile'), dessin = toile.getContext('2d');
const teteCiel = $('ciel').querySelector('.ciel-tete'), piedCiel = $('ciel').querySelector('.ciel-pied');
const calme = matchMedia('(prefers-reduced-motion: reduce)'), etroit = matchMedia('(max-width:859px)');
const choixTheme = () => CIEL.themes.find(t => t.nom === CIEL.recherche.categorie);

let numR = 0;
/* classer : 2e demande, plus lente ; la liste est déjà affichée, seul l'ordre change. */
async function chercher(classer = false) {
  const n = ++numR;
  const q = $('rQ').value.trim(), statut = $('rStatut').value, theme = $('rTheme').value;
  const categorie = $('rCategorie').value, sous = categorie ? CIEL.sous : null;
  const liste = $('rFaits');
  if (!classer) { fermerEtoile(false); liste.setAttribute('aria-busy', 'true'); }
  try {
    const r = await lireJSON('/chercher?' + new URLSearchParams({q, statut, theme, categorie, sous: sous ?? '', maxi: CIEL.maxi, classer: classer ? '1' : ''}));
    if (n !== numR) return;
    // la personne lit déjà : on ne lui déplace rien sous les yeux
    if (classer && (r.a_classer || !$('etoile').hidden || liste.contains(document.activeElement) || document.querySelector('.savoir-defile').scrollTop > 40)) { CIEL.message = ''; return bilanCiel(); }
    $('rTheme').innerHTML = '<option value="">Tous</option>' + r.themes.map(t =>
      `<option value="${esc(t)}">${esc(nomTheme(t))}</option>`).join('');
    $('rTheme').value = r.themes.includes(theme) ? theme : '';
    $('rCategorie').innerHTML = '<option value="">Toutes</option>' + Object.entries(r.categories).map(([k, v]) =>
      `<option value="${esc(k)}">${esc(v)}</option>`).join('');
    $('rCategorie').value = Object.hasOwn(r.categories, categorie) ? categorie : '';
    const avant = CIEL.recherche, reste = r.total - r.faits.length;
    CIEL.recherche = {q, statut, theme: $('rTheme').value, categorie: $('rCategorie').value,
      libelle: r.categories[categorie] || '', sous, total: r.total, ids: q || theme ? r.ids : null};
    CIEL.partiels = new Set(r.partiels || []);
    CIEL.message = !Object.keys(r.categories).length ? 'Ta base est encore vide. Elle se remplit quand le logiciel analyse des vidéos.'
      : !r.total ? 'Aucun résultat. Essaie d’autres mots ou change les filtres.' : '';
    liste.innerHTML = r.faits.length ?
      `<ol role="list">${r.faits.map(f => `<li data-id="${esc(f.id)}">${carteFait(f)}</li>`).join('')}</ol>${reste > 0 ? `<button type="button" class="second" id="rSuite">Voir la suite (${fr(reste)})</button>` : ''}` : '';
    if (r.a_classer) CIEL.message = 'Je mets les réponses les plus utiles en premier…';
    allumer(avant.categorie !== CIEL.recherche.categorie || avant.sous !== sous);
    if (r.a_classer) setTimeout(() => { if (n === numR) chercher(true); }, 700);
  } catch {
    if (n !== numR) return;
    if (classer) { CIEL.message = ''; return bilanCiel(); }
    CIEL.message = 'La recherche n’a pas marché. Réessaie dans un instant.';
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
  const faits = `${fr(total ?? 0)} fait${pluriel(total ?? 0)}`;
  const filtre = q || statut || theme || categorie;
  const n = stats?.n ?? (!filtre ? total : null);
  const ou = categorie && (sous != null && choixTheme()?.sous[sous]?.nom || libelle) || (theme ? nomTheme(theme) : '');
  const nombre = q ? `${faits} pour « ${q} »${ou ? ` · ${ou}` : ''}` : ou ? `${ou} : ${faits}` :
    statut ? `${faits} · ${statut === 'perdu' ? 'Plus confirmé ou remplacé' : statut === 'neuf' ? 'Nouveau cette semaine' : libelleStatut(statut)}` :
    n == null ? '' : `${fr(n)} étoile${pluriel(n)}`;
  if ($('cNombre').textContent !== nombre) $('cNombre').textContent = nombre;
  $('cEffacer').hidden = !(filtre || $('rQ').value.trim());
  const categories = CIEL.themes.filter(t => t.pts.length).length;
  $('cDetail').textContent = stats?.n && !filtre ?
    `${fr(stats.verifies)} vérifiée${pluriel(stats.verifies)} · ${fr(categories)} catégorie${pluriel(categories)} · ${fr(stats.sources)} source${pluriel(stats.sources)}${stats.neuf && stats.neuf < stats.n ? ` · ${fr(stats.neuf)} de plus en 7 jours` : ''}` : '';
  document.querySelector('.savoir-vue').classList.toggle('cote', !!filtre && total > 0);
  $('rBilan').textContent = CIEL.message || CIEL.erreurCiel;
}
function allumer(bouger) {
  const {ids, statut} = CIEL.recherche;
  CIEL.feux = ids ? new Set(ids) : statut && statut !== 'perdu' ? new Set(CIEL.pts.filter(p => statut === 'neuf' ? p.neuf : p.statut === statut).map(p => p.id)) : null;
  listeSujets();
  filtresRapides();
  bilanCiel();
  if (bouger) cadrer();
  peindre();
}

/* Boutons rapides : la même chose que le filtre « Fiabilité », en un clic. Absents s'ils allumeraient tout ou rien. */
function filtresRapides() {
  const n = {neuf: 0, verifie: 0, conflit: 0};
  for (const p of CIEL.pts) { if (p.neuf) n.neuf++; if (Object.hasOwn(n, p.statut)) n[p.statut]++; }
  const voir = Object.entries({neuf: 'Nouveau cette semaine', verifie: 'Vérifié', conflit: 'En conflit'}).filter(([k]) => n[k] && n[k] < CIEL.pts.length);
  const actif = $('cBoutons').contains(document.activeElement) && document.activeElement.dataset.f;
  $('cBoutons').hidden = !voir.length;
  $('cBoutons').innerHTML = voir.map(([k, nom]) => `<button type="button" class="second" data-f="${k}" aria-pressed="${CIEL.recherche.statut === k}">${nom} · ${fr(n[k])}</button>`).join('');
  if (actif) $('cBoutons').querySelector(`[data-f="${actif}"]`)?.focus({preventScroll: true});
}
$('cBoutons').onclick = e => {
  const b = e.target.closest('button');
  if (b) { $('rStatut').value = $('rStatut').value === b.dataset.f ? '' : b.dataset.f; neuve(); }
};

async function chargerCiel() {
  const n = ++CIEL.chargement;
  let d;
  try {
    d = await lireJSON('/ciel');
  } catch {
    if (n !== CIEL.chargement) return;
    CIEL.erreurCiel = 'Le ciel ne se charge pas. Tu peux toujours chercher.';
    bilanCiel();
    return;
  }
  if (n !== CIEL.chargement) return;
  CIEL.erreurCiel = '';
  fermerEtoile(false);
  CIEL.survol = CIEL.vise = null;
  CIEL.themes = d.themes.map((t, i) => ({...t, i, couleur: COULEURS[t.c % COULEURS.length], pts: [], liens: [], sous: t.sous.map(nom => ({nom, pts: []}))}));
  const semaine = new Date(Date.now() - 7 * 864e5).toISOString().slice(0, 10);
  CIEL.pts = d.etoiles.map(([id, t, statut, sujet, , jour, x, y, s]) => {
    const sur = statut === 'verifie', moyen = statut === 'probable' || statut === 'montre';
    const p = {id, t: CIEL.themes[t], s, statut, sujet, neuf: jour > semaine, x, y, v: [], a: 1, r: sur ? 2.5 : moyen ? 1.75 : 1.15, force: sur ? 1 : moyen ? .8 : .5};
    p.t.pts.push(p);
    p.t.sous[s]?.pts.push(p);
    return p;
  });
  CIEL.par = new Map(CIEL.pts.map(p => [p.id, p]));
  for (const [a, b] of d.liens) {
    const p = CIEL.pts[a], q = CIEL.pts[b];
    p.v.push(q); q.v.push(p);
    if (p.t === q.t && Math.hypot(p.x - q.x, p.y - q.y) < 70) p.t.liens.push([p, q]);
  }
  for (const s of CIEL.themes.flatMap(t => t.sous)) if (s.pts.length) {
    s.x = s.pts.reduce((n, p) => n + p.x, 0) / s.pts.length;
    s.y = s.pts.reduce((n, p) => n + p.y, 0) / s.pts.length;
    s.r = s.pts.map(p => Math.hypot(p.x - s.x, p.y - s.y)).sort((a, b) => a - b)[Math.floor(s.pts.length * .92)] + 12;
  }
  CIEL.stats = {neuf: CIEL.pts.filter(p => p.neuf).length, n: CIEL.pts.length, verifies: CIEL.pts.filter(p => p.statut === 'verifie').length, sources: d.videos};
  toile.setAttribute('aria-label', CIEL.pts.length ? `Carte de ${fr(CIEL.pts.length)} faits` : 'Ciel vide');
  disposer(true);
  allumer(false);
}

/* Une partie du ciel = un sujet, ou un de ses sous-sujets. */
const choix = () => { const t = choixTheme(); return t ? {t, s: CIEL.recherche.sous} : null; };
const eclaire = () => CIEL.survol || choix();
const dansZone = (p, z) => p.t === z.t && (z.s == null || p.s === z.s);
const trouves = pts => CIEL.feux ? pts.reduce((n, p) => n + CIEL.feux.has(p.id), 0) : pts.length;
function lumiere(p, zone) {
  if (CIEL.vise) return p === CIEL.vise || CIEL.vise.v.includes(p) ? 1.15 : .1;
  const trouve = !CIEL.feux || CIEL.feux.has(p.id);
  if (zone) return dansZone(p, zone) ? (trouve ? 1.1 : .3) : .09;
  return !CIEL.feux ? 1 : trouve ? (CIEL.partiels.has(p.id) ? .75 : 1.15) : .1;
}

function disposer(force = false) {
  const l = toile.clientWidth, h = toile.clientHeight, haut = teteCiel.offsetHeight, bas = h - piedCiel.offsetHeight;
  if (!l || bas <= haut) return;
  const c = {l, h, haut, bas, milieu: (haut + bas) / 2, dpr: Math.min(2, window.devicePixelRatio || 1)};
  if (!force && CIEL.cadre && Object.keys(c).every(k => c[k] === CIEL.cadre[k])) return;
  const garder = !force && CIEL.cadre?.l === l;  // seul l'en-tête a changé de hauteur : la vue reste
  CIEL.cadre = c;
  toile.width = Math.round(l * c.dpr);
  toile.height = Math.round(h * c.dpr);
  const T = CIEL.themes.filter(t => t.pts.length);
  if (T.length) {
    const bord = (f, k, s) => f(...T.map(t => t[k] + s * t.r));
    const x0 = bord(Math.min, 'x', -1), x1 = bord(Math.max, 'x', 1), y0 = bord(Math.min, 'y', -1), y1 = bord(Math.max, 'y', 1);
    CIEL.tout = {x: (x0 + x1) / 2, y: (y0 + y1) / 2, z: Math.min((l - 24) / (x1 - x0), (bas - haut - 12) / (y1 - y0), 6)};
    if (!garder) cadrer(false);
  }
  peindre();
}
function viser(vers, anime = true) {
  if (anime && !calme.matches) CIEL.but = {de: {...CIEL.vue}, vers, debut: performance.now()};
  else { CIEL.vue = {...vers}; CIEL.but = null; }
  peindre();
}
function cadrer(anime = true) {
  const z = choix(), o = z && (z.t.sous[z.s]?.pts.length ? z.t.sous[z.s] : z.t), g = CIEL.cadre;
  if (g) viser(o ? {x: o.x, y: o.y, z: Math.min(CIEL.tout.z * 14, 8, Math.min(g.l, g.bas - g.haut) / (o.r * 2.15))} : {...CIEL.tout}, anime);
}

const halos = new Map();
function halo(c) {  // une lueur dessinée une seule fois par couleur
  if (!halos.has(c)) {
    const k = document.createElement('canvas');
    k.width = k.height = 48;
    const x = k.getContext('2d'), d = x.createRadialGradient(24, 24, 0, 24, 24, 24);
    d.addColorStop(0, c + 'BF'); d.addColorStop(.3, c + '38'); d.addColorStop(1, c + '00');
    x.fillStyle = d;
    x.fillRect(0, 0, 48, 48);
    halos.set(c, k);
  }
  return halos.get(c);
}
let image = 0;
function peindre() {
  if (!document.hidden && !image && toile.clientWidth) image = requestAnimationFrame(dessinerCiel);
}
function projection() {
  const {l, milieu} = CIEL.cadre, v = CIEL.vue;
  return {X: p => (p.x - v.x) * v.z + l / 2, Y: p => (p.y - v.y) * v.z + milieu};
}
function dessinerCiel(temps) {
  image = 0;
  const g = CIEL.cadre, c = dessin;
  if (!g || !toile.clientWidth) return;
  if (CIEL.but) {
    const {de, vers, debut} = CIEL.but, t = Math.max(0, Math.min(1, (temps - debut) / 480)), k = t * t * (3 - 2 * t);
    CIEL.vue = {x: de.x + (vers.x - de.x) * k, y: de.y + (vers.y - de.y) * k, z: de.z * Math.pow(vers.z / de.z, k)};
    if (t === 1) CIEL.but = null;
  }
  let bouge = !!CIEL.but;
  const zone = eclaire(), {X, Y} = projection(), z = CIEL.vue.z;
  for (const p of CIEL.pts) {
    const vers = lumiere(p, zone), d = vers - p.a;
    if (Math.abs(d) < .02 || calme.matches) p.a = vers;
    else { p.a += d * .22; bouge = true; }
  }
  const gros = Math.min(2.6, Math.pow(z / CIEL.tout.z, .42)) * (g.l < 600 ? .6 : .72) * (CIEL.pts.length < 400 ? 1.5 : 1);
  const dedans = (a, b, m = 6) => a > -m && a < g.l + m && b > g.haut - m && b < g.bas + m;
  c.setTransform(g.dpr, 0, 0, g.dpr, 0, 0);
  c.globalAlpha = 1;
  c.clearRect(0, 0, g.l, g.h);
  c.save();
  c.beginPath(); c.rect(0, g.haut, g.l, g.bas - g.haut); c.clip();
  for (const t of CIEL.themes) if (t.pts.length) {  // la nébuleuse du sujet
    const r = t.r * z * 1.25, a = X(t), b = Y(t);
    if (!dedans(a, b, r)) continue;
    c.globalAlpha = CIEL.vise || CIEL.feux ? .12 : zone ? (zone.t === t ? .3 : .05) : .22;
    c.drawImage(halo(t.couleur), a - r, b - r, 2 * r, 2 * r);
  }
  c.lineWidth = Math.min(1.1, .5 * gros + .15);
  for (const t of CIEL.themes) for (const net of [false, true]) {  // vrais liens : pâles partout, nets dans la partie éclairée
    c.beginPath();
    for (const [p, q] of t.liens) {
      const force = Math.min(p.a, q.a);
      if (force > 1.04 !== net || force < .5) continue;
      const x1 = X(p), y1 = Y(p), x2 = X(q), y2 = Y(q);
      if (!dedans(x1, y1) && !dedans(x2, y2)) continue;
      c.moveTo(x1, y1); c.lineTo(x2, y2);
    }
    c.globalAlpha = net ? .5 : .2;
    c.strokeStyle = t.couleur;
    c.stroke();
  }
  for (const t of CIEL.themes) for (const p of t.pts) {
    const a = X(p), b = Y(p);
    if (!dedans(a, b, 14)) continue;
    const r = p.r * gros, force = Math.min(1, p.a) * p.force;
    if (p.force === 1 && p.a > .3) { c.globalAlpha = force * .8; c.drawImage(halo(t.couleur), a - r * 3.2, b - r * 3.2, r * 6.4, r * 6.4); }
    c.globalAlpha = force;
    c.fillStyle = t.couleur;
    c.beginPath(); c.arc(a, b, r, 0, 7); c.fill();
    if (p.force === 1) { c.fillStyle = '#fff'; c.globalAlpha = force * .75; c.beginPath(); c.arc(a, b, r * .45, 0, 7); c.fill(); }
  }
  const coeur = CIEL.vise || CIEL.choisie;
  if (coeur) {  // ses voisines, même dans un autre sujet
    c.globalAlpha = .85; c.strokeStyle = '#FFE0A4'; c.lineWidth = 1.2;
    c.beginPath();
    for (const q of coeur.v) { c.moveTo(X(coeur), Y(coeur)); c.lineTo(X(q), Y(q)); }
    c.stroke();
    c.globalAlpha = 1; c.strokeStyle = '#fff'; c.lineWidth = 1.6;
    c.beginPath(); c.arc(X(coeur), Y(coeur), coeur.r * gros + 5, 0, 7); c.stroke();
  }
  nommer(c, g, X, Y, zone);
  c.restore();
  if (bouge) peindre();
}
function nommer(c, g, X, Y, zone) {
  const pris = [], z = CIEL.vue.z, px = g.l < 600 ? 13 : 14;
  const ecrire = (nom, pts, o, taille, couleur, force) => {
    if (!pts.length) return;
    const n = CIEL.feux ? `${fr(trouves(pts))} sur ${fr(pts.length)}` : fr(pts.length), h = taille * 2.3;
    c.font = `700 ${taille}px "Segoe UI",sans-serif`;
    const l = Math.max(c.measureText(nom).width, 30) + 8;
    let a = X(o);
    if (a < -l / 2 || a > g.l + l / 2) return;
    a = Math.max(l / 2 + 4, Math.min(g.l - l / 2 - 4, a));
    const r = [0, -h, h].map(d => [a - l / 2, Y(o) + d - h / 2, a + l / 2, Y(o) + d + h / 2])  // place prise : juste au-dessus, ou en dessous
      .find(r => r[1] >= g.haut && r[3] <= g.bas && !pris.some(p => p[0] < r[2] && p[2] > r[0] && p[1] < r[3] && p[3] > r[1]));
    if (!r) return;
    pris.push(r);
    const b = r[1] + h / 2;
    c.globalAlpha = force; c.textAlign = 'center'; c.textBaseline = 'middle'; c.lineJoin = 'round'; c.lineWidth = 4; c.strokeStyle = '#0B1020';
    c.strokeText(nom, a, b - taille * .5); c.fillStyle = '#fff'; c.fillText(nom, a, b - taille * .5);
    c.font = `600 ${Math.max(12, taille - 3)}px "Segoe UI",sans-serif`;
    c.strokeText(n, a, b + taille * .65); c.fillStyle = couleur; c.fillText(n, a, b + taille * .65);
  };
  const force = CIEL.vise || CIEL.choisie ? .35 : 1, pres = choix()?.t;
  const detail = CIEL.themes.filter(t => t.sous.length > 1 && (zone ? zone.t === t && (pres === t || zone.s != null) : t.r * z > Math.min(g.l, g.bas - g.haut) * .42));
  for (const t of detail) t.sous.forEach((s, j) => { if (zone?.s == null || zone.s === j) ecrire(s.nom, s.pts, s, px, t.couleur, force); });
  for (const t of [...CIEL.themes].sort((a, b) => b.pts.length - a.pts.length)) if (!detail.includes(t) && (t.pts.length * 400 > CIEL.pts.length || z > CIEL.tout.z * 2)) ecrire(t.libelle, t.pts, t, g.l < 600 ? 13 : 16, t.couleur, !CIEL.vise && zone && zone.t !== t ? .25 : force);
}

/* ---------- La liste des catégories du ciel ---------- */
function listeSujets() {
  const c = choix(), boite = $('sujets');
  const bouton = (t, s, nom, pts) => {
    const n = trouves(pts);
    return `<li><button type="button" data-t="${t.i}"${s == null ? '' : ` data-s="${s}"`} class="${n ? '' : 'vide'}" style="--c:${t.couleur}" aria-pressed="${c?.t === t && c.s === s}">${s == null ? '<i></i>' : ''}${esc(nom)}<span>${fr(n)}</span></button>`;
  };
  const sous = t => t.sous.length < 2 ? '' : `<ul>${t.sous.map((s, j) => s.pts.length ? bouton(t, j, s.nom, s.pts) + '</li>' : '').join('')}</ul>`;
  const actif = boite.contains(document.activeElement) && document.activeElement.dataset;
  const gauche = [...boite.querySelectorAll(':scope > ul')].map(ul => ul.scrollLeft);
  const T = CIEL.themes.filter(t => t.pts.length);
  boite.parentNode.hidden = !T.length;
  boite.innerHTML = `<ul>${T.map(t => `${bouton(t, null, t.libelle, t.pts)}${c?.t === t && !etroit.matches ? sous(t) : ''}</li>`).join('')}</ul>${etroit.matches && c ? sous(c.t) : ''}`;
  boite.querySelectorAll(':scope > ul').forEach((ul, i) => { ul.scrollLeft = gauche[i] || 0; });
  if (actif) boite.querySelector(`[data-t="${actif.t}"]${actif.s == null ? ':not([data-s])' : `[data-s="${actif.s}"]`}`)?.focus({preventScroll: true});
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
  const lu = b => ({t: CIEL.themes[b.dataset.t], s: b.dataset.s == null ? null : +b.dataset.s}), boite = $('sujets');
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
for (const el of [toile, teteCiel, piedCiel]) tailleCiel.observe(el);
window.addEventListener('resize', () => disposer());
calme.addEventListener('change', peindre);
etroit.addEventListener('change', () => CIEL.pts.length && listeSujets());
document.addEventListener('visibilitychange', () => {
  if (document.hidden) { cancelAnimationFrame(image); image = 0; } else { disposer(); peindre(); }
});

/* ---------- Souris, doigts, clavier ---------- */
const position = e => { const r = toile.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
const monde = ([a, b]) => ({x: (a - CIEL.cadre.l / 2) / CIEL.vue.z + CIEL.vue.x, y: (b - CIEL.cadre.milieu) / CIEL.vue.z + CIEL.vue.y});
const dansCiel = m => CIEL.cadre && m[1] > CIEL.cadre.haut && m[1] < CIEL.cadre.bas;
function proche(m, rayon) {
  if (!dansCiel(m)) return null;
  const o = monde(m), zone = choix();
  let min = (rayon / CIEL.vue.z) ** 2, p = null;
  for (const q of CIEL.pts) {
    const d = (q.x - o.x) ** 2 + (q.y - o.y) ** 2;
    if (d < min && (!zone || q.t === zone.t) && (!CIEL.feux || CIEL.feux.has(q.id))) { min = d; p = q; }
  }
  return p;
}
function partie(m) {
  if (!dansCiel(m)) return null;
  const o = monde(m), t = CIEL.themes.find(t => t.pts.length && Math.hypot(t.x - o.x, t.y - o.y) < t.r);
  if (!t || choix()?.t !== t || t.sous.length < 2) return t && {t, s: null};
  const [d, s] = t.sous.map((s, j) => [s.pts.length ? Math.hypot(s.x - o.x, s.y - o.y) / s.r : 9, j]).sort((a, b) => a[0] - b[0])[0];
  return {t, s: d < 1.1 ? s : null};
}
function zoomer(k, m) {
  const g = CIEL.cadre, v = CIEL.vue;
  if (!g || !CIEL.pts.length) return false;
  m ||= [g.l / 2, g.milieu];
  const z = Math.max(CIEL.tout.z * .8, Math.min(Math.max(CIEL.tout.z * 22, 8), v.z * k)), a = monde(m);
  if (!Number.isFinite(z) || z === v.z) return false;
  CIEL.but = null;
  v.z = z;
  const b = monde(m);
  v.x += a.x - b.x; v.y += a.y - b.y;
  peindre();
  return true;
}
function deplacer(dx, dy) {
  CIEL.but = null;
  CIEL.vue.x -= dx / CIEL.vue.z;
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
    pointer(p);
    toile.classList.toggle('vise', !!(p || partie(m)));
    b.classList.toggle('cache', !p);
    if (p) {
      b.innerHTML = `${esc(p.sujet)}<small>${esc(p.t.libelle)} · ${esc(libelleStatut(p.statut))} · ${p.v.length} proche${pluriel(p.v.length)}</small>`;
      b.style.left = `${Math.max(8, Math.min(m[0] + 14, g.l - b.offsetWidth - 8))}px`;
      b.style.top = `${Math.max(g.haut, Math.min(m[1] + 14, g.bas - b.offsetHeight))}px`;
    }
  };
  toile.onpointerup = toile.onpointercancel = toile.onlostpointercapture = e => {
    if (!doigts.delete(e.pointerId)) return;
    if (!doigts.size) toile.classList.remove('prise');
    if (e.type !== 'pointerup' || doigts.size || glisse) return;
    const m = position(e), z = partie(m), souris = e.pointerType === 'mouse', c = choix();
    const p = souris || CIEL.vue.z > CIEL.tout.z * 1.6 ? proche(m, souris ? 9 : 18) : null;
    if (p) ouvrirEtoile(p);
    else if (z && (z.t !== c?.t || z.s !== c.s)) choisir(z.t, z.s);
  };
  toile.onpointerleave = arreterSurvol;
}

let numFait = 0;
async function ouvrirEtoile(p) {
  const n = ++numFait, g = CIEL.cadre, voir = () => { if (matchMedia('(max-width:1099px)').matches) $('etoile').scrollIntoView({block: 'nearest'}); };
  CIEL.choisie = p;
  arreterSurvol();
  if (g) {
    const {X, Y} = projection(), a = X(p), b = Y(p);
    if (a < 30 || a > g.l - 30 || b < g.haut + 20 || b > g.bas - 20) viser({x: p.x, y: p.y, z: Math.max(CIEL.vue.z, CIEL.tout.z * 2.5)});
  }
  $('etoileTitre').textContent = p.t.sous.length > 1 && p.t.sous[p.s]?.nom || p.t.libelle;
  $('etoileContenu').textContent = 'Chargement du fait…';
  $('etoile').hidden = false;
  document.querySelector('.savoir-defile').scrollTop = 0;
  $('etoileFermer').focus({preventScroll: true});
  voir();
  peindre();
  try {
    const r = await lireJSON('/fait?' + new URLSearchParams({id: p.id}));
    if (n !== numFait) return;
    if (r.faits.length) {
      $('etoileContenu').innerHTML = r.faits.map(carteFait).join('') + (p.v.length ? `<h3 class="voisines">${p.v.length > 1 ? `${p.v.length} faits proches` : 'Un fait proche'}</h3><ul class="voisines">${p.v.map(q =>
        `<li data-id="${esc(q.id)}"><button type="button" class="second">${esc(q.sujet)}<small>${esc(libelleStatut(q.statut))} · ${esc(q.t.libelle)}</small></button></li>`).join('')}</ul>` : '');
    } else $('etoileContenu').textContent = 'Ce fait n’est plus disponible.';
  } catch {
    if (n === numFait) $('etoileContenu').textContent = 'Ce fait ne se charge pas. Réessaie.';
  }
  if (n === numFait) voir();
}
$('etoileContenu').onclick = e => { const p = CIEL.par.get(e.target.closest('.voisines [data-id]')?.dataset.id); if (p) ouvrirEtoile(p); };
function fermerEtoile(rendreFocus = true) {
  if ($('etoile').hidden) return;
  ++numFait;
  $('etoile').hidden = true;
  $('etoileContenu').textContent = '';
  CIEL.choisie = CIEL.vise = null;
  if (rendreFocus) toile.focus({preventScroll: true});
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
