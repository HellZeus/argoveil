# Fonctionnement technique (prototype)

**Quoi** : un logiciel qui regarde des vidéos de tutoriels pendant que l'ordinateur ne sert pas. Il en tire des faits, les vérifie sur le web avec une IA locale (Qwen), et les range dans une base. Une fenêtre montre tout en direct.

**Pourquoi** : pour le donner à d'autres personnes, qui font grandir leur base ou la base commune.

## Lancer
- Double-clic sur `LANCER.vbs`. Les données vont dans `donnees\`, à côté du logiciel.
- Autre dossier de données : `pythonw app\serveur.py <dossier>`.
- Fenêtre : http://127.0.0.1:8771. Au premier lancement, le tuto s'affiche, puis les choix.

## Ce qu'il faut (prototype)
- Windows, carte NVIDIA, Python 3.11 ou plus dans le PATH.
- Le moteur vidéo, installé depuis la fenêtre (voir « Installation du moteur vidéo »). Un YT2MD installé à la main marche aussi : indiquer son dossier `code` dans Réglages.

## Organisation
- `app\` : fenêtre (`serveur.py`, `page.html`), travailleur (pause, reprise, ordre des étapes), détection des jeux (`garde.py`).
- `app\chercher.py` : onglet « Savoir », recherche par les mots (SQLite FTS5, sans IA, marche pendant une pause). Mesuré sur 29 questions et 3 981 faits : bonne réponse en premier 16 fois, dans les 5 premières 22 fois, 0,13 s au plus.
- `app\connexion.py` : connecteur MCP en lecture seule. L'IA de la personne le lance elle-même et cherche dans les faits « vérifié » (même recherche que l'onglet « Savoir »). Rien à ouvrir sur le réseau, aucune clé. Il note la date, l'IA et la question dans `donnees\ia_lectures.jsonl`, qui reste sur l'ordinateur ; l'effacer remet le voyant à zéro. Branchement : page « Mon IA ». Débranchement : retirer « argoveil » des connecteurs de l'IA.
- `moteur\` : analyse vidéo (copie adaptée du lot YT2MD). Elle reprend image par image après une pause.
- `cycle\` : tri, vérification et pages web par Qwen. Chaque étape reprend au fait près.
- `REGLAGES_FORMAT.md` : le contrat entre les trois.

## Pause et reprise
- Pause en moins de 5 s si un jeu, un plein écran, un programme choisi, la carte graphique prise ou les heures l'exigent.
- L'étape est arrêtée net (arbre entier), puis relancée : elle reprend où elle en était.
- La reprise se fait toute seule après le délai choisi, ou sur le bouton « Reprendre ».

## Banc d'essai : épreuve réelle (14/12/2026)
- **Quoi** : après l'épreuve synthétique (premier filtre rapide), le banc fait une épreuve réelle : il télécharge 3 vidéos YouTube publiques (yt-dlp, image seule, 720 lignes au plus), en extrait 15 groupes d'images, lit 8 pages web en direct, puis mesure pour chaque modèle la lecture du texte à l'écran, l'accord de vérification et le rappel du tri. La précision devient la moyenne de ces trois parties.
- **Pourquoi** : l'épreuve synthétique était trop facile (tous les Qwen 9B et 4B à 100 %) et choisissait le 4B IQ3, qui échoue sur de vraies vidéos.
- **Droits** : le corrigé `app\epreuve\reelle.json` ne contient que des identifiants de vidéos, des instants, des adresses de pages et des mots courts attendus. Aucune image, vidéo ni page n'est livrée : tout est téléchargé chez l'utilisateur puis effacé (environ 60 Mo en pointe). Vidéo ou page disparue : cette partie est sautée et notée dans `resultats.json` (`reelle.notes`).
- **Durée** : environ 40 s de préparation, puis 1,5 à 4 min de plus par modèle (RTX 2080 Ti).
- **Annuler** : `app\banc.avant_epreuve_reelle_20261214.py`, `BANC_FORMAT.avant_epreuve_reelle_20261214.md` et `README.avant_epreuve_reelle_20261214.md` sont les copies d'avant. Les remettre à la place des fichiers actuels et supprimer `app\epreuve\reelle.json`. Sans `reelle.json`, le banc ne fait que l'épreuve synthétique.

## Recherche par les mots et par le sens (16/12/2026)
- **Quoi** : l'onglet « Savoir » et le connecteur additionnent deux classements, les mots et le sens (`cycle\sens.py`, `proches()`). Un fait trouvé seulement par le sens est signalé dans la fenêtre.
- **Pourquoi** : retrouver la réponse même quand la question emploie d'autres mots.
- **Mesuré** sur 62 questions et 4 186 faits : bonne réponse dans les 5 premières 49 fois au lieu de 45, en premier 32 fois au lieu de 30. Pour les questions écrites à partir d'un fait précis, aucun gain. Environ 2 s par question, 0,2 s si elle vient d'être posée.
- **Comment** : le modèle se lance au processeur pour la question, puis se ferme. Les empreintes des faits viennent de `base\sens.sqlite`, rempli pendant la vérification (carte de 10 Go ou plus). Sans modèle ou sans empreintes : recherche par les mots, comme avant.
- **Annuler** : supprimer le modèle dans `models\native-vision\models\qwen3-embedding-0.6b`, la recherche revient aux mots. Pour le code : remettre `app\chercher.py`, `connexion.py`, `serveur.py`, `page.html`, `cycle\sens.py` et `cycle_local.py` d'avant.

## Classement des résultats (17/12/2026)
- **Quoi** : un deuxième petit modèle (bge-reranker v2 m3, 0,6 Go, Apache-2.0) relit les 20 premiers résultats et met les plus utiles en haut, dans « Savoir » et pour l'IA reliée (`cycle\sens.py`, `classer()`).
- **Mesuré** sur 62 questions : bonne réponse en premier 43 fois au lieu de 32, dans les 5 premières 55 fois au lieu de 49. Environ 6 s par question au processeur, 14 s au plus.
- **Comment** : la page affiche tout de suite l'ordre habituel, puis redemande avec `classer=1`. Rien ne bouge si la personne a déjà commencé à lire. Les 64 derniers classements sont gardés en mémoire. Sans le modèle : l'ordre habituel.
- **Annuler** : supprimer `models\native-vision\models\bge-reranker-v2-m3`.

## Date de vérification (16/12/2026)
- **Quoi** : chaque fait montre le jour de son dernier contrôle dans « Savoir », et le connecteur le donne à l'IA avec la source.
- **Pourquoi** : une version, un prix ou une limite peut changer ; on voit si l'information est ancienne.
- **Comment** : `date` est le jour où le fait est entré dans la base, juste après son contrôle. Si la recherche poussée conclut plus tard, `verifie_le` le remplace à l'affichage.
- **Annuler** : remettre `app\chercher.py`, `connexion.py`, `page.html`, `cycle\qwen_verif.py` et `cycle_local.py` d'avant.

## Revérification des vieux faits (16/12/2026)
- **Quoi** : un fait « Vérifié » contrôlé il y a plus de 90 jours est revu, les plus anciens d'abord, 10 par passage. C'est la dernière étape : seulement quand il n'y a rien d'autre à faire.
- **Comment** : 1. la phrase citée est toujours dans la page de preuve : reconfirmé sans jugement de l'IA ; 2. sinon Qwen relit la page de preuve, puis cherche sur le web ; 3. toujours rien : nouvel essai 7 jours plus tard, et au deuxième échec le fait perd « Vérifié ».
- **Rien n'est effacé** : l'ancien statut, sa preuve et sa date restent dans le champ `avant`. « Savoir » montre « n'est plus confirmé » et un filtre « Plus confirmé ». Une panne de la recherche web ne compte pas comme un échec.
- **Limite** : la phrase encore présente prouve que la page n'a pas changé, pas que la page est à jour.
- **Faits datés (0.7.7)** : un fait qui contient un numéro de version (1.2.3) ou une année est revu après `DATE_JOURS` = 30 jours (expression `DATE`), car il périme plus vite.
- **Réglage** : `REVOIR_JOURS`, `REESSAI_JOURS` et `DATE_JOURS` dans `cycle\qwen_verif.py`. À la main : `python -I cycle\cycle_local.py revoir`.
- **Annuler** : remettre `app\chercher.py`, `page.html`, `travailleur.py`, `cycle\qwen_verif.py` et `cycle_local.py` d'avant.

## Anciennes versions d'un fait (16/12/2026)
- **Quoi** : quand une valeur change (prix, version, limite), le fait actuel prend la place de l'ancien. L'ancien est gardé avec ses dates et sa preuve ; « Savoir » le montre sous le fait actuel, et le connecteur le donne comme « Ancienne version ».
- **Deux départs** : 1. la revérification trouve que la page officielle dit autre chose : Qwen réécrit le fait, et la réécriture est vérifiée comme un nouveau fait ; 2. un nouveau fait vérifié est très proche d'un fait vérifié (modèle de sens, 0,8) entré un autre jour, avec un autre chiffre ou une autre commande : l'ancien est comparé au passage « revoir » suivant.
- **Garde-fous** : l'ancienne phrase n'est plus dans sa page, une page officielle contredit l'ancien (ou donne un autre chiffre, vérifié), et deux lectures sur deux disent « remplace ». Au moindre doute, les deux faits restent. Une simple comparaison ne compte jamais comme un échec.
- **Champs** : `remplace_par` et `avant` dans l'ancien ; `compare` dans le nouveau, retiré après la comparaison.
- **Essai avec le vrai Qwen (16/12/2026)** : 14 faits dont la valeur a été faussée exprès : 9 remplacés, 4 laissés pour un nouvel essai, 1 reconfirmé à tort (« 179 % » confirmé par « 179 $ », corrigé ensuite). 14 faits justes privés de leur citation : 10 reconfirmés, 4 laissés pour un nouvel essai, 0 remplacé. 63 vraies paires proches : 0 remplacement à tort.
- **Corrigé grâce à l'essai** : `qwen_doc.py` prenait les données cachées (`<template>`) pour du texte (672 000 caractères au lieu de 157 000 sur une page) ; les empreintes d'une page sont gardées pour les faits suivants ; un pourcentage doit être un pourcentage dans la page.
- **Vitesse et lecture entière (0.9.40)** : `chercher_preuves` s'arrête avant une page « autre » si une confirmation existe déjà (sauf base commune, `contre_out`) ; `passage_sens` lit tous les morceaux (1200 signes, pas de 800) sur la carte graphique, 24 triés par les mots au processeur, puis garde les 8 plus proches (`GARDES_SENS`, 4 au processeur), voisins recollés ; `empreintes_page` garde 64 pages, un seul calcul par page ; `sens._paquet` coupe en deux un texte refusé (plus de 1024 jetons) ; `--cache-ram 0` ; `qwen_doc.PAGE_MAX` = 10 Mo, dépassement noté dans `doc_rejets.log` (le chef et `lue_sans_session` restent à 3 Mo).
- **Limite** : la date de remplacement est le jour où Argoveil l'a vu, pas le jour du vrai changement. Sans le modèle de sens, seul le départ 1 marche.
- **Annuler** : remettre `app\chercher.py`, `connexion.py`, `page.html`, `cycle\qwen_verif.py` et `cycle_local.py` d'avant.

## Améliorations du cycle (16/12/2026)
- **Quoi** :
  - second avis avant de garder un « faux » ou un « conflit », et sources officielles comptées seulement pour leur propre outil ;
  - images lues 2 par 2 sur la même grille de temps, puis un second lecteur (celui de Windows) ajoute le texte manqué, marqué `[lecteur 2]` et traité avec prudence ;
  - étape « recherche poussée » pour les faits restés sans preuve, étape « questions » (`cycle\questions.py`, réponses dans `base\questions\`) ;
  - projets GitHub d'une vidéo confirmés (`cycle\liens.py`) et lus comme du texte (`cycle\lire_skill.py`) ;
  - recherche par le sens (`cycle\sens.py`), avec un modèle facultatif de 0,6 Go et une carte de 10 Go ou plus.
- **Pourquoi** : moins de texte perdu à l'écran, moins de doublons et de fausses alertes, et une réponse cherchée pour une question précise.
- **Pas encore essayé** : tri, vérification et questions avec la vraie IA sur la carte graphique dans cette version.
- **Annuler** : remettre la copie d'avant (dossiers `app`, `cycle`, `moteur`, `outils`, `docs` et notices), puis supprimer `cycle\sens.py`, `questions.py`, `liens.py`, `lire_skill.py`, `moteur\second_lecteur.py` et `moteur\lecteur_windows.ps1`.

## Moteur d'analyse Astra (version 0.9.1)
- Réglage `analyse` (`qwen` par défaut, ou `astra`), choisi au premier lancement (étape « Comment veux-tu utiliser Argoveil ? ») et dans Réglages ; le serveur refuse toute autre valeur.
- Étape « Comment veux-tu utiliser Argoveil ? » (`page.html`, `montrerUsage`/`choisirUsage`, après « Ton PC » qui ne fait plus que mesurer) : aucun réglage nouveau. Case « Analyser mes vidéos » → `profil` `complet`/`potato` (grisée avec `pc.raison` si `pc.capable` est faux, de même que le moteur) ; case « Aider la base commune » → `commune_choix` `commune`, sinon `chez_moi` (jamais cochée d'office) ; `analyse` ; `reprise` (`auto`/`demander`, désormais contrôlé par le serveur). Un seul POST `/reglages`. Les sujets (`buts`) restent à la dernière étape (« Tes sujets »).
- `moteur/astra.py` : trouve `codex.exe` à chaque appel (`(Get-AppxPackage -Name 'OpenAI.Codex').InstallLocation` + `\app\resources\codex.exe`, sinon `codex` du PATH), met la vidéo déjà téléchargée par le lot (`base_lot.get_short`) seule dans un dossier vide (`video.mp4`), lance `codex exec … -m gpt-6.3-astra -s read-only --ephemeral --ignore-user-config -C <dossier> -o reponse.md --json -` avec la consigne sur l'entrée, et lit le JSON `{"faits", "notions"}` au format du tri. Le dossier est effacé après.
- `moteur/lot.py` : avec `analyse = astra`, la vidéo est téléchargée et transcrite sur le PC comme d'habitude, puis Astra remplace la lecture des images : `analyses\<id>.json` (`"moteur": "astra"`, faits et notions, chaque fait marqué `astra` = `dit`, `montre` ou `les_deux`) et `<id>.md` avec **seulement la transcription et la description** (source indépendante d'Astra, lue par `qwen_verif.dans_la_video`). Au premier échec (`astra.Erreur` : Codex absent, pas connecté, sans quota, réponse illisible), le message va dans `bilan_lot.json` (`astra`), puis dans le journal par `travailleur.py`, et le reste du lot passe par Qwen.
- `cycle/qwen_tri.py` (`releves_astra`, `sans_qwen`) : une analyse d'Astra donne ses faits et notions tels quels ; un paquet tout Astra est trié sans démarrer Qwen (`cycle_local.py tri`).
- `cycle/qwen_verif.py` : un fait `astra = montre` ne passe jamais par « dans la vidéo » (la transcription ne peut pas le confirmer) ni par le raccourci « Montré en vidéo » : il part à la recherche web, avec `source.astra` et son minutage (rien de cela ne part vers la base commune).
- `commande()` (0.9.13) : réflexion basse, `--output-schema` (forme imposée), ni commandes (`shell_tool`, `unified_exec`) ni recherche web. Même vidéo de 5 min 30 : 25 faits et 150 000 jetons lus, contre 26 et 352 000 en moyenne avec les commandes permises (un seul essai de chaque).
- Un vrai essai (consomme le quota, dossier temporaire, aucune donnée d'Argoveil) : `python -X utf8 moteur\astra.py essai CHEMIN\video.mp4 ["but"]`.
- `analyse = astra_seul` (0.9.12, « ChatGPT seul » à l'écran) : les vidéos attendent le quota au lieu de passer par Qwen (`lot.py`, `bilan_lot.json` → `astra_attente`), et `qwen_tri.demarrer()` rend l'adresse « astra » : `qwen_tri.brut()` passe alors par `cycle/astra_texte.py`. Modèles, toujours en réflexion basse pour l'écrit : `petites()` → Luna, `juges()` → Sol, le reste → Astra ; une preuve jugée « absente » par Luna n'est pas relue ; un modèle que le compte n'a pas est remplacé par le suivant. Les demandes des fils en parallèle partent par paquets de 10. Part du quota gardée : 20 % (vidéos, demandes de la personne), 50 % (travail de fond). Sous cette part, `donnees/astra_attente.json` dit au travailleur d'attendre.
- Mesures du 18/12/2026 (50 preuves, 20 vraies et 30 fausses, faites à partir de faits déjà validés par Qwen) : vraies retrouvées / fausses acceptées : Astra 17/0, Sol 17/0 (puis 17/1 au second essai, avec le filtre de Luna), Luna 15/3, Qwen 9B 18/7, Qwen 4B 17/5, Qwen 2B 10/1.
- Annuler : remettre `"analyse": "qwen"` dans Réglages ; supprimer `moteur/astra.py` et les lignes marquées Astra de `lot.py`, `qwen_tri.py`, `travailleur.py`, `serveur.py`, `page.html`.

## Tests
`python -I app\garde.py test`, `python -I app\travailleur.py test`, `python -I app\serveur.py test`, `python -I app\chercher.py test`, `python -I app\connexion.py test`, `python -I cycle\cycle_local.py test`, `python -I app\banc.py test`, `python -X utf8 moteur\astra.py test` (codex.exe simulé), `python -I cycle\qwen_tri.py test`, `python -I cycle\qwen_verif.py test`.

## Confidentialité
- Aucune donnée de l'auteur dans le paquet. Fouille avant chaque version : le script de fouille ne doit trouver aucun chemin, adresse ou nom de l’auteur.
- Une IA en ligne branchée à la base reçoit la question et les faits vérifiés trouvés. Le connecteur lit `base/faits.jsonl`. La fenêtre « Mon IA » explique ce partage.
- La recherche web (Keenable, public) reçoit le texte des faits publics à vérifier. Les mots de la veille viennent des réglages.
- Les documents privés, le texte extrait et les informations tirées sont gardés dans `documents_prives/`. Seuls les écrans locaux de « Savoir » lisent ces informations. Les citations sont cherchées dans le texte extrait avant que la fiche soit gardée.
- `python -I cycle/test_documents.py test` vérifie les lecteurs et suit un document jusqu’à sa fiche. Le faux Qwen écoute sur cet ordinateur. Le test bloque les connexions vers toute autre adresse et vérifie aussi le refus d’une redirection.

## Annuler
Seulement la fenêtre Observatoire et le connecteur (16/12/2026) : remettre `app\page.avant_observatoire_20261216.html`, `app\serveur.avant_connexion_20261216.py` et `app\travailleur.avant_connexion_20261216.py` à la place des fichiers actuels, et supprimer `app\connexion.py`.

Tout : Supprimer le dossier `Logiciel_Cycle` (et `Logiciel_Cycle_essai` s'il existe). Rien d'autre n'est modifié sur l'ordinateur.

## Constellation, site et mises à jour (16/12/2026)
- **Ciel du savoir** (refait en 0.5.0, 17/12/2026) : `cycle/ciel.py` est l'étape « Ciel du savoir », juste après la vérification. Elle lance `cycle/ciel_places.py` avec le Python du moteur vidéo (qui a numpy) : liens entre faits proches (ressemblance d'au moins 0,62), sous-sujets (k-moyennes, environ 45 faits chacun), places. Puis l'IA locale nomme les sous-sujets. Résultat dans `base\ciel_places.json`, effaçable : refait tout seul. Environ 1 minute pour 5 200 faits, moins d'une seconde pour un ajout ; tout est recalculé seulement si la base a grandi d'un cinquième ou s'il y a un nouveau sujet. Sans le modèle de sens, les mots communs servent à comparer. Sans cette étape, les étoiles sont posées en spirale (`chercher.ciel`). `app/savoir.js` dessine. Panne du calcul : nouvel essai le lendemain (`base\ciel_panne.txt`). Annuler : remettre la version 0.4.5 et effacer `ciel_places.json`.
- **Catégories du ciel** (0.6.0, 17/12/2026) : `cycle/categories.py` contient la liste fixe des 15 catégories. Au début de l'étape « Ciel du savoir », l'IA locale range chaque fait, par paquets de 20, d'après ce qu'il dit. Résultat dans `base\categories.json` ; `faits.jsonl` et les buts de la personne ne changent pas. Une catégorie a au plus 24 sous-sujets. Un ancien `ciel_places.json` rangé par buts est ignoré, puis refait. Annuler : remettre la 0.5.0 et effacer `categories.json` et `ciel_places.json`.
- **Site en lecture seule** : `site/web.py` reprend la page « Savoir » et `savoir.js` du logiciel, derrière un code par personne. Voir `site/README.md`.
- **Mises à jour** : `app/maj.py` demande une fois par jour à GitHub la dernière version publiée (`app/version.json` donne la version et le dépôt). Le fichier téléchargé est comparé à l'empreinte donnée par GitHub, et rien n'est installé sans un clic. Limite : l'empreinte protège d'un fichier abîmé, pas d'un compte GitHub volé ; il faudra une signature à nous avant une large diffusion.
- **Deux versions** : la version de travail est ce dossier. Une version sûre devient une « release » GitHub, avec son numéro et l'installateur `.exe`. Tant que « depot » est vide dans `version.json`, aucune demande ne part.
- **Images de la présentation** : faites avec une base d'exemple inventée. La fouille ne lit pas les images : les regarder une par une avant chaque envoi.
- **Annuler** : retirer `site/`, `app/savoir.js`, `app/maj.py`, `app/version.json` et remettre `page.html`, `serveur.py`, `chercher.py`, `travailleur.py` d'avant.

## Idées à essayer (`cycle/idees.py`)
- Une fois par jour et par sujet, s'il y a au moins 12 faits neufs : l'IA en propose 6 au plus, puis un second regard les juge une par une (`JUGE` : concrète, du même domaine, pas banale, avec un effet) ; 3 au plus sont gardées, souvent moins. Une idée qui contient un chiffre absent du fait est refusée. Résultat : `base/idees.jsonl`.
- **Qui choisit** (`lancer`) : ChatGPT (Sol) si `analyse` vaut `astra` ou `astra_seul`, sinon Qwen. En `astra`, sans quota (`quota_fond`) ou sans Codex, Qwen prend le relais. Envoyé : le but, les idées passées et leurs avis, 40 faits au plus.
- **Avis** : `POST /idee_avis` `{fait, avis: 1 | -1 | 0}` écrit `base/idees_avis.json`. « Pas utile » : l'idée n'est plus montrée ; les deux listes sont données à l'IA au choix suivant.

## Suivi des projets GitHub (`cycle/depots.py`)
- Une fois par jour, chaque projet GitHub qui sert de preuve est regardé (25 par heure au plus, sans compte ni IA). Résultat : `base/depots.jsonl`.
- Nouvelle version publiée, projet disparu, ou autre projet à la même adresse : ses faits « Vérifié » repassent en premier dans la revérification. Archivé ou renommé : c'est seulement affiché.
- Limite : un projet qui ne publie pas de version garde la règle des 90 jours.

## Installateur
Voir `installateur/README.md`.

## Défauts corrigés le 16/12/2026 (version 0.2.1)
- Une page qui renvoie vers un autre site compte pour le site où elle arrive (`qwen_doc.arrivee`).
- « 179 % » n'est plus accepté quand la page dit « 179 $ », aussi pour les faits tirés d'une doc.
- Un fait avec un chiffre n'est reconfirmé que si la page donne encore ce chiffre comme actuel (`qwen_verif.encore_actuel`). Si l'IA locale hésite, il repasse par la vérification ordinaire, qui peut se tromper.
- Un lot arrêté après son dernier fait est rangé dès la reprise.
- La question de la personne ne part plus sur internet, seulement des mots-clés. Le filtre bloque la phrase entière, les adresses et les numéros ; un nom propre n'est écarté que par la consigne donnée à l'IA.
- La même notion demandée par deux sujets donne deux fichiers.

## Deuxième lecture du texte de l'écran (16/12/2026)
- **Quoi** : pendant le tri, Qwen relit une deuxième fois le texte de l'écran seul, avec la liste des faits déjà trouvés, et ajoute ce qui manque.
- **Pourquoi** : des commandes et des valeurs exactes étaient manquées à la première lecture.
- **Comment** : `cycle\qwen_tri.py` (`EN_PLUS`, `trier_paquet`). Tout le texte est lu, par morceaux. Un arrêt au milieu refait seulement cette vidéo.
- **Annuler** : remettre `cycle\qwen_tri.py` et `cycle_local.py` d'avant.

## Lanceurs de jeux (16/12/2026)
- Battle.net, Epic Games et Riot ouverts en arrière-plan ne mettent plus en pause ; leurs jeux, si (`LANCEURS` dans `app\garde.py`).

## Sujets en pause ou en priorité (16/12/2026)
- **Quoi** : page « Mes buts », chaque sujet est normal, en priorité ou en pause.
- **Comment** : `en_attente()` et `rang()` dans `cycle\connaissances.py`. En pause : ses faits, pages et recherches attendent. En priorité : il passe d'abord, puis les vidéos, puis les autres sujets. Un fichier qui mêle deux sujets est vérifié en entier.
- **Limite** : les questions de la personne passent toujours, même sur un sujet en pause.

## Actualité quotidienne (16/12/2026)
- **Quoi** : une fois par jour, jusqu'à 6 pages de la semaine par sujet suivi, lues et vérifiées comme les autres. Liste dans `base\VEILLE.md`.
- **Comment** : `cycle\veille.py`, réglage `veille`. Vide au départ : rien n'est cherché. Seuls les mots écrits par la personne sont envoyés au moteur de recherche. Panne d'internet : nouvel essai 30 min plus tard.
- **Annuler** (les deux) : remettre `app\page.html`, `travailleur.py` et `cycle\*.py` d'avant, supprimer `cycle\veille.py`.

## Une seule fenêtre (16/12/2026)
- `montrer_fenetre()` dans `app\serveur.py` ramène la fenêtre ouverte au lieu d'en ouvrir une autre. Limite : reconnaît seulement la fenêtre d'Edge.

## Logo, sujets libres et demandes de l'IA (16/12/2026, version 0.3.0)
- **Logo** : `app\logo.png` (fenêtre, barre des tâches, en-tête) et `installateur\argoveil.ico` (raccourcis), tirés de `docs\images\logo.png`.
- **Mes buts** : plus de sujets proposés, chacun écrit les siens. « J'aide la base commune » est coché au départ (`base` = `les_deux`) ; depuis la 0.8.0, la base commune est ouverte dès que `donnees/chef.json` (l'invitation) existe. Décoché, et vidéos finies : la question est reposée, une fois par mois au plus.
- **Questions** : seule l'IA branchée demande, par l'outil `demander_recherche` de `connexion.py` (3 demandes ouvertes au plus, sujets de la personne seulement). La personne les voit et les arrête dans « Mon IA ».
- **Écriture** : un fichier lu par la fenêtre pendant son remplacement arrêtait l'étape (vu une fois) ; nouvel essai pendant 2 s.
- **YT2MD d'origine** : sans `transcribe_many`, le son est lu fenêtre par fenêtre.
- **Annuler** : remettre `page.html`, `serveur.py`, `connexion.py`, `travailleur.py`, `lot.py` et `cycle\connaissances.py` d'avant.

## Installation du moteur vidéo (16/12/2026, version 0.4.0)
- **Quoi** : `app\moteur_video.py`, lancé par le bouton « Installer le moteur vidéo » (premier lancement ou Accueil). Tout va dans `<disque>:\Argoveil_moteur` : Python, Node, FFmpeg, llama.cpp, bibliothèques, modèles. Rien n'est ajouté à Windows.
- **Contrôles** : chaque programme, bibliothèque et gros modèle est comparé à son empreinte sha256 (`app\moteur_liste.json`, `app\catalogue.json`). À la fin, chaque programme est lancé et la carte graphique est vérifiée.
- **Choix de l'IA** selon la mémoire de la carte : 10 Go et plus = Qwen 9B Q4 et recherche par le sens ; 8 Go = 9B Q3 ; 6 Go = 4B et modèle de son léger ; moins de 6 Go = refus expliqué. Le banc d'essai reste dans Réglages.
- **Coupure** : bouton « Reprendre », rien de complet n'est retéléchargé.
- **Code du moteur** : `moteur\yt2md\` (partie de YT2MD, modifiée), recopié dans le moteur à chaque démarrage. Si la liste change avec une nouvelle version, l'Accueil propose « Mettre à jour ».
- **Limite** : yt-dlp est figé dans la liste. Si YouTube change et que les vidéos ne se téléchargent plus, il faut une nouvelle version d'Argoveil.
- **Annuler** : effacer `Argoveil_moteur` et vider « Dossier du moteur d'analyse » dans Réglages.

## Étapes, coupure et dossier du moteur (16/12/2026, version 0.4.1)
- **Étapes** : l'Accueil montre 1. Analyse, 2. Tri, 3. Vérification, 4. Pages web, 5. Recherche. Le grand chiffre est tout ce qui attend, compté au début de chaque passage (`restes` dans `/etat`) ; « ce passage » est le paquet en cours.
- **Coupure pendant une mise à jour** : `reparation.exe` (copie de l'installateur) et une entrée `RunOnce` de la personne finissent le travail à la prochaine ouverture de Windows. Les deux sont retirées à la fin.
- **Dossier du moteur** : la personne peut écrire un autre dossier. Il doit être vide ou porter la marque d'Argoveil (`etapes.json`), sans accent, de 60 caractères au plus, hors du logiciel et de la base.
- **Annuler** : réinstaller la version d'avant.

## Découpage des pages web (17/12/2026, version 0.4.2)

- **Cause** : les cases d'un tableau étaient collées (« toolsNoTools the subagent… ») et la consigne n'exigeait pas une phrase qui se comprend seule (« 60 seconds »).
- **Correction** (`cycle/qwen_doc.py`) : « | » entre les cases, consigne plus stricte, et `complet` joint le sujet et la phrase de la page à un fait resté trop court.
- **Essai, 4 vraies pages** : 11 faits trop courts avant, 0 après. Les faits déjà dans la base ne changent pas.
- **Annuler** : remettre le `qwen_doc.py` de la 0.4.1.

## Fiches Modrinth (17/12/2026, version 0.4.3)

- **Quoi** : pour un sujet `minecraft-…`, une notion qui porte exactement le nom d'un plugin de serveur (5 000 téléchargements au moins) est lue par l'API publique de Modrinth, sans clé. La première phrase (serveurs, versions, date, licence) vient des données, sans IA ; Qwen lit le reste. Une fiche seule donne « Probable », pas « Vérifié ».
- **Règles** : Modrinth autorise la lecture par son API et interdit d'entraîner une IA avec ses données.
- **Stack Exchange n'est pas branché** : ses règles interdisent la collecte automatique pour un outil d'IA sans accord écrit.
- **Annuler** : retirer `modrinth.com` de `SITES` dans `cycle/qwen_doc.py`.

## Vidéos en premier (17/12/2026, version 0.4.4)

`POST /ajouter` avec `"premier": true` : ces vidéos passent avant les questions, les recherches poussées et le reste de la file (`file\en_premier.txt`). Annuler : supprimer ce fichier.

## Mémoire des serveurs d'IA (17/12/2026, version 0.4.5)

`llama-server` garde par défaut jusqu'à 8 Go d'anciens textes en mémoire vive, par serveur. `Travailleur.env` transmet `LLAMA_ARG_CACHE_RAM=0` à toutes les étapes. Annuler : retirer cette variable.

## Demander (17/12/2026, version 0.7.0)

- **Quoi** : `cycle/conseil.py` traite une question libre, sans lien avec les sujets enregistrés. Étapes : comprendre, chercher (trois recherches, plus des sites officiels si le sujet est à risque), relever des preuves page par page, regrouper en solutions, poser trois questions au plus, choisir, relire chaque phrase avec les preuves, écrire la fiche à partir d'une seule page.
- **Garde-fous faits par le code, pas par l'IA** : chaque preuve doit exister mot pour mot dans la page ; les nombres d'une fiche doivent être dans la page ; sans source officielle, un sujet à risque devient « confiance faible » ; pour le droit et l'argent, le pays est demandé avant de chercher.
- **Limites** : 20 appels à l'IA, 10 pages, trois demandes ouvertes. Une panne est retentée après 10 minutes, quatre fois au plus.
- **Échanges** : la fenêtre (`POST /conseil`) et l'IA branchée (outils `conseiller` et `conseil`) déposent un fichier dans `conseils_a_ajouter/`. Les demandes sont dans `base/conseils.jsonl`. Une question passe avant tout autre travail et interrompt l'étape en cours, qui reprendra.
- **Vie privée** : les recherches écrites à partir de la question, puis des réponses, partent vers Keenable.
- **Tests** : `python -I cycle\test_conseil.py test`.
- **Annuler** : retirer `ETAPE_CONSEILS` de `app/travailleur.py` et l'onglet de `app/page.html`.

## Démarrage avec Windows (17/12/2026, version 0.7.1)

- **Quoi** : la tâche « demarrage » de l'installateur (cochée par défaut) met un raccourci dans le dossier Démarrage de la personne : `serveur.py --discret`. Argoveil tourne alors sans ouvrir sa fenêtre ; s'il tourne déjà, ce lancement s'arrête sans rien faire.
- **Limite** : il démarre à l'ouverture de session, pas avant : l'installation se fait sans droits d'administrateur.
- **Annuler** : décocher la case en réinstallant, ou retirer « Argoveil » des applications de démarrage de Windows. La désinstallation enlève le raccourci.
- **Retiré en 0.9.0** : voir « Fenêtre ouverte » plus bas.

## Prêt pour un ami (17/12/2026, version 0.7.2)

- **Carte graphique** : `machine._gpu` distingue « absente », « sans pilote » (carte NVIDIA vue par Windows, `PCI\VEN_10DE`, sans `nvidia-smi`) et « inconnue ». `moteur_video.controle_gpu` bloque l'installation du moteur si le pilote est sous 528.33 (minimum de NVIDIA pour CUDA 12), la mémoire sous 6 Go ou la capacité de calcul sous 6.1. Si la lecture échoue, il prévient sans bloquer.
- **Panne du moteur** : `moteur/lot.py` sort avec le code 1 après une panne générale ; le travailleur réessaie trois fois puis attend 30 minutes.
- **Disque** : `lot.liberer` efface la vidéo, son son et ses images dès que l'analyse est rangée. Le titre, la description et la transcription restent.
- **Recherche web** : `connaissances.recherche_web` réessaie après un refus 429 ou 5xx, ou un délai dépassé, en suivant `Retry-After` (2 minutes au plus), sinon 10, 20 puis 40 secondes plus un peu de hasard.
- **Annuler** : revenir à la version 0.7.1.

## Robustesse (17/12/2026, version 0.7.3)

- **Moteur abîmé** : `moteur_video.fichiers_manquants` vérifie la présence des programmes et des modèles d'un moteur installé par Argoveil (mis en cache 10 s dans `serveur.manque_moteur`). `/etat` donne `a_reparer` ; le bouton Réparer relance l'installation, qui refait les programmes absents.
- **Téléchargement** : `telechargement._un_fichier` réessaie 5 fois (5, 15, 45, 135, 405 s) après une coupure ou une erreur 5xx, en reprenant le `.part` ; une erreur 4xx ou une empreinte fausse arrête tout de suite.
- **Désinstallation** : chemin du moteur lu en UTF-8 ; un moteur sans marque est proposé à l'effacement seulement s'il a le fichier `etapes.json` d'Argoveil ; les restes (3 au plus) sont montrés.
- **YouTube** : `recherche._yt` passe le Node fourni (`--js-runtimes`) et lève une erreur si yt-dlp échoue ; une panne est notée dans `recherche_panne.txt` et la recherche attend une heure ; une chaîne inconnue est revue après 30 jours.
- **Annuler** : revenir à la version 0.7.2.

## Comptes Windows et matériel (17/12/2026, version 0.7.4)

- **Instance et jeton** : `serveur.demarrer` prend un verrou Windows par dossier de données, puis écoute sur 8771 (ou un port libre si 8771 est pris) et écrit `instance.json` (port et secret protégé par DPAPI) dans les données. La fenêtre reçoit le jeton dans l'adresse (`#…`), le garde pour la session et l'envoie dans l'en-tête `X-Argoveil`. Sans jeton : 403, sauf `/pause` et `/reprendre` avec l'origine `http://127.0.0.1:8771`. Une autre instance se reconnaît par un défi signé (`/instance/<défi>`).
- **Matériel** : l'index `nvidia-smi` de la carte choisie sert partout ; le dossier `C:\Argoveil_moteur` est essayé en écriture avant d'être pris ; les adresses du catalogue sont vérifiées avant le premier octet ; « Retester » refait toutes les mesures.
- **Garde** : lecture de la carte par la classe WMI `Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine`, indépendante de la langue.
- **Annuler** : revenir à la version 0.7.3.

