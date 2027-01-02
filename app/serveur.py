"""Le logiciel « Argoveil » : fenêtre locale (http://127.0.0.1:8771) + travailleur en fond.
Lancer : pythonw serveur.py [dossier_des_donnees]   (par défaut : <logiciel>\\donnees)
Ouvre la fenêtre ; si le logiciel tourne déjà, ouvre juste la fenêtre.  Test : python -I serveur.py test"""
import ctypes
import importlib
import json
import os
import re
import shutil
import socket
import sqlite3
import stat
import subprocess
import sys
import threading
import time
import urllib.error
import zipfile
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
sys.path.append(str(ICI.parent / "moteur"))
import astra  # noqa: E402
import chercher as R  # noqa: E402
import connexion as C  # noqa: E402
import documents as D  # noqa: E402
import maj as M  # noqa: E402
import moteur_video as V  # noqa: E402
import rapport as Rapport  # noqa: E402
import sauvegardes as B  # noqa: E402
import travailleur as T  # noqa: E402
import zone as Z  # noqa: E402
import cles  # noqa: E402
import comptes as suivis  # noqa: E402

PORT = 8771
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
CLE_INVITATION = re.compile(r"[A-Za-z0-9_-]{16,200}")

# ---------- Langue (0.9.2) : le français est le texte d'origine, l'anglais vient de cette table (texte exact, ou modèle avec {}) ----------
TRADUCTIONS = {
    "Colle le lien d’une chaîne YouTube ou d’un compte TikTok.": "Paste the link of a YouTube channel or a TikTok account.",
    "Instagram ne laisse pas suivre un compte sans s’y connecter. Beaucoup de créateurs publient aussi sur TikTok ou YouTube : colle plutôt ce lien-là.":
        "Instagram doesn’t let you follow an account without signing in. Many creators also post on TikTok or YouTube: paste that link instead.",
    "Ce lien ne mène pas à un compte. Ouvre la page de la chaîne ou du compte, puis copie son adresse.": "This link doesn’t lead to an account. Open the channel or account page, then copy its address.",
    "Tu suis déjà ce compte.": "You already follow this account.",
    "Tu suis déjà 50 comptes. Retires-en un d’abord.": "You already follow 50 accounts. Remove one first.",
    "Choix inconnu.": "Unknown choice.",
    "Une opération est déjà en cours.": "An operation is already running.",
    "Choisis d'abord un disque.": "Pick a drive first.",
    "Ce n'est pas une invitation valable : colle tout le contenu du fichier reçu, accolades comprises.":
        "This is not a valid invitation: paste the whole content of the file you received, curly braces included.",
    "Cette invitation ne pointe pas vers la base commune officielle : elle est refusée, ta clé ne part nulle part.":
        "This invitation does not point to the official shared base: it is refused, your key goes nowhere.",
    "Pas assez de place : {} Go libres, il en faut {}.": "Not enough space: {} GB free, {} needed.",
    "Ta carte {} n'a que {} Go de mémoire ; l'analyse des vidéos en demande au moins 6.":
        "Your card {} has only {} GB of memory; video analysis needs at least 6.",
    "L'analyse des vidéos demande une carte graphique NVIDIA d'au moins 6 Go, ou AMD d'au moins 8 Go.": "Video analysis needs an NVIDIA graphics card with at least 6 GB, or an AMD one with at least 8 GB.",
    "La version légère est prête.": "The light version is ready.",
    "Le moteur vidéo est prêt.": "The video engine is ready.",
    "Installation arrêtée. Ce qui est téléchargé est gardé.": "Installation stopped. What was downloaded is kept.",
    "Cette version d'Argoveil est incomplète : réinstalle-la.": "This version of Argoveil is incomplete: reinstall it.",
    "Un moteur installé à la main est déjà branché (Réglages).": "An engine installed by hand is already connected (Settings).",
    "Le banc d'essai ne connaît pas encore les cartes AMD : le modèle est déjà choisi selon la mémoire de ta carte.":
        "The benchmark does not support AMD cards yet: the model is already chosen from your card's memory.",
    "Le banc d'essai n'est pas encore installé.": "The benchmark is not installed yet.",
    "Disque inconnu ou banc pas encore installé.": "Unknown drive, or benchmark not installed yet.",
    "Disque inconnu.": "Unknown drive.",
    "Choix d'IA inconnu.": "Unknown AI choice.",
    "Je n'ai pas pu mettre la clé dans le coffre de Windows ({}). Elle n'est pas gardée.":
        "I could not put the key in the Windows vault ({}). It is not kept.",
    "Il faut saisir la clé.": "You need to enter the key.",
    "Cette clé n'a pas la bonne forme. Recopie-la en entier.": "This key does not have the right format. Copy it in full.",
    "Je n'ai pas pu ranger la clé dans le coffre de Windows. Elle n'est pas gardée.": "I could not put the key in the Windows vault. It is not kept.",
    "Obscura lit une page en ce moment. Réessaie dans une minute.": "Obscura is reading a page right now. Try again in a minute.",
    "Rien à télécharger : fais d'abord le banc d'essai.": "Nothing to download: run the benchmark first.",
    "Ce modèle est refusé ou inconnu.": "This model is refused or unknown.",
    "Le moteur d'analyse n'est pas encore installé.": "The analysis engine is not installed yet.",
    "Téléchargement…": "Downloading…",
    "Téléchargement de {}…": "Downloading {}…",
    "Téléchargement de {}": "Downloading {}",
    "Démarrage…": "Starting…",
    "Choix du modèle": "Choosing the model",
    "Banc d'essai terminé": "Benchmark finished",
    "Modèle téléchargé": "Model downloaded",
    "Le banc d'essai s'est arrêté : {}": "The benchmark stopped: {}",
    "Tu n'as pas accès au dossier sur C:. Le moteur sera installé dans ton dossier personnel. Démarrage…":
        "You have no access to the folder on C:. The engine will be installed in your personal folder. Starting…",
    "Confirme d’abord la suppression.": "Confirm the deletion first.",
    "Ce document n’est plus dans la liste.": "This document is no longer in the list.",
    "Document supprimé avec les informations qui en viennent.": "Document deleted, along with the information that came from it.",
    "Écris une courte phrase pour décrire le problème.": "Write a short sentence describing the problem.",
    "Prépare d’abord le rapport.": "Prepare the report first.",
    "Tu as déjà envoyé beaucoup de rapports aujourd’hui. Réessaie demain.": "You have already sent many reports today. Try again tomorrow.",
    "Ce PC n’est pas inscrit à la base commune : copie le rapport et envoie-le toi-même.": "This PC is not registered with the shared base: copy the report and send it yourself.",
    "Le rapport n’a pas pu partir. Copie-le et envoie-le toi-même.": "The report could not be sent. Copy it and send it yourself.",
    "Dossier Sauvegardes ouvert.": "Backups folder opened.",
    "Action inconnue.": "Unknown action.",
    "Confirme d’abord la restauration.": "Confirm the restore first.",
    "Attends la fin de l’installation ou du banc d’essai.": "Wait for the installation or the benchmark to finish.",
    "Sauvegarde créée dans le dossier Sauvegardes.": "Backup created in the Backups folder.",
    "Restauration terminée. L’ancien état est dans le dossier Sauvegardes. Clique sur Reprendre quand tu veux.":
        "Restore finished. The previous state is in the Backups folder. Click Resume whenever you like.",
    "La restauration s’est arrêtée. Ferme et rouvre Argoveil pour retrouver les données d’avant.":
        "The restore stopped. Close and reopen Argoveil to get your earlier data back.",
    "L’opération s’est arrêtée. Vérifie que le disque a assez de place et que le fichier est accessible.":
        "The operation stopped. Check that the drive has enough space and that the file is reachable.",
    "Une lecture est en cours. Réessaie dans un instant.": "A reading is in progress. Try again in a moment.",
    "Choisis un fichier non vide de 10 Mo au plus.": "Pick a non-empty file of 10 MB at most.",
    "Un autre document est en cours d’ajout. Réessaie dans un instant.": "Another document is being added. Try again in a moment.",
    "Le fichier n’a pas été reçu en entier.": "The file was not received in full.",
    "Le nom du fichier est illisible.": "The file name is unreadable.",
    "Le document n’a pas pu être copié.": "The document could not be copied.",
    "Choisis un nom de sujet valide.": "Pick a valid topic name.",
    "Cette proposition ne sert plus : tes sujets ont changé depuis.": "This suggestion is no longer needed: your topics have changed since.",
    "Version légère pour ton PC. Pour analyser des vidéos, il faut une carte graphique NVIDIA d'au moins 6 Go, ou AMD d'au moins 8 Go, et ton PC n'en a pas. Avec la version légère, tu cherches dans la base commune (par mots et par le sens) et ton IA peut s'en servir ; tu ne peux pas analyser tes propres vidéos. 1,3 Go à télécharger, plus 2,5 Go pour l'IA qui vérifie des faits sur le processeur (lent) si tu choisis la base commune.":
        "Light version for your PC. To analyze videos you need an NVIDIA graphics card with at least 6 GB, or an AMD one with at least 8 GB, and your PC has none. With the light version you search the shared base (by words and by meaning) and your AI can use it; you cannot analyze your own videos. 1.3 GB to download, plus 2.5 GB for the AI that checks facts on the processor (slow) if you choose the shared base.",
    "Le quota où ChatGPT s'arrête va de 0 (sans limite) à 95 %.": "The quota where ChatGPT stops goes from 0 (no limit) to 95%.",
    "ChatGPT travaille déjà sans rien installer. Pour que l'IA du PC prenne le relais quand ChatGPT s'arrête, il faut 1,3 Go de plus, puis 2,5 Go si tu choisis la base commune, et 4 Go de mémoire libre. Tu pourras aussi chercher par le sens.":
        "ChatGPT already works without installing anything. For the AI on your PC to take over when ChatGPT stops, you need 1.3 GB more, then 2.5 GB if you choose the shared base, and 4 GB of free memory. You will also be able to search by meaning.",
    "ChatGPT travaille déjà sans rien installer. Avec 1,3 Go de plus, tu peux aussi chercher par le sens dans la base commune.":
        "ChatGPT already works without installing anything. With 1.3 GB more, you can also search the shared base by meaning.",
    "Version légère pour ton PC. Pour analyser des vidéos, il faut une carte graphique NVIDIA d'au moins 6 Go, ou AMD d'au moins 8 Go, et ton PC n'en a pas. Avec la version légère, tu cherches dans la base commune (par mots et par le sens) et ton IA peut s'en servir ; tu ne peux pas analyser tes propres vidéos. 1,3 Go à télécharger.":
        "Light version for your PC. To analyze videos you need an NVIDIA graphics card with at least 6 GB, or an AMD one with at least 8 GB, and your PC has none. With the light version you search the shared base (by words and by meaning) and your AI can use it; you cannot analyze your own videos. 1.3 GB to download.",
    "Mise à jour en cours": "Update in progress",
    "Argoveil se ferme, s’installe et se rouvre tout seul dans une minute. Tu peux fermer cet onglet.":
        "Argoveil closes, installs and reopens by itself within a minute. You can close this tab.",
    "Lien périmé": "Expired link",
    "Ouvre Argoveil : la mise à jour s’y trouve, dans un cadre en haut de l’accueil.":
        "Open Argoveil: the update is there, in a box at the top of the home page.",
    # premier lancement, moteur, téléchargements et raisons de pause (textes de machine.py, moteur_video.py, telechargement.py, maj.py, garde.py)
    "Je ne trouve aucune carte NVIDIA ou AMD utilisable.":
        "I can't find a usable NVIDIA or AMD card.",
    "Le pilote de ta carte NVIDIA manque.":
        "The driver for your NVIDIA card is missing.",
    "Je n'ai pas pu vérifier ta carte.":
        "I couldn't check your card.",
    "Ta carte graphique ne convient pas : il faut une carte NVIDIA de 6 Go au moins, ou AMD de 8 Go au moins. Tu peux quand même lire et chercher dans une base.":
        "Your graphics card isn't suitable: you need an NVIDIA card with at least 6 GB, or an AMD card with at least 8 GB. You can still read and search a base.",
    "Ta carte NVIDIA ne répond pas : son pilote manque ou la carte est en erreur. Installe le pilote depuis le site de NVIDIA, puis rouvre Argoveil.":
        "Your NVIDIA card does not respond: its driver is missing or the card has an error. Install the driver from the NVIDIA website, then reopen Argoveil.",
    "Ton pilote NVIDIA est trop ancien. Mets-le à jour, puis rouvre Argoveil.":
        "Your NVIDIA driver is too old. Update it, then reopen Argoveil.",
    "Ta carte {} a {} Go de mémoire : il en faut au moins 6.":
        "Your card {} has {} GB of memory: at least 6 are needed.",
    "La carte AMD n'est pas utilisable : mets à jour son pilote (application AMD ou amd.com), puis relance.":
        "The AMD card can't be used: update its driver (AMD app or amd.com), then try again.",
    "Ta carte NVIDIA est trop ancienne pour le moteur.":
        "Your NVIDIA card is too old for the engine.",
    "Écris un chemin complet, par exemple D:\\Outils\\Argoveil_moteur.":
        "Write a full path, for example D:\\Outils\\Argoveil_moteur.",
    "Choisis un dossier sur un disque de cet ordinateur, pas sur le réseau.":
        "Choose a folder on a disk of this computer, not on the network.",
    "Choisis un dossier séparé d'Argoveil et de ta base.":
        "Choose a folder separate from Argoveil and from your base.",
    "Le dossier {} existe déjà et contient autre chose. Renomme-le, ou choisis un autre disque.":
        "The folder {} already exists and contains something else. Rename it, or choose another disk.",
    "Choisis un dossier au nom plus court : Windows limite la longueur des chemins.":
        "Choose a folder with a shorter name: Windows limits path length.",
    "Choisis un dossier sans accent : un des programmes ne les accepte pas.":
        "Choose a folder without accents: one of the programs doesn't accept them.",
    "Il manque un composant de Microsoft (Visual C++). Installe-le depuis https://aka.ms/vs/17/release/vc_redist.x64.exe (Windows peut demander le mot de passe d'un administrateur du PC), puis reviens ici.":
        "A Microsoft component (Visual C++) is missing. Install it from https://aka.ms/vs/17/release/vc_redist.x64.exe (Windows may ask for the password of an administrator of this PC), then come back here.",
    "Windows refuse de créer le dossier {}. Choisis un autre dossier ci-dessous.":
        "Windows refuses to create the folder {}. Choose another folder below.",
    "Vérification des adresses de téléchargement…":
        "Checking the download addresses…",
    "Téléchargement — IA : {}":
        "Downloading — AI: {}",
    "Téléchargement — Programmes":
        "Downloading — Programs",
    "Téléchargement — Programme":
        "Downloading — Program",
    "Téléchargement — Bibliothèques":
        "Downloading — Libraries",
    "Mise en place des programmes":
        "Setting up the programs",
    "Mise en place des bibliothèques (quelques minutes)":
        "Setting up the libraries (a few minutes)",
    "Contrôle du moteur":
        "Checking the engine",
    "La carte graphique n'est pas utilisable : mets à jour le pilote NVIDIA (application NVIDIA ou nvidia.com), puis relance.":
        "The graphics card can't be used: update the NVIDIA driver (NVIDIA app or nvidia.com), then try again.",
    "Un fichier n'est plus disponible en ligne. Mets Argoveil à jour, ou réessaie plus tard.":
        "A file is no longer available online. Update Argoveil, or try again later.",
    "Le serveur a refusé le téléchargement de {} (erreur {}). Ce qui est reçu est gardé. Relance pour reprendre.":
        "The server refused the download of {} (error {}). What was received is kept. Start again to resume.",
    "La connexion s'est coupée pendant le téléchargement de {}. Ce qui est reçu est gardé. Relance pour reprendre.":
        "The connection dropped while downloading {}. What was received is kept. Start again to resume.",
    "Le fichier {} est plus gros que prévu. Il a été effacé.":
        "The file {} is larger than expected. It was deleted.",
    "Le fichier {} est abîmé (empreinte différente). Il a été effacé. Relance pour le télécharger.":
        "The file {} is damaged (different fingerprint). It was deleted. Start again to download it.",
    "Pas assez de place sur ce disque : il faut encore {} Go et il en reste {} Go. Choisis un autre disque ou libère de la place.":
        "Not enough space on this disk: {} GB more are needed and {} GB are left. Choose another disk or free up some space.",
    "La mise à jour n'a pas pu être téléchargée : {}.":
        "The update couldn't be downloaded: {}.",
    "il reste {} % de ton quota ChatGPT, gardés pour toi":
        "{} % of your ChatGPT quota is left, kept for you",
    "plus de quota ChatGPT pour le moment":
        "no ChatGPT quota left for now",
    "quota ChatGPT illisible (ouvre Codex et vérifie que tu es connecté)":
        "ChatGPT quota can't be read (open Codex and check that you're signed in)",
    astra.ABSENT:
        "Codex not found on this PC. Install OpenAI's Codex app and sign in, or choose another AI in the Settings",
    "Codex n'est pas connecté à ton compte ChatGPT (ouvre Codex et connecte-toi)":
        "Codex isn't signed in to your ChatGPT account (open Codex and sign in)",
    "erreur de Codex ({})":
        "Codex error ({})",
    "ChatGPT n'a pas répondu à temps":
        "ChatGPT didn't answer in time",
    "Windows n'ouvrira pas Argoveil : c'est désactivé dans le Gestionnaire des tâches, page « Applications de démarrage ».":
        "Windows won't open Argoveil: it is disabled in Task Manager, on the “Startup apps” page.",
    "Windows a refusé de changer l'ouverture d'Argoveil au démarrage.":
        "Windows refused to change whether Argoveil opens at startup.",
    "pause demandée":
        "pause requested",
    "en dehors des heures choisies":
        "outside the chosen hours",
    "jeu lancé : {}":
        "game running: {}",
    "programme choisi : {}":
        "chosen program: {}",
    "plein écran : {}":
        "full screen: {}",
    "carte graphique prise par : {}":
        "graphics card used by: {}",
    # banc d'essai et version légère (le modèle le plus long d'abord : le premier qui correspond gagne)
    "Version légère : lecture et partage seulement (pas assez de mémoire libre, ou IA de vérification pas encore téléchargée)":
        "Light version: reading and sharing only (not enough free memory, or the checking AI isn't downloaded yet)",
    "Aucun modèle n'est assez précis sur cette machine (seuil 0,7 ; 0,65 à l'épreuve réelle).":
        "No model is accurate enough on this machine (threshold 0.7; 0.65 in the real test).",
    "Version légère : vérification sur le processeur (lent)":
        "Light version: checking on the processor (slow)",
    "Choisi selon la mémoire de ta carte graphique.":
        "Chosen based on your graphics card's memory.",
    "Choisi par toi dans la liste.":
        "Chosen by you in the list.",
    "essai impossible":
        "test not possible",
    "{} ({}, {} Go) : précision {}, {} faits/min ; encodage {} ; groupes de {} images ; son {}.":
        "{} ({}, {} GB): accuracy {}, {} facts/min; encoding {}; groups of {} images; sound {}.",
    "{} ({}, {} Go) : précision {}, {} faits/min ; encodage {} ; groupes de {} images.":
        "{} ({}, {} GB): accuracy {}, {} facts/min; encoding {}; groups of {} images.",
    "Pas assez de place : il faut {} Go, il reste {} Go sur ce disque.":
        "Not enough space: {} GB needed, {} GB left on this disk.",
    "Le serveur a refusé le téléchargement de {} (erreur {}).":
        "The server refused the download of {} (error {}).",
    "Je ne peux pas noter le dossier choisi : {}":
        "The chosen folder couldn't be saved: {}",
    "accord de vérification réel {} sous {}":
        "agreement on real checks {} below {}",
    "lecture des images réelles {} sous {}":
        "reading of real images {} below {}",
    "vérification des faits {} sous {}":
        "fact checking {} below {}",
    "lecture des images {} sous {}":
        "image reading {} below {}",
    "rappel du tri réel {} sous {}":
        "recall of real sorting {} below {}",
    "essai impossible : {}":
        "test not possible: {}",
    "précision {} sous {}":
        "accuracy {} below {}",
    # catégories, faits gardés, sauvegardes, documents et base commune
    "Jeux vidéo":
        "Video games",
    "Intelligence artificielle":
        "Artificial intelligence",
    "Informatique et programmation":
        "Computing and programming",
    "Création 3D":
        "3D creation",
    "Vidéo et photo":
        "Video and photo",
    "Musique et son":
        "Music and sound",
    "Dessin et graphisme":
        "Drawing and graphic design",
    "Maison et bricolage":
        "Home and DIY",
    "Jardin, nature et animaux":
        "Garden, nature and animals",
    "Cuisine":
        "Cooking",
    "Santé et sport":
        "Health and sport",
    "Sciences et culture":
        "Science and culture",
    "Argent et travail":
        "Money and work",
    "Loisirs et voyages":
        "Leisure and travel",
    "Divers":
        "Other",
    "source pas publique":
        "source not public",
    "lien pas public":
        "link not public",
    "site non reconnu":
        "site not recognized",
    "trop gros pour l'envoi (plus de {} octets)":
        "too large to send (more than {} bytes)",
    "donnée privée":
        "private data",
    "pas de citation publique":
        "no public quote",
    "pas lisible depuis internet":
        "not readable from the internet",
    "coffre de Windows indisponible":
        "Windows key storage unavailable",
    "adresse refusée : il faut https:// (http n'est permis que pour cet ordinateur)":
        "address refused: it must start with https:// (http is only allowed for this computer)",
    "modèle choisi absent ou refusé":
        "chosen model missing or refused",
    "L’étape en cours ne s’arrête pas.":
        "The current step isn't stopping.",
    "Impossible de préparer l’arrêt de cette étape.":
        "This step couldn't be prepared for stopping.",
    "le fichier reçu n'est pas celui qui a été publié":
        "the file received is not the one that was published",
    "Le serveur a envoyé une mauvaise partie de {}.":
        "The server sent a wrong part of {}.",
    "Le certificat du serveur de {} est refusé.":
        "The certificate of the server for {} was refused.",
    "{} ne répond plus":
        "{} is no longer responding",
    "Un dossier ou un fichier pointe ailleurs.":
        "A folder or a file points somewhere else.",
    "Le verrou des données est inaccessible.":
        "The data lock can't be accessed.",
    "Le dossier Sauvegardes est inaccessible.":
        "The backups folder can't be accessed.",
    "Un fichier de données est trop gros.":
        "A data file is too large.",
    "Un fichier de données est illisible.":
        "A data file can't be read.",
    "Les réglages dans le ZIP sont illisibles.":
        "The settings in the ZIP can't be read.",
    "Les heures dans le ZIP sont illisibles.":
        "The hours in the ZIP can't be read.",
    "Le délai dans le ZIP est illisible.":
        "The delay in the ZIP can't be read.",
    "Un document dans la sauvegarde est illisible.":
        "A document in the backup can't be read.",
    "Ce ZIP est vide ou trop gros.":
        "This ZIP is empty or too large.",
    "Ce ZIP n’a pas le format d’une sauvegarde Argoveil.":
        "This ZIP isn't in the format of an Argoveil backup.",
    "Le sommaire du ZIP est abîmé.":
        "The table of contents of the ZIP is damaged.",
    "Ce ZIP ne contient pas une sauvegarde Argoveil.":
        "This ZIP doesn't contain an Argoveil backup.",
    "Les fichiers de reprise sont illisibles.":
        "The recovery files can't be read.",
    "Cette sauvegarde a changé ou n’est plus dans le dossier. Recharge la liste.":
        "This backup has changed or is no longer in the folder. Reload the list.",
    "Les réglages d’Argoveil sont illisibles.":
        "Argoveil's settings can't be read.",
    "Le ZIP contient un nom, un lien ou un type de fichier interdit.":
        "The ZIP contains a forbidden name, link or file type.",
    "Le ZIP contient deux fois le même nom.":
        "The ZIP contains the same name twice.",
    "Le ZIP contient trop de données.":
        "The ZIP contains too much data.",
    "Ce ZIP est abîmé ou ne contient pas une sauvegarde Argoveil.":
        "This ZIP is damaged or doesn't contain an Argoveil backup.",
    "Cette sauvegarde a changé. Recharge la liste.":
        "This backup has changed. Reload the list.",
    "Les données sont déjà utilisées. Réessaie dans un instant.":
        "The data is already in use. Try again in a moment.",
    "Un compte suivi dans le ZIP est illisible.":
        "A followed account in the ZIP can't be read.",
    "La copie du fichier de recherche prend trop de temps.":
        "Copying the search file is taking too long.",
    "Le fichier de recherche est abîmé.":
        "The search file is damaged.",
    "Le fichier de recherche est illisible.":
        "The search file can't be read.",
    "Les données sont trop volumineuses pour une seule sauvegarde.":
        "There is too much data for a single backup.",
    "Cette version de sauvegarde Argoveil n’est pas reconnue.":
        "This version of Argoveil backup is not recognized.",
    "Un dossier de données est inaccessible.":
        "A data folder can't be accessed.",
    "Le classement par catégorie est illisible.":
        "The category sorting can't be read.",
    "Le ZIP contient un fichier incomplet.":
        "The ZIP contains an incomplete file.",
    "La liste des vidéos prioritaires est illisible.":
        "The list of priority videos can't be read.",
    "Une adresse de la file des vidéos est illisible.":
        "An address in the video queue can't be read.",
    "La liste des skills est trop grosse pour une sauvegarde.":
        "The list of skills is too large for a backup.",
    "Le lot en cours est illisible.":
        "The current batch can't be read.",
    "Le lot en cours contient un nom de fichier interdit.":
        "The current batch contains a forbidden file name.",
    "Un nom d’analyse est interdit.":
        "An analysis name is forbidden.",
    "Une ligne de la base est trop longue.":
        "A line in the base is too long.",
    "Une ligne de la base est illisible.":
        "A line in the base can't be read.",
    "Un nom ou une adresse dans la base est illisible.":
        "A name or an address in the base can't be read.",
    "Une restauration attend d’être terminée.":
        "A restore is waiting to be finished.",
    "Les données d’Argoveil sont momentanément indisponibles.":
        "Argoveil's data is temporarily unavailable.",
    "Ta clé de la base commune n'était plus valable : une nouvelle est demandée au prochain passage.":
        "Your shared base key was no longer valid: a new one will be requested on the next round.",
    "L'adresse de l'invitation n'est pas celle de la base commune officielle : rien n'est envoyé, la clé reste ici.":
        "The address in the invitation is not the official shared base: nothing is sent, the key stays here.",
    "Le serveur de la base commune ne répond pas ({}).":
        "The shared base server is not responding ({}).",
    "Inscription à la base commune impossible pour l'instant ({}). Nouvel essai dans une heure.":
        "Signing up to the shared base isn't possible for now ({}). Trying again in an hour.",
    "Ce document contient une déclaration XML interdite.":
        "This document contains a forbidden XML declaration.",
    "Une partie de ce document est illisible.":
        "Part of this document can't be read.",
    "Ce document contient trop de texte.":
        "This document contains too much text.",
    "Ce PDF est abîmé, protégé ou impossible à lire.":
        "This PDF is damaged, protected or impossible to read.",
    "Aucun texte lisible. Pour un PDF, le texte doit pouvoir être sélectionné.":
        "No readable text. In a PDF, the text must be selectable.",
    "Choisis un sujet dans « Mes buts ».":
        "Choose a topic in “My topics”.",
    "Ce nom de fichier est illisible.":
        "This file name can't be read.",
    "Choisis un fichier Word, Excel, PowerPoint, PDF ou texte.":
        "Choose a Word, Excel, PowerPoint, PDF or text file.",
    "Ce document prend trop de place une fois ouvert.":
        "This document takes too much space once opened.",
    "Ce document est abîmé.":
        "This document is damaged.",
    "Une cellule de ce fichier Excel est illisible.":
        "A cell in this Excel file can't be read.",
    "Ce fichier PDF est illisible.":
        "This PDF file can't be read.",
    "Ce document est abîmé ou impossible à lire.":
        "This document is damaged or impossible to read.",
    "Ce PDF prend trop de temps à lire.":
        "This PDF is taking too long to read.",
    "Ce document est protégé ou son format est inhabituel.":
        "This document is protected or its format is unusual.",
}
# rayons (sous-sujets) livrés avec le logiciel : les deux langues sont écrites ensemble dans cycle\\categories.py
TRADUCTIONS.update({fr: en for rayons in R.A.SOUS.values() for fr, en in rayons.values()}, Autre="Other")
_MODELES = [(re.compile("".join("(.+?)" if p == "{}" else re.escape(p) for p in re.split(r"(\{\})", fr)) + r"\Z", re.S), en)
            for fr, en in TRADUCTIONS.items() if "{}" in fr]
