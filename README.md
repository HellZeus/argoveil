<div align="center">

<img src="docs/images/accueil.jpg" alt="Un observatoire la nuit : des points de lumière sortent d’un écran et forment des constellations" width="900">

<br><br>

<img src="docs/images/logo.png" alt="Logo d’Argoveil : un petit observatoire, un écran et quatre étoiles" width="112">

# Argoveil

### Il regarde les tutoriels pour toi, vérifie ce qu’ils disent, et le range dans ta base.

Sur ton ordinateur · Sans compte · Pendant que tu fais autre chose

**[Comment ça marche](#comment-ça-marche)** · **[Ton IA](#ton-ia-sen-sert)** · **[Tes données](#tes-données-restent-chez-toi)** · **[Essayer](#essayer)** · **[Où on en est](#où-on-en-est)**

</div>

> [!NOTE]
> **Version d’essai.** Le logiciel tourne, mais le moteur qui regarde les vidéos s’installe encore à part : voir [Essayer](#essayer).

<br>

## ✨ Pourquoi

Tu as vu la bonne astuce dans une vidéo. Mais laquelle ? À quelle minute ? Et était-ce vrai ?

Une vidéo peut se tromper, dater ou faire de la pub. Argoveil garde chaque information **avec sa source, la minute où elle est dite et la phrase qui la prouve**.

<table>
<tr>
<td width="33%" valign="top"><h3>🎬 Il regarde</h3>Le son, les images et le texte à l’écran. Tu donnes des vidéos, ou il en cherche pour tes sujets.</td>
<td width="33%" valign="top"><h3>🔎 Il vérifie</h3>Chaque information est comparée à des pages web. Pas de preuve, pas de « vérifié ».</td>
<td width="33%" valign="top"><h3>🌌 Il range</h3>Chaque information devient une étoile. Tu la retrouves en quelques mots.</td>
</tr>
<tr>
<td valign="top"><h3>🤖 Il aide ton IA</h3>Claude, Codex ou Cursor lit ta base avant de te répondre, et cite les sources.</td>
<td valign="top"><h3>🎮 Il s’efface</h3>Tu lances un jeu ? Il s’arrête, puis reprend au même endroit.</td>
<td valign="top"><h3>🏠 Il reste chez toi</h3>L’IA qui trie et vérifie tourne sur ta carte graphique. Ta base ne quitte pas ton ordinateur.</td>
</tr>
</table>

<br>

## 🔭 Comment ça marche

<img src="docs/images/etapes.svg" alt="1. Il regarde la vidéo. 2. Il relève ce qui sert à tes sujets. 3. Il vérifie avec une page web. 4. Il range une étoile dans ta base." width="900">

**Tu écris tes sujets, avec tes mots.** Cuisine, jardin, montage vidéo… Il cherche, trie et vérifie seulement pour eux. Tu peux en mettre un en priorité, ou en pause.

<img src="docs/images/mes-sujets.png" alt="La page Mes buts : un sujet, ce qu’on veut réussir, son ordre et l’actualité à suivre" width="900">

<br>

## 🌌 Ton savoir devient un ciel

<img src="docs/images/constellation.png" alt="La base vue comme un ciel : chaque étoile est une information, chaque constellation un sujet" width="900">

*Chaque étoile est une information, chaque constellation un sujet. (Base d’exemple.)*

Écris quelques mots : les étoiles qui en parlent s’allument. Clique sur l’une d’elles pour lire l’information, sa preuve, et ouvrir la vidéo au bon moment (YouTube).

<img src="docs/images/recherche.png" alt="Une recherche affiche les informations trouvées, avec leur statut et leur preuve" width="900">

Chaque information dit à quel point elle est sûre :

| Statut | Ce que ça veut dire |
|---|---|
| ✔ **Vérifié** | Confirmé par une source officielle, ou par deux sources reconnues différentes |
| ◉ **Probable** | Une seule source, pas officielle |
| ▶ **Montré en vidéo** | On voit le geste à l’écran, à essayer soi-même |
| ▲ **En conflit** | Deux sources sérieuses se contredisent |
| ○ **Non vérifié** | Rien de solide trouvé, ou simple avis |

<br>

## 🤖 Ton IA s’en sert

<img src="docs/images/mon-ia.png" alt="La page Mon IA : choisir son IA, copier un message, le coller" width="900">

Tu copies un message, tu le colles dans ton IA, et c’est branché. Ensuite :

1. Elle **cherche dans ta base** avant de répondre, et donne la source.
2. Si la base ne sait pas, elle peut **demander à Argoveil d’apprendre**, si tu es d’accord. Il cherche des vidéos, vérifie, et range la réponse.

Elle ne peut jamais modifier ta base. Tu vois ce qu’elle a cherché et demandé, et tu peux arrêter une demande.

<br>

## 🔒 Tes données restent chez toi

- Ta base, tes sujets et tes vidéos restent sur ton ordinateur. Aucun compte, aucune clé.
- Pour vérifier, le **texte de l’information** part vers un moteur de recherche public (Keenable). Pour l’actualité, ce sont les mots que tu as écrits.
- Si tu branches une IA en ligne, elle reçoit ta question et les informations trouvées.
- Une aide extérieure (Context7) peut indiquer la bonne page de documentation. Elle est **coupée au départ**.
- La base commune n’est **pas encore ouverte** : rien ne part vers elle.

<br>

## 🚀 Essayer

| Il te faut | |
|---|---|
| Système | Windows 11 |
| Carte graphique | NVIDIA, 8 Go de mémoire ou plus |
| Place libre | environ 15 Go pour les modèles d’IA |
| À part, pour l’instant | Python 3.11 ou plus, et [YT2MD](https://github.com/lfpoulain/yt2md) avec ses modèles : c’est lui qui regarde les vidéos |

1. Télécharge ce dossier (bouton vert **Code**, puis **Download ZIP**) et décompresse-le.
2. Double-clique sur `LANCER.vbs`.
3. La fenêtre t’explique tout, puis te demande tes choix.

Bientôt, un seul programme fera tout ça.

<br>

## 🗺️ Où on en est

- [x] Analyse, tri, vérification, recherche de vidéos, pause pendant les jeux
- [x] Essai automatique pour choisir l’IA adaptée à ta machine
- [x] Ciel du savoir et recherche, par les mots et par le sens
- [x] Ton IA lit la base et peut demander une recherche
- [x] Sujets en priorité ou en pause, actualité du jour
- [x] Anciennes versions gardées avec leur date, vieilles informations vérifiées de nouveau
- [ ] Un seul programme d’installation, moteur compris
- [ ] Base commune : chaque information sera validée par d’autres personnes avant d’être partagée

Pour aller plus loin : [feuille de route](docs/FEUILLE_DE_ROUTE.md) · [fonctionnement technique](docs/TECHNIQUE.md) · [le site en lecture seule](site/README.md)

<br>

<div align="center">

**Le nom** : Argos, le géant aux cent yeux de la mythologie grecque, et la veille.

Licence pas encore choisie : tous droits réservés pour l’instant.<br>
Les parties venant d’autres projets sont dans [LICENCES_TIERCES.md](LICENCES_TIERCES.md).

</div>
