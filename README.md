<div align="center">

<img src="docs/images/banniere_fr.png" alt="Argoveil. La carte du ciel de tout ce que tu apprends en vidéo." width="100%">

Français | [English](README.en.md)

### Retrouve l’astuce exacte d’une vidéo, sa preuve sur le web et la minute où elle est montrée.

Gratuit, open source (GPL-3.0), sans compte, sur ton PC.

**[Télécharger (Windows)](../../releases/latest)** · [Comment ça marche](#comment-ça-marche) · [Installer](#installer) · [Tes données](#tes-données) · [Discuter](../../discussions)

</div>

## Une question, une étoile, une preuve

<img src="docs/images/constellation.png" alt="La base vue comme un ciel : une constellation par sujet, une étoile par information, et à droite l’information choisie avec le bouton pour voir le bon moment de la vidéo" width="100%">

*Chaque étoile est une information tirée d’une vidéo. Sa couleur et sa forme disent si elle est vérifiée. (Base d’exemple.)*

Argoveil regarde des vidéos à ta place (son, images, texte à l’écran), en relève les informations utiles, les compare à des pages web et les range dans ta base. Tu écris quelques mots : il te rend l’astuce, la phrase qui la prouve et le bouton pour ouvrir la vidéo à la bonne minute.

<img src="docs/images/recherche.png" alt="Une recherche affiche les informations trouvées, avec leur statut, leur preuve et la minute de la vidéo" width="100%">

## Comment ça marche

<img src="docs/images/etapes.svg" alt="1. Il regarde la vidéo. 2. Il relève ce qui sert à tes sujets. 3. Il vérifie avec une page web. 4. Il range une étoile dans ta base." width="100%">

**Tu écris tes sujets, avec tes mots.** Cuisine, jardin, montage vidéo… Il cherche, trie et vérifie seulement pour eux. Il travaille fenêtre ouverte, ou réduit près de l'horloge, et se met en pause quand tu lances un jeu.

| Statut | Ce que ça veut dire |
|---|---|
| ✔ **Vérifié** | Confirmé par une source officielle, ou par deux sources reconnues différentes |
| ◉ **Probable** | Une seule source, pas officielle |
| ▶ **Montré en vidéo** | On voit le geste à l’écran, à essayer soi-même |
| ▲ **En conflit** | Deux sources sérieuses se contredisent |
| ○ **Non vérifié** | Rien de solide trouvé, ou simple avis |

> [!IMPORTANT]
> **Il vérifie, mais il peut se tromper.** « Vérifié » veut dire que des sources ont été trouvées et sont montrées, pas que c’est certain. Ouvre la preuve avant de t’y fier. Pour une urgence, la santé ou le droit, passe par un professionnel.

## Pose-lui une question

<img src="docs/images/accueil.png" alt="L’accueil : une grande barre de recherche sous la coupole, le travail en cours et les chiffres de ta base" width="100%">

Si ta base ne sait pas, Argoveil te propose de chercher. Il lit plusieurs pages, les compare, et te pose jusqu’à trois questions seulement si ta réponse change son choix. Tu reçois une réponse, les autres solutions et les sources à ouvrir.

## Branche ton IA

Claude, Codex, Cursor ou une autre IA peut lire ta base avant de te répondre, et citer la source. Tu copies un message, tu le colles dans ton IA, et c’est branché. Elle ne modifie jamais ta base.

<details>
<summary>Voir comment relier ton IA (Réglages, « Relier mon IA »)</summary>

<img src="docs/images/mon-ia.png" alt="Relier mon IA : choisir son IA, copier un message, le coller" width="100%">

</details>

## Installer

1. Ouvre la [page des versions](../../releases/latest), télécharge `Argoveil-x.y.z.exe` et double-clique dessus.
2. Si Windows affiche un avertissement : **Informations complémentaires**, puis **Exécuter quand même**. Il apparaît car le programme n’est pas signé ; vérifie que le fichier vient bien de cette page.
3. Argoveil regarde ton PC, te propose la version qui lui va, puis te demande tes sujets.

| | Version complète | Version légère |
|---|---|---|
| Ce qu’elle fait | Regarde les vidéos, cherche, vérifie | Cherche et vérifie, sans regarder de vidéos |
| Système | Windows 11 | Windows 11 |
| Carte graphique | NVIDIA, 6 Go au moins, 8 Go conseillés ; ou AMD, 8 Go au moins (nouveau, plus lent) | Pas besoin |
| À télécharger | 11 à 18 Go (garde 25 Go libres) | 1,3 à 3,8 Go |

Avec un abonnement ChatGPT et l’application Codex, tu peux aussi laisser ChatGPT regarder les vidéos, même en version légère, dans la limite que tu choisis. Pas encore de version Mac ou Linux.

**Version d’essai :** elle peut encore avoir des défauts. Un écran de Windows ou de ton antivirus te fait peur ? Voir l’[aide à l’installation](docs/AIDE_INSTALLATION.md).

**Mises à jour :** Argoveil te prévient et s’installe en un clic ([suivi des versions](CHANGELOG.md)).

**Désinstaller :** depuis Windows ; il te demande s’il doit aussi effacer le moteur vidéo.

## Tes données

**Ce qui reste chez toi :** ta base, tes sujets, tes questions, et les documents que tu ajoutes (Word, Excel, PowerPoint, PDF, texte).

**Ce qui part sur internet :**
- Pour vérifier une information, son texte est envoyé à un moteur de recherche public (Keenable, et TinyFish si tu ajoutes sa clé). Dans **Demander conseil**, ce sont des recherches tirées de ta question : n’y mets ni nom ni adresse.
- Pour trouver des vidéos, quelques mots-clés partent sur YouTube et sur ce moteur.
- Si tu choisis ChatGPT ou branches une **IA en ligne**, elle reçoit ce que tu lui donnes à traiter.

**La base commune, seulement si tu la choisis :**
- **Garder chez moi** : rien n’est partagé, et tu ne lis pas la base commune.
- **Base commune** : tes faits vérifiés sont partagés tout seuls avec la page publique qui les prouve (et leur lien d’origine s’il vient d’un site connu, comme YouTube), ton PC aide à vérifier ceux des autres, et tu profites des leurs. Tes documents, tes sujets et tes questions n’y vont jamais. Dans Réglages, tu vois les faits partis et tu peux changer d’avis. Ton PC dit aussi sa version, s’il aide ou pourquoi il attend, et le type de panne s’il y en a une. Il envoie aussi ses durées de travail, ses blocages, le nombre de vidéos qu’il n’a pas su analyser, ses erreurs (leur type et l’endroit dans le code, jamais leur texte) et le genre de PC (carte graphique, mémoire, IA choisie) : une case des Réglages, cochée au départ, permet de refuser.

## Une idée, une question ?

- **Discuter, proposer une idée, demander de l’aide** : les [Discussions](../../discussions), en français ou en anglais.
- **Quelque chose ne marche pas** : dans Argoveil, **Réglages**, **Signaler un problème** (sans compte), ou un [ticket](../../issues/new/choose).
- **Une faille de sécurité** : en privé, comme expliqué dans [SECURITY.md](SECURITY.md).

## Où on en est

Argoveil est utilisable, et change souvent. En cours : une vérification plus précise, et des petits PC qui aident davantage.

[Feuille de route](docs/FEUILLE_DE_ROUTE.md) · [Fonctionnement technique](docs/TECHNIQUE.md) · [Soutenir le projet](docs/SOUTENIR.md)

<div align="center">

**Le nom** : Argos, le géant aux cent yeux de la mythologie grecque, et la veille.

Licence [GPL-3.0](LICENSE) : tu peux utiliser, modifier et partager Argoveil ; une version modifiée que tu partages garde cette licence, avec son code.<br>
Les parties venant d’autres projets sont dans [LICENCES_TIERCES.md](LICENCES_TIERCES.md).

</div>