# lignes de « Détails du travail » : à part, pour ne jamais toucher aux autres messages. Le modèle le plus précis d'abord
_SUIVI = {
    **{f"[{fr}]  {{}}{v}{n}": f"[{en}]  {{}}{ve}{ne}"
       for fr, en in (("suivi", "followed"), ("renomme", "renamed"), ("archive", "archived"), ("introuvable", "not found"), ("remplace", "replaced"), ("illisible", "unreadable"))
       for v, ve in ((" sans version", " no version"), ("", "")) for n, ne in ((" · nouveau", " · new"), ("", "")) if fr != "introuvable" or v},
    "GitHub ne répond pas : {} logiciel(s) à regarder dans une heure": "GitHub isn't responding: {} program(s) to look at in an hour",
    "GitHub est en panne : {} logiciel(s) à regarder dans une heure": "GitHub is down: {} program(s) to look at in an hour",
    "limite de GitHub atteinte : {} logiciel(s) à regarder dans une heure": "GitHub limit reached: {} program(s) to look at in an hour",
    "[à revoir dans 7 jours]  {}": "[to check again in 7 days]  {}",
    "[remplacé]  {}": "[replaced]  {}",
    "[vide]  {}": "[empty]  {}",
    "[doublon de même lot]  {}": "[duplicate in the same batch]  {}",
    "[doublon de {}]  {}": "[duplicate of {}]  {}",
    "{} faits rangés": "{} facts sorted",
    "{} faits rangés par sous-sujet": "{} facts sorted by subtopic",
    "Range les faits par sous-sujet": "Sorting facts by subtopic",
    "Étoiles placées": "Stars placed",
    "Noms mis à jour": "Names updated",
    "Range les faits par catégorie": "Sorting facts by category",
    "Place les étoiles": "Placing the stars",
    "Met à jour les noms d'après les faits publics": "Updating names from public facts",
    "Nomme les sous-sujets": "Naming the subtopics",
    "inscription à la base commune faite": "signed up to the shared base",
    "{} fait(s) partagé(s)": "{} fact(s) shared",
    "envoi : les faits restés en file attendent avant un nouvel essai": "sending: the facts still queued are waiting before a new try",
    "{} fait(s) validé(s) reçu(s)": "{} approved fact(s) received",
    "carte de la base commune : à jour": "shared base map: up to date",
    "carte de la base commune : l'ancienne est gardée": "shared base map: the old one is kept",
    "aide à la vérification : confirme": "help with checking: confirmed",
    "aide à la vérification : contredit": "help with checking: contradicted",
    "aide à la vérification : introuvable": "help with checking: no proof found",
    "aide à la vérification : preuve_non_publique": "help with checking: proof not usable",
    "aide à la vérification : rendue": "help with checking: returned",
    "aide à la vérification : rien": "help with checking: nothing to do",
    "aide à la vérification : pause": "help with checking: paused",
    "vidéo commune : plus demandée": "shared video: no longer requested",
    "vidéo commune : analyse en attente ou en cours": "shared video: analysis waiting or running",
    "vidéo commune : pas maintenant, tes vidéos passent d'abord": "shared video: not now, your videos come first",
    "vidéo commune : pas maintenant, les recherches et traductions en attente passent d'abord": "shared video: not now, waiting searches and translations come first",
    "vidéo commune : aucune à analyser": "shared video: none to analyze",
    "vidéo commune : déjà analysée ici": "shared video: already analyzed here",
    "vidéo commune : pas visible par tout le monde, rendue": "shared video: not visible to everyone, returned",
    "vidéo commune : {} ajoutée à la file": "shared video: {} added to the queue",
    "vidéo commune : {} notion(s) qui manquent à « {} » : le serveur cherche des vidéos": "shared video: {} notion(s) missing from “{}”: the server is looking for videos",
    "vidéo commune : pas possible pour l'instant ({})": "shared video: not possible for now ({})",
    "outils vidéo (210 Mo, une seule fois)": "video tools (210 MB, only once)",
    "{} échecs de suite (cause inconnue) : nouvel essai dans {} min": "{} failures in a row (unknown cause): new try in {} min",
    "{} échecs de suite ({}) : nouvel essai dans {} min": "{} failures in a row ({}): new try in {} min",
    "{} : page illisible, nouvel essai dans une heure": "{}: page unreadable, new try in an hour",
    "{} : {} vidéo(s) à regarder": "{}: {} video(s) to look at",
    "{} : {} page(s) à lire, {} recherche(s) en panne": "{}: {} page(s) to read, {} failed search(es)",
    "{} : {} page(s) à lire": "{}: {} page(s) to read",
    "{} : réponse illisible": "{}: unreadable answer",
    "{} : {} idée(s)": "{}: {} idea(s)",
    "tes autres machines : {} réponse(s), {} fait(s) confié(s)": "your other machines: {} answer(s), {} fact(s) handed over",
    "nouvel essai dans 30 min ({})": "new try in 30 min ({})",
    "{} : vidéo choisie": "{}: video chosen",
    "{} : finie": "{}: finished",
    "{} : ouverte": "{}: open",
    "{} : arrêtée": "{}: stopped",
    "{} : en pause (10 vidéos, à relire)": "{}: paused (10 videos, to read again)",
    "Lecture sur ton ordinateur": "Reading on your computer",
    "{} information(s) tirée(s) du document": "{} piece(s) of information taken from the document",
    "Document lu, aucun passage retenu": "Document read, no passage kept",
    "erreur réseau : {}": "network error: {}",
    "aucune page : {}": "no page: {}",
    "page hors sujet : {}": "off-topic page: {}",
    "{} faits gardés : {}": "{} facts kept: {}",
    "{}  {} faits, {} notions": "{}  {} facts, {} notions",
    "Argoveil réessaiera la chaîne « {} » au prochain tour.": "Argoveil will try the channel “{}” again on the next round.",
    "Argoveil réessaiera le sujet « {} » au prochain tour.": "Argoveil will try the topic “{}” again on the next round.",
    "Argoveil réessaiera « {} » au prochain tour.": "Argoveil will try “{}” again on the next round.",
    "chaîne {} : {} vidéos": "channel {}: {} videos",
    "sujet {} : 1 vidéo": "topic {}: 1 video",
    "sujet {} : rien de neuf": "topic {}: nothing new",
    "video_en_file : {}": "video queued: {}",
    "rien_trouve : {}": "nothing found: {}",
    "J’ai compris ta demande.": "I understood your request.",
    "J’ai relevé les informations utiles.": "I noted the useful information.",
    "J’ai comparé les solutions.": "I compared the solutions.",
    "J’examine les preuves pour te conseiller.": "I'm looking at the evidence to advise you.",
    "Ton conseil est prêt.": "Your advice is ready.",
    "vidéo finie : {}": "video finished: {}",
    "vidéo en échec : {} (Astra a échoué {} fois dessus)": "failed video: {} (Astra failed on it {} times)",
    "vidéo en échec : {} (le moteur s'est arrêté {} fois dessus)": "failed video: {} (the engine stopped on it {} times)",
    "vidéo en échec : {} ({})": "failed video: {} ({})",
}
_MODELES_SUIVI = [(re.compile(r"(\d\d:\d\d  )?" + "".join("(.+?)" if p == "{}" else re.escape(p) for p in re.split(r"(\{\})", fr)) + r"\Z", re.S), en) for fr, en in _SUIVI.items()]
_CLES_SUIVI = ("derniers", "lignes")
_EN_COURS = (("chaîne ", "channel "), ("sujet ", "topic "), ("manque ", "missing: "))  # recherche.py ; le reste est un nom ou une question, jamais traduit
_CLES_TEXTE = ("erreur", "message", "message_gpu", "raison", "raisons", "texte", "libelle", "categorie_nom", "mode", "pourquoi", "sous")
_SANS_TRADUIRE = ("faits", "idees", "questions", "conseils", "videos", "resultats", "documents", "fichiers", "rapport")  # données, jamais des messages


def tr(texte, langue="en"):
    """Texte français → anglais si langue == "en" ; sans entrée dans la table, le français reste (jamais d'erreur)."""
    if langue != "en" or not isinstance(texte, str):
        return texte
    if texte in TRADUCTIONS:
        return TRADUCTIONS[texte]
    for modele, en in _MODELES:
        if m := modele.match(texte):
            return en.format(*m.groups())
    return texte


def tr_suivi(ligne, langue="en"):
    """Une ligne de suivi, avec ou sans son heure. Après une étiquette « [verifie] » vient le texte d'un fait : seuls les modèles à étiquette s'y appliquent."""
    if langue != "en" or not isinstance(ligne, str):
        return ligne
    etiquette = bool(re.match(r"(\d\d:\d\d  )?\[", ligne))
    for modele, en in _MODELES_SUIVI:
        if en.startswith("[") == etiquette and (m := modele.match(ligne)):
            return (m[1] or "") + en.format(*m.groups()[1:])
    return ligne


def tr_en_cours(texte, langue="en"):
    if langue != "en" or not isinstance(texte, str):
        return texte
    fixe = _SUIVI.get(texte) or TRADUCTIONS.get(texte)
    return fixe or next((en + texte[len(fr):] for fr, en in _EN_COURS if texte.startswith(fr)), texte)


def traduire(valeur, langue, cle=""):
    """Traduit les messages d'une réponse JSON ; les protocoles (etat, etape, phase…) et les données ne sont jamais touchés."""
    if isinstance(valeur, dict):
        return {k: [{**f, "categorie_nom": tr(f["categorie_nom"], langue)} if isinstance(f, dict) and "categorie_nom" in f else f for f in v] if k in _SANS_TRADUIRE and isinstance(v, list)
                else v if (k in _SANS_TRADUIRE and not (k == "resultats" and isinstance(v, dict))) or (k == "texte" and "sujet" in valeur)  # le banc est traduit, le texte d'un fait jamais
                else traduire(v, langue, "libelle" if cle == "categories" else k) for k, v in valeur.items()}
    if isinstance(valeur, list):
        return [traduire(v, langue, cle) for v in valeur]
    if cle in _CLES_SUIVI:
        return tr_suivi(valeur, langue)
    if cle == "en_cours":
        return tr_en_cours(valeur, langue)
    return tr(valeur, langue) if cle in _CLES_TEXTE else valeur



def lignes(fichier):
    return fichier.read_bytes().count(b"\n") if fichier.exists() else 0


_chez_toi = {}


def nombre_chez_toi(d, verifies):
    """Ce que montre l'onglet « Seulement sur ce PC ». Refait seulement si un fichier a changé : la page demande /etat toutes les 2 secondes."""
    base = Path(d) / "base"
    cle = (str(d), *((f.stat().st_mtime_ns, f.stat().st_size) if f.exists() else 0 for f in (base / "faits.jsonl", base / "carte_commune.json")))
    if _chez_toi.get("cle") != cle:
        _chez_toi.update(n=len(T.commune.chez_toi(d, verifies)), cle=cle)
    return _chez_toi["n"] + len(D.faits(d))


def nombre_gardes(d):
    """Faits vérifiés qui ne partent pas dans la base commune (la raison de chacun est dans « Voir ce qui a été partagé »)."""
    return sum(lignes(d / nom) for nom in ("commune_gardes.jsonl", "commune_gardes_file.jsonl"))


def etat_commune(t):
    """Pour la page « Mes sujets » : où en est la base commune (avec le choix « Base commune », les faits vérifiés partent tout seuls)."""
    d = t.donnees
    inv = T.commune.invitation(d)
    e = T.commune.lire_etat(d)
    nombre = lambda nom: len(T.commune.C.lire(d / nom))  # noqa: E731 — lignes lisibles d'un fichier de la file ou des faits gardés (0 s'il n'existe pas)
    en_file, gardes = nombre("commune_a_envoyer.jsonl"), nombre_gardes(d)
    return {"choix": t.reglages()["commune_choix"], "reliee": bool(inv), "hote": urlparse(inv["adresse"]).netloc if inv else "",
            "publique": bool(T.commune.adresse_publique()), "erreur": e.get("erreur", ""), "dernier": e.get("dernier", 0), "mode": e.get("mode", ""),
            "en_file": en_file, "gardes": gardes, "recus": len(T.commune.faits(d))}


def pc_public():
    """Ce que la mesure du premier lancement a vu (rien ne part sur internet) et si l'analyse vidéo est possible."""
    m = S["machine"]
    if not m or m.get("erreur") or "machine" not in MODS:
        return {"mesure": False, "erreur": bool(m and m.get("erreur"))}
    carte = max(m.get("gpu") or [], key=lambda g: g["vram_go"], default=None)
    capable = MODS["machine"].profil({}, m) == "complet"
    raison = "" if capable else m.get("note_gpu") or (V.controle_gpu(m)[1] if carte and carte["vram_go"] >= V.VRAM_MIN else "") or (f"Ta carte {carte['nom']} n'a que {carte['vram_go']:g} Go de mémoire ; l'analyse des vidéos en demande au moins 6."
                                                       if carte else "L'analyse des vidéos demande une carte graphique NVIDIA d'au moins 6 Go, ou AMD d'au moins 8 Go.")
    return {"mesure": True, "processeur": (m.get("cpu") or {}).get("nom", ""), "coeurs": (m.get("cpu") or {}).get("coeurs", 0), "memoire_go": m.get("ram_go"),
            "carte": f"{carte['nom']} ({carte['vram_go']:g} Go)" if carte else "", "capable": capable, "raison": raison,
            "disques": [{"lettre": x["lettre"], "libre_go": x["libre_go"]} for x in m.get("disques") or []]}


def action_commune(t, chemin, corps):
    """Invitation collée (elle remplace l'inscription automatique) ou retirée. Rend un message d'erreur, ou ""."""
    d = t.donnees
    if chemin == "/commune/invitation":
        if corps.get("retirer") is True:
            (d / "chef.json").unlink(missing_ok=True)
            T.commune.noter_etat(d, apports=None)  # comptés pour l'ancienne clé
            t.noter("base commune : invitation retirée")
            return ""
        try:
            inv = json.loads(str(corps.get("texte", ""))[:2000])
            adresse, cle = inv["adresse"], inv["cle"]
            if not isinstance(adresse, str) or not isinstance(cle, str) or not CLE_INVITATION.fullmatch(cle):
                raise ValueError
            T.commune.V_client(adresse, cle)
        except (ValueError, KeyError, TypeError):
            return "Ce n'est pas une invitation valable : colle tout le contenu du fichier reçu, accolades comprises."
        if not T.commune.origine_ok(d, adresse):  # l'adresse complète doit être celle de la base commune officielle
            return "Cette invitation ne pointe pas vers la base commune officielle : elle est refusée, ta clé ne part nulle part."
        T.commune.C.ecrire_atomique(d / "chef.json", json.dumps({"adresse": adresse, "cle": cle}))
        T.commune.noter_etat(d, prochain=0, erreur="", apports=None)
        t.noter("base commune : invitation enregistrée")
    t.reveil.set()
    return ""


# ---------- Banc d'essai (phase 2) ----------
# Les modules machine, banc, telechargement sont écrits à part : s'ils manquent, la fenêtre le dit et le tuto continue.
MODS = {}
DEBIT_SUPPOSE_MO_S = 12  # estimation de la durée de téléchargement (environ 100 Mbit/s) : dite comme telle à l'écran
S = {"banc": {"etat": "inactif", "texte": "", "fait": 0, "total": 0, "resultats": None},
     "moteur": {"etat": "inactif", "texte": "", "fait": 0, "total": 0, "arret": False},
     "machine": None, "vitesses": {}, "verrou": threading.Lock()}


def charger_modules():
    for n in ("machine", "banc", "telechargement"):
        if n in MODS:  # déjà là (les tests y mettent de faux modules)
            continue
        try:
            MODS[n] = importlib.import_module(n)
        except Exception:  # noqa: BLE001 — module absent ou cassé : « banc pas encore installé »
            pass


def catalogue():
    """Une adresse « depot:version/fichier » est un fichier publié avec Argoveil : le nom du dépôt n'est écrit que dans version.json."""
    entrees, depot = T.lire_json(ICI / "catalogue.json", []) or [], M.ici().get("depot")
    for f in (f for e in entrees for f in e["fichiers"] if f["url"].startswith("depot:")):
        f["url"] = f"{M.SITE}/{depot}/releases/download/{f['url'][6:]}"
    return entrees


def besoin_go():
    """Place nécessaire sur le disque : un modèle texte + images, plus un modèle de son de chaque rôle
    (le plus léger pour « min », le plus gros pour « max »)."""
    par_role = {}
    for m in catalogue():
        par_role.setdefault(m.get("role", "texte_images"), []).append(m.get("taille_go", 0))
    if not par_role:
        return {"min": 6, "max": 15}
    return {"min": round(sum(min(t) for t in par_role.values()), 1), "max": round(sum(max(t) for t in par_role.values()), 1)}


def mesurer_machine():
    try:
        m = MODS["machine"].mesurer()
        for d in m.get("disques", []):  # une installation commencée compte comme de la place déjà prévue
            choisi = S.get("dossier_moteur")
            ici = choisi if choisi and Path(choisi).drive[:1].upper() == d["lettre"] else f"{d['lettre']}:\\Argoveil_moteur"
            d["deja_go"] = V.taille_go(ici)
        T.mesures.noter_pc(m)
        with S["verrou"]:
            cartes = m.get("gpu", [])
            if len(cartes) > 1:
                S.setdefault("cuda_initial", os.environ.get("CUDA_VISIBLE_DEVICES"))
                os.environ.update(MODS["machine"].env_gpu(m))
            elif cartes and "cuda_initial" in S:
                initial = S.pop("cuda_initial")
                if initial is None:
                    os.environ.pop("CUDA_VISIBLE_DEVICES", None)
                else:
                    os.environ["CUDA_VISIBLE_DEVICES"] = initial
            S["machine"] = m
    except Exception as e:  # noqa: BLE001
        S["machine"] = {"erreur": f"{type(e).__name__}", "disques": []}
    return S["machine"]


def corriger_profil(t):
    """Version complète gardée avec une carte que le moteur refuse (possible avant la 0.9.17) : rien ne s'installait. Elle devient légère."""
    r, m = t.reglages(), S["machine"] or {}
    if r["profil"] == "complet" and not r["yt2md"] and (m.get("gpu") or m.get("etat_gpu") in ("absente", "sans_pilote")) and MODS["machine"].profil({}, m) == "potato":
        t.regler(profil="potato")
        t.noter("ta carte graphique ne convient pas au moteur vidéo : version légère")


def disques_publics():
    mo = modeles_moteur()
    b = V.place_go(mo) if mo else besoin_go()["max"]
    sortie = []
    for d in ((S["machine"] or {}).get("disques") or []):
        ok = d["libre_go"] + d.get("deja_go", 0) >= b
        sortie.append({**d, "necessaire_go": b, "ok": ok, "vitesse_mo_s": S["vitesses"].get(d["lettre"]),
                       "raison": "" if ok else f"Pas assez de place : {d['libre_go']:.0f} Go libres, il en faut {b:g}."})
    return sortie


# --- clé d'IA : jamais dans reglages.json, jamais dans les journaux, jamais renvoyée à la page ---
_dpapi = cles.coffre


def fichier_cle(donnees):
    return Path(donnees) / "ia_cle.dpapi"


def cle_enregistrer(donnees, cle):
    f = fichier_cle(donnees)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(_dpapi(cle.encode("utf-8"), True))


def cle_lire(donnees):
    try:
        return _dpapi(fichier_cle(donnees).read_bytes(), False).decode("utf-8")
    except (OSError, ValueError):
        return ""


def cle_effacer(donnees):
    fichier_cle(donnees).unlink(missing_ok=True)


def url_chat(base):
    """URL de base saisie -> /v1/chat/completions (compatible OpenAI). https obligatoire, sauf sur cet ordinateur."""
    u = urlparse(base.strip())
    if u.scheme not in ("http", "https") or not u.hostname or (u.scheme == "http" and u.hostname not in ("localhost", "127.0.0.1")):
        raise ValueError("adresse refusée : il faut https:// (http n'est permis que pour cet ordinateur)")
    b = base.strip().rstrip("/")
    return b + ("/chat/completions" if b.endswith("/v1") else "/v1/chat/completions")


def appel_ia(base, cle, modele, texte):
    import urllib.request
    corps = json.dumps({"model": modele, "temperature": 0, "messages": [
        {"role": "system", "content": "Tu choisis le modèle et la méthode pour cette machine. Réponds seulement par un JSON "
                                      '{"modele": "...", "encodage": "...", "taille_groupe": "...", "pourquoi": "..."}.'},
        {"role": "user", "content": texte}]}).encode("utf-8")
    req = urllib.request.Request(url_chat(base), corps, {"Content-Type": "application/json", "Authorization": f"Bearer {cle}"})
    with urllib.request.urlopen(req, timeout=60) as rep:
        return json.loads(rep.read())["choices"][0]["message"]["content"]