## Recherche poussée élargie (17/12/2026, version 0.7.5)

- `qwen_verif.a_approfondir` : les « Probable » jamais poussés, puis (`a_repousser`) les « En conflit » et les « Non vérifié » dont la note dit « Aucune page » ou « N'est plus « Vérifié » ». Un fait déjà poussé attend `REPOUSSER_JOURS` = 30 jours ; une ancienne marque sans année compte comme vieille.
- Un « Non vérifié » n'a pas de preuve : aucune première source n'est comptée. Il peut devenir « Probable », « Vérifié » ou « En conflit » ; un « En conflit » ne change que pour « Vérifié » ou « En conflit ».
- **Annuler** : revenir à la version 0.7.4.

## Version 0.7.7 (17/12/2026)

- **Recherche poussée en deux temps** : `requetes_poussees` prépare 2 recherches ; `pages_poussees(f, q, deja)` fait une recherche (4 sites du thème puis le web). La 2e recherche ne part que si la 1re n'a donné ni « Vérifié » ni « En conflit » ; 3 pages lues par recherche au plus, sans relire un site déjà lu. Un fait vite prouvé coûte 5 appels au web au lieu de 10.
- **Solveur YouTube** : `yt-dlp-ejs` passe en 0.9.0, la version que demande yt-dlp 2026.12.06 (avec la 0.8.0, certaines vidéos échouaient au téléchargement). Le contrôle du moteur (`CONTROLE` dans `moteur_video.py`) vérifie maintenant que les deux versions vont ensemble.
- **Vidéo remise dans la file** : `ranger_videos` ne la renvoie plus en échec à cause d'un bilan plus ancien qu'elle.
- **Annuler** : revenir à la version 0.7.6.

