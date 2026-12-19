# Phase 2 : banc d'essai — contrat entre les fichiers (interne au prototype)

## app/machine.py
- `mesurer() -> dict` : {"gpu": [{"nom", "vram_go", "pilote"}], "cpu": {"nom", "coeurs"}, "ram_go", "disques": [{"lettre", "libre_go", "total_go"}]}. Lecture seule, sans droits admin, < 10 s.
- `vitesse_disque(lettre) -> float` : Mo/s en écriture (fichier d'essai de 256 Mo dans <lettre>:\CycleConnaissances_essai\, effacé ensuite).
- `candidats(mesure) -> list` : entrées de `app/catalogue.json` qui tiennent dans la mémoire graphique (marge comprise), de la plus précise à la plus légère.
## app/catalogue.json
Liste de modèles : {"id", "nom", "role": "texte_images", "taille_go", "vram_min_go", "fichiers": [{"url", "nom", "taille", "sha256" (si connu)}], "licence"}.
## app/telechargement.py
- `telecharger(entree, dossier, avance=lambda fait_octets, total_octets: None)` : reprend un téléchargement coupé (en-tête Range), vérifie la taille (et sha256 si connu), écrit en .part puis renomme. Lève une erreur claire si la place manque.
## app/banc.py
- `lancer(dossier_modeles, dossier_essai, avance=lambda texte, fait, total: None, essayer_modele=None) -> dict` : écrit et renvoie `<donnees>\banc\resultats.json` :
  {"date", "machine": mesurer(), "modeles": [{"id", "vitesse_faits_min", "vitesse_images_min", "precision" (0-1), "citations_exactes" (0-1), "refuse": bool, "raison"}],
   "methodes": {"encodage": {"nvenc_s", "cpu_s", "choix"}, "taille_groupe": {"3": s, "5": s, "8": s, "choix"}}, "choix": {"modele", "encodage", "taille_groupe", "par": "regles|ia", "pourquoi"}}
- `choisir(resultats) -> dict` : règles sans IA (précision d'abord : refus sous 0,7 ; ensuite le plus rapide).
- `pour_ia(resultats) -> str` : texte court qui résume les mesures pour que l'IA reliée choisisse (elle répond par un JSON {"modele","encodage","taille_groupe","pourquoi"}).
- Jeu d'épreuve dans `app/epreuve/` : fabriqué par nous (aucun contenu protégé) : une vidéo synthétique (ffmpeg + voix Windows) avec du texte à l'écran connu, 10 faits avec leur bonne réponse et la citation attendue, une page HTML écrite par nous.
## Épreuve réelle (14/12/2026) : `app/epreuve/reelle.json`
Pourquoi : l'épreuve synthétique ne départageait pas les modèles (9B et 4B à 100 %, 4B IQ3 choisi).
- Corrigé, sans image, vidéo ni texte de page : `{"groupes": [{"v": id de vidéo YouTube, "ms": [5 instants en ms], "mots": [≤ 20 mots de 4 signes et plus, vus à l'écran dans au moins 2 de 3 lectures du 9B]}], "faits": [{"sujet", "texte", "type", "statut" (celui du 9B), "pages": [adresses lues par le 9B]}], "tri": [{"v", "mots": [mots-clés attendus dans un fait relevé]}]}`. 15 groupes (3 vidéos), 8 faits, 8 tris ; 6 faits depuis la 0.9.31 : deux pages web avaient changé et faisaient presque refuser le bon modèle (0,62 à 0,66 pour un seuil de 0,65).
- `preparer_reelle(dossier, ffmpeg)` : yt-dlp (image seule, 720 lignes au plus) puis ffmpeg (une image à chaque instant, largeur 640) ; pages web lues une fois pour tous les modèles. Contexte : `{"groupes", "faits", "tri", "web", "notes", "octets", "s_preparation"}`. Vidéo indisponible : ses groupes et ses tris sont sautés. Page devenue illisible : le fait est sauté. Tout est noté dans `resultats.json` : `"reelle": {"notes", "groupes", "faits", "tri", "disque_mo", "s_preparation"}`. Dossier des vidéos effacé en fin de banc.
- `essai_reel(url, reel)` : `reel_images` = part des mots attendus retrouvés dans le texte lu (moyenne par groupe ; consigne système et instants comme le moteur d'analyse, température 0) ; `reel_tri` = part des tris retrouvés (Qwen reçoit les lectures du modèle, consigne de `qwen_tri.py`, tous les mots-clés d'un tri dans un même fait) ; `reel_verif` = part des faits dont le statut est celui du 9B (le vrai `qwen_verif.chercher_preuves`, avec la liste de pages fixe à la place de la recherche web).
- Par modèle : `precision_synth` (épreuve synthétique, premier filtre : sous 0,7 l'épreuve réelle n'est pas faite), `reel_images`, `reel_verif`, `reel_tri`, `s_reel`. `precision` = moyenne des parties réelles mesurées.
- Refus : moyenne sous `SEUIL_PRECISION_REEL` (0,65) ou une partie sous son plancher `SEUIL_REEL` (images 0,5 ; vérification 0,6 ; tri 0,25). Sans épreuve réelle : seuil 0,7 comme avant.
- Origine des seuils (mesures du 14/12/2026, RTX 2080 Ti 11 Go, `resultats.json` du vrai essai) : moyenne (images / vérification / tri) : 9B Q4 0,74 (0,73 / 1,00 / 0,50) ; 9B Q3 0,67 ; 4B Q4 0,57 (0,59 / 0,75 / 0,38) ; MiniCPM 0,50 ; Gemma 3 12B IQ3 0,47 ; 4B IQ3 0,41 (0,36 / 0,38 / 0,50). 0,65 = milieu entre le 9B Q4 et le meilleur refusé (4B Q4). Planchers : entre le pire refusé et le pire accepté de chaque partie. Le 9B Q3 passe mais, à plus de 5 points du Q4, n'est pas choisi.
- Limites : petit échantillon (15 / 8 / 8), mots attendus tirés du 9B (il a donc un léger avantage), pages web qui bougent. Une consigne « recopie tout le texte » donnait 9B 0,66 et 4B Q4 0,71 (aucune séparation) : la forme du moteur d'analyse sépare mieux. Les marges (0,74 contre 0,65) sont minces : à refaire si le corrigé change.
- `lancer(..., preparer_reel=preparer_reelle)` : `None` = pas d'épreuve réelle (tests). `ctx["note"](texte)` écrit une ligne d'avancement par partie.

## reglages.json (ajouts)
"ia_reliee": "aucune|mcp|cle", "disque": "D", "dossier_modeles": "...", "banc": {"fait": bool, "date", "choix": {...}}
