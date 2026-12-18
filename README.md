<div align="center">

<img src="docs/images/logo.png" alt="Logo d’Argoveil : un petit observatoire, un écran et quatre étoiles" width="96">

# Argoveil

Français | [English](README.en.md)

### Il regarde tes tutoriels vidéo, cherche des preuves sur le web, et range le tout sur ton PC.

**Gratuit · Open source (GPL-3.0) · Sans compte**

**[Télécharger (Windows)](../../releases/latest)** · **[Matériel requis](#-matériel-requis)** · **[Comment ça marche](#-comment-ça-marche)** · **[Tes données](#-tes-données)** · **[Essayer](#-essayer)**

<br>

<img src="docs/images/accueil.jpg" alt="Un observatoire la nuit : des points de lumière sortent d’un écran et forment des constellations" width="640">

</div>

**C’est quoi ?** Un logiciel Windows qui regarde des vidéos (son, images, texte à l’écran), en relève les informations utiles, les compare à des pages web, puis les range dans une base consultable.

**Pour qui ?** Pour celles et ceux qui apprennent avec des vidéos et veulent retrouver une astuce, sa source et la minute exacte, sans tout revoir. Aussi pour brancher une base de connaissances à son IA (Claude, Codex, Cursor).

**Ce que ça apporte :** chaque information est gardée avec sa source, la minute où elle est dite et la phrase qui la montre. Il travaille pendant que tu fais autre chose, et se met en pause quand tu lances un jeu.

> [!NOTE]
> **Version d’essai.** Elle peut encore avoir des défauts. Le programme n’est pas signé : Windows affiche un avertissement ([explication](docs/AIDE_INSTALLATION.md)).

> [!IMPORTANT]
> **Il vérifie, mais il peut se tromper.** L’IA qui lit les vidéos et celle qui compare les pages peuvent faire des erreurs. Les statuts sont une aide, pas une garantie : ouvre la preuve et la source avant de t’y fier. Pour une urgence, la santé ou le droit, passe par un professionnel.

<!-- capture à ajouter : résultat de recherche (information, statut, preuve, lien vers la minute de la vidéo) ou GIF court -->

<br>

## 💻 Matériel requis

| Il te faut | |
|---|---|
| Système | Windows 11 |
| Carte graphique | NVIDIA, 6 Go de mémoire au moins, 8 Go ou plus conseillés |
| Moteur vidéo | 11 à 18 Go à télécharger (17 à 24 Go une fois installé) ; garde au moins 25 Go libres |

Pas de carte NVIDIA, un Mac ou Linux : Argoveil ne marchera pas pour l’instant.

## 🌐 Ce qui part en ligne

Argoveil tourne sur ton PC, mais **certaines recherches utilisent internet** :

- Pour vérifier une information, son texte est envoyé à un moteur de recherche public (Keenable). Dans **Demander**, ce sont des recherches tirées de ta question : n’y mets ni nom ni adresse.
- La **base commune** (faits vérifiés par d’autres personnes) est facultative. Tu la reçois sans rien envoyer de toi. Pour y partager, il faut une invitation, et tu valides chaque fait avant l’envoi.
- Si tu branches une **IA en ligne**, elle reçoit ta question et les faits trouvés.

Détails plus bas : [Tes données](#-tes-données).

<br>

## 🔭 Comment ça marche

<img src="docs/images/etapes.svg" alt="1. Il regarde la vidéo. 2. Il relève ce qui sert à tes sujets. 3. Il vérifie avec une page web. 4. Il range une étoile dans ta base." width="800">

**Tu écris tes sujets, avec tes mots.** Cuisine, jardin, montage vidéo… Il cherche, trie et vérifie seulement pour eux. Tu peux en mettre un en priorité, ou en pause.

<img src="docs/images/mes-sujets.png" alt="La page Mes sujets : un sujet, ce qu’on veut réussir, son ordre et l’actualité à suivre" width="800">

Chaque information dit à quel point elle est sûre :

| Statut | Ce que ça veut dire |
|---|---|
| ✔ **Vérifié** | Confirmé par une source officielle, ou par deux sources reconnues différentes |
| ◉ **Probable** | Une seule source, pas officielle |
| ▶ **Montré en vidéo** | On voit le geste à l’écran, à essayer soi-même |
| ▲ **En conflit** | Deux sources sérieuses se contredisent |
| ○ **Non vérifié** | Rien de solide trouvé, ou simple avis |

« Vérifié » veut dire que des sources ont été trouvées et sont montrées, pas que c’est certain.

## 🌌 Ton savoir devient un ciel

<img src="docs/images/constellation.png" alt="La base vue comme un ciel : la liste des sujets à gauche, une étoile par information, une couleur par sujet" width="800">

*Chaque étoile est une information, chaque couleur un sujet. (Base d’exemple.)*

Écris quelques mots : les étoiles qui en parlent s’allument. Clique sur l’une d’elles pour lire l’information, sa preuve, et ouvrir la vidéo au bon moment (YouTube).

<img src="docs/images/recherche.png" alt="Une recherche affiche les informations trouvées, avec leur statut et leur preuve" width="800">

## 💬 Pose-lui une question

Dans **Demander**, tu écris une question sur n’importe quel sujet. Il lit plusieurs pages, les compare, et te pose jusqu’à trois questions seulement si ta réponse change son choix. Tu reçois une réponse, les autres solutions, et les sources à ouvrir d’un clic. Il faut une à trois minutes.

## 🤖 Ton IA s’en sert

<img src="docs/images/mon-ia.png" alt="La page Mon IA : choisir son IA, copier un message, le coller" width="800">

Tu copies un message, tu le colles dans ton IA, et c’est branché. Elle cherche dans ta base avant de répondre et cite la source. Si la base ne sait pas, elle peut demander à Argoveil d’apprendre, si tu es d’accord. Elle ne peut jamais modifier ta base, et tu peux arrêter une demande.

<br>

## 🔒 Tes données

- Ta base (informations, sources, preuves), tes sujets, tes vidéos et tes questions restent sur ton ordinateur. Aucun compte, aucune clé.
- Les fichiers que tu ajoutes (Word, Excel, PowerPoint, PDF, texte, 10 Mo au plus) sont lus par l’IA du PC et restent chez toi.
- Dans **Mes sujets**, tu choisis : **Ma base + la base commune**, ou **Seulement ma base** (Argoveil ne contacte alors pas la base commune).
- Si tu partages à la base commune, seuls partent le fait, sa vidéo et sa source. Tes recherches, questions, documents et sujets n’y vont jamais.

<br>

## 🚀 Essayer

1. Ouvre la [page des versions](../../releases/latest), télécharge le fichier `.exe` (par exemple `Argoveil-x.y.z.exe`) et double-clique dessus.
2. Si Windows affiche un avertissement : **Informations complémentaires**, puis **Exécuter quand même**. Il apparaît car le programme n’est pas signé ; vérifie que le fichier vient bien de cette page.
3. Argoveil s’ouvre, t’explique tout, puis propose d’installer le moteur vidéo. Il choisit l’IA adaptée à ta carte.
4. Écris tes sujets. C’est parti.

Au premier démarrage, Argoveil te demande de choisir ta langue, Français ou English ; tu peux la changer dans Réglages.

Un écran de Windows ou de ton antivirus te fait peur ? Voir l’[aide à l’installation](docs/AIDE_INSTALLATION.md). Une coupure pendant le téléchargement ? Il reprend où il en était.

**Désinstaller :** désinstalle Argoveil depuis Windows ; il te demande s’il doit aussi effacer le moteur vidéo.

**Mises à jour :** Argoveil cherche tout seul une nouvelle version et te propose de l’installer en un clic. Voir le [suivi des versions](CHANGELOG.md).

## 🗺️ Où on en est

- [x] Analyse, tri, vérification, recherche de vidéos, pause pendant les jeux
- [x] Choix automatique de l’IA adaptée à ta machine
- [x] Ciel du savoir et recherche, par les mots et par le sens
- [x] Ton IA lit la base et peut demander une recherche
- [x] Questions sur n’importe quel sujet
- [x] Sujets en priorité ou en pause, actualité du jour
- [x] Un seul programme d’installation, mises à jour en un clic
- [x] Base commune sur invitation, avec faits revérifiés par d’autres personnes
- [ ] Base commune ouverte à tous
- [ ] Version légère pour petits PC sans carte graphique

[Feuille de route](docs/FEUILLE_DE_ROUTE.md) · [Fonctionnement technique](docs/TECHNIQUE.md) · [Le site en lecture seule](site/README.md)

## 💛 Soutenir le projet

Argoveil est gratuit et fait par une seule personne. Les dons ne sont pas encore ouverts : ils serviront à héberger la base commune et à signer le programme. Personne n’aura de fonction réservée. [Détails](docs/SOUTENIR.md).

<br>

<div align="center">

**Le nom** : Argos, le géant aux cent yeux de la mythologie grecque, et la veille.

Licence : [GPL-3.0](LICENSE). Tu peux utiliser, modifier et partager Argoveil ; une version modifiée que tu partages doit rester sous cette même licence, avec son code.<br>
Les parties venant d’autres projets sont dans [LICENCES_TIERCES.md](LICENCES_TIERCES.md).

</div>