## Version 0.7.8 (17/12/2026)

- **Réglages en mémoire** : `connaissances.reglages()` ne relit le fichier que si sa date ou sa taille change (le comptage `a_faire` passait de 5 s à 1,4 s). Le résultat ne doit pas être modifié par l'appelant.
- **Fin de lot** : `moteur/lot.py` n'attend plus 60 s de nouveaux liens dans `ajouts\` (Argoveil n'y écrit jamais ; une vidéo ajoutée pendant un lot part au lot suivant).
- **Web** : `recherche_web` garde 10 min les résultats réussis pour les mêmes arguments (sauf `apres`, la veille) et partage un appel en cours ; une limite 429 fixe une heure de reprise commune (`_REPRISE_WEB`, Retry-After compris). `qwen_doc.lire_page(url, lectures)` évite de retélécharger une page pendant la revérification d'un fait ; `dans_la_video` garde la dernière analyse lue (rechargée si le fichier change).
- **Page** : aide refermable (`fermerTuto`), premier lancement réduit aux sujets et à la reprise, `nomIALocale` pour l'affichage, erreurs gérées dans `ajouter`, `enregistrerButs`, `enregistrerReglages`.
- **Écarté après mesure** : garder l'IA chargée entre deux étapes (5 s par chargement, environ 7 min par jour : trop peu pour le risque) ; réécriture de la base par fait (0,05 s) ; index de recherche gardé (0,1 s).
- **Annuler** : revenir à la version 0.7.7.

