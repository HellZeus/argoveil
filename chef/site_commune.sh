#!/bin/sh
# Linux : même rôle que site_commune.cmd. Avis donnés sur le site notés (indication pour l'équipe), puis faits validés et en attente copiés dans le dossier du site.
#   [VOTES=FICHIER] site_commune.sh DONNEES_DU_CHEF DOSSIER_DU_SITE FICHIER_DES_MOTS_PRIVES
# VOTES : où le site dépose son lot d'avis (serveur loué : /var/lib/argoveil-echange/votes.jsonl, écrit par le compte du site). Le chef vérifie chaque ligne,
# puis écrit l'accusé de réception (DOSSIER_DU_SITE/donnees_site/votes_recus.json) : le site ne renvoie que la suite.
# Les avis du site ne valident ni ne rejettent jamais un fait : aucun nom du site n'est rattaché à une invitation (plus d'alias).
# Un mauvais fichier d'avis ne doit jamais arrêter la mise à jour du site : cette étape est la seule qui peut échouer sans conséquence.
set -e
cd "$(dirname "$0")/.."
rm -f "$1/rafraichir"  # signal du chef après un retrait (argoveil-site-maj.path) : effacé AVANT de recalculer, un retrait plus récent le rallume
python3 -I -X utf8 chef/chef.py "$1" votes "${VOTES:-$2/donnees_site/votes.jsonl}" "$2/donnees_site/votes_recus.json" || echo "avis du site : fichier ignoré (le site continue)"
python3 -I -X utf8 chef/chef.py "$1" site "$1/site/faits.jsonl"
# positions et liens du ciel (galaxie) ; sans numpy, le site garde son rangement simple
python3 -I -X utf8 cycle/ciel_places.py "$1/site" || echo "ciel : positions non recalculées"
FOUILLE_MOTS="$3" python3 -I -X utf8 site/web.py preparer "$1/site/faits.jsonl" "$2"
