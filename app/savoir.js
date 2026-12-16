/* Le logiciel et le site utilisent le même ciel et les mêmes fiches. */
const $ = id => document.getElementById(id);
const esc = t => String(t ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const fr = n => Number(n).toLocaleString('fr-FR');
const pluriel = n => n > 1 ? 's' : '';
const STATUTS = {verifie: 'Vérifié', probable: 'Probable', montre: 'Montré en vidéo', conflit: 'En conflit', non_verifie: 'Non vérifié', faux: 'Faux'};
const libelleStatut = s => Object.hasOwn(STATUTS, s) ? STATUTS[s] : s || 'Statut inconnu';
const nomTheme = t => {
  const mots = {video: 'vidéo', modeles: 'modèles', velo: 'vélo', mecanique: 'mécanique', ia: 'IA', '3d': '3D'};
  const nom = String(t || 'divers').replaceAll('-', ' ').replace(/\b(video|modeles|velo|mecanique|ia|3d)\b/g, m => mots[m]);
  return nom.charAt(0).toUpperCase() + nom.slice(1);
};
$('rStatut').insertAdjacentHTML('beforeend', Object.entries(STATUTS).map(([k, n]) =>
  `<option value="${esc(k)}">${esc(n)}</option>`).join('') + '<option value="perdu">Plus confirmé ou remplacé</option>');

const lien = (u, texte, classe = '') => /^https?:\/\//i.test(u || '') ?
  `<a class="${esc(classe)}" href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(texte)}</a>` : '';
const jourFr = j => {
  const d = /^(\d{4})-(\d\d)-(\d\d)$/.exec(j || '');
  return d ? `${d[3]}/${d[2]}/${d[1]}` : '';
};
const quand = f => jourFr(f.date) ?
  ` · ${f.statut === 'verifie' ? 'vérifié' : f.remplace_par ? 'remplacé' : 'contrôlé'} le ${jourFr(f.date)}` : '';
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
  const statut = Object.hasOwn(STATUTS, f.statut) ? f.statut : 'non_verifie';
  const actions = lien(f.preuve, 'Voir la preuve') +
    lien(auMoment(s), /^doc_/.test(s.video || '') ? 'Voir la page' : 'Voir la vidéo', 'video');
  return `<article class="fait"><span class="badge ${esc(statut)}"><svg aria-hidden="true" focusable="false" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="${esc(ICONES_STATUT[statut])}"/></svg>${esc(libelleStatut(f.statut))}</span><h3>${esc(f.sujet)}</h3>
    <p>${esc(f.texte)}</p><div class="detail">${esc(nomTheme(f.theme))}${s.minutage ? ' · à ' + esc(s.minutage) : ''}${esc(quand(f))}${f.perdu && !f.remplace_par ? ' · <b>n’est plus confirmé</b>' : ''}${f.par_sens ? ' · même sens, avec d’autres mots' : f.proche ? ' · seulement une partie de tes mots' : ''}</div>
    ${actions ? `<div class="actions">${actions}</div>` : ''}
    ${projet(f)}${anciennes(f)}${f.note ? `<details><summary>Pourquoi ce statut</summary><p class="detail">${esc(f.note)}</p></details>` : ''}</article>`;
}
async function lireJSON(url) {
  const rep = await fetch(url, {cache: 'no-store'});
  if (!rep.ok) throw new Error();
  return rep.json();
}

const CIEL = {
  pts: [], themes: [], par: new Map(), sources: new Map(),
  vue: {x: 0, y: 0, z: 1}, but: null, cible: null, cadre: null,
  theme: '', ids: null, feux: null, partiels: new Set(), resultats: [], aretes: [],
  recherche: {q: '', statut: '', theme: '', total: null}, stats: null,
  debut: 0, invalide: true, affichees: 0, choisie: null, survol: null,
  message: '', erreurCiel: '', chargement: 0
};
const toile = $('toile');
const teteCiel = $('ciel').querySelector('.ciel-tete');
const piedCiel = $('ciel').querySelector('.ciel-pied');
const calme = matchMedia('(prefers-reduced-motion: reduce)');
const LUEURS = ['#9E8EF7', '#729EF5', '#55C6A7', '#63B7D9', '#D98CA9', '#D99768'];
const hasard = t => {
  let h = 2166136261;
  for (const c of t) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  h ^= h >>> 15;
  return (h >>> 0) / 4294967296;
};

