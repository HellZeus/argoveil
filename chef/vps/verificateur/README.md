# Vérificateur automatique du serveur OVH

**Quoi** : un volontaire Argoveil qui tourne sur le serveur, nommé `vps_verif`. Il prend les faits à vérifier dans la base commune, cherche des pages sur internet, les fait lire par un petit modèle d'IA (Qwen3-4B, sur le processeur ; Qwen3-Embedding 0.6B pour la recherche par le sens), puis renvoie son avis au chef.
**Pourquoi** : un fait n'est validé qu'avec 2 avis, et un volontaire ne vérifie jamais ses propres faits. Le vérificateur donne ce 2e avis jour et nuit, sans carte graphique.

## Ce qu'il prend
- Disque : 2,4 Go pour le modèle qui juge, 0,6 Go pour le modèle de sens et environ 60 Mo pour llama.cpp (dans `/opt/argoveil-verif`).
- Processeur : 1 cœur sur 4 au plus (`CPUQuota=100%`), avec la priorité la plus basse (`Nice=19`, `CPUWeight=10`). Le chef et le site passent toujours avant.
- Mémoire : 4 Go en temps normal (`MemoryHigh=4G`), 4,5 Go au grand maximum (`MemoryMax=4600M`). Le modèle n'est chargé que s'il y a du travail, et il est relâché à la fin de chaque passage.
- Rythme : il enchaîne les faits sans pause ; le modèle est rechargé (8 s) toutes les 200 tâches. S'il n'y a rien à faire, il regarde chaque minute sans charger le modèle (`argoveil-verif.timer`).

## Fichiers
- `verif_vps.py` : le programme. Il réutilise le code d'Argoveil (`/opt/argoveil/code`) et ne lance que llama-server en plus.
- `installer_verif.sh` : crée l'utilisateur `argoveil-verif`, télécharge llama.cpp b13435 (empreinte GitHub contrôlée) et le modèle officiel Qwen/Qwen3-4B-GGUF (empreinte contrôlée), puis pose le service.
- `argoveil-verif.service` et `.timer` : le service avec ses plafonds et ses protections. Il ne peut écrire que dans `/var/lib/argoveil-verif`.

## Invitation (une seule fois)
`sudo -u argoveil python3 -I /opt/argoveil/code/chef/chef.py /var/lib/argoveil/chef inviter vps_verif http://127.0.0.1:8773` (l'adresse est obligatoire : sans elle, l'invitation vise le port 8772, où rien n'écoute) ; puis le rôle `verifier` (section suivante), puis copier `invitations/vps_verif.json` vers `/var/lib/argoveil-verif/chef.json` (droits 600, propriétaire argoveil-verif). La clé n'est jamais affichée.

## Rôle limité (obligatoire)
Tout de suite après l'invitation : `sudo -u argoveil python3 -I /opt/argoveil/code/chef/chef.py /var/lib/argoveil/chef role vps_verif verifier`. Sa clé ne sert alors qu'à vérifier, jamais à proposer des faits. Le rôle est enregistré dans la base avec la clé : il ne se perd pas si un fichier disparaît, et une clé sans rôle connu est refusée (403), jamais traitée en « membre ». Contrôle : `sudo -u argoveil sqlite3 /var/lib/argoveil/chef/chef.sqlite "SELECT nom, role FROM volontaires WHERE nom='vps_verif'"` doit répondre `vps_verif|verifier`.

## Mesures (serveur OVH, 4 cœurs Haswell, 8 Go, 17/12/2026)
- 1 cœur : 5 à 7 minutes par fait, environ 3,2 Go de mémoire (avec `--cache-ram 0`).
- Sans `--cache-ram 0`, llama.cpp garde jusqu'à 8 Go d'anciennes demandes : le plafond de 4 Go coupe alors le service.

## Moteurs protégés par une clé
Chaque `llama-server` démarre avec `--api-key-file` : une clé aléatoire écrite dans un fichier 0600 de `/var/lib/argoveil-verif` (jamais sur la ligne de commande), **effacée dès que le moteur est prêt** (il l'a lue au démarrage, elle reste active : vérifié sur le vrai binaire b13435). Tous les appels du vérificateur vers ses moteurs (santé, génération, recherche par le sens) portent `Authorization: Bearer` (`sens.requete`). Un autre programme du serveur, le site compris, ne peut ni leur donner du travail ni occuper leur capacité.
**Ports et identité** : les moteurs écoutent sur des ports fixes (`VERIF_PORT`, 18090 pour le modèle, +1 pour le sens) et le service n'a le droit de se lier qu'à eux (`SocketBindAllow=`, `SocketBindDeny=any`) ; le site, lui, ne peut se lier qu'à 8790. Avant de s'en servir, le vérificateur refuse un port déjà occupé, puis contrôle `GET /v1/models` (avec la clé) : le nom du modèle doit être celui donné par `--alias`, sinon il arrête le moteur.
**Limite** : le service du vérificateur et celui du site sont sur `127.0.0.1` ; `IPAddressDeny/IPAddressAllow` ne filtrent pas par port, ils ne peuvent donc pas les rendre incapables de se joindre. Leur seule protection mutuelle est la clé des moteurs et les codes du site (voir `chef/vps/README.md`).

## Voir ce qu'il fait
`journalctl -u argoveil-verif -n 30` et `systemctl status argoveil-verif.timer`.

## Annuler
1. `sudo systemctl disable --now argoveil-verif.timer argoveil-verif.service`
2. `sudo -u argoveil python3 -I /opt/argoveil/code/chef/chef.py /var/lib/argoveil/chef retirer vps_verif` (ses tâches en cours reviennent dans la file).
3. Pour tout effacer (définitif) : `/etc/systemd/system/argoveil-verif.*`, `/opt/argoveil-verif`, `/var/lib/argoveil-verif` et l'utilisateur `argoveil-verif`.
