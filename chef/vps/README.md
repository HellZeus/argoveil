# Base commune sur un serveur loué (Ubuntu 24.04)

**Quoi** : le chef de la base commune et le site des étoiles, sur un petit serveur loué (VPS), en https.
**Pourquoi** : ni l'adresse de la maison visible, ni un ordinateur de la maison allumé jour et nuit.

| Adresse | Qui | Va vers |
|---|---|---|
| `https://NOM/` | personnes invitées, avec leur code | site (127.0.0.1:8790) |
| `https://NOM/chef/…` | Argoveil des volontaires, avec leur invitation | chef (127.0.0.1:8773) |

Seuls 22 (SSH), 80 et 443 sont ouverts. Caddy obtient et renouvelle le certificat tout seul.

## Installer
```
sudo bash installer_vps.sh NOM_DU_SERVEUR VERSION DEPOT
```
`VERSION` : la version publiée à installer (ex. `v0.8.4`) ; `DEPOT` : l'adresse du dépôt GitHub d'Argoveil.
Il installe python3, git, caddy, ufw, sqlite3, puis crée l'utilisateur `argoveil`. Il récupère le code de la version demandée depuis GitHub et lance le test du chef. Il crée les services `argoveil-chef`, `argoveil-site`, `argoveil-site-maj.timer` (chaque heure) et le `Caddyfile`, puis il ouvre le pare-feu.

## Déménager une base existante
1. Sur l'ancien ordinateur : faire une copie propre de la base pendant que le chef tourne :
   `python -I -c "import sqlite3; sqlite3.connect('chef.sqlite').backup(sqlite3.connect('chef_pour_vps.sqlite'))"`
2. L'envoyer sur le serveur (`scp`), avec le fichier des mots privés pour la fouille du site.
3. Sur le serveur :
   ```
   sudo systemctl stop argoveil-chef
   sudo install -o argoveil -g argoveil -m 600 chef_pour_vps.sqlite /var/lib/argoveil/chef/chef.sqlite
   sudo install -o argoveil -g argoveil -m 600 mots_prives.txt /var/lib/argoveil/mots_prives.txt
   echo 'ALIAS=nom_sur_le_site=volontaire' | sudo tee /var/lib/argoveil/site.env   # la personne qui a partagé les faits
   sudo systemctl start argoveil-chef argoveil-site-maj
   sudo systemctl start argoveil-site argoveil-site-maj.timer
   ```
4. Effacer les copies envoyées dans le dossier de la personne (`chef_pour_vps.sqlite`, `mots_prives.txt`).

Les codes du site (`codes.json`, `secret.txt`) ne déménagent jamais : on en crée de nouveaux.

## Inviter
- Site : `sudo -u argoveil python3 -I /opt/argoveil/site_commune/site/web.py inviter PRENOM` : le code s'affiche une seule fois.
- Volontaire avec Argoveil : `sudo -u argoveil python3 -I /opt/argoveil/code/chef/chef.py /var/lib/argoveil/chef inviter NOM https://NOM_DU_SERVEUR/chef`. L'invitation est écrite dans `/var/lib/argoveil/chef/invitations/NOM.json` : à donner seulement à cette personne, puis l'effacer.
- Un volontaire déjà invité ailleurs garde sa clé : il change seulement l'adresse (`https://NOM_DU_SERVEUR/chef`).

## Limites
- Lecture publique : 30 demandes par minute et par adresse internet (au-delà : 429, Argoveil réessaie plus tard).
- Envois : 300 faits par jour et par invitation. Pour en accorder plus : `sudo -u argoveil python3 -I /opt/argoveil/code/chef/chef.py /var/lib/argoveil/chef limite NOM N`. Les faits au-delà restent sur le PC et repartent le lendemain.
- Connexions : 64 à la fois au plus ; 20 clés fausses par minute et par adresse, puis 429 pendant une minute ; lecture publique plafonnée à 600 demandes par minute pour tout le monde.
- Rôle limité : `chef.py /var/lib/argoveil/chef role NOM verifier` (vérifier seulement, jamais proposer) ou `role NOM tout`.

## Protections du serveur (17/12/2026)
- Caddy : API d'administration sur un fichier (`admin unix//var/lib/caddy/admin.sock`), délais (en-têtes 10 s, corps 30 s), envois de 2 Mo au plus, en-têtes de 16 Ko au plus.
- Le site public ne peut pas lire `/var/lib/argoveil` (`InaccessiblePaths`, fichier `argoveil-site.service.d/isolement.conf`).
- SSH : clé seulement, sans root, sans X11 ; fail2ban.
- Vérificateur automatique (facultatif) : voir `verificateur/README.md`.

## Mettre à jour
`cd /opt/argoveil/code && sudo git fetch --depth 1 origin tag vX.Y.Z && sudo git checkout vX.Y.Z`, puis `sudo systemctl restart argoveil-chef argoveil-site-maj argoveil-site`.

## Vérifier
`systemctl status argoveil-chef argoveil-site caddy`. `curl -sI https://NOM/` doit répondre 200, `curl -s -o /dev/null -w '%{http_code}' -X POST https://NOM/chef/etat` doit répondre 401, et `curl -s -o /dev/null -w '%{http_code}' https://NOM/ciel` aussi 401.

## Annuler
`sudo systemctl disable --now argoveil-chef argoveil-site argoveil-site-maj.timer`, puis supprimer les quatre fichiers `/etc/systemd/system/argoveil-*` et remettre `/etc/caddy/Caddyfile` d'origine. `/var/lib/argoveil` contient la base : la sauvegarder avant de l'effacer.