let numR = 0;
async function chercher() {
  const n = ++numR;
  const q = $('rQ').value.trim(), statut = $('rStatut').value, theme = $('rTheme').value;
  const liste = $('rFaits');
  fermerEtoile(false);
  liste.setAttribute('aria-busy', 'true');
  try {
    const r = await lireJSON('/chercher?' + new URLSearchParams({q, statut, theme}));
    if (n !== numR) return;
    $('rTheme').innerHTML = '<option value="">Tous</option>' + r.themes.map(t =>
      `<option value="${esc(t)}">${esc(nomTheme(t))}</option>`).join('');
    $('rTheme').value = r.themes.includes(theme) ? theme : '';
    CIEL.recherche = {q, statut, theme: $('rTheme').value, total: r.total};
    CIEL.partiels = new Set(r.partiels || []);
    CIEL.message = !r.themes.length ? 'Ta base est encore vide. Elle se remplit quand le logiciel analyse des vidéos.'
      : !r.total ? 'Aucun résultat. Essaie d’autres mots ou change les filtres.' : '';
    liste.innerHTML = r.faits.length ?
      `<ol role="list">${r.faits.map(f => `<li>${carteFait(f)}</li>`).join('')}</ol>${r.total > r.faits.length ? `<p class="detail">Les ${esc(fr(r.faits.length))} premiers faits sont affichés.</p>` : ''}` : '';
    allumer(q ? r.ids || [] : null, CIEL.recherche.theme);
  } catch {
    if (n !== numR) return;
    CIEL.message = 'La recherche n’a pas marché. Réessaie dans un instant.';
    bilanCiel();
  } finally {
    if (n === numR) liste.removeAttribute('aria-busy');
  }
}
function bilanCiel() {
  const {q, statut, theme, total} = CIEL.recherche;
  const stats = CIEL.stats;
  const faits = `${fr(total ?? 0)} fait${pluriel(total ?? 0)}`;
  const n = stats?.n ?? (!q && !statut && !theme ? total : null);
  const nombre = q ? `${faits} pour « ${q} »` : theme ? `${nomTheme(theme)} : ${faits}` :
    statut ? `${faits} · ${statut === 'perdu' ? 'Plus confirmé ou remplacé' : libelleStatut(statut)}` :
    n == null ? '' : `${fr(n)} étoile${pluriel(n)}`;
  if ($('cNombre').textContent !== nombre) $('cNombre').textContent = nombre;
  $('cEffacer').hidden = !(q || theme || statut || $('rQ').value.trim());
  $('cDetail').textContent = stats?.n && !q && !theme && !statut ?
    `${fr(stats.verifies)} vérifiée${pluriel(stats.verifies)} · ${fr(CIEL.themes.length)} sujet${pluriel(CIEL.themes.length)} · ${fr(stats.sources)} source${pluriel(stats.sources)}${stats.neuf && stats.neuf < stats.n ? ` · ${fr(stats.neuf)} de plus en 7 jours` : ''}` : '';
  document.querySelector('.savoir-vue').classList.toggle('cote', !!(q || theme || statut) && total > 0);
  $('rBilan').textContent = CIEL.message || CIEL.erreurCiel;
}
function legende() {
  $('cLegende').innerHTML = CIEL.feux ?
    '<span><i class="trouve"></i>Fait trouvé</span>' +
      (CIEL.resultats.some(p => CIEL.partiels.has(p.id)) ? '<span><i class="proche"></i>Mots proches ou même sens</span>' : '') :
    '<span><i></i>Vérifié</span><span><i class="autre"></i>Autre statut</span>';
}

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
  arreterSurvol();
  placer(d);
  const semaine = new Date(Date.now() - 7 * 864e5).toISOString().slice(0, 10);
  CIEL.stats = {neuf: d.etoiles.filter(e => e[5] > semaine).length, n: CIEL.pts.length, verifies: CIEL.pts.filter(p => p.statut === 'verifie').length, sources: d.videos};
  toile.setAttribute('aria-label', CIEL.pts.length ?
    `Carte de ${fr(CIEL.pts.length)} faits. ${CIEL.themes.map(t => `${nomTheme(t.nom)}, ${fr(t.pts.length)}`).join(' · ')}` :
    'Ciel vide');
  CIEL.debut = performance.now();
  disposer(true);
  bilanCiel();
}

/* Les figures utilisent sept positions fixes propres au sujet. */
const FIGURES = {
  'montage-video': [[-.66,.41],[-.65,-.13],[-.47,-.44],[.03,-.57],[.60,-.69],[.63,-.12],[.59,.41]],
  'outils-ia': [[-.63,-.37],[-.63,.37],[-.19,.01],[.21,-.37],[.21,.38],[.53,.39],[.69,-.15]],
  cuisine: [[-.70,-.31],[-.43,-.23],[-.31,.38],[.29,.40],[.44,-.23],[.10,-.27],[-.25,-.28]],
  jardinage: [[-.44,.60],[-.12,.21],[-.43,-.12],[-.13,-.53],[.56,-.63],[.55,.02],[.32,.29]],
  photo: [[-.68,.41],[-.68,-.22],[-.34,-.23],[-.14,-.50],[.29,-.48],[.66,-.20],[.65,.42]],
  bricolage: [[-.54,.56],[-.07,-.12],[-.43,-.41],[-.33,-.60],[.42,-.49],[.68,-.22],[.31,-.13]],
  musique: [[-.54,.17],[-.68,.37],[-.47,.54],[-.24,.32],[-.24,-.58],[.18,-.46],[.45,-.17]],
  'velo-et-mecanique': [[-.66,.35],[-.39,-.27],[.03,.39],[.36,-.37],[.65,.33],[.48,.54],[.20,.33]],
  astronomie: [[-.62,.14],[-.22,-.13],[.04,-.60],[.26,-.12],[.67,.08],[.23,.25],[-.02,.57]]
};
const FERMER_FIGURE = new Set(['montage-video', 'jardinage', 'photo', 'bricolage']);

