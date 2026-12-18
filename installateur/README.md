# Installateur d'Argoveil
- **Quoi** : `fabriquer.py` réunit les fichiers publiables et un Python à part dans `Argoveil-<version>.exe` (Inno Setup, `argoveil.iss`). La fouille passe d'abord et arrête tout si elle trouve un mot privé.
- **Pourquoi** : installer sans Python ni droits d'administrateur, avec raccourci et désinstallation.
- **Installé dans** : `%LOCALAPPDATA%\Programs\Argoveil` par défaut (modifiable), environ 36 Mo. La base est dans `donnees\`, jamais touchée par une mise à jour ni par la désinstallation.
- **Python** : archive « embeddable-amd64 » de python.org ; contrôler son sha256 avec `windows-<version>.json` du même dossier.
- **Moteur vidéo** : installé depuis la fenêtre d'Argoveil (`app\moteur_video.py`), dans `<disque>:\Argoveil_moteur` (environ 20 Go). La désinstallation demande avant de l'effacer.
- **Mise à jour** : `FermerArgoveil` ferme tout `python.exe`/`pythonw.exe` du dossier `python\` d'Argoveil juste avant l'effacement ; sans cela, un programme resté ouvert arrêtait l'installation (« code 5 ») et laissait le logiciel à moitié effacé.
- **À savoir** : le fichier n'est pas signé, donc Windows peut afficher un avertissement. Inno Setup demande une licence pour un usage commercial.
- **Annuler** : désinstaller depuis Windows, puis effacer `donnees\` soi-même si on n'en veut plus.
