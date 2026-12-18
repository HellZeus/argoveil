# Site Argoveil (lecture seule)

**Quoi** : la constellation et la recherche, pour des personnes invitées. Elles regardent et cherchent ; elles ne peuvent rien changer.
**Pourquoi** : montrer la base à des amis sans ouvrir le logiciel ni l'ordinateur.

Le même dossier marche sous Windows et sous Linux (petit ordinateur à la maison, serveur loué). Il faut seulement Python 3.11 ou plus.

## Préparer le dossier (sur l'ordinateur qui a la base)
```
set FOUILLE_MOTS=chemin\mots_auteur.txt
python -I -X utf8 site\web.py preparer chemin\faits.jsonl chemin\dossier_du_site
```
Seuls les champs publics sortent (sujet, texte, statut, source, preuve, dates). Les notes de travail restent. Un fait qui contient un mot privé, un chemin, une adresse privée ou une clé est laissé de côté.
Pour mettre la base à jour : refaire la commande, puis recopier `donnees_site/faits.jsonl` et `donnees_site/ciel_places.json` (la place des étoiles). Le site les relit tout seul.

## Lancer
- Windows : double-clic sur `site\LANCER_SITE.cmd`.
- Serveur loué (Linux) : `chef/vps/installer_vps.sh` pose tout (voir `chef/vps/README.md`). À la main : le site tourne sous son propre compte **`argoveil-site`**, jamais sous `argoveil` (le compte du chef, qui garde les invitations et les clés). Créer le compte (`sudo useradd --system --home-dir /var/lib/argoveil-site --shell /usr/sbin/nologin argoveil-site`), ses dossiers (`/var/lib/argoveil-site/etat` en 700 : codes, clé de signature, avis ; `/var/lib/argoveil-echange` : son lot d'avis pour le chef), copier le dossier du site dans `/opt/argoveil/site_commune` (le chef y écrit `donnees_site`, le site le lit), puis installer `site/argoveil-site.service` (variables `SITE_ETAT` et `SITE_SORTIE`).

Seulement pour la maison : `python -I -X utf8 site/web.py maison`. Les ordinateurs du réseau local y viennent par `http://adresse-locale:8790` ; tout le reste est refusé. Le pare-feu doit laisser passer le port 8790 pour le réseau local seulement.

Avec `lancer`, le site n'écoute que sur l'ordinateur lui-même (`127.0.0.1:8790`). Sans porte devant lui, personne ne peut y venir de l'extérieur.

## La porte vers l'extérieur
| Porte | Pour qui | À savoir |
|---|---|---|
| Tailscale Funnel | à la maison | Adresse en https, rien à ouvrir dans le routeur, adresse de la maison cachée, rien à installer pour les invités. Il faut un compte. `tailscale funnel 8790` |
| Serveur HTTPS (Caddy, nginx) | serveur loué | Il faut un nom de domaine. Il renvoie vers `127.0.0.1:8790` et doit transmettre le nom du site (en-tête `Host`). |

## Inviter, retirer
```
python -I -X utf8 site/web.py inviter Prenom
python -I -X utf8 site/web.py retirer Prenom
python -I -X utf8 site/web.py liste
```
Un code par personne, montré une seule fois. Retirer un code ferme l'accès tout de suite, même si la personne est déjà entrée.

## Ce qui protège
- Sans code : la page d'entrée, et rien d'autre.
- Les codes ne sont pas gardés, seulement leur empreinte. Connexion de 30 jours, signée.
- Les visiteurs ne changent rien à la base. Seule écriture : leur avis « C’est juste » / « C’est faux » sur un fait en attente de la base commune, noté par le site et transmis au chef par lots (`votes.jsonl`, au plus 1 000 avis, seulement ceux dont le chef n'a pas encore accusé réception dans `donnees_site/votes_recus.json`). Le chef les range à part (`chef.py … votes`) : une **indication pour l'équipe**, qui ne valide ni ne rejette jamais un fait.
- Pas d’autre écriture, 60 recherches par minute et par personne, 64 connexions à la fois.
- Ne jamais copier `codes.json` ni `secret.txt` ailleurs.

## Limites
- Un ami peut donner son code à quelqu'un : `liste` montre la dernière entrée de chacun.
- Le site tourne avec les droits de la personne qui le lance. Sur un ordinateur qui sert à autre chose, un compte Windows à part est plus sûr.

**Annuler** : fermer la fenêtre du site, couper la porte (`tailscale funnel reset`), puis effacer le dossier.