function placer(d) {
  CIEL.par = new Map();
  CIEL.sources = new Map();
  const groupes = d.themes.map((nom, i) => ({nom, i, pts: [], figure: [], lots: Array.from({length: 6}, () => [])}));
  CIEL.pts = d.etoiles.map(e => {
    const t = groupes[e[1]];
    const cle = `${t.nom}:${e[0]}`;
    const a = hasard(cle + ':angle') * Math.PI * 2;
    const r = Math.pow(hasard(cle + ':rayon'), .81) *
      (.91 + .06 * Math.sin(3 * a + t.i) + .03 * Math.cos(5 * a + t.i));
    const p = {
      id: e[0], statut: e[2], sujet: e[3], t, cle,
      u: Math.cos(a) * r, v: Math.sin(a) * r,
      taille: Math.floor(hasard(cle + ':taille') * 3),
      x: 0, y: 0, vers: null
    };
    if (e[4]) {
      if (!CIEL.sources.has(e[4])) CIEL.sources.set(e[4], []);
      p.source = CIEL.sources.get(e[4]);
      p.source.push(p);
    } else {
      p.source = [p];
    }
    t.pts.push(p);
    CIEL.par.set(p.id, p);
    return p;
  });
  CIEL.themes = groupes.sort((a, b) => b.pts.length - a.pts.length);
  for (const t of groupes) {
    const verifies = t.pts.filter(p => p.statut === 'verifie')
      .map(p => [p, hasard(p.cle + ':figure')])
      .sort((a, b) => a[1] - b[1] || a[0].cle.localeCompare(b[0].cle));
    const modele = Object.hasOwn(FIGURES, t.nom) ? FIGURES[t.nom] :
      Array.from({length: 7}, (_, i) => {
        const a = (i / 7 + hasard(t.nom + ':angle')) * Math.PI * 2;
        const r = .40 + hasard(`${t.nom}:${i}`) * .32;
        return [Math.cos(a) * r, Math.sin(a) * r];
      });
    // Six faits vérifiés suffisent, et une belle figure ne justifie jamais d’inventer un fait.
    if (verifies.length >= 6) {
      t.figure = verifies.slice(0, modele.length).map(([p], i) => {
        [p.u, p.v] = modele[i];
        p.figure = true;
        return p;
      });
    }
    for (const p of t.pts) if (!p.figure) t.lots[p.taille + (p.statut === 'verifie' ? 3 : 0)].push(p);
  }
}

function cadreCiel() {
  const l = toile.clientWidth, h = toile.clientHeight;
  const haut = teteCiel.offsetHeight, bas = h - piedCiel.offsetHeight;
  return {l, h, haut, bas, centreY: (haut + bas) / 2, dpr: Math.min(2, window.devicePixelRatio || 1)};
}
function disposer(force = false) {
  const cadre = cadreCiel();
  const {l, h, haut, bas} = cadre;
  if (!l || !h || bas <= haut) return;
  if (!force && CIEL.cadre && Object.keys(cadre).every(k => cadre[k] === CIEL.cadre[k])) return;
  CIEL.cadre = cadre;
  const n = CIEL.themes.length;
  const colonnes = l < 580 ? 2 : l < 1070 ? 3 : 5;
  const rangs = l < 580 && n === 9 ? [2, 2, 3, 2] :
    Array.from({length: Math.ceil(n / colonnes)}, (_, i) => Math.min(colonnes, n - i * colonnes));
  const pasY = (bas - haut - 12) / Math.max(1, rangs.length);
  const ordre = n === 9 && colonnes === 5 ?
    [4, 1, 7, 3, 6, 8, 2, 0, 5].map(i => CIEL.themes[i]) : CIEL.themes;
  let i = 0;
  rangs.forEach((nb, rang) => {
    const pasX = (l - 24) / Math.max(colonnes, nb);
    for (let j = 0; j < nb; j++) {
      const t = ordre[i++];
      const taille = .56 + .44 * Math.sqrt(t.pts.length / CIEL.themes[0].pts.length);
      t.x = l / 2 + (j - (nb - 1) / 2) * pasX;
      t.y = haut + 6 + rang * pasY + (pasY - 46) / 2;
      t.ry = Math.max(4, Math.min(.46 * (pasY - 46), .4 * pasX)) * taille;
      t.rx = Math.min(.43 * pasX, t.ry * (l < 580 ? 1.24 : 1.6));
      t.pas = pasX;
      for (const p of t.pts) {
        p.x = t.x + p.u * t.rx;
        p.y = t.y + p.v * t.ry;
      }
    }
  });
  for (const source of CIEL.sources.values()) {
    source.sort((a, b) => a.t.i - b.t.i || a.x - b.x || a.y - b.y);
    source.forEach((p, i) => { p.vers = source[i - 1] || null; });
  }
  preparerFeux();
  const cible = CIEL.cible || (force ? CIEL.theme : '');
  viser(CIEL.themes.find(t => t.nom === cible), false);
  legende();
}

