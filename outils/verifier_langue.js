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
if (erreurs.length) { console.error(erreurs.join('\n')); process.exit(1); }
console.log(`ok : ${Object.keys(TEXTES.fr).length} clés en fr et en, ${scripts.length} scripts sans erreur de syntaxe`);
