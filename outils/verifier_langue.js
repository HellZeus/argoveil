// Contrôle de la langue de l'interface (0.9.2) : node outils/verifier_langue.js
// - TEXTES.fr et TEXTES.en ont les mêmes clés et les mêmes {variables} ;
// - chaque data-t / data-t-placeholder / data-t-title / data-t-aria-label et chaque t('cle') de la page et des scripts existe ;
// - syntaxe JS de chaque script de page.html et des scripts chargés.
const fs = require('fs'), path = require('path'), vm = require('vm'), assert = require('assert');
const APP = path.join(__dirname, '..', 'app');
const page = fs.readFileSync(path.join(APP, 'page.html'), 'utf8');
const fichiers = ['savoir.js', 'skills.js', 'demander.js'];
const scripts = fichiers.map(f => [f, fs.readFileSync(path.join(APP, f), 'utf8')]);
const inline = [...page.matchAll(/<script(?: id="(\w+)")?>([\s\S]*?)<\/script[^>]*>/gi)];
inline.forEach(([, id], i) => scripts.push([`page.html script ${id || i}`, inline[i][2]]));
for (const [nom, code] of scripts) new vm.Script(code, {filename: nom});  // lève une erreur de syntaxe

const bloc = inline.find(m => m[1] === 'textes');
assert(bloc, 'bloc <script id="textes"> absent');
const ctx = {}; vm.runInNewContext(bloc[2] + ';this.TEXTES = TEXTES; this.t = t;', ctx);
const {TEXTES} = ctx, erreurs = [];
const vars = s => [...s.matchAll(/\{(\w+)\}/g)].map(m => m[1]).sort().join();
for (const [a, b] of [['fr', 'en'], ['en', 'fr']])
  for (const k of Object.keys(TEXTES[a])) if (!(k in TEXTES[b])) erreurs.push(`clé ${k} : dans ${a}, absente de ${b}`);
for (const k of Object.keys(TEXTES.fr)) if (k in TEXTES.en && vars(TEXTES.fr[k]) !== vars(TEXTES.en[k])) erreurs.push(`variables différentes : ${k}`);
const existe = k => k in TEXTES.fr && k in TEXTES.en;
for (const m of page.matchAll(/data-t(?:-[a-z-]+)?="([^"]+)"/g)) if (!existe(m[1])) erreurs.push(`data-t sans clé : ${m[1]}`);
const tout = page + scripts.map(s => s[1]).join('\n');
for (const m of tout.matchAll(/\bt\('([^'<]+)'(?:\)|,)/g)) if (m[1] !== 'cle' && !existe(m[1])) erreurs.push(`t() sans clé : ${m[1]}`);
for (const m of tout.matchAll(/\bt\('([^']+\.)' \+/g)) if (!Object.keys(TEXTES.fr).some(k => k.startsWith(m[1]))) erreurs.push(`famille sans clé : ${m[1]}`);
for (const i of [1, 2, 3, 4, 5]) for (const s of ['titre', 'html']) if (!existe(`tuto.${i}.${s}`)) erreurs.push(`tuto.${i}.${s}`);
// t() remplace les variables et retombe sur le français
ctx.LANGUE = 'en';
assert.strictEqual(vm.runInContext("LANGUE = 'en'; t('tuto.etape', {n: 2, total: 9})", ctx), 'Step 2 of 9');
assert.strictEqual(vm.runInContext("LANGUE = 'fr'; t('tuto.etape', {n: 2, total: 9})", ctx), 'Étape 2 sur 9');
// Preuves en phrase simple (savoir.js, preuveFait) : « Confirmé par » seulement pour une confirmation lue en entier, jamais pour un conflit
const sav = scripts.find(x => x[0] === 'savoir.js')[1];
ctx.URL = URL;
vm.runInContext(sav.match(/^const esc = .*$/m)[0] + sav.slice(sav.indexOf('const nomSource'), sav.indexOf('const statutDe')), ctx);
const preuve = (f, statut, langue = 'fr') => vm.runInContext(`LANGUE = ${JSON.stringify(langue)}; preuveFait(${JSON.stringify(f)}, ${JSON.stringify(statut)})`, ctx);
const deux = '[reconnue] https://www.example.org/a : Qwen : ok. Citation : « Attendre 24 h. » ; [officielle] https://docs.test.fr/x : Citation de la page : « Phrase 2. »';
let h = preuve({note: deux}, 'verifie');
assert(h.includes('Confirmé par example.org : « Attendre 24 h. »') && h.includes('Confirmé par docs.test.fr : « Phrase 2. »'), 'deux sources reconnues');
assert(h.includes('Détail du contrôle') && h.includes(deux), 'la note entière reste dans le détail');
assert(preuve({note: deux}, 'verifie', 'en').includes('Confirmed by example.org: “Attendre 24 h.”'), 'en anglais');
h = preuve({note: 'Une seule source, pas officielle : [autre] https://blog.fr/z : Citation : « X »'}, 'probable');
assert(h.includes('Appuyé par blog.fr : « X »') && !h.includes('Confirmé par'), 'probable, une seule source');
const conflit = 'En conflit. Confirme [reconnue] https://a.org/x : Citation : « A » ; contredit [officielle] https://b.org/y : Citation : « B »';
for (const [note, statut] of [[conflit, 'conflit'], [conflit, 'verifie'], [deux, 'conflit'], [deux, 'faux'], [deux, 'non_verifie'], [deux, 'en_attente'], [deux, 'document_prive'], [deux, 'montre']]) {
  h = preuve({note}, statut);
  assert(!h.includes('Confirmé par') && h.includes(TEXTES.fr['savoir.raison.' + statut]) && h.includes('Détail du contrôle'), `pas de « Confirmé par » : ${statut}`);
}
assert(preuve({note: conflit}, 'conflit').includes('contredit [officielle] https://b.org/y'), 'conflit : rien de perdu');
h = preuve({note: ''}, 'non_verifie');
assert(h.includes(TEXTES.fr['savoir.raison.non_verifie']) && !h.includes('<details'), 'note vide : la phrase seule');
h = preuve({}, 'verifie');
assert(h.includes(TEXTES.fr['savoir.raison.verifie']) && !h.includes('<details'), 'note absente');
for (const note of ['Montré en vidéo : à essayer.', 'n’importe quoi', '[reconnue] https://a.org/x : Citation : « coupée', deux + ' ; reste inconnu', '[reconnue] pas-une-adresse : Citation : « A »']) {
  h = preuve({note}, 'verifie');
  assert(!h.includes('Confirmé par') && h.includes(TEXTES.fr['savoir.raison.verifie']) && h.includes('Détail du contrôle'), `note inconnue : ${note}`);
}
h = preuve({note: '[reconnue] https://a.org/x : Citation : « <img src=x onerror=alert(1)> »'}, 'verifie');
assert(!h.includes('<img') && h.includes('&lt;img'), 'HTML de la note échappé');
h = preuve({note: '<script>x</script>'}, 'verifie');
assert(!h.includes('<script>') && h.includes('&lt;script&gt;'), 'HTML d’une note inconnue échappé');
if (erreurs.length) { console.error(erreurs.join('\n')); process.exit(1); }
console.log(`ok : ${Object.keys(TEXTES.fr).length} clés en fr et en, ${scripts.length} scripts sans erreur de syntaxe, preuves en phrase simple contrôlées`);