def choisir(t, r, res):
    """Choix du modèle : par l'IA reliée par clé si possible, sinon par les règles du logiciel."""
    B = MODS["banc"]
    regles = B.choisir(res)
    cle = cle_lire(t.donnees) if r["ia_reliee"] == "cle" else ""
    if r["ia_reliee"] == "mcp":
        t.noter("choix du modèle par connecteur : pas encore livré, le logiciel choisit avec ses règles")
    if not cle:
        return regles
    try:
        rep = appel_ia(r["ia_url"], cle, r["ia_modele"], B.pour_ia(res))
        j = json.loads(re.search(r"\{.*\}", rep, re.S).group(0))
        ok = {m["id"] for m in res["modeles"] if not m.get("refuse")}
        if j.get("modele") not in ok:
            raise ValueError("modèle choisi absent ou refusé")
        return {**regles, **{k: j[k] for k in ("modele", "encodage", "taille_groupe", "pourquoi") if j.get(k)}, "par": "ia"}
    except Exception as e:  # noqa: BLE001 — jamais le texte de l'erreur brute : il pourrait citer la clé
        code = getattr(e, "code", "")
        t.noter(f"l'IA reliée n'a pas pu choisir ({type(e).__name__} {code}) : règles du logiciel")
        return {**regles, "pourquoi": f"L'IA reliée n'a pas répondu correctement ; choix par les règles. {regles.get('pourquoi', '')}"}


def presenter(res):
    cat = {m["id"]: m for m in catalogue()}
    return {"modeles": [{**m, "nom": cat.get(m["id"], {}).get("nom", m["id"]), "taille_go": cat.get(m["id"], {}).get("taille_go")}
                        for m in res.get("modeles", [])],
            "choix": res.get("choix", {}), "methodes": res.get("methodes", {}), "date": res.get("date", "")}


def maj_banc(**kw):
    with S["verrou"]:
        S["banc"].update(kw)


def dossiers(t, r):
    moteur = Path(r["yt2md"]) / "models" / "native-vision" / "models"
    defaut = moteur if r["yt2md"] and moteur.is_dir() else f"{r['disque']}:\\CycleConnaissances\\modeles"
    modeles = Path(r["dossier_modeles"] or defaut)
    return modeles, Path(f"{r['disque']}:\\CycleConnaissances\\essai")


def noter_choix(t, res, choix):
    res["choix"] = choix
    T.ecrire_json(t.donnees / "banc" / "resultats.json", res)
    t.regler(banc={"fait": True, "date": f"{datetime.now():%Y-%m-%d %H:%M}", "choix": choix})
    maj_banc(resultats=presenter(res))


def fil_banc(t):
    t.banc_en_cours = True
    try:
        r = t.reglages()
        modeles, essai = dossiers(t, r)
        os.environ["CYCLE_YT2MD"] = r["yt2md"]
        os.environ.pop("CYCLE_FFMPEG", None)
        ffmpeg = Path(r["yt2md"]).parent / "ffmpeg" / "bin" / "ffmpeg.exe"
        if r["yt2md"] and ffmpeg.is_file():
            os.environ["CYCLE_FFMPEG"] = str(ffmpeg)
        res = MODS["banc"].lancer(str(modeles), str(essai), recommencer=True, mesure=mesurer_machine(),
                                 avance=lambda texte, fait=0, total=0: maj_banc(texte=texte, fait=fait, total=total))
        maj_banc(texte="Choix du modèle", fait=1, total=1)
        noter_choix(t, res, choisir(t, r, res))
        maj_banc(etat="fini", texte="Banc d'essai terminé", fait=1, total=1)
        t.noter("banc d'essai terminé")
    except Exception as e:  # noqa: BLE001
        maj_banc(etat="erreur", texte=f"Le banc d'essai s'est arrêté : {type(e).__name__} {e}")
        t.noter(f"banc d'essai arrêté : {type(e).__name__}")
    finally:
        t.banc_en_cours = False


def fil_telechargement(t):
    t.banc_en_cours = True
    try:
        r = t.reglages()
        id_ = r["banc"]["choix"]["modele"]
        entree = next(m for m in catalogue() if m["id"] == id_)
        modeles, _ = dossiers(t, r)
        maj_banc(etat="telechargement", texte=f"Téléchargement de {entree.get('nom', id_)}", fait=0, total=1)
        MODS["telechargement"].telecharger(entree, str(modeles), avance=lambda f, tot: maj_banc(fait=f, total=tot or 1))
        t.regler(banc={**t.reglages()["banc"], "telecharge": True},
                 modele_gguf=str(modeles / id_ / (entree.get("fichiers") or [{"nom": r["modele_gguf"]}])[0]["nom"]))
        maj_banc(etat="fini", texte="Modèle téléchargé", fait=1, total=1)
        t.noter("modèle choisi téléchargé")
    except Exception as e:  # noqa: BLE001
        maj_banc(etat="erreur", texte=str(e) or type(e).__name__)
    finally:
        t.banc_en_cours = False


# ---------- moteur vidéo (moteur_video.py) ----------
def modeles_moteur(r=None, mesure=None):
    """Modèles pour la carte de cette machine, ou None. En réparation, le modèle déjà choisi est gardé."""
    mesure = S["machine"] if mesure is None else mesure
    carte, _, bloque = V.controle_gpu(mesure or {})
    if mesure is None or bloque:
        return None
    mo = V.choisir(carte["vram_go"] if carte else V.VRAM_MIN, catalogue(), bool(carte) and carte.get("marque") == "amd")
    choix = ((r or {}).get("banc") or {}).get("choix") or {}
    garde = next((m for m in catalogue() if m["id"] == choix.get("modele") and m.get("role") == "texte_images"), None)
    return {**mo, "vue": garde} if mo and garde and V.gere(r["yt2md"]) else mo


def manque_moteur(r, rafraichir=False):
    cle = r["yt2md"], r["modele_gguf"]
    with S["verrou"]:
        ancienne_cle, date, manque = S.get("controle_moteur", (None, 0, False))
        maintenant = time.monotonic()
        if rafraichir or cle != ancienne_cle or maintenant - date >= 10:
            manque = bool(V.fichiers_manquants(*cle))
            S["controle_moteur"] = cle, maintenant, manque
    return manque


QUOTA_FAUX = "Le quota où ChatGPT s'arrête va de 0 (sans limite) à 95 %."
PAS_RELIE = "Ce PC n’est pas inscrit à la base commune : copie le rapport et envoie-le toi-même."
PAS_PARTI = "Le rapport n’a pas pu partir. Copie-le et envoie-le toi-même."
CHATGPT_RELAIS = ("ChatGPT travaille déjà sans rien installer. Pour que l'IA du PC prenne le relais quand ChatGPT s'arrête, il faut 1,3 Go de plus, "
                  "puis 2,5 Go si tu choisis la base commune, et 4 Go de mémoire libre. Tu pourras aussi chercher par le sens.")
CHATGPT_SUFFIT = "ChatGPT travaille déjà sans rien installer. Avec 1,3 Go de plus, tu peux aussi chercher par le sens dans la base commune."


def etat_moteur(r):
    mesure = S["machine"]
    m = {k: v for k, v in S["moteur"].items() if k != "arret"}
    carte, message, bloque = V.controle_gpu(mesure or {})
    potato = mesure is not None and MODS["machine"].profil(r, mesure) == "potato"
    if potato:  # petit PC : la version légère s'installe à la place, rien n'est bloqué
        message, bloque = ("Version légère pour ton PC. Pour analyser des vidéos, il faut une carte graphique NVIDIA d'au moins 6 Go, "
                           "ou AMD d'au moins 8 Go, et ton PC n'en a pas. Avec la version légère, tu cherches dans la base commune (par mots et par le sens) "
                           "et ton IA peut s'en servir ; tu ne peux pas analyser tes propres vidéos. "
                           + ("1,3 Go à télécharger, plus 2,5 Go pour l'IA qui vérifie des faits sur le processeur (lent) si tu choisis la base commune."
                              if MODS["machine"].peut_verifier_cpu() else "1,3 Go à télécharger.")), False
        if r.get("analyse") in ("astra", "astra_seul"):
            message = CHATGPT_SUFFIT if r["analyse"] == "astra_seul" else CHATGPT_RELAIS
    mo = None if potato else modeles_moteur(r, mesure) if mesure is not None else None
    manque = m["etat"] != "en_cours" and manque_moteur(r)
    leger = bool(r["yt2md"]) and (V.lire(Path(r["yt2md"]) / V.MARQUE, {}) or {}).get("profil") == "potato"  # il suffit à la version légère, pas à la complète
    return {**m, "installe": potato if leger else manque or (bool(r["yt2md"]) and (Path(r["yt2md"]) / "worker").is_dir()),
            "a_reparer": manque and (potato or not leger), "a_jour": not V.a_mettre_a_jour(r["yt2md"]), "mesure": mesure is not None,
            "carte": carte, "message_gpu": message if mesure is not None else "", "bloque_gpu": bloque,
            "ia": mo["vue"]["nom"] if mo else "", "place_go": V.place_go(mo) if mo else 0,
            "telechargement_go": V.telechargement_go(mo) if mo else 0, "dossier": str(Path(r["yt2md"]).parent) if r["yt2md"] else S.get("dossier_moteur") or "",
            "repli": str(V.dossier_repli()), "potato": potato, "facultatif": potato and r.get("analyse") in ("astra", "astra_seul")}


def fil_moteur(t, dossier, modeles, note=""):
    m = S["moteur"]
    t.banc_en_cours = t.installation = True
    fin = {}
    try:
        tel = MODS["telechargement"]

        def telecharger(entree, ou, avance):
            return tel.telecharger(entree, ou, avance, verifier=False)

        dire = lambda texte, fait, total: m.update(texte=note + texte, fait=fait, total=total)  # noqa: E731
        if modeles is None:  # version légère (potato)
            t.regler(**V.installer_potato(dossier, telecharger, dire=dire, arret=lambda: m["arret"],
                                          verifier=MODS["machine"].peut_verifier_cpu() and t.reglages()["commune_choix"] == "commune"
                                          and t.reglages().get("analyse") != "astra_seul"))
            fin = {"etat": "fini", "texte": "La version légère est prête."}
            t.noter("version légère installée")
            return
        res = V.installer(dossier, modeles, telecharger, arret=lambda: m["arret"],
                          verifier_adresses=tel.verifier_adresses, dire=dire)
        modele, r = res.pop("modele"), t.reglages()
        banc = r["banc"] if (r["banc"] or {}).get("fait") else {"fait": True, "date": f"{datetime.now():%Y-%m-%d %H:%M}", "choix": {
            "modele": modele, "par": "regles", "pourquoi": "Choisi selon la mémoire de ta carte graphique."}}
        t.regler(**res, banc={**banc, "telecharge": True})
        os.environ.update({k: v for k, v in t.env(t.reglages()).items() if k in ("PATH", "CYCLE_YT2MD", "CYCLE_FFMPEG")})
        fin = {"etat": "fini", "texte": "Le moteur vidéo est prêt."}
        t.noter("moteur vidéo installé et contrôlé")
    except V.Arret:
        fin = {"etat": "arrete", "texte": "Installation arrêtée. Ce qui est téléchargé est gardé."}
    except Exception as e:  # noqa: BLE001
        fin = {"etat": "erreur", "texte": str(e) or type(e).__name__}
        t.noter(f"installation du moteur arrêtée : {type(e).__name__} {e}")
    finally:
        mesurer_machine()
        manque_moteur(t.reglages(), rafraichir=True)
        t.banc_en_cours = t.installation = False
        m.update(fin)  # en dernier : le bouton « Reprendre » n'apparaît que si on peut vraiment relancer
        telecharger_verif_cpu(t)  # base commune choisie pendant l'installation : l'IA de vérification suit


def action_moteur(t, corps):
    """POST /moteur : {"action": "installer", "disque": "D", "dossier": "" ou chemin complet} ou {"action": "arreter"}. Renvoie une erreur en clair, ou None."""
    m, r = S["moteur"], t.reglages()
    if corps.get("action") == "arreter":
        m["arret"] = True
        return None
    if m["etat"] == "en_cours" or t.banc_en_cours:
        return "Une opération est déjà en cours."
    if "machine" not in MODS or "telechargement" not in MODS:
        return "Cette version d'Argoveil est incomplète : réinstalle-la."
    if r["yt2md"] and not V.gere(r["yt2md"]):
        return "Un moteur installé à la main est déjà branché (Réglages)."
    mesure = mesurer_machine()
    potato = MODS["machine"].profil(r, mesure) == "potato"
    _, message, bloque = V.controle_gpu(mesure)
    if bloque and not potato:
        return message
    modeles = None if potato else modeles_moteur(r, mesure)
    gere = V.gere(r["yt2md"])
    if gere:
        dossier = Path(r["yt2md"]).parent
    elif str(corps.get("dossier") or "").strip():
        dossier, raison = V.lire_dossier(corps["dossier"], [ICI.parent, t.donnees])
        if raison:
            return raison
    else:
        lettre = str(corps.get("disque", "")).upper()
        if lettre not in [d["lettre"] for d in S["machine"]["disques"]]:
            return "Choisis d'abord un disque."
        dossier = Path(f"{lettre}:\\Argoveil_moteur")
    note = ""
    raison = None if potato else V.verifier_avant(dossier, modeles)  # la version légère contrôle elle-même la place
    if not gere and dossier == Path(r"C:\Argoveil_moteur") and raison and raison.startswith(V.REFUS):
        dossier = V.dossier_repli()
        note = "Tu n'as pas accès au dossier sur C:. Le moteur sera installé dans ton dossier personnel. "
        raison = V.verifier_avant(dossier, modeles)
    if raison:
        return raison
    with S["verrou"]:  # deux clics rapprochés : une seule installation
        if m["etat"] == "en_cours":
            return "Une opération est déjà en cours."
        try:
            (t.donnees / "moteur_video.txt").write_text(str(dossier), encoding="utf-8")  # lu par « Reprendre » et par la désinstallation
        except OSError as e:
            return f"Je ne peux pas noter le dossier choisi : {e}"
        m.update(etat="en_cours", texte=note + "Démarrage…", fait=0, total=0, arret=False)
    S["dossier_moteur"] = str(dossier)
    threading.Thread(target=fil_moteur, args=(t, dossier, modeles, note), daemon=True).start()
    return None


def fil_vitesse(lettre):
    S["vitesses"][lettre] = "en cours"
    try:
        S["vitesses"][lettre] = round(float(MODS["machine"].vitesse_disque(lettre)))
    except Exception:  # noqa: BLE001
        S["vitesses"][lettre] = "échec"


def action_banc(t, chemin, corps):
    """Les POST du banc d'essai. Renvoie un message d'erreur en clair, ou None."""
    r, banc = t.reglages(), S["banc"]
    if chemin == "/mesurer":
        if "machine" not in MODS:
            return "Le banc d'essai n'est pas encore installé."
        mesurer_machine()
    if chemin == "/vitesse":
        lettre = str(corps.get("lettre", "")).upper()
        if "machine" not in MODS or lettre not in [d["lettre"] for d in disques_publics()]:
            return "Disque inconnu ou banc pas encore installé."
        threading.Thread(target=fil_vitesse, args=(lettre,), daemon=True).start()
    elif chemin == "/disque":
        d = next((x for x in disques_publics() if x["lettre"] == str(corps.get("lettre", "")).upper()), None)
        if not d or not d["ok"]:
            return (d or {}).get("raison") or "Disque inconnu."
        t.regler(disque=d["lettre"], dossier_modeles=r["dossier_modeles"] if V.gere(r["yt2md"]) else "")
    elif chemin == "/ia":
        if corps.get("effacer"):
            cle_effacer(t.donnees)
        mode = corps.get("mode", r["ia_reliee"])
        if mode not in ("aucune", "mcp", "cle"):
            return "Choix d'IA inconnu."
        maj = {"ia_reliee": mode}
        if mode == "cle":
            url = str(corps.get("url", r["ia_url"])).strip()
            try:
                url_chat(url)
            except ValueError as e:
                return str(e)
            maj.update(ia_url=url, ia_modele=str(corps.get("modele", r["ia_modele"])).strip())
            if corps.get("cle"):
                try:
                    cle_enregistrer(t.donnees, str(corps["cle"]).strip())
                except OSError as e:
                    return f"Je n'ai pas pu mettre la clé dans le coffre de Windows ({e}). Elle n'est pas gardée."
            if not fichier_cle(t.donnees).exists():
                return "Il faut saisir la clé."
        t.regler(**maj)
    elif chemin in ("/banc/lancer", "/banc/telecharger"):
        if "banc" not in MODS:
            return "Le banc d'essai n'est pas encore installé."
        if banc["etat"] in ("en_cours", "telechargement"):
            return "Une opération est déjà en cours."
        if chemin == "/banc/lancer":
            if not r["disque"]:
                return "Choisis d'abord un disque."
            if any(g.get("marque") == "amd" for g in (S["machine"] or {}).get("gpu") or []):
                return "Le banc d'essai ne connaît pas encore les cartes AMD : le modèle est déjà choisi selon la mémoire de ta carte."
            maj_banc(etat="en_cours", texte="Démarrage…", fait=0, total=0)
            threading.Thread(target=fil_banc, args=(t,), daemon=True).start()
        else:
            if "telechargement" not in MODS or not r["banc"].get("choix"):
                return "Rien à télécharger : fais d'abord le banc d'essai."
            t.banc_en_cours = True
            maj_banc(etat="telechargement", texte="Démarrage…")
            threading.Thread(target=fil_telechargement, args=(t,), daemon=True).start()
    elif chemin == "/banc/changer":
        res = T.lire_json(t.donnees / "banc" / "resultats.json")
        m = next((x for x in (res or {}).get("modeles", []) if x["id"] == corps.get("modele") and not x.get("refuse")), None)
        if not m:
            return "Ce modèle est refusé ou inconnu."
        noter_choix(t, res, {**res.get("choix", {}), "modele": m["id"], "par": "moi", "pourquoi": "Choisi par toi dans la liste."})
    return None


def etat_banc(t):
    r, b = t.reglages(), besoin_go()
    banc = dict(S["banc"])
    return {**banc, "installe": "banc" in MODS and "machine" in MODS, "telechargement_installe": "telechargement" in MODS,
            "disques": disques_publics(), "disque": r["disque"], "besoin_go": b,
            "estimation": {"place_go": b["max"], "banc_min": "15 à 40", "telechargement_min": round(b["max"] * 1024 / DEBIT_SUPPOSE_MO_S / 60),
                           "debit_mo_s": DEBIT_SUPPOSE_MO_S},
            "fait_reglages": bool((r["banc"] or {}).get("fait")), "telecharge": bool((r["banc"] or {}).get("telecharge"))}


def ia_publique(t, r):
    """Jamais la clé : seulement si elle existe et où elle est gardée."""
    return {"mode": r["ia_reliee"], "url": r["ia_url"], "modele": r["ia_modele"], "cle_enregistree": fichier_cle(t.donnees).exists(),
            "cle_endroit": str(fichier_cle(t.donnees))}


# ---------- questions de la personne et modèle de sens ----------
def arreter_question(t, corps):
    """Les questions viennent de l'IA (connexion.demander) ; la personne peut seulement les arrêter. L'étape « questions » range la demande."""
    if corps.get("arreter"):
        T.ecrire_json(t.donnees / "questions_a_ajouter" / f"{time.time_ns()}.json", {"arreter": str(corps["arreter"])[:10]})


def repondre_sujet(t, corps):
    """Une IA branchée a proposé un sujet (connexion.proposer) ; seul ce clic change les réglages. Le texte appliqué est celui qui était affiché."""
    p = next((p for p in C.propositions(t.donnees) if p["id"] == corps.get("id")), None)
    if not p or type(corps.get("accepter")) is not bool:
        return "Cette proposition ne sert plus : tes sujets ont changé depuis."
    r = t.reglages()
    if corps["accepter"]:
        if p["action"] == "ajouter":
            t.regler(buts={**r["buts"], p["sujet"]: p["but"]})
        else:
            t.regler(pauses=[*r["pauses"], p["sujet"]], priorites=[x for x in r["priorites"] if x != p["sujet"]])
        t.noter(f"sujet proposé par l'IA, accepté : {p['action']} {p['sujet']}")
        t.reveil.set()
    (t.donnees / C.PROPOSITIONS / f"{p['id']}.json").unlink(missing_ok=True)
    return ""


def lire_jsonl(chemin):
    try:
        return [json.loads(l) for l in chemin.read_text(encoding="utf-8").splitlines() if l.strip()]
    except (OSError, ValueError):
        return []


def questions_publiques(d):
    attente = [T.lire_json(p, {}) or {} for p in sorted((d / "questions_a_ajouter").glob("*.json"))]
    arretees = {a.get("arreter") for a in attente}
    projets = lire_jsonl(d / "base" / "liens.jsonl")
    res = []
    for q in lire_jsonl(d / "base" / "questions.jsonl"):
        p = q["parties"][0]
        res.append({"id": q["id"], "question": q["question"], "etat": "arrêt demandé" if q["id"] in arretees and q["etat"] == "ouverte" else q["etat"],
                    "videos": len(q["videos"]), "reponse": p["reponse"], "manque": p["manque"], "faits": p["faits"],
                    "projets": [{"nom": x["retenu"], "licence": x["infos"].get("licence", ""), "phrase": " ".join(f["phrase"] for f in x["fiches"]),
                                 "alertes": sorted({a for f in x["fiches"] for a in f["alertes"]})} for x in projets if x["question"] == q["id"] and x["etat"] == "confirme"]})
    return ([{"id": "", "question": a["question"], "etat": "reçue", "videos": 0, "reponse": "", "manque": "", "faits": [], "projets": []} for a in attente if a.get("question")]
            + res[::-1])[:10]


def conseils_publics(d):
    try:
        boite, fiches = C.lire_conseils(d)
    except OSError:
        return []
    actions = C.actions_conseils(boite)
    res = [{"id": "", "jeton": p.stem, "demande": a["demande"], "etat": "recue", "cree": int(p.stem) / 10**9}
           for p, a in boite if "demande" in a and p.stem.isascii() and p.stem.isdecimal()]
    for q in reversed(fiches):
        action = actions.get(q.get("id"))
        if action == "effacer":
            continue
        if action == "arreter" and q["etat"] in C.CONSEILS_OUVERTS:
            q["etat"] = "arretee"
        elif action == "reponses" and q["etat"] == "attente":
            q["etat"] = "choisit"
        q.pop("travail", None)  # pages lues, plusieurs centaines de Ko
        q["sources"] = C.sources_conseil(q)
        if q["etat"] != "finie":
            q["preuves"], q["resultat"] = [], None
        res.append(q)
    return sorted(res, key=lambda q: q.get("cree", 0), reverse=True)[:20]


def manque_sens(r, roles=("sens", "classement")):
    """Les modèles de ces rôles (par défaut ceux de la recherche : trouver par le sens, remettre en ordre) qui ne sont pas encore là."""
    modeles = Path(r["yt2md"] or ".") / "models" / "native-vision" / "models"
    return [e for e in catalogue() if e.get("role") in roles
            and not (r["yt2md"] and any((p / e["fichiers"][0]["nom"]).is_file() for p in (modeles / e["id"], modeles)))]


def telecharger_verif_cpu(t):
    """Version légère + « Base commune » : l'IA qui vérifie au processeur (Qwen3-4B, rôle verif_cpu) se télécharge dès que la personne
    accepte d'aider, même après l'installation. Rend vrai si le téléchargement part."""
    r = t.reglages()
    if (r["profil"] != "potato" or r.get("analyse") == "astra_seul" or r["commune_choix"] != "commune" or not r["yt2md"] or "telechargement" not in MODS or "machine" not in MODS
            or S["moteur"]["etat"] == "en_cours" or S.get("verif_cpu") or not manque_sens(r, ("verif_cpu",)) or not MODS["machine"].peut_verifier_cpu()):
        return False
    S["verif_cpu"] = True

    def fil():
        try:
            t.attendre_fenetre()  # téléchargement de travail : jamais avant le premier signal de la page, et en pause fenêtre fermée
            entrees, modeles = manque_sens(r, ("verif_cpu",)), Path(r["yt2md"]) / "models" / "native-vision" / "models"
            MODS["telechargement"].verifier_adresses((e, modeles) for e in entrees)
            for e in entrees:
                MODS["telechargement"].telecharger(e, modeles, verifier=False, avance=lambda f, tot: t.attendre_fenetre())
            t.noter("IA de vérification au processeur téléchargée")
        except Exception as err:  # noqa: BLE001 — nouvel essai au prochain démarrage ou au prochain choix
            t.noter(f"IA de vérification pas téléchargée : {type(err).__name__} {err}")
        finally:
            S["verif_cpu"] = False
    threading.Thread(target=fil, daemon=True).start()
    return True


FACULTATIFS = {"sens": ("sens", "classement"), "relecteur": ("relecteur",)}  # modèles que la personne télécharge si elle veut, dans Réglages