## Version 0.7.9 (17/12/2026)

- `LICENSE` : texte officiel de la GPL-3.0 (empreinte sha256 3972dc97…, identique à celui de gnu.org), copié dans l'installateur avec le reste.
- `app/version.json` : « depot » donne l'adresse du dépôt public (propriétaire/nom) ; la fouille l'accepte à cet endroit seulement ; `maj.py` lit la dernière version publiée et ne propose qu'un `.exe` de ce dépôt, avec son empreinte.
- **Annuler** : remettre « depot » à vide (plus aucune demande ne part) ; la licence d'une version déjà publiée ne se retire pas.

## Liste de vidéos commune (18/12/2026, en essai, branche `liste-videos`)

- **Quoi** : une liste de vidéos YouTube publiques, gardée par le serveur, analysée une par une par les PC qui aident (carte graphique, case cochée).
- **Pourquoi** : sans elle, chaque PC n'analyse que ses propres vidéos ; un PC sans sujet à lui ne fait pas grandir la base.
- **Remplir** : `python chef.py DOSSIER videos FICHIER`, une ligne par vidéo `lien YouTube | sujet | but`. Sans fichier : où en est la liste. Seul le propriétaire du serveur choisit les sujets ; aucun PC ne peut y ajouter un lien.
- **Compléter toute seule** : moins de 5 vidéos à faire → `/video` demande à un PC de confiance (une fois par heure) ce qui manque au sujet le moins fourni ; il répond par quelques mots de recherche (`/videos_manques`), jamais un lien. Le serveur cherche alors sur YouTube (`chercher_videos`) : 1 à 20 minutes, titre qui en parle, publique, ni dans la liste ni source d'un fait. Les sujets alternent ; une notion déjà cherchée compte pour 50 faits, pour ne pas rester sur un sujet où YouTube n'a rien. 20 par jour au plus ; arrêt s'il y a plus de 1 500 faits à vérifier.
- **Serveur** : tables `videos` et `videos_prises` ; routes `/video` et `/video_finie` (clés « membre » et « tout », jamais « verifier »). Prêt de 2 jours, 5 vidéos par jour et par clé, jamais deux fois à un PC qui l'a ratée, écartée après l'échec de 3 groupes réseau.
- **PC** : `commune.video_commune` (étape « Base commune ») ; réglage `commune_videos`, faux par défaut. Prend une vidéo seulement si la file de la personne est vide, recontrôle qu'elle est publique, la rend une fois finie. `commune_videos.json` garde son sujet et son but : le tri et la vérification utilisent ce but-là. Les faits suivent ensuite le chemin habituel (filtre privé, `/proposer`, vérification par d'autres). Ses notions (5 au plus par lot) sont lues sur des pages web avec ce même but (`C.but_pour`, champ `origine` du candidat). Une notion sans page utile s'arrête là : pas de recherche de vidéo chez la personne, la liste commune s'en charge.
- **Limite** : « analysée » est cru sur parole ; les faits, eux, sont vérifiés comme les autres.
- **Annuler** : décocher la case sur le PC ; côté serveur, une liste vide ne donne rien. Les deux tables peuvent rester.

## Base commune (17/12/2026, version 0.8.0)
- **Chef** (`chef/chef.py`, le serveur de la base, hors installateur) : `POST /proposer {faits}` (100 au plus par envoi, 3 000 par jour et par personne ; un fait avec une adresse e-mail, une adresse privée, un dossier `C:\Users` ou une clé est refusé ; seuls thème, sujet, texte, type et source vidéo sont gardés) ; `POST /validee {depuis}` rend les faits validés après ce numéro, 500 par envoi, avec leur numéro `n`. La table `proposes` empêche de donner un fait à vérifier à la personne qui l'a proposé.
- **Carte de la base commune** (0.9.9, `cycle/carte.py`) : `site_commune.sh` écrit chaque heure `site/carte.json` (faits déjà contrôlés pour le site, places, sans preuve pour un fait en attente, compressé puis découpé). `POST /carte {version, morceau}` (clés `membre` et `tout`, mêmes limites que `/validee`) rend `{version}` si rien n'a changé, sinon `{version, nombre, texte}`. Le PC garde `base/carte_commune.json` ; `/ciel`, `/chercher` et `/fait` le lisent avec `base=commune`. Les pièges y figurent comme des faits en attente : leur absence les trahirait.
- **PC** : `cycle/commune.py` et l'étape `commune` de `cycle_local.py`, en dernier dans `travailleur.prochaine_etape` (si `chef.json` existe et que l'attente de 10 min est passée, ou qu'une file d'envoi attend). Un passage : envoie `commune_a_envoyer.jsonl`, ajoute les faits validés à `base/commune.jsonl` (curseur `depuis` dans `commune_etat.json`), puis 5 tâches de vérification si `base` = `les_deux` (`cycle/volontaire.py`, déplacé de `chef/` pour être installé).
- **Choix de la personne** : `GET /commune` (état et faits vérifiés pas encore vus), `POST /commune/invitation {texte}` ou `{retirer: true}`, `POST /commune/partager {oui, non}`. Les numéros vus sont dans `commune_vus.txt` (`+` partagé, `-` gardé). Depuis la 0.9.0, `/commune/partager` n'existe plus : le partage est automatique.
- **Lecture** : les faits de `commune.jsonl` (numéro `C…`, champ `commune`) s'ajoutent à `/chercher`, `/fait` et au connecteur, sans doublon avec la base de la personne.
- **Annuler** : « Quitter la base commune » (efface `chef.json`) ; les fichiers `commune_*` peuvent être supprimés sans risque.

## Site de la base commune (17/12/2026, version 0.8.1)
- `chef.py DOSSIER site FICHIER` écrit les faits pour le site (validés, puis en attente avec `statut` = `en_attente` et sans preuve ; numéros `C…` ; ni pièges ni faits écartés) et `categories.json` à côté. `chef/site_commune.cmd` enchaîne cette commande et `site/web.py preparer` ; une tâche planifiée la lance chaque heure, le site relit ses fichiers tout seul.
- La catégorie voyage avec le fait partagé (`categorie`, gardée par le chef après le calcul du doublon). `chef.py DOSSIER ranger FICHIER` donne leur catégorie aux faits importés avant. `categories.IDENTIFIANT` accepte les numéros `C…`, et `appliquer` prend la catégorie du fait quand la base de la personne n'en a pas.

## Preuve de la personne qui partage (17/12/2026, version 0.8.2)
- `commune.preuve_et_phrase` lit dans la note la page et la phrase qui prouvent le fait (`[niveau] url : … Citation de la page : « … »`, sinon la dernière phrase entre « » ; une « Citation : « … » » seule en tête est ce qui est dit dans la vidéo, jamais envoyée comme preuve). Elles partent dans `preuves` avec le fait partagé.
- Le chef (`reponse_auteur`) en fait une réponse de l'auteur, relue par `controler_une` comme celle d'un volontaire : bonne, elle devient son avis « pour » ; fausse, elle est refusée et le fait reste à faire. `chef.py DOSSIER preuves FICHIER NOM` fait de même pour les faits déjà partagés.
- Essai réel sur 60 faits au hasard : 51 preuves acceptées, 9 refusées (pages changées depuis).

## Avis à la main sur le site (17/12/2026, version 0.8.3)
- Site : `POST /avis {id: "C…", sens: pour|contre}` (personne connectée, fait « en_attente » seulement, même limite de 60 par minute) ajoute une ligne à `donnees_site/votes.jsonl` ; `GET /mes_avis` rend les numéros déjà notés. `SITE_JS` ajoute les boutons aux cartes « En attente de validation » (`data-id` posé par `carteFait`).
- Chef : `chef.py DOSSIER votes FICHIER [ACCUSE]`. **Depuis le second audit (18/12)** : les avis du site vont dans la table `votes_site(nom, tache, sens, quand)`, jamais dans `avis` ; plus de volontaire `site-NOM`, plus d'alias. Ils ne comptent ni pour valider ni pour rejeter ; `a_trancher` les rend en `indication_du_site` (comptes, sans noms). `migrer_votes_site` reprend au démarrage les anciens avis `site-…` (note `NOTE_VOTE_SITE`) et rejuge les faits touchés. `site_commune.cmd/.sh` lancent `votes` avant l'export, avec le chemin de l'accusé en 2e argument.
- `pour_site` montre, pour un fait en attente, la page déjà relue par le chef.

## Serveur loué (17/12/2026, version 0.8.4)
- `chef/vps/installer_vps.sh NOM VERSION DEPOT` (Ubuntu 24.04, Python 3.12 ou plus) : utilisateur système `argoveil`, code de la version publiée dans `/opt/argoveil/code`, base dans `/var/lib/argoveil/chef`, services systemd durcis (chef sur 127.0.0.1:8773, site sur 127.0.0.1:8790, mise à jour du site chaque heure par `chef/site_commune.sh`), Caddy devant (`/chef/*` vers le chef, le reste vers le site), pare-feu ufw 22/80/443. Guide : `chef/vps/README.md`. **0.9.0** : deux comptes (`argoveil` pour le chef, `argoveil-site` pour le site, voir « Audit de sécurité » plus bas), SSH réservé à `ADMIN_IP` si elle est donnée, réglages SSH et fail2ban, Caddy avec délais, tailles et admin sur socket privé.

