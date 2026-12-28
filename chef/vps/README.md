# Base commune sur un serveur loué (Ubuntu 24.04)

**Quoi** : le chef de la base commune et le site des étoiles, sur un petit serveur loué (VPS), en https.
**Pourquoi** : ni l'adresse de la maison visible, ni un ordinateur de la maison allumé jour et nuit.

| Adresse | Qui | Va vers |
|---|---|---|
| `https://NOM/` | personnes invitées, avec leur code | site (127.0.0.1:8790, compte `argoveil-site`) |
| `https://NOM/chef/…` | Argoveil des volontaires, avec leur clé | chef (127.0.0.1:8773, compte `argoveil`), Caddy y joint un en-tête secret (voir « Ce que pose l'installateur ») |

Ouverts : 80 et 443 pour tous ; 22 (SSH) seulement depuis `ADMIN_IP` (voir plus bas). Caddy obtient et renouvelle le certificat tout seul.

## Deux comptes séparés (0.9.0)
| Compte | Possède | Ne peut pas lire |
|---|---|---|
| `argoveil` (le chef) | `/var/lib/argoveil` (base `chef.sqlite`, `sel.txt`, `invitations/`, clés), `/opt/argoveil/site_commune` | `/var/lib/argoveil-site` |
| `argoveil-site` (le site) | `/var/lib/argoveil-site/etat` (codes, clé de signature, avis), `/var/lib/argoveil-echange` | `/var/lib/argoveil`, `/var/lib/argoveil-verif`, `/var/backups`, `/root` ; aucune connexion vers internet |

Les deux ne s'échangent que des fichiers :
- chef → site : `/opt/argoveil/site_commune/donnees_site` (faits, catégories, ciel) ; le site le lit, ne l'écrit jamais.
- site → chef : `/var/lib/argoveil-echange/votes.jsonl` (les avis « C'est juste / C'est faux ») : un **lot** de 1 000 avis au plus, chaque avis avec un numéro `seq`. Le chef le relit chaque heure, vérifie chaque ligne (une ligne mal formée est sautée seule, JSON trop imbriqué compris ; fichier ordinaire, 8 Mo au plus, 50 000 lignes au plus, 30 nouveaux votants au plus par lecture), puis écrit l'**accusé de réception** `donnees_site/votes_recus.json` (`{"seq": N}`) : le site ne dépose ensuite que les avis plus récents. Si le fichier de votes est mauvais, `site_commune.sh` le dit et continue (le site est quand même mis à jour).
- **Les avis du site ne sont qu'une indication pour l'équipe.** Ils sont gardés à part dans la base (table `votes_site`), ne sont jamais « de confiance », ne comptent jamais dans la validation ni dans le rejet d'un fait, et aucun nom du site n'est rattaché à une invitation ou à une clé (plus d'alias). Un site compromis ne peut donc rien décider ; `chef.py DOSSIER a_trancher` montre, pour chaque fait, combien d'avis « pour » et « contre » il a reçus du site (sans noms).

## Installer
```
sudo ADMIN_IP=TON_ADRESSE bash installer_vps.sh NOM_DU_SERVEUR VERSION DEPOT
```
`VERSION` : la version publiée à installer (ex. `v0.9.0`) ; `DEPOT` : l'adresse du dépôt GitHub d'Argoveil ; `ADMIN_IP` : l'adresse (ou le réseau, `203.0.113.0/24`) depuis laquelle tu te connectes en SSH (`echo $SSH_CLIENT` la donne). Si ta connexion actuelle n'en fait pas partie, l'installateur s'arrête sans rien changer pour ne pas te fermer la porte.
**Sans `ADMIN_IP`**, SSH reste ouvert à tout internet (comme avant) et l'installateur l'écrit en toutes lettres.

Il installe python3, python3-numpy (pour le ciel du site), git, caddy, ufw, sqlite3, fail2ban, puis crée les comptes `argoveil` et `argoveil-site` et leurs dossiers. Il récupère le code de la version demandée depuis GitHub et lance le test du chef. Il crée les services `argoveil-chef`, `argoveil-site`, `argoveil-site-maj.timer` (chaque heure) et le `Caddyfile`, puis règle le pare-feu et SSH.
Chaque fichier de réglage qu'il remplace est d'abord copié en `….avant_installation` (la première copie est gardée, une relance ne l'écrase pas).

### Ce que pose l'installateur
- **Caddy** : administration coupée (`admin off` : ni port 2019, ni socket ; l'installateur et le guide utilisent `systemctl restart caddy`, jamais `reload`) ; délais : en-têtes 10 s, corps 30 s, réponse 30 s, connexion inactive 2 min ; en-têtes de 16 Ko au plus ; corps de 128 Ko au plus ; au plus 48 connexions de Caddy vers le chef et 48 vers le site (ils ont chacun 64 places : des requêtes lentes passées par Caddy ne les remplissent jamais toutes ; il en reste 16 pour les clés de confiance qui se connectent directement, comme le vérificateur).
- **Secret Caddy → chef** : l'installateur crée une fois `/etc/caddy/argoveil_proxy.secret` (`root:caddy`, 0640) et `/etc/caddy/argoveil_proxy.caddy` (même droits, repris par `import` dans le Caddyfile : `header_up X-Argoveil-Proxy …` sur la route du chef). Le chef reçoit le secret de systemd (`LoadCredential`, lu par root) ; le compte du site ne le lit pas. **Le chef ne croit `X-Forwarded-For` que si l'en-tête secret est juste** (comparaison en temps constant) ; sinon l'adresse est celle de la connexion, c'est-à-dire `127.0.0.1`, qui n'a aucun privilège : tous ceux qui s'y présentent (le site compromis compris) forment un seul groupe réseau, avec ses 3 inscriptions par jour et ses plafonds. Le chef ne démarre pas si le fichier du secret est illisible ou trop court.
- **Services** : `NoNewPrivileges`, système en lecture seule, `PrivateTmp`, `PrivateDevices`, mémoire et nombre de fils plafonnés. Le site n'a aucune connexion vers l'extérieur (`IPAddressDeny=any`, seule la boucle locale est permise) et ne voit pas `/var/lib/argoveil`.
- **SSH** (`/etc/ssh/sshd_config.d/00-argoveil.conf`) : pas de mot de passe, pas de connexion root, pas de X11 ; posé seulement si le compte qui lance `sudo` a déjà une clé dans `~/.ssh/authorized_keys` (sinon un avertissement, rien n'est coupé) ; vérifié par `sshd -t` avant le rechargement. `fail2ban` écarte ceux qui échouent souvent sur SSH.
- **Pare-feu (ufw)** : 80 et 443 ; 22 seulement depuis `ADMIN_IP`.
- Pas de limite de connexions par adresse dans Caddy lui-même (elle demande un module en plus) : la limite est dans le chef et le site, par clé, par adresse et pour tous (voir « Limites »).

## Migration d'un serveur déjà installé (0.8.9 → 0.9.0)
À faire en une fois, avec `sudo`, une quinzaine de minutes ; le chef est arrêté pendant ce temps (les PC réessaient plus tard). Tout est réversible : « Revenir en arrière » plus bas. Remplace `NOM_DU_SERVEUR`, `PROPRIETAIRE` et `TON_ADRESSE` (ta connexion actuelle : `echo $SSH_CLIENT`).

**1. Tout arrêter et tout copier, avant de toucher à quoi que ce soit**
```
sudo systemctl stop argoveil-site-maj.timer argoveil-site-maj argoveil-site argoveil-chef
sudo install -d -m 700 /root/avant_0.9.0
sudo cp -a /var/lib/argoveil /root/avant_0.9.0/var_lib_argoveil
sudo cp -a /opt/argoveil/site_commune/donnees_site /root/avant_0.9.0/donnees_site
sudo cp -a /etc/caddy /root/avant_0.9.0/caddy
sudo cp -a /etc/systemd/system /root/avant_0.9.0/systemd
sudo cp -a /etc/ssh/sshd_config.d /root/avant_0.9.0/sshd_config.d
sudo git -C /opt/argoveil/code rev-parse HEAD | sudo tee /root/avant_0.9.0/code_commit.txt
sudo ufw status numbered | sudo tee /root/avant_0.9.0/ufw.txt
sudo ls /root/avant_0.9.0 /root/avant_0.9.0/var_lib_argoveil/chef
```
Le dernier `ls` doit montrer `chef.sqlite`, `sel.txt` et les 7 copies ; sinon, on s'arrête là.

**2. Le nouveau code, et son test**
```
cd /opt/argoveil/code && sudo git fetch --depth 1 origin tag v0.9.0 && sudo git checkout v0.9.0
sudo -u argoveil python3 -I -X utf8 /opt/argoveil/code/chef/chef.py test
```
Le test finit par `test ok`.

**3. Le compte du site, et ses secrets qui changent de compte**
```
id argoveil-site >/dev/null 2>&1 || sudo useradd --system --home-dir /var/lib/argoveil-site --shell /usr/sbin/nologin argoveil-site
sudo install -d -o argoveil-site -g argoveil-site -m 700 /var/lib/argoveil-site /var/lib/argoveil-site/etat
sudo install -d -o argoveil-site -g argoveil -m 2750 /var/lib/argoveil-echange   # groupe argoveil : le chef doit pouvoir lire les avis du site
D=/opt/argoveil/site_commune/donnees_site
for f in codes.json secret.txt venues.jsonl votes.sqlite votes.sqlite-wal votes.sqlite-shm; do if sudo test -e "$D/$f"; then sudo mv "$D/$f" /var/lib/argoveil-site/etat/; fi; done
# l'ancien journal des avis va dans le dossier d'ÉTAT du site : au premier démarrage, le site l'importe dans sa base (votes.sqlite) puis écrit son lot dans /var/lib/argoveil-echange.
# Ne pas le mettre dans /var/lib/argoveil-echange : le site ne l'y lit pas, et son premier avis l'écraserait.
if sudo test -e "$D/votes.jsonl"; then sudo mv "$D/votes.jsonl" /var/lib/argoveil-site/etat/votes.jsonl; fi
sudo chown -R argoveil-site:argoveil-site /var/lib/argoveil-site
sudo ls -l /var/lib/argoveil-site/etat /var/lib/argoveil-echange
```
Les invités du site gardent leur code (leurs fichiers ont été déplacés, pas recréés). L'ancien `votes.jsonl` doit se trouver dans `/var/lib/argoveil-site/etat/` **avant** le premier démarrage du site (étape 5) ; s'il n'y a pas de `votes.sqlite` à ce moment-là, le site l'importe (le dernier avis de chaque personne et de chaque fait est gardé, les lignes abîmées sont sautées).

**4. Le nouvel installateur (comptes, services, Caddy, pare-feu, SSH)**
```
sudo ADMIN_IP=TON_ADRESSE bash /opt/argoveil/code/chef/vps/installer_vps.sh NOM_DU_SERVEUR v0.9.0 https://github.com/PROPRIETAIRE/argoveil
sudo mv /etc/systemd/system/argoveil-site.service.d /root/avant_0.9.0/argoveil-site.service.d.retire 2>/dev/null || true
sudo systemctl daemon-reload
```
Le dossier `argoveil-site.service.d` (réglage du 17/12) est maintenant dans le service lui-même : on le met de côté. L'installateur a démarré le chef, qui reprend la base tout seul : chaque clé reçoit son rôle, chaque fait déjà validé reçoit son numéro de publication, chaque prêt de tâche reçoit son groupe réseau, l'identifiant de génération du curseur est créé, et les anciens avis du site (volontaires `site-…`) passent dans la table à part des avis du site. `roles.json` n'est plus lu ensuite.

**Rôles à la migration (moindre privilège).** Une clé que `roles.json` nomme reçoit le rôle écrit dedans (sur le vrai serveur : `{"vps_verif": "verifier"}`) ; une clé `m-…` devient `membre` ; **toute autre clé (une invitation) qui n'est pas dans `roles.json` reçoit `verifier`**, jamais `tout` en silence, et le journal du chef dit laquelle (« rôle : la clé « NOM » n'avait pas de rôle… »). Une invitation qui doit pouvoir proposer des faits (le PC du propriétaire) doit donc recevoir `tout` tout de suite après le démarrage :
```
sudo journalctl -u argoveil-chef -n 50 --no-pager | grep "rôle :"        # liste les clés passées en « verifier » faute de rôle
sudo -u argoveil python3 -I -X utf8 /opt/argoveil/code/chef/chef.py /var/lib/argoveil/chef role NOM_DE_L_INVITATION tout
```
Pour chaque invitation du propriétaire qui n'est pas dans `roles.json` (sur le vrai serveur : celle qui doit garder `tout`), lancer cette commande avec son nom (`inviter`/`retirer`/`role` prennent le nom de l'invitation, celui du fichier `invitations/NOM.json`). La clé du vérificateur (`vps_verif`) ne doit pas être changée : elle reste `verifier`.

**5. Démarrer et vérifier**
```
sudo systemctl restart argoveil-chef
sudo journalctl -u argoveil-chef -n 20 --no-pager
sudo -u argoveil python3 -I -X utf8 /opt/argoveil/code/chef/chef.py /var/lib/argoveil/chef role NOM_DE_L_INVITATION tout   # pour chaque invitation du propriétaire qui doit pouvoir proposer (voir « Rôles à la migration »)
sudo -u argoveil sqlite3 /var/lib/argoveil/chef/chef.sqlite "SELECT nom, role FROM volontaires WHERE nom NOT LIKE 'm-%' ORDER BY nom"
sudo systemctl start argoveil-site-maj
sudo systemctl start argoveil-site argoveil-site-maj.timer
```
- Le journal ne montre aucune erreur ; la liste montre `vps_verif|verifier`, et `tout` pour chaque invitation à qui tu as donné `tout` à l'instant. Une clé sans rôle serait refusée (403) : `SELECT nom FROM volontaires WHERE role IS NULL` doit être vide. `SELECT valeur FROM meta WHERE cle='generation'` donne l'identifiant du curseur (16 caractères).
- Les comptes sont bien séparés (chaque ligne doit répondre « Permission denied » ou « Permission non accordée ») :
  `sudo -u argoveil-site ls /var/lib/argoveil` · `sudo -u argoveil-site cat /var/lib/argoveil/chef/chef.sqlite` · `sudo -u argoveil ls /var/lib/argoveil-site/etat`
- Les services tournent sous le bon compte : `systemctl show -p User argoveil-chef argoveil-site`.
- L'administration de Caddy est coupée (`admin off`) : `curl -s -m 3 http://127.0.0.1:2019/config/ ; echo $?` ne doit rien afficher de JSON, et `ls /var/lib/caddy/admin.sock` ne doit rien trouver (un reste d'une ancienne installation peut être effacé). `sudo ls -l /etc/caddy/argoveil_proxy.*` montre deux fichiers `root caddy -rw-r-----`.
- Le secret de Caddy arrive bien au chef : `systemctl show -p LoadCredential argoveil-chef` ; le journal du chef ne dit pas « secret trop court » ; après quelques visites, `https://NOM/chef/etat` répond 401 pour tout le monde (pas 429 pour tous, ce qui voudrait dire que toutes les demandes arrivent de `127.0.0.1` : l'en-tête n'arrive pas, voir `/etc/caddy/Caddyfile`).
- SSH : `sudo sshd -T | grep -Ei '^(passwordauthentication|permitrootlogin|x11forwarding)'` → `no`, `no`, `no`. Garde ta connexion actuelle ouverte et teste une **deuxième** connexion avant de la fermer.
- Les contrôles de « Vérifier » plus bas.

**Revenir en arrière** (si quelque chose ne va pas ; les avis donnés depuis la migration sont perdus)
```
sudo systemctl stop argoveil-site argoveil-site-maj.timer argoveil-chef
ls /root/avant_0.9.0/var_lib_argoveil/chef/chef.sqlite        # la copie existe : seulement alors, la suite
sudo rm -rf /var/lib/argoveil && sudo cp -a /root/avant_0.9.0/var_lib_argoveil /var/lib/argoveil
sudo rm -rf /opt/argoveil/site_commune/donnees_site && sudo cp -a /root/avant_0.9.0/donnees_site /opt/argoveil/site_commune/donnees_site
sudo cp -a /root/avant_0.9.0/caddy/. /etc/caddy/
sudo cp -a /root/avant_0.9.0/systemd/. /etc/systemd/system/
sudo rm -f /etc/ssh/sshd_config.d/00-argoveil.conf && sudo systemctl reload ssh
sudo git -C /opt/argoveil/code checkout "$(sudo cat /root/avant_0.9.0/code_commit.txt)"
sudo ufw allow OpenSSH
sudo systemctl daemon-reload && sudo systemctl restart caddy
sudo systemctl start argoveil-chef argoveil-site argoveil-site-maj.timer
```
`sudo ufw status numbered` montre la règle SSH de `ADMIN_IP` (`ufw delete N`) si tu veux la retirer. Les comptes et dossiers `argoveil-site`, `/var/lib/argoveil-site`, `/var/lib/argoveil-echange` peuvent rester (inutilisés).

## Déménager une base existante
1. Sur l'ancien ordinateur : faire une copie propre de la base pendant que le chef tourne :
   `python -I -c "import sqlite3; sqlite3.connect('chef.sqlite').backup(sqlite3.connect('chef_pour_vps.sqlite'))"`
2. L'envoyer sur le serveur (`scp`), avec le fichier des mots privés pour la fouille du site.
3. Sur le serveur :
   ```
   sudo systemctl stop argoveil-chef
   sudo install -o argoveil -g argoveil -m 600 chef_pour_vps.sqlite /var/lib/argoveil/chef/chef.sqlite
   sudo install -o argoveil -g argoveil -m 600 mots_prives.txt /var/lib/argoveil/mots_prives.txt
   sudo systemctl start argoveil-chef argoveil-site-maj
   sudo systemctl start argoveil-site argoveil-site-maj.timer
   ```
4. Effacer les copies envoyées dans le dossier de la personne (`chef_pour_vps.sqlite`, `mots_prives.txt`).

Les codes du site (`codes.json`, `secret.txt`) ne déménagent jamais : on en crée de nouveaux. Une base d'avant la 0.9.0 est reprise toute seule au démarrage du chef (rôles, numéros de publication, groupes). Même base sur un autre serveur : l'identifiant de génération (`meta`) la suit, les PC ne repartent pas de zéro.

## Restaurer une sauvegarde (obligatoire : changer la génération)
Le curseur de publication (`pub`) des PC est lié à la base. Une base restaurée plus ancienne réutiliserait des numéros que les PC ont déjà lus : ils manqueraient des faits. **Après toute restauration** (copie de `chef_copie.sqlite` de `sauvegarder.sh`, retour en arrière de la migration…), avant de rouvrir le serveur :
```
sudo systemctl stop argoveil-chef
# … remettre la base, comme dans « Déménager une base existante » …
sudo -u argoveil python3 -I -X utf8 /opt/argoveil/code/chef/chef.py /var/lib/argoveil/chef generation nouvelle
sudo systemctl start argoveil-chef
```
**Avis du site** : après toute restauration de `votes.sqlite` (le site), renouveler le journal des avis : l'accusé du chef est lié à son identifiant ; avec un nouvel identifiant, l'ancien accusé ne couvre plus les numéros réutilisés et tout est renvoyé par lots. Le site tourne sous son propre compte, avec ses dossiers :
```
sudo systemctl stop argoveil-site
sudo -u argoveil-site env SITE_ETAT=/var/lib/argoveil-site/etat SITE_SORTIE=/var/lib/argoveil-echange python3 -I -X utf8 /opt/argoveil/site_commune/site/web.py journal-nouveau
sudo systemctl start argoveil-site
```
`POST /chef/validee` rend `generation` (16 caractères) avec chaque lecture. Un PC qui voit une génération différente de celle qu'il a gardée repart de `apres_pub = 0` (il relit tout, rien n'est perdu ni compté en double). Le chef la change aussi tout seul s'il voit au démarrage que le plus grand numéro de publication a reculé par rapport à `pub_vu.txt` (le dossier du chef est resté, la base a été remplacée par une plus ancienne) ; ce n'est qu'un filet : si le dossier entier est restauré, `pub_vu.txt` revient aussi, et seule la commande ci-dessus suffit.

## Inviter
- Site (compte du site) : `sudo -u argoveil-site env SITE_ETAT=/var/lib/argoveil-site/etat SITE_SORTIE=/var/lib/argoveil-echange python3 -I /opt/argoveil/site_commune/site/web.py inviter PRENOM` : le code s'affiche une seule fois (même commande avec `retirer PRENOM` ou `liste`).
- Volontaire avec Argoveil : `sudo -u argoveil python3 -I /opt/argoveil/code/chef/chef.py /var/lib/argoveil/chef inviter NOM https://NOM_DU_SERVEUR/chef`. L'invitation est écrite dans `/var/lib/argoveil/chef/invitations/NOM.json` : à donner seulement à cette personne, puis l'effacer. Une invitation reçoit le rôle `tout` (toutes les routes) ; pour une clé qui ne doit que vérifier : `chef.py /var/lib/argoveil/chef role NOM verifier`.
- Un volontaire déjà invité ailleurs garde sa clé : il change seulement l'adresse (`https://NOM_DU_SERVEUR/chef`).

## Limites
- **Rôles** : le rôle de chaque clé est dans la base, avec la clé (colonne `role`). `verifier` = vérifier seulement (`/etat /tache /rendre /reponse /validee`) ; `membre` et `tout` = en plus `/proposer` et `/carte`. Une clé sans rôle connu est refusée (403), jamais traitée en « membre ». Changer : `chef.py DOSSIER role NOM verifier|membre|tout` (donner toutes les routes à une invitation : `role NOM tout`). Une nouvelle invitation du même nom garde le rôle déjà posé. `roles.json` ne sert plus qu'à reprendre l'ancien format au premier démarrage : une clé qu'il nomme reçoit son rôle, une clé `m-…` reçoit `membre`, **toute autre clé sans rôle reçoit `verifier`** (avec un message dans le journal, voir « Rôles à la migration »). S'il est illisible à ce moment-là, le chef refuse de démarrer.
- **Clés de confiance** : les invitations du propriétaire et la clé du vérificateur du serveur ; les clés `m-…` (inscription automatique) n'en font pas partie.
- **Validation** : un fait n'est « validé » automatiquement que si une clé de confiance, qui n'est pas l'auteur du fait, apporte sa propre preuve : une page et une phrase différentes de celles de l'auteur, et une phrase qui reprend les chiffres, les noms de commandes (`/plugins`) et de réglages (`server.properties`, `view_distance=10`) du fait. Les preuves de l'auteur (`/proposer`) et des clés `m-…` ne comptent jamais pour valider : leur avis reste une opinion. Les avis donnés à la main sur le site non plus : ils restent à part, comme indication pour l'équipe. Un fait qui n'a que des opinions ou une preuve hors sujet va à l'équipe (`a_trancher`). Les clés `m-…` d'un même réseau (/24 ou /64) comptent pour une voix. `sel.txt` (dossier du chef) ne doit pas être effacé ni partagé. Les deux preuves de confiance qui valident doivent venir de deux sites différents (même site, `www.` ou sous-domaine = une seule).
- **Inactivité (30 jours)** des clés `m-…` : le compteur démarre côté serveur dès qu'un travail compatible avec le profil de la clé existe (même si elle ne fait que lire `/validee`) ; seul ce qui est utile et vérifié le remet à zéro : un avis **avec une preuve relue et acceptée** (pour, ou « conflit » avec preuve relue), ou un fait proposé **une fois validé**. Ni un fait proposé pas encore validé, ni une réponse vide, ni un avis sans preuve, ni une tâche rendue. `/etat` indique l'échéance UTC (`acces_jusqu_au`, ou `null`) et active `prevenir` les 7 derniers jours. Après le retrait, la réinscription passe par `/inscrire`. Les invitations et la clé du vérificateur sont exemptées.
- **Tâche que personne ne peut faire** : plus jamais « abandon » automatique. Après 6 essais **et** si au moins 3 groupes réseau différents l'ont rendue, la tâche passe « equipe » (visible dans `a_trancher`). Les prises et les retours se comptent par groupe réseau (même empreinte salée que pour les avis) : plusieurs clés d'une même personne font un seul essai. `chef.py DOSSIER relancer` remet en file les tâches de l'équipe qui n'ont aucun avis et au maximum d'essais, et les anciennes « abandon ».
- **Lecture** : aucune sans clé depuis la 0.9.0. `POST /chef/validee` accepte `{"apres_pub": N}` (0 au départ) : faits dont le numéro de publication `pub` dépasse N, triés par `pub`, 500 au plus ; la réponse contient `faits` (chacun avec `n` et `pub`), `pub_max` (le plus grand `pub` de cette réponse, ou N s'il n'y en a pas : `apres_pub = pub_max` ne saute jamais un fait), `suite` (vrai s'il en reste) et `generation` (identifiant aléatoire du curseur, créé une fois et gardé dans la base, changé après une restauration : s'il diffère de celui que le PC a gardé avec son `apres_pub`, le PC repart de `apres_pub = 0`). Le numéro de publication est donné au moment de la validation, dans la même transaction. Les PC 0.8.x envoient encore `{"depuis": N}` (parcours par numéro `n`, comme avant ; ils peuvent manquer un fait validé après un plus récent, rien de plus).
- **Plafonds** (réponse 429 avec `Retry-After`) : 240 demandes par minute par clé ; **pour les clés inscrites (`m-…`)** : 600 par minute et par adresse (IPv6 : /64), 3 000 pour toutes ensemble, 20 clés fausses par minute et par adresse ; `/validee` : 20 par minute et par clé, 300 en tout pour les clés inscrites, une lecture à la fois par clé, 6 en même temps pour les clés inscrites. **Les clés de confiance (invitations, vérificateur) ont leur propre réserve** que les clés inscrites n'entament jamais : 1 000 demandes par minute en tout, `/validee` 100 par minute et 2 lectures en même temps, et aucun plafond par adresse ni blocage pour clés fausses (leur adresse, `127.0.0.1`, est partagée avec un site compromis qui, sinon, l'épuiserait) ;  64 connexions à la fois (503 au-delà), 60 s au plus par connexion. Site : 60 recherches par minute et par personne, 1 500 en tout, 30 s au plus par connexion, 64 connexions à la fois.
- **Preuves en attente** : 20 par clé et 40 par groupe réseau (au-delà, le fait repart plus tard avec sa preuve : réponse `quota`). Les preuves sont relues dans **deux files** : celle des clés de confiance passe d'abord, celle des clés inscrites une fois sur quatre quand les deux attendent (aucune des deux n'est affamée) ; dans chaque file, tour par tour entre groupes réseau, une page lue au plus 22 s en tout (résolution du nom comprise), 8 lectures de page en même temps au plus.
- Inscription automatique (`POST /chef/inscrire`, sans clé) : 3 par jour et par adresse internet (IPv6 : par /64), 200 par jour pour tout le monde. Au-delà, un grand réseau (/16 en IPv4, /32 en IPv6) entre encore tant qu'il a moins de 3 inscriptions ce jour-là : quelques réseaux abusifs ne ferment plus la porte aux nouveaux. Sinon 429. La clé `m-…` (rôle `membre`) n'est montrée qu'une fois ; le serveur garde son empreinte et l'empreinte de l'adresse du jour. Une clé neuve (moins de 7 jours) fait 200 vérifications et 100 envois par 24 h au plus ; toute clé inscrite peut rendre 30 tâches sans réponse par 24 h ; 3 refus ou 2 pièges ratés l'écartent.
- Couper l'inscription : `sudo -u argoveil python3 -I /opt/argoveil/code/chef/chef.py /var/lib/argoveil/chef regler inscription non` (rouvrir : `oui`). Retirer une clé : `chef.py /var/lib/argoveil/chef retirer m-XXXX`.
- Envois : 300 faits par jour et par invitation. Pour en accorder plus : `sudo -u argoveil python3 -I /opt/argoveil/code/chef/chef.py /var/lib/argoveil/chef limite NOM N`. Les faits au-delà restent sur le PC et repartent le lendemain.
- Vérificateur automatique (facultatif) : voir `verificateur/README.md` (sa clé doit avoir le rôle `verifier`). Ses deux moteurs (`llama-server`) exigent une clé API (`--api-key-file`, fichier 0600 effacé une fois le moteur prêt) : le site, qui garde l'accès à la boucle locale, ne peut ni leur donner du travail ni prendre leur capacité. **Limite connue** : le site et le vérificateur sont tous deux sur `127.0.0.1` ; les règles `IPAddressDeny/IPAddressAllow` de systemd filtrent par adresse, pas par port, et ne peuvent donc pas les empêcher de se joindre (le vérificateur doit joindre le chef et ses moteurs en local). La protection est la clé des moteurs, les codes du site et la séparation des comptes ; séparer les accès demanderait des adresses locales distinctes (impossible tant que le code des moteurs n'accepte que `127.0.0.1`) ou des règles de pare-feu par compte (non faites, non testées).

