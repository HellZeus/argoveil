#!/bin/bash
# Installe la base commune Argoveil sur un serveur loué Ubuntu 24.04 : chef + site des étoiles derrière Caddy (https automatique).
#   sudo [ADMIN_IP=ADRESSE] bash installer_vps.sh NOM_DU_SERVEUR VERSION DEPOT
#   ex. : sudo ADMIN_IP=203.0.113.5 bash installer_vps.sh vps-1234.vps.ovh.net v0.9.0 https://github.com/PROPRIETAIRE/argoveil
# ADMIN_IP : l'adresse (ou le réseau, ex. 203.0.113.0/24) depuis laquelle tu te connectes en SSH. Sans elle, SSH reste ouvert à tout internet (avertissement).
# Le chef (compte « argoveil ») et le site (compte « argoveil-site ») sont deux comptes séparés : le site ne peut lire ni la base du chef,
# ni les invitations, ni les clés. Ils n'échangent que des fichiers : /opt/argoveil/site_commune/donnees_site (le chef écrit, le site lit)
# et /var/lib/argoveil-echange/votes.jsonl (le site écrit un lot d'avis, le chef le relit en vérifiant chaque ligne et répond par donnees_site/votes_recus.json).
# Les avis du site ne sont qu'une indication pour l'équipe : ils ne valident ni ne rejettent jamais un fait.
# Caddy prouve au chef que c'est lui (en-tête secret X-Argoveil-Proxy) ; sans cette preuve, le chef ne croit pas X-Forwarded-For. Administration de Caddy coupée (admin off).
# Chaque fichier de réglage remplacé est d'abord copié en « .avant_installation » (une seule fois : la première copie est gardée).
# Ne lance ni le site ni sa mise à jour : il faut d'abord la base (chef.sqlite) et le fichier des mots privés, voir README.md.
set -euo pipefail
NOM="${1:?nom du serveur attendu}"; VERSION="${2:?version attendue, ex. v0.9.0}"; DEPOT="${3:?adresse du dépôt GitHub attendue}"
ADMIN_IP="${ADMIN_IP:-}"
[[ "$DEPOT" =~ ^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || { echo "adresse du dépôt illisible"; exit 1; }
[[ "$NOM" =~ ^[A-Za-z0-9.-]+$ ]] || { echo "nom du serveur illisible"; exit 1; }
[[ -z "$ADMIN_IP" || "$ADMIN_IP" =~ ^[0-9A-Fa-f:.]+(/[0-9]{1,3})?$ ]] || { echo "ADMIN_IP illisible : une adresse ou un réseau (203.0.113.5 ou 203.0.113.0/24)"; exit 1; }
apt-get update
apt-get install -y python3 python3-venv python3-numpy git caddy ufw sqlite3 fail2ban  # numpy : positions du ciel (galaxie)
python3 -c 'import sys; assert sys.version_info >= (3, 12), "Python 3.12 ou plus"'
# Caddy 2.8 ou plus : « request_buffers » (le corps est lu en entier par Caddy AVANT d'ouvrir une connexion au chef) n'existe pas dans le Caddy 2.6.2 d'Ubuntu. Un Caddy plus ancien est remplacé
# par celui du dépôt officiel de Caddy (clé signée, https://caddyserver.com/docs/install#debian-ubuntu-raspbian).
caddy_ok() { [ "$(printf '%s\n2.8.0\n' "$(caddy version | awk '{print $1}' | sed 's/^v//; s/[-+].*//')" | sort -V | head -n1)" = "2.8.0" ]; }
if ! caddy_ok; then
	apt-get install -y debian-keyring debian-archive-keyring apt-transport-https curl gpg
	curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
	curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
	chmod o+r /usr/share/keyrings/caddy-stable-archive-keyring.gpg /etc/apt/sources.list.d/caddy-stable.list
	apt-get update
	apt-get install -y caddy
fi
# Caddy ≥ 2.8 obligatoire : sans tampons, des corps lus ou envoyés lentement prendraient toutes les places vers le chef
caddy_ok || { echo "Caddy $(caddy version | awk '{print $1}') : il faut Caddy 2.8 ou plus (dépôt officiel injoignable ?). Arrêt avant la configuration." >&2; exit 1; }
BUFFERS="request_buffers 128KB
			response_buffers 4MB"   # réponse entière en mémoire de Caddy : un lecteur lent ne garde pas la place du chef
if [ -n "$ADMIN_IP" ]; then
  python3 -c 'import ipaddress, sys; ipaddress.ip_network(sys.argv[1], strict=False)' "$ADMIN_IP" || { echo "ADMIN_IP illisible"; exit 1; }
  # SSH ne restera ouvert qu'à ADMIN_IP : si ta connexion actuelle n'en fait pas partie, tu serais enfermé dehors
  if [ -n "${SSH_CLIENT:-}" ] && ! python3 -c 'import ipaddress, sys; sys.exit(0 if ipaddress.ip_address(sys.argv[2]) in ipaddress.ip_network(sys.argv[1], strict=False) else 1)' "$ADMIN_IP" "${SSH_CLIENT%% *}"; then
    echo "Ta connexion actuelle (${SSH_CLIENT%% *}) n'est pas dans ADMIN_IP ($ADMIN_IP) : rien n'est fait, pour ne pas te fermer la porte."; exit 1
  fi
fi

sauve() { for f in "$@"; do [ -f "$f" ] && [ ! -e "$f.avant_installation" ] && cp -a "$f" "$f.avant_installation"; done; return 0; }

# Deux comptes sans connexion possible : le chef (base, invitations, clés) et le site (codes, votes). Aucun des deux ne lit les fichiers de l'autre.
id argoveil >/dev/null 2>&1 || useradd --system --home-dir /var/lib/argoveil --shell /usr/sbin/nologin argoveil
id argoveil-site >/dev/null 2>&1 || useradd --system --home-dir /var/lib/argoveil-site --shell /usr/sbin/nologin argoveil-site
install -d -o argoveil -g argoveil -m 700 /var/lib/argoveil /var/lib/argoveil/chef
install -d -o argoveil-site -g argoveil-site -m 700 /var/lib/argoveil-site /var/lib/argoveil-site/etat
install -d -o argoveil-site -g argoveil -m 2750 /var/lib/argoveil-echange   # le site y écrit ses avis, le chef (groupe argoveil, hérité par setgid) les lit
install -d -o argoveil -g argoveil -m 755 /opt/argoveil/site_commune /opt/argoveil/site_commune/donnees_site   # le chef y écrit, le site lit
[ -d /opt/argoveil/code ] || git clone --depth 1 --branch "$VERSION" "$DEPOT" /opt/argoveil/code
sudo -u argoveil python3 -I -X utf8 /opt/argoveil/code/chef/chef.py test

# yt-dlp, dans son propre environnement (venv) qui appartient à argoveil, version fixée : le chef s'en sert pour vérifier qu'une vidéo donnée en source par un membre est
# publique (--print availability). Sans lui, ces vidéos sont refusées (« vérification impossible »). Changer de version : YTDLP_VERSION=… et relancer ce bloc.
YTDLP_VERSION="${YTDLP_VERSION:-2026.12.06}"  # même version que le PC, essayée sur YouTube le 18/12
[ -x /opt/argoveil-ytdlp/bin/yt-dlp ] || { python3 -m venv /opt/argoveil-ytdlp && /opt/argoveil-ytdlp/bin/pip install --no-cache-dir "yt-dlp==$YTDLP_VERSION" \
  || echo "yt-dlp non installé : les vidéos proposées par les membres seront refusées (vérification impossible)"; }
chown -R argoveil:argoveil /opt/argoveil-ytdlp 2>/dev/null || true

# Secret partagé Caddy -> chef : lu par Caddy (groupe caddy) et donné au chef par systemd (LoadCredential, lu par root) ; il n'est jamais écrit dans un fichier lisible par le site.
# Posé une seule fois : une relance de l'installateur le garde.
PROXY=/etc/caddy/argoveil_proxy.secret
if [ ! -s "$PROXY" ]; then
  ( umask 077; python3 -c 'import secrets; print(secrets.token_hex(32), end="")' > "$PROXY" )
fi
chown root:caddy "$PROXY"; chmod 640 "$PROXY"
( umask 027; printf 'header_up X-Argoveil-Proxy %s\n' "$(cat "$PROXY")" > /etc/caddy/argoveil_proxy.caddy )   # repris par « import » dans le Caddyfile
chown root:caddy /etc/caddy/argoveil_proxy.caddy; chmod 640 /etc/caddy/argoveil_proxy.caddy

sauve /etc/systemd/system/argoveil-chef.service /etc/systemd/system/argoveil-site.service /etc/systemd/system/argoveil-site-maj.service \
      /etc/systemd/system/argoveil-site-maj.timer /etc/systemd/system/argoveil-site-maj.path /etc/caddy/Caddyfile \
      /etc/systemd/system/argoveil-site-compte.service /etc/systemd/system/argoveil-site-compte.timer
cat > /etc/systemd/system/argoveil-chef.service <<UNITE
[Unit]
Description=Argoveil : chef de la base commune
After=network.target
[Service]
User=argoveil
LoadCredential=proxy_secret:/etc/caddy/argoveil_proxy.secret
Environment=ARGOVEIL_PROXY_SECRET=%d/proxy_secret
ExecStart=/usr/bin/python3 -I -X utf8 /opt/argoveil/code/chef/chef.py /var/lib/argoveil/chef servir 127.0.0.1 8773
Restart=on-failure
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
PrivateDevices=true
ProtectKernelTunables=true
ProtectControlGroups=true
RestrictNamespaces=true
LockPersonality=true
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
# Un seul port : celui du chef. Le site compromis ne peut pas se mettre à sa place pendant un redémarrage, ni lui prendre ses clients (et inversement).
SocketBindAllow=tcp:8773
SocketBindDeny=any
ReadWritePaths=/var/lib/argoveil
InaccessiblePaths=/var/lib/argoveil-site
MemoryMax=1G
TasksMax=512
LimitNOFILE=4096
[Install]
WantedBy=multi-user.target
UNITE
# Le site : son propre compte, aucun accès au chef, aucune sortie vers internet, seulement ses deux dossiers en écriture
cat > /etc/systemd/system/argoveil-site.service <<UNITE
[Unit]
Description=Argoveil : site des étoiles de la base commune
After=network.target
[Service]
User=argoveil-site
WorkingDirectory=/opt/argoveil/site_commune
Environment=SITE_ETAT=/var/lib/argoveil-site/etat SITE_SORTIE=/var/lib/argoveil-echange
ExecStart=/usr/bin/python3 -I -X utf8 /opt/argoveil/site_commune/site/web.py lancer 8790
Restart=on-failure
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
PrivateDevices=true
ProtectKernelTunables=true
ProtectControlGroups=true
RestrictNamespaces=true
LockPersonality=true
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
IPAddressDeny=any
IPAddressAllow=localhost
# Seulement son propre port : il ne peut pas prendre celui du chef (8773) ni ceux des moteurs du vérificateur (18090, 18091)
SocketBindAllow=tcp:8790
SocketBindDeny=any
ReadWritePaths=/var/lib/argoveil-site /var/lib/argoveil-echange
InaccessiblePaths=/var/lib/argoveil -/var/lib/argoveil-verif /var/backups /root
MemoryMax=512M
TasksMax=128
LimitNOFILE=1024
[Install]
WantedBy=multi-user.target
UNITE
cat > /etc/systemd/system/argoveil-site-maj.service <<UNITE
[Unit]
Description=Argoveil : avis du site comptés, site remis à jour
[Service]
Type=oneshot
User=argoveil
Environment=VOTES=/var/lib/argoveil-echange/votes.jsonl
ExecStart=/bin/sh /opt/argoveil/code/chef/site_commune.sh /var/lib/argoveil/chef /opt/argoveil/site_commune /var/lib/argoveil/mots_prives.txt
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ReadWritePaths=/var/lib/argoveil /opt/argoveil/site_commune
InaccessiblePaths=/var/lib/argoveil-site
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
# chiffres du site en direct : deux nombres copiés chaque minute, le site ne lit jamais la base du chef
cat > /etc/systemd/system/argoveil-site-compte.service <<UNITE
[Unit]
Description=Argoveil : chiffres du site
[Service]
Type=oneshot
User=argoveil
ExecStart=/usr/bin/python3 -I -X utf8 /opt/argoveil/code/chef/compte.py /var/lib/argoveil/chef /opt/argoveil/site_commune/donnees_site/compte.json
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
PrivateNetwork=true
ReadWritePaths=/var/lib/argoveil/chef /opt/argoveil/site_commune/donnees_site
InaccessiblePaths=/var/lib/argoveil-site
UNITE
cat > /etc/systemd/system/argoveil-site-compte.timer <<UNITE
[Unit]
Description=Argoveil : chiffres du site, chaque minute
[Timer]
OnCalendar=minutely
AccuracySec=5s
[Install]
WantedBy=timers.target
UNITE
# retrait d'un fait : le chef écrit « rafraichir » dans son dossier, le site est recalculé aussitôt (sans attendre l'heure)
cat > /etc/systemd/system/argoveil-site-maj.path <<UNITE
[Unit]
Description=Argoveil : site remis à jour dès qu'un fait est retiré
[Path]
PathExists=/var/lib/argoveil/chef/rafraichir
Unit=argoveil-site-maj.service
[Install]
WantedBy=multi-user.target
UNITE
# /chef/… va au chef (les PC des volontaires), tout le reste au site.
# Caddy : administration coupée (admin off : ni port 2019, ni socket ; on change la configuration par « systemctl restart caddy »), délais de lecture et d'écriture, corps de requête borné,
# connexions vers chaque service plafonnées (le chef et le site ont chacun 64 places : Caddy n'en prend jamais plus de 48 pour le chef, 40 pour le général et 8 pour /chef/source_publique ; les requêtes lentes ne les remplissent pas).
cat > /etc/caddy/Caddyfile.nouveau <<CADDY
{
	admin off
	servers {
		timeouts {
			read_header 10s
			read_body 10s
			write 30s
			idle 2m
		}
		max_header_size 16KB
	}
}
$NOM {
	request_body {
		max_size 128KB
	}
	# /chef/source_publique : son propre bloc (avant le général) et ses propres limites : des appels lents ne prennent jamais les places des invitations
	handle /chef/source_publique {
		# handle_path enlèverait TOUT le chemin : le chef recevrait « / » (403)
		uri strip_prefix /chef
		reverse_proxy 127.0.0.1:8773 {
			$BUFFERS
			import /etc/caddy/argoveil_proxy.caddy
			transport http {
				dial_timeout 3s
				response_header_timeout 20s
				max_conns_per_host 8
			}
		}
	}
	handle /chef/* {
		uri strip_prefix /chef
		reverse_proxy 127.0.0.1:8773 {
			$BUFFERS
			import /etc/caddy/argoveil_proxy.caddy
			transport http {
				dial_timeout 3s
				response_header_timeout 40s
				max_conns_per_host 40
			}
		}
	}
	reverse_proxy 127.0.0.1:8790 {
		$BUFFERS
		transport http {
			dial_timeout 3s
			response_header_timeout 20s
			max_conns_per_host 48
		}
	}
}
CADDY
# la configuration active n'est remplacée QUE si la nouvelle passe « caddy validate » (Caddy 2.6.2 sur Ubuntu 26.04 : une directive inconnue ne casse jamais le site déjà en ligne)
if caddy validate --config /etc/caddy/Caddyfile.nouveau --adapter caddyfile; then
	mv /etc/caddy/Caddyfile.nouveau /etc/caddy/Caddyfile
else
	rm -f /etc/caddy/Caddyfile.nouveau
	echo "La configuration Caddy proposée est refusée par « caddy validate » : l'ancienne reste en place. Installation arrêtée." >&2
	exit 1
fi

# Pare-feu : 80 et 443 pour tous ; SSH seulement depuis ADMIN_IP, sinon ouvert à tout internet (comme avant, avec cet avertissement)
ufw allow 80/tcp
ufw allow 443/tcp
if [ -n "$ADMIN_IP" ]; then
  ufw allow from "$ADMIN_IP" to any port 22 proto tcp
  ufw delete allow OpenSSH >/dev/null 2>&1 || true
else
  ufw allow OpenSSH
  echo "ATTENTION : SSH (port 22) reste ouvert à tout internet. Relance avec ADMIN_IP=ton_adresse pour le réserver à ta connexion."
fi
ufw --force enable
# SSH : clé seulement, jamais root, pas de X11 ; fail2ban (déjà actif sur SSH sous Ubuntu) écarte ceux qui essaient trop souvent.
# Posé seulement si le compte qui lance l'installation a déjà une clé SSH : sans elle, couper le mot de passe fermerait le serveur.
UTILISATEUR="${SUDO_USER:-}"
DOSSIER_UTILISATEUR=""
[ -n "$UTILISATEUR" ] && [ "$UTILISATEUR" != root ] && DOSSIER_UTILISATEUR=$(getent passwd "$UTILISATEUR" | cut -d: -f6)
if [ -n "$DOSSIER_UTILISATEUR" ] && [ -s "$DOSSIER_UTILISATEUR/.ssh/authorized_keys" ]; then
  sauve /etc/ssh/sshd_config.d/00-argoveil.conf
  cat > /etc/ssh/sshd_config.d/00-argoveil.conf <<SSH
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
X11Forwarding no
SSH
  if sshd -t; then systemctl reload ssh; else rm -f /etc/ssh/sshd_config.d/00-argoveil.conf; echo "réglages SSH refusés par sshd -t : retirés"; fi
else
  echo "ATTENTION : réglages SSH (clé seulement, pas de root) non posés : lance l'installation avec sudo depuis un compte qui a une clé SSH (~/.ssh/authorized_keys)."
fi
systemctl enable --now fail2ban
systemctl daemon-reload
systemctl enable argoveil-chef argoveil-site argoveil-site-maj.timer argoveil-site-maj.path
systemctl enable --now argoveil-site-compte.timer
systemctl start argoveil-site-maj.path
systemctl restart argoveil-chef  # le service a pu changer (secret de Caddy)
systemctl restart caddy  # pas « reload » : sans administration, Caddy ne se recharge que par un redémarrage
echo "Installé. Suite : README.md, « Déménager la base »."