def etat_sens(r, cle="sens"):
    manque = manque_sens(r, FACULTATIFS[cle])
    return {"disponible": any(e.get("role") in FACULTATIFS[cle] for e in catalogue()), "installe": bool(r["yt2md"]) and not manque,
            "taille_go": round(sum(e["taille_go"] for e in manque), 1), **S.get(cle, {"texte": "", "pourcent": None})}


def fil_sens(t, cle="sens"):
    dire = lambda texte, pc=None: S.update({cle: {"texte": texte, "pourcent": pc}})  # noqa: E731
    try:
        dire("Téléchargement…", 0)
        r = t.reglages()
        entrees = manque_sens(r, FACULTATIFS[cle])
        modeles = Path(r["yt2md"]) / "models" / "native-vision" / "models"
        tel = MODS["telechargement"]
        tel.verifier_adresses((e, modeles) for e in entrees)
        for e in entrees:
            tel.telecharger(e, modeles, verifier=False,
                            avance=lambda f, tot, e=e: dire(f"Téléchargement de {e['nom']}…", int(100 * f / (tot or 1))))
        dire("")
        t.noter("modèles de la recherche téléchargés" if cle == "sens" else "relecteur téléchargé")
    except Exception as err:  # noqa: BLE001
        dire(str(err) or type(err).__name__)


OBSCURA = {"id": "obscura", "fichiers": [{"url": "https://github.com/h4ckf0r0day/obscura/releases/download/v0.2.9/obscura-x86_64-windows.zip", "nom": "obscura.zip",
                                        "taille": 72908826, "sha256": "3f0b770e5eee4aa2f3de8c0fff871cab47f5ec3c315312f7659b420acc9554e9"}]}


def etat_obscura(t):
    return {"installe": (t.donnees / "obscura" / "obscura.exe").is_file(), "mo": round(OBSCURA["fichiers"][0]["taille"] / 1e6), **S.get("obscura", {"texte": "", "pourcent": None})}


def action_obscura(t, corps):
    """Navigateur sans fenêtre, facultatif, pour les pages vides (cycle\\qwen_doc.page_affichee). Installé ou retiré par la personne."""
    dossier = t.donnees / "obscura"
    if corps.get("retirer"):
        try:
            (dossier / "obscura.exe").unlink(missing_ok=True)
        except OSError:
            return "Obscura lit une page en ce moment. Réessaie dans une minute."
        shutil.rmtree(dossier, ignore_errors=True)
        return None
    if "telechargement" not in MODS or etat_obscura(t)["installe"] or etat_obscura(t)["pourcent"] is not None:
        return None
    dire = lambda texte, pc=None: S.update(obscura={"texte": texte, "pourcent": pc})  # noqa: E731
    dire("Téléchargement…", 0)

    def fil():
        tel = t.donnees / "obscura_telechargement"
        try:
            a = Path(MODS["telechargement"].telecharger(OBSCURA, str(tel), avance=lambda f, tot: dire("Téléchargement…", int(100 * f / (tot or 1)))))
            dossier.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(a / "obscura.zip") as z:
                for nom in ("vcruntime140.dll", "vcruntime140_1.dll", "obscura.exe"):  # le programme en dernier : là = complet
                    (dossier / (nom + ".part")).write_bytes(z.read(nom))
                    os.replace(dossier / (nom + ".part"), dossier / nom)
            dire("")
            t.noter("Obscura installé (pages vides)")
        except Exception as err:  # noqa: BLE001 — montré dans la page
            dire(str(err) or type(err).__name__)
        finally:
            shutil.rmtree(tel, ignore_errors=True)
    threading.Thread(target=fil, daemon=True).start()
    return None


def action_cles(t, corps):
    """Une clé gratuite à la fois. Jamais renvoyée à la page ni écrite dans un journal."""
    try:
        if corps.get("effacer"):
            cles.effacer(corps.get("nom"), t.donnees)
        else:
            cles.enregistrer(corps.get("nom"), corps.get("cle", ""), t.donnees)
    except ValueError:
        return "Cette clé n'a pas la bonne forme. Recopie-la en entier."
    except OSError:
        return "Je n'ai pas pu ranger la clé dans le coffre de Windows. Elle n'est pas gardée."
    return None


def telecharger_sens(t, cle="sens"):
    r = t.reglages()
    if "telechargement" not in MODS or not r["yt2md"]:
        return "Le moteur d'analyse n'est pas encore installé."
    e = etat_sens(r, cle)
    if not e["disponible"] or e["installe"] or e["pourcent"] is not None:
        return None
    S[cle] = {"texte": "Téléchargement…", "pourcent": 0}
    threading.Thread(target=fil_sens, args=(t, cle), daemon=True).start()
    return None


def faite_par_astra(fichier, vus={}):  # noqa: B006 — mémoire voulue : une analyse finie ne change pas, elle n'est lue qu'une fois
    """« moteur » est écrit en tête du fichier (moteur\\lot.py, par_astra)."""
    try:
        date = fichier.stat().st_mtime
        if vus.get(fichier, (0,))[0] != date:
            with open(fichier, encoding="utf-8", errors="replace") as f:
                vus[fichier] = date, bool(re.search(r'"moteur":\s*"astra"', f.read(600)))
        return vus[fichier][1]
    except OSError:
        return False


_TITRES = {}
_TITRES_MOTEUR = {}
ID_VIDEO = re.compile(r"(?<![\w/=.-])[\w-]{11}(?![\w-])")


def titres_moteur(t):
    """Titres écrits par le moteur au téléchargement (<id>.titre.txt). Un titre lu n'est plus relu ; les dossiers voisins, une seule fois."""
    travail = t.dossier_travail(t.reglages())
    connus = _TITRES_MOTEUR.get(travail)
    fichiers = list(travail.glob("*.titre.txt"))
    if connus is None:
        connus = _TITRES_MOTEUR[travail] = {}
        fichiers = [*travail.parent.glob("*/*.titre.txt"), *fichiers]
    for p in fichiers:
        id_ = p.name.removesuffix(".titre.txt")
        if id_ not in connus:
            try:
                if titre := p.read_text(encoding="utf-8").strip():
                    connus[id_] = titre
            except (OSError, ValueError):
                pass
    return connus


def titres_affiches(t, *textes):
    """{identifiant: titre, ou ""} des vidéos citées dans ces textes : l'accueil montre le titre à la place du code."""
    cites = {i for i in ID_VIDEO.findall(json.dumps(textes, ensure_ascii=False).replace("\\n", " ")) if any((t.donnees / "file" / e / f"{i}.txt").exists() for e in ("a_faire", "fini", "erreurs"))}
    if not cites:
        return {}
    titres = titres_videos(t)
    return {i: titres.get(i, "") for i in cites}


def titres_videos(t):
    """Titres connus des vidéos : écrits par le moteur, ou trouvés par Argoveil (recherche, comptes suivis ; relus seulement si le fichier a changé)."""
    moteur = titres_moteur(t)
    p = t.donnees / "base" / "recherche_ajoutees.jsonl"
    try:
        date = p.stat().st_mtime
    except OSError:
        return moteur
    if _TITRES.get(p, (0,))[0] != date:
        _TITRES[p] = date, {a.get("id"): a["titre"] for a in T.commune.C.lire(p) if a.get("titre")}
    return {**moteur, **_TITRES[p][1]}


def action_compte(t, corps):
    """Suivre un compte, ou ne plus le suivre (ses vidéos et ses faits restent). Rend un message d'erreur, ou ""."""
    comptes = suivis.suivis(t.reglages())
    if corps.get("retirer"):
        t.regler(comptes=[c for c in comptes if c["cle"] != corps["retirer"]])
        return ""
    try:
        cle, url = suivis.lire_lien(corps.get("lien"))
    except ValueError as e:
        return str(e)
    if any(c["cle"] == cle for c in comptes):
        return "Tu suis déjà ce compte."
    if len(comptes) >= suivis.MAXI:
        return "Tu suis déjà 50 comptes. Retires-en un d’abord."
    suivis.oublier(t.donnees / "base", cle)
    t.regler(comptes=[*comptes, {"cle": cle, "url": url, "anciennes": corps.get("anciennes") is True}])
    t.noter("compte suivi ajouté")
    t.reveil.set()
    return ""


def suivi_videos(t):
    videos, titres, raisons = {}, titres_videos(t), T.lire_json(t.donnees / "video_echecs.json", {}) or {}
    for dossier in ("fini", "a_faire", "erreurs"):
        for p in (t.file / dossier).glob("*.txt"):
            if p.stem in videos:
                continue
            try:
                url = p.read_text(encoding="utf-8").strip()
            except (OSError, UnicodeError):
                continue
            if url.startswith(("http://", "https://")):
                videos[p.stem] = {"id": p.stem, "url": url, "etat": dossier, "titre": titres.get(p.stem, ""),
                                  **({"raison": raisons.get(p.stem, "inconnue")} if dossier == "erreurs" else {})}
                if dossier == "fini":
                    videos[p.stem]["astra"] = faite_par_astra(t.donnees / "analyses" / f"{p.stem}.json")
    return sorted(videos.values(), key=lambda v: {"a_faire": 0, "erreurs": 1, "fini": 2}[v["etat"]])


def etat(t, avec_videos=False):
    d = t.donnees
    av = {p.stem: T.lire_json(p, {}) for p in (d / "avancement").glob("*.json")} if (d / "avancement").exists() else {}
    suivi = t.dossier_travail(t.reglages()) / "fenetre.json"
    video = T.lire_json(suivi, {}) or {}
    tri = av.get("tri") or {}
    if tri and (d / "avancement" / "tri.json").stat().st_mtime < t.debut_etape:  # l'IA se charge encore : c'est l'avancement d'avant la pause
        av["tri"] = tri = {}
    try:
        date_video = suivi.stat().st_mtime
    except FileNotFoundError:
        date_video = 0
    video_vivante = time.time() - date_video < 90
    video_id = T.ident(video["url"]) if video.get("url") and video_vivante and date_video >= t.debut_etape else ""
    faits, verifies = {}, []
    base = d / "base" / "faits.jsonl"
    if base.exists():
        for l in base.read_text(encoding="utf-8").splitlines():
            if l.strip():
                f = json.loads(l)
                if not f.get("remplace_par"):  # comme dans « Savoir » : seulement la version actuelle
                    faits[f.get("statut", "?")] = faits.get(f.get("statut", "?"), 0) + 1
                    if f.get("statut") == "verifie":
                        verifies.append(f)
    public = t.etat_public()
    return {**public, "reglages": t.reglages(), "avancement": av, "faits": faits, "titres": titres_affiches(t, av, public.get("passees"), public.get("journal")),
            "base_commune": {"faits": lignes(d / "base" / "commune.jsonl"), "chez_toi": nombre_chez_toi(d, verifies)},
            **({"videos": suivi_videos(t), "comptes": suivis.public(d / "base", t.reglages())} if avec_videos else {}),
            "video": {**{k: video.get(k) for k in ("titre", "url", "phase", "fait", "total", "passe", "ecoule_s", "estime_s")},
                      "transcription": (video.get("transcription") or [])[-3:], "images": (video.get("images") or [])[-3:],
                      "vivante": video_vivante, "id": video_id},
            "commune_ouverte": bool(T.commune.invitation(d)), "aide": {"attente": T.commune.lire_etat(d).get("aide_attente")}, "apports": T.commune.lire_etat(d).get("apports"), "equipe": T.commune.lire_etat(d).get("equipe") is True, "a_regarder": T.commune.lire_etat(d).get("a_regarder") or [], "gardes": nombre_gardes(d), "pc": pc_public(), "banc": etat_banc(t), "ia": ia_publique(t, t.reglages()), "connexion": C.etat(d),
            "propositions": C.propositions(d), "questions": questions_publiques(d), "conseils": conseils_publics(d), "cles": cles.etat(d), "obscura": etat_obscura(t), "sens": etat_sens(t.reglages()), "relecteur": etat_sens(t.reglages(), "relecteur"),
            "maj": M.public(), "moteur": etat_moteur(t.reglages()), "avec_windows": avec_windows(), "windows_reduit": windows_reduit()}


ajout_document = threading.Lock()


@contextmanager
def libre(verrou):
    """Prend un verrou sans attendre : une lecture en cours ne doit pas figer la fenêtre."""
    if not verrou.acquire(blocking=False):
        raise B.Occupe("Une lecture est en cours. Réessaie dans un instant.")
    try:
        yield
    finally:
        verrou.release()


def supprimer_document(t, corps):
    if corps.get("confirme") is not True:
        return {"erreur": "Confirme d’abord la suppression."}
    identifiant = corps.get("id")
    introuvable = {"erreur": "Ce document n’est plus dans la liste."}
    if not isinstance(identifiant, str) or not D.IDENTIFIANT.fullmatch(identifiant):
        return introuvable
    with t.verrou_tour:
        if B.mode(t.donnees / "documents_prives") != stat.S_IFDIR:
            return introuvable
        dossier = next((p for p in D.dossiers(t.donnees) if p.name == identifiant), None)
        if dossier is None or B.mode(dossier) != stat.S_IFDIR:
            return introuvable
        if t.etape == "Lecture des documents":
            t.arreter("suppression d’un document")
        shutil.rmtree(dossier)
    return {"message": "Document supprimé avec les informations qui en viennent."}


def quota_chatgpt():
    """Pour le rapport : Codex trouvé ? connecté ? Lu sans rien consommer."""
    codex = astra.trouver_codex()
    if not codex:
        return "Codex introuvable sur ce PC"
    restes = astra.quota(codex, 15)
    return "reste " + " et ".join(f"{r} % ({'semaine' if s else '5 heures'})" for r, _, s in restes) if restes else "quota illisible, Codex est sans doute déconnecté"


def envoyer_rapport(t):
    """Le dernier rapport préparé part au serveur de la base commune, seulement quand la personne clique."""
    inv, texte = T.commune.invitation(t.donnees), getattr(t, "rapport", "")
    if not texte:
        return {"erreur": "Prépare d’abord le rapport."}
    if not inv or not T.commune.origine_ok(t.donnees, inv["adresse"]):
        return {"erreur": PAS_RELIE}
    try:
        numero = T.commune.V_client(inv["adresse"], inv["cle"]).envoyer("/rapport", texte=texte).get("recu")
    except urllib.error.HTTPError as e:
        return {"erreur": "Tu as déjà envoyé beaucoup de rapports aujourd’hui. Réessaie demain." if e.code == 429 else PAS_PARTI}
    except (OSError, ValueError):
        return {"erreur": PAS_PARTI}
    if type(numero) is not int:
        return {"erreur": PAS_PARTI}
    t.rapport = ""  # un double clic n'envoie pas deux fois
    t.noter("rapport envoyé à l'équipe")
    return {"envoye": numero}


def outils_donnees(t, corps):
    action = corps.get("action")
    d = t.donnees
    try:
        if action == "documents":
            return {"documents": D.liste(d)}
        if action == "supprimer-document":
            return supprimer_document(t, corps)
        if action == "rapport":
            phrase = corps.get("phrase")
            if not isinstance(phrase, str) or len(phrase) > 300 or "\n" in phrase or "\r" in phrase:
                return {"erreur": "Écris une courte phrase pour décrire le problème."}
            proc = t.proc
            etape = t.etape if proc and proc.poll() is None else ""
            file = t.etat_public()["file"]
            version = (T.lire_json(ICI / "version.json", {}) or {}).get("version")
            r, inv = t.reglages(), T.commune.invitation(d)
            choisis = Rapport.choix(r, t.profil(r), f"{t.etat} {t.raison}".strip(), inv, T.commune.lire_etat(d).get("erreur"), quota_chatgpt() if r["analyse"] != "qwen" else "")
            texte = Rapport.produire(d, phrase, version, S.get("machine") or {}, etape, t.restes or {}, file, choisis)
            for mot in T.commune.mots_prives(d):  # nom du compte Windows et du PC : jamais dans un rapport
                texte = re.sub(rf"(?<!\w){re.escape(mot)}(?!\w)", "…", texte, flags=re.I)
            t.rapport = texte  # « Envoyer » n'envoie que ce texte-là, celui que la personne a pu lire
            return {"rapport": texte}
        if action == "envoyer-rapport":
            return envoyer_rapport(t)
        if action == "liste":
            return {"fichiers": [{"choix": k, "nom": p.name} for k, (p, _) in B.disponibles(d).items()]}
        if action == "ouvrir":
            os.startfile(str(B.dossier(d)))
            return {"message": "Dossier Sauvegardes ouvert."}
        if action not in ("sauver", "restaurer"):
            return {"erreur": "Action inconnue."}
        if action == "restaurer" and corps.get("confirme") is not True:
            return {"erreur": "Confirme d’abord la restauration."}
        if t.banc_en_cours or S["banc"]["etat"] in ("en_cours", "telechargement") or S["moteur"]["etat"] == "en_cours":
            return {"erreur": "Attends la fin de l’installation ou du banc d’essai."}
        with libre(t.skills.verrou), libre(ajout_document), t.verrou_tour, B.verrou(d):
            pause = t.pause_main
            t.pause_main = True
            try:
                t.arreter("sauvegarde ou restauration")
                if action == "sauver":
                    B.sauver(d)
                    return {"message": "Sauvegarde créée dans le dossier Sauvegardes."}
                B.restaurer(d, corps.get("choix"))
                t.etape, t.etat, t.restes = "", "pause", None
                t.raison, t.accord, t.libre_depuis, t.pause_jusqua = "pause demandée", False, None, 0.0
                t.echecs, t.pannes = {}, {}
                return {"message": "Restauration terminée. L’ancien état est dans le dossier Sauvegardes. Clique sur Reprendre quand tu veux."}
            finally:
                if action == "sauver":
                    t.pause_main = pause
    except (B.Invalide, B.Occupe) as e:
        return {"erreur": str(e)}
    except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError, B.zipfile.LargeZipFile, B.zipfile.BadZipFile):
        if B.en_cours(d):
            return {"erreur": "La restauration s’est arrêtée. Ferme et rouvre Argoveil pour retrouver les données d’avant."}
        return {"erreur": "L’opération s’est arrêtée. Vérifie que le disque a assez de place et que le fichier est accessible."}