## Base commune sans invitation (17/12/2026, version 0.8.5)
- Réglage `commune_lire` (vrai par défaut) : faux = `commune.faits` rend une liste vide (recherche, fiche d'un fait, IA) et aucun contact avec la base commune sans invitation.
- `app/version.json`, clé `commune` : adresse publique du chef (vide tant qu'aucune base n'est en ligne). Sans invitation, `commune.passage` lit `POST /lecture {"depuis": n}` une fois par heure ; ni envoi, ni aide.
- Chef : `/lecture` sans clé rend `validee_depuis` ; un fait qui contient une donnée privée (`PRIVE`) est remplacé par `{"n", "ecarte"}` pour que la lecture avance. Pas de limite par personne (`shortcut:` dans le code). **Retiré en 0.9.0** : plus aucune lecture sans clé (voir plus bas).

## Limites du chef (17/12/2026, version 0.8.7)
- `LECTURES_PAR_MINUTE = 30` sur `/lecture`, par adresse : derrière Caddy (connexion depuis 127.0.0.1), la dernière adresse de `X-Forwarded-For` ; classe `Compteur`, réponse 429. (Depuis le second audit : `X-Forwarded-For` n'est cru que si l'en-tête `X-Argoveil-Proxy` porte le secret de Caddy, voir plus bas.)
- `PROPOSES_PAR_JOUR = 300` par volontaire ; `limites.json` dans le dossier du chef (commande `limite NOM N`) accorde plus à certains.

## Mise à jour automatique (17/12/2026, version 0.8.8)
- `maj.veiller` : toutes les 6 h ; une version trouvée est téléchargée et contrôlée (empreinte GitHub), puis annoncée une fois par une notification Windows (PowerShell, WinRT). Le lien de la notification, `GET /maj/installer?code=…`, porte un code à usage unique (sans le jeton de la page).
- `maj.agir("installer")` : PowerShell caché (`-EncodedCommand`, groupe de processus à part) attend 3 s, lance l'installateur en `/SILENT /SUPPRESSMSGBOXES /NORESTART /DIR="dossier actuel"`, puis relance `serveur.py` avec les mêmes arguments, sans `--discret` (la fenêtre se rouvre). Argoveil s'arrête 1,5 s après le clic (`fermer_pour_maj`). Pas de `DETACHED_PROCESS` : PowerShell ne démarre pas avec.

## Version légère (potato) (version 0.9.0, en préparation)

- **Profil** : `machine.profil()` rend `potato` si aucun modèle du catalogue ne tient dans la carte graphique (ou s'il n'y a pas de carte), sinon `complet` ; carte non vérifiable = `complet`. Gardé dans `reglages.json` (`profil`), forçable. `travailleur.profil()` ne mesure qu'une fois.
- **Étapes** : en potato, `prochaine_etape` ne lance que « Base commune » (pas de moteur vidéo, Qwen, ciel ni banc d'essai). Après la réception de nouveaux faits, `commune.sens_potato` calcule leurs empreintes au processeur (`sens.empreintes_cpu`, modèle fermé ensuite) ; la recherche garde les mots si le modèle manque. Aide à la vérification en potato : si invitation + `machine.peut_verifier_cpu()` (au moins 4 Go libres) + Qwen3-4B présent (`qwen_tri.fichier_cpu()`), `commune.passage` appelle `volontaire.faire` avec `qwen_tri.demarrer(processeur=True)` (mêmes options que `chef/vps/verificateur/verif_vps.py`, `-t` = moitié des cœurs, priorité basse, job Windows `sens.lier(proc, 4)` : plafond `JOB_MEMORY`, structure `_Limites` de 144 octets testée par `sens.py test`). Sinon lecture seule. État : `commune_etat.json` champ `mode` (`/etat` commune : `mode`) et ligne « en cours » de l'étape.
- **Tâches** : colonne `taches.besoin` (`texte` par défaut ; `video` = réservé aux PC complets). `/tache` et `/etat` acceptent `{"profil": "potato"|"complet"}` (rien = `complet`, compatible 0.8.x ; autre valeur = 400). `Chef.donner(nom, profil=)` et `Chef.pour(nom, profil)` filtrent. `cycle/volontaire.Client(adresse, cle, profil)` l'envoie ; le vérificateur du serveur est `potato`.
- **Téléchargement** : `moteur_liste.json` section `potato` (llama.cpp b11576 pour processeur, 19,5 Mo) + Qwen3-Embedding-0.6B-Q8_0 (639 Mo) + bge-reranker-v2-m3 (636 Mo, rôle `classement`, sinon `manque_sens` voit la recherche « non installée ») + avec `verifier=True` Qwen3-4B-Q4_K_M (2,5 Go, rôle `verif_cpu` du catalogue), installés par `moteur_video.installer_potato`. Pas de torch, CUDA, ffmpeg, node ni modèle vision.

## Base commune par choix, inscription automatique (version 0.9.0, en préparation)

- **Choix** : réglage `commune_choix` = `""` (pas encore répondu : l'accueil pose la question), `"chez_moi"` ou `"commune"`. `/reglages` refuse toute autre valeur (et un `profil` hors `potato`/`complet`) avec « Choix inconnu. ». `commune_lire` et `base` ne servent plus. Sans « commune » : `commune.passage` ne fait rien et `lire_commune` est faux.
- **Inscription** : avec « commune » et sans `chef.json`, `commune.inscrire` fait `POST /inscrire` (sans clé) vers l'adresse publique de `version.json` ; la clé rendue (forme contrôlée) est écrite dans `chef.json`. Échec : nouvel essai dans 1 h. Une invitation collée la remplace.
- **Partage automatique** : à chaque passage, `a_partager` (faits vérifiés pas encore envoyés) part sans case à cocher ; `prive_pc` écarte un fait qui contient une donnée privée (motif `PRIVE` du chef, nom du compte et du PC, `donnees/mots_prives.txt`).
- **Ce qui part (12e tour PC, 18/12)** : `C.domaine_public_connu(url)` (`connaissances.py`, le chef l'importe aussi) = OFFICIELLES, RECONNUES (dont `*.wikipedia.org`), docs d'`OFFICIELLES_OUTILS`, `HOTES_YOUTUBE` ; sur GitHub/GitLab seulement un dépôt et sa doc ; ni `gist.github.com` ni `*.githubusercontent.com`. `raison_privee` rend « site non reconnu » (source, preuve, liens du texte) avant tout appel réseau, au tri comme à l'envoi. `commune.contenu_public(f)` construit le fait envoyé, uniquement `CHAMPS_ENVOYES` = `id`, `texte` (la citation vérifiée), `type` (valeur fixe), `source` (`url` seule), `preuves` (`url` + `citation`) ; un ancien fait de la file est reconstruit pareil à l'envoi ; sans citation de page (20 à 2000 signes) ou sans adresse de source : « pas de citation publique » / « source pas publique ».
- **Publication confirmée, vidéo jamais preuve, ciel sur textes publics (13e tour PC, 18/12)** : `C.publication_confirmee(url)` (`connaissances.py`, le chef peut l'importer) renvoie « public » / « refus » / vide ; Modrinth = API des projets, état « approved » ; Hangar = API des projets, visibilité « public » ; YouTube = yt-dlp ; les autres sites de la liste n'ont pas de page « avec le lien seulement ». `commune.visibilite_lien` l'appelle avant toute lecture de page (donc avant tout envoi, même de l'adresse). `domaine_public_connu` ne garde que modrinth (projets, actualités), hangar (/auteur/projet) et create.roblox.com/docs. `controle_envoi` et `triage` exigent une preuve de PAGE (hors YouTube) avec citation. `C.textes_publics(base, faits)` = {id: texte tel qu'il est dans la base commune} ; `ciel_places` et `ciel.nommer` n'utilisent que ces textes (jamais le sujet ni le texte locaux).
- **Fiche canonique et normalisation (14e tour PC, 18/12)** : `C.normaliser_url(url)` → (hôte, segments, chemin) ou None (hôte minuscules sans point final, ASCII, chemin décodé une fois, refus de `.`/`..`/`//`/`%2f`/antislash/double codage/port/identifiant). `domaine_public_connu` n'accepte de Modrinth que `/{type}/{slug}` (et `/news`), de Hangar que `/auteur/projet`, de create.roblox.com que `/docs`, et aucun sous-domaine de ces sites ni de papermc.io (sauf docs.). `C.page_preuve_confirmee(url)` = pas YouTube + site connu + `publication_confirmee` (utilisée par `volontaire.verifier` pour les réponses). `C.destination_ok(depart, arrivee)` : destination d'une redirection d'un site connu revérifiée (`qwen_doc.lue_sans_session` et `telecharger`).
- **Vingt-deuxième tour de la 0.9.0 (18/12, serveur)** : `repondre` : réponse avant lecture du corps = `Connection: close`, jamais d'attente (un `recv` non bloquant jette ce qui est déjà là). `lire_corps` : échéance totale `CORPS_LECTURE_S` (2 s) avec `read1` et un délai socket qui diminue ; `OSError` = 408. Installateur : `caddy_ok` (≥ 2.8, `sort -V`), sinon dépôt officiel Caddy ; `$BUFFERS` (`request_buffers 128KB`) seulement si ≥ 2.8. `migrer_urls` : meta `urls_canoniques_v2`. `url_canonique` : refus des SHA après blob/tree/raw/blame/files/-/diffs/diff, de commit(s)/compare, de pull/merge_requests + files/commits/diffs ; `_Redir` appelle aussi `url_canonique`.
- **Index (22e tour)** : `Chef.migrer_index` (après les colonnes neuves, avant l'assignation de `pub`) ; les index sont hors de `SCHEMA` car d'anciennes bases n'ont pas encore `pub`/`role` à ce moment-là. `test_audit22` vérifie `EXPLAIN QUERY PLAN` de `/validee`, `MAX(pub)` et de la requête de `donner`.
- **Vingt-deuxième tour (18/12, PC et serveur)** : plus aucune ancienne version de wiki. `C.url_partageable` et `url_canonique` ignorent `oldid` s'il y a un titre (la citation est alors cherchée sur la page actuelle) et refusent l'adresse sans titre ; `C.ancienne_version` (`oldid`, `diff`) bloque aussi les redirections, côté PC et côté serveur (`Special:PermanentLink/N`). `migrer_urls` repasse une fois (meta `urls_canoniques_v3`) : une preuve d'avis dont la citation porte un lien différent de sa forme `url_canonique` (`liens_propres`) est retirée, avis de confiance compris ; elle ne peut plus revenir dans la note publiée. Inscriptions : `INSCRIPTIONS_PAR_JOUR` (200) atteint, `INSCRIPTIONS_RESERVE` (3) laisse entrer un grand réseau (/16, /32 ; trace `r:`) encore peu vu ce jour-là.
- **Vingt et unième tour de la 0.9.0 (18/12, serveur)** : installateur : Caddyfile écrit en `.nouveau`, `caddy validate`, puis `mv` seulement si OK (Caddy 2.6.2 : pas de `request_buffers`). `migrer_urls` : toute adresse trouvée dans `resultat` (regex sur le JSON) non égale à sa forme `url_canonique` compte comme changement ; un fait `valide` touché passe en `a_relire_source` (`republier`, `resultat` NULL, preuves de l'auteur) ; les autres états : `resultat` NULL. `url_canonique` refuse github.com/gitlab.com `/commit(s)/` et une branche qui est un SHA hexadécimal de 7 à 40 signes (position 3 pour GitHub, après `-/blob` pour GitLab).
- **Vingtième tour de la 0.9.0 (18/12, serveur)** : `repondre` ne lit le corps d'une réponse anticipée que si `Content-Length ≤ CORPS_ANTICIPE_MAX` (8 Ko) et avec un délai de `CORPS_ANTICIPE_S` (2 s), sinon `Connection: close` ; Caddy : `read_body 10s` et `request_buffers 128KB` sur les deux `reverse_proxy` du chef. `recevoir` : au plus `RECUS_ATTENTE_MAX` (3) réponses `recu` de membre (hors propositions) par clé et par groupe réseau, sinon `a_faire` + `trop_tard`. `DONNABLE` prend aussi les `recu` de membre (hors propositions) pour `:conf=1` ; `donner` les remet à zéro (`reponse` NULL, `prises.rendu=1`). `migrer_urls` (meta `urls_canoniques_v1`) : `url_canonique` sur `source`, `reponse.preuves`, `resultat`, `avis.confs` des propositions de membres ; non reconstruisible = preuve retirée ou fait `refuse` (`pub_plancher` gardé, nouvelle génération).
- **Dix-neuvième tour de la 0.9.0 (18/12, serveur)** : `importer_relu` ne passe que texte/type/source à `ajouter_fait`. `url_canonique` retire `t` (YouTube) et refuse `title`+`oldid` (wiki : `index.php?oldid=N`). `DONNABLE` prend `:conf` : une clé de confiance peut reprendre un prêt de membre (`donner` marque `prises.rendu` et ajoute une ligne `rendus` au membre, comme à l'expiration d'un prêt). `verif_vps.travail_possible` : `/etat` puis `/tache`. `relire_source` (republication) appelle `juger` avant `valide` ; `retirer_publiees` ne relit que les pages de l'auteur de la proposition. `citation_egale_fait` remplace `texte_dans_citation` pour les contradictions. `/validee` relit le lot si la génération change pendant la lecture. `repondre` lit le corps (borné) avant une réponse anticipée.
- **Dix-huitième tour de la 0.9.0 (18/12, serveur)** : `DONNABLE` (fragment SQL unique) sert `pour` et `donner` ; `donner` n'incrémente `essais` que pour une clé de confiance qui ne l'avait jamais prise. `importer_relu` (commande `importer`) : `fait_importable` → (source propre, preuves), puis ligne `a_relire_source` d'auteur `import` avec `reponse = preuves` ; `relire_source` retrouve la citation avant tout prêt. `url_canonique` (= `C.url_partageable`) est appliquée dans `fait_borne` (source, preuves) et `lire_reponse` (preuves hors format écartées) ; `source_publique` ignore une adresse `url != url_canonique(url)` et remplit `accords` avec les couples (adresse, empreinte) vérifiés, que `noter_sources` retient. `controler` et `retenus` comparent avec `texte_dans_citation` (répétition exacte), plus `elements_cles_ok` ; `invalider_contre_confirmant` (meta `contre_confirmant_v2`) supprime aussi les « contre » de confiance dont la note n'est pas `contredit`.
- **Dix-septième tour de la 0.9.0 (18/12, serveur)** : `donner` ne compte pour l'équipe que les `prises.rendu` de clés hors `inscrits` ; `remettre_en_file` (essais, prises, avis de membres effacés) sert `relancer`/`liberer_contre` (meta `relance_file_auto_v3`, qui libère aussi les `equipe` sans avis dont moins de GROUPES_ABANDON clés de confiance ont rendu). `Chef.noter_sources`/`preuves_vues` : `/source_publique` note (clé, adresse exacte, empreinte) pendant SOURCE_VUE_S (mémoire) ; `/reponse` écarte toute citation sans accord (même empreinte = passage retrouvé par le chef dans la page). `retenus` ignore une conf « contre » dont la citation passe `elements_cles_ok` ; `invalider_contre_confirmant` (meta `contre_confirmant_v1`) supprime ces anciens avis. `relire_source` (drapeau `republier`) recalcule `resultat` avec `conclusion` d'après les preuves relues ; `expirer` saute `reponse LIKE '%"republier": true%'`. `signaler_retrait` écrit `rafraichir` (unité `argoveil-site-maj.path`) ; `site_commune.sh/.cmd` l'effacent avant de recalculer ; `site/web.py preparer` écrit un site vide si rien n'est publiable. `fait_importable` : `fait_borne` + `publication` pour la commande `importer`.
- **Seizième tour de la 0.9.0 (18/12, serveur)** : `juger` ne garde que les avis de confiance (`retenus` puis filtre) : un avis de membre ne met jamais un fait à `equipe` ni `sans_preuve` ; `liberer_contre` rejuge toute tâche `equipe` avec les règles d'aujourd'hui et la remet `a_faire` si seuls des membres la bloquaient (meta `relance_file_auto_v2`, appelée aussi par `relancer`). `retirer_publiees` (meta `relecture_publiees_v2`) : une ligne publiée gardée passe `a_relire_source` avec `reponse = {preuves, republier: true}` ; `relire_source` la remet `valide` (même `pub`) si les pages sont bonnes, sinon la retire (`pub_plancher`, avis effacés) ; nouvelle génération dans les deux cas. `lire_reponse` lit `preuves_contre` (même forme que `preuves`) ; `controler` : `contredit` ne relit que `preuves_contre`, une citation qui passe `elements_cles_ok` (elle confirme le fait) est ignorée ; `confirme` ne relit que `preuves`. `ROUTES_VERIF` contient `/source_publique` (clé de confiance : places de lecture à part, pas de quota de membre).
- **/reponse sans note libre (15e tour PC, 18/12)** : `volontaire.verifier` renvoie `{"code", "preuves", "conflit"}` ; `code` dans `CODES_REPONSE = (confirme, contredit, introuvable, preuve_non_publique)`, `preuves` = pages passant `C.page_preuve_confirmee` avec leur citation, `conflit` = (code == contredit). Plus de champ `note`. `C.destination_ok` recontrôle l'URL complète dès qu'elle diffère de celle de départ.
- **/reponse : /source_publique et preuves_contre (16e tour PC, 18/12)** : la réponse du vérificateur est `{"code", "preuves", "preuves_contre", "conflit"}`. `preuves` = citations qui confirment (code `confirme`), `preuves_contre` = la SEULE page que `qwen_verif.trancher` retient en conflit (code `contredit`, `preuves` vide). Avant l'envoi, `volontaire.sources_publiques` passe chaque citation par `/source_publique` (adresse + empreinte + longueur) : seules les pages « publiques » partent ; « a_retenter » ou chef muet = `/rendre` ; « refus » = `preuve_non_publique`. Le rôle « verifier » du chef doit donc pouvoir appeler `/source_publique` (les clés « tout » et membres le peuvent déjà).
- **Adresses nettoyées et redirections contrôlées avant (17e tour PC, 18/12)** : `C.url_partageable(url)` = `normaliser_url` + `domaine_public_connu`, sans fragment, requête réduite à `PARAMS_PAR_DOMAINE` (liste fermée), sinon None. `commune.pages_publiques` (propositions, réponses, vérificateur) n'envoie que ces adresses ; `contenu_public` et `volontaire.verifier` envoient la même. `qwen_doc._Redirection` contrôle chaque destination (`C.destination_ok`) avant de la suivre (requêtes « stricte » : lecture sans session, tâches de la base commune).
- **Adresse reconstruite (18e tour PC, 18/12)** : `C.url_partageable` ne recopie plus les valeurs reçues. YouTube → `https://www.youtube.com/watch?v=ID` (ID exactement 11 signes `[A-Za-z0-9_-]`, `t` seulement numérique, sinon None / retiré) ; wikipedia.org et minecraft.wiki → `title` (`[\w().,':-]`, 100 signes, espaces → `_`) et `oldid` (chiffres) ; ailleurs aucune requête. Le chef applique la même règle de son côté.
- **Adresse sans temps, wiki oldid ou title, fiche identique (19e tour PC, 18/12)** : `C.url_partageable` retire toujours `t` (YouTube = `watch?v=ID`) ; wikis : `oldid` seul → `https://hôte/index.php?oldid=N`, sinon `title` seul, jamais les deux. `C.publication_confirmee` vérifie aussi que la fiche rendue par Modrinth (type de projet + id/slug) ou Hangar (propriétaire + slug) est celle de l'adresse (`_meme_fiche`).
- **Wikis reconstruits (20e tour PC, 18/12)** : `C.url_partageable` rebâtit les adresses de wikipedia (`https://LANG.wikipedia.org/wiki/TITRE`) et minecraft.wiki (`https://minecraft.wiki/w/TITRE`) depuis le titre seul (`title` s'il est valide, sinon le titre du chemin `/wiki/` ou `/w/`), `oldid` seul → `index.php?oldid=N` ; chemin hors forme connue = refus. Le chef l'utilise tel quel (`url_canonique`).
- **GitHub épinglé et chemin wiki (21e tour PC, 18/12)** : `C.domaine_public_connu` refuse sur github.com et gitlab.com toute adresse `/commit(s)/SHA`, `/blob/SHA/…`, `/tree/SHA/…` (SHA 7 à 40 hexadécimaux) ; branches et étiquettes nommées seulement. `C.url_partageable` contrôle la forme du chemin wiki avant `oldid`.
- **Dépôts GitHub/GitLab stricts (22e tour PC, 18/12 ; GitLab : aucun SHA après le premier segment, blob/tree/raw/blame seulement derrière « - »)** : `C._depot_public` n'accepte que `/OWNER/REPO` et `/OWNER/REPO/blob|tree/<branche ou étiquette>/…` (GitLab : sous-groupes et `/-/blob|tree/…`) ; commit(s), pull(s), merge_requests, compare, snippets et tout segment SHA (7 à 40 hex) après le dépôt sont refusés. `C.destination_ok` exige aussi `url_partageable` pour une redirection.
- **Ciel : noms d'après le public (PC)** : `C.ids_publics(base, faits)` = ids des faits locaux dont le texte, ou une phrase « … » de la note (la citation partie), figure dans `base\\commune.jsonl` (base reçue) et qui ne sont pas privés. `ciel_places.rafraichir_sous` ne garde comme `exemples` (14 au plus) et `mots` d'un sous-sujet que ces faits, et seulement s'il y en a `C.EXEMPLES_MIN` = 3 ; sinon vides. `nom_de` = faits d'où vient un nom : s'ils ne sont plus tous publics, le nom est effacé et refait. `ciel_places.json` porte `noms` (`C.MARQUE_NOMS`) et `publics` (`C.signature_publics`) ; `ciel.a_rafraichir` les compare, `ciel_places.py BASE rafraichir` remet tout sans bouger une étoile. `ciel.nommer` n'envoie à l'IA que des exemples publics et se replie sur les mots puis « Groupe N ». Le contrôle du site (`ids.issuperset`) reste tel quel.
- **Chef** : tables `inscrits` et `inscriptions` (empreinte de `jour + adresse`, effacée le lendemain) ; `INSCRIPTIONS_PAR_ADRESSE = 3` (IPv6 par /64), `INSCRIPTIONS_PAR_JOUR = 200` ; nom `m-` + 12 chiffres hexadécimaux ; rôle « membre » = `/etat /tache /rendre /reponse /validee /proposer` ; « verifier » sans `/proposer` ; `/lecture` supprimée (401 sans clé, 403 avec). Clé neuve (moins de 7 jours) : 10 réponses par 24 h. `ecarter_si_tricheur` : 3 refus ou 2 pièges « pour » → `actif=0`. `regler inscription non` → 403 sur `/inscrire`. Tests : `chef.py test` (`test_inscription`).
- **Confiance (audit Codex du 18/12)** : `Chef.juger` remplace `decision` sur les vrais avis. Les clés inscrites d'un même groupe d'adresses (`inscrits.groupe` = HMAC avec `sel.txt` du /24 IPv4 ou /64 IPv6 de l'inscription) comptent pour une voix ; « valide » demande au moins un avis « pour » avec preuve d'une clé de confiance (invitation ou vérificateur du serveur), « sans_preuve » au moins un avis de confiance ; sinon le fait attend, puis va à l'équipe. Tâche rendue : ligne dans `rendus`, comptée dans le plafond d'une clé inscrite ; `prises(tache, volontaire, groupe, rendu)` : un essai par groupe réseau, une seule personne ne fait pas abandonner un fait (voir « Audit de sécurité »). Le rôle est dans `volontaires.role` (voir plus bas), plus dans `roles.json`.
- **Audit de sécurité de la 0.9.0 (serveur, 18/12)** :
  - *Preuves* : `Chef.avis` ajoute `auteur` (l'avis vient de la personne qui a proposé le fait : table `proposes`). `Chef.retenus(avis, fait)` : les clés inscrites d'un même groupe comptent pour une voix ; seules les preuves d'une clé de confiance, non auteur, passent `preuve_propre` (adresse et phrase différentes de celles de l'auteur, `elements_cles_ok` : tous les chiffres de `qwen_doc.chiffres_ok` et toutes les commandes `/x`, noms avec `_` ou `.` et `clé=` du texte du fait dans la phrase de la preuve) ; les autres avis restent sans preuve (opinion). `juger(avis, fait)` = `decision(retenus)` ; `conclusion` n'affiche que les preuves retenues. `trancher` (équipe) lit tous les avis.
  - *File des preuves* : `proposer` refuse (`quota`) un fait avec preuve au-delà de `PREUVES_ATTENTE_MEMBRE` = 20 par clé et `PREUVES_ATTENTE_GROUPE` = 40 par groupe réseau. `prochaine_a_controler` : un tour par groupe réseau. `lire_page` lit dans un fil (`_lire`), `join(PAGE_DUREE_S + 2)`, puis coupe les sockets (`_Lecture.couper`) ; l'échéance court avant la résolution du nom ; `LECTEURS_MAX` = 8 lectures à la fois.
  - *Débit* : `Compteur` par adresse (600/min), par clé (240/min), global (3 000/min) ; `/validee` : 20/min par clé, 300/min en tout, une lecture à la fois par clé, `LECTURES_SIMULTANEES` = 6 ; 429 avec `Retry-After`. `Serveur` coupe toute connexion après `DUREE_CONNEXION_S` = 60 s (site : 30 s, 64 fils, 1 500 recherches/min en tout, `SITE_ETAT` et `SITE_SORTIE` pour séparer secrets et dépôt des avis).
  - *Comptes* : site sous `argoveil-site` ; échange par fichiers seulement (voir `chef/vps/README.md`). `chef.lire_votes` ouvre `votes.jsonl` sans suivre de lien, refuse tout sauf un fichier ordinaire de 8 Mo au plus ; `votes_site` plafonne les lignes (50 000) et les nouveaux votants (30), et ces votants ont le rôle `verifier`.
  - *30 jours* : `compter_travail(nom, profil)` (appelée à chaque demande authentifiée, au plus une fois par minute et par clé) démarre `inscrits.travail_depuis` dès que `pour(nom, profil)` > 0 ; `inscrits.profil` garde le profil annoncé (sinon « complet »). `noter_aide` (remise à zéro) : seulement un avis complet accepté (`controler_une`, verdict `ok`, sens pour/contre, hors piège) ou un fait proposé accepté ; plus pour `recevoir` ni `rendre`.
  - *Tâche impossible* : `prises.groupe` (empreinte salée de l'inscription, `k:NOM` pour une invitation) et `prises.rendu` (rendu ou prêt expiré) ; `essais` n'augmente que pour un groupe nouveau ; si `essais >= ESSAIS_MAX` et `GROUPES_ABANDON` = 3 groupes différents ont rendu, la tâche passe à `equipe` (second audit : plus d'état `abandon` automatique ; `relancer` remet en file les `equipe` sans avis au maximum d'essais et les anciennes `abandon`).
  - *Rôles* : colonne `volontaires.role` (`verifier`, `membre`, `tout`) ; `CHEMINS.get(role, ())` : sans rôle, aucune route (403). Reprise au démarrage (`migrer_roles`) : `roles.json` (ancien) puis `membre` pour une clé inscrite, `tout` pour une invitation ; un `roles.json` illisible empêche le démarrage tant qu'une clé n'a pas de rôle. `inviter` ne change pas le rôle d'une clé qui existe.
  - *Publication* : `taches.pub`, donné par le déclencheur SQLite `taches_pub` (à chaque passage à « valide », `MAX(pub)+1`, dans la transaction de la validation) ; les faits déjà validés reçoivent leur numéro au démarrage, dans l'ordre de leur identifiant. `POST /validee {"apres_pub": N}` → `{faits (n, pub…), pub_max, suite}` ; `{"depuis": N}` (PC 0.8.x) garde l'ancien parcours par `n`.
  - **Petit modèle** : `/reponse` et `/proposer` portent `modele` (« petit » = Qwen3-4B au processeur, « fort » = carte graphique ou ChatGPT), gardé dans `avis_modele`. Rien annoncé (avant la 0.9.32) : fort seulement si la clé s'annonce « complet » (meta `profil:NOM`), sinon petit. `juger` laisse le fait « a_faire » sans avis fort, et ne valide pas sans preuve trouvée par un modèle fort. Essais : `volontaire.test_petit_modele`, `chef.test_petit_modele`.
  - Tests : `chef.py test` (`test_validation`, `test_audit`, `test_migration`, `test_regles`, `test_limites`, `test_inscription`, `test_audit2`) ; `site/web.py test`.
- **12e tour (18/12, serveur)** : `fait_borne` : `CHAMPS_ACCEPTES`, `domaine_public_connu` (PC), `mots_passage` (texte ⊆ citation) ; `source_propre` : url seule ; `source_publique` : refus sûr hors sites connus ; `_YTDLP[membre?]` (une place pour la confiance) ; `lire_page(..., duree)` ; quota du jour après admission ; `refus` `citation absente|site` aussi dans `controler_une`. Test : `test_audit11`.
- **Dixième audit de la 0.9.0 (18/12, serveur)** : `source_publique(..., confiance)` + `source_jour` (plafond du jour), `_SOURCES_APPELS` (429 immédiat), `lire_page(..., apres)` (calcul dans la place), `lire_page_source_confiance`, `disponibilite_video(url, delai)` (temps restant), clé du cache `(url, empreinte, longueur)`. `pages_a_relire(source, reponse)` : source contrôlée pour toutes les clés ; `proposer` refuse une page web sans preuve (toutes clés) ; `relire_source` : yt-dlp en panne = nouvel essai, `citation absente|site` dans `refus` (fraude à 3 sites, `ecarter_si_tricheur`). `expirer` : seuil `>=` ; `inscrire` : plafond par groupe (`g:` dans `inscriptions`). `adresse_exacte` par composants. Site : `Votes.journal`, accusé `{seq, journal}`, `web.py journal-nouveau`. Test : `test_audit10`.
- **Neuvième audit de la 0.9.0 (18/12, serveur)** : `POST /source_publique` `{"pages": [{url, empreinte, longueur}]}` → `{"publiques", "a_retenter"}` (`Chef.source_publique`, `C.contient_empreinte`, `lire_page_source`, `_LECTEURS["source"]`, `_YTDLP`, un appel par clé). `_lire` refuse les écrans de connexion (`CONNEXION_CHAMP`, `CONNEXION_CHEMIN`). `proposer` : `fait_borne` (tailles + `PRIVE` avant le verrou), tout passe par `a_relire_source` (`pages_a_relire(src, rep, source_seule)`, `adresse_exacte`), `controler_une` alterne aussi pour la file « confiance ». `migrer_relecture` : meta `relecture_toutes`. `expirer` : 7 jours si file > 5 000. `groupe_adresse` : /48. Test : `test_audit9`.
- **Huitième audit de la 0.9.0 (18/12, serveur)** : contrat `POST /source_publique` `{"urls": [≤ 20]}` → `{"publiques": [...]}` (`Chef.source_publique`, mémoire `cache_source`, budget `SOURCE_BUDGET_S`). `/proposer` : un membre doit donner `source.url` ; une page web sans preuve est refusée, une vidéo passe par `relire_source` + `disponibilite_video` (yt-dlp, `ARGOVEIL_YTDLP`). `migrer_relecture` (meta `relecture_membres`). `adresse_norm` : hôte en minuscules, chemin tel quel. `groupe_adresse` : /56. `PROPOSES_NEUVE_PAR_JOUR`, `PROPOSITIONS_RESERVE`, `PROPOSITIONS_PETIT_GROUPE`. `controler_une(file="membres")` alterne source/réponse (`alterne`). Test : `test_audit8`.
- **Seizième tour de la 0.9.0 (18/12, serveur)** : `CODES_REPONSE` et `lire_reponse` (code fermé, pas de note) ; `controler` : « contre » seulement avec preuve relue ; `retenus` ignore les « contre » de membres ou sans preuve ; `decider` : l'équipe seulement après une clé de confiance ; `liberer_contre` (`relancer` + migration `relance_contre`) ; `effacer_notes` ; `retirer_publiees` refait les lignes gardées ; réouverture remise à zéro ; `preuve_propre` compare avec `C.passage_normal`. Essai : `test_audit15`.
- **Quinzième tour de la 0.9.0 (18/12, serveur)** : `controler` (preuves de `/reponse`) saute site inconnu, vidéo et fiche non publiée, et compare avec `citation_exacte` ; `pour_site` ne montre que le lien de la preuve de l'auteur ; `_Redir.redirect_request` recontrôle la destination ; `migrer_votes_site` une fois (`votes_site_migres`, jamais un membre) ; `migrer_relecture` réécrit `source` ; `retirer_publiees` (`relecture_publiees`) ; `proposer` rouvre aussi un fait `expire`. Essai : `test_audit14`.
- **Quatorzième tour de la 0.9.0 (18/12, serveur)** : `publication(url)` (appelle `C.publication_confirmee`) dans `source_publique` et `relire_source` ; `fait_borne` retire les preuves YouTube et exige une preuve de page (`texte_dans_citation`, passage exact) ; `citation_exacte` remplace `citation_ok` à la relecture ; `preparer_fait` et la réouverture d'un refus vidé dans `proposer` ; migration `relecture_citation` (texte refait depuis la preuve). Essai : `test_audit13`.
- **Treizième tour de la 0.9.0 (18/12, serveur)** : `Chef.proposer` et la migration `migrer_relecture` refusent tout fait sans preuve de page (`reponse_auteur` vide), pour toutes les clés, même avec une vidéo YouTube comme source (citation publique seule). Une vidéo reste vérifiée par yt-dlp quand elle accompagne une preuve de page. Essais : `_avec_preuve` (le faux « vidéo seule » `_YT` reçoit une preuve de page), `_rv` relit aussi la preuve de l'auteur.
- **Septième audit de la 0.9.0 (18/12, serveur)** : `/proposer` met une proposition de membre qui a une page à lire (preuve ou `source.url` non YouTube) en `a_relire_source` (`volontaire` = auteur, `reponse` = sa preuve) ; `Chef.relire_source(page)` (appelé en premier par `controler_une(file="membres")`) lit chaque page avec `lire_page_membre`, retrouve chaque citation (`pages_a_relire`, `echec_definitif`) puis passe à `recu`/`a_faire` ou `refuse` (fait/source/réponse vidés, `resultat = {"motif": …}`). `PROPOSITIONS_GROUPE_MAX = 250`. `expirer` supprime `refus` sur sa propre date (`quand`). Test : `test_audit7`.
- **Sixième audit de la 0.9.0 (18/12, serveur)** : `PROPOSITION_VIE_MAX_JOURS = 60` dans `expirer` (aucun avis ne protège au-delà) ; la purge efface aussi `refus` ; `Votes.a_refaire` (levé par `exporter`, baissé à son succès, testé par `synchroniser`). Tests : `test_audit6`, test du site.
- **Cinquième audit de la 0.9.0 (18/12, serveur)** : `ATTENTE_MEMBRE` (états comptés et expirables), `DISQUE_LIBRE_MEMBRES_MIN` (2 Go) et `DISQUE_LIBRE_MIN` (500 Mo), `PURGE_JOURS`. `expirer` ignore l'avis de l'auteur, vide `fait`/`source`/`avis`/`votes_site` des expirées depuis 30+60 jours. `verifier_pub_vu` compare `max(MAX(pub), pub_plancher)`. `_LECTEURS = {False: 8, True: 4}`, `lire_page(url, membre)`, `PAGE_DUREE_MEMBRES_S`, `lire_page_membre` choisi par `controler_une` pour une clé inscrite. `Votes.synchroniser` marque l'accusé vu après l'export. Test : `test_audit5`.
- **Quatrième audit de la 0.9.0 (18/12, serveur)** : `PROPOSITIONS_EN_ATTENTE_MAX`, `PROPOSITION_VIE_JOURS`, `DISQUE_LIBRE_MIN` ; `Chef.expirer()` (état `expire`, appelé par `/proposer` et chaque heure par la boucle des membres) ; `migrer_votes_site` rejuge aussi les faits `valide` (retrait : `resultat` et `pub` à NULL, `meta.pub_plancher` garde le numéro servi, `PUB_SUIVANT` dans le déclencheur `taches_pub`, refait à chaque démarrage). `prochaine_a_controler(t0, file)` et `controler_une(..., file)` : `confiance` ou `membres`, une boucle chacune dans `servir`. 401 : `code` = `acces_retire` ou `cle_refusee`. Site : `Votes.surveiller(periode=60)` rappelle `synchroniser`. Test : `test_audit4`.
- **Troisième audit de la 0.9.0 (18/12, serveur)** : `site_enregistrable(url)` (sans `www.`/port, sous-domaine = son site, suffixes `co.uk`…, sans la liste complète des suffixes publics) sert à `decider` : deux preuves = deux sites. `controler_une` ne remet pas les 30 jours pour l'auteur de la tâche (`proposes`). `migrer_votes_site` prend les avis dont la note est `NOTE_VOTE_SITE` et sans preuve, quel que soit le nom (seuls les volontaires `site-…` sont supprimés). `votes_site(votes, differes)` liste les `seq` laissés de côté ; `dernier_seq(votes, differes)` s'arrête avant le premier. `PAUSE_OCTETS_S = 8`, `DUREE_CONNEXION_S = 20`, `CONNEXIONS_CADDY = 48` pour `CONNEXIONS_MAX = 64`. Services : `SocketBindAllow`/`SocketBindDeny=any` ; `verif_vps.demarrer` : ports fixes, `--alias`, contrôle de `/v1/models`. Test : `test_audit3`.
- **Second audit de la 0.9.0 (18/12, serveur)** :
  - *Secret de Caddy* : `serveur(chef, ip, port, secret_proxy)` ; `Porte.adresse_client` ne croit `X-Forwarded-For` que si la connexion vient de 127.0.0.1/::1 **et** que `X-Argoveil-Proxy` égale le secret (`hmac.compare_digest`). Le secret vient de `ARGOVEIL_PROXY_SECRET` (chemin d'un fichier, 32 caractères au moins, sinon le chef ne démarre pas) ; sur le serveur loué, systemd le donne par `LoadCredential`. Sans secret configuré, `X-Forwarded-For` est ignoré.
  - *Réserves de débit* : `Chef.membre(nom)` (clé inscrite ou non). Les compteurs « tous », `/validee` « tous » et les lectures simultanées sont doubles : `TOUTES_PAR_MINUTE`, `VALIDEE_PAR_MINUTE`, `LECTURES_SIMULTANEES` pour les clés inscrites ; `TOUTES_CONFIANCE_PAR_MINUTE`, `VALIDEE_CONFIANCE_PAR_MINUTE`, `LECTURES_CONFIANCE` pour les autres, qui n'ont ni plafond par adresse ni blocage « clés fausses ». L'authentification passe avant les compteurs d'adresse (sauf `/inscrire`). `prochaine_a_controler` : deux files, confiance d'abord, une relecture sur `QUART` (4) pour les clés inscrites.
  - *30 jours* : `controler_une` ne remet à zéro que pour un avis `ok` pour/contre avec `confs` non vide ; `proposer` ne remet rien ; `fait_valide(db, tache, quand)` (appelé quand un fait devient `valide`, par `controler_une`, `trancher` ou `migrer_votes_site`) remet à zéro l'auteur inscrit (`proposes`, hors jour `import`).
  - *Rôles* : `migrer_roles` : `roles.json`, sinon `membre` (clé inscrite), sinon `verifier` avec un message sur la sortie d'erreur.
  - *Génération* : table `meta(cle, valeur)`, clé `generation` (16 caractères hexadécimaux) ; `/validee` la rend ; `nouvelle_generation()` et la commande `generation [nouvelle]` ; `pub_vu.txt` (plus grand `pub` servi) à côté de la base : au démarrage, `MAX(pub) < pub_vu` change la génération.
  - *Votes du site* : lot de `LOT_VOTES` (1 000) avis `{seq, nom, id, sens, quand}` dans `votes.jsonl` ; `seq` = `MAX(seq)+1` à chaque nouvel avis ou changement d'avis (`votes.sqlite`, colonne reprise des anciennes bases) ; accusé `donnees_site/votes_recus.json` écrit par `chef.py … votes FICHIER ACCUSE` (le plus grand `seq` des lignes bien formées, jamais en recul sur un lot vide) ; le site le vérifie à chaque visite (`Votes.synchroniser`), un accusé abîmé ou plus grand que son plus grand `seq` vaut 0. `lire_votes` saute une ligne mal formée à la fois (`ValueError`, `RecursionError`) et lit au plus 8 Mo.
  - *Moteurs du vérificateur* : `verif_vps.cle_fichier` (0600, `O_EXCL`) + `--api-key-file`, effacé une fois le moteur prêt ; clé dans `sens.CLES`, appels par `sens.requete`.
  - *Proposer* : `/proposer` accepte `id` par fait et rend `ids`.
- **Site** : `votes.sqlite` (`UNIQUE(nom, id)`, UPSERT) ; `votes.jsonl` réécrit d'un bloc, une ligne par couple. `ecrire(..., secret=True)` crée en 600 (`mkstemp`) `secret.txt`, `codes.json`, `venues.jsonl` ; les anciens passent en 600 au démarrage. Vérificateur : `reglages.json` créé sous `runuser -u argoveil-verif`, sans `chown`.
- **Mise à jour d'un PC 0.8.x** : `maj.py` interroge `api.github.com` (dépôt de `version.json`), jamais le chef : elle continue sans `/lecture`.

## Fenêtre ouverte (version 0.9.0, en préparation)

- La page envoie `POST /vie` toutes les 20 s (toute requête avec le jeton compte aussi). `Travailleur.tour` : plus de `FENETRE_S = 90` s sans signe de vie → `arreter("fenêtre fermée")` (modèle relâché), état « en pause : la fenêtre d'Argoveil est fermée » ; le signe suivant réveille le travail.
- `serveur.py --discret` refuse de se lancer. L'installateur n'a plus la tâche « demarrage » : il efface `{userstartup}\Argoveil.lnk` et lance `schtasks /Delete /TN "Argoveil" /F` (sans effet si elle n'existe pas). `maj.py` relançait déjà sans `--discret`.
- **0.9.15** : `serveur.attendre_fermeture` arrête tout le programme quand la fenêtre a disparu (25 tours d'une seconde sans fenêtre ni signe ; 120 si aucune fenêtre Edge n'a été vue) : étape et modèle arrêtés, puis fin du processus. Une fenêtre réduite existe toujours. Rouvert pendant la fermeture, `demarrer` attend la fin de l'ancien (30 s au plus) puis démarre.
- **0.9.15** : `maj.fenetre_ouverte` réveille `maj.veiller` à chaque ouverture (10 minutes au moins entre deux demandes) ; une version plus récente remplace celle déjà téléchargée.
- **Limite** : un navigateur peut ralentir les minuteries d'une fenêtre réduite ; le seuil de 90 s laisse de la marge, non vérifié sur toutes les versions d'Edge.

## Mise à jour sans clic (version 0.9.29)

- Réglage `maj_auto` (faux au départ). `travailleur.lancer` appelle `maj_avant` avant chaque tâche : `maj.avant_tache` lit le numéro de la dernière version (renvoi de `releases/latest`, hors limite de l'API), puis télécharge, contrôle l'empreinte et installe comme après un clic. Aucun délai. Rien de neuf ou pas d'internet : la tâche part.
- Une version n'est essayée seule qu'une fois (`mises_a_jour/essai_auto.txt`). Retirer une version cassée : supprimer la release ; les PC déjà servis gardent la leur.

## « ChatGPT seul » en version légère (version 0.9.16)

- **0.9.27** : réglage `chercher_videos` (faux au départ) : `recherche` s'ouvre en version légère, et `recherche.sujets_du_jour` cherche une vidéo par sujet et par jour (`base/sujets_cherches.json`).
- **0.9.27** : `sujet_a_completer` compte la réserve par sujet ; `/video` accepte `manques: true` (la demande « que manque-t-il ? » accompagne alors la vidéo) ; `donner_video` alterne les sujets d'après les prises des 24 h.
- **0.9.26** : `travailleur.leger_chatgpt` (profil `potato` + `astra_seul`) ouvre les étapes du cycle, sauf `ciel` et `recherche`. Les vidéos passent par `moteur/leger.py` (yt-dlp, sous-titres YouTube comme preuve indépendante, Astra), jamais par `lot.py`. `moteur_video.installer_outils` pose yt-dlp, node et ffmpeg à côté du moteur léger, ou dans `donnees/outils_video` si rien n'est installé.

- `commune.passage` et `volontaire.faire` : `analyse = astra_seul` avec le profil `potato` aide par Codex, sans Qwen3-4B ni contrôle de mémoire ; le profil envoyé au chef reste « potato » (tâches de texte).
- `sens.fichier_modele` rend `None` sans moteur installé (`CYCLE_YT2MD` vide) : les passages sont choisis par les mots.
- `telecharger_verif_cpu` et `installer_potato` ne prennent pas Qwen3-4B avec ce réglage.
- **0.9.18** : route `/rapport` du chef (table `rapports` : 20 000 signes, 10 par jour et par clé, 5 gardés par clé, 30 jours) ; `serveur.envoyer_rapport` n'envoie que le dernier texte montré ; les Réglages s'enregistrent au clic, sauf `commune_choix` et `yt2md` ; `travailleur.choix_ia` relance l'étape en cours quand l'IA ou sa limite change ; `quota_videos` sert aussi au mode `astra`.
- **0.9.17** : réglages `quota_fond` (50) et `quota_videos` (20), de 0 (sans limite, depuis la 0.9.19) à 95, lus par `astra.part_gardee` ; seulement avec `astra_seul`. Un changement efface l'attente en cours (`t.astra`).
- **0.9.17** : `machine.carte_suffit` applique la règle du moteur (`VRAM_MIN_GO` = `moteur_video.VRAM_MIN`, génération 6.1 au moins) ; `serveur.corriger_profil` repasse en léger un profil complet que la carte ne permet pas, sauf moteur branché à la main. `etat_moteur.facultatif` : l'installation n'est plus réclamée avec « ChatGPT seul ».

## Premier lancement et écran (version 0.9.0, en préparation)

- `/etat` ajoute `pc` (`pc_public` : processeur, cœurs, mémoire, carte, disques, `capable`, `raison`), mesuré par `app/machine.py` sur le PC. Tuto : écrans « Ton PC » (choix de version → `profil`) et « Ta base, ou la base commune ? » (→ `commune_choix`) avant le moteur. Version « les deux » = Complète (elle fait aussi tout ce que fait la légère).
- En-tête : un texte d'état `#etat` (role=status, dit l'étape réelle : « Vérifie des faits », « À jour », « En pause »…) et un bouton à part `#bPause` (« Pause » / « Reprendre ») qui appelle `/pause` ou `/reprendre` (0.9.33 ; avant : un seul bouton `#etat`). Accueil : une seule recherche (`/chercher`, faits vérifiés, probables ou montrés, avec leur provenance) ; rien de bon → bouton qui lance `/conseil`.
- Interface (essai `interface-33`) : « Ajouter une vidéo » (`#premiereVideo`, h2) au-dessus de « En ce moment » ; menu « Demander conseil » ; Mon IA : texte replié, bouton « Copier le message » ; liste du Savoir : début du fait sur une ligne ; preuves : `preuveFait` (`savoir.js`) écrit « Confirmé par SITE : « citation » » seulement pour « Vérifié »/« Probable » dont chaque morceau de la note a la forme `[niveau] adresse : … Citation : « … »` ; sinon la phrase `savoir.raison.STATUT`, et la note entière reste dans « Détail du contrôle ». Essai : `node outils/verifier_langue.js`.
- Potato : `telecharger_verif_cpu` télécharge Qwen3-4B en fond dès que `profil = potato`, `commune_choix = commune` et `peut_verifier_cpu()` (au démarrage, après `/reglages` et après l'installation). `volontaire.sens_cpu` démarre le modèle de sens au processeur pour le juge.

## Style « Coupole d'Atlas » et vérification en deux lectures (version 0.9.31)

- **Polices** : `app/polices/`, servies par `/polices/*.ttf` (liste fixe `POLICES` dans `serveur.py`). Le site en lecture seule les bloque et retombe sur la police du système.
- **Accueil** : `.dome` (dessin SVG, caché pendant une réponse), puis « En ce moment » et « Ton ciel » (`dessinerTonCiel`).
- **Savoir** : `separer(themes)` donne à chaque sujet sa place à l'écran et garde les distances entre ses faits ; `tracerFigures` relie 7 étoiles par sujet ; `nommer` évite la boussole et la légende.
- **Vérification** (`qwen_verif.lire_fait`) : 1) l'IA juge l'extrait ; 2) `mot_remplace` refuse sans IA un fait dont un seul mot diffère de la citation ; 3) `CONSIGNE_RELIRE` fait dire à l'IA locale ce que dit le fait, ce que dit la page, et s'ils s'opposent ; réponse illisible = pas validé. Essai sur 80 cas (40 vrais, 40 faux) avec le 9B : faux acceptés 17 → 6, vrais gardés 40 → 38, 23 % de temps en plus. `mot_remplace` refuse à tort 6 vrais faits sur 726.
