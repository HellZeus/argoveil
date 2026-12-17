#!/bin/bash
# Installe la base commune Argoveil sur un serveur loué Ubuntu 24.04 : chef + site des étoiles derrière Caddy (https automatique).
#   sudo bash installer_vps.sh NOM_DU_SERVEUR VERSION DEPOT   ex. : sudo bash installer_vps.sh vps-1234.vps.ovh.net v0.8.4 https://github.com/PROPRIETAIRE/argoveil
# Ne lance ni le site ni sa mise à jour : il faut d'abord la base (chef.sqlite) et le fichier des mots privés, voir README.md.
set -euo pipefail
NOM="${1:?nom du serveur attendu}"; VERSION="${2:?version attendue, ex. v0.8.4}"; DEPOT="${3:?adresse du dépôt GitHub attendue}"
[[ "$DEPOT" =~ ^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || { echo "adresse du dépôt illisible"; exit 1; }
[[ "$NOM" =~ ^[A-Za-z0-9.-]+$ ]] || { echo "nom du serveur illisible"; exit 1; }
apt-get update
apt-get install -y python3 git caddy ufw sqlite3
python3 -c 'import sys; assert sys.version_info >= (3, 12), "Python 3.12 ou plus"'
id argoveil >/dev/null 2>&1 || useradd --system --home-dir /var/lib/argoveil --shell /usr/sbin/nologin argoveil
install -d -o argoveil -g argoveil -m 700 /var/lib/argoveil /var/lib/argoveil/chef
install -d -o argoveil -g argoveil -m 755 /opt/argoveil/site_commune
[ -d /opt/argoveil/code ] || git clone --depth 1 --branch "$VERSION" "$DEPOT" /opt/argoveil/code
sudo -u argoveil python3 -I -X utf8 /opt/argoveil/code/chef/chef.py test

cat > /etc/systemd/system/argoveil-chef.service <<UNITE
[Unit]
Description=Argoveil : chef de la base commune
After=network.target
[Service]
User=argoveil
ExecStart=/usr/bin/python3 -I -X utf8 /opt/argoveil/code/chef/chef.py /var/lib/argoveil/chef servir 127.0.0.1 8773
Restart=on-failure
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ReadWritePaths=/var/lib/argoveil
[Install]
WantedBy=multi-user.target
UNITE
cat > /etc/systemd/system/argoveil-site.service <<UNITE
[Unit]
Description=Argoveil : site des étoiles de la base commune
After=network.target
[Service]
User=argoveil
WorkingDirectory=/opt/argoveil/site_commune
ExecStart=/usr/bin/python3 -I -X utf8 /opt/argoveil/site_commune/site/web.py lancer 8790
Restart=on-failure
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ReadWritePaths=/opt/argoveil/site_commune/donnees_site
[Install]
WantedBy=multi-user.target
UNITE
cat > /etc/systemd/system/argoveil-site-maj.service <<UNITE
[Unit]
Description=Argoveil : avis du site comptés, site remis à jour
[Service]
Type=oneshot
User=argoveil
EnvironmentFile=-/var/lib/argoveil/site.env
ExecStart=/bin/sh /opt/argoveil/code/chef/site_commune.sh /var/lib/argoveil/chef /opt/argoveil/site_commune /var/lib/argoveil/mots_prives.txt \$ALIAS
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ReadWritePaths=/var/lib/argoveil /opt/argoveil/site_commune
UNITE
cat > /etc/systemd/system/argoveil-site-maj.timer <<UNITE
[Unit]
Description=Argoveil : site remis à jour chaque heure
[Timer]
OnCalendar=hourly
Persistent=true
[Install]
WantedBy=timers.target
UNITE
# /chef/… va au chef (les PC des volontaires), tout le reste au site
cat > /etc/caddy/Caddyfile <<CADDY
$NOM {
	handle_path /chef/* {
		reverse_proxy 127.0.0.1:8773
	}
	reverse_proxy 127.0.0.1:8790
}
CADDY
caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable
systemctl daemon-reload
systemctl enable --now argoveil-chef
systemctl enable argoveil-site argoveil-site-maj.timer
systemctl reload caddy || systemctl restart caddy
echo "Installé. Suite : README.md, « Déménager la base »."