function viser(sujet, anime = true) {
  const {l, haut, bas, centreY} = cadreCiel();
  if (!l || bas <= haut) return;
  CIEL.cible = sujet?.nom || null;
  let vue = {x: l / 2, y: centreY, z: 1};
  if (sujet) {
    const z = Math.max(1.12, Math.min(4, (l - 32) / (sujet.rx * 2 + 12), (bas - haut - 52) / (sujet.ry * 2 + 12)));
    vue = {x: sujet.x, y: sujet.y + 17 / z, z};
  }
  if (anime && !calme.matches) {
    CIEL.but = {de: {...CIEL.vue}, vers: vue, debut: performance.now()};
  } else {
    CIEL.vue = vue;
    CIEL.but = null;
    CIEL.invalide = true;
  }
  peindre();
}
function toutVoir(anime = true) {
  viser(null, anime);
}

function allumer(ids, theme) {
  const change = theme !== CIEL.theme || !!ids !== !!CIEL.ids;
  CIEL.theme = theme;
  CIEL.ids = ids;
  CIEL.debut = performance.now();
  preparerFeux();
  legende();
  bilanCiel();
  const t = CIEL.themes.find(t => t.nom === theme);
  if (t && CIEL.cible !== t.nom) viser(t);
  else if (!t && change) toutVoir();
  peindre();
}
function preparerFeux() {
  const statut = CIEL.recherche.statut;
  const ids = CIEL.ids ?? (statut && statut !== 'perdu' ?
    CIEL.pts.filter(p => p.statut === statut && (!CIEL.theme || p.t.nom === CIEL.theme)).map(p => p.id) : null);
  CIEL.feux = ids && new Set(ids);
  CIEL.resultats = ids ? [...CIEL.feux].map(id => CIEL.par.get(id)).filter(Boolean) : [];
  CIEL.aretes = [];
  CIEL.invalide = true;
  if (!CIEL.resultats.length) return;

  // Cherche des voisins dans les cases proches, puis garde jusqu’à 40 traits.
  const maille = 12, grille = new Map(), candidats = [];
  const cle = (a, b) => `${a}/${b}`;
  CIEL.resultats.forEach((p, i) => {
    const k = cle(Math.floor(p.x / maille), Math.floor(p.y / maille));
    if (!grille.has(k)) grille.set(k, []);
    grille.get(k).push(i);
  });
  CIEL.resultats.forEach((p, i) => {
    let marge = maille ** 2, min = maille ** 2, voisin = -1;
    const a = Math.floor(p.x / maille), b = Math.floor(p.y / maille);
    for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) {
      for (const j of grille.get(cle(a + dx, b + dy)) || []) {
        if (j === i) continue;
        const q = CIEL.resultats[j], d = (p.x - q.x) ** 2 + (p.y - q.y) ** 2;
        marge = Math.min(marge, d);
        if (q.t === p.t && d < min) { min = d; voisin = j; }
      }
    }
    p.margeHalo = Math.sqrt(marge) * .44;
    if (CIEL.ids && voisin >= 0) candidats.push({i, j: voisin, d: min});
  });
  candidats.sort((a, b) => a.d - b.d);
  const relies = new Set();
  for (const {i, j, d} of candidats) {
    if (!d || relies.has(i) || relies.has(j)) continue;
    CIEL.aretes.push({p: CIEL.resultats[i], q: CIEL.resultats[j], rang: Math.max(i, j)});
    relies.add(i);
    relies.add(j);
    if (CIEL.aretes.length === 40) break;
  }
}

