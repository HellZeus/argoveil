# Argoveil

> **Prototype, dépôt privé.** Utilisable pour essayer, pas encore prêt à être partagé.

Un logiciel qui apprend à ta place pendant que ton ordinateur ne sert pas. Il regarde des vidéos de tutoriels, en tire des informations précises, **vérifie si elles sont vraies**, puis les range dans une base.

Le nom vient d'Argos, le géant aux cent yeux de la mythologie grecque, et de la veille.

## Pourquoi
Une vidéo de tutoriel peut se tromper, dater ou faire de la pub. Retrouver plus tard « la commande vue dans une vidéo » est presque impossible. Ici, chaque information garde sa source, la phrase qui la prouve et un statut clair.

| Statut | Ce que ça veut dire |
|---|---|
| Vérifié | Confirmé par une source officielle, ou par deux sources reconnues différentes |
| Probable | Une seule source, pas officielle |
| Montré en vidéo | On voit le geste à l'écran, à essayer soi-même |
| En conflit | Deux sources sérieuses se contredisent |
| Non vérifié | Rien de solide trouvé, ou simple avis |

## Comment ça marche
1. **Regarder** : le son est transcrit, les images sont décrites, et le texte à l'écran et la description de la vidéo sont lus.
2. **Trier** : une IA installée sur ton ordinateur relève seulement ce qui sert à tes buts.
3. **Vérifier** : elle cherche des pages web et doit recopier la phrase exacte qui prouve l'information. Sans preuve, pas de « Vérifié ».
4. **Compléter** : les mots jamais expliqués dans les vidéos sont cherchés dans des pages web et des PDF.
5. **Recommencer** : de nouvelles vidéos courtes sont proposées selon tes buts.

Tout se met en pause dès que tu lances un jeu, puis reprend au même endroit.

## Tes données
- L'IA tourne sur ton ordinateur. Ta base, tes buts et tes vidéos y restent.
- Pour vérifier, le texte de l'information est envoyé à un moteur de recherche public (Keenable).
- Aucun compte, aucune clé et aucune donnée de l'auteur ne sont dans le logiciel.

## Essayer
Il faut Windows, une carte NVIDIA (8 Go conseillés), Python 3.11 ou plus et [YT2MD](https://github.com/lfpoulain/yt2md) avec ses modèles.
Double-clic sur `LANCER.vbs` : une fenêtre s'ouvre avec un petit tuto, puis tes choix.

## Où on en est
- [x] Analyse, tri, vérification, pages web, recherche de vidéos
- [x] Pause pendant les jeux et reprise
- [x] Banc d'essai qui choisit l'IA adaptée à la machine
- [x] Recherche dans la base depuis la fenêtre, par les mots, avec la source et la preuve
- [ ] Recherche par le sens
- [ ] Installateur unique
- [ ] Base commune : chaque information est validée par d'autres personnes avant d'être partagée

Le détail est dans [la feuille de route](docs/FEUILLE_DE_ROUTE.md) et [le fonctionnement technique](docs/TECHNIQUE.md).

## Licence
Pas encore choisie : tous droits réservés pour l'instant. Les parties venant d'autres projets sont dans [LICENCES_TIERCES.md](LICENCES_TIERCES.md).
