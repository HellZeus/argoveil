# Chef d'orchestre

**Quoi** : un programme qui tient la liste des faits à vérifier et en donne un à la fois à chaque ordinateur volontaire. Il contrôle la réponse, puis fait refaire la recherche par d'autres personnes avant de valider le fait. Il n'utilise pas d'IA et n'a pas besoin de carte graphique.

**Pourquoi** : une petite machine toujours allumée distribue, les ordinateurs avec une carte graphique font le travail.

**État** : distribution et validation faites. Ça marche en ligne de commande. Rien n'est relié à la fenêtre d'Argoveil.

## Essayer
Remplacer `DOSSIER` par un dossier vide, hors du logiciel.

1. Ajouter des faits : `python chef/chef.py DOSSIER importer faits.jsonl`. Chaque fait passe le même contrôle que `/proposer` : une preuve de page (adresse + citation) d'un site connu et publié (Modrinth, Hangar : fiche publique), dont la citation contient le texte ; sinon il n'est pas importé. Les faits acceptés entrent en quarantaine (`a_relire_source`, sujet vidé, source réduite à son adresse reconstruite) : le chef relit lui-même la page et y retrouve la citation avant tout prêt ou publication. La commande dit combien sont refusés (« N fait(s) ajouté(s) … sur M, K refusé(s) »). Les faits déjà importés ne sont pas touchés.
2. Inviter un volontaire : `python chef/chef.py DOSSIER inviter salon`
3. Démarrer : `python chef/chef.py DOSSIER servir`
4. Chez le volontaire : copier `DOSSIER/invitations/salon.json` dans son dossier de données sous le nom `chef.json`, puis `python cycle/volontaire.py faire 5`
   (variables `CYCLE_DONNEES`, `CYCLE_REGLAGES` et `CYCLE_YT2MD`, comme pour le cycle)
5. Voir l'avancement : `python chef/chef.py DOSSIER etat`

Le fichier d'invitation contient la clé du volontaire : ne le donner qu'à cette personne. `retirer salon` la coupe.

## Validation par d'autres personnes
Le même fait est donné à une autre personne, qui refait la recherche. Rien ne lui dit que quelqu'un a déjà répondu. On ne reçoit jamais deux fois le même fait.

| Avis reçus | Suite |
|---|---|
| 2 personnes de confiance ont chacune leur preuve, dont au moins une source officielle | validé |
| 3 personnes de confiance ont une preuve, et les deux dernières apportent 2 sites différents | validé |
| Une contradiction est signalée | 1 personne de plus, puis l'équipe tranche |
| 2 personnes ne trouvent rien, aucune n'a de preuve | arrêté, « sans preuve » |
| 5 avis sans conclusion | l'équipe tranche |

« Validé » et le statut sont deux choses : un fait validé par 3 personnes avec des sources moyennes reste « Probable ».

**Propriétaire de la base** (réglage absent au départ : rien ne change). Pour ses propres faits, sa preuve, relue par le chef, compte :
- `python chef/chef.py DOSSIER proprietaire NOM oui` : une source officielle suffit, sauf contradiction prouvée ; une autre source compte pour une voix, il en faut une seconde d'une clé de confiance, avec un autre site. La doc d'un outil (Claude, NVIDIA, llama.cpp…) compte comme officielle si le fait est une phrase exacte de la page. Reformulé ou traduit, il faut qu'une autre clé de confiance avec un modèle fort ait relu la phrase et y trouve tout le fait (`/relire`, une seule relecture par fait, jamais une note de version).
- `python chef/chef.py DOSSIER confiance m-… oui` : un PC inscrit tout seul devient une clé de confiance. À faire seulement pour ses propres PC.
- `python chef/chef.py DOSSIER rejuger` : juge de nouveau les faits en attente avec les avis déjà là.
- Annuler : les mêmes commandes avec `non`. Les faits déjà validés le restent.
- Limite : le chef vérifie que la phrase est dans la page et reprend les chiffres et les noms du fait, pas qu'elle a exactement le même sens.

**Annoncer une mise à jour** (à faire une fois la version publiée sur GitHub) :
- `python chef/chef.py DOSSIER annoncer 0.9.24` : les Argoveil connectés à la base commune vont la chercher tout de suite. Le serveur donne seulement le numéro ; le fichier vient toujours de GitHub, avec son contrôle.
- Annuler : `annoncer` avec l'ancien numéro.