/* Le fond et les étoiles déjà allumées sont mémorisés dans deux canevas de réserve. */
const reserve = document.createElement('canvas');
const braises = document.createElement('canvas');
const fond = reserve.getContext('2d');
const lueurs = braises.getContext('2d');
const dessin = toile.getContext('2d');
let image = 0;
function peindre() {
  if (!document.hidden && !image && toile.clientWidth) image = requestAnimationFrame(dessinerCiel);
}
function projection() {
  const {l, centreY} = CIEL.cadre;
  const v = CIEL.vue;
  return {X: p => (p.x - v.x) * v.z + l / 2, Y: p => (p.y - v.y) * v.z + centreY};
}
function bornerCiel(ctx, {l, haut, bas}) {
  ctx.save();
  ctx.beginPath();
  ctx.rect(0, haut, l, bas - haut);
  ctx.clip();
}
function disque(ctx, x, y, r) {
  ctx.moveTo(x + r, y);
  ctx.arc(x, y, r, 0, 2 * Math.PI);
}
function segment(ctx, p, q, X, Y) {
  ctx.moveTo(X(p), Y(p));
  ctx.lineTo(X(q), Y(q));
}
function nommer(ctx, t, g, X, Y) {
  const a = X(t), y = Y(t) + t.ry * CIEL.vue.z + 7;
  if (a < 0 || a > g.l || y < g.haut || y + 14 > g.bas) return;
  const largeur = Math.min(t.pas - 15, g.l - 24);
  ctx.font = `700 ${g.l < 580 ? 13 : 15}px "Segoe UI",sans-serif`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'top';
  const nom = nomTheme(t.nom), lignes = [nom];
  if (ctx.measureText(nom).width > largeur) {
    const mots = nom.split(' ');
    for (let i = 1; i < mots.length; i++) {
      const ligne = mots.slice(0, i).join(' ');
      if (ctx.measureText(ligne).width > largeur) break;
      lignes[0] = ligne;
      lignes[1] = mots.slice(i).join(' ');
    }
  }
  const x = Math.max(largeur / 2 + 4, Math.min(g.l - largeur / 2 - 4, a));
  if (y + lignes.length * 15 + 13 > g.bas) return;
  ctx.lineJoin = 'round';
  ctx.lineWidth = 3;
  ctx.strokeStyle = '#0B1020';
  ctx.fillStyle = '#EEF1FF';
  lignes.forEach((ligne, i) => {
    ctx.strokeText(ligne, x, y + i * 15, largeur);
    ctx.fillText(ligne, x, y + i * 15, largeur);
  });
  ctx.font = '600 12px "Segoe UI",sans-serif';
  ctx.fillStyle = '#FFD496';
  ctx.fillText(fr(t.pts.length), x, y + lignes.length * 15, largeur);
}

function dessinerFond(g, X, Y) {
  const z = CIEL.vue.z, gros = Math.sqrt(z);
  fond.clearRect(0, 0, g.l, g.h);
  bornerCiel(fond, g);
  for (const t of CIEL.themes) {
    const a = X(t), b = Y(t), rx = t.rx * z, ry = t.ry * z;
    if (a + rx * 1.4 < 0 || a - rx * 1.4 > g.l || b + ry * 1.4 < g.haut || b - ry * 1.4 > g.bas) continue;
    const pale = CIEL.theme && t.nom !== CIEL.theme ? .26 : 1;
    const couleur = LUEURS[t.i % LUEURS.length];
    fond.save();
    fond.translate(a, b);
    fond.scale(rx * 1.4, ry * 1.4);
    const halo = fond.createRadialGradient(0, 0, 0, 0, 0, 1);
    halo.addColorStop(0, couleur + '34');
    halo.addColorStop(.55, couleur + '1a');
    halo.addColorStop(1, couleur + '00');
    fond.globalAlpha = pale * (CIEL.feux ? .55 : 1);
    fond.fillStyle = halo;
    fond.fillRect(-1, -1, 2, 2);
    fond.restore();

    if (z >= 2.4) {
      fond.globalAlpha = .23 * pale;
      fond.strokeStyle = '#A6B6F1';
      fond.lineWidth = .65;
      fond.beginPath();
      for (const p of t.pts) if (p.vers?.t === t && Math.hypot(p.x - p.vers.x, p.y - p.vers.y) < 30) {
        segment(fond, p, p.vers, X, Y);
      }
      fond.stroke();
    }
    const visible = p => X(p) >= -5 && X(p) <= g.l + 5 && Y(p) >= g.haut - 5 && Y(p) <= g.bas + 5;
    t.lots.forEach((lot, i) => {
      fond.globalAlpha = pale * (CIEL.feux ? .28 : i < 3 ? .68 : .95);
      fond.fillStyle = i < 3 ? '#A6B6F1' : '#FFE9C4';
      const rayon = [.38, .68, 1.05][i % 3] * gros;
      fond.beginPath();
      for (const p of lot) if (visible(p)) disque(fond, X(p), Y(p), rayon);
      fond.fill();
    });

    if (t.figure.length) {
      const force = pale * (CIEL.feux ? .42 : 1);
      fond.globalAlpha = .53 * force;
      fond.strokeStyle = '#E5C8A7';
      fond.lineWidth = .75;
      fond.beginPath();
      fond.moveTo(X(t.figure[0]), Y(t.figure[0]));
      for (const p of t.figure.slice(1)) fond.lineTo(X(p), Y(p));
      if (FERMER_FIGURE.has(t.nom)) fond.closePath();
      fond.stroke();
      for (const p of t.figure) if (visible(p)) {
        const x = X(p), y = Y(p), r = 3.8 * gros;
        const halo = fond.createRadialGradient(x, y, 0, x, y, r);
        halo.addColorStop(0, '#FFE0A478');
        halo.addColorStop(1, '#FFE0A400');
        fond.globalAlpha = force;
        fond.fillStyle = halo;
        fond.fillRect(x - r, y - r, r * 2, r * 2);
        fond.fillStyle = '#FFF1D8';
        fond.beginPath();
        disque(fond, x, y, 1.45 * gros);
        fond.fill();
      }
    }
  }
  for (const t of CIEL.themes) {
    fond.globalAlpha = CIEL.theme && t.nom !== CIEL.theme ? .68 : 1;
    nommer(fond, t, g, X, Y);
  }
  fond.restore();
}

