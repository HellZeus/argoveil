# Fonctionnement technique (prototype)

**Quoi** : un logiciel qui regarde des vidéos de tutoriels pendant que l'ordinateur ne sert pas. Il en tire des faits, les vérifie sur le web avec une IA locale (Qwen), et les range dans une base. Une fenêtre montre tout en direct.

**Pourquoi** : pour le donner à d'autres personnes, qui font grandir leur base ou la base commune.

## Lancer
- Double-clic sur `LANCER.vbs`. Les données vont dans `donnees\`, à côté du logiciel.
- Autre dossier de données : `pythonw app\serveur.py <dossier>`.
- Fenêtre : http://127.0.0.1:8771. Au premier lancement, le tuto s'affiche, puis les choix.

## Ce qu'il faut (prototype)
- Windows, carte NVIDIA, Python 3.11 ou plus dans le PATH.
- YT2MD installé (projet libre, licence MIT, github.com/lfpoulain/yt2md) avec ses modèles. Son dossier `code` est à indiquer dans les choix. L'installateur `.exe` le fera en phase 5.

## Organisation
- `app\` : fenêtre (`serveur.py`, `page.html`), travailleur (pause, reprise, ordre des étapes), détection des jeux (`garde.py`).
- `app\chercher.py` : onglet « Chercher », recherche par les mots (SQLite FTS5, sans IA, marche pendant une pause). Mesuré sur 29 questions et 3 981 faits : bonne réponse en premier 16 fois, dans les 5 premières 22 fois, 0,13 s au plus.
- `moteur\` : analyse vidéo (copie adaptée du lot YT2MD). Elle reprend image par image après une pause.
- `cycle\` : tri, vérification et pages web par Qwen. Chaque étape reprend au fait près.
- `REGLAGES_FORMAT.md` : le contrat entre les trois.

## Pause et reprise
- Pause en moins de 5 s si un jeu, un plein écran, un programme choisi, la carte graphique prise ou les heures l'exigent.
- L'étape est arrêtée net (arbre entier), puis relancée : elle reprend où elle en était.
- La reprise se fait toute seule après le délai choisi, ou sur le bouton « Reprendre ».

## Banc d'essai : épreuve réelle (14/12/2026)
- **Quoi** : après l'épreuve synthétique (premier filtre rapide), le banc fait une épreuve réelle : il télécharge 3 vidéos YouTube publiques (yt-dlp, image seule, 720 lignes au plus), en extrait 15 groupes d'images, lit 8 pages web en direct, puis mesure pour chaque modèle la lecture du texte à l'écran, l'accord de vérification et le rappel du tri. La précision devient la moyenne de ces trois parties.
- **Pourquoi** : l'épreuve synthétique était trop facile (tous les Qwen 9B et 4B à 100 %) et choisissait le 4B IQ3, qui échoue sur de vraies vidéos.
- **Droits** : le corrigé `app\epreuve\reelle.json` ne contient que des identifiants de vidéos, des instants, des adresses de pages et des mots courts attendus. Aucune image, vidéo ni page n'est livrée : tout est téléchargé chez l'utilisateur puis effacé (environ 60 Mo en pointe). Vidéo ou page disparue : cette partie est sautée et notée dans `resultats.json` (`reelle.notes`).
- **Durée** : environ 40 s de préparation, puis 1,5 à 4 min de plus par modèle (RTX 2080 Ti).
- **Annuler** : `app\banc.avant_epreuve_reelle_20261214.py`, `BANC_FORMAT.avant_epreuve_reelle_20261214.md` et `README.avant_epreuve_reelle_20261214.md` sont les copies d'avant. Les remettre à la place des fichiers actuels et supprimer `app\epreuve\reelle.json`. Sans `reelle.json`, le banc ne fait que l'épreuve synthétique.

## Tests
`python -I app\garde.py test`, `python -I app\travailleur.py test`, `python -I app\serveur.py test`, `python -I app\chercher.py test`, `python -I cycle\cycle_local.py test`, `python -I app\banc.py test`.

## Confidentialité
- Aucune donnée de l'auteur dans le paquet. Fouille avant chaque version : le script de fouille ne doit trouver aucun chemin, adresse ou nom de l’auteur.
- La recherche web (Keenable, public) reçoit le texte des faits à vérifier : c'est dit dans le tuto.

## Annuler
Supprimer le dossier `Logiciel_Cycle` (et `Logiciel_Cycle_essai` s'il existe). Rien d'autre n'est modifié sur l'ordinateur.