- Voir les faits à trancher : `python chef/chef.py DOSSIER a_trancher`
- Décider : `python chef/chef.py DOSSIER trancher 12 valide` (ou `refuse`)
- Écrire les deux bases, sans nom de volontaire : `python chef/chef.py DOSSIER exporter` (`validee.jsonl` et `a_valider.jsonl`)
- Recontrôler les vieux faits validés (éteint par défaut) : `python chef/chef.py DOSSIER recontrole oui` (ou `non` ; sans mot : état, nombre à revoir, faits à recontrôler). Le chef relit seul les pages de preuve, sans IA, et ne retire jamais rien.
- Ajouter des pièges : `python chef/chef.py DOSSIER pieges faux.jsonl`. Ce sont des faits **faux exprès**. Une tâche sur dix en est un, jamais deux fois le même pour une personne, et ils ne sont jamais rangés dans une base.
- `etat` montre par volontaire les preuves inventées et les pièges ratés. Rien n'est automatique : l'équipe décide de `retirer` quelqu'un. Ses avis ne comptent alors plus pour les faits pas encore validés ; ceux déjà validés ne changent pas.

## Site de la base commune
`chef\site_commune.cmd DONNEES_DU_CHEF DOSSIER_DU_SITE FICHIER_DES_MOTS` : faits validés et en attente (marqués « En attente de validation »), avec leur catégorie, copiés dans le dossier du site. À lancer chaque heure par une tâche planifiée ; le site (`site/web.py maison`, voir `site/README.md`) relit ses fichiers tout seul. Les faits importés avant la 0.8.1 reçoivent leur catégorie par `chef.py DOSSIER ranger faits.jsonl`.

## Ce qui est garanti
- Une tâche n'est jamais donnée à deux personnes en même temps. Sans réponse au bout de 30 minutes, elle repart.
- Une réponse envoyée deux fois compte une fois. Une réponse trop tardive est refusée.
- Le chef peut être coupé net : tout est dans `chef.sqlite`, rien n'est perdu.
- Le chef relit lui-même la page : la phrase citée et les chiffres du fait doivent y être. Il calcule lui-même le statut, celui du volontaire est ignoré.
- Il n'ouvre que des pages web publiques, jamais une machine du réseau de la maison.
- Après 6 distributions sans résultat (et au moins 3 réseaux différents qui l'ont rendue), la tâche passe à l'équipe (« equipe ») : plus jamais d'abandon automatique ; `relancer` la remet en file.

Depuis la 0.9.0, « une preuve » ne compte que si elle vient d'une clé de confiance (invitation du propriétaire, vérificateur du serveur) qui n'est pas l'auteur du fait, avec une page et une phrase différentes de celles de l'auteur, et si sa phrase reprend les chiffres, les commandes (`/plugins`) et les réglages (`server.properties`) du fait. Les preuves de l'auteur et des clés inscrites (`m-…`) restent des opinions : elles ne valident jamais. Un fait qui a seulement des opinions, ou une preuve hors sujet, va à l'équipe.

## Ce qui manque
- Le chef ne comprend pas le sens : une vraie phrase de la page qui reprend les chiffres et les noms du fait, mais qui ne le prouve pas, passe encore son contrôle (un fait sans chiffre ni nom de commande n'est recoupé que par les autres personnes). Les autres personnes et les pièges réduisent ce risque, sans le supprimer : si tout le monde utilise la même IA, tout le monde peut faire la même erreur.
- Une personne avec deux invitations compterait pour deux : une seule invitation par personne.
- Avec un seul volontaire de confiance, rien n'est jamais validé : il en faut 2 si la source est officielle, sinon 3 (sauf pour les faits du propriétaire, voir plus haut).
- Il distribue des faits, pas encore des vidéos.
- Les PDF cités comme preuve ne sont pas relus : ils ne comptent pas.
- Hors de la maison, il faut une adresse en `https` : le chef ne la fournit pas. Ne pas l'ouvrir directement sur Internet.

## Tests
`python -I chef/chef.py test` et `python -I cycle/volontaire.py test` (ni IA, ni carte graphique).

## Annuler
Seulement la validation : remettre `chef.avant_validation_20261215.py`, `volontaire.avant_validation_20261215.py` et `README.avant_validation_20261215.md` à la place, et repartir d'un DOSSIER vide ou de sa copie d'avant.
Tout :
Supprimer le dossier `chef`, et `DOSSIER`. Aucun autre fichier du logiciel n'a été modifié, sauf une ligne dans `docs/FEUILLE_DE_ROUTE.md`.