- **Ports (troisième audit)** : chaque service n'a le droit de se lier qu'à son port (`SocketBindAllow=` puis `SocketBindDeny=any`) : chef 8773, site 8790, moteurs du vérificateur 18090 et 18091 (`VERIF_PORT`). Un site compromis ne peut donc pas prendre le port du chef pendant un redémarrage (Caddy lui enverrait le secret et les clés). **Limite restante** : un site compromis peut encore ouvrir des connexions vers le chef (127.0.0.1) pour occuper ses places avant l'authentification ; le chef coupe une connexion lente en 8 s, 20 s au plus, et garde 16 places sur 64 pour le vérificateur (Caddy en prend 48 au plus). Le chef reste lent un moment, jamais faux ; pour aller plus loin : un socket Unix pour Caddy.

- **File des membres (quatrième et cinquième audits)** : 5 000 propositions de membres non publiées au plus (à faire, prêtées, relues, équipe…) ; sous 2 Go de disque libre les membres sont refusés, sous 500 Mo la confiance aussi ; une expirée depuis plus de 60 jours est vidée (la ligne reste) ; seul l'avis d'une autre personne retarde l'expiration. Ancien texte : au-delà, `quota` pour eux seulement (les invitations et le vérificateur gardent leur place). Une proposition de membre sans aucun avis depuis 30 jours passe à `expire` (elle reste dans la base ; reproposée, elle compte comme un doublon). Sous 500 Mo de disque libre, `/proposer` répond `quota` à tout le monde. La relecture des preuves a deux boucles, une pour la confiance et une pour les membres.
- **Clé membre expirée** : le chef répond 401 avec `"code": "acces_retire"` ; le PC doit alors passer par `/inscrire` (mêmes plafonds par adresse et par jour).