def fabrique(t):
    frappe = {}  # la base rangée, gardée pendant que la personne tape (environ 110 Mo pour 34 000 faits), rendue au plus tard 60 s après

    class Page(BaseHTTPRequestHandler):
        def acces_donnees(self, action):
            with t.acces:
                if self.command == "POST" or B.en_cours(t.donnees):  # un fait ou un document retiré, une sauvegarde remise : la base gardée n'est plus juste
                    frappe.clear()
                if B.en_cours(t.donnees):
                    self.send_response(503)
                    self.end_headers()
                    return
                return action()

        def envoyer(self, corps, type_="application/json"):
            langue = t.reglages().get("langue")
            if langue == "en" and type_ == "application/json":
                try:
                    corps = json.dumps(traduire(json.loads(corps), langue), ensure_ascii=False).encode("utf-8")
                except ValueError:
                    pass
            self.send_response(200)
            self.send_header("Content-Type", type_)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(corps)

        def maison(self):
            """Un site web ne doit pas pouvoir lire la base en faisant passer son adresse pour celle de cet ordinateur."""
            if self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
                return True
            self.send_response(403)
            self.end_headers()
            return False

        def skills(self, corps=None):
            if (self.headers.get("X-Argoveil-Skills") != "1" or
                    self.headers.get("Origin") not in (None, f"http://127.0.0.1:{PORT}")):
                self.send_response(403)
                self.end_headers()
                return
            try:
                if self.command == "POST":
                    taille = int(self.headers.get("Content-Length", "0"))
                    if not 0 < taille <= 8192:
                        raise ValueError("taille de la demande")
                    corps = json.loads(self.rfile.read(taille))
                    resultat = t.skills.agir(corps)
                else:
                    identifiant = parse_qs(urlparse(self.path).query).get("id", [""])[0]
                    resultat = t.skills.public(identifiant)
            except (OSError, ValueError, sqlite3.Error):
                resultat = {"erreur": "lecture"}
            return self.envoyer(json.dumps(resultat, ensure_ascii=False).encode("utf-8"))

        def do_GET(self):
            if self.maison():
                return self.acces_donnees(self.lire_page)

        def avec_partage(self, faits, voulue):
            if T.commune.lire_commune(t.donnees):  # une seule base : ce qui est parti est « Base commune », le reste est « seulement sur ce PC »
                reste = {f["id"] for f in T.commune.chez_toi(t.donnees, faits)}
                faits = [f if f.get("statut") != "verifie" or f["id"] in reste else {**f, "partage": True} for f in faits]
            communs = [] if voulue == "prive" else T.commune.faits(t.donnees, faits)
            return T.commune.sans_incomplets(faits, communs), D.faits(t.donnees), communs

        def ranger(self, faits, docs, communs, base, voulue):
            faits = R.avec_categories([f for f in faits if voulue != "prive" or not f.get("partage")] + docs + communs, base)
            return not faits, R.partie(faits, voulue)

        def chercher_frappe(self, base, q):
            voulue, maintenant = q.get("base", ""), time.monotonic()
            cle = (voulue, T.commune.lire_commune(t.donnees), t.reglages().get("langue"))
            if (garde := frappe.get("base")) and garde[0] == cle and maintenant - garde[1] < 60:
                _, _, vide, faits = garde  # copie locale : la minuterie peut vider « frappe » pendant la recherche
            else:
                frappe.clear()
                vide, faits = self.ranger(*self.avec_partage(R.lire(base / "faits.jsonl"), voulue), base, voulue)
                frappe["base"] = (cle, maintenant, vide, faits)
                rendre = threading.Timer(60, lambda: frappe.clear() if frappe.get("base", (0, 0))[1] == maintenant else None)
                rendre.daemon = True
                rendre.start()
            r = {**R.repondre(faits, q, R.places(base)), "base_vide": vide}
            return self.envoyer(json.dumps(r, ensure_ascii=False).encode("utf-8"))

        def lire_page(self):
            if urlparse(self.path).path == "/skills":
                return self.skills()
            u = urlparse(self.path)
            if u.path in ("/ciel", "/chercher", "/fait") and (q := {k: v[0][:300] for k, v in parse_qs(u.query).items()}).get("base") == "commune":
                c = T.commune.carte.lire(t.donnees / "base") if T.commune.lire_commune(t.donnees) else {}  # sans le choix « Base commune », rien n'est montré
                faits, places, question = T.commune.carte_en_francais(t.donnees, c.get("faits", [])), c.get("places") or {}, q.get("q", "")
                yt2md = t.reglages()["yt2md"]
                proches = C.sens.proches(t.donnees, yt2md, faits, [question])[0] if u.path == "/chercher" and question.strip() and q.get("mots") != "1" else None
                r = (R.ciel(faits, places) if u.path == "/ciel" else R.chercher([f for f in faits if f["id"] == q.get("id")], "") if u.path == "/fait"
                     else {**R.repondre(faits, q, places, proches, None if q.get("mots") == "1" else lambda f: C.sens.classer(yt2md, question, f, q.get("classer") == "1")), "commune_vide": not faits})
                return self.envoyer(json.dumps(r, ensure_ascii=False).encode("utf-8"))
            if self.path.startswith("/chercher?"):
                base = t.donnees / "base"
                q = {k: v[0][:300] for k, v in parse_qs(urlparse(self.path).query).items()}
                if q.get("mots") == "1":  # pendant la frappe : les mots seulement, aucune IA
                    return self.chercher_frappe(base, q)
                frappe.clear()
                faits, question = R.lire(base / "faits.jsonl"), q.get("q", "")
                if video := q.get("video"):
                    correspondants = []
                    for f in faits:
                        source = f.get("source") or {}
                        url = source.get("url")
                        if source.get("video") == video or (url and T.ident(url) == video):
                            correspondants.append(f)
                    r = R.chercher(R.avec_categories(correspondants, base), "", maxi=len(correspondants))
                    return self.envoyer(json.dumps(r, ensure_ascii=False).encode("utf-8"))
                faits, docs, communs = self.avec_partage(faits, q.get("base"))
                proches = C.sens.proches(t.donnees, t.reglages()["yt2md"], [*faits, *docs, *communs], [question])[0] if question.strip() else None
                vide, faits = self.ranger(faits, docs, communs, base, q.get("base", ""))
                r = R.repondre(faits, q, R.places(base), proches,
                               lambda f: C.sens.classer(t.reglages()["yt2md"], question, f, q.get("classer") == "1"), C.sens.SEUIL_CLASSEMENT)
                r["base_vide"] = vide
                return self.envoyer(json.dumps(r, ensure_ascii=False).encode("utf-8"))
            if u.path == "/ciel":
                base = t.donnees / "base"
                voulue, faits = parse_qs(u.query).get("base", [""])[0], R.lire(base / "faits.jsonl")
                faits = R.partie(R.avec_categories((T.commune.chez_toi(t.donnees, faits) if voulue == "prive" else faits) + D.faits(t.donnees), base), voulue)
                return self.envoyer(json.dumps(R.ciel(faits, R.places(base)), ensure_ascii=False).encode("utf-8"))
            if self.path.startswith("/fait?"):
                base = t.donnees / "base"
                i = parse_qs(urlparse(self.path).query).get("id", [""])[0]
                faits = D.faits(t.donnees) if i.startswith("D") else T.commune.faits(t.donnees) if i.startswith("C") else R.lire(base / "faits.jsonl")
                faits = R.avec_categories([f for f in faits if f.get("id") == i], base)
                return self.envoyer(json.dumps(R.chercher(faits, ""), ensure_ascii=False).encode("utf-8"))
            if self.path == "/idees":  # chaque idée avec le fait dont elle vient ; sans lui (retiré, remplacé), elle n'est plus montrée
                base = t.donnees / "base"
                faits = {f["id"]: f for f in R.lire(base / "faits.jsonl") if f.get("id") and not f.get("remplace_par") and f.get("statut") != "faux"}
                avis = T.commune.C.avis_idees(base)
                idees = [{k: i.get(k, "") for k in ("theme", "idee", "apport", "date")} | {"avis": avis.get(i["fait"], 0), "fait": R.chercher([faits[i["fait"]]], "")["faits"][0]}
                         for i in T.commune.C.lire(base / "idees.jsonl")[-60:] if i.get("fait") in faits and avis.get(i["fait"]) != -1]  # « Pas utile » : plus montrée, mais gardée pour que l'IA en tienne compte
                return self.envoyer(json.dumps({"idees": idees[::-1]}, ensure_ascii=False).encode("utf-8"))
            if self.path.startswith("/etat"):
                avec_videos = parse_qs(urlparse(self.path).query).get("videos") == ["1"]
                return self.envoyer(json.dumps(etat(t, avec_videos), ensure_ascii=False).encode("utf-8"))
            if self.path == "/commune":
                return self.envoyer(json.dumps(etat_commune(t), ensure_ascii=False).encode("utf-8"))
            if self.path == "/commune/partages":  # lecture seule : les derniers faits réellement envoyés à la base commune
                return self.envoyer(json.dumps(T.commune.partages(t.donnees), ensure_ascii=False).encode("utf-8"))
            if self.path in ("/logo.png", "/favicon.ico"):
                return self.envoyer((ICI / "logo.png").read_bytes(), "image/png")
            if self.path in POLICES:
                return self.envoyer((ICI / self.path[1:]).read_bytes(), "font/ttf")
            scripts = {"/savoir.js": "savoir.js", "/skills.js": "skills.js", "/demander.js": "demander.js"}
            if self.path in scripts:
                return self.envoyer((ICI / scripts[self.path]).read_bytes(), "text/javascript; charset=utf-8")
            self.envoyer((ICI / "page.html").read_bytes(), "text/html; charset=utf-8")

        def ajouter_document(self):
            self.close_connection = True
            if (self.headers.get("Origin") != f"http://127.0.0.1:{PORT}"
                    or self.headers.get("Content-Type") != "application/octet-stream"):
                self.send_response(403)
                self.end_headers()
                return
            tailles = self.headers.get_all("Content-Length", [])
            erreur = ""
            if (self.headers.get("Transfer-Encoding") is not None or len(tailles) != 1
                    or not re.fullmatch(r"[0-9]{1,8}", tailles[0]) or not 0 < int(tailles[0]) <= D.LIMITE_FICHIER):
                erreur = "Choisis un fichier non vide de 10 Mo au plus."
            elif not ajout_document.acquire(blocking=False):
                erreur = "Un autre document est en cours d’ajout. Réessaie dans un instant."
            else:
                try:
                    nom = unquote(self.headers.get("X-Argoveil-Nom", ""), errors="strict")
                    theme = unquote(self.headers.get("X-Argoveil-Sujet", ""), errors="strict")
                    n = int(tailles[0])
                    self.connection.settimeout(15)
                    brut = self.rfile.read(n)
                    if len(brut) != n:
                        raise D.Illisible("Le fichier n’a pas été reçu en entier.")
                    D.ajouter(t.donnees, nom, theme, t.reglages()["buts"], brut)
                except D.Illisible as e:
                    erreur = str(e)
                except UnicodeError:
                    erreur = "Le nom du fichier est illisible."
                except OSError:
                    erreur = "Le document n’a pas pu être copié."
                finally:
                    ajout_document.release()
            self.envoyer(json.dumps({"erreur": erreur}, ensure_ascii=False).encode("utf-8"))

        def do_POST(self):
            if not self.maison():
                return
            # Seulement depuis la fenêtre du logiciel (même machine) : refus des autres origines
            if self.headers.get("Origin") not in (None, f"http://127.0.0.1:{PORT}"):
                self.send_response(403)
                self.end_headers()
                return
            if self.path in ("/skills", "/document"):  # longs : hors du verrou de la fenêtre, qui resterait figée
                if B.en_cours(t.donnees):
                    self.send_response(503)
                    self.end_headers()
                    return
                return self.skills() if self.path == "/skills" else self.ajouter_document()
            if self.path == "/outils-donnees":
                if self.headers.get("Origin") != f"http://127.0.0.1:{PORT}" or self.headers.get_content_type() != "application/json":
                    self.send_response(403)
                    self.end_headers()
                    return
            if self.path == "/conseil" and self.headers.get_content_type() != "application/json":
                self.send_response(403)
                self.end_headers()
                return
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n < 0 or self.path == "/outils-donnees" and n > 4096 or self.path == "/conseil" and not 0 < n <= 8192:
                    raise ValueError
            except ValueError:
                self.send_response(400)
                self.end_headers()
                return
            try:
                corps = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                corps = {}
            corps = corps if isinstance(corps, dict) else {}
            if self.path == "/outils-donnees" and corps.get("action") == "sauver" and not B.en_cours(t.donnees):
                return self.agir(corps)  # longue, mais ne fait que lire : la fenêtre reste vivante
            return self.acces_donnees(lambda: self.agir(corps))

        def agir(self, corps):
            if self.path == "/conseil":
                try:
                    with B.verrou(t.donnees):
                        erreur = C.deposer_conseil(t.donnees, corps)
                except (B.Occupe, B.Invalide) as e:
                    erreur = str(e)
                if erreur:
                    return self.envoyer(json.dumps({"erreur": erreur}, ensure_ascii=False).encode("utf-8"))
                t.reveil.set()
                return self.envoyer(json.dumps(etat(t), ensure_ascii=False).encode("utf-8"))
            if self.path == "/outils-donnees":
                return self.envoyer(json.dumps(outils_donnees(t, corps), ensure_ascii=False).encode("utf-8"))
            if self.path == "/reglages":
                if corps.get("commune_choix", "commune") not in ("commune", "chez_moi") or corps.get("profil", "potato") not in ("potato", "complet") \
                        or corps.get("analyse", "qwen") not in ("qwen", "astra", "astra_seul") or corps.get("reprise", "auto") not in ("auto", "demander") \
                        or corps.get("langue", "fr") not in ("fr", "en") or corps.get("croix", "") not in ("", "reduire", "fermer") \
                        or any(type(corps.get(k, False)) is not bool for k in ("commune_videos", "mesures", "prives_partir", "chercher_videos", "maj_auto", "notifications", "avec_windows", "windows_reduit")):
                    return self.envoyer(json.dumps({**etat(t), "erreur": "Choix inconnu."}, ensure_ascii=False).encode("utf-8"))
                if any(type(corps.get(k, 50)) is not int or not 0 <= corps.get(k, 50) <= 95 for k in ("quota_fond", "quota_videos")):
                    return self.envoyer(json.dumps({**etat(t), "erreur": QUOTA_FAUX}, ensure_ascii=False).encode("utf-8"))
                r_avant = t.reglages()
                avant = r_avant["commune_choix"]
                t.regler(**{k: v for k, v in corps.items() if k in T.DEFAUT and k != "comptes"})  # comptes : seulement par /compte, qui contrôle le lien
                t.noter("réglages enregistrés")
                if any(r_avant[k] != t.reglages()[k] for k in ("analyse", "quota_fond", "quota_videos")):
                    t.astra = {}  # nouvel essai tout de suite avec la nouvelle limite
                    T.commune.noter_etat(t.donnees, prochain=0)
                if corps.get("prives_partir", r_avant["prives_partir"]) != r_avant["prives_partir"]:
                    T.commune.noter_etat(t.donnees, prives_prochain=0)
                if corps.get("commune_choix", avant) != avant:
                    t.noter("base commune : " + ("choisie (partage et aide en échange de l'accès)" if corps["commune_choix"] == "commune" else "gardée chez moi"))
                    T.commune.noter_etat(t.donnees, prochain=0, erreur="")
                    if corps["commune_choix"] == "chez_moi":
                        T.commune.noter_etat(t.donnees, prives_prochain=0)  # et après l'étape en cours, si elle confiait encore des faits
                        threading.Thread(target=T.commune.prives.retirer_du_serveur, args=(t.donnees,), daemon=True).start()
                telecharger_verif_cpu(t)
                voulu, reduit = corps.get("avec_windows"), corps.get("windows_reduit", windows_reduit())
                if voulu is not None and not (voulu and avec_windows() and reduit == windows_reduit()):  # décochée : retire aussi une entrée désactivée dans le Gestionnaire des tâches
                    try:
                        erreur = "" if avec_windows(voulu, reduit) == voulu else WINDOWS_REFUSE
                    except OSError:
                        erreur = WINDOWS_ECHEC
                    if erreur:
                        return self.envoyer(json.dumps({**etat(t), "erreur": erreur}, ensure_ascii=False).encode("utf-8"))
            elif self.path in ("/mesurer", "/vitesse", "/disque", "/ia", "/banc/lancer", "/banc/telecharger", "/banc/changer"):
                erreur = action_banc(t, self.path, corps)
                if erreur:
                    return self.envoyer(json.dumps({**etat(t), "erreur": erreur}, ensure_ascii=False).encode("utf-8"))
            elif self.path in ("/cles", "/obscura"):
                if erreur := (action_cles if self.path == "/cles" else action_obscura)(t, corps):
                    return self.envoyer(json.dumps({**etat(t), "erreur": erreur}, ensure_ascii=False).encode("utf-8"))
            elif self.path in ("/question", "/sens/telecharger", "/relecteur/telecharger", "/moteur"):
                erreur = arreter_question(t, corps) if self.path == "/question" else action_moteur(t, corps) if self.path == "/moteur" else telecharger_sens(t, self.path.split("/")[1])
                if erreur:
                    return self.envoyer(json.dumps({**etat(t), "erreur": erreur}, ensure_ascii=False).encode("utf-8"))
            elif self.path == "/commune/invitation":
                if erreur := action_commune(t, self.path, corps):
                    return self.envoyer(json.dumps({**etat(t), "erreur": erreur}, ensure_ascii=False).encode("utf-8"))
            elif self.path == "/maj":
                if M.agir(corps.get("action"), t.donnees / "mises_a_jour"):
                    fermer_pour_maj(t)
            elif self.path == "/sujet-document":
                nom, sujet = corps.get("nom"), corps.get("sujet")
                if (not isinstance(nom, str) or not 1 <= len(nom.strip()) <= 40
                        or not isinstance(sujet, str) or len(sujet) > 40
                        or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", sujet)):
                    r = {**etat(t), "erreur": "Choisis un nom de sujet valide."}
                    return self.envoyer(json.dumps(r, ensure_ascii=False).encode("utf-8"))
                buts = t.reglages()["buts"]
                if not buts.get(sujet):
                    t.regler(buts={**buts, sujet: nom.strip()})
                    t.noter(f"sujet ajouté : {sujet}")
                    t.reveil.set()
            elif self.path == "/erreur-page":  # signature seulement, contrôlée par mesures.ALERTE
                T.mesures.alerter(f"page {corps.get('type')} {corps.get('ligne')}", t.reglages())
            elif self.path == "/sujet-propose":
                if erreur := repondre_sujet(t, corps):
                    return self.envoyer(json.dumps({**etat(t), "erreur": erreur}, ensure_ascii=False).encode("utf-8"))
            elif self.path == "/ajouter":
                t.ajouter(str(corps.get("liens", "")).split(), corps.get("premier") is True)
                if corps.get("suivi") is True:
                    t.reveil.set()
                    return self.envoyer(json.dumps(etat(t, True), ensure_ascii=False).encode("utf-8"))
            elif self.path == "/compte":
                erreur = action_compte(t, corps)
                return self.envoyer(json.dumps({**etat(t, True), **({"erreur": erreur} if erreur else {})}, ensure_ascii=False).encode("utf-8"))
            elif self.path == "/pause":
                minutes = corps.get("minutes", 0)
                t.pauser(minutes if type(minutes) is int and 0 < minutes <= 1440 else 0)
            elif self.path == "/idee_avis":  # 1 utile, -1 pas utile, 0 avis retiré
                fait, avis, base = corps.get("fait"), corps.get("avis"), t.donnees / "base"
                if type(avis) is int and avis in (-1, 0, 1) and any(i.get("fait") == fait for i in T.commune.C.lire(base / "idees.jsonl")):
                    with t.verrou:
                        T.commune.C.ecrire_atomique(base / "idees_avis.json", json.dumps({**{k: v for k, v in T.commune.C.avis_idees(base).items() if k != fait}, **({fait: avis} if avis else {})}))
            elif self.path == "/reprendre":
                t.pannes = {}  # « Réessayer maintenant » après une panne : même bouton
                t.reprendre()
            self.envoyer(json.dumps(etat(t), ensure_ascii=False).encode("utf-8"))

        def log_message(self, *a):
            pass
    return Page


def fermer_pour_maj(t):
    """L'installation attend 3 s puis remplace les fichiers : Argoveil s'arrête avant, le script de mise à jour le relance."""
    t.arret.set()

    def fin():
        fermer_fenetres(fenetres(titre_fenetre(PORT)))  # l'ancienne page ne reste pas à l'écran pendant l'installation ; la nouvelle s'ouvre après
        os._exit(0)
    attente = threading.Timer(2, fin)  # le temps de lire « Installation en cours »
    attente.daemon = False  # appelé depuis un fil « daemon » : sans cela, Argoveil finit avant d'avoir fermé la fenêtre
    attente.start()


POLICES = ("/polices/SpaceGrotesk.ttf", "/polices/Atkinson-Regular.ttf", "/polices/Atkinson-Bold.ttf")
MAJ_PAGE = """<!DOCTYPE html><meta charset="utf-8"><title>Argoveil</title><body style="font-family:system-ui;background:#0f1424;color:#e8ecf8;padding:40px">
<h1>{titre}</h1><p>{texte}</p></body>"""


def donnees_lancement(args=None):
    args = [a for a in sys.argv[1:] if a not in ("--discret", "--reduit", "test")] if args is None else args
    racine = ICI.parent
    if racine.parent.name.lower() == "versions-argoveil":
        racine = racine.parent.parent
    return Path(args[0]) if args else racine / "donnees"


def deja_lance(donnees=None):
    import hmac
    import secrets
    from http.client import HTTPConnection, HTTPException

    fichier = Path(donnees if donnees is not None else donnees_lancement()) / "instance.json"
    try:
        infos = json.loads(fichier.read_bytes())
        port = infos["port"]
        jeton = _dpapi(bytes.fromhex(infos["secret"]), False)
        if not 1 <= port <= 65535 or not re.fullmatch(rb"[0-9a-f]{64}", jeton):
            return None
        defi = secrets.token_hex(16)
        connexion = HTTPConnection("127.0.0.1", port, timeout=0.5)
        try:
            # L'autre serveur doit connaître le secret sans qu'on le lui envoie.
            connexion.request("GET", f"/instance/{defi}")
            rep = connexion.getresponse()
            if rep.status == 200 and hmac.compare_digest(rep.read(33), hmac.digest(jeton, defi.encode(), "sha256")):
                return port, jeton
        finally:
            connexion.close()
    except (OSError, ValueError, TypeError, KeyError, HTTPException):
        return None


def titre_fenetre(port):
    return "Argoveil" if port == 8771 else f"Argoveil ({port})"


def montrer_fenetre(titre="Argoveil"):
    """Ramène devant la fenêtre déjà ouverte. False s'il n'y en a pas : jamais deux fenêtres."""
    u = ctypes.WinDLL("user32")
    u.FindWindowW.argtypes, u.FindWindowW.restype = [ctypes.c_wchar_p, ctypes.c_wchar_p], ctypes.c_void_p
    u.ShowWindow.argtypes, u.SetForegroundWindow.argtypes = [ctypes.c_void_p, ctypes.c_int], [ctypes.c_void_p]
    h = u.FindWindowW("Chrome_WidgetWin_1", titre)  # fenêtre « application » d'Edge : son titre est exactement celui de la page
    if h:
        u.ShowWindow(h, 9)  # 9 = la rouvrir si elle est réduite
        u.SetForegroundWindow(h)
    return bool(h)


def fenetres(titre):
    """Toutes les fenêtres « application » qui portent exactement ce titre."""
    u = ctypes.WinDLL("user32")
    u.FindWindowExW.argtypes, u.FindWindowExW.restype = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p], ctypes.c_void_p
    trouvees, h = [], None
    while (h := u.FindWindowExW(None, h, "Chrome_WidgetWin_1", titre)) and h not in trouvees:
        trouvees.append(h)
    return trouvees


def fermer_fenetres(liste):
    """Comme un clic sur la croix (WM_CLOSE) ; sans effet sur une fenêtre déjà fermée."""
    u = ctypes.WinDLL("user32")
    u.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    for h in liste:
        u.PostMessageW(h, 0x0010, None, None)


def remplacer_fenetre(instance):
    """Au démarrage : ouvre la fenêtre, puis ferme celles d'avant (leur jeton ne vaut plus rien). Dans cet ordre, Edge ne s'arrête pas entre les deux."""
    anciennes = fenetres(titre_fenetre(instance[0]))
    ouvrir(instance)
    for _ in range(40 if anciennes else 0):  # 10 s au plus pour que la nouvelle soit là
        if set(fenetres(titre_fenetre(instance[0]))) - set(anciennes):
            break
        time.sleep(0.25)
    fermer_fenetres(anciennes)


def attendre_fermeture(t, titre, pas=1.0, tours=25):
    """Rend la main quand la fenêtre a été fermée (voir suivre_fenetre). On compte des tours, pas des heures : un PC
    qui sort de veille n'est pas une fenêtre fermée. Réduite, la fenêtre existe toujours. Avant le premier signe de la page : on attend."""
    vue, silence, dernier = False, 0, None
    while not t.arret.wait(pas):
        presente = bool(fenetres(titre))
        vue = vue or presente
        if presente and t.vie is not None:  # fenêtre couverte ou réduite : Edge peut endormir la page et ses signaux, mais Windows la montre toujours ouverte
            t.signe_de_vie()
        if presente or t.vie is None or t.vie != dernier or B.en_cours(t.donnees):
            silence, dernier = 0, t.vie
            continue
        silence += 1
        if silence >= (tours if vue else 120):  # la page fait signe toutes les 20 s ; onglet de navigateur en arrière-plan : une fois par minute
            return


def suivre_fenetre(t, instance, reduit=False):
    """Tant qu'Argoveil vit. Fenêtre fermée : selon le choix de la personne (demandé la première fois), il s'arrête, ou il continue réduit, avec son icône près de l'horloge.
    Rend la main quand il doit s'arrêter."""
    titre, ouverte_a = titre_fenetre(instance[0]), [-60.0]

    def rouvrir():
        if not montrer_fenetre(titre) and time.monotonic() - ouverte_a[0] > 10:  # Edge met quelques secondes à s'ouvrir : un double clic n'ouvre pas deux fenêtres
            ouverte_a[0] = time.monotonic()
            ouvrir(instance)

    def tour():
        if t.arret.is_set():
            return "arret"
        t.signe_de_vie()  # réduit, le travail continue
        if fenetres(titre) or not EDGE.exists() and ouverte_a[0] > 0:  # sans Edge, la fenêtre est un onglet qu'on ne sait pas reconnaître : le clic suffit
            return "rouverte"
        return ""
    while not t.arret.is_set():
        if not reduit:
            choix = t.reglages()["croix"]
            attendre_fermeture(t, titre, tours=25 if choix == "fermer" else 3)
            if t.arret.is_set() or Z.session_finit():
                return
            r = t.reglages()  # relu : il a pu changer depuis l'ouverture
            if not (choix := r["croix"]):
                choix, demarrage = Z.demander(r["langue"], not avec_windows() or not windows_reduit())
                if choix:
                    t.regler(croix=choix)
                if demarrage:
                    try:
                        refus = "" if avec_windows(True, True) else WINDOWS_REFUSE
                    except OSError:
                        refus = WINDOWS_ECHEC
                    if refus:  # la case vient d'être cochée : ne pas laisser croire que c'est fait
                        M.toast("Argoveil", tr(refus, r["langue"]))
                    t.noter(refus or "Argoveil s'ouvrira réduit avec Windows")
                if fenetres(titre):  # rouverte pendant la question
                    continue
            if choix != "reduire":
                return
            t.noter("fenêtre fermée : Argoveil continue, réduit près de l'horloge")
        ouverte_a[0] = -60.0
        sys.argv.append("--reduit")  # une mise à jour relance Argoveil avec les mêmes arguments (maj.py) : réduit s'il l'était
        try:
            fin = Z.rester(rouvrir, tour, t.reglages()["langue"])
        finally:
            sys.argv.remove("--reduit")
        reduit = False
        if fin != "rouverte":
            t.noter("Argoveil réduit : " + ("fermé par son icône" if fin == "quitter" else fin))
            return


def ouvrir(instance=None):
    if instance is None:
        instance = deja_lance()
        if instance is None or montrer_fenetre(titre_fenetre(instance[0])):
            return
    port, jeton = instance
    url = f"http://127.0.0.1:{port}/#{jeton.decode()}"
    if EDGE.exists():
        subprocess.Popen([str(EDGE), f"--app={url}", "--window-size=1200,900"], creationflags=SANS_FENETRE)
    else:
        os.startfile(url)


def page_privee(t, jeton):
    import hmac

    # Les appels de la page, y compris ceux des scripts, gardent leurs propres en-têtes.
    script = b"""<script>
(() => {
  const cle = 'argoveil';
  const fragment = location.hash.slice(1);
  if (/^[0-9a-f]{64}$/.test(fragment)) {
    sessionStorage.setItem(cle, fragment);
    history.replaceState(null, '', location.pathname + location.search);
  }
  const jeton = sessionStorage.getItem(cle);
  const envoyer = window.fetch.bind(window);
  window.fetch = (url, options) => {
    if (!jeton || new URL(url, location.href).origin !== location.origin) return envoyer(url, options);
    const headers = new Headers(options?.headers);
    headers.set('X-Argoveil', jeton);
    return envoyer(url, {...options, headers, mode:'same-origin'});
  };
})();
</script>"""

    class Page(fabrique(t)):
        def acces_local(self):
            if not self.maison():
                return False
            if self.headers.get("Origin") in (None, f"http://127.0.0.1:{PORT}"):
                return True
            return self.refuser()

        def refuser(self):
            self.send_response(403)
            self.end_headers()
            return False

        def jeton_valide(self):
            return hmac.compare_digest(self.headers.get("X-Argoveil", "").encode("latin-1"), jeton)

        def do_GET(self):
            if not self.acces_local():
                return
            defi = re.fullmatch(r"/instance/([0-9a-f]{32})", self.path)
            if defi:
                return self.envoyer(hmac.digest(jeton, defi[1].encode(), "sha256"), "application/octet-stream")
            if self.path == "/":
                M.fenetre_ouverte()
                page = (ICI / "page.html").read_bytes()
                titre = f"<title>{titre_fenetre(PORT)}</title>".encode()
                page = page.replace(b"<title>Argoveil</title>", titre + script, 1)
                return self.envoyer(page, "text/html; charset=utf-8")
            if self.path.startswith("/maj/installer?"):  # lien de la notification Windows : code à usage unique, sans le jeton
                code = parse_qs(urlparse(self.path).query).get("code", [""])[0]
                ok = M.code_valide(code) and M.agir("installer", t.donnees / "mises_a_jour")
                langue = t.reglages().get("langue")
                self.envoyer(MAJ_PAGE.format(**{k: tr(v, langue) for k, v in ({"titre": "Mise à jour en cours", "texte": "Argoveil se ferme, s’installe et se rouvre tout seul dans une minute. Tu peux fermer cet onglet."} if ok else
                                                                              {"titre": "Lien périmé", "texte": "Ouvre Argoveil : la mise à jour s’y trouve, dans un cadre en haut de l’accueil."}).items()}).encode(), "text/html; charset=utf-8")
                if ok:
                    fermer_pour_maj(t)
                return
            if self.jeton_valide():
                t.signe_de_vie()  # seule la fenêtre d'Argoveil a le jeton : elle est ouverte
                return super().do_GET()
            if self.path in ("/logo.png", "/favicon.ico", "/savoir.js", "/skills.js", "/demander.js", *POLICES):
                return super().do_GET()
            self.refuser()

        def do_POST(self):
            if not self.acces_local():
                return
            if self.jeton_valide():
                t.signe_de_vie()
                if self.path == "/vie":  # signal de vie de la fenêtre, toutes les 20 s
                    self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1024))
                    return self.envoyer(b"{}")
                return super().do_POST()
            if (PORT == 8771 and self.headers.get("Origin") == "http://127.0.0.1:8771"
                    and self.path in ("/pause", "/reprendre")):
                def commande():
                    t.pauser() if self.path == "/pause" else t.reprendre()
                    self.envoyer(b'{"ok":true}')

                self.close_connection = True
                # lire le petit corps envoyé ({}) : fermer avec des octets non lus fait couper la connexion par Windows
                self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1024))
                return self.acces_donnees(commande)
            self.refuser()

    return Page