function allumerBraises(g, X, Y, jusqua) {
  if (jusqua <= CIEL.affichees) return;
  const z = CIEL.vue.z;
  bornerCiel(lueurs, g);
  for (let i = CIEL.affichees; i < jusqua; i++) {
    const p = CIEL.resultats[i], x = X(p), y = Y(p);
    if (x < -5 || x > g.l + 5 || y < g.haut - 5 || y > g.bas + 5) continue;
    const halo = Math.min(3.35, p.margeHalo * z);
    lueurs.fillStyle = CIEL.partiels.has(p.id) ? '#EAA969' : '#FFBA57';
    if (halo > 1) {
      lueurs.globalAlpha = .2;
      lueurs.beginPath();
      disque(lueurs, x, y, halo);
      lueurs.fill();
    }
    lueurs.globalAlpha = 1;
    lueurs.beginPath();
    disque(lueurs, x, y, Math.max(.45, Math.min(1.8, halo * .58)));
    lueurs.fill();
  }
  lueurs.restore();
  CIEL.affichees = jusqua;
}

function dessinerCiel(temps) {
  image = 0;
  if (document.hidden || !toile.clientWidth || !CIEL.cadre) return;
  const g = CIEL.cadre;
  const largeur = Math.round(g.l * g.dpr), hauteur = Math.round(g.h * g.dpr);
  if (toile.width !== largeur || toile.height !== hauteur || reserve.width !== largeur || reserve.height !== hauteur) {
    for (const c of [toile, reserve, braises]) { c.width = largeur; c.height = hauteur; }
    CIEL.invalide = true;
  }
  if (CIEL.but) {
    const {de, vers, debut} = CIEL.but;
    const t = calme.matches ? 1 : Math.max(0, Math.min(1, (temps - debut) / 320));
    const k = t * t * (3 - 2 * t);
    for (const cle of ['x', 'y', 'z']) CIEL.vue[cle] = de[cle] + (vers[cle] - de[cle]) * k;
    if (t === 1) CIEL.but = null;
    CIEL.invalide = true;
  }
  const {X, Y} = projection();
  if (CIEL.invalide) {
    for (const ctx of [fond, lueurs]) ctx.setTransform(g.dpr, 0, 0, g.dpr, 0, 0);
    dessinerFond(g, X, Y);
    lueurs.clearRect(0, 0, g.l, g.h);
    CIEL.affichees = 0;
    CIEL.invalide = false;
  }
  const n = CIEL.resultats.length;
  const part = !CIEL.ids || calme.matches ? 1 : Math.max(0, Math.min(1, (temps - CIEL.debut) / 600));
  const arrives = Math.min(n, Math.floor(part * n) + 1);
  allumerBraises(g, X, Y, arrives);

  dessin.setTransform(g.dpr, 0, 0, g.dpr, 0, 0);
  dessin.clearRect(0, 0, g.l, g.h);
  dessin.drawImage(reserve, 0, 0, g.l, g.h);
  bornerCiel(dessin, g);
  if (arrives) {
    dessin.strokeStyle = '#FFB54770';
    dessin.lineWidth = .7;
    dessin.beginPath();
    for (const a of CIEL.aretes) if (a.rang < arrives) segment(dessin, a.p, a.q, X, Y);
    dessin.stroke();
    dessin.drawImage(braises, 0, 0, g.l, g.h);
  }
  const survolAnime = dessinerSurvol(dessin, g, X, Y, temps);
  if (CIEL.choisie) {
    dessin.strokeStyle = '#FFF1D8';
    dessin.lineWidth = 1.4;
    dessin.beginPath();
    disque(dessin, X(CIEL.choisie), Y(CIEL.choisie), 6);
    dessin.stroke();
  }
  dessin.restore();
  if (CIEL.but || arrives < n || survolAnime) peindre();
}