- **Sources des membres (huitième audit)** : une proposition de membre doit donner l'adresse de sa source. Toute proposition (toutes clés) doit aussi porter une preuve de page : une vidéo YouTube seule est refusée (citation publique seule). Une fiche Modrinth ou Hangar doit être publiée pour tous (le chef interroge leur catalogue) ; la citation est comparée au passage exact. Une proposition refusée par le chef peut être renvoyée avec sa preuve. Les preuves des réponses des volontaires suivent les mêmes règles, et aucun lien de réponse n'est montré sur le site avant validation. Un fait expiré peut aussi être renvoyé avec une preuve. Une réponse de volontaire n'a pas de note libre : seulement un code (`confirme`, `contredit`, `introuvable`, `preuve_non_publique`) et des preuves ; un « contre » sans preuve de page relue ne compte pas. Le chef relit lui-même chaque page (citation) ; une vidéo YouTube est vérifiée avec yt-dlp (`/opt/argoveil-ytdlp`, installé par l'installateur, version `YTDLP_VERSION`) : seule « public » passe. `POST /chef/source_publique` (`{"pages": [{url, empreinte, longueur}]}`, 20 au plus) dit au PC quelles pages le serveur lit publiquement ET où il retrouve le passage (`publiques`), et lesquelles réessayer (`a_retenter`), avant que le PC envoie un texte. Essai de 7 jours : 100 envois par jour. File pleine : un groupe absent de la file entre encore (5 places, réserve de 1 000, dur 6 000) ; au-dessus de 5 000, une proposition non publiée expire après 7 jours ; les adresses IPv6 sont groupées en /48. Toute proposition, invitations comprises, est relue par le chef avant d'être donnée ou publiée (source, vidéo, preuves). `POST /chef/source_publique` a son bloc Caddy (8 connexions), 3 appels simultanés pour les membres, 2 pour les invitations, 300 pages par jour et par clé membre.

