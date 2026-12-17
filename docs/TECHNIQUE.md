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

## Tests
`python -I app\garde.py test`, `python -I app\travailleur.py test`, `python -I app\serveur.py test`, `python -I app\chercher.py test`, `python -I app\connexion.py test`, `python -I cycle\cycle_local.py test`, `python -I app\banc.py test`.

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

## Base commune (17/12/2026, version 0.8.0)
- **Chef** (`chef/chef.py`, le serveur de la base, hors installateur) : `POST /proposer {faits}` (100 au plus par envoi, 3 000 par jour et par personne ; un fait avec une adresse e-mail, une adresse privée, un dossier `C:\Users` ou une clé est refusé ; seuls thème, sujet, texte, type et source vidéo sont gardés) ; `POST /validee {depuis}` rend les faits validés après ce numéro, 500 par envoi, avec leur numéro `n`. La table `proposes` empêche de donner un fait à vérifier à la personne qui l'a proposé.
- **PC** : `cycle/commune.py` et l'étape `commune` de `cycle_local.py`, en dernier dans `travailleur.prochaine_etape` (si `chef.json` existe et que l'attente de 10 min est passée, ou qu'une file d'envoi attend). Un passage : envoie `commune_a_envoyer.jsonl`, ajoute les faits validés à `base/commune.jsonl` (curseur `depuis` dans `commune_etat.json`), puis 5 tâches de vérification si `base` = `les_deux` (`cycle/volontaire.py`, déplacé de `chef/` pour être installé).
- **Choix de la personne** : `GET /commune` (état et faits vérifiés pas encore vus), `POST /commune/invitation {texte}` ou `{retirer: true}`, `POST /commune/partager {oui, non}`. Les numéros vus sont dans `commune_vus.txt` (`+` partagé, `-` gardé).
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
- Chef : `chef.py DOSSIER votes FICHIER [nom_site=volontaire]` ; chaque personne du site devient le volontaire `site-NOM` (clé jamais donnée), sauf l'alias de la personne qui a partagé les faits. Avis `pour` sans page (`confs` vide) : il ne valide qu'avec une preuve déjà relue (règles de `decider` inchangées). `site_commune.cmd` le lance avant l'export, avec l'alias en 4e argument.
- `pour_site` montre, pour un fait en attente, la page déjà relue par le chef.

## Serveur loué (17/12/2026, version 0.8.4)
- `chef/vps/installer_vps.sh NOM VERSION DEPOT` (Ubuntu 24.04, Python 3.12 ou plus) : utilisateur système `argoveil`, code de la version publiée dans `/opt/argoveil/code`, base dans `/var/lib/argoveil/chef`, services systemd durcis (chef sur 127.0.0.1:8773, site sur 127.0.0.1:8790, mise à jour du site chaque heure par `chef/site_commune.sh`), Caddy devant (`/chef/*` vers le chef, le reste vers le site), pare-feu ufw 22/80/443. Guide : `chef/vps/README.md`.

## Base commune sans invitation (17/12/2026, version 0.8.5)
- Réglage `commune_lire` (vrai par défaut) : faux = `commune.faits` rend une liste vide (recherche, fiche d'un fait, IA) et aucun contact avec la base commune sans invitation.
- `app/version.json`, clé `commune` : adresse publique du chef (vide tant qu'aucune base n'est en ligne). Sans invitation, `commune.passage` lit `POST /lecture {"depuis": n}` une fois par heure ; ni envoi, ni aide.
- Chef : `/lecture` sans clé rend `validee_depuis` ; un fait qui contient une donnée privée (`PRIVE`) est remplacé par `{"n", "ecarte"}` pour que la lecture avance. Pas de limite par personne (`shortcut:` dans le code).

## Limites du chef (17/12/2026, version 0.8.7)
- `LECTURES_PAR_MINUTE = 30` sur `/lecture`, par adresse : derrière Caddy (connexion depuis 127.0.0.1), la dernière adresse de `X-Forwarded-For` ; classe `Compteur`, réponse 429.
- `PROPOSES_PAR_JOUR = 300` par volontaire ; `limites.json` dans le dossier du chef (commande `limite NOM N`) accorde plus à certains.

## Mise à jour automatique (17/12/2026, version 0.8.8)
- `maj.veiller` : toutes les 6 h ; une version trouvée est téléchargée et contrôlée (empreinte GitHub), puis annoncée une fois par une notification Windows (PowerShell, WinRT). Le lien de la notification, `GET /maj/installer?code=…`, porte un code à usage unique (sans le jeton de la page).
- `maj.agir("installer")` : PowerShell caché (`-EncodedCommand`, groupe de processus à part) attend 3 s, lance l'installateur en `/SILENT /SUPPRESSMSGBOXES /NORESTART /DIR="dossier actuel"`, puis relance `serveur.py` avec les mêmes arguments, sans `--discret` (la fenêtre se rouvre). Argoveil s'arrête 1,5 s après le clic (`fermer_pour_maj`). Pas de `DETACHED_PROCESS` : PowerShell ne démarre pas avec.