DEMARRAGE = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROUVE = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"  # le Gestionnaire des tâches y note ce que la personne a désactivé : lu, jamais changé
WINDOWS_REFUSE = "Windows n'ouvrira pas Argoveil : c'est désactivé dans le Gestionnaire des tâches, page « Applications de démarrage »."

WINDOWS_ECHEC = "Windows a refusé de changer l'ouverture d'Argoveil au démarrage."


def commandes_windows():
    """(fenêtre ouverte, réduit) : les deux commandes qu'Argoveil peut donner à Windows. Réduit, le dossier des données est toujours écrit : une version d'avant prendrait « --reduit » pour lui."""
    debut = [str(Path(sys.executable).with_name("pythonw.exe")), "-X", "utf8", str(Path(__file__).resolve())]  # chemin entier : Windows démarre dans un autre dossier
    d = str(donnees_lancement().resolve())
    return (subprocess.list2cmdline(debut if d == str(donnees_lancement([]).resolve()) else [*debut, d]),  # même commande, que le dossier habituel ait été donné ou non
            subprocess.list2cmdline([*debut, d, "--reduit"]))


def commande_gardee():
    """La commande gardée par Windows, ou "". Une version d'avant pouvait y écrire le dossier habituel : rendue comme celle d'aujourd'hui."""
    import winreg as w
    try:
        with w.OpenKey(w.HKEY_CURRENT_USER, DEMARRAGE) as k:
            gardee = str(w.QueryValueEx(k, "Argoveil")[0]).lower()
    except OSError:
        return ""
    fenetre, reduit = (c.lower() for c in commandes_windows())
    return fenetre if gardee == reduit.removesuffix(" --reduit") else gardee


def windows_reduit():
    """Au démarrage de Windows, Argoveil s'ouvre-t-il réduit ?"""
    return commande_gardee() == commandes_windows()[1].lower()


def avec_windows(vouloir=None, reduit=False):
    """Argoveil s'ouvre-t-il avec Windows ? Vrai ou Faux donné : le change, pour cette personne seulement. Lu dans Windows, jamais dans les réglages : c'est propre à ce PC."""
    import winreg as w
    commandes = commandes_windows()
    les_notres = [c.lower() for c in commandes]
    if vouloir is not None:
        with w.CreateKey(w.HKEY_CURRENT_USER, DEMARRAGE) as k:
            if vouloir:
                w.SetValueEx(k, "Argoveil", 0, w.REG_SZ, commandes[reduit])
            else:
                if commande_gardee() in les_notres:  # jamais celle d'un autre Argoveil installé
                    w.DeleteValue(k, "Argoveil")
    if commande_gardee() not in les_notres:
        return False
    try:
        with w.OpenKey(w.HKEY_CURRENT_USER, APPROUVE) as k:
            return not w.QueryValueEx(k, "Argoveil")[0][0] & 1  # premier octet impair : désactivé
    except (OSError, IndexError, TypeError):
        return True


class ServeurLocal(ThreadingHTTPServer):
    allow_reuse_address = False

    def server_bind(self):
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def demarrer(donnees, fenetre=True, reduit=False):
    import hashlib

    donnees = Path(donnees).resolve()
    identifiant = hashlib.sha256(os.path.normcase(str(donnees)).encode()).hexdigest()
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    k.CreateMutexW.restype = ctypes.c_void_p
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    verrou = k.CreateMutexW(None, False, f"Global\\Argoveil-{identifiant}")
    erreur = ctypes.get_last_error()
    if not verrou:
        raise ctypes.WinError(erreur)
    try:
        if erreur != 183:  # premier lancement pour ce dossier
            return demarrer_seul(donnees, fenetre, reduit)
        if fenetre and not reduit:
            for _ in range(150):
                if instance := deja_lance(donnees):
                    if not montrer_fenetre(titre_fenetre(instance[0])):
                        ouvrir(instance)
                    break
                time.sleep(0.2)
                k.CloseHandle(verrou)  # l'autre est peut-être en train de se fermer : dès qu'il a fini, on démarre
                verrou = k.CreateMutexW(None, False, f"Global\\Argoveil-{identifiant}")
                if verrou and ctypes.get_last_error() != 183:
                    return demarrer_seul(donnees, fenetre, reduit)
    finally:
        k.CloseHandle(verrou)


def demarrer_seul(donnees, fenetre, reduit=False):
    import secrets
    global PORT

    if B.en_cours(donnees):
        with B.verrou(donnees):
            B.retablir(donnees)
    t = T.Travailleur(donnees)
    jeton = secrets.token_hex(32).encode()
    page = page_privee(t, jeton)
    try:
        serveur = ServeurLocal(("127.0.0.1", PORT), page)
    except OSError as e:
        if e.winerror not in (10013, 10048):
            raise
        serveur = ServeurLocal(("127.0.0.1", 0), page)
    PORT = serveur.server_port
    try:
        fichier = donnees / "instance.json"
        tmp = fichier.with_suffix(".tmp")
        B.ecrire(tmp, json.dumps({"port": PORT, "secret": _dpapi(jeton, True).hex()}).encode())
        tmp.replace(fichier)
    except OSError:
        serveur.server_close()
        raise
    os.environ["CYCLE_DONNEES"] = str(t.donnees)  # banc.lancer() y écrit banc\resultats.json
    charger_modules()
    t.banc_requis = "banc" in MODS
    r = t.reglages()
    if V.gere(r["yt2md"]):
        try:
            V.copier_code(r["yt2md"])  # le code du moteur suit la version d'Argoveil
        except OSError as e:
            t.noter(f"code du moteur pas mis à jour ({e}) : nouvel essai au prochain démarrage")
    manque_moteur(r, rafraichir=True)
    telecharger_verif_cpu(t)  # accepté avant, mais téléchargement coupé : il reprend
    if r["yt2md"]:
        os.environ.update({k: v for k, v in t.env(r).items() if k in ("PATH", "CYCLE_YT2MD", "CYCLE_FFMPEG")})
    choisi = t.donnees / "moteur_video.txt"
    S["dossier_moteur"] = choisi.read_text(encoding="utf-8").strip() if choisi.is_file() else ""
    res = T.lire_json(t.donnees / "banc" / "resultats.json")
    if res:
        S["banc"].update(etat="fini", texte="Dernier banc d'essai", resultats=presenter(res))

    def avis_maj():
        with t.acces:
            return not B.en_cours(t.donnees) and t.reglages()["maj"]

    def maj_avant():
        if (t.reglages()["maj_auto"] is not True or B.en_cours(t.donnees) or S["moteur"]["etat"] == "en_cours" or S.get("verif_cpu")
                or any(S.get(c, {}).get("pourcent") is not None for c in FACULTATIFS)):  # un modèle se télécharge : ne pas le couper
            return False
        if not M.avant_tache(t.donnees / "mises_a_jour"):
            return False
        fermer_pour_maj(t)
        return True
    t.maj_avant = maj_avant
    t.prevenir = M.toast

    def travailler():
        if "machine" in MODS:
            mesurer_machine()
            corriger_profil(t)
        t.boucle()

    travail = threading.Thread(target=travailler, daemon=True)
    travail.start()
    threading.Thread(target=M.veiller, args=(avis_maj, t.donnees / "mises_a_jour", PORT, lambda: T.commune.lire_etat(t.donnees).get("version_publiee", ""), lambda: t.reglages().get("langue")), daemon=True).start()
    if fenetre:
        reduit = reduit and r["premier_lancement_fait"]  # rien n'est encore choisi : la fenêtre s'ouvre
        if not reduit:
            threading.Timer(1, remplacer_fenetre, args=((PORT, jeton),)).start()

        def fermer():
            try:
                suivre_fenetre(t, (PORT, jeton), reduit)
            finally:
                serveur.shutdown()  # même après une erreur : jamais un Argoveil caché sans fenêtre ni icône

        threading.Thread(target=fermer, daemon=True).start()
    try:
        serveur.serve_forever()
    finally:
        t.arret.set()
        t.reveil.set()
        serveur.server_close()
        travail.join(40)  # l'étape en cours et son modèle s'arrêtent proprement, elle reprendra au prochain lancement


