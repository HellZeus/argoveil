@echo off
rem Site de la base commune : avis donnes sur le site notes (indication pour l'equipe), puis faits valides et en attente copies dans le dossier du site (il les relit tout seul).
rem Une tache planifiee le lance chaque heure.
rem   site_commune.cmd DONNEES_DU_CHEF DOSSIER_DU_SITE FICHIER_DES_MOTS_PRIVES
rem Les avis du site ne valident ni ne rejettent jamais un fait. Le chef ecrit l'accuse de reception dans donnees_site\votes_recus.json.
cd /d "%~dp0.."
del "%~1\rafraichir" 2>nul
python -I -X utf8 chef\chef.py "%~1" votes "%~2\donnees_site\votes.jsonl" "%~2\donnees_site\votes_recus.json" || echo avis du site : fichier ignore
python -I -X utf8 chef\chef.py "%~1" site "%~1\site\faits.jsonl" || exit /b 1
set "FOUILLE_MOTS=%~3"
python -I -X utf8 site\web.py preparer "%~1\site\faits.jsonl" "%~2"