## Mettre à jour
`cd /opt/argoveil/code && sudo git fetch --depth 1 origin tag vX.Y.Z && sudo git checkout vX.Y.Z`, puis `sudo systemctl restart argoveil-chef argoveil-site-maj`, et seulement ensuite `sudo systemctl restart argoveil-site` (le site prend le nouveau code copié par la mise à jour). Un changement du Caddyfile ne se recharge que par `sudo systemctl restart caddy` (l'administration est coupée : `caddy reload` ne marche plus).

## Vérifier
`systemctl status argoveil-chef argoveil-site caddy`. `curl -sI https://NOM/` doit répondre 200, `curl -s -o /dev/null -w '%{http_code}' -X POST https://NOM/chef/etat` doit répondre 401, et `curl -s -o /dev/null -w '%{http_code}' https://NOM/ciel` aussi 401. `curl -s -o /dev/null -w '%{http_code}' -X POST -d '{}' https://NOM/chef/lecture` doit répondre 401 (plus de lecture sans clé). Depuis un autre réseau que `ADMIN_IP`, `ssh NOM_DU_SERVEUR` ne doit pas répondre.

## Chiffres en direct
Le site est refait chaque heure. Entre-temps, `argoveil-site-compte.timer` copie chaque minute le nombre de faits et de faits vérifiés dans `donnees_site/compte.json`, et la page les relit seule. Un serveur installé avant la 0.9.84 n'a pas ces deux fichiers : les créer avec le texte écrit dans `installer_vps.sh`, puis `sudo systemctl daemon-reload` et `sudo systemctl enable --now argoveil-site-compte.timer`. Pour l'arrêter : `sudo systemctl disable --now argoveil-site-compte.timer` ; dix minutes après, la page garde les chiffres de l'heure.

## Annuler
`sudo systemctl disable --now argoveil-chef argoveil-site argoveil-site-maj.timer argoveil-site-compte.timer`, puis supprimer dans `/etc/systemd/system/` : `argoveil-chef.service`, `argoveil-site.service`, `argoveil-site-maj.service`, `argoveil-site-maj.timer`, `argoveil-site-maj.path`, `argoveil-site-compte.service` et `argoveil-site-compte.timer`, et remettre `/etc/caddy/Caddyfile.avant_installation` à la place de `/etc/caddy/Caddyfile` (de même pour les services : `….avant_installation`). `/var/lib/argoveil` contient la base : la sauvegarder avant de l'effacer.