function forceSurvol(s, temps) {
  const part = calme.matches ? 1 : Math.max(0, Math.min(1, (temps - s.debut) / 350));
  return s.de + (s.vers - s.de) * part;
}
function surligner(source) {
  const s = CIEL.survol, maintenant = performance.now();
  if (source && s?.source === source && s.vers === 1) return;
  if (!source && (!s || s.vers === 0)) return;
  CIEL.survol = source ? {source, de: s?.source === source ? forceSurvol(s, maintenant) : 0, vers: 1, debut: maintenant} :
    {source: s.source, de: forceSurvol(s, maintenant), vers: 0, debut: maintenant};
  peindre();
}
function dessinerSurvol(ctx, g, X, Y, temps) {
  const s = CIEL.survol;
  if (!s) return false;
  const force = forceSurvol(s, temps);
  if (!s.vers && !force) { CIEL.survol = null; return false; }
  ctx.globalAlpha = force * .23;
  ctx.fillStyle = '#0B1020';
  ctx.fillRect(0, g.haut, g.l, g.bas - g.haut);
  ctx.globalAlpha = force * .63;
  ctx.strokeStyle = '#FFB547';
  ctx.lineWidth = .8;
  ctx.beginPath();
  for (const p of s.source) if (p.vers) segment(ctx, p, p.vers, X, Y);
  ctx.stroke();
  ctx.globalAlpha = force;
  ctx.fillStyle = '#FFD08B';
  ctx.beginPath();
  for (const p of s.source) disque(ctx, X(p), Y(p), 2);
  ctx.fill();
  ctx.globalAlpha = 1;
  return force !== s.vers;
}
function arreterSurvol() {
  $('bulle').classList.add('cache');
  toile.classList.remove('vise');
  surligner(null);
}

const tailleCiel = new ResizeObserver(() => disposer());
for (const el of [toile, teteCiel, piedCiel]) tailleCiel.observe(el);
window.addEventListener('resize', () => disposer());
calme.addEventListener('change', peindre);
document.addEventListener('visibilitychange', () => {
  if (document.hidden) {
    cancelAnimationFrame(image);
    image = 0;
    return;
  }
  disposer();
  peindre();
});

function position(e) {
  const rect = toile.getBoundingClientRect();
  return [e.clientX - rect.left, e.clientY - rect.top];
}
function proche([x, y], rayon) {
  const g = CIEL.cadre;
  if (!g || y < g.haut || y > g.bas) return null;
  const {X, Y} = projection();
  let min = rayon ** 2, choix = null;
  for (const p of CIEL.pts) {
    const d = (X(p) - x) ** 2 + (Y(p) - y) ** 2;
    if (d < min) { min = d; choix = p; }
  }
  return choix;
}
function amas([x, y]) {
  const g = CIEL.cadre;
  if (!g || y < g.haut || y > g.bas || CIEL.vue.z > 1.1) return null;
  const {X, Y} = projection(), z = CIEL.vue.z;
  return CIEL.themes.find(t => {
    const dx = x - X(t), dy = y - Y(t);
    return (dx / (t.rx * z + 7)) ** 2 + (dy / (t.ry * z + 7)) ** 2 <= 1 ||
      (Math.abs(dx) <= Math.min(t.pas * .36, 90) * z && dy >= t.ry * z && dy < t.ry * z + 47);
  });
}
function choisirSujet(t) {
  const select = $('rTheme');
  if (![...select.options].some(o => o.value === t.nom)) select.add(new Option(nomTheme(t.nom), t.nom));
  select.value = t.nom;
  viser(t);
  chercher();
}
function zoomer(k, ancre) {
  const g = CIEL.cadre;
  if (!g || !CIEL.pts.length || !Number.isFinite(k)) return false;
  const [a, b] = ancre || [g.l / 2, g.centreY], v = CIEL.vue;
  const z = Math.max(.86, Math.min(9, v.z * k));
  if (z === v.z) return false;
  CIEL.but = null;
  v.x += (a - g.l / 2) * (1 / v.z - 1 / z);
  v.y += (b - g.centreY) * (1 / v.z - 1 / z);
  v.z = z;
  CIEL.invalide = true;
  arreterSurvol();
  peindre();
  return true;
}
function deplacer(dx, dy) {
  CIEL.but = null;
  CIEL.vue.x -= dx / CIEL.vue.z;
  CIEL.vue.y -= dy / CIEL.vue.z;
  CIEL.invalide = true;
  arreterSurvol();
  peindre();
}