def test():
    import tempfile
    T.DEFAUT["langue"] = "fr"  # le test ne dépend pas de la langue de Windows
    M.toast = lambda *a: None  # jamais de vraie notification pendant un essai
    assert not montrer_fenetre("aucune fenêtre ne porte ce titre")
    from types import SimpleNamespace
    from unittest.mock import patch as remplace
    with tempfile.TemporaryDirectory() as d:
        signes_windows = []

        def tours(presences, signes=lambda n: 1.0):
            """Nombre de tours avant la fermeture (None : toujours ouvert à la fin de la liste)."""
            n = [0]

            def attendre(_):
                n[0] += 1
                faux.vie = signes(n[0])
                return n[0] > len(presences)
            signes_windows.clear()
            faux = SimpleNamespace(arret=SimpleNamespace(wait=attendre), vie=None, donnees=Path(d), signe_de_vie=lambda: signes_windows.append(n[0]))
            with remplace.dict(globals(), fenetres=lambda titre: [1] if presences[n[0] - 1] else []):
                attendre_fermeture(faux, "x")
            return n[0] if n[0] <= len(presences) else None
        assert tours([1] * 5 + [0] * 60) == 30  # fermée : arrêt après 25 tours sans signe
        assert tours([1] * 500) is None  # ouverte ou réduite, même sans signe (sortie de veille) : jamais
        assert len(signes_windows) == 500  # page endormie par Edge : la fenêtre compte toujours comme ouverte, le travail continue
        assert tours([1] + [0] * 20 + [1] + [0] * 24) is None  # rouverte à temps
        assert tours([1] + [0] * 200, lambda n: n // 20) is None  # la page fait encore signe
        assert tours([0] * 300, lambda n: None) is None  # page pas encore ouverte
        assert tours([1] * 50, lambda n: None) is None and not signes_windows  # jamais de travail avant le premier signal de la page
        assert tours([0] * 300) == 121  # onglet de navigateur : deux minutes

    demandes, avis = [], []

    def fermee(choix, reponse="", fins=("quitter",), reduit=False, eteint=False, visibles=(), windows=False, refuse=False):
        """Ce qui se passe quand la fenêtre est fermée : (fois réduit, questions, choix gardé, arguments pendant qu'il est réduit)."""
        demandes.clear()
        r, questions, args, fins, visibles = {"croix": choix, "langue": "fr"}, [], [], list(fins), list(visibles)
        faux = SimpleNamespace(arret=threading.Event(), reglages=lambda: dict(r), regler=lambda **k: r.update(k), noter=lambda x: None, signe_de_vie=lambda: None)
        with remplace.dict(globals(), attendre_fermeture=lambda t, titre, tours=0: None, fenetres=lambda titre: visibles.pop(0) if visibles else [], windows_reduit=lambda: False, avec_windows=lambda *a: demandes.append(a) or not refuse), \
                remplace.object(M, "toast", side_effect=lambda *a: avis.append(a)), \
                remplace.object(Z, "demander", side_effect=lambda langue, demarrage: questions.append(1) or (reponse, windows)), remplace.object(Z, "session_finit", return_value=eteint), \
                remplace.object(Z, "rester", side_effect=lambda ouvrir, tour, langue: args.append(sys.argv[-1]) or fins.pop(0)):
            suivre_fenetre(faux, (1, b""), reduit)
        assert "--reduit" not in sys.argv
        return len(args), len(questions), r["croix"], set(args)
    assert fermee("", "reduire") == (1, 1, "reduire", {"--reduit"}) and fermee("", "fermer") == (0, 1, "fermer", set())
    assert (True, True) not in demandes and fermee("", "reduire", windows=True)[0] == 1 and (True, True) in demandes and not avis  # case « quand Windows démarre »
    assert fermee("", "reduire", windows=True, refuse=True)[0] == 1 and avis == [("Argoveil", WINDOWS_REFUSE)]  # refusé par Windows : dit, pas seulement noté
    assert fermee("", "") == (0, 1, "", set())  # question fermée sans choisir : Argoveil se ferme, et la reposera
    assert fermee("reduire")[:2] == (1, 0) and fermee("fermer")[:2] == (0, 0)
    assert fermee("reduire", fins=("rouverte", "rouverte", "arret"))[:2] == (3, 0)  # rouverte par l'icône puis refermée : réduit de nouveau
    assert fermee("fermer", reduit=True)[0] == 1 and fermee("fermer", reduit=True, fins=("rouverte",))[0] == 1  # démarré réduit avec Windows
    assert fermee("", "reduire", eteint=True) == (0, 0, "", set())  # Windows s'éteint : aucune question
    assert fermee("", "reduire", visibles=[[1]]) == (1, 1, "reduire", {"--reduit"}) and fermee("", "fermer", visibles=[[1]])[:2] == (0, 1)  # rouverte pendant la question : elle ne se repose pas
    import urllib.request
    global PORT
    with tempfile.TemporaryDirectory() as d, socket.socket() as prise:
        prise.bind(("127.0.0.1", 0))
        prise.listen()
        PORT = port_pris = prise.getsockname()[1]
        th = threading.Thread(target=demarrer, args=(d, False), daemon=True)
        th.start()
        for _ in range(50):
            instance = deja_lance(d)
            if instance:
                break
            time.sleep(0.1)
        assert instance and instance[0] == PORT != port_pris
        adresse_essai = f"http://127.0.0.1:{PORT}"
        try:
            urllib.request.urlopen(adresse_essai + "/etat").close()
            raise AssertionError("Une requête sans jeton a pu lire l’état.")
        except urllib.error.HTTPError as err:
            assert err.code == 403
        jeton = instance[1].decode()

        class AccesEssai(urllib.request.BaseHandler):
            def http_request(self, req):
                if req.full_url.startswith(adresse_essai + "/"):
                    req.add_unredirected_header("X-Argoveil", jeton)
                return req

        urllib.request.install_opener(urllib.request.build_opener(AccesEssai()))
        e = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/etat").read())
        assert e["etat"] in ("démarrage", "attente du premier lancement"), e["etat"]
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}/ajouter", json.dumps({"liens": "https://youtu.be/abcdefghijk"}).encode(),
                                     {"Content-Type": "application/json"})
        e = json.loads(urllib.request.urlopen(req).read())
        assert e["file"]["a_faire"] == 1, e["file"]
        suivi, travail = Path(d) / "avancement" / "tri.json", Path(d) / "travail"  # le titre de la vidéo triée, si le moteur l'a écrit
        for p in (suivi.parent, travail):
            p.mkdir(parents=True, exist_ok=True)
        suivi.write_text('{"total": 1, "fait": 0, "en_cours": "abcdefghijk"}', encoding="utf-8")
        trie = lambda: json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/etat").read())["titres"]  # noqa: E731
        assert trie() == {"abcdefghijk": ""}  # vidéo connue, titre pas encore écrit
        assert ID_VIDEO.findall("https://youtu.be/abcdefghijk ?v=abcdefghijk abcdefghijk : Four") == ["abcdefghijk"]  # jamais dans une adresse
        (travail / "abcdefghijk.titre.txt").write_text("Le pain\n", encoding="utf-8")
        assert trie() == {"abcdefghijk": "Le pain"}
        suivi.write_text('{"total": 1, "fait": 0, "en_cours": "aujourdhuis"}', encoding="utf-8")
        assert trie() == {}  # un mot de onze lettres n'est pas une vidéo
        suivi.write_text('{"total": 1, "fait": 0, "en_cours": "abcdefghijk"}', encoding="utf-8")
        faux = T.Travailleur(d)
        assert etat(faux)["avancement"]["tri"]["fait"] == 0
        faux.debut_etape = time.time() + 5  # étape relancée après une pause : l'ancien avancement ne revient pas
        assert etat(faux)["avancement"]["tri"] == {}
        suivi.unlink()
        mauvais = urllib.request.Request(f"http://127.0.0.1:{PORT}/pause", b"{}", {"Origin": "http://exemple.com"})
        try:
            urllib.request.urlopen(mauvais)
            raise AssertionError("une autre origine a pu agir")
        except urllib.error.HTTPError as err:
            assert err.code == 403
        (Path(d) / "base").mkdir(exist_ok=True)
        (Path(d) / "base" / "faits.jsonl").write_text(json.dumps({"id": "F1", "theme": "x", "sujet": "Été", "texte": "couper les blancs", "statut": "probable"}), encoding="utf-8")
        lire = lambda chemin, **h: json.loads(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}{chemin}", headers=h)).read())  # noqa: E731
        assert lire("/chercher?q=%C3%A9t%C3%A9&base=averifier")["faits"][0]["id"] == "F1" and lire("/chercher?q=%C3%A9t%C3%A9")["total"] == 0 and not lire("/chercher?q=")["base_vide"]
        assert [e[0] for e in lire("/ciel?base=averifier")["etoiles"]] == ["F1"] and not lire("/ciel")["etoiles"] and lire("/chercher?q=ete&statut=verifie")["total"] == 0
        try:
            lire("/chercher?q=ete", Host="exemple.com")
            raise AssertionError("un autre site a pu lire la base")
        except urllib.error.HTTPError as err:
            assert err.code == 403
        assert lire("/etat")["connexion"]["nombre"] == 0
        # fenêtre ouverte : signal de vie ; choix de la base commune et de la version contrôlés ; pas d'accès sans le choix « Base commune »
        assert urllib.request.urlopen(urllib.request.Request(f"{adresse_essai}/vie", b"{}")).read() == b"{}"
        envoi = lambda corps: json.loads(urllib.request.urlopen(urllib.request.Request(f"{adresse_essai}/reglages", json.dumps(corps).encode(),  # noqa: E731
                                                                                       {"Content-Type": "application/json"})).read())
        assert envoi({"commune_choix": "pirate"})["erreur"] and envoi({"profil": "gpu"})["erreur"] and lire("/commune")["choix"] == ""
        assert envoi({"commune_choix": "chez_moi"})["reglages"]["commune_choix"] == "chez_moi" and "a_partager" not in lire("/commune")
        # carte de la base commune : montrée seulement avec le choix « Base commune », jamais mêlée à la base de la personne
        (Path(d) / "base").mkdir(exist_ok=True)
        (Path(d) / "base" / "carte_commune.json").write_text(json.dumps({"version": "v", "places": {}, "faits": [
            {"id": "C7", "n": 7, "texte": "Fait commun en attente.", "sujet": "Four", "theme": "cuisine", "statut": "en_attente", "categorie": "cuisine", "commune": True}]}), encoding="utf-8")
        with remplace.object(C.sens, "proches", side_effect=AssertionError), remplace.object(C.sens, "classer", side_effect=AssertionError):  # pendant la frappe : aucune IA
            for suite in ("&base=averifier", "", "&base=commune"):
                r = lire("/chercher?q=ete&mots=1" + suite)
                assert [f["id"] for f in r["faits"]] == (["F1"] if "averifier" in suite else []) and not r["a_classer"], suite
            fichier = Path(d) / "base" / "faits.jsonl"
            avant = fichier.read_bytes()
            assert lire("/chercher?q=ete&mots=1&base=averifier")["total"] == 1
            fichier.write_bytes(b"")  # fait retiré, puis une action de la fenêtre : il ne doit plus sortir
            envoi({"commune_choix": "chez_moi"})
            assert lire("/chercher?q=ete&mots=1&base=averifier")["total"] == 0
            fichier.write_bytes(avant)
            envoi({"commune_choix": "chez_moi"})
        assert lire("/ciel?base=commune")["etoiles"] == [] and lire("/chercher?q=&base=commune")["commune_vide"] is True and lire("/fait?id=C7&base=commune")["faits"] == []
        assert envoi({"commune_choix": "commune"})["reglages"]["commune_choix"] == "commune"
        assert [e[0] for e in lire("/ciel?base=commune")["etoiles"]] == ["C7"] and "C7" not in json.dumps(lire("/ciel"))
        vrai_proches, C.sens.proches = C.sens.proches, lambda d, y, f, q: [{x["id"]: .9 for x in f if x["id"] == "C7"}]
        try:  # aucun mot commun : la base commune se cherche aussi par le sens
            assert lire("/chercher?q=zzz&base=commune")["ids"] == ["C7"]
        finally:
            C.sens.proches = vrai_proches
        assert lire("/chercher?q=four&base=commune")["ids"] == ["C7"] and lire("/fait?id=C7&base=commune")["faits"][0]["statut"] == "en_attente"
        # une seule base pour qui participe : le fait parti est « Base commune », sa copie sous la citation de la page n'est pas montrée deux fois, le reste est « seulement sur ce PC »
        fichiers = [Path(d) / "base" / "faits.jsonl", Path(d) / "base" / "commune.jsonl", Path(d) / "commune_vus.txt", Path(d) / "base" / "carte_commune.json"]
        avant = [f.read_bytes() if f.exists() else None for f in fichiers]
        cite = "The oven must be hot before the bread goes in."
        mien = lambda i, texte, page: {"id": i, "theme": "cuisine", "sujet": "Four", "texte": texte, "statut": "verifie", "date": "2026-12-27", "source": {}, "preuve": page, "note": f"[reconnue] {page} : Citation : « {cite if i == 'F8' else 'Une autre phrase de la page, assez longue.'} »"}  # noqa: E731
        try:
            fichiers[0].write_text("".join(json.dumps(f) + "\n" for f in (mien("F8", "Le four doit être chaud avant d'enfourner.", "https://example.org/a"), mien("F9", "Le four du voisin est neuf.", "https://example.org/b"))), encoding="utf-8")
            fichiers[1].write_text("".join(json.dumps({"n": n, "texte": x, "statut": "verifie", "theme": "cuisine", "preuve": "https://example.org/a"}) + "\n" for n, x in ((8, cite), (9, "Un four à bois chauffe en deux heures."))), encoding="utf-8")
            fichiers[2].write_text("+F8\n+F9\n", encoding="utf-8")
            assert lire("/etat")["base_commune"]["chez_toi"] == 2  # pas encore sur la carte : visibles ici
            fichiers[3].write_text(json.dumps({"version": "w", "places": {}, "faits": [{"id": "C8", "n": 8, "texte": cite, "statut": "verifie", "commune": True}]}), encoding="utf-8")
            r = {f["id"]: f["partage"] for f in lire("/chercher?q=")["faits"]}
            assert r == {"F8": True, "F9": None, "C9": None}, r  # F9 est noté « envoyé » mais la base commune ne l'a pas : il reste visible « seulement sur ce PC »
            assert [f["id"] for f in lire("/chercher?q=&base=prive")["faits"]] == [e[0] for e in lire("/ciel?base=prive")["etoiles"]] == ["F9"] and lire("/etat")["base_commune"] == {"faits": 2, "chez_toi": 1}
        finally:
            for f, contenu in zip(fichiers, avant):
                f.unlink(missing_ok=True) if contenu is None else f.write_bytes(contenu)
        assert envoi({"commune_choix": "chez_moi"})["reglages"]["commune_choix"] == "chez_moi"
        # étape « Comment veux-tu utiliser Argoveil ? » : un seul envoi, relu ensuite ; valeur inconnue refusée sans rien changer
        assert envoi({"chercher_videos": 1})["erreur"] and envoi({"chercher_videos": True})["reglages"]["chercher_videos"] is True and envoi({"chercher_videos": False})["reglages"]["chercher_videos"] is False
        assert envoi({"maj_auto": "oui"})["erreur"] and envoi({"maj_auto": True})["reglages"]["maj_auto"] is True and envoi({"maj_auto": False})["reglages"]["maj_auto"] is False
        # ouvrir avec Windows : écrit dans une clé d'essai, jamais dans la vraie ; absent d'un envoi, rien ne change
        import winreg
        essai_ = rf"Software\ArgoveilEssai{os.getpid()}"
        with remplace.dict(globals(), DEMARRAGE=essai_ + r"\R", APPROUVE=essai_ + r"\A"):
            try:
                assert lire("/etat")["avec_windows"] is False and envoi({"avec_windows": "oui"})["erreur"] and envoi({"avec_windows": True})["avec_windows"] is True
                assert envoi({"maj_auto": False})["avec_windows"] is True and "avec_windows" not in envoi({})["reglages"]
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, DEMARRAGE) as k_:
                    lance = winreg.QueryValueEx(k_, "Argoveil")[0]
                    assert "pythonw.exe" in lance and "serveur.py" in lance, lance
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, APPROUVE) as k_:  # désactivé dans le Gestionnaire des tâches : respecté, et dit
                    winreg.SetValueEx(k_, "Argoveil", 0, winreg.REG_BINARY, b"\x03" + bytes(11))
                refus_ = envoi({"avec_windows": True})
                assert refus_["avec_windows"] is False and refus_["erreur"] == WINDOWS_REFUSE
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, APPROUVE) as k_:
                    assert winreg.QueryValueEx(k_, "Argoveil")[0][0] == 3
                def entree():
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, DEMARRAGE) as k_:
                        return winreg.EnumValue(k_, 0)[1] if winreg.QueryInfoKey(k_)[1] else None
                assert entree() and "erreur" not in envoi({"avec_windows": False}) and entree() is None  # bloquée puis décochée : retirée quand même
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, APPROUVE)
                assert envoi({"avec_windows": True})["avec_windows"] is True and envoi({"avec_windows": False})["avec_windows"] is False and entree() is None
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, DEMARRAGE, 0, winreg.KEY_WRITE) as k_:
                    winreg.SetValueEx(k_, "Argoveil", 0, winreg.REG_SZ, "autre.exe")
                envoi({"avec_windows": False}); assert entree() == "autre.exe"
                assert envoi({"avec_windows": True, "windows_reduit": "oui"})["erreur"] and envoi({"croix": "autre"})["erreur"]
                etat_ = envoi({"avec_windows": True, "windows_reduit": True, "croix": "reduire"})
                assert etat_["avec_windows"] is etat_["windows_reduit"] is True and etat_["reglages"]["croix"] == "reduire" and "windows_reduit" not in etat_["reglages"]
                assert entree().endswith(" --reduit") and str(donnees_lancement().resolve()) in entree()
                assert envoi({"maj_auto": False})["windows_reduit"] is True and envoi({"avec_windows": True})["windows_reduit"] is True  # absent d'un envoi : gardé
                assert envoi({"avec_windows": True, "windows_reduit": False})["windows_reduit"] is False and "--reduit" not in entree()
                fenetre_, reduit_ = commandes_windows()
                with remplace.object(sys, "argv", ["serveur.py", str(donnees_lancement([])), "--reduit"]):
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, DEMARRAGE, 0, winreg.KEY_WRITE) as k_:  # 0.9.75 lancée avec le dossier habituel en argument
                        winreg.SetValueEx(k_, "Argoveil", 0, winreg.REG_SZ, reduit_.removesuffix(" --reduit"))
                    assert avec_windows() and not windows_reduit() and avec_windows(False) is False and entree() is None
                    assert commandes_windows() == (fenetre_, reduit_)  # dossier habituel donné ou non, réduit ou non : mêmes commandes, la case reste cochée
                envoi({"avec_windows": True, "windows_reduit": True, "croix": ""}); assert envoi({"avec_windows": False})["windows_reduit"] is False and entree() is None
                with remplace.object(winreg, "CreateKey", side_effect=PermissionError):
                    assert envoi({"avec_windows": True})["erreur"] == WINDOWS_ECHEC
            finally:
                for n_ in (DEMARRAGE, APPROUVE, essai_):
                    try:
                        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, n_)
                    except FileNotFoundError:
                        pass
        assert envoi({"commune_videos": "oui"})["erreur"] and envoi({"commune_videos": True})["reglages"]["commune_videos"] is True and envoi({"commune_videos": False})["reglages"]["commune_videos"] is False
        assert envoi({})["reglages"]["mesures"] is None and envoi({"mesures": "oui"})["erreur"] and envoi({"mesures": True})["reglages"]["mesures"] is True and envoi({"mesures": False})["reglages"]["mesures"] is False
        assert envoi({"prives_partir": 1})["erreur"] and envoi({"prives_partir": True})["reglages"]["prives_partir"] is True and envoi({"prives_partir": False})["reglages"]["prives_partir"] is False
        assert envoi({"analyse": "gpt"})["erreur"] and envoi({"reprise": "jamais"})["erreur"]
        # un message ajouté sans son anglais s'affichait en français (26/12/2026) : tout « raise X("…") » des sauvegardes et des documents, et chaque catégorie, a sa traduction
        import ast
        for fichier in (B.__file__, sys.modules["documents"].__file__ if "documents" in sys.modules else ICI.parent / "cycle" / "documents.py"):
            for n in ast.walk(ast.parse(Path(fichier).read_text(encoding="utf-8"))):
                if isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call) and n.exc.args and isinstance(n.exc.args[0], ast.Constant) and str(n.exc.args[0].value).endswith("."):
                    assert tr(n.exc.args[0].value) != n.exc.args[0].value, n.exc.args[0].value
        assert all(tr(v) != v for v in R.A.NOMS.values())
        assert traduire({"categories": {"cuisine": "Cuisine"}, "faits": [{"texte": "Divers", "categorie_nom": "Cuisine"}], "raisons": [["lien pas public", 2]]}, "en") == {
            "categories": {"cuisine": "Cooking"}, "faits": [{"texte": "Divers", "categorie_nom": "Cooking"}], "raisons": [["link not public", 2]]}
        assert traduire({"themes": [{"sous": ["Choix du modèle", "Autre", "Four · Pain"]}]}, "en") == {"themes": [{"sous": ["Choosing a model", "Other", "Four · Pain"]}]}
        suivi_ = {"depots": {"derniers": ["10:00  [suivi]  a/b sans version · nouveau", "10:01  GitHub est en panne : 3 logiciel(s) à regarder dans une heure", "10:02  [verifie]  Le four : 3 idée(s)",
                                             "[probable]  Si le port est fermé, le serveur ne répond plus", "[doublon de F12]  Un fait : finie"], "en_cours": "sujet minecraft"}}
        assert traduire(suivi_, "fr") == suivi_ and traduire(suivi_, "en")["depots"] == {
            "derniers": ["10:00  [followed]  a/b no version · new", "10:01  GitHub is down: 3 program(s) to look at in an hour", "10:02  [verifie]  Le four : 3 idée(s)",
                         "[probable]  Si le port est fermé, le serveur ne répond plus", "[duplicate of F12]  Un fait : finie"], "en_cours": "topic minecraft"}
        assert tr_en_cours("Comment cuire : finie") == "Comment cuire : finie" and tr_en_cours("Place les étoiles") == "Placing the stars" and tr_en_cours(T.commune.MODE_CPU).startswith("Light")
        assert traduire({"passees": [{"lignes": ["09:00  vidéo finie : abc"]}]}, "en") == {"passees": [{"lignes": ["09:00  video finished: abc"]}]}
        # toute ligne de suivi écrite dans cycle\\ a sa traduction (une nouvelle phrase oubliée resterait en français)
        for source in sorted((ICI.parent / "cycle").glob("*.py")):
            arbre = ast.parse(source.read_text(encoding="utf-8"))
            for n in (n for f in arbre.body if not getattr(f, "name", "").startswith("test") for n in ast.walk(f)):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("fait", "ligne") and n.args and "suivi" in ast.unparse(n.func.value):
                    a = n.args[0]
                    if isinstance(a, ast.JoinedStr):
                        exemple = "".join(str(p.value) if isinstance(p, ast.Constant) else "7" for p in a.values)
                        assert exemple.startswith("[") or not re.search(r"[a-zà-ÿ]{3}", exemple) or exemple in ("7 : 7",) or tr_suivi(exemple) != exemple \
                            or any(x in exemple for x in ("carte de la base commune", "aide à la vérification", "vidéo commune", "sujet 7", "7 : 7 logiciel")), (source.name, exemple)
                    elif isinstance(a, ast.Constant):
                        assert tr_suivi(a.value) != a.value, (source.name, a.value)
        video = next(f for f in ast.parse((ICI.parent / "cycle" / "commune.py").read_text(encoding="utf-8")).body if getattr(f, "name", "") == "video_commune")
        for phrase in (n.value.value for n in ast.walk(video) if isinstance(n, ast.Return) and isinstance(n.value, ast.Constant)):
            assert tr_suivi(f"vidéo commune : {phrase}") != f"vidéo commune : {phrase}", phrase  # dispensée plus haut : chaque réponse fixe est contrôlée ici
        garde = {"sujet": "Réseau", "texte": "Si le routeur ne répond plus", "raison": "donnée privée"}
        assert traduire({"gardes": [garde]}, "en") == {"gardes": [{**garde, "raison": "private data"}]}  # le fait de la personne reste tel quel
        assert traduire({"resultats": {"modeles": [{"raison": "lecture des images réelles 0.50 sous 0.6"}], "choix": {"pourquoi": "Choisi par toi dans la liste."}}}, "en") == {
            "resultats": {"modeles": [{"raison": "reading of real images 0.50 below 0.6"}], "choix": {"pourquoi": "Chosen by you in the list."}}}
        assert all(tr(r) != r for r in ("source pas publique", "lien pas public", "site non reconnu", "donnée privée", "pas de citation publique", "pas lisible depuis internet",
                   f"trop gros pour l'envoi (plus de {T.commune.OCTETS_ENVOI} octets)", T.commune.MODE_CPU, T.commune.MODE_LECTURE, "coffre de Windows indisponible", "modèle choisi absent ou refusé"))
        # langue (0.9.2) : « en » enregistrée et relue, « de » refusée, une erreur connue sort en anglais, le français reste le défaut
        assert lire("/etat")["reglages"]["langue"] == "fr" and envoi({"langue": "de"})["erreur"] and lire("/etat")["reglages"]["langue"] == "fr"
        assert envoi({"langue": "en"})["reglages"]["langue"] == "en" and lire("/etat")["reglages"]["langue"] == "en"
        assert envoi({"profil": "gpu"})["erreur"] == "Unknown choice." and "erreur" not in lire("/etat")
        assert tr("Ta carte X n'a que 4 Go de mémoire ; l'analyse des vidéos en demande au moins 6.", "en").startswith("Your card X has only 4 GB")
        assert tr("Pas assez de place : 3 Go libres, il en faut 9.", "fr") == "Pas assez de place : 3 Go libres, il en faut 9." and tr("texte inconnu", "en") == "texte inconnu"
        assert envoi({"langue": "fr"})["reglages"]["langue"] == "fr" and envoi({"profil": "gpu"})["erreur"] == "Choix inconnu."
        for faux_ in (-1, 96, "30", True, None):
            assert envoi({"quota_fond": faux_})["erreur"] == QUOTA_FAUX and lire("/etat")["reglages"]["quota_fond"] == 50
        assert envoi({"quota_fond": 0, "quota_videos": 10})["reglages"].items() >= {"quota_fond": 0, "quota_videos": 10}.items()
        envoi({"quota_fond": 50, "quota_videos": 20})
        usage = {"profil": "potato", "commune_choix": "chez_moi", "analyse": "astra", "reprise": "demander"}
        avant = lire("/etat")["reglages"]
        assert envoi(usage)["reglages"].items() >= usage.items() and lire("/etat")["reglages"].items() >= usage.items()
        assert lire("/commune")["choix"] == "chez_moi" and "a_partager" not in lire("/commune")  # case non cochée : rien à partager
        T.Travailleur(d).regler(**{k: avant[k] for k in usage})  # la suite du test repart des réglages d'avant
        assert lire("/commune/partages") == {"raisons": [], "envoyes": [], "en_file": [], "gardes": []}  # « Voir ce qui a été partagé » : lecture seule, rien d'envoyé
        assert set(lire("/etat")["pc"]) >= {"mesure"}
        assert lire("/skills", **{"X-Argoveil-Skills": "1"}) == {"essayes": [], "fiches": [], "fiche": None}
        for entetes in ({}, {"X-Argoveil-Skills": "1", "Origin": "https://exemple.invalid"},
                        {"X-Argoveil-Skills": "1", "Host": "exemple.invalid"}):
            try:
                lire("/skills", **entetes)
                raise AssertionError("une autre page peut lire les fiches")
            except urllib.error.HTTPError as err:
                assert err.code == 403
        demande = urllib.request.Request(
            f"http://127.0.0.1:{PORT}/skills",
            b'{"action":"lire","adresse":"https://exemple.invalid"}',
            {"Content-Type": "application/json", "X-Argoveil-Skills": "1", "Origin": f"http://127.0.0.1:{PORT}"},
        )
        with urllib.request.urlopen(demande) as reponse:
            assert json.load(reponse) == {"erreur": "adresse"}
        poster = lambda chemin, corps: json.loads(urllib.request.urlopen(urllib.request.Request(  # noqa: E731
            f"http://127.0.0.1:{PORT}{chemin}", json.dumps(corps).encode(), {"Content-Type": "application/json"})).read())
        base_conseils = Path(d) / "base" / "conseils.jsonl"
        conseil = {"id": "D001", "reponses": [], "preuves": [], "avancement": {}, "demande": "Comment trier mes photos ?", "etat": "attente", "cree": 1,
                   "questions": [{"texte": "Sur quoi ?", "choix": ["PC"]}],
                   "sources": [{"url": "https://exemple.invalid/a"}, {"url": "javascript:alert(1)"}]}
        base_conseils.write_text(json.dumps(conseil), encoding="utf-8")
        assert [s["url"] for s in lire("/etat")["conseils"][0]["sources"]] == ["https://exemple.invalid/a"]
        assert poster("/conseil", {"id": "../D001", "reponses": ["PC"]})["erreur"]
        assert poster("/conseil", {"id": "D001", "reponses": []})["erreur"]
        assert poster("/conseil", {"demande": "x" * 301})["erreur"]
        assert poster("/conseil", {"demande": "Une question", "effacer": "D001"})["erreur"]
        assert poster("/conseil", {"id": "D001", "reponses": [""]})["conseils"][0]["etat"] == "choisit"
        assert not poster("/conseil", {"demande": "Que faire avec des lentilles ?"}).get("erreur")
        assert not poster("/conseil", {"demande": "Quelle peinture choisir ?"}).get("erreur")
        assert "Trois" in poster("/conseil", {"demande": "Comment aérer la chambre ?"})["erreur"]
        assert poster("/conseil", {"effacer": "D001"})["conseils"][-1]["id"] == ""
        interdit = urllib.request.Request(f"http://127.0.0.1:{PORT}/conseil", b'{"demande":"Une question"}',
                                           {"Content-Type": "application/json", "Origin": "https://exemple.invalid"})
        try:
            urllib.request.urlopen(interdit)
            raise AssertionError("Une autre origine a déposé un conseil.")
        except urllib.error.HTTPError as err:
            assert err.code == 403
        assert poster("/question", {"question": "Quelle commande montre le coût ?", "theme": "x"})["questions"] == []  # seule l'IA demande
        poster("/reglages", {"buts": {"x": "but"}, "premier_lancement_fait": True})
        assert "déposée" in C.proposer(d, {"action": "ajouter", "sujet": "Jardin", "but": "Réussir ses tomates"}) and "déposée" in C.proposer(d, {"action": "pause", "sujet": "x"})
        ajout, pause = lire("/etat")["propositions"]
        assert lire("/etat")["reglages"]["buts"] == {"x": "but"} and "ne sert plus" in poster("/sujet-propose", {"id": "../reglages", "accepter": True})["erreur"]
        assert poster("/sujet-propose", {"id": ajout["id"]})["erreur"] and len(lire("/etat")["propositions"]) == 2  # sans réponse claire : rien
        e = poster("/sujet-propose", {"id": ajout["id"], "accepter": True})
        assert "erreur" not in e and e["reglages"]["buts"] == {"x": "but", "jardin": "Réussir ses tomates"} and e["propositions"] == [pause]
        assert poster("/sujet-propose", {"id": pause["id"], "accepter": False})["reglages"]["pauses"] == []
        C.proposer(d, {"action": "pause", "sujet": "x"})
        assert poster("/sujet-propose", {"id": lire("/etat")["propositions"][0]["id"], "accepter": True})["reglages"]["pauses"] == ["x"]
        C.proposer(d, {"action": "ajouter", "sujet": "tri", "but": "Trier ses photos"})
        tri = lire("/etat")["propositions"][0]["id"]
        poster("/reglages", {"buts": {"x": "but", "tri": "mon texte"}, "pauses": []})
        assert not lire("/etat")["propositions"]
        e = poster("/sujet-propose", {"id": tri, "accepter": True})
        assert e["erreur"] and e["reglages"]["buts"]["tri"] == "mon texte" and not e["propositions"]  # jamais écrasé
        poster("/reglages", {"buts": {"x": "but"}})

        def importer(nom="note.txt", sujet="x", contenu=b"Une phrase privee.", **h):
            entetes = {"Origin": f"http://127.0.0.1:{PORT}", "Content-Type": "application/octet-stream",
                       "X-Argoveil-Nom": nom, "X-Argoveil-Sujet": sujet, **h}
            req = urllib.request.Request(f"http://127.0.0.1:{PORT}/document", contenu, entetes)
            return json.loads(urllib.request.urlopen(req).read())

        for entetes in ({"Origin": "http://exemple.com"}, {"Origin": ""}, {"Host": "exemple.com"}):
            try:
                importer(**entetes)
            except urllib.error.HTTPError as err:
                assert err.code == 403
            else:
                raise AssertionError("Une autre origine a pu ajouter un document.")
        assert "nom" in importer(nom="..%2Fnote.txt")["erreur"] and "sujet" in importer(sujet="autre")["erreur"]
        assert "10 Mo" in importer(contenu=b"")["erreur"] and not D.dossiers(d)
        assert not importer()["erreur"]
        document, = D.dossiers(d)
        assert (document / "original.txt").read_bytes() == b"Une phrase privee."
        f = {"id": "D1", "statut": "document_prive", "sujet": "Phrase privée", "theme": "x", "texte": "Une phrase privee.",
             "source": {"document_prive": True, "nom": "note.txt", "citation": "Une phrase privee."}}
        D.garder(document, len(f["texte"]), [f])
        assert lire("/fait?id=D1")["faits"][0]["categorie"] == "divers"
        (Path(d) / "base" / "categories.json").write_text('{"D1":"cuisine"}', encoding="utf-8")
        fiche = lire("/fait?id=D1")["faits"][0]
        assert fiche["source"] == f["source"] and fiche["categorie"] == "cuisine" and fiche["theme"] == "x"
        assert lire("/chercher?q=privee&statut=document_prive&categorie=cuisine&theme=x")["ids"] == ["D1"]
        assert not lire("/chercher?q=privee&statut=verifie")["ids"]
        c = lire("/ciel")
        etoile = next(e for e in c["etoiles"] if e[0] == "D1")
        assert c["themes"][etoile[1]]["libelle"] == "Cuisine" and etoile[8] == -1
        attendu = {"id": document.name, "nom": "note.txt", "theme": "x", "nombre": None}
        assert D.liste(d) == [attendu]
        (document / "lu").touch()
        assert "reçue" in C.demander(d, "Quelle commande montre le coût ?", "x")
        poster("/reglages", {"premier_lancement_fait": False})
        e = poster("/question", {})
        assert "erreur" not in e and e["questions"][0]["etat"] == "reçue"
        assert "pas encore installé" in poster("/sens/telecharger", {})["erreur"] and not e["sens"]["installe"]
        assert "pas encore installé" in poster("/relecteur/telecharger", {})["erreur"]
        # clés gratuites : rangées, montrées seulement par leur état, effacées ; Obscura : installé en entier, puis retiré
        cle_essai = "essai-" + "c" * 30
        rep_ = poster("/cles", {"nom": "github", "cle": cle_essai})
        assert rep_["cles"] == {"keenable": "absente", "tinyfish": "absente", "github": "gardee"} and cle_essai not in json.dumps(rep_), rep_["cles"]
        assert not any(cle_essai.encode() in f.read_bytes() for f in Path(d).rglob("*") if f.is_file() and f.suffix in (".dpapi", ".json", ".log"))
        for faux_ in ({"nom": "github", "cle": "court"}, {"nom": "../x", "cle": cle_essai}, {"nom": "github", "cle": None}):
            assert "bonne forme" in poster("/cles", faux_)["erreur"]
        assert poster("/cles", {"nom": "github", "effacer": True})["cles"]["github"] == "absente"

        def faux_obscura(e, ou, avance):
            (Path(ou) / e["id"]).mkdir(parents=True)
            with zipfile.ZipFile(Path(ou) / e["id"] / "obscura.zip", "w") as z:
                for nom_ in ("obscura.exe", "vcruntime140.dll", "vcruntime140_1.dll"):
                    z.writestr(nom_, b"x")
            return str(Path(ou) / e["id"])
        garde_ = MODS.get("telechargement")
        MODS["telechargement"] = type("Faux", (), {"telecharger": staticmethod(faux_obscura)})
        try:
            poster("/obscura", {})
            for _ in range(100):
                if poster("/cles", {"nom": "github", "effacer": True})["obscura"]["installe"] and not (Path(d) / "obscura_telechargement").exists():
                    break
                time.sleep(.05)
            assert sorted(f.name for f in (Path(d) / "obscura").iterdir()) == ["obscura.exe", "vcruntime140.dll", "vcruntime140_1.dll"]
            assert poster("/obscura", {"retirer": True})["obscura"]["installe"] is False and not (Path(d) / "obscura").exists()
        finally:
            MODS.pop("telechargement") if garde_ is None else MODS.update(telechargement=garde_)
        # relecteur : téléchargement réel depuis une adresse locale, puis « Installé » ; l'adresse « depot: » ne contient jamais le nom du dépôt
        import hashlib
        import http.server
        with tempfile.TemporaryDirectory() as m:
            (Path(m) / "a.bin").write_bytes(b"modele")
            fichiers = http.server.ThreadingHTTPServer(("127.0.0.1", 0), lambda *a: type("F", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *b: None})(*a, directory=m))
            threading.Thread(target=fichiers.serve_forever, daemon=True).start()
            entree = {"id": "argoveil-relecteur", "nom": "Relecteur", "role": "relecteur", "taille_go": 0.4, "fichiers": [
                {"url": "depot:relecteur-1/a.bin", "nom": "a.bin", "taille": 6, "sha256": hashlib.sha256(b"modele").hexdigest()}]}
            (Path(m) / "catalogue.json").write_text(json.dumps([entree]), encoding="utf-8")
            with remplace.dict(globals(), ICI=Path(m)), remplace.object(M, "ici", lambda: {"depot": "a/b"}):
                assert catalogue()[0]["fichiers"][0]["url"] == f"{M.SITE}/a/b/releases/download/relecteur-1/a.bin"
            entree["fichiers"][0]["url"] = f"http://127.0.0.1:{fichiers.server_port}/a.bin"
            faux, notes = {"yt2md": m}, []
            with remplace.dict(globals(), catalogue=lambda: [entree]):
                assert etat_sens(faux, "relecteur") == {"disponible": True, "installe": False, "taille_go": 0.4, "texte": "", "pourcent": None}
                fil_sens(SimpleNamespace(reglages=lambda: faux, noter=notes.append), "relecteur")
                assert etat_sens(faux, "relecteur")["installe"] and notes == ["relecteur téléchargé"], (S.get("relecteur"), notes)
            S.pop("relecteur")
            fichiers.shutdown()
            fichiers.server_close()
        poster("/reglages", {"buts": {}})
        # Deux blocs du même nom se volent leur mise en page (« Mes buts » flottait sur tout l'écran, 17/12/2026).
        noms = re.findall(r'\bid="([^"$]+)"', "".join((ICI / n).read_text(encoding="utf-8") for n in ("page.html", "savoir.js", "skills.js")))
        assert len(noms) == len(set(noms)), [n for n in noms if noms.count(n) > 1]
        assert b"<html" in urllib.request.urlopen(f"http://127.0.0.1:{PORT}/").read()[:200].lower()

        def outils(corps, origine=f"http://127.0.0.1:{PORT}"):
            h = {"Content-Type": "application/json"}
            if origine:
                h["Origin"] = origine
            req = urllib.request.Request(f"http://127.0.0.1:{PORT}/outils-donnees", json.dumps(corps).encode(), h)
            return json.loads(urllib.request.urlopen(req).read())

        for origine in (None, "http://exemple.invalid"):
            try:
                outils({"action": "rapport", "phrase": "Le logiciel se bloque."}, origine)
                raise AssertionError("Une autre page a pu préparer le rapport.")
            except urllib.error.HTTPError as err:
                assert err.code == 403
        supprimer = {"action": "supprimer-document", "id": document.name, "confirme": True}
        for action in ({"action": "documents"}, supprimer):
            for origine in (None, "http://exemple.invalid"):
                try:
                    outils(action, origine)
                    assert False, "Une autre page a pu accéder aux documents."
                except urllib.error.HTTPError as err:
                    assert err.code == 403
        assert outils({"action": "documents"}) == {"documents": [{**attendu, "nombre": 1}]}
        assert "erreur" in outils({**supprimer, "confirme": False})
        for mauvais_id in ("../note.txt", "g" * 32, document.name[:-1], "0" * 32, 123):
            assert "erreur" in outils({**supprimer, "id": mauvais_id})
        assert document.is_dir()
        assert "message" in outils(supprimer)
        assert not document.exists() and outils({"action": "documents"}) == {"documents": []}
        assert not lire("/fait?id=D1")["faits"]
        assert not lire("/chercher?q=privee&statut=document_prive")["ids"]
        assert "erreur" in outils(supprimer)

        assert "erreur" in outils({"action": "rapport", "phrase": "a\nb"}) and "pas décrit" in outils({"action": "rapport", "phrase": ""})["rapport"]
        r = outils({"action": "rapport", "phrase": "Le logiciel se bloque pour personne@exemple.invalid."})
        assert set(r) == {"rapport"} and "se bloque" in r["rapport"] and "@" not in r["rapport"]
        # envoi : sans inscription rien ne part ; avec, exactement le texte montré, une seule fois
        t_ = SimpleNamespace(donnees=Path(d), rapport="Argoveil 1", noter=lambda x: None)
        partis, vrais = [], (T.commune.invitation, T.commune.origine_ok, T.commune.V_client)
        try:
            T.commune.invitation = lambda d: None
            assert envoyer_rapport(t_) == {"erreur": PAS_RELIE}
            T.commune.invitation, T.commune.origine_ok = lambda d: {"adresse": "https://x", "cle": "k"}, lambda d, a: True

            def refuse(code):
                def f(chemin, **d):
                    raise urllib.error.HTTPError("https://x", code, "x", {}, None)
                return f
            for code in (403, 429):
                T.commune.V_client = lambda a, c, code=code: SimpleNamespace(envoyer=refuse(code))
                assert "erreur" in envoyer_rapport(t_) and t_.rapport
            T.commune.V_client = lambda a, c: SimpleNamespace(envoyer=lambda chemin, **d: (partis.append((chemin, d)), {"recu": 7})[1])
            assert envoyer_rapport(t_) == {"envoye": 7} and partis == [("/rapport", {"texte": "Argoveil 1"})] and "erreur" in envoyer_rapport(t_) and len(partis) == 1
        finally:
            T.commune.invitation, T.commune.origine_ok, T.commune.V_client = vrais
        with ajout_document:
            assert "lecture est en cours" in outils({"action": "sauver"})["erreur"]
        assert "message" in outils({"action": "sauver"})
        choix = outils({"action": "liste"})["fichiers"][0]["choix"]
        assert "erreur" in outils({"action": "restaurer", "choix": choix})
        assert "erreur" in outils({"action": "restaurer", "choix": "../ailleurs.zip", "confirme": True})
        assert "message" in outils({"action": "restaurer", "choix": choix, "confirme": True})
        assert lire("/etat")["pause_main"]
        poster("/reprendre", {})
        for minutes, duree in ((120, 7200), (0, 0), ("120", 0), (-5, 0), (99999, 0), (True, 0)):
            fin = poster("/pause", {"minutes": minutes})["pause_jusqua"]
            assert abs(fin - (time.time() + duree if duree else 0)) < 60, (minutes, fin)
        poster("/reprendre", {})
        assert lire("/etat")["pause_jusqua"] == 0
        base = Path(d) / "base"
        avant = (base / "faits.jsonl").read_bytes() if (base / "faits.jsonl").exists() else None
        T.commune.C.ecrire_jsonl(base / "faits.jsonl", [{"id": "F1", "theme": "a", "sujet": "s", "texte": "t", "statut": "montre", "source": {}}, {"id": "F2", "theme": "a", "sujet": "s", "texte": "t", "statut": "faux", "source": {}}])
        T.commune.C.ecrire_jsonl(base / "idees.jsonl", [{"theme": "a", "idee": f"i{n}", "apport": "x", "date": "2026-01-01", "fait": f"F{n}"} for n in (1, 2, 3)])
        assert [(i["idee"], i["fait"]["id"]) for i in lire("/idees")["idees"]] == [("i1", "F1")]  # fait faux ou disparu : idée cachée
        for fait, avis, garde in (("F1", 1, {"F1": 1}), ("F9", 1, {"F1": 1}), ("F1", 5, {"F1": 1}), ("F1", True, {"F1": 1}), ("F1", 0, {}), ("F1", -1, {"F1": -1})):  # idée inconnue ou valeur fausse : rien
            poster("/idee_avis", {"fait": fait, "avis": avis})
            assert json.loads((base / "idees_avis.json").read_text("utf-8")) == garde, (fait, avis)
        assert lire("/idees")["idees"] == []  # « Pas utile » : plus montrée
        (base / "idees_avis.json").unlink()
        (base / "idees.jsonl").unlink()
        (base / "faits.jsonl").unlink() if avant is None else (base / "faits.jsonl").write_bytes(avant)
        test_banc(d)
        test_moteur(d)
        assert lire("/etat")["moteur"]["a_reparer"], "le faux moteur installé n'a pas ses programmes"

    with tempfile.TemporaryDirectory() as d:
        t = T.Travailleur(d)
        document = D.ajouter(t.donnees, "note.txt", "x", {"x": "but"}, b"Une phrase privee.")
        t.etape = "Lecture des documents"
        arrets = []

        def arreter(raison):
            assert t.verrou_tour.locked() and document.is_dir()
            D.garder(document, 1, [])
            arrets.append(raison)

        t.arreter = arreter
        assert "message" in supprimer_document(t, {"id": document.name, "confirme": True})
        assert len(arrets) == 1 and not document.exists() and not D.faits(t.donnees)
    print("test ok")


