# Feuille de route

## 1. Utilisable seul
- Fait : chercher dans sa base depuis la fenêtre (onglet « Savoir »), avec la source et la preuve.
- Fait : recherche par le sens, en plus des mots (doublons, longues pages, questions, onglet « Savoir » et connecteur). Reste : préparer la base sans grande carte graphique.
- Fait : lecteur de PDF fourni avec le logiciel (pypdfium2). Reste : les PDF faits d'images.
- Fait : projets GitHub vus dans les vidéos d'une question, confirmés et expliqués (texte seulement, rien n'est lancé).
- [x] Essai complet sur une vraie vidéo, du lien aux faits vérifiés (15/12/2026).
- [x] Moteur qui plante : 3 essais, puis la vidéo en cause va dans « erreurs » ; si aucune n'est en cause, la file est gardée et un essai est refait toutes les 30 min.
- Fait : sujets libres, en priorité ou en pause, actualité du jour, et demandes venant de l'IA (16/12/2026).

## 2. Facile à installer
- Fait : un seul installateur, qui met aussi en place l'IA locale et le lecteur de vidéos (16/12/2026). Reste : l'essayer sur le PC d'un ami.
- Fait : avis de mise à jour et téléchargement contrôlé (16/12/2026). Publié depuis la 0.6 ; depuis la 0.8.8, notification Windows et installation en un clic.
- Fait : constellation de la base, et site en lecture seule pour des invités (16/12/2026).
- Choix du disque, mesure de la machine, puis choix du modèle selon des essais réels.
- Fait : connecteur en lecture seule pour que l'IA de la personne lise sa base (16/12/2026, page « Mon IA »). Reste : l'avancement.

## 3. Base commune (inscription automatique depuis la 0.9.0)
Deux bases : **validée** (pour tout le monde) et **à valider** (à part, bien marquée).

**Règle (0.9.0) : pas d'accès sans la faire grandir.** Au premier lancement, la personne choisit (et peut changer dans Réglages) :
- **Garder chez moi** : sa base grandit chez elle, rien n'est partagé, pas d'accès à la base commune.
- **Base commune** : Argoveil s'inscrit tout seul et reçoit une clé. Il lit la base commune avec cette clé (plus aucune lecture sans clé), partage tout seul les faits vérifiés qu'il trouve (jamais les documents ; les faits qui contiennent une donnée privée restent sur le PC : e-mail, chemin personnel, nom du compte Windows ou du PC, mots de `mots_prives.txt`) et aide à vérifier, une tâche sur deux quand il y a du travail, fenêtre ouverte.

**Confiance (0.9.0)** : une clé inscrite toute seule ne valide ni n'écarte jamais un fait ; il faut au moins un avis d'une clé de confiance (invitation du propriétaire ou vérificateur du serveur). Plusieurs clés inscrites d'un même groupe d'adresses comptent pour une seule voix. **Audit du 18/12** : la preuve de la personne qui propose un fait et celles des clés inscrites ne comptent jamais pour valider (leur avis reste une opinion) ; un fait n'est validé que si un avis de confiance, qui n'est pas celui de l'auteur, apporte sa propre preuve : une autre page et une autre phrase que celles de l'auteur, et une phrase qui reprend les chiffres, les noms de commandes et de réglages du fait. Sinon il attend, puis va à l'équipe.

**Perte d'accès (codée en 0.9.0)** : une clé inscrite qui n'a donné aucun avis complet (pour ou contre) ni proposé aucun fait accepté pendant 30 jours, alors que des tâches compatibles avec son profil existaient, est retirée ; le PC peut se réinscrire. Le compteur est tenu par le serveur : il démarre dès qu'un travail compatible existe, même si la clé ne fait que lire ; une tâche rendue ou une réponse vide ne le remet pas à zéro.

1. Ce qui part : l'information, sa source et la phrase qui la prouve (avant la 0.9.0, la personne cochait chaque fait).
2. Le serveur contrôle que la phrase est dans la page, que les chiffres sont les mêmes et que ce n'est pas un doublon.
3. D'autres personnes vérifient chacune de leur côté, sans voir la réponse des autres.

| Cas | Pour valider |
|---|---|
| Source officielle et phrase retrouvée | 2 personnes de confiance, chacune avec sa preuve, dont une officielle (la preuve de la personne qui partage ne compte plus pour valider depuis la 0.9.0) |
| Autre source | 3 personnes de confiance avec preuve, dont les deux dernières apportent 2 sources différentes |
| Avis contraires | 1 personne de plus, puis l'équipe |
| « C'est juste » sur le site, sans preuve (depuis la 0.8.9) | ne valide jamais seul : avec une preuve officielle, l'équipe relit |

Depuis la 0.8.9, une preuve dont la page finit sur un autre site est refusée (on ne peut plus faire passer une page quelconque pour officielle).

- [x] Chef d'orchestre, première étape : une tâche part, revient, est contrôlée (15/12/2026, voir `chef/README.md`). Validation par d'autres personnes, pièges et décisions de l'équipe : faits aussi. La base commune est en service, avec les vidéos partagées et la vérification par l'IA des volontaires.

On ne valide jamais ses propres informations. Valider celles des autres compte comme une contribution.

À régler : le chef contrôle que la citation existe dans la page et qu'elle reprend les chiffres, les noms de commandes et de réglages du fait, pas qu'elle parle bien du fait. Un fait sans chiffre ni nom de commande n'est donc recoupé que par les avis de confiance. Pistes : une relecture par l'IA locale du chef, ou un Gardien pour ces faits.

## 4. Aussi précis que ChatGPT, et plus léger (19/12/2026)
- **But** : sans quota ChatGPT, Qwen prend le relais (déjà fait avec le réglage « ChatGPT + Qwen ») ; il doit devenir aussi précis qu'Astra, ou être remplacé par un autre modèle local qui l'est.
- **Comment on le saura** : mêmes vidéos et mêmes 50 preuves données aux deux ; on compte les faits utiles trouvés, les faits faux, le temps, la mémoire et la carte graphique utilisées. Un modèle ne remplace Qwen que s'il fait au moins aussi bien qu'Astra.
- **Petits PC (fait, 0.9.30)** : au processeur, les mots gardent d'abord 24 morceaux de la page, puis le modèle de sens choisit. Sur 141 vraies preuves, le bon passage est gardé 132 fois, contre 133 en lisant tout ; sur 6 longues pages, 200 s au lieu de 502.
- **Piste suivante** : un petit PC cherche et trie les pages, un PC plus fort juge la preuve.

## Décidé
- **Nom** (17/12/2026) : on garde « Argoveil ». Registre mondial des marques (WIPO) : trois anciens dépôts du même mot, en chimie, tous expirés ; aucun dépôt en cours.
- **Licence** (17/12/2026) : GPL-3.0 (fichier `LICENSE`). Le dépôt devient public.
- **Langues** : français et anglais.
- **Hébergement de la base commune** : un serveur loué, en service.
