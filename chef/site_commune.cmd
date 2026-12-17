@echo off
rem Site de la base commune : faits valides et en attente, avec leur categorie, copies dans le dossier du site (il les relit tout seul).
rem Une tache planifiee le lance chaque heure.
rem   site_commune.cmd DONNEES_DU_CHEF DOSSIER_DU_SITE FICHIER_DES_MOTS_PRIVES
cd /d "%~dp0.."
python -I -X utf8 chef\chef.py "%~1" site "%~1\site\faits.jsonl" || exit /b 1
set "FOUILLE_MOTS=%~3"
python -I -X utf8 site\web.py preparer "%~1\site\faits.jsonl" "%~2"