def test_moteur(d):
    """Installation du moteur avec une fausse carte et une fausse installation : refus clairs, réglages écrits, arrêt."""
    import types
    import urllib.request
    poster = lambda corps: json.loads(urllib.request.urlopen(urllib.request.Request(  # noqa: E731
        f"http://127.0.0.1:{PORT}/moteur", json.dumps(corps).encode(), {"Content-Type": "application/json"})).read())
    import machine

    d = Path(d)
    lettre = d.resolve().drive[:1]
    info, calcul, ids = False, None, r"PCI\VEN_1002&DEV_1234"

    def lancer(cmd, absent=None):
        if "Win32_VideoController" in cmd[-1]:
            return ids
        if cmd[1] == "--query-gpu=index,compute_cap":
            return f"0, {calcul}" if calcul else None
        return f"0, {info}, GPU-essai" if info else info

    def mesurer():
        gpu, etat_gpu = machine._gpu(lancer)
        return {"gpu": gpu, "etat_gpu": etat_gpu, "disques": [{"lettre": lettre, "libre_go": 900, "total_go": 999}]}

    MODS.update(telechargement=types.SimpleNamespace(telecharger=None, verifier_adresses=lambda lots: None),
                machine=types.SimpleNamespace(mesurer=mesurer, profil=lambda r, mesure=None: "complet", peut_verifier_cpu=lambda: True))
    for info, calcul, ids, texte in (
        (False, None, r"PCI\VEN_1002&DEV_1234", "Ta carte graphique ne convient pas"),
        (False, None, r"PCI\VEN_10DE&DEV_1234", "son pilote manque"),
        ("NVIDIA, 8192, 528.24", "7.5", None, "pilote NVIDIA est trop ancien"),
        ("NVIDIA, 4096, 570.12", "7.5", None, "il en faut au moins 6"),
        ("NVIDIA, 8192, 570.12", "6.0", None, "carte NVIDIA est trop ancienne"),
    ):
        e = poster({"action": "installer", "disque": lettre})
        m = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/etat").read())["moteur"]
        assert m["bloque_gpu"] and texte in m["message_gpu"] and m["message_gpu"] == e["erreur"], e
        assert not (d / "moteur_video.txt").exists()
    info, calcul = None, None
    e = poster({"action": "installer", "disque": "?"})
    assert "disque" in e["erreur"] and not e["moteur"]["bloque_gpu"]
    assert e["moteur"]["message_gpu"] == "Je n'ai pas pu vérifier ta carte." and e["moteur"]["ia"]
    info, calcul = "NVIDIA, 8192, 570.12", "6.1"
    e = poster({"action": "installer", "disque": "?"})
    assert "disque" in e["erreur"] and not e["moteur"]["message_gpu"]
    assert "séparé" in poster({"action": "installer", "dossier": str(d / "dedans")})["erreur"] and not (d / "moteur_video.txt").exists()
    vrai, avant, moteur = V.installer, V.verifier_avant, d / "moteur" / "code"
    def faux(dossier, modeles, telecharger, dire, arret, verifier_adresses):
        dire("Téléchargement", 1, 2)
        while not (moteur / V.MARQUE).exists():
            if arret():
                raise V.Arret
            time.sleep(0.05)
        return {"yt2md": str(moteur), "modele_gguf": "m/x.gguf", "dossier_modeles": str(d), "disque": lettre, "modele": modeles["vue"]["id"]}
    V.installer, V.verifier_avant = faux, lambda *a: None
    def attendre():
        for _ in range(60):
            time.sleep(0.1)
            e = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/etat").read())
            if e["moteur"]["etat"] != "en_cours":
                return e
        raise AssertionError("installation sans fin")
    try:
        e = poster({"action": "installer", "disque": lettre})
        assert e["moteur"]["etat"] == "en_cours" and e["moteur"]["ia"] and "déjà en cours" in poster({"action": "installer"})["erreur"]
        poster({"action": "arreter"})
        assert attendre()["moteur"]["etat"] == "arrete"
        poster({"action": "installer", "dossier": f"{lettre}:/Outils/Moteur"})
        assert (d / "moteur_video.txt").read_text(encoding="utf-8") == f"{lettre}:\\Outils\\Moteur"
        V.copier_code(moteur)
        T.ecrire_json(moteur / V.MARQUE, {"signature": V.signature()})
        e = attendre()
        assert e["moteur"]["etat"] == "fini" and e["moteur"]["installe"] and e["moteur"]["a_jour"], e["moteur"]
        assert e["reglages"]["banc"]["fait"] and e["reglages"]["modele_gguf"] == "m/x.gguf" and (d / "moteur_video.txt").is_file()
    finally:
        V.installer, V.verifier_avant = vrai, avant
    # petit PC (potato) : pas de blocage sur la carte, la version légère s'installe à la place
    vrai_profil, vrai_potato, appels = MODS["machine"].profil, V.installer_potato, []
    from unittest.mock import patch as remplace
    import machine as M_  # la vraie règle, la même que le moteur
    assert M_.VRAM_MIN_GO == V.VRAM_MIN
    p1000 = {"gpu": [{"nom": "Quadro P1000", "vram_go": 4.0, "pilote": "580.1", "calcul": "6.1"}], "etat_gpu": "ok"}
    assert V.controle_gpu(p1000)[2] and M_.profil({}, p1000) == "potato"
    faux = types.SimpleNamespace(r={"profil": "complet", "yt2md": ""}, reglages=lambda: faux.r, regler=lambda **x: faux.r.update(x), noter=lambda x: None)
    with remplace.dict(S, machine=p1000), remplace.object(MODS["machine"], "profil", M_.profil):
        corriger_profil(faux)
        assert faux.r["profil"] == "potato"
    panne = {"gpu": [], "etat_gpu": "sans_pilote"}  # NVIDIA en erreur à côté d'une AMD : la version complète proposée par erreur devient légère
    faux.r.update(profil="complet", yt2md="")
    with remplace.dict(S, machine=panne), remplace.object(MODS["machine"], "profil", M_.profil):
        corriger_profil(faux)
        assert faux.r["profil"] == "potato"
        seul = etat_moteur({"profil": "potato", "analyse": "astra_seul", "yt2md": "", "modele_gguf": ""})
        assert seul["facultatif"] and not seul["bloque_gpu"] and seul["message_gpu"] == CHATGPT_SUFFIT
        deux = etat_moteur({"profil": "potato", "analyse": "astra", "yt2md": "", "modele_gguf": ""})
        assert deux["facultatif"] and deux["message_gpu"] == CHATGPT_RELAIS and {CHATGPT_RELAIS, CHATGPT_SUFFIT} <= set(TRADUCTIONS)
        assert not etat_moteur({"profil": "potato", "analyse": "qwen", "yt2md": "", "modele_gguf": ""})["facultatif"]
        faux.r.update(profil="complet", yt2md="D:/moteur a la main")
        corriger_profil(faux)
        assert faux.r["profil"] == "complet"  # moteur branché par la personne : on n'y touche pas
    yt2md_avant = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/etat").read())["reglages"]["yt2md"]
    MODS["machine"].profil = lambda r, mesure=None: "potato"
    leger = d / "leger" / "code"
    def faux_potato(dossier, telecharger, dire, arret, verifier=False):
        appels.append(dossier)
        (leger / "models" / "native-vision" / "bin").mkdir(parents=True, exist_ok=True)
        (leger / "models" / "native-vision" / "bin" / "llama-server.exe").write_bytes(b"x")
        T.ecrire_json(leger / V.MARQUE, {"signature": V.signature("potato"), "profil": "potato", "modeles": {}})
        return {"yt2md": str(leger), "profil": "potato"}
    V.installer_potato = faux_potato
    info, calcul = None, None
    try:
        e = poster({"action": "installer", "disque": lettre})
        assert not e.get("erreur") and not e["moteur"]["bloque_gpu"] and "légère" in e["moteur"]["message_gpu"] and e["moteur"]["potato"], e
        e = attendre()
        assert e["moteur"]["etat"] == "fini" and appels and "légère" in e["moteur"]["texte"], e["moteur"]
        assert e["moteur"]["installe"] and e["moteur"]["a_jour"] and not e["moteur"]["a_reparer"], e["moteur"]  # « prête », pas « il manque le moteur vidéo »
        V.copier_code(leger)  # fait à chaque démarrage : le moteur léger a alors lui aussi un « worker »
        MODS["machine"].profil = lambda r, mesure=None: "complet"
        for vrai_manque in (False, True):  # passé à la version complète : il faut proposer d'installer le moteur vidéo
            with remplace.dict(globals(), manque_moteur=lambda r, rafraichir=False: vrai_manque):
                e = etat_moteur({"profil": "complet", "analyse": "qwen", "yt2md": str(leger), "modele_gguf": ""})
            assert not e["installe"] and not e["a_reparer"] and not e["potato"], e
    finally:
        MODS["machine"].profil, V.installer_potato = vrai_profil, vrai_potato
        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}/reglages", json.dumps({"yt2md": yt2md_avant}).encode(),
                                                      {"Content-Type": "application/json"})).read()  # les tests suivants comptent sur le moteur complet simulé
    # vraie installation légère (téléchargement simulé) : la recherche (sens + classement) est complète, et l'IA de vérification est là
    import tempfile
    import zipfile
    with tempfile.TemporaryDirectory(dir=d) as tmp:
        def faux_tel(entree, ou, avance):
            for f in entree["fichiers"]:
                cible = Path(ou) / ("programmes" if entree["id"] == "programmes" else entree["id"]) / f["nom"]
                cible.parent.mkdir(parents=True, exist_ok=True)
                if f["nom"].endswith(".zip"):
                    with zipfile.ZipFile(cible, "w") as z:
                        z.writestr("llama-server.exe", "x")
                else:
                    cible.touch()
        reel = V.verifier_avant, V._verifier_avant
        V.verifier_avant = V._verifier_avant = lambda *a, **k: None
        try:
            for avec in (False, True):
                rep = V.installer_potato(Path(tmp) / f"l{avec}", faux_tel, verifier=avec)
                assert manque_sens({"yt2md": rep["yt2md"]}) == [] and not V.fichiers_manquants(rep["yt2md"])
                assert any(e["role"] == "verif_cpu" and (Path(rep["yt2md"]) / "models" / "native-vision" / "models" / e["id"] / e["fichiers"][0]["nom"]).is_file() for e in catalogue()) == avec
        finally:
            V.verifier_avant, V._verifier_avant = reel
    # version légère : l'IA de vérification se télécharge quand la personne choisit la base commune, même après l'installation
    import types
    with tempfile.TemporaryDirectory(dir=d) as tmp:
        class FauxT:
            def __init__(self, r):
                self.r, self.notes, self.ouverte = r, [], threading.Event()

            def attendre_fenetre(self):
                self.ouverte.wait(10)

            def reglages(self):
                return self.r

            def noter(self, x):
                self.notes.append(x)

        def faux_tel(e, ou, verifier, avance):
            (Path(ou) / e["id"]).mkdir(parents=True, exist_ok=True)
            (Path(ou) / e["id"] / e["fichiers"][0]["nom"]).touch()
        gardes = {k: MODS.get(k) for k in ("telechargement", "machine")}
        MODS.update(telechargement=types.SimpleNamespace(verifier_adresses=list, telecharger=faux_tel), machine=types.SimpleNamespace(peut_verifier_cpu=lambda: True))
        try:
            r = {"profil": "potato", "commune_choix": "chez_moi", "yt2md": tmp}
            assert not telecharger_verif_cpu(FauxT(r)) and manque_sens(r, ("verif_cpu",))
            assert not telecharger_verif_cpu(FauxT({**r, "commune_choix": "commune", "analyse": "astra_seul"}))  # ChatGPT vérifie : rien à télécharger
            t = FauxT({**r, "commune_choix": "commune"})
            assert telecharger_verif_cpu(t)
            time.sleep(0.3)
            assert manque_sens(t.r, ("verif_cpu",)) and not t.notes  # aucune page ouverte : le téléchargement de travail attend
            t.ouverte.set()
            for _ in range(50):
                if not S.get("verif_cpu"):
                    break
                time.sleep(0.1)
            assert not manque_sens(t.r, ("verif_cpu",)) and t.notes == ["IA de vérification au processeur téléchargée"], t.notes
        finally:
            for k, v in gardes.items():
                MODS.pop(k) if v is None else MODS.update({k: v})
    # invitation collée : seule l'adresse complète de la base commune officielle est acceptée (ni autre site, ni adresse locale sans réglage explicite)
    with tempfile.TemporaryDirectory() as dossier:
        class FauxD:
            donnees, reveil = Path(dossier), threading.Event()

            def noter(self, x):
                pass
        officielle, T.commune.adresse_publique = T.commune.adresse_publique, lambda: "https://base.exemple.org/chef"
        invitation = lambda adresse: {"texte": json.dumps({"adresse": adresse, "cle": "A" * 24})}  # noqa: E731
        try:
            for adresse in ("https://pirate.example/chef", "https://base.exemple.org/autre", "http://127.0.0.1:8772", "https://base.exemple.org:8443/chef"):
                assert "officielle" in action_commune(FauxD(), "/commune/invitation", invitation(adresse)), adresse
                assert not (Path(dossier) / "chef.json").exists()
            for corps in (invitation("https://base.exemple.org/chef"), {"retirer": True}):  # les apports comptés pour l'ancienne clé ne restent pas
                T.commune.noter_etat(Path(dossier), apports={"valides": 1, "attente": 0, "refuses": 0})
                assert action_commune(FauxD(), "/commune/invitation", corps) == "" and T.commune.lire_etat(Path(dossier))["apports"] is None
                assert (Path(dossier) / "chef.json").is_file() is ("texte" in corps)
        finally:
            T.commune.adresse_publique = officielle
    print("test moteur ok")


def test_banc(d):
    """Banc d'essai avec de faux modules machine et banc : jamais le vrai banc ni Qwen."""
    import types
    import urllib.request
    global appel_ia
    d = Path(d)
    res = {"date": "2026-01-01", "machine": {}, "methodes": {"encodage": {"choix": "nvenc"}},
           "modeles": [{"id": "a", "vitesse_faits_min": 30, "vitesse_images_min": 12, "precision": 0.9, "citations_exactes": 0.8, "refuse": False, "raison": ""},
                       {"id": "b", "vitesse_faits_min": 90, "vitesse_images_min": 40, "precision": 0.4, "citations_exactes": 0.1, "refuse": True, "raison": "précision 0,4 sous 0,7"}],
           "choix": {}}
    def lancer(dm, de, avance=lambda *a: None, essayer_modele=None, recommencer=False, mesure=None):
        assert recommencer and mesure["ram_go"] == 16 and os.environ["CYCLE_YT2MD"] == ""
        avance("Essai du modèle a", 1, 2)
        time.sleep(0.4)
        avance("Fin", 2, 2)
        return json.loads(json.dumps(res))
    for _ in range(600):  # la vraie mesure du démarrage ne doit pas finir après la fausse
        if S["machine"] is not None:
            break
        time.sleep(0.1)
    MODS["machine"] = types.SimpleNamespace(
        mesurer=lambda: {"gpu": [], "cpu": {}, "ram_go": 16, "disques": [{"lettre": "C", "libre_go": 3.0, "total_go": 100.0}, {"lettre": "D", "libre_go": 200.0, "total_go": 500.0}]},
        vitesse_disque=lambda l: 321.4, profil=lambda r, mesure=None: "complet", peut_verifier_cpu=lambda: True)
    MODS["banc"] = types.SimpleNamespace(lancer=lancer, pour_ia=lambda r: "resume", choisir=lambda r: {"modele": "a", "encodage": "nvenc", "taille_groupe": "5", "par": "regles", "pourquoi": "règles"})

    def poster(chemin, corps=None, origine=None):
        h = {"Content-Type": "application/json"}
        return json.loads(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}{chemin}", json.dumps(corps or {}).encode(), h)).read())

    e = poster("/mesurer")
    c, dd = e["banc"]["disques"]
    assert not c["ok"] and "Pas assez de place" in c["raison"] and dd["ok"], e["banc"]["disques"]
    assert "Pas assez" in poster("/disque", {"lettre": "C"})["erreur"]
    assert poster("/disque", {"lettre": "D"})["reglages"]["disque"] == "D"
    poster("/vitesse", {"lettre": "D"})
    time.sleep(0.5)
    assert json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/etat").read())["banc"]["disques"][1]["vitesse_mo_s"] == 321
    assert "inconnu" in poster("/vitesse", {"lettre": "Z"})["erreur"].lower()
    # clé : jamais en clair dans reglages.json, /etat, le journal ni aucun fichier
    secret = "sk-SECRET123456"
    assert "https" in poster("/ia", {"mode": "cle", "url": "http://exemple.com", "modele": "m", "cle": secret})["erreur"]
    e = poster("/ia", {"mode": "cle", "url": "https://api.exemple.com/v1", "modele": "m", "cle": secret})
    assert e["ia"]["cle_enregistree"] and e["reglages"]["ia_reliee"] == "cle" and "erreur" not in e
    assert cle_lire(d) == secret
    appels = []
    def faux_appel(base, cle, modele, texte):
        appels.append((base, cle, modele, texte))
        return 'Voici : {"modele": "a", "pourquoi": "le plus précis"}'
    appel_ia = faux_appel
    e = poster("/banc/lancer")
    assert e["banc"]["etat"] == "en_cours"
    time.sleep(0.2)
    e = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/etat").read())
    assert e["etat"] == "banc d'essai en cours" or e["banc"]["etat"] == "en_cours"
    assert "déjà en cours" in poster("/banc/lancer")["erreur"]
    for _ in range(30):
        time.sleep(0.2)
        e = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/etat").read())
        if e["banc"]["etat"] != "en_cours":
            break
    b = e["banc"]
    assert b["etat"] == "fini" and [m["id"] for m in b["resultats"]["modeles"]] == ["a", "b"], b
    assert b["resultats"]["choix"]["par"] == "ia" and appels[0][1] == secret and appels[0][3] == "resume"
    assert e["reglages"]["banc"]["fait"] and (d / "banc" / "resultats.json").exists()
    assert "refusé" in poster("/banc/changer", {"modele": "b"})["erreur"]
    assert poster("/banc/changer", {"modele": "a"})["banc"]["resultats"]["choix"]["par"] == "moi"
    # la clé n'existe nulle part en clair
    for f in d.rglob("*"):
        if f.is_file():
            assert secret.encode() not in f.read_bytes(), f
    assert secret not in json.dumps(e)
    assert not poster("/ia", {"mode": "cle", "effacer": True, "url": "https://x.exemple.com"})["ia"]["cle_enregistree"]
    # banc pas installé : message clair, rien ne casse
    del MODS["banc"]
    assert "pas encore installé" in poster("/banc/lancer")["erreur"]
    print("test banc ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        test()
    else:
        # --discret : ancien lancement caché au démarrage de Windows (avant la 0.9.0), sans fenêtre ni icône : refusé
        if "--discret" in sys.argv[1:]:
            raise SystemExit
        reduit = "--reduit" in sys.argv[1:]
        if reduit:
            sys.argv.remove("--reduit")  # le reste du programme ne lit que le dossier des données
        args = sys.argv[1:]
        if not deja_lance():
            demarrer(Path(args[0]) if args else ICI.parent / "donnees", reduit=reduit)
        elif not reduit:
            ouvrir()
