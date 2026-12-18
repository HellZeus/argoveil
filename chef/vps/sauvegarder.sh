#!/bin/sh
# Sauvegarde complète du serveur Argoveil (lancé par root, chaque nuit par argoveil-sauvegarde.timer).
# Base copiée à chaud (sqlite3 .backup, cohérente même pendant l'écriture), données du site, réglages ; 14 archives gardées.
set -eu
D=/var/backups/argoveil
install -d -m 700 "$D"
QUAND=$(date -u +%Y%m%d_%H%M)
sqlite3 /var/lib/argoveil/chef/chef.sqlite ".backup '$D/chef_copie.sqlite'"
[ "$(sqlite3 "$D/chef_copie.sqlite" 'PRAGMA integrity_check;')" = ok ] || { echo "copie de la base abîmée"; exit 1; }
tar -czf "$D/argoveil_$QUAND.tar.gz" --exclude='chef.sqlite*' --ignore-failed-read \
  -C "$D" chef_copie.sqlite \
  -C / var/lib/argoveil var/lib/argoveil-site var/lib/argoveil-echange opt/argoveil/site_commune/donnees_site var/lib/argoveil-verif root/invitations_donnees \
       etc/caddy etc/systemd/system/argoveil-chef.service etc/systemd/system/argoveil-site.service \
       etc/systemd/system/argoveil-site.service.d etc/systemd/system/argoveil-site-maj.service \
       etc/systemd/system/argoveil-site-maj.timer etc/systemd/system/argoveil-verif.service \
       etc/systemd/system/argoveil-verif.timer etc/ssh/sshd_config.d home/ubuntu/vps
rm -f "$D/chef_copie.sqlite"
chmod 600 "$D/argoveil_$QUAND.tar.gz"
tar -tzf "$D/argoveil_$QUAND.tar.gz" >/dev/null
ls -1t "$D"/argoveil_*.tar.gz | tail -n +15 | xargs -r rm -f   # 14 archives gardées
sha256sum "$D/argoveil_$QUAND.tar.gz"
