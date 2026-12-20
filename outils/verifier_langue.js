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
// Preuve surlignée : l'adresse ouvre la page sur la phrase citée ; jamais de caractère de mise en forme, ni de commande ajoutée à l'adresse
const sur = (u, c) => vm.runInContext(`surPhrase(${JSON.stringify(u)}, ${JSON.stringify(c)})`, ctx);
assert.strictEqual(sur('https://a.org/x', 'Wait 24 h-long, please'), 'https://a.org/x#:~:text=Wait%2024%20h%2Dlong%2C%20please');
assert.strictEqual(sur('https://a.org/x#y', 'a b c d e f g h i j k l m'), 'https://a.org/x#y:~:text=a%20b%20c%20d%20e,i%20j%20k%20l%20m');
assert.strictEqual(sur('https://a.org/x', 'Run `npm install now` first'), 'https://a.org/x#:~:text=npm%20install%20now');
for (const c of ['', null, 'deux mots']) assert.strictEqual(sur('https://a.org/x', c), 'https://a.org/x');
// Petite fenêtre vidéo : seulement les lecteurs de YouTube et de TikTok, avec un identifiant contrôlé
const pg = scripts.find(x => x[1].includes('function adresseLecteur'))[1];
vm.runInContext(pg.slice(pg.indexOf('function adresseLecteur'), pg.indexOf('let avantLecteur')), ctx);
const lecteur = u => vm.runInContext(`adresseLecteur(${JSON.stringify(u)})`, ctx), yt = 'https://www.youtube-nocookie.com/embed/abcdefghijk?autoplay=1&start=';
assert.strictEqual(lecteur('https://www.youtube.com/watch?v=abcdefghijk&t=62s'), yt + 62);
assert.strictEqual(lecteur('https://www.youtube.com/shorts/abcdefghijk'), yt + 0);
assert.strictEqual(lecteur('https://youtu.be/abcdefghijk'), yt + 0);
assert.strictEqual(lecteur('https://www.tiktok.com/@a.b/video/7300000000000000000?x=1'), 'https://www.tiktok.com/player/v1/7300000000000000000?autoplay=1');
for (const u of ['', 'x', 'https://vm.tiktok.com/abc', 'https://www.tiktok.com/@a/photo/7300000000000000000', 'https://youtube.com.mal.fr/watch?v=abcdefghijk', 'https://www.youtube.com/watch?v=abc"onload', 'https://docs.test.fr/x']) assert.strictEqual(lecteur(u), '', u);
if (erreurs.length) { console.error(erreurs.join('\n')); process.exit(1); }
console.log(`ok : ${Object.keys(TEXTES.fr).length} clés en fr et en, ${scripts.length} scripts sans erreur de syntaxe, preuves en phrase simple contrôlées`);
