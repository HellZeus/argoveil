# Format partagé entre app/, moteur/ et cycle/ (contrat interne du prototype)

Variables d'environnement données par app/travailleur.py à chaque sous-programme :
- CYCLE_DONNEES : dossier des données de la personne (base, file, avancements). Tout s'écrit dedans.
- CYCLE_REGLAGES : chemin de reglages.json.
- CYCLE_YT2MD : dossier du code YT2MD installé (contient worker/, models/, .venv/).
- CYCLE_ANALYSES : dossier des analyses finies (<id>.md + <id>.json), = CYCLE_DONNEES\analyses.
- CYCLE_TRAVAIL : dossier de travail du moteur vidéo, dans le cache de YT2MD (`cache\argoveil_<signature>`), qui refuse tout fichier hors de son dossier.

reglages.json (exemple) :
{
  "premier_lancement_fait": false,
  "base": "les_deux (aide la base commune, au départ) | ma_base",
  "commune_demandee": "date de la dernière question « veux-tu aider ? »",
  "commune_choix": "" (pas encore répondu) | chez_moi | commune (0.9.0 : remplace base et commune_lire)",
  "buts": {"minecraft-serveur": "phrase du but", "...": "..."},
  "pauses": ["sujet qui attend"],
  "priorites": ["sujet traité avant les autres, et avant eux les vidéos"],
  "veille": {"outils-ia": "mots à suivre, séparés par des virgules"},
  "reprise": "auto | demander",
  "delai_reprise_min": 5,
  "pause_programmes": ["obs64.exe"],
  "heures": {"debut": "00:00", "fin": "23:59"},
  "yt2md": "C:\\...\\yt2md\\code",
  "modele_gguf": "Qwen3.5-9B-Q4_K_M.gguf",
  "analyse": "qwen (par défaut, sur ce PC) | astra (Codex de la personne, la vidéo part chez OpenAI ; 0.9.1)",
  "context7": false,
  "langue": "fr | en (0.9.2 ; défaut : français si Windows est en français, sinon anglais)"
}
modele_gguf : nom du fichier, chemin depuis dossier_modeles, ou chemin complet. yt2md et dossier_modeles sont remplis par l'installation du moteur (app\moteur_video.py).
context7 : true seulement si la personne l'a coché. Absent ou false : rien n'est envoyé à Context7.

Questions : la fenêtre dépose une demande par fichier dans CYCLE_DONNEES\questions_a_ajouter\*.json
({"question": "...", "theme": "..."} ou {"arreter": "Q003"}). Seule l'étape « questions » écrit base\questions.jsonl.

Fichiers d'avancement (lus par la fenêtre) : CYCLE_DONNEES\avancement\<etape>.json
{"etape": "tri", "total": 10, "fait": 3, "ecoule_s": 42, "en_cours": "...", "derniers": ["HH:MM  ..."], "fini": false}

Règle d'arrêt : n'importe quel sous-programme peut être tué à tout moment (arbre entier). Relancé, il reprend
là où il en était : chaque unité finie est écrite tout de suite sur disque et sautée au prochain passage.
