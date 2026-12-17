#!/bin/sh
# Linux : même rôle que site_commune.cmd. Avis donnés sur le site comptés, puis faits validés et en attente copiés dans le dossier du site.
#   site_commune.sh DONNEES_DU_CHEF DOSSIER_DU_SITE FICHIER_DES_MOTS_PRIVES [nom_sur_le_site=volontaire]
set -e
cd "$(dirname "$0")/.."
python3 -I -X utf8 chef/chef.py "$1" votes "$2/donnees_site/votes.jsonl" ${4:+"$4"}
python3 -I -X utf8 chef/chef.py "$1" site "$1/site/faits.jsonl"
FOUILLE_MOTS="$3" python3 -I -X utf8 site/web.py preparer "$1/site/faits.jsonl" "$2"