{
  const doigts = new Map();
  let glisse = false;
  toile.addEventListener('wheel', e => {
    if (e.deltaY && zoomer(e.deltaY < 0 ? 1.18 : 1 / 1.18, position(e))) e.preventDefault();
  }, {passive: false});
  toile.onpointerdown = e => {
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    if (!doigts.size) glisse = false;
    doigts.set(e.pointerId, position(e));
    if (doigts.size > 1) glisse = true;
    toile.setPointerCapture(e.pointerId);
    arreterSurvol();
  };
  toile.onpointermove = e => {
    const p = position(e), a = doigts.get(e.pointerId);
    if (a) {
      if (!glisse && Math.hypot(p[0] - a[0], p[1] - a[1]) < 5) return;
      glisse = true;
      toile.classList.add('prise');
      if (doigts.size === 2) {
        const b = [...doigts].find(([id]) => id !== e.pointerId)[1];
        const distance = Math.hypot(a[0] - b[0], a[1] - b[1]);
        if (distance > 0) zoomer(Math.hypot(p[0] - b[0], p[1] - b[1]) / distance, [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]);
        deplacer((p[0] - a[0]) / 2, (p[1] - a[1]) / 2);
      } else if (doigts.size === 1) deplacer(p[0] - a[0], p[1] - a[1]);
      doigts.set(e.pointerId, p);
      return;
    }
    if (doigts.size || !CIEL.cadre) return;
    const q = proche(p, CIEL.vue.z <= 1.1 ? 5 : 10);
    const b = $('bulle'), g = CIEL.cadre;
    toile.classList.toggle('vise', !!(q || amas(p)));
    b.classList.toggle('cache', !q);
    surligner(q?.source || null);
    if (q) {
      b.textContent = `${q.sujet} · ${libelleStatut(q.statut)}`;
      b.style.left = `${Math.max(8, Math.min(p[0] + 14, g.l - b.offsetWidth - 8))}px`;
      b.style.top = `${Math.max(g.haut, Math.min(p[1] + 14, g.bas - b.offsetHeight))}px`;
    }
  };
  function terminer(e) {
    if (!doigts.delete(e.pointerId)) return;
    if (!doigts.size) toile.classList.remove('prise');
    if (e.type !== 'pointerup' || doigts.size || glisse) return;
    const p = position(e);
    const q = proche(p, CIEL.vue.z <= 1.1 ? 4 : e.pointerType === 'touch' ? 13 : 9);
    if (q) ouvrirEtoile(q);
    else {
      const t = amas(p);
      if (t) choisirSujet(t);
    }
  }
  toile.onpointerup = toile.onpointercancel = toile.onlostpointercapture = terminer;
  toile.onpointerleave = arreterSurvol;
}

let numFait = 0;
async function ouvrirEtoile(p) {
  const n = ++numFait;
  CIEL.choisie = p;
  arreterSurvol();
  $('etoileTitre').textContent = nomTheme(p.t.nom);
  $('etoileContenu').textContent = 'Chargement du fait…';
  $('etoile').hidden = false;
  $('etoileFermer').focus({preventScroll: true});
  if (matchMedia('(max-width:959px)').matches) $('etoile').scrollIntoView({block: 'nearest'});
  peindre();
  try {
    const r = await lireJSON('/fait?' + new URLSearchParams({id: p.id}));
    if (n !== numFait) return;
    if (r.faits.length) $('etoileContenu').innerHTML = r.faits.map(carteFait).join('');
    else $('etoileContenu').textContent = 'Ce fait n’est plus disponible.';
  } catch {
    if (n === numFait) $('etoileContenu').textContent = 'Ce fait ne se charge pas. Réessaie.';
  }
  if (n === numFait && matchMedia('(max-width:959px)').matches) $('etoile').scrollIntoView({block: 'nearest'});
}
function fermerEtoile(rendreFocus = true) {
  if ($('etoile').hidden) return;
  ++numFait;
  $('etoile').hidden = true;
  $('etoileContenu').textContent = '';
  CIEL.choisie = null;
  if (rendreFocus) toile.focus();
  peindre();
}
function montrerFiltres(ouverts) {
  $('rFiltres').hidden = !ouverts;
  $('rFiltresBouton').setAttribute('aria-expanded', String(ouverts));
}
$('rFiltresBouton').onclick = () => montrerFiltres($('rFiltres').hidden);
$('formR').onsubmit = e => { e.preventDefault(); chercher(); };
$('rStatut').onchange = $('rTheme').onchange = chercher;
$('rQ').oninput = () => {
  const {q, theme, statut} = CIEL.recherche;
  $('cEffacer').hidden = !(q || theme || statut || $('rQ').value.trim());
};
$('cEffacer').onclick = () => {
  $('rQ').value = $('rTheme').value = $('rStatut').value = '';
  montrerFiltres(false);
  $('rQ').focus({preventScroll: true});
  CIEL.recherche = {q: '', statut: '', theme: '', total: null};
  CIEL.partiels = new Set();
  CIEL.message = '';
  allumer(null, '');
  toutVoir();
  chercher();
};
$('cPlus').onclick = () => zoomer(1.5);
$('cMoins').onclick = () => zoomer(1 / 1.5);
$('cTout').onclick = () => toutVoir();
$('etoileFermer').onclick = () => fermerEtoile();

toile.addEventListener('keydown', e => {
  const fleches = {ArrowLeft: [36, 0], ArrowRight: [-36, 0], ArrowUp: [0, 36], ArrowDown: [0, -36]};
  if (e.altKey || e.ctrlKey || e.metaKey) return;
  if (Object.hasOwn(fleches, e.key)) deplacer(...fleches[e.key]);
  else if (e.key === '+' || e.key === '=') zoomer(1.5);
  else if (e.key === '-') zoomer(1 / 1.5);
  else if (e.key === 'Home') toutVoir();
  else return;
  e.preventDefault();
});
document.addEventListener('keydown', e => {
  if (e.key !== 'Escape' || !toile.clientWidth) return;
  if (!$('etoile').hidden) fermerEtoile();
  else if (!$('rFiltres').hidden) {
    montrerFiltres(false);
    $('rFiltresBouton').focus();
  } else return;
  e.preventDefault();
});

legende();
