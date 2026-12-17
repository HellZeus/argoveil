@echo off
rem Site de la base commune : avis donnes sur le site comptes, puis faits valides et en attente copies dans le dossier du site (il les relit tout seul).
rem Une tache planifiee le lance chaque heure.
rem   site_commune.cmd DONNEES_DU_CHEF DOSSIER_DU_SITE FICHIER_DES_MOTS_PRIVES [nom_sur_le_site=volontaire]
rem Le dernier : la personne qui a partage les faits (ex. jean=pc_jean), pour que son avis sur ses propres faits ne compte pas.
cd /d "%~dp0.."
python -I -X utf8 chef\chef.py "%~1" votes "%~2\donnees_site\votes.jsonl" %4 || exit /b 1
python -I -X utf8 chef\chef.py "%~1" site "%~1\site\faits.jsonl" || exit /b 1
set "FOUILLE_MOTS=%~3"
python -I -X utf8 site\web.py preparer "%~1\site\faits.jsonl" "%~2"
