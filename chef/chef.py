"""Chef d'orchestre de la base commune : donne une petite tâche à chaque volontaire, contrôle la réponse, fait valider le fait par d'autres.
Pas d'IA ici, seulement SQLite et la bibliothèque standard.

  python chef.py <dossier> importer <faits.json|faits.jsonl> [volontaire]   ajoute des faits à vérifier (doublons sautés) ; avec le nom du volontaire à qui ils appartiennent, il ne les recevra jamais
  python chef.py <dossier> inviter <nom> [adresse du chef]     crée la clé d'un volontaire dans invitations\\<nom>.json
  python chef.py <dossier> retirer <nom>                       la clé du volontaire ne marche plus
  python chef.py <dossier> remettre <nom>                      rend l'accès à une clé retirée (la clé n'est jamais effacée, le rôle ne change pas)
  python chef.py <dossier> servir [ip] [port]                  écoute (127.0.0.1:8772 par défaut)
  python chef.py <dossier> etat                                avancement
  python chef.py <dossier> pieges <faux.json|faux.jsonl>       ajoute des faits FAUX exprès, pour repérer qui confirme n'importe quoi
  python chef.py <dossier> a_trancher                          faits que l'équipe doit trancher, avec les avis
  python chef.py <dossier> trancher <numéro> valide|refuse     décision de l'équipe
  python chef.py <dossier> retirer_faits <numéros.json> [annuler]   retire de la base commune ces faits publiés (liste de numéros) ; rien n'est effacé, « annuler » les remet
  python chef.py <dossier> exporter                            écrit validee.jsonl et a_valider.jsonl dans <dossier>
  python chef.py <dossier> site <fichier.jsonl>                faits pour le site : validés, puis en attente (sans preuve)
  python chef.py <dossier> preuves <faits.jsonl> <volontaire>   ses preuves pour ses faits déjà là : relues, elles comptent comme 1er avis
  python chef.py <dossier> votes <votes.jsonl> [accuse.json]  note les avis donnés à la main sur le site (une indication pour l'équipe, jamais un avis du chef) ; écrit l'accusé de réception du lot
  python chef.py <dossier> ranger <faits.jsonl>               donne leur catégorie aux faits qui n'en ont pas
  python chef.py DOSSIER chaine ajouter LIEN SUJET BUT oui|non  suit une chaîne YouTube (oui : ses dernières vidéos aussi) ; « chaine retirer CLÉ » ne la suit plus
  python chef.py DOSSIER videos [FICHIER]  liste de vidéos commune : ajoute les lignes « lien YouTube | sujet | but », puis dit où elle en est
  python chef.py <dossier> mesures | pannes | a_regarder [vu]  durées de travail, pannes, et ce qu'il faudrait corriger (vu : noté comme traité)
  python chef.py <dossier> relancer                            remet en file les tâches que personne n'a pu faire (anciennes « abandon » comprises)
  python chef.py <dossier> generation [nouvelle]               identifiant du curseur de publication ; « nouvelle » le change (à faire après toute restauration de sauvegarde)
  python chef.py <dossier> limite <nom> <n>                    accorde n envois par jour à ce volontaire (300 sinon)
  python chef.py <dossier> role <nom> verifier|membre|tout     rôle de la clé, gardé dans la base : « verifier » ne sert qu'à vérifier ; « membre » et « tout » : vérifier + proposer
  python chef.py <dossier> confiance <m-…> oui|non            une clé inscrite toute seule devient une clé de confiance (un PC du propriétaire) ; « non » la remet comme avant
  python chef.py <dossier> equipe <nom> oui|non               machine de la maison : partage ses faits pas prouvés avec les autres machines de l'équipe, et avec elles seulement (/prives) ; elle envoie aussi ses faits prouvés sans les limites des clés inscrites (reste : 300 par jour)
  python chef.py <dossier> proprietaire <nom> oui|non         la preuve de cette personne, relue par le chef, compte pour ses propres faits : seule si la source est officielle, sinon pour une voix
  python chef.py <dossier> rejuger                            juge de nouveau, avec les avis déjà là, les faits en attente ; publie ceux qui passent
  python chef.py <dossier> regler inscription oui|non          ouvre ou coupe l'inscription automatique (/inscrire)
  python chef.py <dossier> recontrole [oui|non]                relit les preuves des vieux faits validés (éteint par défaut) ; sans mot : état, nombre à revoir, faits à recontrôler
  python chef.py test                                          contrôle rapide, sans réseau ni IA

Vie d'une tâche : a_faire -> en_cours -> recu -> un avis de plus, puis a_faire (il en faut d'autres) ou une fin :
valide, sans_preuve, equipe (l'équipe tranche : valide ou refuse ; c'est aussi là qu'une tâche que personne n'a pu faire après ESSAIS_MAX distributions arrive : jamais d'abandon automatique).
Chaque avis vient d'une personne différente, qui refait la recherche sans savoir que d'autres ont déjà répondu.
Les réponses des volontaires sont des données non fiables : taille limitée, page relue ici, statut recalculé ici."""
import bisect
import functools
import hashlib
import hmac
import http.client
import ipaddress
import json
import os
import random
import re
import secrets
import shutil
import socket
import sqlite3
import ssl
import stat
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cycle"))
sys.path.append(str(Path(__file__).resolve().parent))
import categories as A  # noqa: E402
import mesures  # noqa: E402
import connaissances as C  # noqa: E402
import index_docs  # noqa: E402
import qwen_doc  # noqa: E402
import qwen_verif  # noqa: E402

PORT = 8772
DUREE_PRET_S = 30 * 60   # sans réponse après ce délai, la tâche repart à un autre
SOURCE_VUE_S = 600       # un accord de /source_publique vaut 10 minutes pour /reponse (même clé, même adresse, même empreinte)
ESSAIS_MAX = 6           # distributions d'une même tâche avant de la donner à l'équipe (rien n'est effacé)
AVIS_MAX = 5             # avis sur un même fait avant de le donner à l'équipe
SANS_PREUVE = 2          # personnes qui ne trouvent rien, sans aucun avis pour : on arrête là
PART_PIEGES = 0.1        # une tâche sur dix est un piège, s'il y en a
CONTROLES_MAX = 3        # relectures d'une page que le chef n'arrive pas à ouvrir
ATTENTE_CONTROLE_S = 600
CORPS_MAX, PAGE_MAX, PAGE_DUREE_S = 64_000, 3_000_000, 20  # durée TOTALE d'une page : DNS, connexion, redirections, en-têtes, corps
LECTEURS_MAX = 8         # lectures de page en même temps pour les clés de confiance (une lecture bloquée dans le DNS garde sa place jusqu'à sa fin)
LECTEURS_MEMBRES = 4     # places à part pour les membres : une lecture de membre lente ou bloquée ne prend jamais une place de la confiance
PAGE_DUREE_MEMBRES_S = 10  # durée totale (DNS compris) d'une page de membre : plus courte que celle de la confiance
PREUVES_MAX = 4
PREUVES_ATTENTE_MEMBRE = 20   # preuves jointes à des faits proposés et pas encore relues, par clé
PREUVES_ATTENTE_CONFIANCE = 500  # idem pour une clé de confiance : à 20, la base du propriétaire n'entrait que par vingtaines, un passage toutes les 30 min
PREUVES_ATTENTE_GROUPE = 40   # idem pour tout un groupe réseau (clés inscrites d'une même personne)
CONNEXIONS_MAX = 64      # fils en même temps ; au-delà, 503 tout de suite
CONNEXIONS_CADDY = 48    # ce que Caddy en prend au plus (max_conns_per_host, installateur) : les 16 autres restent pour le vérificateur, qui se connecte sans Caddy
DUREE_CONNEXION_S = 20   # durée totale d'une connexion : une demande ne demande que quelques millisecondes (la pause entre deux octets est de 8 s au plus)
PROPOSITIONS_EN_ATTENTE_MAX = 5000  # propositions de membres pas encore traitées, toutes clés ensemble ; au-delà « quota » pour les membres (les clés de confiance gardent leur place)
PROPOSITION_VIE_JOURS = 30          # une proposition de membre que personne n'a traitée passe à « expire » (gardée, pas supprimée)
DISQUE_LIBRE_MIN = 500 * 2**20      # sous ce disque libre, /proposer répond « quota » même aux clés de confiance : refus propre, la base ne remplit jamais le disque
DISQUE_LIBRE_MEMBRES_MIN = 2 * 2**30  # sous celui-ci, les membres sont refusés : les 1,5 Go d'écart restent aux clés de confiance
PROPOSITIONS_RESERVE = 1000         # places de plus (plafond dur 6 000) pour les petits groupes quand la file est pleine
PROPOSITIONS_PETIT_GROUPE = 5       # file pleine : un groupe réseau ABSENT de la file entre encore, avec ce nombre de places au plus, dans la réserve
PROPOSITION_VIE_SATUREE_JOURS = 7   # file au-dessus de 5 000 : une proposition de membre non publiée expire après 7 jours (au lieu de 60)
CHAMPS_ACCEPTES = ("id", "texte", "type", "source", "preuves")  # tout ce que le PC envoie pour un fait (liste de cycle/commune.py CHAMPS_ENVOYES) ; source = {"url"}, preuves = [{"url", "citation"}]. Le reste est du contexte local : refusé
CHAMPS_MAX = {"texte": 4000, "type": 40}  # tailles des champs d'un fait proposé, contrôlées AVANT le verrou et AVANT le filtre privé
PROPOSES_NEUVE_PAR_JOUR = 100       # envois par jour d'une clé inscrite depuis moins de AGE_NEUVE_S (période d'essai de 7 jours, comme pour les vérifications)
SOURCES_PAR_APPEL, SOURCE_NON_S, SOURCE_BUDGET_S = 20, 120, 12  # /source_publique : adresses par appel, mémoire d'un refus sûr (jamais d'accord gardé), temps total de lecture par appel
LECTEURS_SOURCE = 4     # places de lecture à part pour /source_publique (ni celles de la confiance, ni celles des relectures de membres)
LECTEURS_SOURCE_CONFIANCE = 2  # places de lecture de /source_publique réservées aux clés de confiance (invitations) : les membres ne les prennent jamais
SOURCES_APPELS = {True: 3, False: 2}  # appels /source_publique en même temps pour tout le serveur, membres (True) et confiance (False) à part ; plein = 429 tout de suite, sans attente
SOURCES_PAR_JOUR = 300  # pages vérifiées par jour et par clé membre
INSCRIPTIONS_PAR_GROUPE = 20  # inscriptions par jour pour un même groupe réseau (/24 en IPv4, /48 en IPv6)
YTDLP_MAX = 2           # yt-dlp en même temps (processus lourds) : au-delà on attend, puis « à retenter »
TEXTE_PASSAGE_MAX = 300_000  # signes de la page lus pour y chercher le passage d'une empreinte
PUBLICATION_DELAI_S = 10            # un appel au catalogue d'un site (Modrinth, Hangar) pour savoir si la fiche est publiée
VIDEO_DELAI_S = 20                  # yt-dlp : délai court par vidéo
PROPOSITIONS_GROUPE_MAX = 250       # places non publiées qu'un même groupe réseau peut occuper (sur les 5 000) ; au-delà « quota » pour ce groupe seulement
PROPOSITION_VIE_MAX_JOURS = 60      # échéance maximale : toute proposition de membre non publiée expire au plus tard ce jour-là, quels que soient les avis (même de confiance)
PURGE_JOURS = 60                    # une proposition expirée depuis plus de 60 jours est vidée (ligne minimale gardée : historique et doublon)
# propositions de membres encore là : tout ce qui n'est ni publié (valide), ni refusé par l'équipe, ni déjà expiré
ATTENTE_MEMBRE = "('a_relire_source','a_faire','en_cours','recu','equipe','sans_preuve','abandon')"
HORS_EQUIPE = "NOT EXISTS (SELECT 1 FROM meta m WHERE m.cle='equipe:' || i.nom)"  # les machines du propriétaire ne prennent jamais la place des membres
FILE_MEMBRES = ("SELECT COUNT(*) FROM taches t JOIN proposes p ON p.tache=t.id JOIN inscrits i ON i.nom=p.auteur "
                f"WHERE t.etat IN {ATTENTE_MEMBRE} AND {HORS_EQUIPE}")  # une seule requête pour le blocage de /proposer et pour l'expiration rapide
CORPS_LECTURE_S = 2         # échéance GLOBALE de lecture du corps d'une requête (pas un délai entre deux octets) : un client qui goutte-à-goutte est lâché
RECUS_ATTENTE_MAX = 3    # réponses de membres en attente de relecture : au plus 3 par clé et 3 par groupe réseau ; au-delà, la tâche est rendue
PAUSE_OCTETS_S = 8       # pause entre deux octets reçus : au-delà, la connexion est coupée (en-têtes au compte-gouttes)
ECHECS_PAR_MINUTE = 20   # clés fausses par adresse
ADRESSE_PAR_MINUTE = 600      # demandes par adresse (IPv6 : /64), toutes routes
CLE_PAR_MINUTE = 240          # demandes par clé, toutes routes
VALIDEE_CLE_PAR_MINUTE = 20   # lectures de /validee par clé
VALIDEE_PAR_MINUTE = 300      # lectures de /validee, clés inscrites (m-…) ensemble
TOUTES_PAR_MINUTE = 3000      # demandes des clés inscrites (m-…) ensemble
VALIDEE_CONFIANCE_PAR_MINUTE = 100   # réserve des clés de confiance (invitations, vérificateur) : les clés inscrites ne l'entament jamais
TOUTES_CONFIANCE_PAR_MINUTE = 1000
LECTURES_SIMULTANEES = 6      # /validee en même temps, clés inscrites (une seule par clé)
LECTURES_CONFIANCE = 2        # idem, réserve des clés de confiance
EN_TETE_PROXY = "X-Argoveil-Proxy"  # posé par Caddy (secret) : sans lui, X-Forwarded-For n'est jamais cru
VIDEO_PRET_S = 2 * 86400       # une vidéo commune prêtée et pas rendue repart à un autre (le PC peut être éteint un jour)
VIDEOS_PAR_JOUR = 5           # vidéos communes par jour et par clé
VIDEOS_PAR_JOUR_CONFIANCE = 20  # clé de confiance (un PC du propriétaire)
VIDEOS_PAR_JOUR_EQUIPE = 60   # machine du propriétaire (commande « equipe ») qui n'a plus aucun fait commun à vérifier
VIDEOS_RESERVE = 5            # moins de vidéos à faire que ça pour un sujet : un PC de confiance cherche ce qui lui manque
VIDEOS_AUTO_PAR_JOUR = 20     # vidéos trouvées toutes seules, par jour, toutes clés confondues
FAITS_ATTENTE_VIDEOS = 1500   # au-delà, la vérification d'abord : plus de recherche de vidéos
MANQUES_PAUSE_S = 3600        # une demande « que manque-t-il ? » par heure au plus, à un seul PC
MANQUES_MAX = 6               # notions par réponse
VIDEO_DUREE = (60, 1200)      # secondes : ni extrait, ni vidéo interminable
CHAINES_MAX = 50             # chaînes YouTube suivies par le serveur
CHAINE_PAUSE_S = 6 * 3600    # une chaîne est relue toutes les 6 heures ; une heure après une page illisible
CHAINE_VIDEOS = 30           # vidéos lues par onglet à chaque passage
VIDEO_TIKTOK = re.compile(r"@[\w.]{2,40}/video/\d{15,20}", re.A)  # numéro d'une vidéo TikTok dans la liste : la fin de son adresse (YouTube : ses 11 signes)
CHAINE_DUREE_MAX = 3600      # secondes : une vidéo plus longue bloquerait le PC d'un volontaire
VIDEO_ECHECS_MAX = 3          # échecs de groupes réseau différents : la vidéo est écartée (gardée, plus donnée)
GROUPES_ABANDON = 3           # groupes réseau différents qui doivent avoir rendu une tâche pour qu'elle passe à l'équipe
CHAMPS_PUBLICS = ("n", "pub", "id", "theme", "sujet", "texte", "type", "statut", "preuve", "note", "source", "date", "verifie_le", "version", "projet", "categorie")
SCHEMA = """
CREATE TABLE IF NOT EXISTS volontaires(nom TEXT PRIMARY KEY, empreinte TEXT UNIQUE NOT NULL, actif INTEGER NOT NULL DEFAULT 1, vu REAL, role TEXT);
CREATE TABLE IF NOT EXISTS taches(id INTEGER PRIMARY KEY, cle TEXT UNIQUE NOT NULL, fait TEXT NOT NULL, source TEXT NOT NULL,
  etat TEXT NOT NULL DEFAULT 'a_faire', volontaire TEXT, jeton TEXT, echeance REAL, essais INTEGER NOT NULL DEFAULT 0,
  reponse TEXT, controles INTEGER NOT NULL DEFAULT 0, controle_apres REAL NOT NULL DEFAULT 0, resultat TEXT,
  pub INTEGER,
  besoin TEXT NOT NULL DEFAULT 'texte');
CREATE INDEX IF NOT EXISTS taches_etat ON taches(etat);
CREATE TABLE IF NOT EXISTS refus(tache INTEGER, volontaire TEXT, raison TEXT, quand REAL);
CREATE TABLE IF NOT EXISTS avis(tache INTEGER, volontaire TEXT, sens TEXT NOT NULL, confs TEXT NOT NULL, note TEXT, quand REAL,
  PRIMARY KEY(tache, volontaire));
CREATE TABLE IF NOT EXISTS avis_modele(tache INTEGER, volontaire TEXT, petit INTEGER NOT NULL, PRIMARY KEY(tache, volontaire));  -- 1 = avis du petit modèle (il prépare, il ne décide jamais) ; pas de ligne = avis d'avant la 0.9.32, jugé d'après le profil de la clé
CREATE TABLE IF NOT EXISTS phrases_entieres(tache INTEGER NOT NULL, preuve TEXT NOT NULL, PRIMARY KEY(tache, preuve));  -- preuve dont la citation est une phrase entière de sa page, vue par ce serveur
CREATE TABLE IF NOT EXISTS relectures(tache INTEGER PRIMARY KEY, volontaire TEXT NOT NULL, preuve TEXT NOT NULL, tout INTEGER NOT NULL, quand REAL NOT NULL);  -- /relire : une seule relecture par fait, jamais un deuxième essai jusqu'à un « oui »
CREATE TABLE IF NOT EXISTS pieges(tache INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS proposes(tache INTEGER PRIMARY KEY, auteur TEXT NOT NULL, jour TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS inscrits(nom TEXT PRIMARY KEY, quand REAL NOT NULL, groupe TEXT);
CREATE TABLE IF NOT EXISTS inscriptions(jour TEXT NOT NULL, adresse TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS prises(tache INTEGER, volontaire TEXT, groupe TEXT, rendu INTEGER NOT NULL DEFAULT 0, pas_avant REAL, PRIMARY KEY(tache, volontaire));
CREATE TABLE IF NOT EXISTS rendus(volontaire TEXT NOT NULL, quand REAL NOT NULL);
CREATE TABLE IF NOT EXISTS votes_site(nom TEXT NOT NULL, tache INTEGER NOT NULL, sens TEXT NOT NULL, quand REAL NOT NULL, PRIMARY KEY(nom, tache));
CREATE TABLE IF NOT EXISTS videos(id TEXT PRIMARY KEY, theme TEXT NOT NULL, but TEXT NOT NULL, etat TEXT NOT NULL DEFAULT 'a_faire',
  volontaire TEXT, jeton TEXT, echeance REAL, auto INTEGER NOT NULL DEFAULT 0, quand REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS chaines(cle TEXT PRIMARY KEY, url TEXT NOT NULL, theme TEXT NOT NULL, but TEXT NOT NULL, anciennes INTEGER NOT NULL, lu REAL NOT NULL DEFAULT 0, panne REAL NOT NULL DEFAULT 0, introuvable INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS chaines_vues(video TEXT PRIMARY KEY, chaine TEXT NOT NULL, titre TEXT NOT NULL, prise INTEGER NOT NULL);  -- prise = 0 : ancienne, trop longue ou déjà connue, pas mise dans la liste
CREATE TABLE IF NOT EXISTS videos_manques(theme TEXT, notion TEXT, etat TEXT NOT NULL DEFAULT 'a_chercher', essais INTEGER NOT NULL DEFAULT 0, apres REAL NOT NULL DEFAULT 0, PRIMARY KEY(theme, notion));
CREATE TABLE IF NOT EXISTS videos_prises(video TEXT, volontaire TEXT, groupe TEXT, quand REAL, echec INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(video, volontaire));
CREATE TABLE IF NOT EXISTS meta(cle TEXT PRIMARY KEY, valeur TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS pannes(jour TEXT, nom TEXT, code TEXT, n INTEGER NOT NULL, PRIMARY KEY(jour, nom, code));  -- pour trouver et corriger la cause
CREATE TABLE IF NOT EXISTS mesures(jour TEXT, nom TEXT, cle TEXT, n INTEGER NOT NULL, s REAL NOT NULL, echecs INTEGER NOT NULL, PRIMARY KEY(jour, nom, cle));  -- temps passé, PC dont la case « mesures » est cochée
CREATE TABLE IF NOT EXISTS alertes(jour TEXT, nom TEXT, version TEXT, cle TEXT, n INTEGER NOT NULL, PRIMARY KEY(jour, nom, version, cle));  -- signatures d'erreurs (mesures.ALERTE), même case
CREATE TABLE IF NOT EXISTS pcs(nom TEXT PRIMARY KEY, pc TEXT NOT NULL, quand REAL NOT NULL);  -- genre de PC : marque et mémoire de la carte, mémoire vive, IA choisie
CREATE TABLE IF NOT EXISTS situations(nom TEXT PRIMARY KEY, code TEXT NOT NULL, version TEXT NOT NULL, quand REAL NOT NULL);
CREATE TABLE IF NOT EXISTS prives(auteur TEXT NOT NULL, id TEXT NOT NULL, fait TEXT NOT NULL, etat TEXT NOT NULL DEFAULT 'a_faire', volontaire TEXT, jeton TEXT, echeance REAL,
  essais INTEGER NOT NULL DEFAULT 0, reponse TEXT, quand REAL NOT NULL, PRIMARY KEY(auteur, id));  -- /prives : faits pas prouvés d'une machine de l'équipe, pour ses autres machines seulement ; jamais publiés, effacés dès que l'auteur a la réponse
CREATE TABLE IF NOT EXISTS rapports(id INTEGER PRIMARY KEY AUTOINCREMENT, nom TEXT NOT NULL, quand REAL NOT NULL, texte TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS traductions(tache INTEGER PRIMARY KEY, original TEXT NOT NULL, texte TEXT NOT NULL);  -- un fait commun en français, traduit une seule fois par une machine de l'équipe
CREATE TABLE IF NOT EXISTS rayons(tache INTEGER PRIMARY KEY, rayon TEXT NOT NULL);  -- sous-sujet d'un fait commun (cycle\\categories.py), rangé par une machine de l'équipe
CREATE TABLE IF NOT EXISTS recontroles(tache INTEGER PRIMARY KEY, apres REAL NOT NULL, motif TEXT NOT NULL DEFAULT '');  -- vieux fait validé : pas avant « apres » ; motif : à recontrôler (il reste servi)
"""
# Inscription automatique (/inscrire, sans clé) : un nom tiré au hasard, rôle « membre » (vérifier + proposer)
PREFIXE_MEMBRE = "m-"
INSCRIPTIONS_PAR_ADRESSE = 3     # par jour, par adresse (IPv4, ou /64 en IPv6)
INSCRIPTIONS_PAR_JOUR = 200      # pour tout le monde ; au-delà, seuls les grands réseaux encore peu vus ce jour-là entrent
INSCRIPTIONS_RESERVE = 3         # plafond de tous atteint : un grand réseau (/16 en IPv4, /32 en IPv6) entre encore tant qu'il a moins de 3 inscriptions ce jour-là
TACHES_PAR_JOUR_NEUVE = 200      # vérifications par jour d'une clé inscrite depuis moins de AGE_NEUVE_S (10 jusqu'au 18/12/2026 : trop peu pour un PC qui aide toute la journée)
RENDUS_PAR_JOUR = 30             # tâches rendues sans réponse par jour, pour toute clé inscrite
AGE_NEUVE_S = 7 * 86400
INACTIVITE_S = 30 * 86400
PREAVIS_S = 7 * 86400
REFUS_MAX, PIEGES_RATES_MAX = 3, 2  # au-delà, une clé inscrite est écartée (retirée) : ses avis ne comptent plus
ROUTES_VERIF = ("/etat", "/tache", "/rendre", "/reponse", "/validee", "/source_publique")  # /source_publique : le vérificateur passe par l'empreinte avant toute citation
TOUTES_ROUTES = (*ROUTES_VERIF, "/proposer", "/carte", "/rapport", "/video", "/video_finie", "/videos_manques", "/relire", "/prives", "/mesures", "/rayons", "/traductions")  # vidéos communes : jamais le vérificateur du serveur (pas de carte graphique)
# Pourquoi un PC n'aide pas, dit par lui à la fin de son passage (/etat) : liste fermée, jamais un texte libre
RAISONS = ("aide", "rien", "rendue", "pause", "heures", "carte", "quota", "quota_illisible", "codex_absent", "codex_deconnecte", "codex_erreur",
           "moteur_absent", "modele_absent", "memoire", "panne", "autre")
PANNES = ("web", "serveur", "limite", "page", "ia")  # ia : ChatGPT muet ou en erreur ; pourquoi une tâche est rendue : recherche web en panne sur ce PC, /source_publique sans réponse, ou qui refuse (plafond du jour, occupé), page de preuve illisible d'ici ; comptées par jour et par PC, sans texte ni adresse
PANNES_JOURS = 30
ALERTES_PAR_PC, REGARDER_MAX = 1000, 20  # signatures gardées par clé (30 jours) ; phrases dites au propriétaire
# /rapport : texte envoyé par une personne qui demande de l'aide (bouton d'Argoveil), lu seulement par le propriétaire
PRIVES_A_LA_FOIS = 16  # faits cherchés en même temps par une même machine du propriétaire (/prives et /tache, comptés à part)
PRIVES_MAX, PRIVES_PAR_ENVOI, PRIVES_ESSAIS, PRIVES_VIE_S = 10_000, 100, 3, 8 * 86400  # /prives : faits en route par machine, par envoi, essais avant de revenir à leur auteur, et durée de garde (l'auteur les reprend au bout de 7 jours)
PRIVES_CHAMPS = {  # mêmes limites que cycle/prives.py (contrôlé par son test)
    "id": 100, "texte": 2000, "sujet": 300, "theme": 100, "type": 40, "categorie": 60, "projet": 200, "version": 100}
RAPPORT_MAX, RAPPORTS_PAR_JOUR, RAPPORTS_GARDES, RAPPORTS_TOTAL, RAPPORT_VIE_JOURS = 20_000, 10, 5, 500, 30
# Le rôle est dans la base, avec la clé : une clé sans rôle connu n'ouvre aucune route (403). « tout » = invitation du propriétaire.
CHEMINS = {"verifier": ROUTES_VERIF, "membre": TOUTES_ROUTES, "tout": TOUTES_ROUTES}
REGLAGES_CHEF = {"inscription": True}  # aucune lecture sans clé depuis la 0.9.0 (décision du 18/12/2026), même pour les PC 0.8.x
# Tâches que ce volontaire peut encore faire : jamais un fait sur lequel il a déjà répondu
# ni un fait qu'il a lui-même proposé
PERMIS = ("id NOT IN (SELECT tache FROM refus WHERE volontaire=:nom) AND id NOT IN (SELECT tache FROM avis WHERE volontaire=:nom) "
          "AND id NOT IN (SELECT tache FROM proposes WHERE auteur=:nom) AND id {} (SELECT tache FROM pieges)")
# Un PC « potato » (sans carte graphique) ne reçoit que les tâches de texte
# et jamais avant un jour une tâche qu'il a rendue parce que sa page de preuve n'a pas pu être lue : il la referait en boucle pour rien
BESOIN = "(:profil='complet' OR besoin='texte') AND id NOT IN (SELECT tache FROM prises WHERE volontaire=:nom AND pas_avant>:t)"
# Une tâche est DONNABLE (compte dans « pour_toi » de /etat ET se donne par /tache : même fragment, une seule règle) : à faire, ou prêtée et expirée ; jamais à ce volontaire s'il l'a déjà
# traitée (PERMIS). Aucune limite d'essais ici : seuls les retours de clés de confiance l'envoient à l'équipe (voir donner).
# une clé de confiance (:conf) peut reprendre un prêt de membre, et aussi une réponse de membre encore en attente de relecture (hors proposition : celle-là porte la preuve de son auteur)
DONNABLE = ("(etat='a_faire' OR etat='en_cours' AND (echeance<:t OR :conf=1 AND volontaire IN (SELECT nom FROM inscrits)) OR :conf=1 AND etat='recu' AND volontaire IN (SELECT nom FROM inscrits) "
            "AND NOT EXISTS (SELECT 1 FROM proposes WHERE proposes.tache=taches.id AND proposes.auteur=taches.volontaire))")
PROPOSES_PAR_JOUR = 300  # par volontaire ; plus haut pour certains : limites.json, commande « limite NOM N »
PROPOSES_PAR_ENVOI = 100
RAYONS_PAR_ENVOI = 500  # /rayons, comme cycle\\commune.py
TRADUCTIONS_PAR_ENVOI = 100  # /traductions, idem
HORS_SITE = "('refuse','abandon','sans_preuve','expire','a_relire_source')"  # états des faits qui ne sortent ni sur le site ni sur la carte
RELECTURE_ATTENTE_S = 3600  # un PC qui a pris un lot sans rien rendre (IA en panne, trop lente) : /etat ne lui parle plus de relecture pendant ce temps, sinon il chargerait son IA chaque minute
RELECTURES_PAR_ENVOI = 20  # /relire : environ 2 s par fait sur une carte graphique
VALIDEE_PAR_ENVOI = 500
MEME_TEXTE_MIN = 40  # signes : dès cette longueur, la même phrase de la même page est le même fait, quel que soit son sujet
RECONTROLE_PAUSE_S = 30   # au plus une vieille preuve relue toutes les 30 s (environ 2 800 par jour) : les wikis ne sont pas martelés
QUART = 4                # file des preuves : une relecture sur QUART va à une clé inscrite même si des clés de confiance attendent
VOTES_MAX = 50_000          # lignes lues dans le fichier des avis du site
VOTANTS_NEUFS_MAX = 30      # nouveaux votants du site acceptés par lecture du fichier
VOTES_SITE_MAX = 200_000    # avis du site gardés en tout (indication pour l'équipe : jamais plus)
NOTE_VOTE_SITE = "Vérifié à la main sur le site."  # note des anciens avis « site-… » (avant l'audit du 18/12), repris dans votes_site
VOTES_OCTETS_MAX = 8_000_000
# Ce qu'un fait proposé ne doit jamais contenir : adresse e-mail, adresse de la maison, dossier personnel, clé
PRIVE = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+\.[\w.]+|\b(?:10|127|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?:\.\d{1,3})?\b|"
                   r"[A-Za-z]:[\\/]+Users[\\/]|\b(?:sk-|gh[pousr]_|AKIA|AIza)[\w-]{12,}", re.I)


# ---------- lecture d'une page donnée par un volontaire ----------
_local = threading.local()  # la lecture en cours dans CE fil (sockets à couper, échéance)
_LECTEURS = {False: threading.BoundedSemaphore(LECTEURS_MAX), True: threading.BoundedSemaphore(LECTEURS_MEMBRES), "source": threading.BoundedSemaphore(LECTEURS_SOURCE),
             "source_confiance": threading.BoundedSemaphore(LECTEURS_SOURCE_CONFIANCE)}  # par « membre ? »
_YTDLP = {False: threading.BoundedSemaphore(1), True: threading.BoundedSemaphore(YTDLP_MAX - 1)}  # par « membre ? » : une place réservée à la confiance, les membres ne la prennent jamais
_SOURCES_APPELS = {k: threading.BoundedSemaphore(v) for k, v in SOURCES_APPELS.items()}
CONNEXION_CHEMIN = re.compile(r"(?:^|/)(?:log-?in|sign-?in|sign_in|auth|authenticate|sso|connexion|identification)(?:/|$|\.|\?)", re.I)
CONNEXION_CHAMP = re.compile(r"<input\b[^>]{0,500}?\btype\s*=\s*[\"']?password\b", re.I)


class _Lecture:
    """Une lecture de page : son échéance totale (DNS compris) et ses sockets, pour pouvoir la couper depuis un autre fil."""
    def __init__(self, duree=None):
        self.duree = duree or PAGE_DUREE_S
        self.fin, self.socks, self.expire = time.time() + self.duree, [], False

    def couper(self):
        self.expire = True
        for x in list(self.socks):
            try:
                x.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def connexion_sure(adresse, timeout=20, source_address=None, **_):
    """Connexion seulement vers une adresse publique : sinon un volontaire ferait lire au chef une machine de la maison.
    Le contrôle porte sur l'adresse vraiment utilisée, à chaque redirection."""
    hote, port = adresse
    if port not in (80, 443):
        raise OSError("port refusé")
    lecture = getattr(_local, "lecture", None)
    for famille, genre, proto, _, cible in socket.getaddrinfo(hote, port, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(cible[0].split("%")[0])
        if not (getattr(ip, "ipv4_mapped", None) or ip).is_global or ip.is_multicast:
            raise OSError("adresse privée refusée")
        if lecture is not None:  # chaque connexion tient dans ce qui reste de l'échéance totale
            if lecture.expire or (reste := lecture.fin - time.time()) <= 0:
                raise OSError("page trop lente")
            timeout = min(timeout, reste)
        s = socket.socket(famille, genre, proto)
        s.settimeout(timeout)
        try:
            s.connect(cible)
            if lecture is not None:
                lecture.socks.append(s.dup())  # shutdown sur la copie coupe aussi la connexion TLS qui détache s
                if lecture.expire:
                    raise OSError("page trop lente")
            return s
        except OSError:
            s.close()
    raise OSError("site injoignable")


class _Http(http.client.HTTPConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = connexion_sure


class _Https(http.client.HTTPSConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = connexion_sure


class _OuvreHttp(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_Http, req)


class _OuvreHttps(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_Https, req, context=ssl.create_default_context())


class _Redir(urllib.request.HTTPRedirectHandler):
    max_redirections = 5  # une page de documentation déplacée passe déjà par 3 adresses

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # chaque destination repasse les mêmes contrôles que l'adresse donnée (site connu, fiche publiée) ; _lire refuse ensuite une page finale d'un autre site
        if not C.domaine_public_connu(newurl) or C.ancienne_version(newurl) or url_canonique(newurl) is None:  # ni ancienne version de wiki, ni commit ni fichier épinglé à un SHA
            raise urllib.error.HTTPError(req.full_url, code, "redirection hors des sites connus refusée", headers, fp)
        etat = publication(newurl)
        if etat == "refus":
            raise urllib.error.HTTPError(req.full_url, code, "redirection vers une fiche non publiée refusée", headers, fp)
        if etat != "public":
            raise OSError("publication inconnue")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Page(str):
    """Texte d'une page lue ; « html » garde la page d'origine, pour y trouver le titre de la partie citée sans la relire."""
    html = ""


def _lire(url, lecture):
    """Lecture d'une page, dans le fil de lire_page. Lève OSError ou ValueError si elle n'est pas lisible ici."""
    ouvreur = urllib.request.OpenerDirector()  # monté à la main : ni fichier local, ni ftp, ni proxy
    for h in (_OuvreHttp, _OuvreHttps, _Redir, urllib.request.HTTPDefaultErrorHandler,
              urllib.request.HTTPErrorProcessor):
        ouvreur.add_handler(h())
    brut = b""
    minuteur = threading.Timer(lecture.duree, lecture.couper)  # un serveur qui goutte-à-goutte ne garde pas le contrôle
    minuteur.daemon = True
    minuteur.start()
    try:
        with ouvreur.open(urllib.request.Request(url, headers=qwen_doc.UA), timeout=lecture.duree) as r:
            while len(brut) < PAGE_MAX and (bloc := r.read1(65536)):
                brut += bloc
                if time.time() > lecture.fin:
                    raise OSError("page trop lente")
            codage = r.headers.get_content_charset() or "utf-8"
            final = r.geturl()
    except http.client.HTTPException as e:
        raise OSError(f"réponse illisible : {type(e).__name__}") from e
    except urllib.error.HTTPError as e:
        if C.site(e.url) != C.site(url):  # refus d'un site traversé, pas de la page donnée : jamais définitif, le fait serait vidé
            raise OSError("détour par un autre site sans réponse") from e
        raise
    finally:
        minuteur.cancel()
        for x in lecture.socks:
            x.close()
    if lecture.expire:
        raise OSError("page trop lente")
    if brut[:1024].lstrip().startswith(b"%PDF-"):  # shortcut: PDF pas relus par le chef, à ajouter quand des preuves en dépendront
        raise ValueError("PDF non relu par le chef")
    if C.site(final) != C.site(url):  # la source est classée d'après l'adresse donnée : une page d'un autre site passerait pour officielle. Un détour qui revient au même site est permis (page renommée)
        raise urllib.error.HTTPError(url, 301, "redirection vers un autre site refusée", {}, None)
    if final != url and CONNEXION_CHEMIN.search(urllib.parse.urlsplit(final).path):  # redirigée vers un écran de connexion : la page n'est pas publique
        raise ValueError("ecran de connexion")
    try:
        html = brut.decode(codage, "replace")
    except LookupError as e:
        raise ValueError("codage de page inconnu") from e
    if CONNEXION_CHAMP.search(html):  # un formulaire avec mot de passe : écran de connexion servi en 200
        raise ValueError("ecran de connexion")
    try:
        texte = qwen_doc.html_en_texte(html)
    except LookupError as e:
        raise ValueError("codage de page inconnu") from e
    if not texte or not qwen_doc.lisible(texte):
        raise ValueError("page vide ou illisible")
    texte = Page(texte)
    texte.html = html
    if final != url:
        texte.adresse = final
    return texte


def lire_page(url, membre=False, apres=None, duree=None):
    """Texte d'une page web publique. « membre » : preuve d'une clé inscrite, qui a ses propres places de lecture et une durée plus courte. Lève OSError ou ValueError si elle n'est pas lisible ici.
    La lecture se fait dans un fil à part : l'échéance totale (PAGE_DUREE_S) court dès la résolution du nom, que rien d'autre ne peut couper.
    « apres » (texte -> résultat) travaille sur le texte lu DANS la place de lecture : le calcul est compté dans les places et rendu à la place du texte."""
    if not re.match(r"https?://", url, re.I):
        raise ValueError("lien refusé")
    places = _LECTEURS[membre if isinstance(membre, str) else bool(membre)]  # « source » et « source_confiance » : places de /source_publique
    if not places.acquire(blocking=False):
        raise OSError("trop de lectures en cours")
    lecture, sortie = _Lecture(min(PAGE_DUREE_MEMBRES_S if membre else PAGE_DUREE_S, duree or 10**6)), []  # « duree » : le temps qui reste à l'appelant ; « source » : durée des membres, mais ses propres places

    def travail():
        _local.lecture = lecture
        try:
            texte = _lire(url, lecture)
            sortie.append(apres(texte) if apres else texte)
        except BaseException as e:  # noqa: BLE001 — rendue à l'appelant
            sortie.append(e)
        finally:
            places.release()  # un fil resté dans le DNS garde sa place jusqu'à sa fin : le nombre de fils bloqués est borné
    try:
        fil = threading.Thread(target=travail, daemon=True)
        fil.start()
    except BaseException:
        places.release()
        raise
    fil.join(lecture.duree + 2)
    if fil.is_alive():
        lecture.couper()
        raise OSError("page trop lente")
    if isinstance(sortie[0], BaseException):
        raise sortie[0]
    return sortie[0]


def lire_page_membre(url):
    return lire_page(url, membre=True)


def lire_page_source(url, apres=None, duree=None):
    return lire_page(url, membre="source", apres=apres, duree=duree)


def lire_page_source_confiance(url, apres=None, duree=None):
    return lire_page(url, membre="source_confiance", apres=apres, duree=duree)


# ---------- réponses ----------
CODES_REPONSE = ("confirme", "contredit", "introuvable", "preuve_non_publique")  # le seul « commentaire » d'une réponse (liste fermée, la même que le PC) : jamais de note libre


def _paires(liste, nom):
    """Liste courte de {url, citation} remise au propre (un seul par site) ; ValueError si elle est mal formée."""
    if not isinstance(liste, list) or len(liste) > PREUVES_MAX:
        raise ValueError(f"{nom} attendues : une liste courte")
    propres, sites = [], set()
    for p in liste:
        url, citation = (p.get("url"), p.get("citation")) if isinstance(p, dict) else (None, None)
        if not (isinstance(url, str) and isinstance(citation, str) and len(url) <= 2000 and len(citation) <= 1000
                and re.match(r"https?://[^\s]+$", url, re.I)):
            raise ValueError("preuve mal formée")
        if not (url := url_canonique(url)):
            continue  # adresse hors format ou site inconnu : cette preuve est écartée (reconstruite sinon)
        if C.site(url) not in sites:
            sites.add(C.site(url))
            propres.append({"url": url, "citation": citation})
    return propres


def lire_reponse(d):
    """Réponse d'un volontaire remise au propre ; ValueError si elle n'a pas la bonne forme. Une réponse = un « code » de la liste fermée CODES_REPONSE (tout autre : refusée), les « preuves »
    qui CONFIRMENT le fait (adresse + citation) et, pour « contredit », les « preuves_contre » (même forme) : le champ dédié aux citations qui contredisent. « note » n'est jamais lue.
    Un ancien PC qui n'envoie que « conflit » : contredit (sans contradiction : elle ne comptera pas), ou confirme s'il a des preuves, sinon introuvable."""
    propres = _paires(d.get("preuves"), "preuves")
    preuves_contre = _paires(d.get("preuves_contre", []), "preuves_contre")
    code = d.get("code")
    if code is None:  # ancien PC : seulement « conflit »
        code = "contredit" if d.get("conflit") is True else "confirme" if propres else "introuvable"
    if code not in CODES_REPONSE:
        raise ValueError("code de réponse inconnu")
    modele = {"modele": d["modele"]} if d.get("modele") in ("petit", "fort") else {}  # le modèle que le PC dit avoir employé ; absent ou inconnu = comme un vieux PC
    return {"preuves": propres, "preuves_contre": preuves_contre, "conflit": code == "contredit", "code": code, **modele}


def reponse_auteur(f):
    """La preuve que la personne a trouvée chez elle, mise en forme de réponse ; None si elle n'en a pas.
    Le chef la relit comme celle d'un volontaire : bonne, elle compte comme 1er avis."""
    try:
        r = lire_reponse({"preuves": list(f.get("preuves") or [])[:PREUVES_MAX]})
    except (ValueError, TypeError, AttributeError):
        return None
    return r if r["preuves"] else None


def controler(fait, reponse, page=lire_page):
    """(verdict, détail). verdict : « ok » ou « illisible » (détail = l'avis : sens, preuves relues, note), « faux » (preuve inventée).
    « confirme » : ses « preuves » sont relues (page publique d'un site connu, fiche publiée, citation exacte, chiffres du fait). « contredit » : seules ses « preuves_contre » comptent,
    relues de la même façon ; une citation qui reprend tous les éléments du fait CONFIRME au lieu de contredire : elle ne compte jamais comme contradiction. Autres codes : rien n'est relu."""
    code = reponse.get("code") or ("contredit" if reponse.get("conflit") else "confirme")  # une réponse reçue avant le code
    lot = reponse.get("preuves_contre", []) if code == "contredit" else reponse["preuves"] if code == "confirme" else []
    confs, illisibles, entieres, entier = [], [], [], ""
    for p in lot:
        if C.lien_youtube(p["url"]) or not C.domaine_public_connu(p["url"]):
            continue  # mêmes règles que /proposer : une vidéo n'est jamais une preuve, un site inconnu non plus ; cette preuve n'est ni lue ni montrée
        if code == "contredit" and citation_egale_fait(fait.get("texte"), p["citation"]):
            continue  # elle répète le fait mot pour mot : elle le confirme, ce n'est pas une contradiction (une négation qui reprend ses chiffres ou sa commande reste une contradiction)
        try:
            etat = publication(p["url"])  # Modrinth, Hangar : la fiche doit être publiée pour tous
            if etat == "refus":
                continue
            if etat != "public":
                raise OSError("publication inconnue")
            texte = page(p["url"])
        except (OSError, ValueError) as e:
            illisibles.append(f"{p['url']} : {e}")
            continue
        if not citation_exacte(p["citation"], texte):
            return "faux", f"phrase absente de la page : {p['url']}"
        if code == "confirme" and not qwen_doc.chiffres_ok(fait, texte):
            return "faux", f"un chiffre du fait manque dans la page : {p['url']}"
        confs.append((p["url"], C.niveau(p["url"]), f"Citation : « {p['citation'][:300]} »"))
        if code == "confirme" and doc_exacte(fait, confs[-1]):
            if phrase_entiere(fait.get("texte"), texte):
                entieres.append(empreinte_preuve(confs[-1]))
            elif complet := avec_annonce(fait.get("texte"), texte):
                entieres.append(empreinte_preuve(confs[-1]))
                entier = complet
    sens = "contre" if code == "contredit" and confs else "pour" if code == "confirme" and confs else "sans"
    return ("illisible" if illisibles else "ok"), {"sens": sens, "confs": confs if sens != "sans" else [], "note": code, "entieres": entieres if sens == "pour" else [], "entier": entier if sens == "pour" else ""}


# Numéro de publication suivant : jamais un numéro déjà servi, même si le fait qui le portait est parti (meta « pub_plancher », voir migrer_votes_site)
PUB_SUIVANT = ("(SELECT MAX(COALESCE(MAX(pub), 0), COALESCE((SELECT CAST(valeur AS INTEGER) FROM meta WHERE cle='pub_plancher'), 0)) + 1 FROM taches)")

SECONDAIRES = {"co", "com", "org", "net", "gov", "edu", "ac", "or", "ne"}  # « exemple.co.uk » : le site enregistrable est « exemple.co.uk », pas « co.uk »


def site_enregistrable(url):
    """Le site d'une adresse pour dire « deux preuves indépendantes » : sans www., sans port, et un sous-domaine compte comme son site
    (docs.exemple.com = exemple.com ; exemple.co.uk = exemple.co.uk). shortcut: pas la liste complète des suffixes publics (github.io, blogspot… comptent
    comme un seul site : plus strict, jamais plus permissif), à remplacer par elle si des preuves légitimes en pâtissent."""
    hote = C.site(url).rstrip(".").lower()
    try:
        ipaddress.ip_address(hote.strip("[]"))
        return hote
    except ValueError:
        pass
    mots = hote.split(".")
    return ".".join(mots[-3:] if len(mots) >= 3 and mots[-2] in SECONDAIRES and len(mots[-1]) == 2 else mots[-2:])


def decider(avis, autres=3):
    """Nouvel état d'un fait, d'après ses avis dans l'ordre d'arrivée (règles : docs/FEUILLE_DE_ROUTE.md, « Base commune »)."""
    sens = [a["sens"] for a in avis]
    if "contre" in sens:  # contradiction prouvée (voir retenus) ; une clé de confiance de plus la revoit, puis l'équipe : jamais validé tout seul
        return "equipe" if any(a.get("confiance", True) for a in avis[sens.index("contre") + 1:]) else "a_faire"
    pour = [a["confs"] for a in avis if a["sens"] == "pour" and a["confs"]]  # un « c'est juste » sans preuve (site) ne valide jamais
    officielle = any(c[1] == "officielle" for confs in pour for c in confs)
    if len(pour) >= 2 and officielle and len({site_enregistrable(c[0]) for confs in pour for c in confs}) >= 2:  # deux sources indépendantes, jamais deux fois la même
        return "valide"
    sources = pour if autres == 2 else pour[1:]
    if len(pour) >= autres and len({site_enregistrable(c[0]) for confs in sources for c in confs}) >= 2:
        return "valide"
    if officielle and any(a["sens"] == "pour" and not a["confs"] for a in avis):
        return "equipe"  # preuve officielle + avis humain sans preuve : l'équipe relit avant de valider
    if "pour" not in sens and len(sens) >= SANS_PREUVE:
        return "sans_preuve"
    return "equipe" if len(sens) >= AVIS_MAX else "a_faire"


def conclusion(fait, source, avis):
    """Le fait et son statut, calculé avec toutes les preuves « pour ». Aucun nom de volontaire dedans."""
    confs = list({c[0]: tuple(c) for a in avis if a["sens"] == "pour" for c in a["confs"]}.values())
    fait = dict(fait)
    entier = fait.pop("entier", "")  # contrôlé avec la phrase exacte, publié avec son annonce (avec_annonce)
    sortie = qwen_verif.conclure({**fait, "statut": "non_verifie", "preuve": "", "note": ""}, confs)
    if entier:
        sortie["texte"] = entier
    if any(a["sens"] == "contre" for a in avis):
        sortie.update(statut="conflit", note=f"Contradiction signalée. {sortie['note']}"[:600])
    return {**sortie, "source": source}


def texte_nu(t):
    """Le texte sans ce qui change d'une machine à l'autre : majuscules, forme des guillemets, puce ou « // » suivi d'un espace au début, ponctuation de la fin.
    Sans espace, le signe fait partie du fait : « -demo », « #minecraft:logs », « .minecraft », « //set »."""
    return re.sub(r"^(//|#+|[-*•])\s+", "", qwen_doc.norm(str(t or ""))).rstrip(" .;:!'\"")


MEME_SITE_MIN = 60       # signes, pour une autre page du même site : « La commande nécessite le niveau de permission 2 » peut être vrai de deux commandes
PHRASE_VAGUE = re.compile(r"(?:options|only|defaults?|this|th[eo]se|it|they|the (?:value|default|values|option|field|setting|parameter)|par défaut|by default|otherwise|sinon)\b", re.I)


def se_comprend_seule(t):
    """Assez longue et avec un vrai sujet : la phrase dit la même chose sur une autre page du même site."""
    return len(t) >= MEME_SITE_MIN and len(re.findall(r"[^\W\d_]{2,}", t)) >= 6 and not PHRASE_VAGUE.match(t) and not qwen_doc.VAGUE.match(t)


def source_propre(source):
    """Source d'un fait proposé : seulement l'adresse (url), 300 caractères au plus, http(s)."""
    r = {k: v for k, v in (source if isinstance(source, dict) else {}).items() if k == "url" and isinstance(v, str) and len(v) <= 300}
    if "url" in r and not re.match(r"https?://[^\s]+$", r["url"], re.I):
        del r["url"]
    return r


def publics(faits):
    """Liste blanche de champs ; un fait avec une donnée privée garde son numéro « n » seul, sinon la lecture tournerait en rond."""
    sortie = []
    for f in faits:
        p = {k: f[k] for k in CHAMPS_PUBLICS if k in f}
        if "note" in p and PRIVE.search(json.dumps(p["note"], ensure_ascii=False)):
            del p["note"]  # la note privée part, le fait reste
        sortie.append({"n": f["n"], "ecarte": True, **({"pub": f["pub"]} if "pub" in f else {})} if C.prive(f) or PRIVE.search(json.dumps(p, ensure_ascii=False)) else p)
    return sortie


def pages_a_relire(source, reponse):
    """Pages que le chef doit relire lui-même avant de donner une proposition à qui que ce soit : [(adresse, citation)].
    Chaque page de preuve avec sa citation, plus la page de la source si elle n'est pas déjà une preuve (citation None : refusée), pour TOUTES les clés. Les adresses sont comparées exactement : une preuve ne couvre
    jamais une autre adresse (schéma, www, « / » final). Les liens YouTube de source (membres) sont vérifiés par yt-dlp (relire_source)."""
    pages = {}
    for p in (reponse or {}).get("preuves", []):
        pages.setdefault(adresse_exacte(p["url"]), (p["url"], p["citation"]))
    u = (source or {}).get("url")
    if u:
        pages.setdefault(adresse_exacte(u), (u, None))
    return list(pages.values())


def chercher_youtube(texte, nombre=15):
    """Premiers résultats de YouTube, ou None (liste_youtube)."""
    return liste_youtube(f"ytsearch{nombre}:{texte}")


def liste_youtube(adresse, *options):
    """Vidéos d'une page YouTube ou d'un compte TikTok (id, title, duration), ou None si yt-dlp est absent, occupé ou en panne ; [] si la chaîne n'a pas cet onglet. LookupError si la chaîne n'existe pas. L'adresse n'est jamais lue comme une option."""
    exe = os.environ.get("ARGOVEIL_YTDLP", "/opt/argoveil-ytdlp/bin/yt-dlp")
    if not Path(exe).is_file() or not _YTDLP[False].acquire(timeout=VIDEO_DELAI_S):
        return None
    try:
        r = subprocess.run([exe, "--flat-playlist", "-J", "--ignore-config", "--no-cache-dir", *options, "--", adresse],
                           capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        r.check_returncode()
        return [x for x in json.loads(r.stdout)["entries"] if isinstance(x, dict)]
    except subprocess.CalledProcessError as e:
        if re.search(r"HTTP Error 404|channel does not exist|Unable to extract secondary user ID|account is private", e.stderr or ""):
            raise LookupError(adresse) from None
        return [] if re.search(r"does not have a \w+ tab", e.stderr or "") else None
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return None
    finally:
        _YTDLP[False].release()


def disponibilite_video(url, delai=None, confiance=False):
    """Visibilité d'une vidéo YouTube vue du serveur : la réponse de yt-dlp (« public », « unlisted », « private »…), ou None si on ne peut pas la vérifier
    (yt-dlp absent : voir l'installateur, délai dépassé, panne). Le chef n'a pas de cookie : il voit ce que voit n'importe qui."""
    exe = os.environ.get("ARGOVEIL_YTDLP", "/opt/argoveil-ytdlp/bin/yt-dlp")
    if not Path(exe).is_file() or not re.match(r"https?://[^\s]+$", url):
        return None
    delai = VIDEO_DELAI_S if delai is None else min(delai, VIDEO_DELAI_S)  # « delai » : le temps qui reste à l'appelant ; l'attente d'une place yt-dlp en fait partie
    debut = time.monotonic()
    places = _YTDLP[not confiance]
    if delai <= 0 or not places.acquire(timeout=delai):  # déjà YTDLP_MAX en cours : « on ne sait pas », jamais un refus
        return None
    try:
        r = subprocess.run([exe, "--skip-download", "--no-playlist", "--print", "availability", "--ignore-config", "--no-cache-dir", "--", url],
                           capture_output=True, text=True, timeout=max(0.1, delai - (time.monotonic() - debut)), stdin=subprocess.DEVNULL)  # subprocess.run tue le processus au délai
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        places.release()
    sortie = r.stdout.strip().splitlines()
    if r.returncode != 0 or not sortie:
        return None
    return sortie[0].strip() if len(sortie) == 1 else "playlist"  # une liste de vidéos n'est jamais une source


def echec_definitif(e):
    """Une page que le chef ne pourra jamais lire pour ce fait (accès refusé, introuvable, réseau privé, PDF) ; sinon (délai, panne) on réessaie plus tard."""
    return isinstance(e, ValueError) or (isinstance(e, urllib.error.HTTPError) and e.code in (401, 403, 404, 410, 451)) or any(m in str(e) for m in ("privée", "port refusé"))


def texte_dans_citation(texte, citation):
    """Le texte partagé est un morceau EXACT de la citation : ponctuation gardée, seuls espaces et casse sont normalisés (la ponctuation finale d'une phrase seule est libre)."""
    t = C.passage_normal(texte or "").rstrip(" .;:!?…")
    return bool(t) and re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", C.passage_normal(citation or "")) is not None


TOUS_LES_OUTILS = {"texte": " ".join(m for _, mots in C.OFFICIELLES_OUTILS for m in mots)}


def empreinte_preuve(conf):
    return hashlib.sha256(f"{conf[0]}\n{citation_de(conf)}".encode()).hexdigest()


# « Fixed X » dit que X n'arrive plus : une note de version relue comme un défaut actuel (24/12/2026)
NOTE_VERSION = re.compile(r"changelog|release-?notes|/releases\b|whats-new", re.I)
CORRIGE = re.compile(r"^\W*(?:fix|resolved|corrig\w*|résolu\w*)\b|\b(?:fixed|fixes|bug ?fix)\b", re.I)


def preuve_doc(fait, conf, relues=()):
    """La preuve, « officielle » si le fait EST une phrase de la doc d'un outil (C.OFFICIELLES_OUTILS). Le PC n'envoie plus ni thème ni sujet : le chef ne pouvait plus savoir
    que le fait parle de cet outil, et ces docs restaient « autre ». Une phrase reformulée n'en profite que si
    une autre clé de confiance a relu cette preuve et y trouve tout le fait (« relues », voir a_relire)."""
    if (texte_dans_citation(fait.get("texte"), citation_de(conf)) or empreinte_preuve(conf) in relues) and C.niveau(conf[0], TOUS_LES_OUTILS) == "officielle":
        return [conf[0], "officielle", *conf[2:]]
    return conf


# Documentations écrites par l'éditeur seul : ni GitHub, ni wiki, ni forum, ni catalogue d'extensions, où d'autres personnes écrivent
DOCS_EDITEUR = (*(d for d, _ in C.OFFICIELLES_OUTILS if not d.startswith(("github.com/", "raw.githubusercontent.com/"))),
                "docs.papermc.io/", "docs.blender.org/", "create.roblox.com/docs/", "developers.openai.com/", "help.autodesk.com/cloudhelp/")  # /cloudhelp : le reste du site montre aussi des forums
ECRIT_PAR_D_AUTRES = re.compile(r"(?:^|[/.])(?:answers?|threads?|communit\w*|communaut\w*|community-[\w-]+|forums?|wiki|discussions?|plugins|connectors|partners?|marketplace|cookbooks?|samples|users?|profile|collections)(?:[/.]|$)", re.I)


def doc_exacte(fait, conf):
    """Vrai si le fait EST une phrase de la documentation de l'éditeur : aucun autre site ne la prouvera mieux, qui que soit la personne qui l'a proposée.
    La page a déjà été relue par ce serveur (controler) avant que cette preuve devienne un avis."""
    if C.fragment_seul(fait.get("texte") or "") or C.niveau(conf[0], TOUS_LES_OUTILS) != "officielle":  # du code seul n'apprend rien ; refuse aussi « docs…/../ailleurs »
        return False
    adresse = C.site(conf[0]) + "/" + urllib.parse.unquote(re.split(r"[?#]", conf[0].split("://", 1)[-1].partition("/")[2])[0])  # « %61nswers » = « answers »
    adresse = re.sub(r"^(code\.claude\.com/docs/\w\w(?:-\w\w)?)/plugins(?=/|$)", r"\1", adresse)  # cette partie-là parle des extensions, l'éditeur l'écrit
    return ".." not in adresse and adresse.startswith(DOCS_EDITEUR) and not adresse.startswith("claude.com/skills") and not ECRIT_PAR_D_AUTRES.search(adresse) and texte_dans_citation(fait.get("texte"), citation_de(conf)) and elements_cles_ok(fait, citation_de(conf))


class _Blocs(qwen_doc._Texte):
    """Une ligne par paragraphe, ligne de liste (\x01), titre (\x02) ou rangée de tableau. Un retour à la ligne dans le code de la page n'est qu'un espace."""
    pre = False

    def handle_starttag(self, tag, attrs):
        self.pre = self.pre or tag == "pre"
        n = len(self.morceaux)
        super().handle_starttag(tag, attrs)
        if tag == "br" and not self.pre:
            self.morceaux[n:] = [" "]
        elif len(self.morceaux) > n and (tag in ("li", "tr") or re.fullmatch("h[1-6]", tag)):
            self.morceaux.append({"li": "\x01", "tr": "\x03"}.get(tag, "\x02"))

    def handle_endtag(self, tag):
        super().handle_endtag(tag)
        self.pre = self.pre and tag != "pre"
        if tag in ("p", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "pre", "div", "table") and not self.saute:
            self.morceaux.append("\n")

    def handle_data(self, data):
        data = re.sub("[\x01-\x03]", "", data)
        super().handle_data(data if self.pre else re.sub(r"\s+", " ", data))


def blocs(page):
    """[(genre, texte)] : les paragraphes, lignes de liste (« li »), titres (« h ») et rangées de tableau d'une page."""
    html = getattr(page, "html", "")
    if re.search(r"<(?:p|div|li|td|h[1-6])\b", html, re.I):
        lecteur = _Blocs()
        lecteur.feed(html)
        t = re.sub("([\x01\x02])\\s+", r"\1", "".join(lecteur.morceaux))  # <li><p>…</p></li>
        lignes = re.sub(r"\|[ \t]*\n\s*", "| ", re.sub(r"\s*\n[ \t]*\|", " |", t)).split("\n")  # <td><p>…</p></td> : la rangée reste entière
    else:  # texte simple ou Markdown : une ligne qui suit une ligne de texte est la même phrase
        lignes = []
        for li in str(html or page).splitlines():
            debut = re.match(r"\s*(?:([-*+•]|\d+[.)])\s|(#+)\s|\||>|```|$)", li)
            if debut or not lignes or not lignes[-1] or lignes[-1][0] == "\x02":
                lignes.append(("\x01" if debut and debut[1] else "\x02" if debut and debut[2] else "") + li[debut.end(debut.lastindex) if debut and debut.lastindex else 0:].strip())
            else:
                lignes[-1] += " " + li.strip()
    return [("li" if "\x01" in li else "h" if "\x02" in li else "", t) for li in lignes if (t := re.sub("[\x01-\x03]", "", li).strip(" \t|"))]


NEGATION = re.compile(r"\b(?:never|not|cannot|avoid|without|wrong|incorrect|bad|deprecated|jamais|pas|[ée]vite\w*|sans|mauvais\w*|nie|nicht|kein\w*|nunca|no|danger\w*|interdit\w*|forbidden)\b|n[’']t\b", re.I)
ABREGE = re.compile(r"(?:\b(?:e\.g|i\.e|eg|ie|etc|vs|cf|ex|approx|no|fig|resp|incl|env|min|max)|\b[a-z])\.$", re.I)
AUTOUR = "*_`\"'«»“”‘’()[]"
INVISIBLES = re.compile("[\u200b\u2060\ufeff]")  # posés par certains sites après un point : la phrase semblait ne pas finir


def mots_de(page):
    """(blocs, mots, places, texte) d'une page, gardés avec elle : beaucoup de faits viennent de la même. Un mot : (tel qu'écrit, forme commune, numéro du bloc s'il en ouvre un, sinon -1)."""
    if garde := getattr(page, "mots", None):
        return garde
    mots, genres, places, long = [], blocs(page), [], 0
    for n, (_, t) in enumerate(genres):
        for k, m in enumerate(INVISIBLES.sub("", unicodedata.normalize("NFKC", t)).split()):
            mots.append((m, m.casefold(), n if k == 0 else -1))
            places.append(long)
            long += len(mots[-1][1]) + 1
    garde = genres, mots, places, " ".join(m for _, m, _ in mots)
    if isinstance(page, Page):
        page.mots = garde
    return garde


# « Why can't I record? » : quelqu'un a une panne, la réponse dit quoi faire. Seulement ces formules : « How not to… ? » ou « Why isn't this recommended? » annoncent ce qu'il ne faut PAS faire
PANNE = re.compile(r"(?:why (?:(?:can[’']t|cannot|can) (?:i|my)|(?:won|doesn|isn|aren|don|didn)[’']t my|(?:is|are|do|does|did|will) my)|pourquoi (?:je n|mon |ma |mes ))\b"
                   r"(?!.*\b(?:never|avoid|should\w*|must\w*|recommend\w*|safe|unsafe|wrong|bad|jamais|[ée]vite\w*|doi\w*|dev\w*|faut|recommand\w*|mauvais\w*|danger\w*|interdit\w*)\b).*\?$", re.I | re.S)


def places_entieres(texte, page):
    """Pour chaque place du texte dans la page : (le titre, la phrase au-dessus) s'ils nient, sinon "", puis ce qui sépare ce titre du texte ; None s'il y est coupé. Une case seule d'un tableau est coupée : la tête de sa colonne ou la mise en garde au-dessus pourrait tout changer."""
    if ECRIT_PAR_D_AUTRES.search(urllib.parse.unquote(getattr(page, "adresse", ""))):
        return  # la page a renvoyé vers un forum du même site
    genres, mots, places, tout = mots_de(page)
    voulu = INVISIBLES.sub("", C.passage_normal(texte or "")).strip(" .;:!?…" + AUTOUR)
    if not voulu or not mots:
        return
    fin_de_phrase = lambda m: (nu := m.rstrip(AUTOUR))[-1:] in tuple(".!?…") and not ABREGE.search(nu)  # noqa: E731
    neuve = lambda m: not (x := m.lstrip(AUTOUR + "-–—/"))[:1].islower()  # noqa: E731
    i = tout.find(voulu)
    while i >= 0:
        a = bisect.bisect_right(places, i) - 1
        z = bisect.bisect_right(places, i + len(voulu) - 1) - 1
        reste = tout[i + len(voulu):places[z] + len(mots[z][1])]
        suivant = mots[z + 1] if z + 1 < len(mots) else ("", "", 0)
        entier = not tout[places[a]:i].strip(AUTOUR) and not reste.strip(".!?…:;" + AUTOUR)
        debut = mots[a][2] >= 0 or fin_de_phrase(mots[a - 1][0]) and neuve(mots[a][0])
        bout = suivant[2] >= 0 or fin_de_phrase(mots[z][0]) and neuve(suivant[0])
        if entier and debut and bout:
            bloc = next(mots[k][2] for k in range(a, -1, -1) if mots[k][2] >= 0)
            # « À ne jamais faire : » au-dessus d'une liste ou d'un exemple change le sens de ce qui suit ; un titre aussi
            avant = next((genres[k][1] if genres[k][0] != "h" else "" for k in range(bloc - 1, -1, -1) if genres[bloc][0] != "li" or genres[k][0] != "li"), "")  # un titre est jugé juste après
            rang = next((k for k in range(bloc - 1, -1, -1) if genres[k][0] == "h"), -1)
            titre = "" if rang < 0 or PANNE.match(genres[rang][1].strip(" " + AUTOUR)) or not NEGATION.search(genres[rang][1]) else genres[rang][1]
            nie = avant if (genres[bloc][0] == "li" or avant.rstrip(" " + AUTOUR).endswith(":")) and NEGATION.search(avant) else ""
            entre, k = "", bloc - 1
            while nie and not titre and k > rang and genres[k][0] == "li":  # « Ne faites jamais ceci : », puis dans la liste « Faites plutôt ceci : » : la suite n'est plus l'interdit
                if TOURNANT.search(genres[k][1].rstrip(" " + AUTOUR)):
                    entre = TROP_LONG
                    break
                k -= 1
            while titre and k > rang and len(entre) <= ENTIER_MAX:  # « Erreurs à éviter », puis « Faites plutôt ceci : » : sans cette phrase, le bon conseil passerait pour l'erreur
                entre, k = f"{genres[k][1]}{'' if genres[k][1].rstrip(AUTOUR)[-1:] in tuple('.!?…:;,') else ' ;'} {entre}", k - 1
            k = a
            while titre and mots[k][2] < 0 and len(entre) <= ENTIER_MAX:
                k -= 1
            yield (titre, nie, entre + " ".join(m[0] for m in mots[k:a]))
        else:
            yield None
        i = tout.find(voulu, i + 1)


def phrase_entiere(texte, page):
    """Vrai si ce texte est fait de phrases ou de lignes ENTIÈRES de la page. Sans ça, « Ne mettez jamais ce réglage » coupé en « mettez ce réglage » passerait : ses mots sont bien sur la page.
    Dans le doute : faux, le fait attend alors une deuxième preuve, comme avant."""
    return any(p is not None and not any(p[:2]) for p in places_entieres(texte, page))


ENTIER_MAX = 600  # signes : au-delà, le fait attend une deuxième preuve
TROP_LONG = " " * (ENTIER_MAX + 1)
TOURNANT = re.compile(r":$|\b(?:instead|rather|but|however|correct\w*|right|better|good|safe\w*|plut[ôo]t|à la place|au lieu|mais|par contre|bon\w*|mieux)\b", re.I)
# « Never share your key », puis « Keep it in a vault. » : la phrase peut être le bon conseil ou l'interdit, le titre ne le dit pas
ORDRE_NEGATIF = re.compile(r"(?:\d[\d.)]*\s*)?(?:(?:please|always|you (?:must|should)|il faut|veuillez)\s+)?(?:never|avoid\w*|don[’']t|do not|no\b|stop|jamais|[ée]vite\w*|ne\b|n[’'])", re.I)


def depuis_la_negation(avant):
    """La phrase au-dessus à partir de sa première négation : le début d'un long paragraphe n'apporte rien au sens de la liste."""
    phrases = [""]
    for m in avant.split():
        if phrases[-1] and (nu := phrases[-1].rstrip(AUTOUR))[-1:] in tuple(".!?…") and not ABREGE.search(nu) and not m.lstrip(AUTOUR)[:1].islower():
            phrases.append("")
        phrases[-1] += (" " if phrases[-1] else "") + m
    return " ".join(phrases[next((k for k, x in enumerate(phrases) if NEGATION.search(x)), 0):])


def avec_annonce(texte, page):
    """Le texte avec ce qui lui donne son sens dans la page : « À ne jamais faire : ouvrir tous les ports ». Repris mot pour mot, jamais deviné.
    "" si rien ne manque, s'il est coupé, trop long, ou annoncé de deux façons dans la page."""
    vus = {}
    for p in places_entieres(texte, page):
        if p is None or not any(p[:2]) or len(p[2]) > ENTIER_MAX or ORDRE_NEGATIF.match(p[0].strip(" " + AUTOUR)):
            return ""
        titre, avant, entre = p
        titre = re.sub(r"\[(?:modifier|edit)[^\]]*\]|¶|^\s*#+\s|\s#\s*$", "", titre, flags=re.I)
        complet = " ".join(INVISIBLES.sub("", f"{(titre or depuis_la_negation(avant)).strip(' :.')} : {entre} {texte}").split())
        vus[C.passage_normal(complet)] = complet
        if len(vus) > 1:
            return ""
    complet = next(iter(vus.values()), "")
    return "" if len(complet) > ENTIER_MAX or PRIVE.search(complet) or C.prive({"texte": complet}) else complet


def citation_egale_fait(texte, citation):
    """La citation ENTIÈRE est le fait lui-même (espaces, casse et ponctuation finale mis à part) : seule une telle répétition confirme au lieu de contredire ; une réfutation qui cite d'abord le fait reste une contradiction."""
    t = C.passage_normal(texte or "").rstrip(" .;:!?…")
    return bool(t) and C.passage_normal(citation or "").rstrip(" .;:!?…") == t


def citation_exacte(citation, page):
    """Le passage exact : la citation (20 signes au moins) est dans la page, ponctuation gardée ; seuls espaces et casse sont normalisés."""
    c = C.passage_normal(citation or "")
    return len(c) >= 20 and c in C.passage_normal(page)


def publication(url, delai=PUBLICATION_DELAI_S):
    """« public » si le site confirme que la fiche est publiée pour tous (Modrinth « approved », Hangar « public »), « refus » s'il dit le contraire, vide si on ne sait pas
    (voir C.publication_confirmee). Les autres sites n'ont pas de page « avec le lien seulement » : aucun appel réseau. Jamais pour une vidéo (yt-dlp, voir disponibilite_video)."""
    return C.publication_confirmee(url, max(0.5, min(delai, PUBLICATION_DELAI_S)))


def url_canonique(url):
    """L'adresse RECONSTRUITE depuis ses identifiants publics (même règle que le PC, C.url_partageable) : YouTube = watch?v=ID de 11 signes (+ t nombre), wikipedia.org et minecraft.wiki = titre seul (page actuelle)
    de format strict, aucun autre paramètre ni fragment. None = refus (valeur hors format, site inconnu)."""
    u = C.url_partageable(url) if isinstance(url, str) else None
    if not u:
        return None
    p = urllib.parse.urlsplit(u)
    q = dict(urllib.parse.parse_qsl(p.query))
    seg = [x for x in p.path.split("/") if x]
    if p.hostname in ("github.com", "gitlab.com"):
        # un commit, un diff, une comparaison ou un fichier épinglé à un SHA peut venir d'une branche privée ou retirée : seules les branches et étiquettes (blob/main/…) passent
        sha = lambda x: re.fullmatch(r"[0-9a-fA-F]{7,64}", x) is not None  # noqa: E731
        apres = lambda mots: any(x in mots and j + 1 < len(seg) and sha(seg[j + 1]) for j, x in enumerate(seg))  # noqa: E731
        if (any(x in ("commit", "commits", "compare") for x in seg[2:]) or apres(("blob", "tree", "raw", "blame", "files", "-", "diffs", "diff"))
                or ("pull" in seg or "merge_requests" in seg) and any(x in ("files", "commits", "diffs") for x in seg)):
            return None
    if C.lien_youtube(u):
        return f"https://www.youtube.com/watch?v={q['v']}" if q.get("v") else None  # jamais de minutage : un nombre peut porter une note privée
    if "oldid" in q:
        return None  # une ancienne version peut garder une donnée personnelle retirée depuis : seule la page actuelle prouve
    return u


def liens_propres(texte):
    """Vrai si chaque lien d'un texte est déjà sous sa forme publique (url_canonique)."""
    return all(url_canonique(u.rstrip(".")) == u.rstrip(".") for u in re.findall(r"https?://[^\s\]\)\"',;»]+", texte, re.I))


def fait_borne(f):
    """Fait proposé après contrôle de taille de chaque champ, puis du filtre de données privées sur ces seuls champs bornés : (source propre, preuve de l'auteur) ou None (refusé).
    Fait AVANT de prendre le verrou de la base : un champ de 100 000 signes ne coûte jamais de temps au chef (rien n'est examiné au-delà des bornes)."""
    if not isinstance(f, dict):
        return None
    if any(k not in CHAMPS_ACCEPTES and v not in (None, "", [], {}) for k, v in f.items()):
        return None  # sujet, thème, catégorie, but, note… : le contexte local ne part jamais ; le texte partagé est celui de la citation prouvée
    champs = {k: f.get(k) for k in CHAMPS_MAX}
    if any(v is not None and (not isinstance(v, str) or len(v) > CHAMPS_MAX[k]) for k, v in champs.items()):
        return None
    brut = f.get("source")
    if isinstance(brut, dict) and any(k != "url" and v not in (None, "", [], {}) for k, v in brut.items()):
        return None  # ni vidéo ni minutage : la source est une adresse
    preuves = f.get("preuves")
    if preuves is not None and (not isinstance(preuves, list) or len(preuves) > 4 * PREUVES_MAX
                                or any(not isinstance(p, dict) or len(p) > 8 or any(isinstance(v, str) and len(v) > 2000 for v in p.values()) for p in preuves)):
        return None
    src = source_propre(f.get("source"))  # déjà borné : 300 signes par champ
    if PRIVE.search(json.dumps([champs, src, (preuves or [])[:PREUVES_MAX]], ensure_ascii=False)):
        return None
    rep = reponse_auteur(f)
    if rep:  # une vidéo n'est jamais une preuve : seules les preuves de page comptent, et il en faut au moins une
        rep = {**rep, "preuves": [p for p in rep["preuves"] if not C.lien_youtube(p["url"])]}
    if not rep or not rep["preuves"]:
        return None
    if src.get("url"):
        if not (u := url_canonique(src["url"])):
            return None  # valeur hors format : refus, jamais recopiée
        src = {**src, "url": u}
    neuves = [url_canonique(p["url"]) for p in rep["preuves"]]
    if not all(neuves):
        return None
    rep = {**rep, "preuves": [{**p, "url": u} for p, u in zip(rep["preuves"], neuves)]}
    if any(u and not C.domaine_public_connu(u) for u in [src.get("url"), *((p["url"] for p in rep["preuves"]) if rep else ())]):
        return None  # défense en profondeur : seuls les sites publics connus (le PC ne laisse partir que ceux-là)
    if not any(texte_dans_citation(champs["texte"], p["citation"]) for p in rep["preuves"]):
        return None  # le texte partagé est la citation prouvée (ou un morceau d'elle), jamais autre chose
    return src, rep


def fait_importable(f, publier=None):
    """(source propre, preuves) ou None. Importation d'un fait par la commande « importer » : le même contrôle que /proposer (preuve de page, citation publique qui contient le texte, sites connus), puis chaque page
    (preuves et source) doit être publiée pour tous (Modrinth, Hangar : « publique » ; réponse inconnue : refusé). Le contexte local du fait (thème, sujet) n'entre pas dans le contrôle."""
    if not isinstance(f, dict):
        return None
    reduit = {k: f[k] for k in CHAMPS_ACCEPTES if k in f}
    if isinstance(reduit.get("source"), dict):
        reduit["source"] = {k: v for k, v in reduit["source"].items() if k == "url"}  # une vidéo ou un minutage locaux ne sont pas une preuve : seul le lien compte
    ok = fait_borne(reduit)
    if not ok:
        return None
    src, rep = ok
    return ok if all((publier or publication)(u) == "public" for u in (src.get("url"), *(p["url"] for p in rep["preuves"])) if u) else None


def adresse_exacte(url):
    """Adresse telle qu'elle est lue, comparée par composants : schéma et nom du site en minuscules, port, chemin et requête TELS QUELS (avec leur casse) ; l'ancre (jamais envoyée
    au site) ne compte pas. http/https, www, « / » final et requête distincts."""
    u = str(url).split("#")[0].strip()
    try:
        p = urllib.parse.urlsplit(u)
        _, arobase, hote = p.netloc.rpartition("@")
        return f"{p.scheme.casefold()}://{p.netloc[:len(p.netloc) - len(hote)]}{hote.casefold()}{p.path}{'?' + p.query if p.query else ''}"
    except ValueError:
        return u


def adresse_norm(url):
    """Adresse d'une preuve pour la comparer à une autre : sans http(s)://, sans www., sans #ancre ni / final, en minuscules."""
    u = re.sub(r"^https?://(www\.)?", "", str(url).split("#")[0].strip(), flags=re.I)
    hote, barre, chemin = u.partition("/")
    return (hote.casefold() + barre + chemin).rstrip("/")  # le nom du site est insensible à la casse, le chemin ne l'est PAS : deux pages différentes ne se confondent pas


def citation_de(conf):
    """La phrase d'une preuve relue : confs = (adresse, niveau, « Citation : « phrase » »)."""
    m = re.fullmatch(r"Citation : « (.*) »", str(conf[2]) if len(conf) > 2 else "", re.S)
    return m.group(1) if m else ""


# commandes (/plugins), réglages (server.properties, view_distance, max-players=20) : ce que la phrase d'une preuve doit reprendre
CLES = re.compile(r"(?<![\w/.:-])/[A-Za-z][\w:-]*|\b[A-Za-z][A-Za-z0-9]*(?:[_.][A-Za-z0-9]+)+\b|\b[A-Za-z][\w-]*(?==\S)")


def elements_cles_ok(fait, phrase):
    """La phrase d'une preuve (pas la page entière) reprend tous les chiffres et tous les noms de commandes ou de réglages du fait."""
    bas = phrase.casefold()
    return qwen_doc.chiffres_ok(fait, phrase) and all(m.casefold() in bas for m in CLES.findall(str(fait.get("texte") or "")))


def preuve_propre(fait, conf, adresses, phrases):
    """Vrai si cette preuve peut compter pour valider : une phrase, des éléments clés dedans, et ni l'adresse ni la phrase de l'auteur du fait."""
    phrase = citation_de(conf)
    n = C.passage_normal(phrase)  # ponctuation gardée : seuls espaces et casse sont normalisés
    return bool(n) and adresse_norm(conf[0]) not in adresses and not any(n in x or x in n for x in phrases if x) and elements_cles_ok(fait, phrase)


def empreinte(cle):
    return hashlib.sha256(cle.encode()).hexdigest()


def liste_tenus(d):
    """« tenus » : les faits que cette machine cherche déjà, elle en demande un de plus. Absent : un seul à la fois."""
    tenus = d.get("tenus", [])
    if not isinstance(tenus, list) or len(tenus) >= PRIVES_A_LA_FOIS or not all(type(i) is int and 0 < i < 2**63 for i in tenus):
        raise ValueError("tenus")
    return tenus


class Chef:
    fichier_db = "chef.sqlite"
    schema = SCHEMA
    permis = PERMIS
    minimum_equipe = 1
    decision = staticmethod(decider)
    profil_inconnu = "potato"  # clé qui n'a jamais annoncé son profil : comptée comme petit modèle, le plus prudent

    def noter_profil(self, nom, profil):
        """Le profil que la clé annonce à /etat et /tache (« complet » = rien annoncé : carte graphique) ; sert à juger un PC qui n'annonce pas son modèle."""
        with self.verrou:
            if not self.db.execute("SELECT 1 FROM meta WHERE cle=? AND valeur=?", ("profil:" + nom, profil)).fetchone():  # chaque PC demande /etat chaque minute : une écriture seulement si cela change
                with self.ecrire() as db:
                    db.execute("INSERT OR REPLACE INTO meta VALUES(?, ?)", ("profil:" + nom, profil))

    def complet(self, qui):
        """Condition SQL : la clé « qui » (une colonne) s'est annoncée « complet » (carte graphique)."""
        return f"COALESCE((SELECT valeur FROM meta WHERE cle='profil:' || {qui}), '{self.profil_inconnu}')='complet'"

    def est_petit(self, db, nom, modele):
        """L'avis ou la proposition de cette clé vient-il du petit modèle ? « petit » annoncé : oui. « fort » annoncé : non. Rien annoncé (vieux PC, 0.9.29 à 0.9.31) :
        oui sauf si la clé s'est annoncée « complet » (carte graphique). Un vieux PC léger (4B ou ChatGPT, rien ne les distingue) compte donc comme petit jusqu'à sa mise à jour."""
        if modele in ("petit", "fort"):
            return modele == "petit"
        return not db.execute(f"SELECT {self.complet(':nom')}", {"nom": nom}).fetchone()[0]

    def peut_verifier(self, db, nom, maintenant):
        """Clé inscrite : RENDUS_PAR_JOUR tâches rendues sans réponse par 24 h ; depuis peu inscrite, en plus, TACHES_PAR_JOUR_NEUVE
        pour tout (avis, preuves refusées et tâches rendues), le temps de faire ses preuves. L'avis posé avec un fait que la clé propose elle-même
        n'est pas une vérification : il ne compte pas. Machine du propriétaire (commande « equipe ») : aucun plafond ; en panne, c'est
        elle qui attend de plus en plus longtemps (commune.repos_apres_echecs)."""
        i = db.execute("SELECT quand FROM inscrits WHERE nom=?", (nom,)).fetchone()
        if not i or db.execute("SELECT 1 FROM meta WHERE cle=?", (f"equipe:{nom}",)).fetchone():
            return True
        compte = {"n": nom, "h": maintenant - 86400}
        rendus = db.execute("SELECT COUNT(*) FROM rendus WHERE volontaire=:n AND quand>:h", compte).fetchone()[0]
        if rendus >= RENDUS_PAR_JOUR:
            return False
        if maintenant - i["quand"] >= AGE_NEUVE_S:
            return True
        faites = db.execute("SELECT (SELECT COUNT(*) FROM avis WHERE volontaire=:n AND quand>:h AND tache NOT IN (SELECT tache FROM proposes WHERE auteur=:n)) + (SELECT COUNT(*) FROM refus WHERE volontaire=:n AND quand>:h)",
                            compte).fetchone()[0]
        return faites + rendus < TACHES_PAR_JOUR_NEUVE

    def __init__(self, dossier):
        self.dossier = Path(dossier)
        self.dossier.mkdir(parents=True, exist_ok=True)
        self.verrou = threading.RLock()
        self.regarde = (0.0, [])  # a_regarder : gardé 10 min
        self.db = sqlite3.connect(self.dossier / self.fichier_db, timeout=30, isolation_level=None, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA secure_delete=ON")  # un contenu vidé (propositions refusées ou expirées) est aussi effacé des pages libres de la base
        self.db.executescript(self.schema)
        try:  # base d'avant 0.9.0 : « besoin » = ce qu'il faut au PC (texte = tout PC, video = carte graphique)
            self.db.execute("ALTER TABLE taches ADD COLUMN besoin TEXT NOT NULL DEFAULT 'texte'")
        except sqlite3.OperationalError:
            pass
        with self.ecrire() as db:  # bases d'avant : colonnes ajoutées, anciens rôles et anciennes publications reprises
            for table, colonnes_neuves in (("inscrits", (("groupe", "TEXT"), ("derniere_aide", "REAL"), ("travail_depuis", "REAL"), ("profil", "TEXT"))),
                                           ("volontaires", (("role", "TEXT"),)), ("taches", (("pub", "INTEGER"),)),
                                           ("prises", (("groupe", "TEXT"), ("rendu", "INTEGER NOT NULL DEFAULT 0"), ("pas_avant", "REAL")))):
                colonnes = {c["name"] for c in db.execute(f"PRAGMA table_info({table})")}
                for nom, type_sql in colonnes_neuves:
                    if nom not in colonnes:
                        db.execute(f"ALTER TABLE {table} ADD COLUMN {nom} {type_sql}")
            self.migrer_roles(db)
            self.migrer_votes_site(db)
            self.effacer_notes(db)
            self.migrer_relecture(db)
            self.migrer_urls(db)
            self.retirer_publiees(db)
            self.invalider_contre_confirmant(db)
            if not db.execute("SELECT 1 FROM meta WHERE cle='relance_file_auto_v3'").fetchone():  # une fois : les faits que seuls des avis de membres ou un « contre » non prouvé bloquaient repartent en file automatique
                db.execute("INSERT INTO meta VALUES('relance_file_auto_v3', '1')")
                self.liberer_contre(db)
            if not db.execute("SELECT 1 FROM meta WHERE cle='generation'").fetchone():
                db.execute("INSERT INTO meta VALUES('generation', ?)", (secrets.token_hex(8),))
            for t in db.execute("SELECT id FROM taches WHERE etat='valide' AND pub IS NULL ORDER BY id").fetchall():
                db.execute(f"UPDATE taches SET pub={PUB_SUIVANT} WHERE id=?", (t["id"],))
            db.execute("UPDATE prises SET rendu=1 WHERE groupe IS NULL AND NOT EXISTS (SELECT 1 FROM avis WHERE avis.tache=prises.tache AND avis.volontaire=prises.volontaire)")
            db.execute("UPDATE prises SET groupe=COALESCE((SELECT groupe FROM inscrits WHERE nom=prises.volontaire), 'k:' || volontaire) WHERE groupe IS NULL")
            # Chaque fait validé reçoit son numéro de publication au moment même où il devient « valide », dans la même transaction.
            db.execute("DROP TRIGGER IF EXISTS taches_pub")  # refait à chaque démarrage : l'ancien ne connaissait pas le plancher
            db.execute("CREATE TRIGGER taches_pub AFTER UPDATE OF etat ON taches WHEN NEW.etat='valide' AND NEW.pub IS NULL BEGIN "
                       f"UPDATE taches SET pub={PUB_SUIVANT} WHERE id=NEW.id; END")
            self.migrer_index(db)
        self.docs = None  # pages de docs_a_relire, construites au premier passage
        self.lots_relire = {}  # clé -> heure du lot pris et pas encore rendu, en mémoire seulement (RELECTURE_ATTENTE_S)
        self.cache_source = {}  # /source_publique : (adresse, empreinte) -> fin de validité d'un REFUS sûr, en mémoire seulement ; jamais d'accord gardé
        self.sources_vues = {}  # /source_publique : (clé, adresse, empreinte) -> fin de validité d'un accord, en mémoire seulement (SOURCE_VUE_S) : /reponse ne garde que ces citations
        self.sources_jour = {}  # nom -> (jour, pages vérifiées ce jour) : plafond SOURCES_PAR_JOUR des clés membres, en mémoire
        self.alternes = {}      # par file (« membres », « confiance ») : la dernière fois c'était une source relue ?
        self.tour, self.tours = {}, 0  # file de contrôle : quel groupe a été servi en dernier
        self.compte_verifie = {}      # nom -> dernière fois où le compteur des 30 jours a été examiné
        fsel = self.dossier / "sel.txt"  # sel secret : l'empreinte du groupe d'adresses ne se retrouve pas en essayant toutes les adresses
        if not fsel.exists():
            os.close(os.open(fsel, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
            fsel.write_text(secrets.token_hex(32), encoding="utf-8")
        self.sel = fsel.read_text(encoding="utf-8").strip().encode()
        self.verifier_pub_vu()
        # avant la validation, « fini » = une seule réponse contrôlée : elle est recontrôlée et devient un premier avis
        self.db.execute("UPDATE taches SET etat='recu', controles=0, controle_apres=0 WHERE etat='fini'")

    @contextmanager
    def ecrire(self):
        """Tout ou rien : deux volontaires ne peuvent pas prendre la même tâche, une coupure ne laisse rien à moitié."""
        with self.verrou:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                yield self.db
                self.db.execute("COMMIT")
            except BaseException:
                self.db.execute("ROLLBACK")
                raise

    # --- curseur de publication ---
    def generation(self):
        """Identifiant aléatoire du curseur « pub », créé une fois et gardé dans la base. Rendu par /validee : un PC qui voit un autre identifiant
        que celui de son dernier passage repart de apres_pub=0. Il change après toute restauration de sauvegarde (commande « generation nouvelle »)."""
        with self.verrou:
            return self.db.execute("SELECT valeur FROM meta WHERE cle='generation'").fetchone()["valeur"]

    def nouvelle_generation(self):
        with self.ecrire() as db:
            nouvelle = secrets.token_hex(8)
            db.execute("INSERT INTO meta VALUES('generation', ?) ON CONFLICT(cle) DO UPDATE SET valeur=excluded.valeur", (nouvelle,))
        return nouvelle

    def verifier_pub_vu(self):
        """Le plus grand numéro de publication déjà servi est aussi noté dans un fichier à côté de la base (pub_vu.txt). Base remplacée par une copie plus
        ancienne alors que ce fichier est resté : le numéro maximal a reculé, la génération change toute seule."""
        fichier = self.dossier / "pub_vu.txt"
        try:
            vu = int(fichier.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            vu = 0
        with self.verrou:
            maxi = self.db.execute("SELECT COALESCE(MAX(pub), 0) FROM taches").fetchone()[0]
            plancher = self.db.execute("SELECT COALESCE(MAX(CAST(valeur AS INTEGER)), 0) FROM meta WHERE cle='pub_plancher'").fetchone()[0]
        if max(maxi, plancher) < vu:  # un fait publié retiré (pub_plancher garde son numéro) n'est pas une restauration
            self.nouvelle_generation()
            C.ecrire_atomique(fichier, str(maxi))
            vu = maxi
        self.pub_vu, self.fichier_pub_vu = vu, fichier

    def noter_pub_vu(self, pub):
        with self.verrou:  # deux /validee en même temps n'écrivent pas le même fichier provisoire
            if pub > self.pub_vu:
                self.pub_vu = pub
                C.ecrire_atomique(self.fichier_pub_vu, str(pub))

    # --- volontaires ---
    def inviter(self, nom, role="tout"):
        """Nouvelle clé de confiance (invitation du propriétaire). Une clé qui existe déjà garde son rôle : « role » ne sert qu'à la première invitation."""
        if not re.fullmatch(r"[\w-]{1,40}", nom) or nom.startswith(PREFIXE_MEMBRE):  # « m- » : réservé aux inscriptions, jamais une clé remplacée
            raise ValueError("nom : lettres, chiffres et tirets seulement, sans commencer par « m- »")
        if role not in CHEMINS:
            raise ValueError("rôle : verifier, membre ou tout")
        cle = secrets.token_urlsafe(32)
        with self.ecrire() as db:
            db.execute("INSERT INTO volontaires(nom, empreinte, role) VALUES(?,?,?) ON CONFLICT(nom) DO UPDATE SET empreinte=excluded.empreinte, actif=1, "
                       "role=COALESCE(volontaires.role, excluded.role)", (nom, empreinte(cle), role))
        return cle  # seule son empreinte est gardée

    def retirer(self, nom, *, inactivite=False):
        with self.ecrire() as db:
            # -1 retire l'accès pour inactivité et conserve les avis déjà donnés.
            n = db.execute("UPDATE volontaires SET actif=? WHERE nom=?", (-1 if inactivite else 0, nom)).rowcount
            db.execute("UPDATE taches SET etat='a_faire', volontaire=NULL, jeton=NULL WHERE etat='en_cours' AND volontaire=?", (nom,))
            self.sortir_equipe(db, nom)  # sinon une nouvelle invitation sous le même nom verrait les faits de la maison
        return n

    def remettre(self, nom):
        """Rend l'accès retiré (la clé n'a jamais été effacée) : même rôle, donc jamais plus de droits. Le compteur d'inactivité repart de zéro. 0 si la clé est déjà active ou inconnue."""
        with self.ecrire() as db:
            n = db.execute("UPDATE volontaires SET actif=1 WHERE nom=? AND actif IN (0, -1)", (nom,)).rowcount
            db.execute("UPDATE inscrits SET travail_depuis=NULL WHERE nom=? AND ?", (nom, n))
        return n

    def membre(self, nom):
        """Clé inscrite automatiquement (m-…) : elle n'est pas « de confiance » ; les autres (invitations, vérificateur) le sont."""
        with self.verrou:
            return self.db.execute("SELECT 1 FROM inscrits WHERE nom=?", (nom,)).fetchone() is not None

    def qui(self, cle, maintenant=None):
        return self.authentifier(cle, maintenant)[0]

    def authentifier(self, cle, maintenant=None):
        """Rend (nom autorisé, accès retiré pour inactivité)."""
        if not cle:
            return None, False
        with self.verrou:
            t0 = time.time() if maintenant is None else maintenant
            v = self.db.execute(
                "SELECT v.nom, v.vu, v.actif, i.travail_depuis FROM volontaires v "
                "LEFT JOIN inscrits i ON i.nom=v.nom WHERE v.empreinte=? AND v.actif IN (1, -1)",
                (empreinte(cle),)).fetchone()
            if v is None:
                return None, False
            if v["actif"] == -1:
                return None, True
            debut = v["travail_depuis"]
            if debut is not None and t0 >= debut + INACTIVITE_S and not self.de_l_equipe(v["nom"]):  # machine de la maison : elle peut ne servir qu'à /prives
                self.retirer(v["nom"], inactivite=True)
                return None, True
            if t0 - (v["vu"] or 0) >= 60:  # « vu » au plus une fois par minute
                with self.ecrire() as db:
                    db.execute("UPDATE volontaires SET vu=? WHERE nom=?", (t0, v["nom"]))
            return v["nom"], False

    def compter_travail(self, nom, profil=None, maintenant=None):
        """Le compteur des 30 jours d'une clé inscrite démarre ici, côté serveur, dès qu'un travail compatible avec son profil existe,
        même si la clé ne fait que lire /validee. « profil » : celui que la clé annonce (/etat, /tache), gardé pour ses autres demandes ;
        sans profil connu, « complet ». Examiné une fois par minute et par clé."""
        t0 = time.time() if maintenant is None else maintenant
        if self.compte_verifie.get(nom, 0) > t0 - 60:
            return
        with self.verrou:
            if len(self.compte_verifie) > 50_000:
                self.compte_verifie.clear()
            self.compte_verifie[nom] = t0
            i = self.db.execute("SELECT travail_depuis, profil FROM inscrits WHERE nom=?", (nom,)).fetchone()
            if not i:
                return
            if profil and profil != i["profil"]:
                with self.ecrire() as db:
                    db.execute("UPDATE inscrits SET profil=? WHERE nom=?", (profil, nom))
            if i["travail_depuis"] is None and self.pour(nom, profil or i["profil"] or "complet", t0):
                with self.ecrire() as db:
                    self.noter_travail(db, nom, t0)

    def noter_travail(self, db, nom, quand):
        db.execute("UPDATE inscrits SET travail_depuis=? WHERE nom=? AND travail_depuis IS NULL", (quand, nom))

    def noter_aide(self, db, nom, quand):
        db.execute("UPDATE inscrits SET derniere_aide=?, travail_depuis=NULL WHERE nom=?", (quand, nom))

    def fait_valide(self, db, tache, quand):
        """Un fait proposé par une clé inscrite vient d'être validé : seulement alors, son auteur remet son compteur des 30 jours à zéro."""
        a = db.execute("SELECT auteur FROM proposes WHERE tache=? AND jour<>'import'", (tache,)).fetchone()
        if a:
            self.noter_aide(db, a["auteur"], quand)

    # --- tâches ---
    @staticmethod
    def preparer_fait(f):
        """(fait, clé de doublon) d'un fait proposé ou importé ; None s'il est privé, vide ou d'un type inconnu."""
        sujet, texte, genre = str(f.get("sujet") or "")[:120], str(f.get("texte") or "")[:2000], f.get("type")
        if C.prive(f) or not texte.strip() or genre not in C.TYPES - {"avis", "pub"}:
            return None
        fait = {"theme": qwen_verif.theme_propre(f.get("theme")), "sujet": sujet, "texte": texte, "type": genre}
        cle = hashlib.sha256("\n".join(qwen_verif.mot_pour_mot(fait)).encode()).hexdigest()
        if f.get("categorie") in A.NOMS:  # après la clé : la catégorie ne change pas le doublon
            fait["categorie"] = f["categorie"]
        return fait, cle

    def ajouter_fait(self, db, f):
        """Entrée d'un fait neuf : du code seul ou des cases de tableau sans phrase n'en font pas une tâche. Les faits déjà là ne sont pas retirés."""
        if C.fragment_seul(f.get("texte") or "") or (prep := self.preparer_fait(f)) is None:
            return None
        fait, cle = prep
        return db.execute("INSERT OR IGNORE INTO taches(cle, fait, source) VALUES(?,?,?)",
                          (cle, json.dumps(fait, ensure_ascii=False), json.dumps(f.get("source") or {}, ensure_ascii=False)))

    def meme_fait(self, db, fait, url):
        """La même phrase de la même page est déjà là, avec un sujet (ancien import : les PC n'en envoient plus) ou une autre ponctuation.
        Une phrase courte peut servir à deux réglages (« Valeur par défaut : 8 ») : le sujet compte alors, comme avant.
        Un fait encore à vérifier ne bloque que s'il a déjà un avis « pour » : sinon, la nouvelle proposition apporte sa preuve.
        « recu » et « a_relire_source » : sa preuve est déjà là, le chef va la relire."""
        nu = texte_nu(fait["texte"])
        return len(nu) >= MEME_TEXTE_MIN and bool(url) and (any(texte_nu(json.loads(t["fait"]).get("texte")) == nu for t in db.execute(
            "SELECT fait FROM taches WHERE json_extract(source, '$.url')=? AND (etat IN ('valide', 'recu', 'a_relire_source', 'equipe') "
            "OR etat IN ('a_faire', 'en_cours') AND EXISTS(SELECT 1 FROM avis WHERE tache=taches.id AND sens='pour'))", (url,))) or self.deja_sur_ce_site(db, nu, url))

    def deja_sur_ce_site(self, db, nu, url):
        """Une documentation a souvent deux adresses pour une page (« /mcp » et « /mcp-servers ») : la phrase déjà validée n'y entre pas deux fois (environ 100 sur 11 500 le 01/01/2027).
        Jamais sur un wiki : deux pages y parlent de deux objets, avec parfois la même phrase.
        shortcut: lit tous les faits validés du site qui ont les mots de la phrase dans cet ordre ; un index sur la phrase si la base dépasse 100 000 faits."""
        lieu = C.lieu(url)
        mots = [m for m in re.findall(r"[a-z0-9]+", nu) if len(m) >= 4][:8]  # huit mots suffisent : seules les phrases jumelles sont relues, l'envoi se fait sous le verrou
        return len(mots) >= 4 and bool(lieu) and "wiki" not in lieu and se_comprend_seule(nu) and any(
            C.lieu(t["u"] or "") == lieu and texte_nu(json.loads(t["fait"]).get("texte")) == nu for t in db.execute(
                "SELECT fait, json_extract(source, '$.url') AS u FROM taches WHERE etat='valide' AND json_extract(fait, '$.texte') LIKE ? AND source LIKE ?", (f"%{'%'.join(mots)}%", f"%{lieu.split('/')[0]}%")))

    def importer_relu(self, faits, publier=None):
        """Importation de la commande « importer » (propriétaire) : chaque fait passe le contrôle de /proposer (fait_importable), puis entre en QUARANTAINE (« a_relire_source », auteur « import ») :
        le chef relit lui-même chaque page et y retrouve la citation avant tout prêt (/tache) ou publication, comme pour une proposition. Le fait est reconstruit des seuls champs autorisés (texte = morceau de la citation, type, source = adresse canonique) : thème, sujet et catégorie locaux sont retirés.
        Rend (ajoutés, refusés)."""
        bons = [(f, ok) for f in faits if (ok := fait_importable(f, publier))]
        if bons:
            self.inviter("import")  # l'auteur des imports : une clé de confiance dont personne n'a la clé
        n = 0
        with self.ecrire() as db:
            for f, (src, rep) in bons:
                ajout = self.ajouter_fait(db, {"texte": f.get("texte"), "type": f.get("type"), "source": src})
                if ajout is not None and ajout.rowcount:
                    db.execute("INSERT INTO proposes VALUES(?,?,'import')", (ajout.lastrowid, "import"))
                    db.execute("UPDATE taches SET etat='a_relire_source', volontaire='import', reponse=? WHERE id=?", (json.dumps(rep, ensure_ascii=False), ajout.lastrowid))
                    n += 1
        return n, len(faits) - len(bons)

    def proposer(self, nom, faits, resultats=None, ids=None, modele=None):
        """Faits envoyés par un volontaire (il les a vus et acceptés) : ajoutés à la file, jamais donnés à lui-même.
        Rend le nombre ajouté ; un doublon ou un texte avec une donnée privée est sauté.
        « resultats » (liste) reçoit un mot par fait, dans l'ordre : ajoute, doublon, refuse (définitifs) ou quota (à renvoyer demain).
        « ids » (liste) reçoit, dans le même ordre, l'« id » du fait quand il est acquitté (résultat définitif) : une chaîne simple et courte posée par le PC ;
        None si le fait n'en porte pas, si elle est invalide (ignorée) (un fait en « quota » garde son id : le PC le voit et le garde pour plus tard)."""
        jour = time.strftime("%Y-%m-%d")
        n = 0
        res = resultats if resultats is not None else []
        debut = len(res)
        bornes = [fait_borne(f) for f in faits]  # tailles et données privées : hors verrou
        with self.ecrire() as db:
            self.expirer(db)
            deja = db.execute("SELECT COUNT(*) FROM proposes WHERE auteur=? AND jour=?", (nom, jour)).fetchone()[0]
            maintenant = time.time()
            maison = db.execute("SELECT 1 FROM meta WHERE cle=?", (f"equipe:{nom}",)).fetchone() is not None  # machine du propriétaire (commande « equipe ») : ni essai de 7 jours, ni plafonds des membres ; comme une clé de confiance, elle ne compte pas non plus dans leurs places
            neuve = not maison and db.execute("SELECT 1 FROM inscrits WHERE nom=? AND quand>?", (nom, maintenant - AGE_NEUVE_S)).fetchone() is not None and nom not in self.limites()
            place = max(0, self.limites().get(nom, PROPOSES_NEUVE_PAR_JOUR if neuve else PROPOSES_PAR_JOUR) - deja)  # clé neuve : moins d'envois les 7 premiers jours
            libre = shutil.disk_usage(self.dossier).free
            membre = db.execute("SELECT 1 FROM inscrits WHERE nom=?", (nom,)).fetchone() is not None
            if libre < DISQUE_LIBRE_MIN or (membre and libre < DISQUE_LIBRE_MEMBRES_MIN):
                place = 0  # disque presque plein : rien n'entre (les membres dès 2 Go, la confiance dès 500 Mo), le PC renverra plus tard
            elif membre and not maison:  # la file des membres a un plafond ; celle de confiance, non (capacité réservée)
                attente = db.execute(FILE_MEMBRES).fetchone()[0]
                chez_groupe = db.execute(f"{FILE_MEMBRES} AND i.groupe=?", (self.groupe(db, nom),)).fetchone()[0]
                # file pleine (5 000) : un groupe absent de la file entre encore (5 places au plus), dans la réserve (6 000 au plus) ; un groupe n'occupe jamais plus de 250 places
                absent = PROPOSITIONS_PETIT_GROUPE if chez_groupe == 0 else 0  # la réserve est pour les groupes absents de la file
                libres = max(PROPOSITIONS_EN_ATTENTE_MAX - attente, min(PROPOSITIONS_EN_ATTENTE_MAX + PROPOSITIONS_RESERVE - attente, absent))
                place = min(place, max(0, libres), max(0, PROPOSITIONS_GROUPE_MAX - chez_groupe))
            attente_cle, attente_groupe = self.preuves_en_attente(db, nom)
            cle_max, groupe_max = (PREUVES_ATTENTE_MEMBRE, PREUVES_ATTENTE_GROUPE) if membre and not maison else (PREUVES_ATTENTE_CONFIANCE, PREUVES_ATTENTE_CONFIANCE)
            for i, f in enumerate(faits):
                if i >= place:
                    res.append("quota")
                    continue
                if bornes[i] is None:
                    res.append("refuse")
                    continue
                src, r = bornes[i]
                if (membre and not src.get("url")) or not r:
                    res.append("refuse")  # un membre donne l'adresse de sa source ; pour TOUTES les clés : jamais de fait sans preuve de page (citation publique seule), même avec une vidéo YouTube
                    continue
                if (r or src.get("url")) and (attente_cle >= cle_max or attente_groupe >= groupe_max):
                    res.append("quota")  # trop de choses à relire pour cette clé ou ce réseau : le fait repart plus tard, avec sa preuve
                    continue
                r = {**r, "petit": self.est_petit(db, nom, modele)}  # la preuve jointe vient-elle du petit modèle ? (son avis ne validera jamais seul, même celui du propriétaire)
                neuf = {k: f.get(k) for k in ("theme", "sujet", "texte", "type", "categorie")} | {"source": src}
                prep = None if C.fragment_seul(f.get("texte") or "") else self.preparer_fait(neuf)
                # un refus du chef (fait vidé) ne bloque pas pour toujours : la même proposition, avec sa preuve (relue ensuite par le chef), reprend sa place
                ancien = prep and db.execute("SELECT id FROM taches WHERE cle=? AND ((etat='refuse' AND fait='{}') OR etat='expire')", (prep[1],)).fetchone()  # refus du chef ou fait expiré
                if ancien:
                    tid = ancien["id"]
                    db.execute("DELETE FROM proposes WHERE tache=?", (tid,))
                    for tab in ("avis", "prises", "votes_site"):  # la nouvelle preuve repart de zéro : ni anciens avis, ni anciennes prises
                        db.execute(f"DELETE FROM {tab} WHERE tache=?", (tid,))
                    db.execute("DELETE FROM refus WHERE tache=? AND raison NOT LIKE 'citation absente|%'", (tid,))  # les citations absentes restent : elles comptent pour la fraude
                    db.execute("UPDATE taches SET etat='a_faire', fait=?, source=?, resultat=NULL, volontaire=NULL, jeton=NULL, echeance=NULL, essais=0, reponse=NULL, controles=0, controle_apres=0 WHERE id=?",
                               (json.dumps(prep[0], ensure_ascii=False), json.dumps(src, ensure_ascii=False), tid))
                else:
                    ajout = None if prep and not C.lien_youtube(src.get("url") or "") and self.meme_fait(db, prep[0], src.get("url")) else self.ajouter_fait(db, neuf) if prep else None
                    tid = ajout.lastrowid if ajout is not None and ajout.rowcount else None
                res.append("refuse" if prep is None else "ajoute" if tid else "doublon")
                if tid:
                    db.execute("INSERT INTO proposes VALUES(?,?,?)", (tid, nom, jour))
                    if pages_a_relire(src, r):  # jamais donné à personne ni publié avant que le chef ait relu lui-même la source et chaque page (relire_source), vidéos et clés de confiance comprises
                        db.execute("UPDATE taches SET etat='a_relire_source', volontaire=?, reponse=? WHERE id=?",
                                   (nom, json.dumps(r, ensure_ascii=False) if r else None, tid))
                        attente_cle, attente_groupe = attente_cle + 1, attente_groupe + 1
                    elif r:  # contrôlée ensuite par la boucle du chef, comme une réponse reçue
                        db.execute("UPDATE taches SET etat='recu', volontaire=?, reponse=? WHERE id=?", (nom, json.dumps(r, ensure_ascii=False), tid))
                        attente_cle, attente_groupe = attente_cle + 1, attente_groupe + 1
                    n += 1
        if ids is not None:
            ids.extend(f["id"] if isinstance(f, dict) and isinstance(f.get("id"), str) and re.fullmatch(r"[\w.:-]{1,64}", f["id"]) else None
                       for f, r in zip(faits, res[debut:]))
        return n  # le compteur des 30 jours ne bouge qu'une fois le fait validé (fait_valide)

    def rapport(self, nom, texte, maintenant=None):
        """Garde le rapport d'un PC, nettoyé une seconde fois. Rend son numéro, ou None si la limite du jour est atteinte."""
        if not isinstance(texte, str) or not texte.strip() or len(texte) > RAPPORT_MAX:
            raise ValueError("rapport")
        texte = PRIVE.sub("…", re.sub(r"[^\S\n]|[\x00-\x09\x0b-\x1f\x7f-\x9f]", " ", texte))
        t0 = maintenant or time.time()
        with self.ecrire() as db:
            # l'id ne recule jamais (AUTOINCREMENT) : les rapports effacés par RAPPORTS_GARDES comptent quand même, dans meta
            cle = "rapports_jour"
            jour = time.strftime("%Y-%m-%d", time.gmtime(t0))
            r = db.execute("SELECT valeur FROM meta WHERE cle=?", (cle,)).fetchone()
            vus = json.loads(r["valeur"]) if r else {}
            vus = vus if vus.get("jour") == jour else {"jour": jour, "n": {}}
            if vus["n"].get(nom, 0) >= RAPPORTS_PAR_JOUR:
                return None
            vus["n"][nom] = vus["n"].get(nom, 0) + 1
            db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (cle, json.dumps(vus)))
            id_ = db.execute("INSERT INTO rapports(nom, quand, texte) VALUES(?,?,?)", (nom, t0, texte)).lastrowid
            db.execute("DELETE FROM rapports WHERE nom=? AND id NOT IN (SELECT id FROM rapports WHERE nom=? ORDER BY id DESC LIMIT ?)", (nom, nom, RAPPORTS_GARDES))
            db.execute("DELETE FROM rapports WHERE id NOT IN (SELECT id FROM rapports ORDER BY id DESC LIMIT ?)", (RAPPORTS_TOTAL,))
        return id_

    def expirer(self, db=None, maintenant=None):
        """Les propositions de membres que personne n'a traitées depuis PROPOSITION_VIE_JOURS passent à « expire » : gardées, plus données ni publiées.
        shortcut: le même fait expiré reproposé reste un « doublon » (un refus du chef ou un fait expiré reproposé avec une preuve reprend sa place, voir proposer) ; à rouvrir si cela gêne. Rend le nombre expiré."""
        if db is None:
            with self.ecrire() as db:
                return self.expirer(db, maintenant)
        t0 = maintenant or time.time()
        db.execute("DELETE FROM rapports WHERE quand<?", (t0 - RAPPORT_VIE_JOURS * 86400,))
        vieux_jour = time.strftime("%Y-%m-%d", time.localtime(t0 - mesures.JOURS_GARDES * 86400))
        db.execute("DELETE FROM mesures WHERE jour<?", (vieux_jour,))
        db.execute("DELETE FROM alertes WHERE jour<?", (vieux_jour,))
        db.execute("DELETE FROM pcs WHERE quand<?", (t0 - mesures.JOURS_GARDES * 86400,))
        jour = lambda jours: time.strftime("%Y-%m-%d", time.gmtime(t0 - jours * 86400))  # noqa: E731
        # seul l'avis d'une clé DE CONFIANCE (pas inscrite) autre que l'auteur retarde l'expiration : deux clés membres ne se protègent pas l'une l'autre ;
        # « sans_preuve » (personne n'a trouvé de preuve) expire toujours : sinon ces faits occuperaient les places des membres pour toujours
        n = db.execute(f"UPDATE taches SET etat='expire', volontaire=NULL, jeton=NULL, reponse=NULL WHERE etat IN {ATTENTE_MEMBRE} AND COALESCE(reponse, '') NOT LIKE '%\"republier\": true%' AND id IN "
                       "(SELECT p.tache FROM proposes p JOIN inscrits i ON i.nom=p.auteur WHERE p.jour<?) AND (etat='sans_preuve' OR id NOT IN "
                       "(SELECT a.tache FROM avis a JOIN proposes p ON p.tache=a.tache WHERE a.volontaire<>p.auteur AND a.volontaire NOT IN (SELECT nom FROM inscrits)))",
                       (jour(PROPOSITION_VIE_JOURS),)).rowcount
        # échéance maximale : plus aucun avis ne protège, même de confiance (sinon des avis « sans » gardent les places des membres pour toujours) ;
        # file à 5 000 ou plus (saturation, le seuil où /proposer bloque) : 7 jours au lieu de 60, pour que les places reviennent vite
        pleine = db.execute(FILE_MEMBRES).fetchone()[0] >= PROPOSITIONS_EN_ATTENTE_MAX  # même seuil que le blocage de /proposer
        n += db.execute(f"UPDATE taches SET etat='expire', volontaire=NULL, jeton=NULL, reponse=NULL WHERE etat IN {ATTENTE_MEMBRE} AND COALESCE(reponse, '') NOT LIKE '%\"republier\": true%' AND id IN "
                        "(SELECT p.tache FROM proposes p JOIN inscrits i ON i.nom=p.auteur WHERE p.jour<?)",
                        (jour(PROPOSITION_VIE_SATUREE_JOURS if pleine else PROPOSITION_VIE_MAX_JOURS),)).rowcount
        # expirée depuis plus de PURGE_JOURS (30 jours de vie + 60) : le contenu part, la ligne reste (cle : le même fait reproposé est un doublon)
        vieux = ("etat='expire' AND fait<>'{}' AND id IN (SELECT p.tache FROM proposes p WHERE p.jour<?)", (jour(PROPOSITION_VIE_JOURS + PURGE_JOURS),))
        db.execute("DELETE FROM refus WHERE quand<?", (t0 - (PROPOSITION_VIE_JOURS + PURGE_JOURS) * 86400,))  # un motif de refus part à 90 jours, quel que soit l'état du fait
        for tab in ("avis", "votes_site", "refus"):  # refus : motifs et adresses lues ; avis : notes et citations
            db.execute(f"DELETE FROM {tab} WHERE tache IN (SELECT id FROM taches WHERE {vieux[0]})", vieux[1])
        db.execute(f"UPDATE taches SET fait='{{}}', source='{{}}', resultat=NULL, reponse=NULL WHERE {vieux[0]}", vieux[1])
        return n

    def groupe(self, db, nom):
        """Groupe réseau d'une clé : celui de son inscription (empreinte salée) ; une invitation du propriétaire est seule dans son groupe."""
        r = db.execute("SELECT groupe FROM inscrits WHERE nom=?", (nom,)).fetchone()
        return r["groupe"] if r and r["groupe"] else "k:" + nom

    def preuves_en_attente(self, db, nom):
        """(pour cette clé, pour son groupe réseau) : réponses encore à relire. Elles viennent toutes de /proposer : /reponse n'en tient qu'une."""
        cle = db.execute("SELECT COUNT(*) FROM taches WHERE etat IN ('recu','a_relire_source') AND volontaire=?", (nom,)).fetchone()[0]
        g = self.groupe(db, nom)
        if g.startswith("k:"):
            return cle, cle
        return cle, db.execute("SELECT COUNT(*) FROM taches t JOIN inscrits i ON i.nom=t.volontaire "
                                                  f"WHERE t.etat IN ('recu','a_relire_source') AND {HORS_EQUIPE} AND i.groupe=?", (g,)).fetchone()[0]

    def limites(self):
        """Envois par jour accordés à certains volontaires au-delà de PROPOSES_PAR_JOUR (limites.json, écrit par « limite NOM N »)."""
        try:
            l = json.loads((self.dossier / "limites.json").read_text(encoding="utf-8"))
            return {k: v for k, v in l.items() if isinstance(k, str) and type(v) is int and v >= 0}
        except (OSError, ValueError, AttributeError):
            return {}

    def migrer_roles(self, db):
        """Bases d'avant : le rôle de chaque clé entre dans la base. roles.json (ancien format) ne sert plus qu'à cet import :
        le rôle qu'il donne ; sinon « membre » pour une clé inscrite (m-…), et « verifier » (le moindre privilège) pour toute autre clé : jamais « tout » en silence.
        Chaque clé qui reçoit « verifier » faute de rôle est écrite dans le journal, avec la commande qui lui donne « tout ».
        Un roles.json illisible arrête le démarrage : mieux vaut un chef éteint qu'une clé de vérification qui devient « tout »."""
        sans = db.execute("SELECT nom FROM volontaires WHERE role IS NULL").fetchall()
        if not sans:
            return
        anciens, f = {}, self.dossier / "roles.json"
        if f.exists():
            anciens = json.loads(f.read_text(encoding="utf-8"))
            if not isinstance(anciens, dict) or not all(isinstance(k, str) and v in CHEMINS for k, v in anciens.items()):
                raise ValueError("roles.json invalide : à réparer avant le démarrage")
        inscrits = {r["nom"] for r in db.execute("SELECT nom FROM inscrits")}
        for r in sans:
            nom = r["nom"]
            role = anciens.get(nom) or ("membre" if nom in inscrits else "verifier")
            if nom not in anciens and nom not in inscrits:
                print(f"rôle : la clé « {nom} » n'avait pas de rôle et n'est pas dans roles.json : elle reçoit « verifier » (vérifier seulement). "
                      f"Pour lui donner toutes les routes : chef.py {self.dossier} role {nom} tout", file=sys.stderr, flush=True)
            db.execute("UPDATE volontaires SET role=? WHERE nom=?", (role, nom))

    def migrer_relecture(self, db):
        """Deux passages, chacun une seule fois (meta « relecture_membres », puis « relecture_toutes ») : les propositions déjà là, pas encore publiées, repassent par la relecture du chef
        (source, preuves, vidéo). Premier passage : celles des membres (a_faire, recu, en_cours). Second : celles de TOUTES les clés, invitations comprises, y compris les lignes « equipe ».
        La preuve est reprise de l'avis de l'auteur ; un membre sans adresse de source, ou n'importe quelle clé sans preuve de page (même avec une vidéo), est refusé et vidé (aucun fait diffusé sans source)."""
        for cle, etats, tous in (("relecture_membres", ("a_faire", "recu", "en_cours"), False), ("relecture_toutes", ("a_faire", "recu", "en_cours", "equipe"), True),
                                 ("relecture_citation", ("a_faire", "recu", "en_cours", "equipe", "a_relire_source"), True)):  # le 3e : règle « citation publique seule » (texte reconstruit)
            if db.execute("SELECT 1 FROM meta WHERE cle=?", (cle,)).fetchone():
                continue
            db.execute("INSERT INTO meta VALUES(?, '1')", (cle,))
            lignes = db.execute("SELECT t.id, t.fait, t.source, t.reponse, p.auteur, i.nom IS NOT NULL AS membre FROM taches t JOIN proposes p ON p.tache=t.id "
                                "LEFT JOIN inscrits i ON i.nom=p.auteur "
                                f"WHERE t.etat IN ({','.join('?' * len(etats))}) AND p.jour<>'import'" + ("" if tous else " AND i.nom IS NOT NULL")
                                + (" AND t.pub IS NULL" if tous else ""), etats).fetchall()
            for t in lignes:
                reponse = t["reponse"]
                if not reponse:
                    a = db.execute("SELECT confs FROM avis WHERE tache=? AND volontaire=?", (t["id"], t["auteur"])).fetchone()
                    preuves = [{"url": c[0], "citation": m.group(1)} for c in (json.loads(a["confs"]) if a else []) if (m := re.search(r"« (.*) »", str(c[2]), re.S))]
                    reponse = json.dumps({"preuves": preuves, "conflit": False, "code": "confirme"}, ensure_ascii=False) if preuves else None
                src = source_propre(json.loads(t["source"]))
                if reponse:  # une vidéo n'est jamais une preuve
                    brut = json.loads(reponse)
                    brut["preuves"] = [p for p in brut["preuves"] if not C.lien_youtube(p["url"])]
                    reponse = json.dumps(brut, ensure_ascii=False) if brut["preuves"] else None
                if any(u and not C.domaine_public_connu(u) for u in [src.get("url"), *(p["url"] for p in (json.loads(reponse)["preuves"] if reponse else []))]):
                    db.execute("UPDATE taches SET etat='refuse', fait='{}', source='{}', reponse=NULL, volontaire=NULL, jeton=NULL, resultat=? WHERE id=?",
                               (json.dumps({"motif": "site non reconnu"}), t["id"]))
                elif (t["membre"] and not src.get("url")) or not reponse:
                    db.execute("UPDATE taches SET etat='refuse', fait='{}', source='{}', reponse=NULL, volontaire=NULL, jeton=NULL, resultat=? WHERE id=?",
                               (json.dumps({"motif": "citation absente" if src.get("url") else "source absente"}), t["id"]))
                elif pages_a_relire(src, json.loads(reponse) if reponse else None):
                    # le texte partagé est celui de la citation : l'ancien texte (avec son contexte local) n'est gardé que s'il en est un morceau exact, sinon c'est la citation elle-même
                    preuves = json.loads(reponse)["preuves"]
                    ancien = json.loads(t["fait"])
                    texte = ancien.get("texte") if any(texte_dans_citation(ancien.get("texte"), p["citation"]) for p in preuves) else preuves[0]["citation"]
                    prep = self.preparer_fait({"texte": texte, "type": ancien.get("type")})
                    if prep is None or db.execute("SELECT 1 FROM taches WHERE cle=? AND id<>?", (prep[1], t["id"])).fetchone():
                        db.execute("UPDATE taches SET etat='refuse', fait='{}', source='{}', reponse=NULL, volontaire=NULL, jeton=NULL, resultat=? WHERE id=?",
                                   (json.dumps({"motif": "texte refuse"}), t["id"]))
                        continue
                    db.execute("UPDATE taches SET etat='a_relire_source', volontaire=?, jeton=NULL, reponse=?, fait=?, cle=?, source=?, controles=0, controle_apres=0 WHERE id=?",
                               (t["auteur"], reponse, json.dumps(prep[0], ensure_ascii=False), prep[1], json.dumps(src, ensure_ascii=False), t["id"]))  # la source ne garde que son adresse

    def migrer_index(self, db):
        """Index des requêtes critiques (IF NOT EXISTS : la première ouverture les crée, les suivantes ne font rien). /validee (état + numéro de publication) et MAX(pub) n'ont plus de tri ni de parcours complet ;
        le numéro de publication est UNIQUE si les données le permettent (deux faits avec le même numéro : l'index unique est sauté et signalé, le reste est créé)."""
        for ligne in ("taches_etat_pub ON taches(etat, pub)", "taches_etat_echeance ON taches(etat, echeance)", "taches_etat_volontaire ON taches(etat, volontaire)",
                      "prises_volontaire ON prises(volontaire)", "avis_volontaire ON avis(volontaire)", "proposes_auteur ON proposes(auteur, jour)", "refus_volontaire ON refus(volontaire)",
                      "taches_page ON taches(json_extract(source, '$.url'))"):  # meme_fait : une page, pas toute la base
            db.execute(f"CREATE INDEX IF NOT EXISTS {ligne}")
        if db.execute("SELECT 1 FROM taches WHERE pub IS NOT NULL GROUP BY pub HAVING COUNT(*)>1 LIMIT 1").fetchone():
            print("ATTENTION : deux faits portent le même numéro de publication, index unique non créé", file=sys.stderr)
        else:
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS taches_pub_unique ON taches(pub)")  # NULL multiples permis ; sert aussi à MAX(pub)

    def migrer_urls(self, db):
        """Une seule fois (meta « urls_canoniques_v3 ») : les anciennes propositions de membres sont servies avec des adresses RECONSTRUITES (url_canonique : minutage retiré, wiki réduit à son titre,
        ancienne version refusée) : source, preuves de la réponse en attente, preuves des avis, résultat publié. Une adresse qui ne peut pas être reconstruite est retirée : la preuve (avis), ou le fait entier
        s'il n'a plus de source ni de preuve valable (vidé, numéro de publication jamais réutilisé, nouvelle génération si un fait publié change). Une preuve d'avis dont la CITATION porte un lien
        qui n'est pas déjà sous sa forme publique est retirée aussi : elle reviendrait dans la note publiée sans avoir été relue."""
        if db.execute("SELECT 1 FROM meta WHERE cle='urls_canoniques_v3'").fetchone():
            return
        db.execute("INSERT INTO meta VALUES('urls_canoniques_v3', '1')")
        publie = False
        for t in db.execute("SELECT id, etat, source, reponse, resultat, pub FROM taches WHERE etat NOT IN ('refuse','expire') AND fait<>'{}' "
                            "AND id IN (SELECT tache FROM proposes WHERE jour<>'import')").fetchall():
            src, rep = json.loads(t["source"] or "{}"), json.loads(t["reponse"]) if t["reponse"] else None
            res = json.loads(t["resultat"]) if t["resultat"] else None
            mauvais = changement = False
            if isinstance(src, dict) and src.get("url"):
                n = url_canonique(src["url"])
                mauvais, changement = n is None, changement or (n is not None and n != src["url"])
                src = {**src, "url": n or src["url"]}
            if rep and rep.get("preuves"):
                gardees = [{**p, "url": n} for p in rep["preuves"] if (n := url_canonique(p["url"]))]
                changement = changement or gardees != rep["preuves"]
                rep = {**rep, "preuves": gardees}
                mauvais = mauvais or (not gardees and t["etat"] in ("a_relire_source", "recu"))
            if res:
                u = (res.get("source") or {}).get("url")
                if u:
                    n = url_canonique(u)
                    mauvais, changement = mauvais or n is None, changement or (n is not None and n != u)
                    res = {**res, "source": {**res["source"], "url": n or u}}
                if res.get("preuve"):
                    n = url_canonique(res["preuve"])
                    mauvais, changement = mauvais or n is None, changement or (n is not None and n != res["preuve"])
                    res = {**res, "preuve": n or res["preuve"]}
                changement = changement or not liens_propres(json.dumps(res, ensure_ascii=False))  # note et tout champ libre : une ancienne adresse non reconstruite
            if mauvais:
                if t["pub"]:
                    db.execute("INSERT INTO meta VALUES('pub_plancher', ?) ON CONFLICT(cle) DO UPDATE SET valeur=MAX(CAST(valeur AS INTEGER), CAST(excluded.valeur AS INTEGER))", (str(t["pub"]),))
                db.execute("UPDATE taches SET etat='refuse', fait='{}', source='{}', reponse=NULL, resultat=?, volontaire=NULL, jeton=NULL, pub=NULL WHERE id=?",
                           (json.dumps({"motif": "adresse refusee"}), t["id"]))
                db.execute("DELETE FROM avis WHERE tache=?", (t["id"],))
                publie = publie or t["etat"] == "valide"
                continue
            for a in db.execute("SELECT volontaire, confs FROM avis WHERE tache=?", (t["id"],)).fetchall():  # une preuve dont l'adresse ne se reconstruit pas n'est plus montrée
                confs = json.loads(a["confs"])
                neuves = [[n, *c[1:]] for c in confs if (n := url_canonique(c[0])) and liens_propres(citation_de(c))]
                if neuves != confs:
                    db.execute("UPDATE avis SET confs=? WHERE tache=? AND volontaire=?", (json.dumps(neuves, ensure_ascii=False), t["id"], a["volontaire"]))
                    changement = True
            if changement and t["etat"] == "valide":
                # retiré PROVISOIREMENT : le résultat (note comprise) est vidé et refait par la relecture des seules preuves de l'auteur (adresses reconstruites)
                preuves = [{"url": c[0], "citation": citation_de(c)} for a in db.execute("SELECT a.confs FROM avis a JOIN proposes p ON p.tache=a.tache AND p.auteur=a.volontaire WHERE a.tache=? AND a.sens='pour'", (t["id"],)).fetchall()
                           for c in json.loads(a["confs"]) if citation_de(c)]
                auteur = db.execute("SELECT auteur FROM proposes WHERE tache=? AND jour<>'import' ORDER BY rowid LIMIT 1", (t["id"],)).fetchone()
                db.execute("UPDATE taches SET etat='a_relire_source', source=?, volontaire=?, reponse=?, resultat=NULL, controles=0, controle_apres=0 WHERE id=?",
                           (json.dumps(src, ensure_ascii=False), auteur["auteur"], json.dumps({"preuves": preuves, "republier": True}, ensure_ascii=False), t["id"]))
                publie = True
            elif changement:
                db.execute("UPDATE taches SET source=?, reponse=?, resultat=NULL WHERE id=?", (json.dumps(src, ensure_ascii=False), json.dumps(rep, ensure_ascii=False) if rep else None, t["id"]))
        if publie:
            db.execute("INSERT INTO meta VALUES('generation', ?) ON CONFLICT(cle) DO UPDATE SET valeur=excluded.valeur", (secrets.token_hex(8),))
            self.signaler_retrait()

    def retirer_publiees(self, db):
        """Une seule fois (meta « relecture_publiees_v2 ») : les faits déjà PUBLIÉS qui viennent d'une proposition sont recontrôlés avec les règles d'aujourd'hui (sites connus, pas de vidéo comme preuve,
        texte = morceau exact d'une citation de preuve). Ceux qui échouent sont retirés (vidés, numéro jamais réutilisé). Ceux qui passent ce contrôle statique ne restent pas servis : ils
        sont retirés PROVISOIREMENT (« a_relire_source », drapeau « republier ») jusqu'à ce que le chef relise pour de bon chaque page (publication, citation exacte) ; la page encore bonne les
        remet en ligne, sinon ils sont retirés. Une nouvelle génération fait relire la base aux PC."""
        if db.execute("SELECT 1 FROM meta WHERE cle='relecture_publiees_v2'").fetchone():
            return
        db.execute("INSERT INTO meta VALUES('relecture_publiees_v2', '1')")
        retirees = refaites = 0
        for t in db.execute("SELECT t.id, t.fait, t.source, t.resultat, t.pub FROM taches t JOIN proposes p ON p.tache=t.id WHERE t.etat='valide' AND p.jour<>'import'").fetchall():
            confs = [c for a in db.execute("SELECT confs FROM avis WHERE tache=? AND sens='pour'", (t["id"],)).fetchall() for c in json.loads(a["confs"])]
            texte = (json.loads(t["resultat"] or "{}").get("texte")) or json.loads(t["fait"]).get("texte")
            urls = [source_propre(json.loads(t["source"])).get("url"), *(c[0] for c in confs)]
            if (all(u and C.domaine_public_connu(u) for u in urls[1:]) and (not urls[0] or C.domaine_public_connu(urls[0])) and not any(u and C.lien_youtube(u) for u in urls[1:])
                    and any(texte_dans_citation(texte, citation_de(c)) for c in confs)):
                # ligne gardée : refaite à neuf (fait sans contexte local, source réduite à son adresse, résultat recalculé), jamais recopiée telle quelle
                prep = self.preparer_fait({"texte": texte, "type": json.loads(t["fait"]).get("type")})
                if prep and not db.execute("SELECT 1 FROM taches WHERE cle=? AND id<>?", (prep[1], t["id"])).fetchone():
                    src = source_propre(json.loads(t["source"]))
                    fin = conclusion(prep[0], src, self.retenus(self.avis(t["id"]), prep[0]))
                    db.execute("UPDATE taches SET fait=?, cle=?, source=?, resultat=? WHERE id=?",
                               (json.dumps(prep[0], ensure_ascii=False), prep[1], json.dumps(src, ensure_ascii=False), json.dumps(fin, ensure_ascii=False), t["id"]))
                    preuves, vues = [], set()
                    pour_auteur = [c for a in db.execute("SELECT a.confs FROM avis a JOIN proposes p ON p.tache=a.tache AND p.auteur=a.volontaire WHERE a.tache=? AND a.sens='pour'", (t["id"],)).fetchall() for c in json.loads(a["confs"])]
                    for c in pour_auteur:  # les pages que le chef relit : celles de la proposition (les preuves des clés de confiance ont déjà été relues par controler)
                        if adresse_exacte(c[0]) not in vues and citation_de(c):
                            vues.add(adresse_exacte(c[0]))
                            preuves.append({"url": c[0], "citation": citation_de(c)})
                    auteur = db.execute("SELECT auteur FROM proposes WHERE tache=? AND jour<>'import' ORDER BY rowid LIMIT 1", (t["id"],)).fetchone()
                    db.execute("UPDATE taches SET etat='a_relire_source', volontaire=?, reponse=?, controles=0, controle_apres=0 WHERE id=?",
                               (auteur["auteur"], json.dumps({"preuves": preuves, "republier": True}, ensure_ascii=False), t["id"]))  # retirée du service jusqu'à la relecture réelle
                    refaites += 1
                    continue
            if t["pub"]:  # son numéro a peut-être été servi : aucun fait ne le reprendra
                db.execute("INSERT INTO meta VALUES('pub_plancher', ?) ON CONFLICT(cle) DO UPDATE SET valeur=MAX(CAST(valeur AS INTEGER), CAST(excluded.valeur AS INTEGER))", (str(t["pub"]),))
            db.execute("UPDATE taches SET etat='refuse', fait='{}', source='{}', reponse=NULL, resultat=?, volontaire=NULL, jeton=NULL, pub=NULL WHERE id=?",
                       (json.dumps({"motif": "publication retiree"}), t["id"]))
            db.execute("DELETE FROM avis WHERE tache=?", (t["id"],))
            retirees += 1
        if retirees or refaites:
            db.execute("INSERT INTO meta VALUES('generation', ?) ON CONFLICT(cle) DO UPDATE SET valeur=excluded.valeur", (secrets.token_hex(8),))  # les PC relisent tout : le retrait les atteint
            self.signaler_retrait()

    def invalider_contre_confirmant(self, db):
        """Une seule fois (meta « contre_confirmant_v2 ») : un ancien « contre » de confiance est supprimé si toutes ses citations REPRENNENT le fait mot pour mot (l'ancien PC envoyait la même
        citation dans les deux cas : c'était une confirmation) ou si sa provenance est incertaine (note autre que le code « contredit » que seul `controler` pose : avis d'avant la relecture des
        contradictions). Une négation qui reprend les chiffres ou la commande du fait, posée par `controler`, reste. Le fait est rejugé (retour en file automatique s'il n'attendait l'équipe que pour lui)."""
        if db.execute("SELECT 1 FROM meta WHERE cle='contre_confirmant_v2'").fetchone():
            return
        db.execute("INSERT INTO meta VALUES('contre_confirmant_v2', '1')")
        for t in db.execute("SELECT id, fait, etat FROM taches WHERE id IN (SELECT tache FROM avis WHERE sens='contre')").fetchall():
            fait, touche = json.loads(t["fait"]), False
            for a in db.execute("SELECT volontaire, confs, note FROM avis WHERE tache=? AND sens='contre' AND volontaire NOT IN (SELECT nom FROM inscrits)", (t["id"],)).fetchall():
                confs = json.loads(a["confs"])
                if a["note"] != "contredit" or all(citation_egale_fait(fait.get("texte"), citation_de(c)) for c in confs):
                    db.execute("DELETE FROM avis WHERE tache=? AND volontaire=?", (t["id"], a["volontaire"]))
                    touche = True
            if touche and t["etat"] == "equipe" and self.juger(self.avis(t["id"]), fait) == "a_faire":
                self.remettre_en_file(db, t["id"])

    def docs_a_relire(self):
        """{page: [numéros]} des faits d'avant la règle « phrase exacte de la doc de l'éditeur » qui attendent une deuxième preuve : leur page doit être relue pour savoir si la phrase est entière."""
        pages = {}
        with self.verrou:
            lignes = self.db.execute("SELECT t.id, t.fait, a.confs FROM taches t JOIN proposes p ON p.tache=t.id JOIN avis a ON a.tache=t.id AND a.volontaire=p.auteur WHERE t.etat IN ('a_faire','sans_preuve') "
                                     "AND a.sens='pour' AND t.id NOT IN (SELECT tache FROM pieges) AND t.id NOT IN (SELECT tache FROM phrases_entieres) ORDER BY t.id").fetchall()
        for t in lignes:
            for c in json.loads(t["confs"]):
                if doc_exacte(json.loads(t["fait"]), c):
                    pages.setdefault(c[0], []).append(t["id"])
        return pages

    def relire_docs(self, page=lire_page):
        """Relit UNE page de docs_a_relire et publie ses faits qui sont des phrases entières. Une seule passe sur ces anciens faits (meta « docs_editeur_2 » : le numéro change quand la règle accepte plus de pages) ; une page illisible est réessayée une fois, à la fin.
        Un texte déjà publié, retiré ou refusé ne revient pas. Faux s'il n'y a plus rien à relire."""
        if self.docs is None:
            with self.verrou:
                fini = self.db.execute("SELECT 1 FROM meta WHERE cle='docs_editeur_2'").fetchone()
            self.docs = [] if fini else [(u, ids, True) for u, ids in self.docs_a_relire().items()]
        if self.docs == ():
            return False
        if not self.docs:
            with self.ecrire() as db:
                db.execute("INSERT OR IGNORE INTO meta VALUES('docs_editeur_2', '1')")
            self.docs = ()  # fini : plus aucune écriture
            return False
        url, ids, encore = self.docs.pop(0)
        try:
            texte = page(url)
        except Exception:  # noqa: BLE001 — page bizarre : réessayée une fois comme une panne
            self.docs += [(url, ids, False)] if encore else []
            return True
        with self.verrou:
            faits = {i: json.loads(self.db.execute("SELECT fait FROM taches WHERE id=?", (i,)).fetchone()[0]) for i in ids}
        bons = []  # hors verrou : long sur une grande page
        for i, f in faits.items():
            if citation_exacte(f.get("texte"), texte) and qwen_doc.chiffres_ok(f, texte):
                if phrase_entiere(f["texte"], texte):
                    bons.append(i)
                elif complet := avec_annonce(f["texte"], texte):
                    f["entier"] = complet
                    bons.append(i)
        with self.ecrire() as db:
            deja = {texte_nu(json.loads(r[0] or "{}").get("texte")) for r in db.execute("SELECT CASE WHEN etat='valide' THEN resultat ELSE fait END FROM taches WHERE etat IN ('valide','refuse')")}
            for i in bons:
                t = db.execute("SELECT source FROM taches WHERE id=? AND etat IN ('a_faire','sans_preuve')", (i,)).fetchone()
                if not t or {texte_nu(faits[i]["texte"]), texte_nu(faits[i].get("entier") or faits[i]["texte"])} & deja:
                    continue
                db.executemany("INSERT OR IGNORE INTO phrases_entieres VALUES(?,?)", [(i, empreinte_preuve(c)) for a in self.avis(i) if a["auteur"] and a["sens"] == "pour" for c in a["confs"] if c[0] == url])
                avis = self.avis(i)
                if self.juger(avis, faits[i]) == "valide":
                    deja |= {texte_nu(faits[i]["texte"]), texte_nu(faits[i].get("entier") or faits[i]["texte"])}
                    fin = conclusion(faits[i], json.loads(t["source"]), self.retenus(avis, faits[i]))
                    db.execute("UPDATE taches SET etat='valide', resultat=?, volontaire=NULL, jeton=NULL, reponse=NULL, essais=0 WHERE id=?", (json.dumps(fin, ensure_ascii=False), i))
                    self.fait_valide(db, i, time.time())
        return True

    def signaler_retrait(self):
        """Un fait vient d'être retiré de la publication : un fichier « rafraichir » dans le dossier du chef fait recalculer le site tout de suite (voir argoveil-site-maj.path)."""
        try:
            (self.dossier / "rafraichir").write_text("1", encoding="ascii")
        except OSError:
            pass  # le minuteur horaire reste le filet

    def effacer_notes(self, db):
        """Une seule fois (meta « notes_effacees ») : les anciennes notes libres des avis (rien d'autre qu'un code de CODES_REPONSE n'est gardé) ; elles n'ont jamais à être diffusées."""
        if db.execute("SELECT 1 FROM meta WHERE cle='notes_effacees'").fetchone():
            return
        db.execute("INSERT INTO meta VALUES('notes_effacees', '1')")
        db.execute(f"UPDATE avis SET note='' WHERE note IS NOT NULL AND note NOT IN ({','.join('?' * len(CODES_REPONSE))})", CODES_REPONSE)

    def migrer_votes_site(self, db):
        """Avant l'audit du 18/12, un avis du site devenait un avis du chef donné par un volontaire « site-NOM » (compté « de confiance »). Ces avis
        passent dans votes_site (indication seulement), ces volontaires disparaissent, et les faits qu'ils touchaient sont rejugés sans eux."""
        # la marque de provenance de ces avis est leur note (et l'absence de preuve), pas le nom : un alias les avait rattachés à une invitation
        if db.execute("SELECT 1 FROM meta WHERE cle='votes_site_migres'").fetchone():
            return  # une seule fois : ensuite la note d'un avis, que /reponse laisse choisir, ne dit plus rien de sa provenance
        db.execute("INSERT INTO meta VALUES('votes_site_migres', '1')")
        anciens = db.execute("SELECT tache, volontaire, sens, quand FROM avis WHERE note=? AND confs='[]' AND volontaire NOT IN (SELECT nom FROM inscrits)", (NOTE_VOTE_SITE,)).fetchall()
        if not anciens:
            return
        for a in anciens:
            db.execute("INSERT OR IGNORE INTO votes_site VALUES(?,?,?,?)", (a["volontaire"].removeprefix("site-"), a["tache"], a["sens"], a["quand"] or 0))
            db.execute("DELETE FROM avis WHERE tache=? AND volontaire=?", (a["tache"], a["volontaire"]))
        for nom in {a["volontaire"] for a in anciens if a["volontaire"].startswith("site-")}:  # une invitation (alias) reste : seul son avis du site part
            if not any(db.execute(f"SELECT 1 FROM {t} WHERE {c}=?", (nom,)).fetchone() for t, c in
                       (("avis", "volontaire"), ("refus", "volontaire"), ("prises", "volontaire"), ("proposes", "auteur"), ("inscrits", "nom"))):
                db.execute("DELETE FROM volontaires WHERE nom=?", (nom,))
        for tache in {a["tache"] for a in anciens}:
            t = db.execute("SELECT * FROM taches WHERE id=? AND etat IN ('a_faire','equipe','valide')", (tache,)).fetchone()
            if t:
                fait, avis = json.loads(t["fait"]), self.avis(tache)
                etat = self.juger(avis, fait)
                if t["etat"] == "valide":  # déjà publié : il ne bouge que s'il ne tient plus sans ces votes ; il quitte alors la publication (nouveau « pub » à son retour)
                    if etat != "valide":
                        if t["pub"]:  # son numéro a peut-être été servi : aucun fait ne le reprendra
                            db.execute("INSERT INTO meta VALUES('pub_plancher', ?) ON CONFLICT(cle) DO UPDATE SET valeur=MAX(CAST(valeur AS INTEGER), CAST(excluded.valeur AS INTEGER))", (str(t["pub"]),))
                        db.execute("UPDATE taches SET etat=?, resultat=NULL, pub=NULL WHERE id=?", (etat, tache))
                        db.execute("INSERT INTO meta VALUES('generation', ?) ON CONFLICT(cle) DO UPDATE SET valeur=excluded.valeur", (secrets.token_hex(8),))  # les PC relisent tout : le retrait les atteint
                        self.signaler_retrait()
                    continue
                fin = conclusion(fait, json.loads(t["source"]), self.retenus(avis, fait)) if etat == "valide" else None
                db.execute("UPDATE taches SET etat=?, resultat=? WHERE id=?", (etat, json.dumps(fin, ensure_ascii=False) if fin else None, tache))
                if etat == "valide":
                    self.fait_valide(db, tache, time.time())

    def role(self, nom, nouveau=None):
        """Rôle d'une clé (None : inconnu). Avec « nouveau » : le change ; rend False si la clé n'existe pas."""
        with self.verrou:
            if nouveau is None:
                r = self.db.execute("SELECT role FROM volontaires WHERE nom=?", (nom,)).fetchone()
                return r["role"] if r else None
        if nouveau not in CHEMINS:
            raise ValueError("rôle : verifier, membre ou tout")
        with self.ecrire() as db:
            return db.execute("UPDATE volontaires SET role=? WHERE nom=?", (nouveau, nom)).rowcount == 1

    def chemins(self, nom):
        """Routes permises à cette clé : celles de son rôle. Rôle absent ou inconnu : aucune (jamais « membre » par défaut)."""
        return CHEMINS.get(self.role(nom), ())

    def reglage(self, nom):
        """Réglages du chef (reglages.json, commande « regler ») : inscription automatique ouverte ou coupée."""
        try:
            v = json.loads((self.dossier / "reglages.json").read_text(encoding="utf-8")).get(nom)
        except (OSError, ValueError, AttributeError):
            v = None
        return v if isinstance(v, bool) else REGLAGES_CHEF[nom]

    def inscrire(self, adresse, maintenant=None):
        """Nouvelle clé « membre » au nom tiré au hasard ; None si la limite du jour est atteinte (adresse, groupe réseau, ou tous). Plafond de tous atteint :
        un grand réseau peu vu ce jour-là entre encore, sinon quelques réseaux abusifs fermeraient la porte à tout le monde chaque jour.
        L'adresse n'est gardée qu'en empreinte, et seulement le jour même (pour compter)."""
        t0 = maintenant or time.time()
        jour = time.strftime("%Y-%m-%d", time.gmtime(t0))
        trace = empreinte(f"{jour} {adresse}")
        trace_groupe = "g:" + empreinte(f"{jour} {groupe_adresse(adresse)}")  # le groupe réseau (/24, /48) a aussi son plafond : plusieurs /64 d'un même réseau ne vident pas le quota de tous
        trace_large = "r:" + empreinte(f"{jour} {groupe_adresse(adresse, 16, 32)}")
        with self.ecrire() as db:
            db.execute("DELETE FROM inscriptions WHERE jour<>?", (jour,))
            if (db.execute("SELECT COUNT(*) FROM inscriptions WHERE adresse=?", (trace,)).fetchone()[0] >= INSCRIPTIONS_PAR_ADRESSE
                    or db.execute("SELECT COUNT(*) FROM inscriptions WHERE adresse=?", (trace_groupe,)).fetchone()[0] >= INSCRIPTIONS_PAR_GROUPE
                    or db.execute("SELECT COUNT(*) FROM inscriptions WHERE adresse NOT LIKE 'g:%' AND adresse NOT LIKE 'r:%'").fetchone()[0] >= INSCRIPTIONS_PAR_JOUR
                    and db.execute("SELECT COUNT(*) FROM inscriptions WHERE adresse=?", (trace_large,)).fetchone()[0] >= INSCRIPTIONS_RESERVE):
                return None
            cle = secrets.token_urlsafe(32)
            nom = PREFIXE_MEMBRE + secrets.token_hex(6)
            while db.execute("SELECT 1 FROM volontaires WHERE nom=?", (nom,)).fetchone():
                nom = PREFIXE_MEMBRE + secrets.token_hex(6)
            db.execute("INSERT INTO volontaires(nom, empreinte, role) VALUES(?,?,'membre')", (nom, empreinte(cle)))  # jamais ON CONFLICT : aucune clé existante n'est remplacée
            groupe = hmac.new(self.sel, groupe_adresse(adresse).encode(), hashlib.sha256).hexdigest()  # /24 en IPv4, /48 en IPv6
            db.execute("INSERT INTO inscrits(nom, quand, groupe) VALUES(?,?,?)", (nom, t0, groupe))
            db.execute("INSERT INTO inscriptions VALUES(?,?)", (jour, trace))
            db.execute("INSERT INTO inscriptions VALUES(?,?)", (jour, trace_groupe))
            db.execute("INSERT INTO inscriptions VALUES(?,?)", (jour, trace_large))
        return cle  # montrée une seule fois ; seule son empreinte est gardée

    def ecarter_si_tricheur(self, db, nom):
        """Clé inscrite qui invente des preuves ou confirme des pièges : retirée, ses avis ne comptent plus (dans la transaction en cours)."""
        if not db.execute("SELECT 1 FROM inscrits WHERE nom=?", (nom,)).fetchone():
            return
        refus = db.execute("SELECT COUNT(*) FROM refus WHERE volontaire=? AND raison NOT LIKE 'citation absente|%'", (nom,)).fetchone()[0]
        if db.execute("SELECT COUNT(DISTINCT raison) FROM refus WHERE volontaire=? AND raison LIKE 'citation absente|%'", (nom,)).fetchone()[0] >= REFUS_MAX:
            refus = REFUS_MAX  # la même clé : une citation absente sur REFUS_MAX sites différents (la page existait à la relecture)
        rates = db.execute("SELECT COUNT(*) FROM avis WHERE volontaire=? AND sens='pour' AND tache IN (SELECT tache FROM pieges)", (nom,)).fetchone()[0]
        if refus >= REFUS_MAX or rates >= PIEGES_RATES_MAX:
            db.execute("UPDATE volontaires SET actif=0 WHERE nom=?", (nom,))
            self.sortir_equipe(db, nom)  # comme « retirer » : remise en service, elle ne retrouve pas ses droits toute seule
            db.execute("UPDATE taches SET etat='a_faire', volontaire=NULL, jeton=NULL WHERE etat='en_cours' AND volontaire=?", (nom,))

    def validee_depuis(self, depuis, maxi=VALIDEE_PAR_ENVOI):
        """Ancien parcours (PC 0.8.x) : faits validés après le numéro « depuis » (numéro « n », ordre des numéros).
        Il peut manquer un fait validé après un plus récent : les PC 0.9.0 passent par validee_apres."""
        with self.verrou:
            return [{**json.loads(t["resultat"]), "n": t["id"], "pub": t["pub"]} for t in self.db.execute(
                "SELECT id, resultat, pub FROM taches WHERE etat='valide' AND id>? ORDER BY id LIMIT ?", (depuis, maxi))]

    def validee_apres(self, apres_pub, maxi=VALIDEE_PAR_ENVOI):
        """Faits validés après le numéro de publication « apres_pub », dans l'ordre de leur validation. Rend (faits, suite) :
        « suite » est vrai s'il en reste. Le numéro de publication est donné au moment de la validation : aucun fait ne peut passer entre deux."""
        with self.verrou:
            lignes = self.db.execute("SELECT id, resultat, pub FROM taches WHERE etat='valide' AND pub>? ORDER BY pub LIMIT ?", (apres_pub, maxi + 1)).fetchall()
        return [{**json.loads(t["resultat"]), "n": t["id"], "pub": t["pub"]} for t in lignes[:maxi]], len(lignes) > maxi

    def importer(self, faits, piege=False, auteur=""):
        """auteur : le volontaire à qui appartiennent ces faits ; il ne les recevra jamais à vérifier."""
        n = 0
        with self.ecrire() as db:
            for f in faits:
                ajout = self.ajouter_fait(db, f)
                if ajout is not None and ajout.rowcount:
                    n += 1
                    if piege:
                        db.execute("INSERT INTO pieges VALUES(?)", (ajout.lastrowid,))
                    elif auteur:  # jour « import » : hors de la limite d'envois par jour
                        db.execute("INSERT INTO proposes VALUES(?,?,'import')", (ajout.lastrowid, auteur))
        return n

    def donner(self, nom, maintenant=None, hasard=random.random, profil="complet", tenus=()):
        """Une tâche pour ce volontaire, ou None. S'il en avait déjà une (logiciel coupé par un jeu), il retrouve la même.
        tenus : tâches qu'une machine du propriétaire vérifie déjà, elle en prend une de plus. Toute autre clé : une seule à la fois, « tenus » est ignoré."""
        t0 = maintenant or time.time()
        with self.ecrire() as db:
            if not self.peut_verifier(db, nom, t0):
                return None
            db.execute("UPDATE prises SET rendu=1 WHERE EXISTS (SELECT 1 FROM taches t WHERE t.id=prises.tache AND t.etat='en_cours' "
                       "AND t.volontaire=prises.volontaire AND t.echeance<?)", (t0,))  # prêt expiré = rendu
            db.execute("INSERT INTO rendus SELECT volontaire, ? FROM taches WHERE etat='en_cours' AND echeance<? AND volontaire IN (SELECT nom FROM inscrits)", (t0, t0))  # un prêt de membre expiré compte dans son plafond de retours
            db.execute("UPDATE taches SET etat='a_faire', volontaire=NULL, jeton=NULL WHERE etat='en_cours' AND echeance<?", (t0,))
            # plus d'abandon automatique : assez d'essais, et rendue par au moins GROUPES_ABANDON groupes réseau différents (plusieurs clés d'une même
            # personne = un groupe) : la tâche passe à l'équipe, qui la tranche ou la relance (« relancer »)
            # seuls les retours de clés de confiance avec carte graphique comptent : des membres ou des PC légers qui prennent et rendent ne sortent jamais un fait de la file automatique
            db.execute("UPDATE taches SET etat='equipe' WHERE etat='a_faire' AND essais>=? "
                       f"AND (SELECT COUNT(DISTINCT groupe) FROM prises WHERE tache=taches.id AND rendu=1 AND volontaire NOT IN (SELECT nom FROM inscrits) AND {self.complet('volontaire')})>=?", (ESSAIS_MAX, GROUPES_ABANDON))
            conf = 0 if db.execute("SELECT 1 FROM inscrits WHERE nom=?", (nom,)).fetchone() else 1
            tenus = tenus if db.execute("SELECT 1 FROM meta WHERE cle=?", (f"equipe:{nom}",)).fetchone() else ()
            t = db.execute("SELECT * FROM taches WHERE etat='en_cours' AND volontaire=? AND id NOT IN (SELECT value FROM json_each(?)) ORDER BY id", (nom, json.dumps(list(tenus)))).fetchone()
            jeton = t["jeton"] if t else secrets.token_urlsafe(16)
            deja = t is not None  # redemandée par le même volontaire : ni essai de plus, ni échéance repoussée
            if not t:  # d'abord ce qu'il n'a jamais pris, puis les faits déjà commencés ; le piège est donné à la place d'un vrai, jamais quand il n'y a rien à faire
                choix = ("SELECT * FROM taches WHERE " + DONNABLE + " AND " + self.permis + " AND " + BESOIN +
                         " ORDER BY etat<>'a_faire', id IN (SELECT tache FROM prises WHERE volontaire=:nom), id IN (SELECT tache FROM avis) DESC, essais, id LIMIT 1")
                t = db.execute(choix.format("NOT IN"), {"nom": nom, "profil": profil, "t": t0, "conf": conf}).fetchone()
                if t and hasard() < PART_PIEGES:
                    t = db.execute(choix.format("IN"), {"nom": nom, "profil": profil, "t": t0, "conf": conf}).fetchone() or t
            if not t:
                return None
            if not deja and t["etat"] == "en_cours":  # prêt de membre repris par la confiance : le membre a rendu (retour compté), son jeton ne vaut plus
                db.execute("UPDATE prises SET rendu=1 WHERE tache=? AND volontaire=?", (t["id"], t["volontaire"]))
                db.execute("INSERT INTO rendus VALUES(?,?)", (t["volontaire"], t0))
            elif not deja and t["etat"] == "recu":  # réponse de membre pas encore relue, reprise par la confiance : elle est abandonnée (le membre n'est pas pénalisé), la confiance refait le travail
                db.execute("UPDATE prises SET rendu=1 WHERE tache=? AND volontaire=?", (t["id"], t["volontaire"]))
                db.execute("UPDATE taches SET reponse=NULL, controles=0, controle_apres=0 WHERE id=?", (t["id"],))
            if not deja:  # un essai de plus seulement pour un groupe réseau qui ne l'avait jamais prise : plusieurs clés d'une même personne ne font pas abandonner un fait
                g = self.groupe(db, nom)
                membre = db.execute("SELECT 1 FROM inscrits WHERE nom=?", (nom,)).fetchone() is not None  # un membre n'use JAMAIS les essais d'un fait : seules les clés de confiance le mènent à l'équipe
                nouveau = 0 if membre or db.execute("SELECT 1 FROM prises WHERE tache=? AND groupe=?", (t["id"], g)).fetchone() else 1
                db.execute("INSERT INTO prises(tache, volontaire, groupe) VALUES(?,?,?) ON CONFLICT(tache, volontaire) DO UPDATE SET rendu=0", (t["id"], nom, g))
                db.execute("UPDATE taches SET etat='en_cours', volontaire=?, jeton=?, echeance=?, essais=essais+? WHERE id=?",
                           (nom, jeton, t0 + DUREE_PRET_S, nouveau, t["id"]))
            if profil == "complet" or t["besoin"] == "texte":
                self.noter_travail(db, nom, t0)
            # confiance seulement : les sites qui ont déjà prouvé ce fait. Une seconde preuve du même site ne compte pas, autant chercher ailleurs tout de suite
            preuve = db.execute("SELECT json_extract(confs, '$[0][0]') FROM avis WHERE tache=? AND sens='pour' AND confs<>'[]' ORDER BY quand LIMIT 1", (t["id"],)).fetchone()
            sites = sorted({site_enregistrable(c[0]) for a in db.execute("SELECT confs FROM avis WHERE tache=? AND sens='pour'", (t["id"],)) for c in json.loads(a["confs"])}) if conf else []
        fait = json.loads(t["fait"])
        fait.pop("entier", None)  # les PC vérifient la phrase exacte
        if not fait.get("sujet") and not C.lien_youtube(u := (preuve[0] if preuve else json.loads(t["source"] or "{}").get("url")) or ""):  # « ajoutez un timeout » ne dit pas de quel outil il parle : le titre de sa page part avec lui
            fait["sujet"] = C.titre_page(u)
        pages = [u for u in index_docs.pour_fait(self.dossier, fait) if site_enregistrable(u) not in sites]  # travail préparé : le PC lit ces pages avant de chercher sur le web
        return {"id": t["id"], "jeton": jeton, "genre": "verifier_fait", "fait": fait, **({"sites": sites} if sites else {}), **({"pages": pages} if pages else {})}

    def recevoir(self, nom, id_, jeton, reponse):
        """« recu », « deja_recu » (renvoyée après une coupure) ou « trop_tard » (la tâche est repartie à un autre)."""
        with self.ecrire() as db:
            t = db.execute("SELECT * FROM taches WHERE id=? AND volontaire=? AND jeton=?", (id_, nom, jeton)).fetchone()
            if not t:
                return "trop_tard"
            if t["etat"] != "en_cours":
                return "deja_recu"
            if db.execute("SELECT 1 FROM inscrits WHERE nom=?", (nom,)).fetchone():  # membre : au plus RECUS_ATTENTE_MAX réponses en attente de relecture par clé et par réseau, sinon la tâche est rendue
                attente = "SELECT COUNT(*) FROM taches t JOIN inscrits i ON i.nom=t.volontaire WHERE t.etat='recu' AND NOT EXISTS (SELECT 1 FROM proposes p WHERE p.tache=t.id AND p.auteur=t.volontaire) AND "
                if (db.execute(attente + "t.volontaire=?", (nom,)).fetchone()[0] >= RECUS_ATTENTE_MAX
                        or db.execute(attente + "i.groupe=?", (self.groupe(db, nom),)).fetchone()[0] >= RECUS_ATTENTE_MAX):
                    db.execute("UPDATE taches SET etat='a_faire', volontaire=NULL, jeton=NULL WHERE id=?", (id_,))
                    db.execute("UPDATE prises SET rendu=1 WHERE tache=? AND volontaire=?", (id_, nom))
                    return "trop_tard"
            petit = self.est_petit(db, nom, reponse.get("modele"))
            db.execute("UPDATE taches SET etat='recu', reponse=?, controles=0, controle_apres=0 WHERE id=?",
                       (json.dumps({**reponse, "petit": petit}, ensure_ascii=False), id_))  # le compteur des 30 jours attend l'avis contrôlé (controler_une)
        return "recu"

    # --- liste de vidéos commune : le propriétaire choisit les sujets (commande « videos FICHIER ») et le serveur la complète ; prêtée une par une aux PC qui ont une carte graphique ---
    def ajouter_videos(self, lignes, dispo=None):
        """Lignes « lien YouTube | sujet | but ». Rend (ajoutées, déjà là, refusées). Une vidéo que le serveur sait non publique est refusée ;
        s'il n'a pas pu la voir, elle entre : le PC qui la prend refait toujours ce contrôle."""
        dispo, n, deja, refusees = dispo or functools.partial(disponibilite_video, confiance=True), 0, 0, []
        for ligne in lignes:
            if not ligne.strip() or ligne.startswith("#"):
                continue
            lien, theme, but = ([x.strip() for x in ligne.split("|")] + ["", ""])[:3]
            m = re.search(r"(?:[?&]v=|youtu\.be/|shorts/)([-\w]{11})(?![-\w])", lien, re.A)
            if not m or not C.lien_youtube(lien) or not re.fullmatch(r"[a-z0-9-]{1,60}", theme) or not 0 < len(but) <= 200:
                refusees.append(ligne.strip())
                continue
            if self.video_connue(m[1]):
                deja += 1
            elif dispo(f"https://www.youtube.com/watch?v={m[1]}") not in ("public", None):
                refusees.append(ligne.strip())
            else:
                with self.ecrire() as db:
                    n += db.execute("INSERT OR IGNORE INTO videos(id, theme, but) VALUES(?,?,?)", (m[1], theme, but)).rowcount
        return n, deja, refusees

    def video_connue(self, id_):
        """Déjà dans la liste, ou déjà la source d'un fait de la base commune."""
        with self.verrou:
            return self.db.execute("SELECT 1 FROM videos WHERE id=:v UNION ALL SELECT 1 FROM taches WHERE instr(source, :v) LIMIT 1", {"v": id_}).fetchone() is not None

    def sujet_a_completer(self, nom, maintenant=None):
        """{"theme", "but", "deja"} quand un sujet n'a presque plus de vidéos (même si la liste en a beaucoup sur un autre) : le sujet du propriétaire qui a le moins de faits validés (une notion déjà cherchée compte pour 50), jamais deux fois de suite le même s'il y en a d'autres. Sinon None.
        Seulement pour une clé de confiance : ce qu'elle répond choisit les vidéos que tous les PC analysent."""
        t0 = maintenant or time.time()
        with self.verrou, self.ecrire() as db:
            un = lambda sql, *x: db.execute(sql, x).fetchone()[0]  # noqa: E731
            if (self.membre(nom)
                    or un("SELECT COUNT(*) FROM videos_manques WHERE etat='a_chercher'")
                    or un("SELECT COUNT(*) FROM videos WHERE auto=1 AND quand>?", t0 - 86400) >= VIDEOS_AUTO_PAR_JOUR
                    or un("SELECT COUNT(*) FROM taches WHERE etat='a_faire'") > FAITS_ATTENTE_VIDEOS
                    or un("SELECT COALESCE(MAX(CAST(valeur AS REAL)), 0) FROM meta WHERE cle='videos_manques'") > t0 - MANQUES_PAUSE_S):
                return None
            x = db.execute("SELECT theme, but FROM videos v WHERE auto=0 AND rowid=(SELECT MAX(rowid) FROM videos WHERE auto=0 AND theme=v.theme) "
                           "AND (SELECT COUNT(*) FROM videos WHERE theme=v.theme AND etat='a_faire') < ? ORDER BY theme=(SELECT valeur FROM meta WHERE cle='videos_manques_sujet'), "
                           "(SELECT COUNT(*) FROM taches WHERE etat='valide' AND json_extract(fait, '$.theme')=v.theme) + 50*(SELECT COUNT(*) FROM videos_manques WHERE theme=v.theme), theme LIMIT 1", (VIDEOS_RESERVE,)).fetchone()
            if not x:
                return None
            db.execute("INSERT OR REPLACE INTO meta VALUES('videos_manques', ?), ('videos_manques_sujet', ?)", (str(t0), x["theme"]))
            deja = [m["notion"] for m in db.execute("SELECT notion FROM videos_manques WHERE theme=? ORDER BY rowid DESC LIMIT 100", (x["theme"],))]
            return {"theme": x["theme"], "but": x["but"], "deja": deja}

    def noter_manques(self, nom, theme, notions):
        """Notions qui manquent à un sujet, dites par un PC de confiance : quelques mots de recherche, jamais un lien. Rend le nombre gardé."""
        propres = []
        for n in notions[:MANQUES_MAX] if isinstance(notions, list) else []:
            n = " ".join(n.split()) if isinstance(n, str) else ""
            if 3 <= len(n) <= 80 and re.fullmatch(r"[\w .,'’+#()-]+", n) and re.search(r"[^\W\d_]{3}", n) and not C.prive({"texte": n}):
                propres.append(n.lower())
        with self.ecrire() as db:
            if self.membre(nom) or not db.execute("SELECT 1 FROM videos WHERE auto=0 AND theme=?", (theme,)).fetchone():
                return 0
            return sum(db.execute("INSERT OR IGNORE INTO videos_manques(theme, notion) VALUES(?,?)", (theme, n)).rowcount for n in propres)

    def chercher_videos(self, chercher=None, dispo=None, maintenant=None):
        """Cherche une vidéo pour une notion qui manque : durée raisonnable, titre qui en parle, publique, jamais vue. Faux s'il n'y a rien à chercher."""
        t0, chercher, dispo = maintenant or time.time(), chercher or chercher_youtube, dispo or functools.partial(disponibilite_video, confiance=True)
        with self.verrou:
            m = self.db.execute("SELECT * FROM videos_manques WHERE etat='a_chercher' AND apres<=? ORDER BY rowid LIMIT 1", (t0,)).fetchone()
            but = m and self.db.execute("SELECT but FROM videos WHERE auto=0 AND theme=? ORDER BY rowid DESC LIMIT 1", (m["theme"],)).fetchone()
        if not m:
            return False
        trouves, etat = chercher(f"{m['notion']} {time.gmtime(t0).tm_year}"), "rien"
        mots = set(re.findall(r"[^\W_]{4,}", m["notion"].lower()))
        for v in trouves or []:
            id_, duree = v.get("id"), v.get("duration")
            if (not isinstance(id_, str) or not re.fullmatch(r"[-\w]{11}", id_, re.A) or not isinstance(duree, (int, float)) or not VIDEO_DUREE[0] <= duree <= VIDEO_DUREE[1]
                    or len(mots & set(re.findall(r"[^\W_]{4,}", str(v.get("title")).lower()))) < min(2, len(mots)) or self.video_connue(id_)):
                continue
            visible = dispo(f"https://www.youtube.com/watch?v={id_}")
            if visible is None:
                trouves = None  # le serveur ne peut pas la contrôler maintenant : on réessaiera
                break
            if visible == "public":
                with self.ecrire() as db:
                    db.execute("INSERT OR IGNORE INTO videos(id, theme, but, auto, quand) VALUES(?,?,?,1,?)", (id_, m["theme"], but["but"], t0))
                etat = "trouvee"
                break
        with self.ecrire() as db:
            if trouves is None and m["essais"] + 1 < CONTROLES_MAX:
                db.execute("UPDATE videos_manques SET essais=essais+1, apres=? WHERE theme=? AND notion=?", (t0 + MANQUES_PAUSE_S, m["theme"], m["notion"]))
            else:
                db.execute("UPDATE videos_manques SET etat=? WHERE theme=? AND notion=?", (etat, m["theme"], m["notion"]))
        return True

    # --- chaînes YouTube suivies : le propriétaire les choisit (page de gestion ou commande « chaine »), le serveur met leurs nouvelles vidéos dans la liste ---
    def suivre_chaine(self, lien, theme, but, anciennes):
        """Suit une chaîne. « anciennes » : ses dernières vidéos aussi, sinon seulement les prochaines. ValueError avec la phrase à montrer."""
        import comptes
        theme, but = "-".join(re.findall(r"[a-z0-9]+", unicodedata.normalize("NFD", theme.lower()).encode("ascii", "ignore").decode())), " ".join(but.split())
        cle, url = comptes.lire_lien(lien)
        if not 0 < len(theme) <= 60 or not 0 < len(but) <= 200 or C.prive({"texte": but}) or PRIVE.search(but):
            raise ValueError("Il faut un sujet (60 signes au plus) et un but (200 signes au plus), sans rien de privé.")
        with self.ecrire() as db:
            if db.execute("SELECT COUNT(*) FROM chaines").fetchone()[0] >= CHAINES_MAX:
                raise ValueError(f"{CHAINES_MAX} chaînes au plus.")
            if not db.execute("INSERT OR IGNORE INTO chaines(cle, url, theme, but, anciennes) VALUES(?,?,?,?,?)", (cle, url, theme, but, anciennes)).rowcount:
                raise ValueError("Cette chaîne est déjà suivie.")
        return cle

    def oublier_chaine(self, cle):
        """Ne suit plus une chaîne. Ses vidéos que personne n'a encore prises quittent la liste ; les autres et leurs faits restent."""
        with self.ecrire() as db:
            if not db.execute("DELETE FROM chaines WHERE cle=?", (cle,)).rowcount:
                return False
            db.execute("DELETE FROM videos WHERE auto=2 AND etat='a_faire' AND id IN (SELECT video FROM chaines_vues WHERE chaine=? AND prise=1) AND id NOT IN (SELECT video FROM videos_prises)", (cle,))
            db.execute("DELETE FROM chaines_vues WHERE chaine=?", (cle,))
            return True

    def lire_chaine(self, lister=None, maintenant=None):
        """Lit la chaîne qui attend depuis le plus longtemps et met ses nouvelles vidéos dans la liste. Faux si aucune n'est à lire.
        Un onglet public ne montre que des vidéos publiques, et le PC qui en prend une le recontrôle : pas une demande de plus à YouTube par vidéo."""
        t0, lister = maintenant or time.time(), lister or liste_youtube
        with self.verrou:
            c = self.db.execute("SELECT * FROM chaines WHERE lu<=? AND panne<=? ORDER BY lu, rowid LIMIT 1", (t0 - CHAINE_PAUSE_S, t0 - 3600)).fetchone()
        if not c:
            return False
        try:
            tiktok = c["cle"].startswith("tt:")
            pages, introuvable = [lister(c["url"] + onglet, "--playlist-end", str(CHAINE_VIDEOS)) for onglet in (("",) if tiktok else ("/videos", "/shorts"))], False
        except LookupError:
            pages, introuvable = [None], True
        if None in pages:
            with self.ecrire() as db:
                db.execute("UPDATE chaines SET panne=?, introuvable=? WHERE cle=?", (t0, introuvable, c["cle"]))
            return True
        if tiktok:
            pages = [[{**v, "id": f"{c['url'].rpartition('/')[2]}/video/{v.get('id')}"} for v in p] for p in pages]
        with self.verrou:
            vues = {x[0] for x in self.db.execute("SELECT video FROM chaines_vues WHERE chaine=?", (c["cle"],))}
        neuves = []
        for page, rang, v in [(p, i, v) for p in pages for i, v in enumerate(p)]:
            id_, duree = v.get("id"), v.get("duration")
            # la plus récente est en haut : sous la dernière déjà vue, c'est une ancienne, remontée parce qu'une autre a été supprimée
            ancienne = not c["lu"] or rang > max((i for i, w in enumerate(page) if w.get("id") in vues), default=len(page))
            if not isinstance(id_, str) or not (VIDEO_TIKTOK.fullmatch(id_) if tiktok else re.fullmatch(r"[-\w]{11}", id_, re.A)) or v.get("live_status") in ("is_live", "is_upcoming"):
                continue  # un direct sera repris une fois fini
            prise = bool((not ancienne or not c["lu"] and c["anciennes"]) and v.get("availability") in (None, "public") and not (isinstance(duree, (int, float)) and duree > CHAINE_DUREE_MAX) and not self.video_connue(id_))
            neuves.append((id_, c["cle"], str(v.get("title") or "")[:150], prise))
        with self.ecrire() as db:
            if not db.execute("UPDATE chaines SET lu=?, panne=0, introuvable=0 WHERE cle=?", (t0, c["cle"])).rowcount:
                return True  # retirée pendant la lecture
            for n in neuves:
                if db.execute("INSERT OR IGNORE INTO chaines_vues VALUES(?,?,?,?)", n).rowcount and n[3]:  # auto=2 : la recherche automatique de vidéos ne part que des sujets du propriétaire (auto=0)
                    db.execute("INSERT OR IGNORE INTO videos(id, theme, but, auto, quand) VALUES(?,?,?,2,?)", (n[0], c["theme"], c["but"], t0))
        return True

    def donner_video(self, nom, maintenant=None, tiktok=False):
        """Une vidéo à analyser, ou None. La même tant qu'elle n'est pas rendue ; jamais une que ce PC a déjà ratée, ni une vidéo TikTok s'il est plus ancien que la 0.9.64."""
        t0 = maintenant or time.time()
        with self.ecrire() as db:
            db.execute("UPDATE videos SET etat='a_faire', volontaire=NULL, jeton=NULL WHERE etat='en_cours' AND echeance<?", (t0,))
            v = db.execute("SELECT * FROM videos WHERE etat='en_cours' AND volontaire=?", (nom,)).fetchone()
            if v:
                return {k: v[k] for k in ("id", "theme", "but", "jeton")}
            prises = db.execute("SELECT COUNT(*) FROM videos_prises WHERE volontaire=? AND quand>?", (nom, t0 - 86400)).fetchone()[0]
            profil = (db.execute("SELECT valeur FROM meta WHERE cle=?", ("profil:" + nom,)).fetchone() or [self.profil_inconnu])[0]  # ce que ce PC ne sait pas vérifier ne le retient pas
            if prises >= (VIDEOS_PAR_JOUR if self.membre(nom) else VIDEOS_PAR_JOUR_CONFIANCE) and (
                    prises >= VIDEOS_PAR_JOUR_EQUIPE or not self.de_l_equipe(nom) or self.pour(nom, profil, t0)):
                return None
            # sujets à tour de rôle : cent vidéos ajoutées d'un coup sur un sujet ne font pas attendre les autres
            # puis, dans un sujet, les chaînes suivies : celle servie il y a le plus longtemps passe devant (les vidéos sans chaîne comptent pour une)
            v = db.execute("WITH servies AS (SELECT w.theme, d.chaine, MAX(p.quand) AS quand, SUM(p.quand>?) AS jour FROM videos_prises p JOIN videos w ON w.id=p.video "
                           "LEFT JOIN chaines_vues d ON d.video=p.video AND d.prise=1 GROUP BY w.theme, d.chaine) "
                           "SELECT v.* FROM videos v LEFT JOIN chaines_vues c ON c.video=v.id AND c.prise=1 WHERE v.etat='a_faire' AND v.id NOT IN (SELECT video FROM videos_prises WHERE volontaire=? AND echec=1) "
                           + ("" if tiktok else "AND v.id NOT LIKE '@%' ") +
                           "ORDER BY COALESCE((SELECT SUM(jour) FROM servies s WHERE s.theme=v.theme), 0), MIN(v.rowid) OVER (PARTITION BY v.theme), "
                           "COALESCE((SELECT quand FROM servies s WHERE s.theme=v.theme AND s.chaine IS c.chaine), 0), v.rowid LIMIT 1", (t0 - 86400, nom)).fetchone()
            if not v:
                return None
            jeton = secrets.token_urlsafe(16)
            db.execute("UPDATE videos SET etat='en_cours', volontaire=?, jeton=?, echeance=? WHERE id=?", (nom, jeton, t0 + VIDEO_PRET_S, v["id"]))
            db.execute("INSERT OR REPLACE INTO videos_prises(video, volontaire, groupe, quand) VALUES(?,?,?,?)", (v["id"], nom, self.groupe(db, nom), t0))
            return {"id": v["id"], "theme": v["theme"], "but": v["but"], "jeton": jeton}

    def finir_video(self, nom, id_, jeton, ok):
        """Analysée (ok) ou ratée. Faux si le prêt n'est plus à ce PC.
        shortcut: « analysée » est cru sur parole (les faits, eux, passent par la vérification habituelle), à contrôler si des clés vident la liste."""
        with self.ecrire() as db:
            if not db.execute("SELECT 1 FROM videos WHERE id=? AND volontaire=? AND jeton=? AND etat='en_cours'", (id_, nom, jeton)).fetchone():
                return False
            if not ok:
                db.execute("UPDATE videos_prises SET echec=1 WHERE video=? AND volontaire=?", (id_, nom))
            echecs = db.execute("SELECT COUNT(DISTINCT groupe) FROM videos_prises WHERE video=? AND echec=1", (id_,)).fetchone()[0]
            db.execute("UPDATE videos SET etat=?, volontaire=NULL, jeton=NULL WHERE id=?", ("faite" if ok else "ecartee" if echecs >= VIDEO_ECHECS_MAX else "a_faire", id_))
            return True

    def rendre(self, nom, id_, jeton, maintenant=None, panne=None):
        """Le volontaire ne peut pas la faire maintenant (recherche web en panne…) : elle repart tout de suite. Compte dans son plafond du jour. Page illisible : pas à lui avant un jour."""
        with self.ecrire() as db:
            ok = db.execute("UPDATE taches SET etat='a_faire', volontaire=NULL, jeton=NULL WHERE id=? AND volontaire=? AND jeton=? "
                            "AND etat='en_cours'", (id_, nom, jeton)).rowcount == 1
            if ok:  # une tâche rendue ne remet pas le compteur des 30 jours à zéro
                db.execute("INSERT INTO rendus VALUES(?,?)", (nom, time.time() if maintenant is None else maintenant))
                db.execute("UPDATE prises SET rendu=1, pas_avant=? WHERE tache=? AND volontaire=?", ((time.time() if maintenant is None else maintenant) + 86400 if panne == "page" else None, id_, nom))
            return ok

    def controler_une(self, page=lire_page, maintenant=None, file=None):
        """Contrôle une réponse reçue (« file » : seulement « confiance » ou « membres »). Faux s'il n'y a rien à contrôler."""
        t0 = maintenant or time.time()
        source_d_abord = False
        lire = None if page is lire_page else page  # relire_source choisit : places des membres pour un membre, celles de la confiance sinon
        if file in ("membres", "confiance"):  # une fois sur deux la relecture d'une source, une fois sur deux une réponse reçue : aucune des deux files n'affame l'autre
            self.alternes[file] = source_d_abord = not self.alternes.get(file, False)
            if source_d_abord and self.relire_source(lire, maintenant, file=file):
                return True
        t = self.prochaine_a_controler(t0, file)
        if not t:
            if not source_d_abord:
                return self.relire_source(lire, maintenant, file=file)
            return False
        if page is lire_page and self.membre(t["volontaire"]):
            page = lire_page_membre  # ses propres places et sa durée courte : la confiance ne passe jamais derrière
        try:
            verdict, detail = controler(json.loads(t["fait"]), json.loads(t["reponse"]), page)  # hors verrou : le web est lent
        except Exception as e:  # noqa: BLE001 — sinon cette tâche resterait en tête pour toujours ; après CONTROLES_MAX essais elle devient un avis « sans »
            verdict, detail = "illisible", {"sens": "sans", "confs": [], "note": ""}
        with self.ecrire() as db:
            if not db.execute("SELECT 1 FROM taches WHERE id=? AND etat='recu' AND jeton IS ? AND controles=? "
                              "AND controle_apres=? AND volontaire IS ?", (t["id"], t["jeton"], t["controles"],
                                                                         t["controle_apres"], t["volontaire"])).fetchone():
                return True
            if verdict == "illisible" and t["controles"] + 1 < CONTROLES_MAX:
                db.execute("UPDATE taches SET controles=controles+1, controle_apres=? WHERE id=?", (t0 + ATTENTE_CONTROLE_S, t["id"]))
            elif verdict == "faux":
                if (m := re.search(r" : (https?://\S+)$", detail)):  # phrase ou chiffre absent d'une page lue : candidat à la fraude seulement avec 3 sites différents (une page modifiée n'est pas une fraude)
                    detail = "citation absente|" + C.site(m.group(1))
                db.execute("INSERT INTO refus VALUES(?,?,?,?)", (t["id"], t["volontaire"], detail, t0))
                db.execute("UPDATE taches SET etat='a_faire', volontaire=NULL, jeton=NULL, reponse=NULL WHERE id=?", (t["id"],))
                self.ecarter_si_tricheur(db, t["volontaire"])
            else:
                if detail.get("entier") and db.execute("SELECT 1 FROM taches WHERE etat='valide' AND id<>? AND json_extract(resultat, '$.texte')=?", (t["id"], detail["entier"])).fetchone():
                    detail = {**detail, "entier": "", "entieres": []}  # déjà publié ainsi
                ajoute = db.execute("INSERT OR IGNORE INTO avis VALUES(?,?,?,?,?,?)", (t["id"], t["volontaire"], detail["sens"],
                                    json.dumps(detail["confs"], ensure_ascii=False), detail["note"], t0)).rowcount
                if ajoute:  # la marque suit l'avis : jamais celle d'un avis effacé puis refait
                    db.execute("DELETE FROM avis_modele WHERE tache=? AND volontaire=?", (t["id"], t["volontaire"]))
                    db.executemany("INSERT OR IGNORE INTO phrases_entieres VALUES(?,?)", [(t["id"], e) for e in detail.get("entieres", ())])
                    if (petit := json.loads(t["reponse"]).get("petit")) is not None:  # absent : réponse reçue avant la 0.9.32, ou preuves_auteur
                        db.execute("INSERT INTO avis_modele VALUES(?,?,?)", (t["id"], t["volontaire"], petit))
                piege = db.execute("SELECT 1 FROM pieges WHERE tache=?", (t["id"],)).fetchone()
                if piege:
                    self.ecarter_si_tricheur(db, t["volontaire"])
                elif (ajoute and verdict == "ok" and detail["sens"] in ("pour", "contre") and detail["confs"]
                      and not db.execute("SELECT 1 FROM proposes WHERE tache=? AND auteur=? AND jour<>'import'", (t["id"], t["volontaire"])).fetchone()):  # jamais pour la preuve jointe à sa propre proposition
                    self.noter_aide(db, t["volontaire"], t0)  # seul un avis avec une preuve relue et acceptée remet le compteur des 30 jours à zéro (un conflit aussi : sans preuve, rien)
                fait, avis = json.loads(t["fait"]), self.avis(t["id"])
                if detail.get("entier") and not piege:
                    fait["entier"] = detail["entier"]
                    db.execute("UPDATE taches SET fait=? WHERE id=?", (json.dumps(fait, ensure_ascii=False), t["id"]))
                etat = "a_faire" if piege else self.juger(avis, fait)
                fin = conclusion(fait, json.loads(t["source"]), self.retenus(avis, fait)) if etat == "valide" else None
                db.execute("UPDATE taches SET etat=?, resultat=?, volontaire=NULL, jeton=NULL, reponse=NULL, essais=0 WHERE id=?",
                           (etat, json.dumps(fin, ensure_ascii=False) if fin else None, t["id"]))
                if etat == "valide":
                    self.fait_valide(db, t["id"], t0)
        return True

    def avis(self, tache):
        """Avis qui comptent : le retrait pour inactivité conserve les avis.
        « confiance » : clé donnée par le propriétaire (invitation, vérificateur du serveur), pas une inscription automatique.
        « auteur » : l'avis est celui de la personne qui a proposé le fait (la preuve jointe à sa proposition)."""
        with self.verrou:
            relues = {r[0] for r in self.db.execute("SELECT preuve FROM relectures r WHERE tache=? AND tout=1 AND volontaire NOT IN (SELECT nom FROM inscrits) AND volontaire IN (SELECT nom FROM volontaires WHERE actif IN (1, -1)) "
                                                    "AND NOT EXISTS (SELECT 1 FROM proposes p WHERE p.tache=r.tache AND p.auteur=r.volontaire)", (tache,))}
            entieres = {r[0] for r in self.db.execute("SELECT preuve FROM phrases_entieres WHERE tache=?", (tache,))}
            return [{**dict(a), "relues": relues, "entieres": entieres, "note": a["note"] if a["note"] in CODES_REPONSE else "", "confs": json.loads(a["confs"]), "confiance": bool(a["confiance"]), "auteur": bool(a["auteur"]), "petit": bool(a["petit"])} for a in self.db.execute(
                "SELECT a.volontaire, a.sens, a.confs, a.note, COALESCE((SELECT q.petit FROM avis_modele q WHERE q.tache=a.tache AND q.volontaire=a.volontaire), NOT " + self.complet("a.volontaire") + ") AS petit, i.nom IS NULL AS confiance, i.groupe, "
                "EXISTS(SELECT 1 FROM proposes p WHERE p.tache=a.tache AND p.auteur=a.volontaire) AS auteur, "
                "i.nom IS NULL AND EXISTS(SELECT 1 FROM meta WHERE cle='proprietaire:' || a.volontaire) AS proprio FROM avis a LEFT JOIN inscrits i ON i.nom=a.volontaire "
                "WHERE a.tache=? AND a.volontaire IN (SELECT nom FROM volontaires WHERE actif IN (1, -1)) ORDER BY a.quand, a.rowid", (tache,))]

    def retenus(self, avis, fait):
        """Les avis tels qu'ils comptent pour décider. Les clés inscrites d'un même groupe d'adresses comptent pour une seule voix (la première).
        Une preuve ne compte que si elle vient d'une clé de confiance qui n'est pas l'auteur du fait, qu'elle est à elle (autre adresse et autre phrase
        que celles de l'auteur) et que sa phrase contient les éléments clés du fait : chiffres, commandes, réglages. Sinon l'avis reste une opinion, sans preuve."""
        deja, phrases = set(), []
        for a in avis:
            for c in a["confs"] if a.get("auteur") else ():
                deja.add(adresse_norm(c[0]))
                phrases.append(C.passage_normal(citation_de(c)))
        vus, gardes = set(), []
        for a in avis:
            confiance = a.get("confiance", True)
            if a["sens"] == "contre" and not confiance:
                continue  # un « contre » d'une clé inscrite ne compte jamais : il ne sort pas un fait de la file automatique
            if not confiance:
                if a.get("groupe") in vus:
                    continue
                vus.add(a.get("groupe"))
            if a["sens"] == "pour" and confiance and a.get("auteur") and a.get("proprio"):  # le propriétaire de la base : sa preuve, relue par le chef, compte pour ses propres faits
                confs = [preuve_doc(fait, c, a.get("relues", ())) for c in a["confs"] if preuve_propre(fait, c, set(), [])]
            elif a["sens"] == "pour" and a.get("auteur"):  # toute autre personne : seulement une phrase exacte de la doc de l'éditeur
                confs = [[c[0], "officielle", *c[2:]] for c in self.docs_de(a, fait)]
            elif a["sens"] == "contre":  # contradiction : relue par controler (champ dédié), propre à cette clé de confiance et pas à l'auteur
                confs = [c for c in a["confs"] if confiance and not a.get("auteur") and adresse_norm(c[0]) not in deja and not citation_egale_fait(fait.get("texte"), citation_de(c))]  # une citation qui confirme le fait ne le contredit pas
            else:
                confs = [c for c in a["confs"] if confiance and not a.get("auteur") and preuve_propre(fait, c, deja, phrases)]
            if a["sens"] == "contre" and not confs:
                continue  # sans preuve de page relue, un « contre » ne compte pas
            gardes.append({**a, "confs": confs})
        return gardes

    @staticmethod
    def docs_de(a, fait):
        """Les preuves de cet auteur qui suffisent seules : phrase exacte (doc_exacte) et entière de la page, vue par ce serveur, qui que soit l'auteur."""
        return [c for c in a["confs"] if doc_exacte(fait, c) and empreinte_preuve(c) in a.get("entieres", ())]

    def juger(self, avis, fait):
        """Décision sur des avis réels. Sans avis de confiance qui apporte sa propre preuve, un fait n'est jamais validé ;
        sans avis de confiance, il n'est jamais écarté (« sans_preuve ») : il attend, puis va à l'équipe. Le petit modèle (4B) prépare seulement : sans un avis fort,
        le fait reste dans la file des PC forts, quels que soient le nombre et le sens des avis ; pour valider, il faut une preuve trouvée par un modèle fort."""
        retenus = self.retenus(avis, fait)
        contre = any(a["sens"] == "contre" and a.get("confiance", True) and any(not citation_egale_fait(fait.get("texte"), citation_de(c)) for c in a["confs"]) for a in avis)  # même tiré de la même page
        if not contre and any(a["sens"] == "pour" and a.get("auteur") and self.docs_de(a, fait) for a in retenus):
            return "valide"  # phrase exacte de la doc de l'éditeur, relue par ce serveur : même trouvée par le petit modèle, qui n'a rien eu à juger
        gardes = [a for a in retenus if a.get("confiance", True)]  # un avis de membre, quel que soit leur nombre ou leur groupe, ne décide jamais (ni équipe, ni sans_preuve)
        proprio = next((a["confs"] for a in gardes if a.get("auteur") and a.get("proprio") and a["confs"] and not a.get("petit")), None)  # preuve du propriétaire trouvée par le petit modèle : elle ne suffit pas seule
        if proprio:  # source officielle : elle suffit, sauf contradiction prouvée ; sinon une autre clé de confiance, avec un autre site
            if any(c[1] == "officielle" for c in proprio) and not any(a["sens"] == "contre" for a in gardes):
                return "valide"
            return decider(gardes, autres=2)
        etat = self.decision(gardes)
        confiance = [a for a in gardes if not a.get("auteur")]
        forts = [a for a in confiance if not a.get("petit")]
        if not forts:
            return "a_faire"
        if etat == "valide" and not any(a["sens"] == "pour" and a["confs"] for a in forts):
            return "equipe" if len(gardes) >= AVIS_MAX else "a_faire"
        return etat

    def prochaine_a_relire(self, t0, file=None):
        """Proposition qui attend la relecture de sa source (« file » : « membres », « confiance » ou toutes) : un tour par groupe réseau (un seul groupe, même avec cent propositions, ne passe pas deux fois de suite)."""
        filtre = {"membres": " AND i.nom IS NOT NULL", "confiance": " AND i.nom IS NULL"}.get(file, "")
        with self.verrou:
            lignes = self.db.execute("SELECT COALESCE(i.groupe, t.volontaire) g, MIN(t.id) id FROM taches t LEFT JOIN inscrits i ON i.nom=t.volontaire "
                                     "WHERE t.etat='a_relire_source' AND t.controle_apres<=?" + filtre + " GROUP BY g", (t0,)).fetchall()
            if not lignes:
                return None
            g, id_ = min(((x["g"], x["id"]) for x in lignes), key=lambda x: (self.tour.get(("src", x[0]), 0), x[1]))
            self.tours += 1
            self.tour[("src", g)] = self.tours
            return self.db.execute("SELECT * FROM taches WHERE id=?", (id_,)).fetchone()

    def relire_source(self, page=None, maintenant=None, video=None, file=None):
        """Relit, depuis ce serveur (avec les limites des lectures de membres), la source et chaque page de preuve d'une proposition de membre et y retrouve la citation
        de chaque page. Réussi : le fait devient donnable (« a_faire »), ou à contrôler (« recu ») s'il porte la preuve de son auteur. Échec définitif (citation absente,
        page refusée, introuvable, réseau privé) : « refuse », avec un motif court sans adresse ni texte du fait, et le contenu du fait est vidé aussitôt.
        Page momentanément illisible : nouvel essai plus tard, puis refus après CONTROLES_MAX essais. Rend faux s'il n'y avait rien à relire."""
        t0 = maintenant or time.time()
        t = self.prochaine_a_relire(t0, file)
        if not t:
            return False
        membre = self.membre(t["volontaire"])
        page = page or (lire_page_membre if membre else lire_page)  # le choix se fait à l'appel : une clé de confiance garde ses places, un membre les siennes
        reponse = json.loads(t["reponse"]) if t["reponse"] else None
        motif = fautive = None
        sujet = ""
        for url, citation in pages_a_relire(json.loads(t["source"]), reponse):
            if C.lien_youtube(url):
                if citation:  # une vidéo n'est jamais une preuve : sa « citation » n'est jamais sautée, elle est refusée
                    motif = "citation absente"
                    break
                # une vidéo : seule « public » (yt-dlp, depuis le serveur) passe ; pas de yt-dlp ou réponse autre : refusée
                dispo = (video or functools.partial(disponibilite_video, confiance=not membre))(url)
                if dispo is None:  # yt-dlp absent, occupé ou en panne : on ne sait pas, la proposition n'est PAS vidée ; nouvel essai plus tard (toutes les heures après CONTROLES_MAX essais)
                    with self.ecrire() as db:
                        db.execute("UPDATE taches SET controles=MIN(controles+1, ?), controle_apres=? WHERE id=? AND etat='a_relire_source'",
                                   (CONTROLES_MAX, t0 + (ATTENTE_CONTROLE_S if t["controles"] + 1 < CONTROLES_MAX else 3600), t["id"]))
                    return True
                if dispo != "public":
                    motif = "video non publique"
                    break
                continue
            if not citation:  # rien n'est téléchargé tant que la page n'a pas sa citation
                motif = "citation absente"
                break
            try:
                etat = publication(url)  # Modrinth, Hangar : la fiche doit être publiée pour tous (sinon un lien non répertorié passerait)
                if etat == "refus":
                    motif = "page non publiee"
                    break
                if etat != "public":
                    raise OSError("publication inconnue")  # réseau ou réponse illisible : nouvel essai plus tard
                texte = page(url)
            except (OSError, ValueError) as e:
                if echec_definitif(e):
                    motif = "page refusee"
                    break
                if t["controles"] + 1 < CONTROLES_MAX:
                    with self.ecrire() as db:
                        db.execute("UPDATE taches SET controles=controles+1, controle_apres=? WHERE id=? AND etat='a_relire_source'", (t0 + ATTENTE_CONTROLE_S, t["id"]))
                    return True
                motif = "page illisible"
                break
            if not citation_exacte(citation, texte):
                motif, fautive = "citation absente", url  # la page existe : candidate à la fraude (3 sites différents, voir ecarter_si_tricheur)
                break
            if not sujet and (partie := qwen_doc.titre_de_partie(getattr(texte, "html", ""), citation)) and not PRIVE.search(partie):
                page_titre = C.titre_page(url)
                sujet = (page_titre if page_titre.casefold().startswith(partie.casefold() + " · ") else f"{partie} · {page_titre}")[:120]
        with self.ecrire() as db:
            if not db.execute("SELECT 1 FROM taches WHERE id=? AND etat='a_relire_source' AND volontaire IS ?", (t["id"], t["volontaire"])).fetchone():
                return True
            if sujet and not motif and not (fait := json.loads(t["fait"])).get("sujet"):  # sans sujet, le fait ne se comprend pas sans sa page ; son texte ne change pas
                t = {**t, "fait": json.dumps({**fait, "sujet": sujet}, ensure_ascii=False)}
                db.execute("UPDATE taches SET fait=? WHERE id=?", (t["fait"], t["id"]))
            republier = bool(reponse and reponse.get("republier"))  # fait déjà publié, retiré le temps de relire ses pages (retirer_publiees)
            if republier:
                if motif:  # la page a changé ou disparu : le fait ne revient pas ; son numéro n'est jamais réutilisé
                    if t["pub"]:
                        db.execute("INSERT INTO meta VALUES('pub_plancher', ?) ON CONFLICT(cle) DO UPDATE SET valeur=MAX(CAST(valeur AS INTEGER), CAST(excluded.valeur AS INTEGER))", (str(t["pub"]),))
                    db.execute("UPDATE taches SET pub=NULL WHERE id=?", (t["id"],))
                    db.execute("DELETE FROM avis WHERE tache=?", (t["id"],))
                else:  # résultat recalculé d'après les pages qui viennent d'être relues (l'ancien statut ne compte pas), avec les avis de confiance
                    fait = json.loads(t["fait"])
                    avis = self.avis(t["id"])
                    etat = self.juger(avis, fait)  # les règles d'aujourd'hui : une page relue ne suffit pas, il faut aussi les avis de confiance
                    if etat == "valide":
                        lues = [(p["url"], C.niveau(p["url"]), f"Citation : « {p['citation']} »") for p in reponse["preuves"]]
                        fin = conclusion(fait, json.loads(t["source"]), [*self.retenus(avis, fait), {"sens": "pour", "confs": lues}])
                        db.execute("UPDATE taches SET etat='valide', resultat=?, volontaire=NULL, reponse=NULL, controles=0, controle_apres=0 WHERE id=?", (json.dumps(fin, ensure_ascii=False), t["id"]))
                    else:  # ses avis ne tiennent plus : retour en file, hors publication (numéro jamais réutilisé)
                        if t["pub"]:
                            db.execute("INSERT INTO meta VALUES('pub_plancher', ?) ON CONFLICT(cle) DO UPDATE SET valeur=MAX(CAST(valeur AS INTEGER), CAST(excluded.valeur AS INTEGER))", (str(t["pub"]),))
                        db.execute("UPDATE taches SET etat=?, resultat=NULL, pub=NULL, volontaire=NULL, jeton=NULL, reponse=NULL, essais=0, controles=0, controle_apres=0 WHERE id=?", (etat, t["id"]))
                db.execute("INSERT INTO meta VALUES('generation', ?) ON CONFLICT(cle) DO UPDATE SET valeur=excluded.valeur", (secrets.token_hex(8),))
                self.signaler_retrait()
            if motif:
                db.execute("UPDATE taches SET etat='refuse', fait='{}', source='{}', reponse=NULL, volontaire=NULL, jeton=NULL, resultat=? WHERE id=?",
                           (json.dumps({"motif": motif}), t["id"]))
                if fautive:  # simple refus ; compte en fraude seulement avec 3 citations absentes sur 3 sites différents (une page modifiée après l'envoi n'est pas une fraude)
                    db.execute("INSERT INTO refus VALUES(?,?,?,?)", (t["id"], t["volontaire"], "citation absente|" + C.site(fautive), t0))
                    self.ecarter_si_tricheur(db, t["volontaire"])
            elif republier:
                pass  # déjà remis en ligne ci-dessus
            elif reponse:
                db.execute("UPDATE taches SET etat='recu', controles=0, controle_apres=0 WHERE id=?", (t["id"],))
            else:
                db.execute("UPDATE taches SET etat='a_faire', volontaire=NULL, controles=0, controle_apres=0 WHERE id=?", (t["id"],))
        return True

    # --- recontrôle des vieux faits validés (éteint tant que la ligne meta « recontrole » ne vaut pas « 1 ») ---
    def a_recontroler(self, t0):
        """[(dernier contrôle, tâche, texte du résultat)] des faits validés à revoir, les plus anciens d'abord (sans date lisible : en tête)."""
        jour = lambda n: time.strftime("%Y-%m-%d", time.localtime(t0 - n * 86400))  # noqa: E731
        vieux, vieux_date = jour(qwen_verif.REVOIR_JOURS), jour(qwen_verif.DATE_JOURS)
        with self.verrou:
            lignes = self.db.execute("SELECT t.id, t.resultat, (SELECT MAX(quand) FROM avis WHERE tache=t.id) quand FROM taches t LEFT JOIN recontroles r ON r.tache=t.id "
                                     "WHERE t.etat='valide' AND COALESCE(r.apres, 0)<=?", (t0,)).fetchall()
        sortie = []
        for t in lignes:
            f = json.loads(t["resultat"] or "{}")
            age = str(f.get("verifie_le") or f.get("date") or (time.strftime("%Y-%m-%d", time.localtime(t["quand"])) if t["quand"] else ""))
            if age <= (vieux_date if qwen_verif.DATE.search(str(f.get("texte") or "")) else vieux):
                sortie.append((age, t["id"], t["resultat"]))
        return sorted(sortie)

    def recontroler(self, page=lire_page, maintenant=None):
        """Relit la page de preuve d'UN vieux fait validé, sans IA. Phrase là : seule « verifie_le » change (même numéro de publication). Phrase absente d'une page lue :
        noté « à recontrôler », le fait reste servi. Page illisible : REESSAI_JOURS plus tard. Ne retire jamais rien. Faux s'il n'y avait rien à faire.
        shortcut: le fait noté n'est pas reprêté aux machines (il faudrait un état « validé mais en file ») ; seule la page de « preuve » est relue, pas la 2e d'un fait à deux sources."""
        t0 = maintenant or time.time()
        with self.verrou:
            if not self.db.execute("SELECT 1 FROM meta WHERE cle='recontrole' AND valeur='1'").fetchone():
                return False
            if self.db.execute("SELECT 1 FROM taches WHERE etat IN ('a_relire_source','recu') AND controle_apres<=? LIMIT 1", (t0,)).fetchone():
                return False  # jamais devant les preuves des nouveaux faits
        choix = self.a_recontroler(t0)
        if not choix:
            return False
        _, id_, resultat = choix[0]
        fait = json.loads(resultat or "{}")
        with self.verrou:
            brut = self.db.execute("SELECT fait FROM taches WHERE id=?", (id_,)).fetchone()
        url = fait.get("preuve") or ""
        phrases = [citation_de(c) for a in self.avis(id_) if a["sens"] == "pour" for c in a["confs"] if c[0] == url]
        exact = {**fait, "texte": json.loads(brut["fait"]).get("texte") or fait.get("texte")}  # sans son annonce (avec_annonce), que la citation ne contient pas
        phrases = [p for p in phrases if p and elements_cles_ok(exact, p)]  # une phrase vague, sans le chiffre du fait, ne prouve pas qu'il est encore vrai

        def noter(jours, motif):
            with self.ecrire() as db:
                db.execute("INSERT INTO recontroles VALUES(?,?,?) ON CONFLICT(tache) DO UPDATE SET apres=excluded.apres, motif=COALESCE(NULLIF(excluded.motif, ''), motif)",
                           (id_, t0 + jours * 86400, motif))
        noter(qwen_verif.REESSAI_JOURS, "")  # noté AVANT la lecture : une panne, même imprévue, ne reboucle jamais sur ce fait
        if not phrases:
            noter(qwen_verif.REVOIR_JOURS, "aucune phrase de preuve à relire")
            return True
        try:
            etat = publication(url)
            texte = page(url) if etat == "public" else None  # hors verrou : le web est lent
        except (OSError, ValueError) as e:
            etat = "refus" if echec_definitif(e) else None
        if etat == "refus":
            noter(qwen_verif.REVOIR_JOURS, "page supprimée, fermée ou illisible")
        if etat != "public":
            return True
        if any(citation_exacte(p, texte) for p in phrases):
            with self.ecrire() as db:
                if db.execute("UPDATE taches SET resultat=json_set(resultat, '$.verifie_le', ?) WHERE id=? AND etat='valide' AND resultat=?",
                              (time.strftime("%Y-%m-%d", time.localtime(t0)), id_, resultat)).rowcount:
                    db.execute("DELETE FROM recontroles WHERE tache=?", (id_,))
        else:
            noter(qwen_verif.REVOIR_JOURS, "phrase absente de la page")
        return True

    def etat_recontrole(self, maintenant=None):
        with self.verrou:
            actif = bool(self.db.execute("SELECT 1 FROM meta WHERE cle='recontrole' AND valeur='1'").fetchone())
            notes = self.db.execute("SELECT t.id, r.motif, json_extract(t.resultat, '$.preuve') preuve, json_extract(t.resultat, '$.texte') texte "
                                    "FROM recontroles r JOIN taches t ON t.id=r.tache WHERE t.etat='valide' AND r.motif<>'' ORDER BY t.id").fetchall()
        return {"actif": actif, "a_revoir": len(self.a_recontroler(maintenant or time.time())), "a_recontroler": [dict(n) for n in notes]}

    def noter_sources(self, nom, accords, maintenant=None):
        """Après /source_publique : les couples (adresse, empreinte) dont le chef a lui-même retrouvé le passage pour CETTE clé, pour SOURCE_VUE_S secondes. Jamais une autre empreinte de la même adresse."""
        t0 = maintenant or time.time()
        with self.verrou:
            if len(self.sources_vues) > 20_000:
                self.sources_vues = {k: v for k, v in self.sources_vues.items() if v > t0}
            for url, empreinte in accords:
                if isinstance(empreinte, str):
                    self.sources_vues[(nom, adresse_exacte(url), empreinte)] = t0 + SOURCE_VUE_S

    def preuves_vues(self, nom, reponse, maintenant=None):
        """La réponse sans les citations qui n'ont pas passé /source_publique pour cette clé dans les dernières minutes (même adresse, même empreinte). Une citation gardée est donc
        un passage que le chef a lui-même retrouvé dans la page, avant tout stockage ; controler la relit encore ensuite."""
        t0 = maintenant or time.time()
        with self.verrou:
            vu = lambda p: self.sources_vues.get((nom, adresse_exacte(p["url"]), C.empreinte_passage(p["citation"])), 0) > t0  # noqa: E731
            return {**reponse, **{k: [p for p in reponse[k] if vu(p)] for k in ("preuves", "preuves_contre")}}

    def source_jour(self, nom, n, maintenant=None):
        """Plafond de SOURCES_PAR_JOUR pages par jour pour une clé membre (en mémoire : un redémarrage remet à zéro). Vrai et compté si n pages tiennent encore dans la journée."""
        jour = time.strftime("%Y-%m-%d", time.gmtime(maintenant or time.time()))
        with self.verrou:
            if len(self.sources_jour) > 50_000:
                self.sources_jour.clear()
            j, deja = self.sources_jour.get(nom, (jour, 0))
            deja = deja if j == jour else 0
            if deja + n > SOURCES_PAR_JOUR:
                return False
            self.sources_jour[nom] = (jour, deja + n)
            return True

    def source_publique(self, pages, page=None, video=None, maintenant=None, confiance=False, accords=None):
        """« pages » : [{url, empreinte, longueur}] (20 au plus : le serveur HTTP le vérifie). Rend (publiques, a_retenter), deux listes d'adresses.
        Une page n'est publique que si LE SERVEUR la lit lui-même, sans session, comme n'importe qui (200, pas de réseau privé, ni 401/403/404, ni écran de connexion, ni PDF)
        ET y retrouve le passage dont le PC donne l'empreinte (contient_empreinte, calculé DANS la place de lecture). Une vidéo YouTube : « public » d'après yt-dlp, avec le temps
        qui reste à l'appel (l'empreinte est facultative). Une adresse qui n'est dans AUCUNE des deux listes est un refus sûr (le PC garde le fait chez la personne). Tout ce qui n'a pas
        pu être lu (temps de l'appel dépassé, panne, DNS, place de lecture ou yt-dlp occupé) est « a_retenter ». Aucun accord n'est gardé ; seul un refus sûr est mémorisé SOURCE_NON_S secondes.
        « confiance » : clé de confiance, qui a ses propres places de lecture."""
        t0, fin, publiques, retenter = maintenant or time.time(), time.time() + SOURCE_BUDGET_S, [], []
        base = lire_page_source_confiance if confiance else lire_page_source
        page = page or (lambda u, apres: base(u, apres, duree=max(0.5, fin - time.time())))  # la lecture ne dépasse jamais le temps restant de l'appel
        for p in pages:
            u = p.get("url") if isinstance(p, dict) else None
            if not (isinstance(u, str) and len(u) <= 2000 and re.match(r"https?://[^\s]+$", u)):
                continue  # mal formée : refus sûr
            if url_canonique(u) != u:
                continue  # adresse non canonique (fragment, paramètre libre, identifiant mal formé) : refus sûr, jamais lue
            if not C.domaine_public_connu(u):
                continue  # hors des sites publics connus : refus sûr, aucune lecture réseau (défense en profondeur)
            empreinte, longueur = p.get("empreinte"), p.get("longueur")
            video_yt = C.lien_youtube(u)
            if not video_yt and not (isinstance(empreinte, str) and re.fullmatch(r"[0-9a-f]{64}", empreinte) and type(longueur) is int and 20 <= longueur <= 2000):
                continue  # une page web sans empreinte ne prouve rien : refus sûr
            cle = (u, empreinte or "", longueur if type(longueur) is int else 0)  # la longueur en fait partie : un refus à mauvaise longueur ne masque pas la bonne
            with self.verrou:
                non = self.cache_source.get(cle, 0) > t0
            if non:
                continue
            if time.time() >= fin:  # plus de temps pour cet appel : le PC redemandera
                retenter.append(u)
                continue
            if video_yt:
                dispo = (video or functools.partial(disponibilite_video, confiance=confiance))(u, fin - time.time())  # yt-dlp compte dans le budget : temps restant, tué au délai
                if dispo == "public":
                    publiques.append(u)
                elif dispo is None:
                    retenter.append(u)  # yt-dlp occupé, absent, délai : on ne sait pas
                continue
            try:
                etat = publication(u, fin - time.time())  # fiche non publiée : refus sûr ; inconnu : à retenter (Modrinth, Hangar seulement ; les autres sites : aucun appel)
                if etat != "public":
                    if etat == "refus":
                        with self.verrou:
                            self.cache_source[cle] = t0 + SOURCE_NON_S
                    else:
                        retenter.append(u)
                    continue
                oui = page(u, lambda texte: C.contient_empreinte(texte[:TEXTE_PASSAGE_MAX], empreinte, longueur))  # dans la place de lecture
            except (OSError, ValueError) as e:
                if not echec_definitif(e):
                    retenter.append(u)  # délai, panne, DNS, trop de lectures en cours : on ne sait pas
                    continue
                oui = False
            if oui:
                publiques.append(u)
                if accords is not None:
                    accords.append((u, empreinte))  # le couple exact (adresse, empreinte) dont le passage a été retrouvé
            else:
                with self.verrou:
                    if len(self.cache_source) > 10_000:
                        self.cache_source.clear()
                    self.cache_source[cle] = t0 + SOURCE_NON_S
        return publiques, retenter

    def prochaine_a_controler(self, t0, file=None):
        """Deux files. Les réponses des clés de confiance (invitations, vérificateur) passent d'abord ; celles des clés inscrites ensuite, une fois sur
        QUART quand les deux attendent, pour que ni les unes ni les autres ne soient jamais affamées. Dans chaque file : tour par tour entre les groupes
        réseau, un seul groupe, même avec cent preuves, ne passe jamais deux fois de suite."""
        with self.verrou:
            lignes = self.db.execute("SELECT COALESCE(i.groupe, t.volontaire) g, MIN(t.id) id, i.nom IS NULL AS confiance FROM taches t "
                                     "LEFT JOIN inscrits i ON i.nom=t.volontaire WHERE t.etat='recu' AND t.controle_apres<=? GROUP BY g", (t0,)).fetchall()
            if not lignes:
                return None
            confiance, membres = [x for x in lignes if x["confiance"]], [x for x in lignes if not x["confiance"]]
            self.tours += 1
            if file == "confiance" or file == "membres":  # une boucle à part pour chaque file : un lot membre lent ne retarde jamais un avis de confiance
                file = confiance if file == "confiance" else membres
                if not file:
                    return None
            else:
                file = membres if membres and (not confiance or self.tours % QUART == 0) else confiance
            g, id_ = min(((x["g"], x["id"]) for x in file), key=lambda x: (self.tour.get(x[0], 0), x[1]))
            if len(self.tour) > 50_000:
                self.tour.clear()  # shortcut: tout oublier, rare ; chacun repart à égalité
            self.tour[g] = self.tours
            return self.db.execute("SELECT * FROM taches WHERE id=?", (id_,)).fetchone()

    def a_trancher(self):
        with self.verrou:
            return [{"numero": t["id"], "fait": json.loads(t["fait"]), "avis": self.avis(t["id"]), "indication_du_site": self.indication_site(t["id"])}
                    for t in self.db.execute("SELECT * FROM taches WHERE etat='equipe' ORDER BY id").fetchall()]

    def indication_site(self, tache):
        """Avis donnés à la main sur le site : « pour » et « contre » comptés, sans noms. Une indication pour l'équipe, jamais un avis du chef."""
        with self.verrou:
            return {sens: self.db.execute("SELECT COUNT(*) FROM votes_site WHERE tache=? AND sens=?", (tache, sens)).fetchone()[0] for sens in ("pour", "contre")}

    def trancher(self, tache, decision):
        if decision not in ("valide", "refuse"):
            raise ValueError("décision : valide ou refuse")
        with self.ecrire() as db:
            t = db.execute("SELECT * FROM taches WHERE id=? AND etat='equipe'", (tache,)).fetchone()
            if not t:
                raise ValueError("ce fait n'attend pas l'équipe")
            avis = [a for a in self.avis(tache) if a["sens"] == "pour"]
            fin = conclusion(json.loads(t["fait"]), json.loads(t["source"]), avis)
            if decision == "valide" and (len(avis) < self.minimum_equipe or not fin["preuve"]):
                raise ValueError("Il manque des preuves confirmées pour accepter cette information.")
            fin["note"] = f"Tranché par l'équipe. {fin['note']}"[:600]
            db.execute("UPDATE taches SET etat=?, resultat=? WHERE id=?", (decision, json.dumps(fin, ensure_ascii=False), tache))
            if decision == "valide":
                self.fait_valide(db, tache, time.time())

    def retirer_faits(self, numeros, annuler=False):
        """Décision du propriétaire : ces faits publiés ne sont plus servis. Le fait, sa preuve et ses avis restent ici (marque « retire » dans le résultat) ; annuler=True les republie."""
        if not isinstance(numeros, list) or not all(type(n) is int for n in numeros):
            raise ValueError("liste de numéros attendue")
        n = 0
        with self.ecrire() as db:
            for num in dict.fromkeys(numeros):
                t = db.execute("SELECT resultat, pub FROM taches WHERE id=? AND etat=?", (num, "refuse" if annuler else "valide")).fetchone()
                res = json.loads(t["resultat"] or "{}") if t else {}
                if not t or bool(res.pop("retire", False)) != annuler:
                    continue
                if annuler:  # le déclencheur « taches_pub » lui donne un numéro de publication neuf
                    db.execute("UPDATE taches SET etat='valide', resultat=? WHERE id=?", (json.dumps(res, ensure_ascii=False), num))
                else:
                    db.execute("INSERT INTO meta VALUES('pub_plancher', ?) ON CONFLICT(cle) DO UPDATE SET valeur=MAX(CAST(valeur AS INTEGER), CAST(excluded.valeur AS INTEGER))", (str(t["pub"] or 0),))
                    db.execute("UPDATE taches SET etat='refuse', pub=NULL, resultat=? WHERE id=?", (json.dumps({**res, "retire": True}, ensure_ascii=False), num))
                n += 1
            if n and not annuler:
                db.execute("INSERT INTO meta VALUES('generation', ?) ON CONFLICT(cle) DO UPDATE SET valeur=excluded.valeur", (secrets.token_hex(8),))  # les PC relisent tout : le retrait les atteint
        if n:
            self.signaler_retrait()
        return n

    def remettre_en_file(self, db, tache):
        """Un fait repart en file automatique avec un historique vierge : essais, prises (retours) et avis de membres effacés ; les avis de confiance restent."""
        db.execute("UPDATE taches SET etat='a_faire', essais=0, volontaire=NULL, jeton=NULL WHERE id=?", (tache,))
        db.execute("DELETE FROM prises WHERE tache=?", (tache,))
        db.execute("DELETE FROM avis WHERE tache=? AND volontaire IN (SELECT nom FROM inscrits)", (tache,))

    def liberer_contre(self, db):
        """Remet dans la file automatique les faits « equipe » que seuls des membres bloquent : avis de membres, « contre » non prouvé, ou retours (prendre puis rendre) de
        membres. Seule une décision étayée d'une clé de confiance garde un fait à l'équipe. Ils sont jugés de nouveau avec les règles d'aujourd'hui."""
        n = 0
        for t in db.execute("SELECT id, fait FROM taches WHERE etat='equipe'").fetchall():
            avis = self.avis(t["id"])
            if avis:
                libre = self.juger(avis, json.loads(t["fait"])) == "a_faire"
            else:
                libre = db.execute(f"SELECT COUNT(DISTINCT groupe) FROM prises WHERE tache=? AND rendu=1 AND volontaire NOT IN (SELECT nom FROM inscrits) AND {self.complet('volontaire')}", (t["id"],)).fetchone()[0] < GROUPES_ABANDON
            if libre:
                self.remettre_en_file(db, t["id"])
                n += 1
        return n

    def a_relire(self, nom):
        """{tâche: (texte, adresse, phrase, empreinte)} : faits du propriétaire en attente, prouvés par la doc officielle d'un outil mais reformulés ou traduits. Le même site ne peut pas
        donner une seconde preuve, et souvent aucun autre n'en parle : une autre clé de confiance relit la phrase déjà trouvée. Jamais son propre fait, ni un fait déjà relu ou contredit.
        shortcut: deux PC qui relisent en même temps reçoivent le même lot (la première réponse compte), à répartir si plusieurs PC de confiance relisent"""
        sortie = {}
        with self.verrou:
            lignes = self.db.execute("SELECT t.id, t.fait, a.confs FROM taches t JOIN proposes p ON p.tache=t.id JOIN avis a ON a.tache=t.id AND a.volontaire=p.auteur AND a.sens='pour' "
                                     "WHERE t.etat IN ('a_faire', 'equipe') AND p.auteur<>? AND EXISTS (SELECT 1 FROM meta WHERE cle='proprietaire:' || p.auteur) "
                                     "AND t.id NOT IN (SELECT tache FROM relectures) AND t.id NOT IN (SELECT tache FROM pieges) AND t.id NOT IN (SELECT tache FROM avis WHERE sens='contre') "
                                     "AND t.id NOT IN (SELECT tache FROM avis_modele WHERE petit=1 AND volontaire=p.auteur) ORDER BY t.id", (nom,)).fetchall()
        for t in lignes:
            fait = json.loads(t["fait"])
            for c in json.loads(t["confs"]):
                if (preuve_propre(fait, c, set(), []) and C.niveau(c[0], TOUS_LES_OUTILS) == "officielle" and not NOTE_VERSION.search(c[0]) and not CORRIGE.search(citation_de(c))):
                    sortie[t["id"]] = (fait["texte"], c[0], citation_de(c), empreinte_preuve(c))
                    break
        return sortie

    def relire(self, nom, avis, modele=None):
        """Range les relectures de cette clé de confiance, publie les faits qui passent, et rend les suivants à relire. Un petit modèle n'est pas cru : pas mesuré pour ce travail."""
        attendus = self.a_relire(nom)
        with self.ecrire() as db:
            if self.est_petit(db, nom, modele):
                return []
            faits = {a["id"]: a["tout"] for a in avis if type(a["id"]) is int and type(a["tout"]) is bool and a["id"] in attendus and a["preuve"] == attendus[a["id"]][3]}
            db.executemany("INSERT OR IGNORE INTO relectures VALUES(?,?,?,?,?)", [(i, nom, attendus[i][3], tout, time.time()) for i, tout in faits.items()])
        if faits:
            self.lots_relire.pop(nom, None)
        else:
            self.lots_relire[nom] = time.time()
        if any(faits.values()):
            self.rejuger([i for i, tout in faits.items() if tout])
        return [{"id": i, "texte": t, "url": u, "citation": c, "preuve": e} for i, (t, u, c, e) in attendus.items() if i not in faits][:RELECTURES_PAR_ENVOI]

    def rejuger(self, ids=None):
        """Juge de nouveau, avec les avis déjà là, les faits en attente (après « confiance » ou « proprietaire ») : publie ceux qui passent, ne touche pas aux autres. « ids » : seulement ceux-là. Rend leur nombre."""
        n = 0
        with self.ecrire() as db:
            for t in db.execute("SELECT id, fait, source FROM taches WHERE etat IN ('a_faire', 'equipe') AND id IN (SELECT tache FROM avis) AND id NOT IN (SELECT tache FROM pieges)").fetchall():
                if ids is not None and t["id"] not in ids:
                    continue
                fait, avis = json.loads(t["fait"]), self.avis(t["id"])
                if self.juger(avis, fait) == "valide":
                    fin = conclusion(fait, json.loads(t["source"]), self.retenus(avis, fait))
                    db.execute("UPDATE taches SET etat='valide', resultat=?, essais=0 WHERE id=?", (json.dumps(fin, ensure_ascii=False), t["id"]))
                    self.fait_valide(db, t["id"], time.time())
                    n += 1
        return n

    def equipe(self, nom, oui):
        """Machine de la maison : elle seule peut déposer et prendre dans /prives. Une clé retirée ou inconnue n'y entre pas."""
        with self.ecrire() as db:
            if not oui:
                return self.sortir_equipe(db, nom)
            if not db.execute("SELECT 1 FROM volontaires WHERE nom=? AND actif=1", (nom,)).fetchone():
                return False
            db.execute("INSERT OR REPLACE INTO meta VALUES(?, '1')", (f"equipe:{nom}",))
            return True

    def sortir_equipe(self, db, nom):
        db.execute("DELETE FROM prives WHERE auteur=?", (nom,))
        db.execute("UPDATE prives SET etat='a_faire', volontaire=NULL, jeton=NULL WHERE etat='en_cours' AND volontaire=?", (nom,))
        return db.execute("DELETE FROM meta WHERE cle=?", (f"equipe:{nom}",)).rowcount == 1

    def de_l_equipe(self, nom):
        with self.verrou:
            return self.db.execute("SELECT 1 FROM meta WHERE cle=?", (f"equipe:{nom}",)).fetchone() is not None

    def prives_pour(self, nom):
        """Faits de l'équipe que cette machine peut prendre maintenant."""
        with self.verrou:
            return self.db.execute("SELECT COUNT(*) FROM prives WHERE auteur<>:n AND quand>:vie AND (etat='a_faire' OR etat='en_cours' AND (echeance<:t OR volontaire=:n))",
                                   {"n": nom, "t": time.time(), "vie": time.time() - PRIVES_VIE_S}).fetchone()[0] if self.de_l_equipe(nom) else 0

    def prives(self, nom, d):
        """Une action de /prives ; l'appelant a vérifié que « nom » est de l'équipe. ValueError = demande mal faite."""
        action, t0 = d.get("action"), time.time()
        if action == "deposer":
            faits, propres, refuses = d.get("faits"), [], []
            if not isinstance(faits, list) or len(faits) > PRIVES_PAR_ENVOI:
                raise ValueError("liste de faits")
            for f in faits:
                source = f.get("source", {}) if isinstance(f, dict) else None
                if source is None or set(f) - {*PRIVES_CHAMPS, "source"} or not f.get("id") or not f.get("texte") or not isinstance(source, dict) or set(source) - {"url"} \
                        or any(not isinstance(f.get(k, ""), str) or len(f.get(k, "")) > n for k, n in PRIVES_CHAMPS.items()) or not isinstance(source.get("url", ""), str) or len(source.get("url", "")) > 2000:
                    raise ValueError("fait")
                texte = json.dumps(f, ensure_ascii=False)
                if PRIVE.search(texte) or C.prive(f):
                    refuses.append(f["id"])  # ce fait seulement : il ne bloque pas les autres
                    continue
                propres.append((nom, f["id"], texte, t0))
            with self.ecrire() as db:
                if db.execute("SELECT COUNT(*) FROM prives WHERE auteur=?", (nom,)).fetchone()[0] + len(propres) > PRIVES_MAX:
                    raise ValueError("trop de faits en route")
                db.executemany("INSERT OR IGNORE INTO prives(auteur, id, fait, quand) VALUES(?,?,?,?)", propres)
            return {"refuses": refuses}
        with self.ecrire() as db:
            db.execute("DELETE FROM prives WHERE quand<?", (t0 - PRIVES_VIE_S,))
            if action == "reprendre":  # case décochée : plus rien de cette machine ne reste ici
                return {"effaces": db.execute("DELETE FROM prives WHERE auteur=?", (nom,)).rowcount}
            if action == "etat":
                return {"en_route": db.execute("SELECT COUNT(*) FROM prives WHERE auteur=?", (nom,)).fetchone()[0]}
            if action == "resultats":
                return {"faits": [{"id": r["id"], "reponse": json.loads(r["reponse"]) if r["reponse"] else None}
                                  for r in db.execute("SELECT id, reponse FROM prives WHERE auteur=? AND etat='fini' ORDER BY quand LIMIT ?", (nom, PRIVES_PAR_ENVOI))]}
            if action == "recus":
                ids = d.get("ids")
                if not isinstance(ids, list) or len(ids) > PRIVES_PAR_ENVOI or not all(isinstance(i, str) for i in ids):
                    raise ValueError("ids")
                db.executemany("DELETE FROM prives WHERE auteur=? AND id=? AND etat='fini'", [(nom, i) for i in ids])
                return {"ok": True}
            if action == "prendre":
                tenus = liste_tenus(d)
                db.execute("UPDATE prives SET etat=CASE WHEN essais>=? THEN 'fini' ELSE 'a_faire' END, volontaire=NULL, jeton=NULL WHERE etat='en_cours' AND echeance<?", (PRIVES_ESSAIS, t0))
                t = db.execute("SELECT rowid AS r, * FROM prives WHERE auteur<>:n AND (etat='a_faire' OR etat='en_cours' AND volontaire=:n AND rowid NOT IN (SELECT value FROM json_each(:tenus))) "
                               "ORDER BY etat='a_faire', essais, quand LIMIT 1", {"n": nom, "tenus": json.dumps(tenus)}).fetchone()
                if not t:
                    return {"fait": None}
                jeton = t["jeton"] or secrets.token_urlsafe(16)
                if t["etat"] == "a_faire":
                    db.execute("UPDATE prives SET etat='en_cours', volontaire=?, jeton=?, echeance=?, essais=essais+1 WHERE rowid=?", (nom, jeton, t0 + DUREE_PRET_S, t["r"]))
                return {"fait": {"id": t["r"], "jeton": jeton, "fait": json.loads(t["fait"])}}
            if action in ("repondre", "rendre"):
                t = db.execute("SELECT rowid AS r, essais FROM prives WHERE rowid=? AND volontaire=? AND jeton=? AND etat='en_cours'", (d.get("id"), nom, d.get("jeton"))).fetchone() \
                    if type(d.get("id")) is int and isinstance(d.get("jeton"), str) else None
                if not t:
                    return {"resultat": "trop_tard"}
                rep = d.get("reponse") if action == "repondre" else None
                if rep is not None and (not isinstance(rep, dict) or set(rep) - {"approfondi", "statut", "preuve", "note"} or any(not isinstance(v, str) or len(v) > 8000 for v in rep.values())):
                    raise ValueError("réponse")
                fini = bool(rep) or t["essais"] >= PRIVES_ESSAIS
                db.execute("UPDATE prives SET etat=?, reponse=?, volontaire=NULL, jeton=NULL WHERE rowid=?", ("fini" if fini else "a_faire", json.dumps(rep, ensure_ascii=False) if rep else None, t["r"]))
                return {"resultat": "recu" if rep else "rendue"}
        raise ValueError("action")

    def proprietaire(self, nom, oui):
        """Vrai si le réglage est fait ; faux si la clé est inconnue ou inscrite toute seule (jamais propriétaire)."""
        with self.ecrire() as db:
            if not oui:
                return db.execute("DELETE FROM meta WHERE cle=?", (f"proprietaire:{nom}",)).rowcount == 1
            if not db.execute("SELECT 1 FROM volontaires WHERE nom=? AND role='tout' AND nom NOT IN (SELECT nom FROM inscrits)", (nom,)).fetchone():
                return False
            db.execute("INSERT OR REPLACE INTO meta VALUES(?, '1')", (f"proprietaire:{nom}",))
        return True

    def confiance(self, nom, oui):
        """Une clé inscrite devient de confiance : sa ligne « inscrits » est mise de côté dans meta, et « non » la remet. Son rôle ne change pas. Faux s'il n'y avait rien à changer."""
        cle = f"inscrit:{nom}"
        with self.ecrire() as db:
            if oui:
                i = db.execute("SELECT i.* FROM inscrits i JOIN volontaires v ON v.nom=i.nom WHERE i.nom=? AND v.actif=1", (nom,)).fetchone()
                if not i:
                    return False
                db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (cle, json.dumps(dict(i))))
                db.execute("DELETE FROM inscrits WHERE nom=?", (nom,))
                return True
            m = db.execute("SELECT valeur FROM meta WHERE cle=?", (cle,)).fetchone()
            if not m:
                return False
            i = json.loads(m["valeur"])
            db.execute(f"INSERT INTO inscrits({', '.join(i)}) VALUES({', '.join('?' * len(i))})", tuple(i.values()))
            db.execute("DELETE FROM meta WHERE cle=?", (cle,))
        return True

    def relancer(self):
        with self.ecrire() as db:  # une tâche « equipe » sans aucun avis et au maximum d'essais est une tâche que personne n'a pu faire
            n = self.liberer_contre(db)
            for t in db.execute("SELECT id FROM taches WHERE etat='abandon' OR etat='equipe' AND essais>=? AND id NOT IN (SELECT tache FROM avis)", (ESSAIS_MAX,)).fetchall():
                self.remettre_en_file(db, t["id"])
                n += 1
            return n

    def validee(self):
        with self.verrou:
            return [json.loads(t["resultat"]) for t in self.db.execute("SELECT resultat FROM taches WHERE etat='valide' ORDER BY id")]

    def preuves_auteur(self, nom, faits):
        """Preuves de la personne pour ses faits déjà dans la file (partagés avant la 0.8.2). Rend le nombre mis à contrôler."""
        n = 0
        with self.ecrire() as db:
            for f in faits:
                if not (r := reponse_auteur(f)):
                    continue
                cle = hashlib.sha256("\n".join(qwen_verif.mot_pour_mot(f)).encode()).hexdigest()
                n += db.execute("UPDATE taches SET etat='recu', volontaire=?, reponse=?, controles=0, controle_apres=0 WHERE cle=? AND etat='a_faire' "
                                "AND id IN (SELECT tache FROM proposes WHERE auteur=?) AND id NOT IN (SELECT tache FROM avis WHERE volontaire=?)",
                                (nom, json.dumps(r, ensure_ascii=False), cle, nom, nom)).rowcount
        return n

    def votes_site(self, votes, differes=None):
        """Avis donnés à la main sur le site (« C'est juste » / « C'est faux »), relus depuis son fichier de votes.
        Stockés À PART (table votes_site) : jamais un volontaire, jamais « de confiance », jamais comptés pour valider ni rejeter un fait, et aucun alias
        ne les rattache à une invitation ou à une clé. Seule l'équipe les voit, comme une indication (a_trancher). Un fait inconnu ou un piège : ligne sautée.
        Relire deux fois le même fichier ne compte rien en double. Rend le nombre d'avis ajoutés ou changés.
        « differes » (liste) reçoit le numéro « seq » des avis laissés de côté pour plus tard (votant neuf au-delà de VOTANTS_NEUFS_MAX) : ils ne doivent pas
        être accusés de réception. Un avis refusé pour de bon (mal formé, fait inconnu, piège, table pleine) est, lui, accusé : il ne reviendra pas."""
        n, nouveaux = 0, 0
        with self.ecrire() as db:
            total = db.execute("SELECT COUNT(*) FROM votes_site").fetchone()[0]
            connus = {r[0] for r in db.execute("SELECT DISTINCT nom FROM votes_site")}
            for v in votes[:VOTES_MAX]:  # le fichier vient du compte du site : chaque ligne est vérifiée, le nombre de lignes et de nouveaux noms est borné
                if not (isinstance(v, dict) and isinstance(v.get("nom"), str) and isinstance(v.get("id"), str) and 0 < len(v["nom"]) <= 100
                        and re.fullmatch(r"C[0-9]{1,9}", v["id"]) and v.get("sens") in ("pour", "contre")):
                    continue
                nom = re.sub(r"[^\w-]", "", v["nom"])[:35]
                tache = int(v["id"][1:])
                if not nom or not db.execute("SELECT 1 FROM taches WHERE id=? AND id NOT IN (SELECT tache FROM pieges)", (tache,)).fetchone():
                    continue
                if nom not in connus:
                    if nouveaux >= VOTANTS_NEUFS_MAX:
                        if differes is not None and type(v.get("seq")) is int:
                            differes.append(v["seq"])
                        continue  # un site abîmé ne fabrique pas des centaines de votants d'un coup : celui-ci reviendra dans un lot suivant
                    nouveaux += 1
                    connus.add(nom)
                if total >= VOTES_SITE_MAX and not db.execute("SELECT 1 FROM votes_site WHERE nom=? AND tache=?", (nom, tache)).fetchone():
                    continue
                cree = db.execute("INSERT INTO votes_site VALUES(?,?,?,?) ON CONFLICT(nom, tache) DO UPDATE SET sens=excluded.sens, quand=excluded.quand "
                                  "WHERE votes_site.sens<>excluded.sens", (nom, tache, v["sens"], time.time()))
                n += cree.rowcount
                total += cree.rowcount
        return n

    def ranger(self, faits):
        """Donne leur catégorie aux faits déjà là qui n'en ont pas (importés avant la 0.8.1). Rend le nombre rangé."""
        n = 0
        with self.ecrire() as db:
            for f in faits:
                if f.get("categorie") not in A.NOMS or f["categorie"] == "divers":
                    continue
                cle = hashlib.sha256("\n".join(qwen_verif.mot_pour_mot(f)).encode()).hexdigest()
                t = db.execute("SELECT id, fait FROM taches WHERE cle=?", (cle,)).fetchone()
                if t and "categorie" not in (fait := json.loads(t["fait"])):
                    db.execute("UPDATE taches SET fait=? WHERE id=?", (json.dumps({**fait, "categorie": f["categorie"]}, ensure_ascii=False), t["id"]))
                    n += 1
        return n

    def pour_site(self):
        """Faits pour le site en lecture seule : les validés, puis ceux qui attendent encore (statut « en_attente »,
        avec la page déjà relue par le chef s'il y en a une, pour que les personnes invitées puissent vérifier).
        Numéros « C… » : deux personnes peuvent avoir le même numéro F chez elles. Les faits écartés ne sortent pas.
        Un piège sort comme un fait en attente : son absence de la carte le trahirait."""
        with self.verrou:
            lignes = self.db.execute(f"SELECT id, etat, fait, source, resultat FROM taches WHERE etat NOT IN {HORS_SITE} ORDER BY id").fetchall()
            rayons = dict(self.db.execute("SELECT tache, rayon FROM rayons").fetchall())
            francais = {t: (o, fr) for t, o, fr in self.db.execute("SELECT tache, original, texte FROM traductions").fetchall()}
            pages = {}
            for a in self.db.execute("SELECT a.tache, a.confs FROM avis a JOIN proposes p ON p.tache=a.tache AND p.auteur=a.volontaire WHERE a.sens='pour' ORDER BY a.quand"):  # le lien d'une réponse reçue ne se voit jamais avant validation
                for c in json.loads(a["confs"]):
                    pages.setdefault(a["tache"], c[0])
        # rangé d'après l'adresse quand la catégorie manque ; un fait en attente, d'après sa seule source : la preuve reçue distinguerait un piège
        faits = [f if t["etat"] == "valide" else {**f, "preuve": pages.get(t["id"], "")} for t, f in zip(lignes, self.sorties(lignes))]
        faits = [{**f, "rayon": r} if A.rayon_valide(f["categorie"], r := rayons.get(t["id"])) else f for t, f in zip(lignes, faits)]
        # la phrase a changé depuis la traduction : l'original seul
        return [{**f, "fr": francais[t["id"]][1]} if t["id"] in francais and francais[t["id"]][0] == f["texte"] else f for t, f in zip(lignes, faits)]

    @staticmethod
    def sorties(lignes):
        """Les faits tels qu'ils sortent sur le site, avec leur catégorie."""
        return A.appliquer([{**json.loads(t["resultat"]), "id": f"C{t['id']}"} if t["etat"] == "valide" else
                            {**json.loads(t["fait"]), "source": json.loads(t["source"]), "id": f"C{t['id']}", "statut": "en_attente", "preuve": ""}
                            for t in lignes], {})

    def noter_rayons(self, rayons):
        """/rayons : {numéro du fait: rayon}. L'appelant a vérifié que la clé est de l'équipe. Une demande mal formée est refusée en entier ; un fait retiré
        ou un rayon d'une autre catégorie que la sienne est seulement sauté (la carte du PC peut avoir une heure de retard). Ne valide rien. Rend le nombre gardé."""
        if (not isinstance(rayons, dict) or not 0 < len(rayons) <= RAYONS_PAR_ENVOI
                or not all(re.fullmatch(r"[1-9][0-9]{0,17}", k) and isinstance(r, str) and len(r) <= 40 for k, r in rayons.items())):
            raise ValueError("rayons")
        n = 0
        with self.ecrire() as db:
            for k, r in rayons.items():
                t = db.execute(f"SELECT id, etat, fait, source, resultat FROM taches WHERE id=? AND etat NOT IN {HORS_SITE}", (int(k),)).fetchone()
                if t and A.rayon_valide(self.sorties([t])[0]["categorie"], r):
                    db.execute("INSERT OR REPLACE INTO rayons VALUES(?,?)", (t["id"], r))
                    n += 1
        return n

    def revoir_traductions(self):
        """Une fois par version du contrôle, au démarrage : une traduction gardée avant, que le contrôle d'aujourd'hui refuse, est oubliée. Une machine de l'équipe la refait ; l'original s'affiche en attendant."""
        T = qwen_verif.qwen_tri
        with self.verrou:
            if self.db.execute("SELECT 1 FROM meta WHERE cle='controle_traductions' AND valeur=?", (str(T.CONTROLE_TRADUCTIONS),)).fetchone():
                return 0
            lignes = self.db.execute("SELECT tache, original, texte FROM traductions").fetchall()
        faux = [(t, o, fr) for t, o, fr in lignes if not T.traduction_sure(o, fr)]  # hors verrou : une à deux secondes
        with self.ecrire() as db:
            db.executemany("DELETE FROM traductions WHERE tache=? AND original=? AND texte=?", faux)
            db.execute("INSERT INTO meta VALUES('controle_traductions', ?) ON CONFLICT(cle) DO UPDATE SET valeur=excluded.valeur", (str(T.CONTROLE_TRADUCTIONS),))
        return len(faux)

    def noter_traductions(self, traductions):
        """/traductions : {numéro du fait: sa phrase en français}. L'appelant a vérifié que la clé est de l'équipe. Une demande mal formée est refusée en entier ;
        un fait retiré ou une traduction qui change un chiffre, une commande ou le sens est seulement sauté. Le fait lui-même ne change pas. Rend le nombre gardé."""
        if (not isinstance(traductions, dict) or not 0 < len(traductions) <= TRADUCTIONS_PAR_ENVOI
                or not all(re.fullmatch(r"[1-9][0-9]{0,17}", k) and isinstance(fr, str) and 0 < len(fr) <= 2000 for k, fr in traductions.items())):
            raise ValueError("traductions")
        n = 0
        with self.ecrire() as db:
            for k, fr in traductions.items():
                t = db.execute(f"SELECT id, etat, fait, source, resultat FROM taches WHERE id=? AND etat NOT IN {HORS_SITE}", (int(k),)).fetchone()
                if t and qwen_verif.qwen_tri.traduction_sure(texte := self.sorties([t])[0]["texte"], fr) and not PRIVE.search(fr):
                    db.execute("INSERT OR REPLACE INTO traductions VALUES(?,?,?)", (t["id"], texte, fr))
                    n += 1
        return n

    def carte(self):
        """La carte préparée par site/web.py preparer, relue seulement quand le fichier change."""
        p = self.dossier / "site" / "carte.json"
        try:
            marque = p.stat().st_mtime_ns
        except OSError:
            return {"version": "", "morceaux": []}
        gardee = getattr(self, "_carte", None)
        if not gardee or gardee[0] != marque:
            self._carte = gardee = (marque, json.loads(p.read_text(encoding="utf-8")))
        return gardee[1]

    def a_valider(self):
        """Faits qui ont au moins un avis et attendent la suite. À part, jamais mélangés à la base validée."""
        with self.verrou:
            return [{**conclusion(json.loads(t["fait"]), json.loads(t["source"]), avis), "avis": len(avis), "attend": "l'équipe" if t["etat"] == "equipe" else "d'autres personnes"}
                    for t in self.db.execute("SELECT * FROM taches WHERE etat IN ('a_faire','en_cours','recu','equipe') AND id NOT IN "
                                             "(SELECT tache FROM pieges) ORDER BY id").fetchall() if (avis := self.avis(t["id"]))]

    def volontaires(self):
        """Pour l'équipe seulement, jamais envoyé sur le réseau : un volontaire ne doit pas savoir qu'il a eu un piège."""
        with self.verrou:
            return [dict(v) for v in self.db.execute(
                "SELECT nom, actif=1 AS actif, (SELECT COUNT(*) FROM avis WHERE volontaire=nom AND tache NOT IN (SELECT tache FROM pieges)) avis, "
                "(SELECT COUNT(*) FROM refus WHERE volontaire=nom) preuves_inventees, "
                "(SELECT COUNT(*) FROM avis WHERE volontaire=nom AND tache IN (SELECT tache FROM pieges)) pieges_recus, "
                "(SELECT COUNT(*) FROM avis WHERE volontaire=nom AND sens='pour' AND tache IN (SELECT tache FROM pieges)) pieges_rates "
                "FROM volontaires ORDER BY nom")]

    def pour(self, nom, profil="complet", maintenant=None):
        """Nombre de vraies tâches que ce volontaire peut faire maintenant."""
        with self.verrou:
            t0 = time.time() if maintenant is None else maintenant
            if not self.peut_verifier(self.db, nom, t0):
                return 0
            return self.db.execute(
                "SELECT COUNT(*) FROM taches WHERE "
                "(" + DONNABLE + " OR etat='en_cours' AND volontaire=:nom AND echeance>=:t) AND "
                + self.permis.format("NOT IN") + " AND " + BESOIN,
                {"nom": nom, "t": t0, "profil": profil, "conf": 0 if self.db.execute("SELECT 1 FROM inscrits WHERE nom=?", (nom,)).fetchone() else 1}).fetchone()[0]

    def noter_mesures(self, nom, lignes, alertes=(), pc=None):
        """Totaux du jour d'un PC, remplacés à chaque envoi. Opérations d'une liste fermée et nombres : aucun texte libre n'entre."""
        jours = {time.strftime("%Y-%m-%d", time.localtime(time.time() - j * 86400)) for j in range(-1, mesures.JOURS_ENVOYES + 2)}  # un jour de marge : le PC et le serveur n'ont pas la même heure
        if not isinstance(lignes, list) or len(lignes) > len(jours) * len(mesures.CLES):
            raise ValueError("mesures")
        for l in lignes:
            if not (isinstance(l, list) and len(l) == 5 and isinstance(l[0], str) and l[0] in jours and isinstance(l[1], str) and l[1] in mesures.CLES and type(l[2]) is int and 0 < l[2] < 10**7
                    and type(l[3]) in (int, float) and 0 <= l[3] < 10**8 and type(l[4]) is int and 0 <= l[4] <= l[2]):
                raise ValueError("mesure")
        if not isinstance(alertes, (list, tuple)) or len(alertes) > mesures.ALERTES_MAX or not mesures.pc_valide({} if pc is None else pc):
            raise ValueError("alertes")
        for a in alertes:
            if not (isinstance(a, list) and len(a) == 4 and all(isinstance(x, str) for x in a[:3]) and a[0] in jours and mesures.VERSION.fullmatch(a[1]) and mesures.ALERTE.fullmatch(a[2]) and type(a[3]) is int and 0 < a[3] < 10**7):
                raise ValueError("alerte")
        with self.ecrire() as db:
            db.executemany("INSERT OR REPLACE INTO mesures VALUES(?,?,?,?,?,?)", [(j, nom, c, n, s, e) for j, c, n, s, e in lignes])
            if db.execute("SELECT COUNT(*) FROM alertes WHERE nom=?", (nom,)).fetchone()[0] < ALERTES_PAR_PC:
                db.executemany("INSERT OR REPLACE INTO alertes VALUES(?,?,?,?,?)", [(j, nom, v, c, n) for j, v, c, n in alertes])
            if pc:
                db.execute("INSERT OR REPLACE INTO pcs VALUES(?,?,?)", (nom, json.dumps(pc), time.time()))

    def a_regarder(self, vu=False, maintenant=None):
        """Ce que le propriétaire devrait regarder, une phrase par problème, le plus répandu d'abord. vu=True : tout est noté comme traité ;
        une erreur ne revient alors que si une version plus récente que celles déjà vues la refait, un taux d'échec au bout de 7 jours."""
        t0 = maintenant or time.time()
        jour = lambda n: time.strftime("%Y-%m-%d", time.localtime(t0 - n * 86400))  # noqa: E731
        num = lambda v: tuple(map(int, v.split(".")))  # noqa: E731
        with self.verrou:
            if not vu and maintenant is None and t0 - self.regarde[0] < 600:
                return self.regarde[1]
            ligne = self.db.execute("SELECT valeur FROM meta WHERE cle='alertes_vues'").fetchone()
            vues = json.loads(ligne["valeur"]) if ligne else {}
            publiee = self.db.execute("SELECT valeur FROM meta WHERE cle='version_publiee'").fetchone()
            derniere = num(publiee["valeur"]) if publiee and publiee["valeur"] else (9999,) * 3
            trouves = {}
            for a in self.db.execute("SELECT nom, version, cle, n FROM alertes WHERE jour>=?", (jour(7),)):
                if not num(vues.get(a["cle"], "0.0.0")) < num(a["version"]) <= derniere:  # déjà traitée, ou version inventée : elle cacherait les vraies après « vu »
                    continue
                x = trouves.setdefault(a["cle"], [0, set(), "0.0.0"])
                x[0], x[2] = x[0] + a["n"], max(x[2], a["version"], key=num)
                x[1].add(a["nom"])
            dits = [(len(pcs), n, f"{cle} : {n} fois sur {len(pcs)} PC, version {v}", cle, v) for cle, (n, pcs, v) in trouves.items()]
            for r in self.db.execute("SELECT cle, SUM(n) n, SUM(echecs) e, COUNT(DISTINCT nom) p FROM mesures WHERE jour>=? GROUP BY cle HAVING SUM(n)>=20 AND SUM(echecs)*5>=SUM(n)", (jour(2),)):
                if r["cle"] == "fait rendu":  # ce nom ne sert qu'aux faits rendus : comparés à tous les faits pris, sinon c'est toujours presque 100 %
                    pris = r["n"] + self.db.execute("SELECT COALESCE(SUM(n), 0) FROM mesures WHERE jour>=? AND cle='fait vérifié'", (jour(2),)).fetchone()[0]
                    if r["e"] * 5 < pris:
                        continue
                    r = {**dict(r), "n": pris}
                if t0 - vues.get("échecs " + r["cle"], 0) > 7 * 86400:
                    dits.append((r["p"], r["e"], f"« {r['cle']} » échoue {100 * r['e'] // r['n']} % du temps ({r['e']} sur {r['n']} en 3 jours)", "échecs " + r["cle"], t0))
            n, dernier = self.db.execute("SELECT COUNT(*), MAX(id) FROM rapports WHERE id>?", (vues.get("rapports", 0),)).fetchone()
            if n:
                dits.append((10**6, n, f"{n} rapport(s) d'aide à lire", "rapports", dernier))
            dits.sort(key=lambda x: (-x[0], -x[1], x[2]))
            if vu:
                with self.ecrire() as db:
                    db.execute("INSERT OR REPLACE INTO meta VALUES('alertes_vues', ?)", (json.dumps({**vues, **{x[3]: x[4] for x in dits}}, ensure_ascii=False),))
            self.regarde = (t0, [] if vu else [x[2] for x in dits[:REGARDER_MAX]])
            return [x[2] for x in dits[:REGARDER_MAX]]

    def situation(self, nom, code, version, panne=None):
        """Garde la dernière raison seulement ; un code inconnu (PC plus récent que ce serveur) devient « autre »."""
        version = version if isinstance(version, str) and re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,4}){2}", version) else ""
        with self.verrou, self.ecrire() as db:
            db.execute("INSERT OR REPLACE INTO situations VALUES(?,?,?,?)", (nom, code if code in RAISONS else "autre", version, time.time()))
            if isinstance(panne, str) and panne in PANNES:
                db.execute("DELETE FROM pannes WHERE jour<?", (time.strftime("%Y-%m-%d", time.localtime(time.time() - PANNES_JOURS * 86400)),))
                db.execute("INSERT INTO pannes VALUES(?,?,?,1) ON CONFLICT DO UPDATE SET n=n+1", (time.strftime("%Y-%m-%d"), nom, panne))

    def version_publiee(self, version=None):
        """Dernière version d'Argoveil annoncée aux PC connectés ("" = aucune) ; chaque PC va ensuite la chercher et la contrôler sur GitHub."""
        with self.verrou:
            if version is not None:
                if not re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,4}){2}", version):
                    raise ValueError("version attendue : 0.9.24")
                with self.ecrire() as db:
                    db.execute("INSERT OR REPLACE INTO meta VALUES('version_publiee', ?)", (version,))
            x = self.db.execute("SELECT valeur FROM meta WHERE cle='version_publiee'").fetchone()
            return x["valeur"] if x else ""

    def etat_membre(self, nom, profil):
        with self.verrou:
            nombre = self.pour(nom, profil)
            i = self.db.execute("SELECT travail_depuis FROM inscrits WHERE nom=?", (nom,)).fetchone()
            t0 = time.time()
            debut = i["travail_depuis"] if i else None
            if i and debut is None and nombre:
                with self.ecrire() as db:
                    self.noter_travail(db, nom, t0)
                debut = t0
            limite = debut + INACTIVITE_S if debut is not None else None
            etats = dict(self.db.execute("SELECT etat, COUNT(*) FROM proposes JOIN taches ON id=tache WHERE auteur=? AND NOT (etat='refuse' AND COALESCE(resultat, '') LIKE '%\"retire\": true%') GROUP BY etat", (nom,)).fetchall())
            valides, refuses = etats.pop("valide", 0), etats.pop("refuse", 0) + etats.pop("expire", 0)
            etat = {
                "apports": {"valides": valides, "attente": sum(etats.values()), "refuses": refuses},
                "pour_toi": nombre,
                "acces_jusqu_au": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(limite)) if limite is not None else None,
                "prevenir": limite is not None and 0 < limite - t0 <= PREAVIS_S,
            }
        # hors verrou (0,1 s), et à part de « pour_toi » : un ancien PC chargerait son IA chaque minute pour rien
        etat["a_relire"] = (profil == "complet" and not i and not nombre and "/relire" in self.chemins(nom)
                            and t0 - self.lots_relire.get(nom, 0) >= RELECTURE_ATTENTE_S and bool(self.a_relire(nom)))
        etat["prives"] = self.prives_pour(nom) if profil == "complet" else 0
        etat["ensemble"] = etat["equipe"] = self.de_l_equipe(nom)  # ensemble : plusieurs faits à la fois ; equipe : la case « mes autres machines » ne s'affiche que là
        if etat["equipe"]:
            etat["a_regarder"] = self.a_regarder()
        return etat

    def etat(self):
        with self.verrou:
            taches = {e: 0 for e in ("a_faire", "en_cours", "recu", "valide", "sans_preuve", "equipe", "refuse", "abandon")}  # « expire » n'apparaît que s'il y en a
            taches.update(self.db.execute("SELECT etat, COUNT(*) FROM taches WHERE id NOT IN (SELECT tache FROM pieges) GROUP BY etat").fetchall())
            return {"taches": taches, "refus": self.db.execute("SELECT COUNT(*) FROM refus").fetchone()[0],
                    "volontaires": self.db.execute("SELECT COUNT(*) FROM volontaires WHERE actif=1").fetchone()[0],
                    "actifs_10_min": self.db.execute("SELECT COUNT(*) FROM volontaires WHERE actif=1 AND vu>?", (time.time() - 600,)).fetchone()[0]}


# ---------- réseau ----------
class Compteur:
    """Demandes par adresse sur la dernière minute ; au plus « adresses » adresses gardées (la plus ancienne part)."""
    def __init__(self, maxi, adresses=10_000):
        self.maxi, self.adresses, self.vus, self.verrou = maxi, adresses, {}, threading.Lock()

    def plein(self, adresse, t=None):
        t = time.time() if t is None else t
        with self.verrou:
            return sum(x > t - 60 for x in self.vus.get(adresse, ())) >= self.maxi

    def accepte(self, adresse, t=None):
        t = time.time() if t is None else t
        with self.verrou:
            q = [x for x in self.vus.pop(adresse, []) if x > t - 60]  # pop puis remise : l'ordre du dictionnaire suit l'activité
            if len(self.vus) >= self.adresses:
                del self.vus[next(iter(self.vus))]
            ok = len(q) < self.maxi
            self.vus[adresse] = q + [t] if ok else q
            return ok


def cle_adresse(a):
    """IPv6 comptée par préfixe /64 (une machine en a des milliards), IPv4 telle quelle."""
    try:
        ip = ipaddress.ip_address(a.split("%")[0])
    except ValueError:
        return a[:64]
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return str(ipaddress.ip_network(f"{ip}/64", strict=False)) if ip.version == 6 else str(ip)


def groupe_adresse(a, v4=24, v6=48):
    """Groupe d'adresses d'une personne (adresse déjà passée par cle_adresse) : /24 en IPv4, /48 en IPv6 (un abonné en reçoit un /56 ou un /48 entier)."""
    try:
        n = ipaddress.ip_network(a, strict=False)
    except ValueError:
        return a[:64]
    pref = v4 if n.version == 4 else v6
    return str(n.supernet(new_prefix=pref) if n.prefixlen > pref else n)


class Serveur(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, *a, **k):
        self.places = threading.BoundedSemaphore(CONNEXIONS_MAX)  # un fil par connexion, mais plafonné
        super().__init__(*a, **k)

    def process_request(self, demande, adresse):
        if self.places.acquire(blocking=False):
            try:
                return super().process_request(demande, adresse)
            except BaseException:
                self.places.release()  # le fil n'a pas démarré : sans cela la place resterait prise
                raise
        try:
            demande.settimeout(1)
            demande.sendall(b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        except OSError:
            pass
        self.shutdown_request(demande)

    def handle_error(self, demande, adresse):
        if not isinstance(sys.exc_info()[1], OSError):  # connexion coupée (délai, client parti) : rien à raconter
            super().handle_error(demande, adresse)

    def process_request_thread(self, demande, adresse):
        def fermer():  # durée totale d'une connexion : un client qui envoie un octet de temps en temps ne garde pas sa place
            try:
                demande.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        coupe = threading.Timer(DUREE_CONNEXION_S, fermer)
        coupe.daemon = True
        coupe.start()
        try:
            super().process_request_thread(demande, adresse)
        finally:
            coupe.cancel()
            self.places.release()


def serveur(chef, ip="127.0.0.1", port=PORT, secret_proxy=None):
    """secret_proxy (bytes) : ce que Caddy pose dans l'en-tête X-Argoveil-Proxy. Sans lui (ou s'il est faux), X-Forwarded-For n'est jamais cru :
    l'adresse est celle de la connexion, et 127.0.0.1 n'a aucun privilège (un seul groupe réseau pour tous ceux qui s'y présentent)."""
    echecs, adresses = Compteur(ECHECS_PAR_MINUTE), Compteur(ADRESSE_PAR_MINUTE)
    par_cle = Compteur(CLE_PAR_MINUTE)
    # deux réserves : les plafonds « pour tout le monde » ne s'appliquent qu'aux clés inscrites (m-…) ; les clés de confiance ont les leurs
    toutes = {True: Compteur(TOUTES_PAR_MINUTE), False: Compteur(TOUTES_CONFIANCE_PAR_MINUTE)}
    validee_cle, validee_toutes = Compteur(VALIDEE_CLE_PAR_MINUTE), {True: Compteur(VALIDEE_PAR_MINUTE), False: Compteur(VALIDEE_CONFIANCE_PAR_MINUTE)}
    lectures = {True: threading.BoundedSemaphore(LECTURES_SIMULTANEES), False: threading.BoundedSemaphore(LECTURES_CONFIANCE)}
    en_lecture, en_source, verrou_lecture = set(), set(), threading.Lock()

    class Porte(BaseHTTPRequestHandler):
        timeout = PAUSE_OCTETS_S  # une connexion qui n'envoie rien (ou ses en-têtes au compte-gouttes) est coupée vite

        def repondre(self, code, d):
            ferme = not getattr(self, "corps_lu", False)  # réponse avant lecture de l'envoi (401, 403, 429…) : jamais d'attente du corps, la connexion est fermée
            corps = json.dumps(d, ensure_ascii=False).encode()
            self.send_response(code)
            if code == 429:
                self.send_header("Retry-After", "60")
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(corps)))
            if ferme:
                self.send_header("Connection", "close")
                self.close_connection = True
            self.end_headers()
            self.wfile.write(corps)
            if ferme:  # ce qui est déjà arrivé est jeté sans attendre (sinon la fermeture réinitialise la connexion avant que le PC lise la réponse)
                try:
                    self.connection.setblocking(False)
                    self.connection.recv(CORPS_MAX)
                except OSError:
                    pass

        def lire_corps(self, taille):
            """Le corps en entier, au plus CORPS_LECTURE_S secondes AU TOTAL ; sinon TimeoutError."""
            fin, brut = time.monotonic() + CORPS_LECTURE_S, b""
            try:
                while len(brut) < taille:
                    reste = fin - time.monotonic()
                    if reste <= 0:
                        raise TimeoutError("corps trop lent")
                    self.connection.settimeout(reste)
                    bloc = self.rfile.read1(taille - len(brut))
                    if not bloc:
                        raise ConnectionError("corps incomplet")
                    brut += bloc
            finally:
                self.connection.settimeout(PAUSE_OCTETS_S)
            return brut

        def adresse_client(self):
            a = self.client_address[0]
            if (secret_proxy and a in ("127.0.0.1", "::1")  # derrière Caddy, qui prouve que c'est lui : la vraie adresse est la dernière de X-Forwarded-For
                    and hmac.compare_digest(self.headers.get(EN_TETE_PROXY, "").encode("utf-8", "replace"), secret_proxy)):
                a = self.headers.get("X-Forwarded-For", a).split(",")[-1].strip()
            return cle_adresse(a)

        def do_POST(self):
            adresse = self.adresse_client()
            if self.path == "/inscrire":  # sans clé : rend une clé « membre » neuve, une seule fois ; jamais de nom choisi par le PC
                if echecs.plein(adresse):
                    return self.repondre(429, {"erreur": "trop d'essais, réessaie dans une minute"})
                if not adresses.accepte(adresse):
                    return self.repondre(429, {"erreur": "trop de demandes, réessaie dans une minute"})
                if not chef.reglage("inscription"):
                    return self.repondre(403, {"erreur": "inscriptions fermées pour l'instant"})
                cle = chef.inscrire(adresse)
                if not cle:
                    echecs.accepte(adresse)  # un PC qui insiste finit aussi bloqué une minute
                    return self.repondre(429, {"erreur": "trop d'inscriptions aujourd'hui, réessaie demain"})
                return self.repondre(200, {"cle": cle})
            # plus aucune lecture sans clé depuis la 0.9.0 (/lecture compris) : la base commune se lit avec une clé, en échange d'aide
            entete = self.headers.get("Authorization", "")
            nom, expire = chef.authentifier(entete[7:] if entete.startswith("Bearer ") else "")  # préfixe exact, sans espace ni casse en trop
            if expire:
                return self.repondre(401, {"erreur": "Accès retiré : aucune aide depuis 30 jours. Réinscris-toi depuis Argoveil.", "code": "acces_retire"})  # le PC se réinscrit tout seul (/inscrire : mêmes plafonds)
            if not nom:
                if echecs.plein(adresse):
                    return self.repondre(429, {"erreur": "trop d'essais, réessaie dans une minute"})
                echecs.accepte(adresse)
                return self.repondre(401, {"erreur": "clé refusée", "code": "cle_refusee"})
            membre = chef.membre(nom)  # les clés de confiance ne sont arrêtées ni par les échecs ni par le plafond de l'adresse (un site compromis, sur 127.0.0.1 comme elles, les épuiserait)
            if membre and echecs.plein(adresse):
                return self.repondre(429, {"erreur": "trop d'essais, réessaie dans une minute"})
            if membre and not adresses.accepte(adresse):
                return self.repondre(429, {"erreur": "trop de demandes, réessaie dans une minute"})
            if self.path not in chef.chemins(nom):  # rôle absent ou inconnu : aucune route
                return self.repondre(403, {"erreur": "cette clé ne permet pas cela"})
            if not (par_cle.accepte(nom) and toutes[membre].accepte("*")):
                return self.repondre(429, {"erreur": "trop de demandes, réessaie dans une minute"})
            try:
                taille = int(self.headers.get("Content-Length", ""))
                if not 0 <= taille <= CORPS_MAX:
                    return self.repondre(413, {"erreur": "envoi trop gros"})
                try:
                    brut = self.lire_corps(taille)
                except OSError:
                    return self.repondre(408, {"erreur": "envoi trop lent"})
                self.corps_lu = True
                d = json.loads(brut or b"{}")
                profil_annonce = d.get("profil")
                chef.compter_travail(nom, profil_annonce if profil_annonce in ("complet", "potato") else None)
                if self.path in ("/tache", "/etat"):
                    profil = d.get("profil", "complet")  # sans profil = ancien logiciel (0.8.x) = complet
                    if profil not in ("complet", "potato"):
                        raise ValueError("profil")
                    chef.noter_profil(nom, profil)
                    if self.path == "/tache":
                        return self.repondre(200, {"tache": chef.donner(nom, profil=profil, tenus=liste_tenus(d))})
                    if isinstance(d.get("raison"), str):
                        chef.situation(nom, d["raison"], d.get("version"), d.get("panne"))
                    return self.repondre(200, {**chef.etat(), **chef.etat_membre(nom, profil), "version_publiee": chef.version_publiee()})
                if self.path == "/proposer":
                    faits = d["faits"]
                    if not isinstance(faits, list) or len(faits) > PROPOSES_PAR_ENVOI:
                        raise ValueError("liste de faits")
                    resultats, ids = [], []
                    ajoutes = chef.proposer(nom, faits, resultats, ids, d.get("modele") if d.get("modele") in ("petit", "fort") else None)
                    return self.repondre(200, {"ajoutes": ajoutes, "resultats": resultats, "ids": ids})  # « ajoutes » pour les anciens PC ; « ids » : les id acquittés, même ordre que « resultats »
                if self.path == "/source_publique":
                    pages = d["pages"]  # « urls » seul n'est plus accepté : sans empreinte, rien ne prouve que la page est celle du passage
                    if not isinstance(pages, list) or len(pages) > SOURCES_PAR_APPEL:
                        raise ValueError("liste de pages")
                    if not _SOURCES_APPELS[membre].acquire(blocking=False):  # travail plafonné pour la route entière (membres et confiance à part) : plein = refus tout de suite, sans attente
                        return self.repondre(429, {"erreur": "trop d'appels en cours, réessaie dans un moment"})
                    try:
                        with verrou_lecture:  # un seul appel à la fois par clé
                            libre = nom not in en_source
                            en_source.add(nom)
                        if not libre:
                            return self.repondre(429, {"erreur": "un appel est déjà en cours, réessaie dans un moment"})
                        try:
                            if membre and not chef.de_l_equipe(nom) and not chef.source_jour(nom, len(pages)):  # machine du propriétaire : sans plafond ; le quota du jour n'est débité qu'une fois l'appel admis
                                return self.repondre(429, {"erreur": "trop de pages vérifiées aujourd'hui, réessaie demain"})
                            accords = []
                            publiques, a_retenter = chef.source_publique(pages, confiance=not membre, accords=accords)
                            chef.noter_sources(nom, accords)
                        finally:
                            with verrou_lecture:
                                en_source.discard(nom)
                    finally:
                        _SOURCES_APPELS[membre].release()
                    return self.repondre(200, {"publiques": publiques, "a_retenter": a_retenter})
                if self.path == "/validee":
                    # PC 0.9.0 : {"apres_pub": N} (0 au départ) ; PC 0.8.x : {"depuis": N}, ancien parcours par numéro « n »
                    cle_num = "apres_pub" if "apres_pub" in d else "depuis"
                    depuis = d.get(cle_num, 0)
                    if type(depuis) is not int or not 0 <= depuis < 2**63:
                        raise ValueError(cle_num)
                    if not (validee_cle.accepte(nom) and validee_toutes[membre].accepte("*")):
                        return self.repondre(429, {"erreur": "trop de lectures, réessaie dans une minute"})
                    with verrou_lecture:  # une lecture à la fois par clé, et LECTURES_SIMULTANEES en tout (réserve à part pour les clés de confiance)
                        pris = nom not in en_lecture and lectures[membre].acquire(blocking=False)
                        if pris:
                            en_lecture.add(nom)
                    if not pris:
                        return self.repondre(429, {"erreur": "une lecture est déjà en cours, réessaie dans un moment"})
                    try:
                        for _ in range(3):  # le lot et sa génération doivent aller ensemble : si la génération change pendant la lecture (republication), on relit le lot
                            avant = chef.generation()
                            faits, suite = chef.validee_apres(depuis) if cle_num == "apres_pub" else (chef.validee_depuis(depuis), False)
                            generation = chef.generation()
                            if generation == avant:
                                break
                        nums = [f["pub"] for f in faits if f.get("pub") is not None]
                        # pub_max : le plus grand numéro de publication de CETTE réponse (le numéro demandé s'il n'y en a pas) : « apres_pub = pub_max » ne saute jamais un fait
                        pub_max = max(nums, default=depuis if cle_num == "apres_pub" else 0)
                        if nums:  # seulement un numéro vraiment publié : un « apres_pub » inventé ne doit pas faire croire à une restauration
                            chef.noter_pub_vu(max(nums))
                        # generation : change si la base est restaurée ; un PC qui en voit une autre repart de apres_pub=0
                        return self.repondre(200, {"faits": publics(faits), "pub_max": pub_max, "suite": suite, "generation": generation})
                    finally:
                        with verrou_lecture:
                            en_lecture.discard(nom)
                            lectures[membre].release()
                if self.path == "/carte":  # fichier déjà prêt (site_commune.sh), lu par morceaux ; même version = réponse vide
                    version, i = d.get("version", ""), d.get("morceau", 0)
                    if not isinstance(version, str) or type(i) is not int or i < 0:
                        raise ValueError("carte")
                    if not (validee_cle.accepte(nom) and validee_toutes[membre].accepte("*")):
                        return self.repondre(429, {"erreur": "trop de lectures, réessaie dans une minute"})
                    c = chef.carte()
                    if version == c["version"] or i >= len(c["morceaux"]):
                        return self.repondre(200, {"version": c["version"]})
                    return self.repondre(200, {"version": c["version"], "nombre": len(c["morceaux"]), "texte": c["morceaux"][i]})
                if self.path == "/prives":
                    if not chef.de_l_equipe(nom):
                        return self.repondre(403, {"erreur": "réservé aux machines de la maison"})
                    r = chef.prives(nom, d)
                    if r.get("fait"):
                        r["fait"]["pages"] = index_docs.pour_fait(chef.dossier, r["fait"]["fait"])  # travail préparé, comme pour /tache
                    return self.repondre(200, r)
                if self.path == "/traductions":
                    if not chef.de_l_equipe(nom):
                        return self.repondre(403, {"erreur": "réservé aux machines de la maison"})
                    return self.repondre(200, {"notes": chef.noter_traductions(d["traductions"])})
                if self.path == "/rayons":
                    if not chef.de_l_equipe(nom):
                        return self.repondre(403, {"erreur": "réservé aux machines de la maison"})
                    return self.repondre(200, {"notes": chef.noter_rayons(d["rayons"])})
                if self.path == "/mesures":
                    chef.noter_mesures(nom, d["lignes"], d.get("alertes", ()), d.get("pc"))
                    return self.repondre(200, {"ok": True})
                if self.path == "/rapport":
                    n = chef.rapport(nom, d["texte"])
                    return self.repondre(200, {"recu": n}) if n else self.repondre(429, {"erreur": "trop de rapports aujourd'hui, réessaie demain"})
                if self.path == "/relire":  # clés de confiance seulement : la phrase d'un fait pas encore publié ne va pas à un inconnu
                    if membre:
                        return self.repondre(403, {"erreur": "cette clé ne permet pas cela"})
                    avis = d.get("avis", [])
                    if not isinstance(avis, list) or len(avis) > RELECTURES_PAR_ENVOI:
                        raise ValueError("liste de relectures")
                    return self.repondre(200, {"faits": chef.relire(nom, avis, d.get("modele"))})
                if self.path == "/video":
                    if d.get("sait") is not True:  # le PC doit dire qu'il sait regarder une vidéo (0.9.63) ; un PC plus ancien n'en reçoit plus jusqu'à sa mise à jour
                        return self.repondre(200, {"video": None, "manques": None})
                    with chef.ecrire() as db:  # pour la page de gestion : ce PC prend des vidéos
                        db.execute("INSERT OR REPLACE INTO meta VALUES(?, ?)", ("videos:" + nom, str(time.time())))
                    v = chef.donner_video(nom, tiktok=d.get("tiktok") is True)
                    return self.repondre(200, {"video": v, "manques": chef.sujet_a_completer(nom) if not v or d.get("manques") is True else None})
                if self.path == "/videos_manques":
                    return self.repondre(200, {"notees": chef.noter_manques(nom, d["theme"], d["notions"])})
                if self.path == "/video_finie":
                    if not (isinstance(d["id"], str) and isinstance(d["jeton"], str) and type(d["ok"]) is bool):
                        raise ValueError("vidéo mal désignée")
                    return self.repondre(200, {"notee": chef.finir_video(nom, d["id"], d["jeton"], d["ok"])})
                if self.path not in ("/reponse", "/rendre"):
                    return self.repondre(404, {"erreur": "inconnu"})
                id_, jeton = d["id"], d["jeton"]
                if type(id_) is not int or not 0 < id_ < 2**63 or not isinstance(jeton, str):
                    raise ValueError("tâche mal désignée")
                if self.path == "/rendre":
                    return self.repondre(200, {"rendue": chef.rendre(nom, id_, jeton, panne=d.get("panne"))})
                return self.repondre(200, {"resultat": chef.recevoir(nom, id_, jeton, chef.preuves_vues(nom, lire_reponse(d)))})
            except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as e:
                return self.repondre(400, {"erreur": f"envoi refusé : {type(e).__name__}"})

        def log_message(self, *a):
            pass

    return Serveur((ip, port), Porte)


def secret_proxy_depuis_env():
    """ARGOVEIL_PROXY_SECRET : le fichier du secret posé par Caddy (sur le serveur loué, un « credential » systemd lu par root). Fichier illisible ou vide :
    le chef ne démarre pas, plutôt que de voir tout internet arriver depuis 127.0.0.1."""
    chemin = os.environ.get("ARGOVEIL_PROXY_SECRET")
    if not chemin:
        return None
    secret = Path(chemin).read_bytes().strip()
    if len(secret) < 32:
        raise SystemExit("ARGOVEIL_PROXY_SECRET : secret trop court (32 caractères au moins)")
    return secret


def servir(chef, ip="127.0.0.1", port=PORT):
    s = serveur(chef, ip, port, secret_proxy_depuis_env())
    threading.Thread(target=s.serve_forever, daemon=True).start()
    print(f"Chef d'orchestre prêt sur {ip}:{port} (Ctrl+C pour arrêter)", flush=True)
    def relire(file):
        derniere = recontrole = 0
        while True:
            try:
                if file == "membres" and time.time() - derniere > 3600:
                    derniere = time.time()
                    chef.expirer()
                    chef.revoir_traductions()
                rien = not chef.controler_une(file=file)
                if rien and file == "confiance":
                    chef.relire_docs()
                if rien and file == "confiance" and time.time() - recontrole >= RECONTROLE_PAUSE_S:  # seulement quand il n'y a rien de neuf
                    recontrole = time.time()
                    chef.recontroler()
            except Exception as e:  # noqa: BLE001 — une réponse bizarre ne doit pas arrêter le contrôle des autres
                print(f"contrôle impossible : {type(e).__name__} {e}", flush=True)
                rien = True
            if rien:
                time.sleep(2)
    def videos():
        while True:
            reste = False
            for travail in (chef.lire_chaine, chef.chercher_videos):
                try:
                    reste = travail() or reste
                except Exception as e:  # noqa: BLE001 — une recherche ratée n'arrête pas les suivantes
                    print(f"recherche de vidéos impossible : {type(e).__name__} {e}", flush=True)
            time.sleep(5 if reste else 60)
    def docs():
        while True:
            try:  # programme à part : sa mémoire est rendue, et les PC qui demandent n'attendent pas
                r = subprocess.run([sys.executable, "-I", "-X", "utf8", index_docs.__file__, str(chef.dossier)], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=3600)
                print((r.stdout + r.stderr[-300:]).strip() or "index des documentations : rien à relire", flush=True)
            except Exception as e:  # noqa: BLE001 — l'ancien index sert encore
                print(f"index des documentations impossible : {type(e).__name__} {e}", flush=True)
            time.sleep(6 * 3600)
    threading.Thread(target=docs, daemon=True).start()
    threading.Thread(target=videos, daemon=True).start()
    threading.Thread(target=relire, args=("membres",), daemon=True).start()  # deux boucles : les clés de confiance ne passent jamais derrière un lot membre lent
    try:
        relire("confiance")
    except KeyboardInterrupt:
        s.shutdown()


# ---------- test ----------
_YT = {"source": {"url": "https://www.youtube.com/watch?v=essai000000"}}  # source d'essai : une vidéo, relue par le chef avec un faux yt-dlp


_SUITE = " Voir la page d'essai du wiki."  # une citation fait au moins 20 signes


def _page_essai(c):
    """Essai : une page qui contient les textes de tous les faits en file (la citation de chaque preuve d'essai est son texte)."""
    return lambda u: " ".join(json.loads(x[0]).get("texte", "") + _SUITE for x in c.db.execute("SELECT fait FROM taches"))


def _rv(c, page=None):
    """Essai : le chef relit toutes les sources en attente (vidéos « public », pages = page(adresse), par défaut _page_essai)."""
    controle = page is None  # page d'essai par défaut : la preuve de l'auteur est aussi relue (1er avis) ; avec une page donnée, seule la source est relue
    page = page or _page_essai(c)
    while c.relire_source(page, video=lambda u: "public") or (controle and c.controler_une(page)):
        pass


def _avec_preuve(orig):
    """Essai : un fait d'essai « _YT » (source vidéo, clé « preuves » absente) reçoit une preuve de page dont la citation est son texte : un fait sans preuve est refusé (citation publique seule)."""
    def proposer(self, nom, faits, *a, **k):
        faits = [{**f, "preuves": [{"url": "https://minecraft.wiki/w/essai", "citation": f["texte"] + _SUITE}]} if isinstance(f, dict) and isinstance(f.get("source"), dict) and C.lien_youtube(str(f["source"].get("url"))) and "preuves" not in f and isinstance(f.get("texte"), str) else f for f in faits]
        return orig(self, nom, faits, *a, **k)
    return proposer


def test():
    import tempfile
    page = "La commande /plugins affiche la liste des plugins du serveur. Le port par défaut est 25565 partout."
    lire = lambda url: page  # noqa: E731
    f1 = {"theme": "minecraft-serveur", "sujet": "Port", "texte": "Le port par défaut est 25565.", "type": "chiffre", "source": {"video": "v1"}}
    f2 = {**f1, "sujet": "Plugins", "texte": "La commande /plugins affiche la liste.", "type": "astuce"}
    bonne = lire_reponse({"preuves": [{"url": "https://minecraft.wiki/w/Server", "citation": "Le port par défaut est 25565 partout."}]})
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # Windows garde parfois chef.sqlite un instant
    for t in ("Iron Sword | iron_sword | 308 | Item", "conditional | false | false", "kill @e[type=chicken,limit=25]", "pip install claude-agent-sdk",
              "boolean a = item.hasData(DataComponentTypes.CUSTOM_NAME);", "11.15 secondes (Java) / 1.15 secondes (Bedrock)", "§5 \\u00a75 dark purple"):
        assert C.fragment_seul(t), t
    for t in ("claude auth status | Afficher l’état d’authentification en JSON.", "Cmd Shift D | Toggle diff pane", "Lister vos worktrees : git worktree list",
              "item.reset(); // remet la valeur d’origine", "/browser status # Check current connection", "Run claude --permission-mode auto through the gateway.", "Added random_sequence field.",
              "Drinking milk now clears all effects.", "Valeur par défaut : 8", "keepInventory=true conserve l’inventaire", "1 ingot = 9 nuggets", "$150-250 per developer per month", "Sniffers can now enter minecarts.", "Структурный блок можно поставить командой /setblock"):
        assert not C.fragment_seul(t), t
    c = Chef(d.name)
    for nom in ("bob", "zoe"):
        c.inviter(nom)
    try:
        res = []  # du code seul ne devient ni une tâche ni une proposition
        assert c.importer([{**f1, "texte": "kill @e[type=chicken,limit=25]"}]) == 0 and c.proposer("bob", [{"texte": "conditional | false | false", "type": "astuce",
                           "source": {"url": "https://minecraft.wiki/w/Server"}, "preuves": [{"url": "https://minecraft.wiki/w/Server", "citation": "conditional | false | false"}]}], res) == 0
        assert res == ["refuse"], res
        # le titre de la partie citée devient le sujet du fait proposé, avec le titre de la page ; le texte ne change pas
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d2:
            c2, url, phrase = Chef(d2), "https://minecraft.wiki/w/Server", "Le port par défaut est 25565 partout."
            c2.inviter("bob")
            lue = Page(phrase)
            lue.html = f"<h2>Réseau</h2><p>{phrase}</p>"
            assert c2.proposer("bob", [{"texte": phrase, "type": "chiffre", "source": {"url": url}, "preuves": [{"url": url, "citation": phrase}]}]) == 1
            assert c2.relire_source(lambda u: lue)
            fait = json.loads(c2.db.execute("SELECT fait FROM taches").fetchone()[0])
            assert fait["texte"] == phrase and fait["sujet"] == "Réseau · Server · minecraft.wiki", fait
            c2.db.close()
        assert c.importer([f1, f1, {**f1, "texte": "LE PORT  par défaut est 25565."}, f2, {**f2, "type": "pub"}, {**f2, "texte": ""},
                           {**f2, "texte": "Tiré d'un document.", "source": {"document_prive": True}}]) == 2
        assert C.site("https://www.exemple.com:443/a") == C.site("https://exemple.com/b")
        cle = c.inviter("ana")
        assert c.qui(cle) == "ana" and c.qui("fausse") is None and cle.encode() not in (c.dossier / "chef.sqlite").read_bytes()
        a, b = c.donner("ana"), c.donner("bob")
        assert a["id"] != b["id"] and "source" not in a["fait"] and c.donner("zoe") is None  # jamais la même à deux personnes
        assert c.donner("ana") == a  # logiciel coupé puis relancé : même tâche, même jeton
        avant = tuple(c.db.execute("SELECT essais, echeance FROM taches WHERE id=?", (a["id"],)).fetchone())
        assert c.donner("ana", time.time() + 500) == a and tuple(c.db.execute("SELECT essais, echeance FROM taches WHERE id=?", (a["id"],)).fetchone()) == avant
        n = c.db.total_changes  # clé fausse ou « vu » récent : aucune écriture
        assert c.qui("fausse") is None and c.qui(cle) == "ana" and c.qui(cle) == "ana" and c.db.total_changes == n
        # réponse envoyée deux fois : comptée une fois
        assert c.recevoir("ana", a["id"], a["jeton"], bonne) == "recu" and c.recevoir("ana", a["id"], a["jeton"], bonne) == "deja_recu"
        assert c.recevoir("bob", a["id"], a["jeton"], bonne) == "trop_tard"  # le jeton d'un autre ne sert à rien
        assert c.controler_une(lire) and not c.controler_une(lire)
        assert [(x["statut"], x["avis"], x["source"]["video"]) for x in c.a_valider()] == [("verifie", 1, "v1")] and not c.validee()
        assert c.donner("ana") is None and c.pour("ana") == 0  # jamais ses propres faits
        c.db.execute("UPDATE taches SET etat='valide' WHERE id=?", (a["id"],))  # rangé : la suite du test porte sur l'autre fait
        # PC éteint : la tâche repart à un autre, la réponse tardive est refusée
        plus_tard = time.time() + DUREE_PRET_S + 1
        z = c.donner("zoe", plus_tard)
        assert z["id"] == b["id"] and z["jeton"] != b["jeton"] and c.recevoir("bob", b["id"], b["jeton"], bonne) == "trop_tard"
        # preuve inventée : refusée, et pas redonnée à la même personne
        inventee = lire_reponse({"preuves": [{"url": "https://minecraft.wiki/w/x", "citation": "Cette phrase n'est pas dans la page."}]})
        assert c.recevoir("zoe", z["id"], z["jeton"], inventee) == "recu" and c.controler_une(lire)
        assert c.donner("zoe") is None and c.etat()["refus"] == 1
        b = c.donner("bob")
        assert c.rendre("bob", b["id"], b["jeton"]) and not c.rendre("bob", b["id"], b["jeton"])
        # redémarrage du chef : rien n'est perdu
        b = c.donner("bob")
        c.db.close()
        c = Chef(d.name)
        assert c.etat()["taches"] == {"a_faire": 0, "en_cours": 1, "recu": 0, "valide": 1, "sans_preuve": 0, "equipe": 0, "refuse": 0, "abandon": 0}

        def panne(url):
            raise OSError("site en panne")
        c.recevoir("bob", b["id"], b["jeton"], bonne)
        t = time.time()
        for i in range(CONTROLES_MAX):  # page illisible ici : on réessaie, puis la preuve ne compte pas
            assert c.etat()["taches"]["recu"] == 1 and c.controler_une(panne, t + i * (ATTENTE_CONTROLE_S + 1))
        assert c.a_valider()[-1]["statut"] == "non_verifie"
        # tâche qui fait planter à chaque fois : abandon visible, puis relance
        c.importer([{**f1, "texte": "Un autre réglage vaut 12."}])
        for _ in range(ESSAIS_MAX + 2):  # une seule personne qui prend et rend sans fin : un seul essai, jamais d'abandon
            u = c.donner("bob")
            assert u and c.rendre("bob", u["id"], u["jeton"])
        assert c.db.execute("SELECT essais FROM taches WHERE id=?", (u["id"],)).fetchone()[0] == 1 and c.etat()["taches"]["abandon"] == 0
        c.db.execute("UPDATE taches SET etat='sans_preuve' WHERE id=?", (b["id"],))  # rangé : seule la tâche qui plante reste
        for i in range(ESSAIS_MAX - 1):  # plusieurs personnes différentes : abandon
            c.inviter(f"p{i}")
            u = c.donner(f"p{i}")
            assert u and c.rendre(f"p{i}", u["id"], u["jeton"])
        assert c.donner("bob") is None
        assert c.etat()["taches"]["equipe"] == 1 and c.etat()["taches"]["abandon"] == 0 and c.relancer() == 1 and c.donner("bob")  # jamais « abandon » : l'équipe, puis relancée
        s = serveur(c, "127.0.0.1", 0)  # port libre choisi par le système, adresse locale seulement
        threading.Thread(target=s.serve_forever, daemon=True).start()

        def poster(entete):
            h = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=10)
            h.request("POST", "/etat", b"{}", {"Authorization": entete})
            r = h.getresponse()
            r.read()
            h.close()
            return r.status
        assert poster("Bearer " + cle) == 200 and poster(cle) == 401 and poster("bearer " + cle) == 401 and poster("Bearer  " + cle) == 401
        membre = c.inscrire("198.51.100.1")
        assert poster("Bearer " + membre) == 200
        for _ in range(ECHECS_PAR_MINUTE):
            poster("Bearer fausse")
        assert poster("Bearer " + membre) == 429 and poster("Bearer fausse") == 429  # trop d'échecs depuis cette adresse : la clé inscrite est arrêtée
        assert poster("Bearer " + cle) == 200  # une clé de confiance sur la même adresse (127.0.0.1 : le site compromis s'y trouve aussi) ne l'est pas
        s.shutdown()
        s.server_close()
        k = Compteur(1, adresses=3)
        assert cle_adresse("2001:db8:1:2:aaaa::1") == cle_adresse("2001:db8:1:2:bbbb::2") != cle_adresse("2001:db8:1:3::1") and cle_adresse("::ffff:1.2.3.4") == "1.2.3.4"
        assert all(k.accepte(x, 0) for x in "abcd") and len(k.vus) == 3 and not k.accepte("d", 1) and k.plein("d", 1)
        assert source_propre({"video": "v", "url": "javascript:x", "minutage": "x" * 301, "autre": "y"}) == {} and source_propre({"url": "https://minecraft.wiki/w/x", "video": "v"}) == {"url": "https://minecraft.wiki/w/x"} and source_propre("x") == {}
        assert source_propre({"url": "https://youtu.be/aaaaaaaaaaa"}) == {"url": "https://youtu.be/aaaaaaaaaaa"}
        assert publics([{"n": 1, "texte": "ok", "note": "interne", "x": 1}, {"n": 2, "texte": "écris à moi" + "@exemple.fr"}]) == [{"n": 1, "texte": "ok", "note": "interne"}, {"n": 2, "ecarte": True}]  # la note porte la citation de la preuve
        assert publics([{"n": 3, "texte": "ok", "note": "écris à moi" + "@exemple.fr"}]) == [{"n": 3, "texte": "ok"}]  # note privée retirée, fait gardé
        assert c.retirer("ana") == 1 and c.qui(cle) is None
        assert c.remettre("ana") == 1 and c.qui(cle) == "ana" and c.remettre("ana") == 0 and c.remettre("inconnu") == 0  # même clé, même rôle ; déjà actif ou inconnu : rien
        # chiffre absent de la page, conflit signalé
        assert controler({**f1, "texte": "Le port est 99."}, bonne, lire)[0] == "faux"
        assert controler(f1, {**bonne, "code": "contredit"}, lire)[1]["sens"] == "sans" and controler(f1, {"preuves": [], "preuves_contre": [{**bonne["preuves"][0], "citation": f1["texte"]}], "code": "contredit"}, lire)[1]["sens"] == "sans"  # une citation qui confirme le fait ne contredit jamais
        assert controler(f1, {"preuves": [], "preuves_contre": [{**bonne["preuves"][0], "citation": "Le port par défaut est 25566."}], "code": "contredit"}, lambda u: "Le port par défaut est 25566.")[1]["sens"] == "contre" and controler(f1, lire_reponse({"preuves": [], "conflit": True}), lire)[1]["sens"] == "sans"  # sans preuve relue, pas de « contre »
        for mauvais in ({}, {"preuves": "x"}, {"preuves": [1]}, {"preuves": [{"url": "file:///c:/x", "citation": "a"}]}, {"preuves": [{}] * 9}):
            try:
                lire_reponse(mauvais)
            except ValueError:
                continue
            raise AssertionError(mauvais)
        for url in ("http://127.0.0.1/", "http://localhost/", "http://[::1]/", "http://169.254.169.254/", "http://[::ffff:127.0.0.1]/",
                    "http://10.0.0." + "1/", "http://example.com:8766/", "file:///c:/windows/win.ini", "ftp://example.com/"):
            try:
                lire_page(url)
            except (OSError, ValueError) as e:
                assert any(m in str(e) for m in ("refusé", "refusée")), (url, e)
                continue
            raise AssertionError(url)
        # huit volontaires à la fois : chacun une tâche différente
        c.importer([{**f1, "texte": f"Réglage numéro {i}."} for i in range(8)])
        prises, fils = [], [threading.Thread(target=lambda n=n: prises.append(c.donner(f"v{n}")["id"])) for n in range(8)]
        [x.start() for x in fils], [x.join() for x in fils]
        assert len(set(prises)) == 8
    finally:
        c.db.close()
        d.cleanup()
    test_validation()
    test_audit()
    test_migration()
    test_regles()
    test_limites()
    test_audit2()
    test_audit3()
    test_audit4()
    test_audit5()
    test_audit6()
    test_audit7()
    test_audit8()
    test_audit9()
    test_audit10()
    test_audit11()
    test_audit13()
    test_audit14()
    test_audit15()
    test_audit16()
    test_audit17()
    test_audit18()
    test_audit19()
    test_audit20()
    test_audit21()
    test_audit22()
    print("test ok")


def test_audit():
    import tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    cles = {n: c.inviter(n) for n in ("ana", "bob")}
    main([d.name, "role", "bob", "verifier"])
    assert c.role("bob") == "verifier" and c.role("ana") == "tout" and c.role("inconnu") is None and not c.chemins("inconnu")
    s = serveur(c, "127.0.0.1", 0)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def poster(nom, chemin, corps=b'{"faits": []}'):
        h = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=10)
        h.request("POST", chemin, corps, {"Authorization": "Bearer " + cles[nom]})
        r = h.getresponse()
        r.read()
        h.close()
        return r.status
    assert [poster("bob", p) for p in ("/etat", "/proposer", "/validee", "/inconnu")] == [200, 403, 200, 403]
    assert poster("ana", "/proposer") == 200
    main([d.name, "role", "bob", "tout"])
    assert c.role("bob") == "tout" and poster("bob", "/proposer") == 200 and poster("ana", "/inconnu") == 403  # jamais toutes les routes
    # une clé sans rôle connu : 403 partout, jamais « membre » par défaut ; la clé « verifier » ne le redevient pas toute seule
    c.db.execute("UPDATE volontaires SET role=NULL WHERE nom='bob'")
    assert [poster("bob", p) for p in ("/etat", "/proposer", "/validee")] == [403, 403, 403]
    c.db.execute("UPDATE volontaires SET role='n''importe quoi' WHERE nom='bob'")
    assert poster("bob", "/etat") == 403
    main([d.name, "role", "bob", "verifier"])
    assert [poster("bob", "/etat"), poster("bob", "/proposer")] == [200, 403] 
    cles["bob"] = c.inviter("bob")  # nouvelle clé pour le même nom : le rôle reste celui de la base
    assert c.role("bob") == "verifier" and poster("bob", "/proposer") == 403
    assert not c.role("personne", "verifier")  # une clé qui n'existe pas ne reçoit pas de rôle
    # remettre : même clé, même rôle ; retiré pour inactivité aussi ; une sanction restante est dite ; jamais l'accès d'une clé active ou inconnue
    import contextlib, io
    def cli(*a):
        o = io.StringIO()
        with contextlib.redirect_stdout(o):
            main([d.name, *a])
        return o.getvalue().strip()
    assert c.retirer("bob") == 1 and c.qui(cles["bob"]) is None and cli("remettre", "bob") == "remis" and c.qui(cles["bob"]) == "bob" and c.role("bob") == "verifier"
    assert cli("remettre", "bob") == "rien à remettre" and cli("remettre", "inconnu") == "rien à remettre"
    c.retirer("bob", inactivite=True)
    assert c.qui(cles["bob"]) is None and cli("remettre", "bob") == "remis" and c.qui(cles["bob"]) == "bob"
    c.db.execute("INSERT INTO refus VALUES(?,?,?,?)", (0, "bob", "citation absente|a.fr", time.time()))
    c.retirer("bob")
    assert "1 preuve(s) refusée(s)" in cli("remettre", "bob") and c.qui(cles["bob"]) == "bob"
    s.shutdown()
    s.server_close()
    # prêt encore valide redemandé au nombre maximal d'essais : renvoyé tel quel
    c.importer([{"theme": "x", "sujet": "S", "texte": "Un fait à vérifier.", "type": "chiffre"}])
    t = c.donner("bob")
    c.db.execute("UPDATE taches SET essais=?", (ESSAIS_MAX,))
    assert c.donner("bob") == t
    c.db.close()
    d.cleanup()


def test_migration():
    """Base de la 0.8.9 : sans rôle, sans numéro de publication, sans groupe sur les prises."""
    import tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    vieux = SCHEMA.replace(", role TEXT", "").replace("  pub INTEGER,\n", "").replace("groupe TEXT, rendu INTEGER NOT NULL DEFAULT 0, pas_avant REAL, PRIMARY KEY", "PRIMARY KEY")
    db = sqlite3.connect(Path(d.name) / "chef.sqlite")
    db.executescript(vieux)
    for nom in ("ana", "vps", "pc", "m-aa11"):
        db.execute("INSERT INTO volontaires(nom, empreinte) VALUES(?,?)", (nom, empreinte(nom)))
    db.execute("INSERT INTO inscrits(nom, quand, groupe) VALUES('m-aa11', 1, 'g1')")
    for i, etat in ((1, "valide"), (2, "a_faire"), (3, "valide")):
        db.execute("INSERT INTO taches(id, cle, fait, source, etat, resultat) VALUES(?,?,?,?,?,?)", (i, f"k{i}", "{}", "{}", etat, json.dumps({"texte": f"fait {i}"})))
    db.execute("INSERT INTO prises VALUES(2, 'ana')")
    db.commit()
    db.close()
    (Path(d.name) / "roles.json").write_text('{"vps": "verifier", "pc": "tout"}', encoding="utf-8")
    import contextlib
    import io
    journal = io.StringIO()
    with contextlib.redirect_stderr(journal):
        c = Chef(d.name)
    try:
        # roles.json (ancien) importé une fois ; une clé non inscrite que roles.json ne nomme pas reçoit le moindre privilège, jamais « tout » en silence
        assert [c.role(n) for n in ("ana", "vps", "pc", "m-aa11")] == ["verifier", "verifier", "tout", "membre"]
        assert "« ana »" in journal.getvalue() and "role ana tout" in journal.getvalue() and "« pc »" not in journal.getvalue() and "m-aa11" not in journal.getvalue()
        assert [x["pub"] for x in c.db.execute("SELECT pub FROM taches ORDER BY id")] == [1, None, 2]  # numéros donnés dans l'ordre des anciens faits validés
        assert tuple(c.db.execute("SELECT groupe, rendu, pas_avant FROM prises").fetchone()) == ("k:ana", 1, None)
        (Path(d.name) / "roles.json").write_text("{", encoding="utf-8")  # plus lu : les rôles sont dans la base
        c.db.close()
        c = Chef(d.name)
        assert c.role("vps") == "verifier"
        # numéro de publication donné au moment de la validation : le fait 2, validé après le 3, passe après lui
        pubs = c.validee_apres(0)[0]
        assert [(f["n"], f["pub"]) for f in pubs] == [(1, 1), (3, 2)]
        c.db.execute("UPDATE taches SET etat='valide', resultat='{\"texte\": \"fait 2\"}' WHERE id=2")
        assert [(f["n"], f["pub"]) for f in c.validee_apres(2)[0]] == [(2, 3)] and c.validee_apres(3) == ([], False)
        assert [f["n"] for f in c.validee_apres(0, maxi=2)[0]] == [1, 3] and c.validee_apres(0, maxi=2)[1] is True and c.validee_apres(1, maxi=2)[1] is False
        assert [f["n"] for f in c.validee_depuis(0)] == [1, 2, 3]  # PC 0.8.x
        c.db.execute("UPDATE taches SET etat='valide' WHERE id=2")  # déjà valide : le numéro ne change pas
        assert c.db.execute("SELECT pub FROM taches WHERE id=2").fetchone()[0] == 3
        # base sans rôle ET roles.json illisible : le chef ne démarre pas (une clé de vérification ne devient pas « tout »)
        c.db.execute("INSERT INTO volontaires(nom, empreinte) VALUES('zz', 'zz')")
        c.db.close()
        try:
            Chef(d.name)
            raise AssertionError("roles.json illisible accepté")
        except ValueError:
            pass
    finally:
        d.cleanup()


def test_regles():
    """Plafonds de preuves, tour par tour, abandon par groupes, compteur des 30 jours, lecture de page, limites de lecture."""
    import tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    t0 = time.time()
    courte = "Le port par défaut est 25565 partout."
    mot = lambda i: "".join(chr(97 + int(x)) for x in str(i))  # noqa: E731 — un mot par numéro : le seul chiffre du fait reste 25565
    cit = lambda i: f"Le port du serveur {mot(i)} est 25565 partout."  # noqa: E731 — la citation de chaque fait ; son texte en est un morceau
    phrase = courte + " " + " ".join(cit(i) for i in (*range(25), *range(100, 125), 200, 201, 300))  # la page de l'essai contient toutes les citations
    preuve = lambda i: {"texte": f"Le port du serveur {mot(i)} est 25565.", "type": "chiffre",  # noqa: E731
                        "preuves": [{"url": f"https://minecraft.wiki/w/p{i}", "citation": cit(i)}], "source": {"url": f"https://minecraft.wiki/w/p{i}"}}
    try:
        cles = [c.inscrire("198.51.100.7") for _ in range(3)]  # trois clés d'une même personne (même groupe réseau)
        a, b, z = (c.qui(k) for k in cles)
        autre = c.qui(c.inscrire("203.0.113.5"))
        # preuves en attente : 20 par clé, 40 par groupe réseau ; le reste repart plus tard (« quota »)
        r = []
        assert c.proposer(a, [preuve(i) for i in range(25)], r) == 20 and r == ["ajoute"] * 20 + ["quota"] * 5
        r = []
        assert c.proposer(b, [preuve(100 + i) for i in range(25)], r) == 20 and r.count("quota") == 5
        r = []
        assert c.proposer(z, [preuve(200)], r) == 0 and r == ["quota"]  # le groupe a 40 preuves en attente
        assert c.proposer(z, [{**preuve(201), "preuves": [], **_YT}]) == 0  # le groupe a 40 choses à relire : plus rien d'autre n'entre non plus
        r = []
        assert c.proposer(autre, [preuve(300)], r) == 1 and r == ["ajoute"]
        # tour par tour : le groupe qui a 40 preuves ne passe pas deux fois de suite (d'abord la relecture des sources par le chef)
        _rv(c, lambda url: phrase)
        vus = []
        for _ in range(3):
            assert c.controler_une(lambda url: vus.append(url) or phrase)
        assert vus[1].endswith("/p300")  # a, b et z ont 40 preuves, autre une seule : elle passe en deuxième
        # abandon : plusieurs clés d'un même groupe = un seul essai ; il faut GROUPES_ABANDON groupes qui rendent
        c.importer([{"theme": "x", "sujet": "Seul", "texte": "Un fait qui plante.", "type": "chiffre"}])
        tid = c.db.execute("SELECT id FROM taches WHERE cle=?", (hashlib.sha256("\n".join(qwen_verif.mot_pour_mot(
            {"sujet": "Seul", "texte": "Un fait qui plante."})).encode()).hexdigest(),)).fetchone()[0]
        c.db.execute("UPDATE taches SET etat='refuse' WHERE id<>?", (tid,))  # la seule tâche à prendre
        for nom in (a, b, z, a, b):
            u = c.donner(nom)
            assert u and u["id"] == tid and c.rendre(nom, u["id"], u["jeton"])
        assert c.db.execute("SELECT essais FROM taches WHERE id=?", (tid,)).fetchone()[0] == 0  # des membres qui prennent et rendent n'usent jamais les essais
        c.db.execute("UPDATE taches SET essais=?", (ESSAIS_MAX,))  # assez d'essais, mais un seul groupe l'a rendue
        u = c.donner(autre)
        assert u and c.rendre(autre, u["id"], u["jeton"])  # 2 groupes
        g3 = c.qui(c.inscrire("198.18.1.1"))
        u = c.donner(g3)  # le 2e groupe n'a pas suffi : la tâche était encore là
        assert u and c.rendre(g3, u["id"], u["jeton"])  # 3 groupes
        v = c.qui(c.inscrire("198.19.1.1"))
        u = c.donner(v)  # des membres de 3 groupes ont rendu : le fait reste dans la file automatique (seuls des retours de clés de confiance l'en sortent)
        assert u and c.rendre(v, u["id"], u["jeton"]) and c.db.execute("SELECT etat FROM taches WHERE id=?", (tid,)).fetchone()[0] == "a_faire"
        for k in ("k1", "k2", "k3"):  # trois clés de confiance (trois groupes) qui rendent : l'équipe
            c.inviter(k)
            u = c.donner(k)
            assert u and c.rendre(k, u["id"], u["jeton"])
        assert c.donner("k1") is None and c.db.execute("SELECT etat FROM taches WHERE id=?", (tid,)).fetchone()[0] == "equipe"  # jamais « abandon » automatique
        c.db.execute("INSERT INTO avis VALUES(?, ?, 'sans', '[]', '', 1)", (tid, v))
        assert c.relancer() == 1 and c.db.execute("SELECT etat, essais FROM taches WHERE id=?", (tid,)).fetchone()[:] == ("a_faire", 0)  # relancé : prises et avis de membres remis à zéro
        assert not c.db.execute("SELECT 1 FROM prises WHERE tache=?", (tid,)).fetchone() and not c.db.execute("SELECT 1 FROM avis WHERE tache=?", (tid,)).fetchone()
        c.db.execute("UPDATE taches SET etat='refuse' WHERE id=?", (tid,))
        # compteur des 30 jours : démarre dès qu'un travail existe (même une clé qui ne lit que /validee), seul un avis complet le remet à zéro
        e = c.qui(c.inscrire("203.0.113.77"))
        depart = lambda: c.db.execute("SELECT travail_depuis FROM inscrits WHERE nom=?", (e,)).fetchone()[0]  # noqa: E731
        c.db.execute("UPDATE taches SET etat='valide', resultat='{}' WHERE etat='a_faire'")
        c.compter_travail(e, maintenant=t0)
        assert depart() is None  # rien à faire : pas de compteur
        c.db.execute("UPDATE taches SET etat='a_faire', essais=0 WHERE id=?", (tid,))
        c.compter_travail(e, maintenant=t0 + 5)
        assert depart() is None  # examiné il y a moins d'une minute
        c.compter_travail(e, "potato", maintenant=t0 + 70)
        assert depart() == t0 + 70 and c.db.execute("SELECT profil FROM inscrits WHERE nom=?", (e,)).fetchone()[0] == "potato"
        u = c.donner(e)
        assert u and c.rendre(e, u["id"], u["jeton"]) and depart() == t0 + 70  # tâche rendue : rien ne change
        u = c.donner(e)
        assert c.recevoir(e, u["id"], u["jeton"], lire_reponse({"preuves": [], "note": ""})) == "recu" and depart() == t0 + 70  # réponse reçue, pas encore relue
        assert c.controler_une(lambda url: phrase) and depart() == t0 + 70  # réponse vide : avis « sans »
        c.db.execute("UPDATE taches SET etat='a_faire' WHERE id=?", (tid,))
        c.db.execute("DELETE FROM avis WHERE volontaire=?", (e,))
        u = c.donner(e)
        assert c.recevoir(e, u["id"], u["jeton"], lire_reponse({"preuves": [], "conflit": True})) == "recu" and c.controler_une(lambda url: phrase)
        assert c.avis(tid)[-1]["sens"] == "sans" and depart() == t0 + 70  # un « conflit » sans preuve relue ne compte pas et ne remet rien à zéro
        assert c.proposer(e, [{"texte": "Un fait neuf, proposé sans preuve.", "type": "astuce", **_YT}]) == 1 and depart() == t0 + 70  # fait proposé, pas validé
        c.db.execute("UPDATE taches SET etat='a_faire' WHERE id=?", (tid,))
        c.db.execute("DELETE FROM avis WHERE volontaire=?", (e,))
        u = c.donner(e)
        c.recevoir(e, u["id"], u["jeton"], lire_reponse({"preuves": [{"url": "https://minecraft.wiki/w/x", "citation": courte}]}))
        assert c.controler_une(lambda url: phrase + " Un fait qui plante.") and depart() is None  # avis complet : remis à zéro
        # page lue : une résolution du nom qui ne finit pas est coupée à l'échéance totale ; trop de lectures bloquées : refusé tout de suite
        global PAGE_DUREE_S
        vrai_dns, vrai_duree = socket.getaddrinfo, PAGE_DUREE_S
        socket.getaddrinfo = lambda *x, **k: time.sleep(5)
        PAGE_DUREE_S = 1
        try:
            debut = time.time()
            try:
                lire_page("https://exemple.org/")
                raise AssertionError("lecture bloquée acceptée")
            except OSError as erreur:
                assert "trop lente" in str(erreur) and time.time() - debut < 4.5, erreur
            pris = [_LECTEURS[False].acquire(blocking=False) for _ in range(LECTEURS_MAX)]
            try:
                lire_page("https://exemple.org/")
                raise AssertionError("trop de lectures acceptées")
            except OSError as erreur:
                assert "trop de lectures" in str(erreur)
            [_LECTEURS[False].release() for x in pris if x]
        finally:
            socket.getaddrinfo, PAGE_DUREE_S = vrai_dns, vrai_duree
        time.sleep(0.2)
    finally:
        c.db.close()
        d.cleanup()


def test_limites():
    """Lectures de /validee : numéro de publication, une lecture à la fois par clé, plafonds par minute (429), toutes les routes comptées."""
    import tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    cles = {n: c.inviter(n) for n in ("ana", "bob")}
    c.importer([{"theme": "x", "sujet": f"S{i}", "texte": f"Fait numéro {i}.", "type": "astuce"} for i in range(3)])
    for i in (3, 1, 2):  # validés dans le désordre : le numéro de publication suit la validation
        c.db.execute("UPDATE taches SET etat='valide', resultat=? WHERE id=?", (json.dumps({"texte": f"Fait {i}", "statut": "verifie"}), i))
    s = serveur(c, "127.0.0.1", 0)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def poster(nom, chemin, corps):
        h = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=10)
        h.request("POST", chemin, json.dumps(corps).encode(), {"Authorization": "Bearer " + cles[nom]})
        r = h.getresponse()
        rep = json.loads(r.read() or b"{}")
        h.close()
        return r.status, rep
    try:
        # carte de la base commune : vide tant qu'elle n'est pas préparée, puis par morceaux ; rien si le PC l'a déjà
        assert poster("ana", "/carte", {}) == (200, {"version": ""})
        (c.dossier / "site").mkdir()
        (c.dossier / "site" / "carte.json").write_text(json.dumps({"version": "v1", "morceaux": ["ab", "cd"]}), encoding="utf-8")
        # rayons : clé de l'équipe seulement, demande bien formée, rayon de la catégorie du fait, fait servi ensuite avec son rayon
        c.db.execute("INSERT INTO taches(id, cle, fait, source, etat, resultat) VALUES(900, 'r', '{}', '{}', 'valide', ?)", (json.dumps({"texte": "x", "statut": "verifie", "categorie": "cuisine"}),))
        assert poster("ana", "/rayons", {"rayons": {"900": "cu-pain"}})[0] == 403 and c.equipe("ana", True) is not False
        assert [poster("ana", "/rayons", x)[0] for x in ({}, {"rayons": {}}, {"rayons": []}, {"rayons": {"C900": "cu-pain"}}, {"rayons": {"900": 3}}, {"rayons": {"900": "x" * 41}},
                                                          {"rayons": {str(i): "autre" for i in range(1, RAYONS_PAR_ENVOI + 2)}})] == [400] * 7
        assert poster("ana", "/rayons", {"rayons": {"900": "jv-redstone", "901": "cu-pain"}}) == (200, {"notes": 0})
        assert poster("ana", "/rayons", {"rayons": {"900": "cu-pain"}}) == (200, {"notes": 1})
        assert [f.get("rayon") for f in c.pour_site() if f["id"] == "C900"] == ["cu-pain"]
        # traductions : clé de l'équipe seulement, contrôlées, servies avec le fait, oubliées si la phrase change
        anglais_ = "The default port of the server is 25565."
        resultat_ = lambda t: c.db.execute("UPDATE taches SET resultat=? WHERE id=900", (json.dumps({"texte": t, "statut": "verifie", "categorie": "cuisine"}),))
        resultat_(anglais_)
        assert [poster("ana", "/traductions", x)[0] for x in ({}, {"traductions": {}}, {"traductions": {"C900": "x"}}, {"traductions": {"900": ""}}, {"traductions": {"900": "x" * 2001}},
                                                               {"traductions": {str(i): "x" for i in range(1, TRADUCTIONS_PAR_ENVOI + 2)}})] == [400] * 6
        assert poster("ana", "/traductions", {"traductions": {"900": "Le port par défaut du serveur est 25566.", "901": "x"}}) == (200, {"notes": 0})
        assert poster("ana", "/traductions", {"traductions": {"900": "Le port par défaut du serveur est 25565."}}) == (200, {"notes": 1})
        fr_ = lambda: [f.get("fr") for f in c.pour_site() if f["id"] == "C900"]
        assert fr_() == ["Le port par défaut du serveur est 25565."]
        c.db.execute("UPDATE traductions SET texte='Le port par défaut du serveur est 25,000.' WHERE tache=900")  # gardée par un ancien contrôle
        c.db.execute("DELETE FROM meta WHERE cle='controle_traductions'")
        assert c.revoir_traductions() == 1 and fr_() == [None] and c.revoir_traductions() == 0
        assert poster("ana", "/traductions", {"traductions": {"900": "Le port par défaut du serveur est 25565."}}) == (200, {"notes": 1}) and c.revoir_traductions() == 0 and fr_()[0]
        resultat_("The default port of the server is 25570.")
        assert fr_() == [None]
        c.db.execute("DELETE FROM taches WHERE id=900")
        c.equipe("ana", False)
        assert poster("ana", "/traductions", {"traductions": {"900": "x"}})[0] == 403
        assert poster("ana", "/carte", {})[1] == {"version": "v1", "nombre": 2, "texte": "ab"} and poster("ana", "/carte", {"morceau": 1})[1]["texte"] == "cd"
        assert poster("ana", "/carte", {"version": "v1"})[1] == {"version": "v1"} == poster("ana", "/carte", {"morceau": 2})[1]
        assert [poster("bob", "/carte", x)[0] for x in ({"morceau": -1}, {"morceau": True}, {"version": 3})] == [400] * 3
        # pourquoi un PC n'aide pas : la dernière raison seulement, jamais de texte libre ; un ancien PC n'en dit pas
        for x in ({}, {"raison": 3}, {"raison": "quota", "version": "0.9.20"}):
            assert poster("ana", "/etat", x)[0] == 200
        assert poster("bob", "/etat", {"raison": "C:/jeu secret", "version": "x" * 50})[0] == 200
        assert [tuple(x) for x in c.db.execute("SELECT nom, code, version FROM situations ORDER BY nom")] == [("ana", "quota", "0.9.20"), ("bob", "autre", "")]
        # nouvelle version : dite à chaque PC connecté ; un texte qui n'est pas un numéro est refusé et ne remplace rien
        assert poster("ana", "/etat", {})[1]["version_publiee"] == ""
        assert c.version_publiee("0.9.24") == "0.9.24" == poster("bob", "/etat", {})[1]["version_publiee"]
        for faux in ("", "v0.9.25", "0.9.25 ", "0.9.25\n", "https://x.example"):
            try:
                c.version_publiee(faux)
                raise RuntimeError("version acceptée : " + faux)
            except ValueError:
                assert c.version_publiee() == "0.9.24"
        # rapport d'aide : nettoyé, jamais plus de RAPPORTS_GARDES par clé ni RAPPORTS_PAR_JOUR par jour, effacé au bout de 30 jours
        assert [poster("ana", "/rapport", x)[0] for x in ({}, {"texte": " "}, {"texte": 3}, {"texte": "x" * (RAPPORT_MAX + 1)})] == [400] * 4
        prive = "jean" + "@" + "exemple.fr"
        assert [poster("ana", "/rapport", {"texte": f"Windows : 10.0.26320\nPanne {i} {prive}\x1b"}) for i in range(RAPPORTS_PAR_JOUR)] == [(200, {"recu": i + 1}) for i in range(RAPPORTS_PAR_JOUR)]
        assert poster("ana", "/rapport", {"texte": "encore"})[0] == 429 and poster("bob", "/rapport", {"texte": "moi"})[0] == 200
        gardes = [tuple(x) for x in c.db.execute("SELECT nom, texte FROM rapports ORDER BY id")]
        assert len(gardes) == RAPPORTS_GARDES + 1 and gardes[0] == ("ana", f"Windows : 10.0.26320\nPanne {RAPPORTS_PAR_JOUR - RAPPORTS_GARDES} … "), gardes[0]
        c.expirer(maintenant=time.time() + (RAPPORT_VIE_JOURS + 1) * 86400)
        assert not c.db.execute("SELECT COUNT(*) FROM rapports").fetchone()[0]
        st, rep = poster("ana", "/validee", {"apres_pub": 0})
        assert st == 200 and [(f["n"], f["pub"]) for f in rep["faits"]] == [(3, 1), (1, 2), (2, 3)] and rep["pub_max"] == 3 and rep["suite"] is False
        assert poster("ana", "/validee", {"apres_pub": 2})[1]["faits"][0]["pub"] == 3 and poster("ana", "/validee", {"apres_pub": 3})[1] == {"faits": [], "pub_max": 3, "suite": False, "generation": c.generation()}
        vu = c.pub_vu; assert poster("ana", "/validee", {"apres_pub": 10**9})[1]["faits"] == [] and c.pub_vu == vu  # un apres_pub inventé ne fausse pas pub_vu
        assert [poster("ana", "/validee", x)[0] for x in ({"apres_pub": -1}, {"apres_pub": "1"}, {"apres_pub": True}, {"depuis": 1.5})] == [400] * 4
        assert [f["n"] for f in poster("ana", "/validee", {"depuis": 1})[1]["faits"]] == [2, 3]  # PC 0.8.x
        # une seule lecture à la fois par clé
        entree, sortie = threading.Event(), threading.Event()
        vrai = c.validee_apres

        def lente(*x, **k):
            if not entree.is_set():  # seule la première lecture attend
                entree.set()
                sortie.wait(10)
            return vrai(*x, **k)
        c.validee_apres = lente
        premiere = []
        fil = threading.Thread(target=lambda: premiere.append(poster("ana", "/validee", {"apres_pub": 0})[0]))
        fil.start()
        assert entree.wait(5)
        assert poster("ana", "/validee", {"apres_pub": 0})[0] == 429 and poster("bob", "/validee", {"apres_pub": 0})[0] == 200  # une autre clé lit
        sortie.set()
        fil.join()
        c.validee_apres = vrai
        assert premiere == [200] and poster("ana", "/validee", {"apres_pub": 0})[0] == 200
        # lectures par minute, par clé
        codes = [poster("bob", "/validee", {"apres_pub": 0})[0] for _ in range(VALIDEE_CLE_PAR_MINUTE + 2)]
        assert codes[0] == 200 and codes[-1] == 429 and 429 not in codes[:VALIDEE_CLE_PAR_MINUTE - 2]
        assert poster("ana", "/etat", {})[0] == 200
        # toutes routes : plafond par clé
        for _ in range(CLE_PAR_MINUTE):
            poster("ana", "/etat", {})
        assert poster("ana", "/etat", {})[0] == 429
        # une connexion qui goutte-à-goutte est coupée à l'échéance totale, même si chaque octet arrive à temps
        globals()["DUREE_CONNEXION_S"] = 1
        lent = socket.create_connection(("127.0.0.1", s.server_address[1]), timeout=0.3)
        lent.sendall(b"POST /etat HTTP/1.1\r\n")
        debut, coupee = time.time(), False
        while time.time() - debut < 4 and not coupee:
            try:
                lent.sendall(b"X-Lent: 1\r\n")
                coupee = lent.recv(10) == b""
            except TimeoutError:
                pass
            except OSError:
                coupee = True
            time.sleep(0.2)
        lent.close()
        globals()["DUREE_CONNEXION_S"] = 20
        assert coupee and time.time() - debut < 3.5
    finally:
        s.shutdown()
        s.server_close()
        c.db.close()
        d.cleanup()


def test_validation():
    import tempfile
    phrase = "Le port par défaut est 25565 partout."
    contra = "Le port par défaut est 25566 sur ce serveur."  # une contradiction : une autre valeur, pas les éléments du fait
    off, rec, rec2, autre, autre2 = ("https://minecraft.wiki/w/a", "https://github.com/dep/a", "https://spigotmc.org/a", "https://blog.example/a", "https://site.example/a")
    off2 = "https://geysermc.org/a"  # une autre source officielle
    noms = ["ana", "bob", "zoe", "leo", "mia", "tom"]

    def jouer(*avis, texte="Le port par défaut est 25565."):
        """Un fait, un avis par personne : un lien (pour), « sans » ou « contre ». Renvoie (état, fait, chef, dossier)."""
        d = tempfile.TemporaryDirectory()
        c = Chef(d.name)
        [c.inviter(n) for n in noms]
        c.importer([{"texte": texte, "type": "chiffre", "source": {"video": "v"}}])
        for nom, a in zip(noms, avis):
            t = c.donner(nom)
            assert t, f"plus rien à donner avant l'avis de {nom} : {c.etat()}"
            assert set(t) - {"sites"} == {"id", "jeton", "genre", "fait"} and set(t["fait"]) == {"theme", "sujet", "texte", "type"}  # avis des autres caché
            preuves = [{"url": a, "citation": phrase}] if a.startswith("http") else []
            contre = [{"url": "https://papermc.io/a", "citation": contra}] if a == "contre" else []  # un « contre » porte sa contradiction de page
            assert c.recevoir(nom, t["id"], t["jeton"], lire_reponse({"preuves": preuves, "preuves_contre": contre, "code": "contredit" if a == "contre" else None})) == "recu"
            assert c.controler_une(lambda url: phrase + " " + contra)
        etat = c.db.execute("SELECT etat FROM taches").fetchone()[0]
        return etat, c, d

    def finir(c, d):
        c.db.close()
        d.cleanup()
    for avis, attendu, statut in (
            ((off,), "a_faire", None), ((off, off2), "valide", "verifie"), ((rec, off), "valide", "verifie"), ((off, "sans"), "a_faire", None),
            ((off, "sans", rec), "valide", "verifie"), ((rec, rec2), "a_faire", None), ((rec, rec, rec2), "valide", "verifie"),
            ((rec, rec2, rec2), "a_faire", None),  # les deux autres personnes ont la même source
            ((autre, autre), "sans_preuve", None),  # un site inconnu n'est jamais une preuve (mêmes règles que /proposer) : ces avis sont « sans »
            (("sans",), "a_faire", None), (("sans", "sans"), "sans_preuve", None), ((rec, "sans", "sans", "sans"), "a_faire", None),
            ((rec, "sans", "sans", "sans", "sans"), "equipe", None),
            ((off, "contre"), "a_faire", None), ((off, "contre", off), "equipe", None), (("contre", off), "equipe", None),
            # deux preuves de confiance doivent venir de deux sources indépendantes : même adresse, www., sous-domaine ou port = une seule
            ((off, off), "a_faire", None), ((off, "https://www.minecraft.wiki/w/b"), "a_faire", None), ((off, "https://de.minecraft.wiki:443/b"), "a_faire", None),
            ((off, off, off2), "valide", "verifie"), ((off, "https://bugs.minecraft.net/x"), "valide", "verifie")):
        etat, c, d = jouer(*avis)
        assert etat == attendu, (avis, etat)
        v = c.validee()
        assert [f["statut"] for f in v] == ([statut] if statut else []), (avis, v)
        assert not any(n in json.dumps(v) for n in noms)
        finir(c, d)
    # l'équipe tranche
    _, c, d = jouer(off, "contre", off)
    assert c.a_valider()[0]["statut"] == "conflit" and len(c.a_trancher()[0]["avis"]) == 3 and c.donner("tom") is None
    c.trancher(1, "valide")
    assert c.validee()[0]["statut"] == "verifie" and c.validee()[0]["note"].startswith("Tranché") and not c.a_valider()
    finir(c, d)
    for jeu, decision in (((off, "contre", off), "peut-être"), (("contre", "sans"), "valide"), ((off,), "valide")):
        _, c, d = jouer(*jeu)
        try:
            c.trancher(1, decision)
        except ValueError:
            finir(c, d)
            continue
        raise AssertionError((jeu, decision))
    # tricheur retiré : son avis ne compte plus
    _, c, d = jouer(off)
    c.retirer("ana")
    t = c.donner("bob")
    c.recevoir("bob", t["id"], t["jeton"], lire_reponse({"preuves": [{"url": off, "citation": phrase}]}))
    assert c.controler_une(lambda url: phrase) and c.etat()["taches"]["a_faire"] == 1 and not c.validee()
    finir(c, d)
    # piège : donné comme un vrai fait, jamais rangé, visible de l'équipe seulement
    _, c, d = jouer()
    faux = {"texte": "Le port par défaut est 25565 et il est impossible à changer.", "type": "chiffre"}
    assert c.importer([faux], piege=True) == 1 and c.etat()["taches"]["a_faire"] == 1 and c.pour("ana") == 1
    assert c.donner("bob", hasard=lambda: 0.5)["fait"]["texte"] != faux["texte"]
    assert c.donner("zoe", hasard=lambda: 0) is None  # rien d'autre à faire : pas de piège donné pour rien
    c.importer([{**faux, "texte": "Un vrai fait de plus."}])
    t = c.donner("ana", hasard=lambda: 0)
    assert t["fait"]["texte"] == faux["texte"] and set(t) == {"id", "jeton", "genre", "fait"}
    c.recevoir("ana", t["id"], t["jeton"], lire_reponse({"preuves": [{"url": off, "citation": phrase}]}))
    assert c.controler_une(lambda url: phrase) and not c.validee() and not c.a_valider()
    assert [(v["pieges_recus"], v["pieges_rates"]) for v in c.volontaires() if v["nom"] == "ana"] == [(1, 1)]
    assert c.donner("ana", hasard=lambda: 0)["fait"]["texte"] == "Un vrai fait de plus." and "piege" not in json.dumps(c.etat())
    finir(c, d)
    # base d'avant la validation : la réponse déjà contrôlée devient un premier avis
    _, c, d = jouer()
    t = c.donner("ana")
    c.recevoir("ana", t["id"], t["jeton"], lire_reponse({"preuves": [{"url": off, "citation": phrase}]}))
    c.db.execute("UPDATE taches SET etat='fini', resultat='{}'")
    c.db.close()
    c = Chef(d.name)
    assert c.controler_une(lambda url: phrase) and c.a_valider()[0]["avis"] == 1
    finir(c, d)


def test_audit3():
    """Troisième audit de la 0.9.0 : preuve de l'auteur, anciens votes du site rattachés à une invitation, accusé des votes, limites locales, services."""
    import tempfile
    off, phrase = "https://minecraft.wiki/w/a", "Le port par défaut est 25565 partout."
    fait = {"texte": "Le port par défaut est 25565.", "type": "chiffre"}
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    try:
        # sites : sans www., sans port, un sous-domaine compte comme son site, les suffixes à deux mots (co.uk) sont gardés
        assert len({site_enregistrable(u) for u in ("https://www.minecraft.wiki/w/a", "https://fr.minecraft.wiki:8443/b", "http://MINECRAFT.wiki./c")}) == 1
        assert site_enregistrable("https://docs.exemple.co.uk/x") == "exemple.co.uk" and site_enregistrable("https://a.org/x") != site_enregistrable("https://b.org/x")
        assert site_enregistrable("http://127.0.0.1:8773/x") == "127.0.0.1"
        # 4 : la preuve de l'auteur, jointe à sa proposition, ne remet jamais ses 30 jours à zéro (un avis donné sur le fait d'un autre, si)
        c.inviter("ana")
        mm = c.qui(c.inscrire("203.0.113.5"))
        c.db.execute("UPDATE inscrits SET travail_depuis=?, derniere_aide=NULL WHERE nom=?", (123.0, mm))
        res = []
        assert c.proposer(mm, [{**fait, "preuves": [{"url": off, "citation": phrase}], "source": {"url": off}}], res) == 1 and res == ["ajoute"]
        assert c.relire_source(lambda u: phrase) and c.controler_une(lambda u: phrase)  # le chef relit d'abord la source, puis contrôle la preuve
        assert c.db.execute("SELECT volontaire, sens FROM avis WHERE tache=1").fetchone()[0] == mm  # son avis est bien là...
        assert tuple(c.db.execute("SELECT travail_depuis, derniere_aide FROM inscrits WHERE nom=?", (mm,)).fetchone()) == (123.0, None)  # ...mais ne compte pas
        c.importer([{**fait, "texte": "Le port du proxy est 25577."}])
        t = c.donner(mm, hasard=lambda: 1)
        while t["id"] != 2:
            assert c.rendre(mm, t["id"], t["jeton"])
            c.db.execute("UPDATE taches SET etat='refuse' WHERE id=?", (t["id"],))
            t = c.donner(mm, hasard=lambda: 1)
        c.recevoir(mm, t["id"], t["jeton"], lire_reponse({"preuves": [{"url": off, "citation": "Le port du proxy est 25577 partout."}]}))
        assert c.controler_une(lambda u: "Le port du proxy est 25577 partout.")
        assert c.db.execute("SELECT travail_depuis FROM inscrits WHERE nom=?", (mm,)).fetchone()[0] is None  # l'avis sur le fait d'un autre compte
        # 5 : ancien vote du site rattaché par un alias à une invitation (nom sans « site- ») : repris d'après sa marque, le fait est rejugé sans lui
        c.importer([{**fait, "texte": "Le port du relais est 25599."}])
        c.db.execute("INSERT INTO avis VALUES(3, 'ana', 'contre', '[]', ?, 1)", (NOTE_VOTE_SITE,))
        c.db.execute("UPDATE taches SET etat='equipe' WHERE id=3")
        c.db.execute("DELETE FROM meta WHERE cle='votes_site_migres'")  # une base d'avant le marqueur
        c.db.close()
        c = Chef(d.name)
        assert not c.db.execute("SELECT 1 FROM avis WHERE tache=3").fetchone() and c.db.execute("SELECT sens FROM votes_site WHERE nom='ana' AND tache=3").fetchone()[0] == "contre"
        assert c.db.execute("SELECT etat FROM taches WHERE id=3").fetchone()[0] == "a_faire" and c.db.execute("SELECT 1 FROM volontaires WHERE nom='ana'").fetchone()  # l'invitation reste
        # 6 : l'accusé ne couvre que les votes traités ou refusés pour de bon ; un votant neuf au-delà de 30 revient au lot suivant
        f, accuse = Path(d.name) / "votes.jsonl", Path(d.name) / "accuse.json"
        lignes = [{"seq": i + 1, "nom": f"w{i}", "id": "C3", "sens": "pour"} for i in range(40)]
        lignes[1] = {"seq": 2, "nom": "w1", "id": "C999", "sens": "pour"}  # fait inconnu : refusé pour de bon, donc accusé
        f.write_text("".join(json.dumps(v) + "\n" for v in lignes), encoding="utf-8")
        votes, differes = lire_votes(f), []
        assert c.votes_site(votes, differes) == 30 and differes == list(range(32, 41)) and dernier_seq(votes, differes) == 31 and dernier_seq(votes) == 40
        d2 = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # le même fichier, lu par la commande « votes » d'un chef tout neuf
        try:
            c2 = Chef(d2.name)
            c2.importer([{**fait, "texte": "Le port du relais est 25599."}] * 1)
            c2.importer([fait, {**fait, "texte": "Autre."}, {**fait, "texte": "Encore."}])
            c2.db.close()
            f.write_text("".join(json.dumps({**v, "id": "C1"} if v["id"] == "C3" else v) + "\n" for v in lignes), encoding="utf-8")
            main([d2.name, "votes", str(f), str(accuse)])
            assert json.loads(accuse.read_text(encoding="utf-8")) == {"seq": 31}  # le 32e votant neuf n'est pas accusé
            f.write_text("".join(json.dumps({**v, "id": "C1"}) + "\n" for v in lignes[31:]), encoding="utf-8")  # le site n'envoie plus que la suite
            main([d2.name, "votes", str(f), str(accuse)])
            assert json.loads(accuse.read_text(encoding="utf-8")) == {"seq": 40}
            c2 = Chef(d2.name)
            assert c2.db.execute("SELECT COUNT(*) FROM votes_site WHERE nom LIKE 'w%'").fetchone()[0] == 39
            c2.db.close()
        finally:
            d2.cleanup()
        # 3 : de la place pour le vérificateur derrière celles de Caddy, et une connexion lente est coupée vite
        assert CONNEXIONS_MAX >= CONNEXIONS_CADDY + 16 and DUREE_CONNEXION_S <= 20 and PAUSE_OCTETS_S <= 10
        # 2 : chaque service n'a le droit de se lier qu'à ses ports (fichiers du dépôt, absents d'une copie déployée seule)
        ici = Path(__file__).resolve().parent
        for chemin, ports in ((ici.parent / "site" / "argoveil-site.service", ["tcp:8790"]), (ici / "vps" / "verificateur" / "argoveil-verif.service", ["tcp:18090", "tcp:18091"])):
            if chemin.exists():
                lignes = chemin.read_text(encoding="utf-8").splitlines()
                assert sorted(x.split("=")[1] for x in lignes if x.startswith("SocketBindAllow=")) == sorted(ports) and "SocketBindDeny=any" in lignes, chemin
        if (ici / "vps" / "installer_vps.sh").exists():
            texte = (ici / "vps" / "installer_vps.sh").read_text(encoding="utf-8")
            assert all(x in texte for x in ("SocketBindAllow=tcp:8773", "SocketBindAllow=tcp:8790")) and texte.count("SocketBindDeny=any") == 2
    finally:
        c.db.close()
        d.cleanup()


def test_audit4():
    """Quatrième audit de la 0.9.0 : plafond global des propositions de membres, faits déjà publiés avec d'anciens votes du site, clé expirée, deux boucles de relecture."""
    import tempfile
    off, off2, phrase = "https://minecraft.wiki/w/a", "https://geysermc.org/a", "Le port par défaut est 25565 partout."
    fait = {"texte": "Le port par défaut est 25565.", "type": "chiffre"}
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    maxi, libre = globals()["PROPOSITIONS_EN_ATTENTE_MAX"], globals()["DISQUE_LIBRE_MIN"]
    try:
        # 1 : plafond global des propositions de membres en attente ; la capacité de confiance reste ; expiration après 30 jours ; disque presque plein
        c.inviter("ana")
        m1, m2 = c.qui(c.inscrire("203.0.113.5")), c.qui(c.inscrire("198.51.100.9"))
        faits = lambda deb, n: [{**fait, "texte": f"Le port du relais est {25500 + deb + i}.", **_YT} for i in range(n)]  # noqa: E731
        globals()["PROPOSITIONS_EN_ATTENTE_MAX"] = 3
        globals()["PROPOSITIONS_RESERVE"] = 0
        r1, r2, r3 = [], [], []
        c.proposer(m1, faits(0, 2), r1)
        c.proposer(m2, faits(2, 3), r2)
        assert r1 == ["ajoute"] * 2 and r2 == ["ajoute", "quota", "quota"]  # 3 en attente au plus pour tous les membres ensemble
        c.proposer("ana", faits(10, 3), r3)
        assert r3 == ["ajoute"] * 3  # la file de confiance garde sa place
        assert c.db.execute("SELECT COUNT(*) FROM taches").fetchone()[0] == 6
        _rv(c)
        a_faire = c.etat()["taches"]["a_faire"]
        c.db.execute("UPDATE proposes SET jour='2000-01-01' WHERE auteur IN (?,?)", (m1, m2))
        c.db.execute("UPDATE proposes SET jour='2000-01-01' WHERE auteur='ana'")  # une proposition de confiance, même vieille, n'expire pas
        assert c.expirer() == 3 and c.etat()["taches"].get("expire") == 3 and c.etat()["taches"]["a_faire"] == a_faire - 3
        assert c.db.execute("SELECT COUNT(*) FROM taches WHERE etat='expire'").fetchone()[0] == 3  # gardées, pas supprimées
        r4 = []
        c.proposer(m1, faits(20, 2), r4)
        assert r4 == ["ajoute", "ajoute"]  # de la place de nouveau
        globals()["DISQUE_LIBRE_MIN"] = 2**62  # plus assez de disque libre : refus propre, même pour la confiance
        r5, r6 = [], []
        c.proposer(m1, faits(30, 1), r5)
        c.proposer("ana", faits(31, 1), r6)
        assert r5 == ["quota"] and r6 == ["quota"]
    finally:
        globals()["PROPOSITIONS_EN_ATTENTE_MAX"], globals()["DISQUE_LIBRE_MIN"], globals()["PROPOSITIONS_RESERVE"] = maxi, libre, 1000
    try:
        # 5 : deux boucles de relecture : la file de confiance ne passe jamais derrière celle des membres
        c.db.execute("UPDATE taches SET etat='refuse'")
        rm, rc = [], []
        pf = {**fait, "texte": "Le port du proxy est 25577.", "preuves": [{"url": off, "citation": "Le port du proxy est 25577 partout."}], "source": {"url": off}}
        c.proposer(m1, [pf], rm)
        c.proposer("ana", [{**pf, "texte": "Le port du relais est 25588.", "preuves": [{"url": off, "citation": "Le port du relais est 25588 partout."}]}], rc)
        assert rm == ["ajoute"] and rc == ["ajoute"] and c.etat()["taches"]["recu"] == 0 and c.etat()["taches"]["a_relire_source"] == 2  # l'invitation aussi attend la relecture du chef
        assert c.relire_source(lambda u: "Le port du proxy est 25577 partout.", file="membres") and c.etat()["taches"]["recu"] == 1 and c.etat()["taches"]["a_relire_source"] == 1
        lire = lambda u: "Le port du proxy est 25577 partout. Le port du relais est 25588 partout."  # noqa: E731
        assert c.controler_une(lire, file="confiance") and c.controler_une(lire, file="confiance") and not c.controler_une(lire, file="confiance") and c.etat()["taches"]["recu"] == 1  # relue puis contrôlée ; le membre attend toujours
        assert c.controler_une(lire, file="membres") and not c.controler_une(lire, file="membres") and c.etat()["taches"]["recu"] == 0
        # 4 : clé membre expirée : 401 avec un code lisible par machine ; se réinscrire reste possible (mêmes plafonds)
        s = serveur(c, "127.0.0.1", 0)
        threading.Thread(target=s.serve_forever, daemon=True).start()

        def appel(chemin, cle=None, ip="192.0.2.1"):
            h = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=10)
            h.request("POST", chemin, b"{}", {"X-Forwarded-For": ip, **({"Authorization": "Bearer " + cle} if cle else {})})
            r = h.getresponse()
            corps = json.loads(r.read() or b"{}")
            h.close()
            return r.status, corps
        try:
            cle = appel("/inscrire")[1]["cle"]
            assert appel("/etat", cle)[0] == 200
            c.db.execute("UPDATE inscrits SET travail_depuis=? WHERE nom=?", (time.time() - INACTIVITE_S - 5, c.qui(cle)))
            statut, corps = appel("/etat", cle)
            assert statut == 401 and corps["code"] == "acces_retire"
            statut, corps = appel("/etat", "m-inconnue")
            assert statut == 401 and corps["code"] == "cle_refusee"
            statut, neuve = appel("/inscrire")
            assert statut == 200 and neuve["cle"] != cle and appel("/etat", neuve["cle"])[0] == 200  # la réinscription marche, avec les mêmes plafonds par adresse
        finally:
            s.shutdown()
            s.server_close()
        # 2 : faits déjà publiés avec d'anciens votes du site : rejugés ; ceux qui ne tiennent plus quittent la publication, avec un nouveau « pub » à leur retour
        c.db.execute("UPDATE taches SET etat='refuse'")
        c.importer([{**fait, "texte": "Le port du dynmap est 8123."}, {**fait, "texte": "Le port de la carte est 8124."}])
        ids = c.db.execute("SELECT id FROM taches WHERE etat='a_faire' ORDER BY id").fetchall()
        t1, t2 = ids[0][0], ids[1][0]

        def avis_sur(nom, tache, url, texte):
            c.db.execute("UPDATE taches SET etat='a_faire' WHERE id=?", (tache,))
            t = c.donner(nom, hasard=lambda: 1)
            while t["id"] != tache:
                assert c.rendre(nom, t["id"], t["jeton"])
                t = c.donner(nom, hasard=lambda: 1)
            assert c.recevoir(nom, t["id"], t["jeton"], lire_reponse({"preuves": [{"url": url, "citation": texte}]})) == "recu" and c.controler_une(lambda u: texte)
        c.inviter("bob")
        p1, p2 = "Le port du dynmap est 8123 partout.", "Le port de la carte est 8124 partout."
        avis_sur("ana", t1, off, p1)
        avis_sur("bob", t1, off2, p1)  # t1 tient seul : deux preuves de deux sites
        avis_sur("ana", t2, off, p2)  # t2 n'a qu'une preuve : un ancien vote du site l'avait fait valider
        assert c.db.execute("SELECT etat FROM taches WHERE id=?", (t1,)).fetchone()[0] == "valide"
        c.db.execute("UPDATE taches SET etat='valide', resultat='{\"statut\": \"verifie\"}' WHERE id=?", (t2,))
        for t in (t1, t2):
            c.db.execute("INSERT INTO volontaires(nom, empreinte, role) VALUES(?, ?, 'verifier')", (f"site-lea{t}", f"x{t}"))
            c.db.execute("INSERT INTO avis VALUES(?, ?, 'pour', '[]', ?, 1)", (t, f"site-lea{t}", NOTE_VOTE_SITE))
        pub1, pub2 = [c.db.execute("SELECT pub FROM taches WHERE id=?", (t,)).fetchone()[0] for t in (t1, t2)]
        assert pub1 and pub2
        c.db.execute("DELETE FROM meta WHERE cle='votes_site_migres'")  # une base d'avant le marqueur
        c.db.close()
        c = Chef(d.name)
        etat = lambda t: tuple(c.db.execute("SELECT etat, pub IS NULL FROM taches WHERE id=?", (t,)).fetchone())  # noqa: E731
        assert etat(t1) == ("valide", 0) and c.db.execute("SELECT pub FROM taches WHERE id=?", (t1,)).fetchone()[0] == pub1  # tient sans le vote : reste publié, même numéro
        assert etat(t2)[0] == "a_faire" and etat(t2)[1] == 1 and c.db.execute("SELECT resultat FROM taches WHERE id=?", (t2,)).fetchone()[0] is None  # ne tient plus : retiré
        assert len(c.validee()) == 1 and c.db.execute("SELECT COUNT(*) FROM votes_site").fetchone()[0] == 2
        avis_sur("bob", t2, off2, p2)  # la deuxième preuve arrive : il revient avec un NOUVEAU numéro
        assert c.db.execute("SELECT etat FROM taches WHERE id=?", (t2,)).fetchone()[0] == "valide" and c.db.execute("SELECT pub FROM taches WHERE id=?", (t2,)).fetchone()[0] > pub2
    finally:
        c.db.close()
        d.cleanup()


def test_audit5():
    """Cinquième audit de la 0.9.0 : plafond de TOUT ce que les membres ont proposé, expiration malgré leur propre preuve, purge, seuils de disque, génération, places de lecture."""
    import tempfile
    off = "https://minecraft.wiki/w/a"
    ph = lambda n: f"Le port du relais est {25500 + n} partout."  # noqa: E731
    fait = {"texte": "Le port par défaut est 25565.", "type": "chiffre"}
    faits = lambda deb, n, **k: [{**fait, "texte": f"Le port du relais est {25500 + deb + i}.", **_YT, **k} for i in range(n)]  # noqa: E731
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    reglages = {k: globals()[k] for k in ("PROPOSITIONS_EN_ATTENTE_MAX", "PROPOSITIONS_RESERVE", "DISQUE_LIBRE_MIN", "DISQUE_LIBRE_MEMBRES_MIN", "PAGE_DUREE_S", "PAGE_DUREE_MEMBRES_S")}
    try:
        c.inviter("ana")
        m1, m2 = c.qui(c.inscrire("203.0.113.5")), c.qui(c.inscrire("198.51.100.9"))
        # 1 : le plafond compte tout ce que les membres ont proposé et qui n'est pas publié (prêté, à l'équipe…), pas seulement « a_faire »
        globals()["PROPOSITIONS_EN_ATTENTE_MAX"] = 4
        globals()["PROPOSITIONS_RESERVE"] = 0
        r = []
        c.proposer(m1, faits(0, 3), r)
        assert r == ["ajoute"] * 3
        c.db.execute("UPDATE taches SET etat='en_cours' WHERE id=1")
        c.db.execute("UPDATE taches SET etat='equipe' WHERE id=2")
        r = []
        c.proposer(m2, faits(10, 3), r)
        assert r == ["ajoute", "quota", "quota"]  # 3 (a_faire + prêté + équipe) + 1 = 4
        c.db.execute("UPDATE taches SET etat='valide' WHERE id=1")  # publié : libère sa place
        r = []
        c.proposer(m2, faits(20, 3), r)
        assert r == ["ajoute", "quota", "quota"]
        # expiration : la preuve de l'auteur ne la retarde pas, l'avis d'un AUTRE la retarde
        c.db.execute("UPDATE taches SET etat='a_faire'")
        c.db.execute("DELETE FROM avis")
        c.db.execute("UPDATE taches SET etat='refuse'")
        globals()["PROPOSITIONS_EN_ATTENTE_MAX"] = 5000
        r = []
        c.proposer(m1, [{**faits(40, 1)[0], "preuves": [{"url": off, "citation": ph(40)}]}, *faits(41, 1)], r)
        assert r == ["ajoute", "ajoute"]
        _rv(c, lambda u: ph(40) + " " + _page_essai(c)(u))
        pid = c.db.execute("SELECT MAX(id) - 1 FROM taches").fetchone()[0]
        assert c.controler_une(lambda u: ph(40))  # l'avis de l'auteur (sa preuve) est dans la base
        assert [a["volontaire"] for a in c.avis(pid)] == [m1] and c.db.execute("SELECT etat FROM taches WHERE id=?", (pid,)).fetchone()[0] == "a_faire"
        c.db.execute("UPDATE proposes SET jour=date('now', '-40 days') WHERE auteur=?", (m1,))
        autre = c.db.execute("SELECT MAX(id) FROM taches").fetchone()[0]
        c.db.execute("UPDATE taches SET etat='a_faire', volontaire=NULL, reponse=NULL WHERE id=?", (autre,))  # son contrôle n'est pas l'objet de cet essai
        c.db.execute("INSERT INTO avis VALUES(?, 'ana', 'sans', '[]', 'x', 1)", (autre,))  # un avis d'un autre : retarde
        assert c.expirer() == 1 and c.db.execute("SELECT etat FROM taches WHERE id=?", (pid,)).fetchone()[0] == "expire" and c.db.execute("SELECT etat FROM taches WHERE id=?", (autre,)).fetchone()[0] == "a_faire"
        # purge : expirée depuis plus de 60 jours (donc proposée il y a plus de 90) : contenu vidé, ligne gardée, le même fait reproposé reste un doublon
        assert c.db.execute("SELECT fait <> '{}' FROM taches WHERE id=?", (pid,)).fetchone()[0] == 1
        c.db.execute("UPDATE proposes SET jour=date('now', '-80 days') WHERE tache=?", (pid,))
        c.expirer()
        assert c.db.execute("SELECT fait <> '{}' FROM taches WHERE id=?", (pid,)).fetchone()[0] == 1  # 80 jours : pas encore
        c.db.execute("UPDATE proposes SET jour='2000-01-01' WHERE tache=?", (pid,))
        c.expirer()
        assert tuple(c.db.execute("SELECT etat, fait, source, reponse, resultat FROM taches WHERE id=?", (pid,)).fetchone()) == ("expire", "{}", "{}", None, None)
        assert not c.db.execute("SELECT 1 FROM avis WHERE tache=?", (pid,)).fetchone()
        r = []
        c.proposer(m2, [{**faits(40, 1)[0]}], r)
        assert r == ["ajoute"] and c.db.execute("SELECT etat FROM taches WHERE id=?", (pid,)).fetchone()[0] == "a_relire_source"  # un fait expiré reproposé avec une preuve neuve reprend sa place
        # deux clés membres ne se protègent pas l'une l'autre ; « sans_preuve » expire même avec l'avis d'une clé de confiance
        r = []
        c.proposer(m1, faits(900, 2), r)
        assert r == ["ajoute", "ajoute"]
        t1, t2 = [x for (x,) in c.db.execute("SELECT id FROM taches ORDER BY id DESC LIMIT 2")][::-1]
        c.db.execute("UPDATE proposes SET jour=date('now', '-40 days') WHERE tache IN (?, ?)", (t1, t2))
        c.db.execute("INSERT INTO avis VALUES(?, ?, 'pour', '[]', 'x', 1)", (t1, m2))  # avis d'un autre MEMBRE : ne retarde pas
        c.db.execute("INSERT INTO avis VALUES(?, 'ana', 'sans', '[]', 'x', 1)", (t2,))  # avis de confiance, mais personne n'a de preuve
        c.db.execute("UPDATE taches SET etat='sans_preuve' WHERE id=?", (t2,))
        assert c.expirer() == 2 and {e for (e,) in c.db.execute("SELECT etat FROM taches WHERE id IN (?, ?)", (t1, t2))} == {"expire"}
        c.db.close()
        c = Chef(d.name)  # la base se rouvre avec une ligne vidée
        # seuils de disque séparés : membres refusés sous 2 Go, confiance sous 500 Mo
        globals()["DISQUE_LIBRE_MEMBRES_MIN"] = 2**62
        r1, r2 = [], []
        c.proposer(m2, faits(60, 1), r1)
        c.proposer("ana", faits(61, 1), r2)
        assert r1 == ["quota"] and r2 == ["ajoute"]
        globals()["DISQUE_LIBRE_MIN"] = 2**62
        r3 = []
        c.proposer("ana", faits(62, 1), r3)
        assert r3 == ["quota"]
        globals().update(reglages)
        # 3 : retirer le dernier fait publié ne passe pas pour une restauration de sauvegarde
        c.db.execute("UPDATE taches SET etat='refuse'")
        c.importer([{**fait, "texte": "Le port du dynmap est 8123."}])
        tid = c.db.execute("SELECT MAX(id) FROM taches").fetchone()[0]
        c.db.execute("UPDATE taches SET etat='valide', resultat='{}' WHERE id=?", (tid,))
        pub = c.db.execute("SELECT pub FROM taches WHERE id=?", (tid,)).fetchone()[0]
        c.noter_pub_vu(pub)
        c.db.execute("UPDATE taches SET etat='a_faire', resultat=NULL, pub=NULL WHERE id=?", (tid,))
        c.db.execute("INSERT INTO meta VALUES('pub_plancher', ?)", (str(pub),))
        g = c.generation()
        c.db.close()
        c = Chef(d.name)
        assert c.generation() == g  # retrait : pas de nouvelle génération
        c.db.execute("DELETE FROM meta WHERE cle='pub_plancher'")  # sans plancher, c'est bien une base plus ancienne
        c.db.close()
        c = Chef(d.name)
        assert c.generation() != g
        # 4 : les places de lecture et la durée des membres sont à part
        vrai_dns = socket.getaddrinfo
        socket.getaddrinfo = lambda *x, **k: time.sleep(6)
        globals()["PAGE_DUREE_S"], globals()["PAGE_DUREE_MEMBRES_S"] = 2, 1
        pris = [_LECTEURS[True].acquire(blocking=False) for _ in range(LECTEURS_MEMBRES)]
        try:
            try:
                lire_page("https://exemple.org/", membre=True)
                raise AssertionError("lecture de membre acceptée")
            except OSError as e:
                assert "trop de lectures" in str(e)  # les places des membres sont prises...
            try:
                lire_page("https://exemple.org/")
                raise AssertionError("lecture bloquée acceptée")
            except OSError as e:
                assert "trop lente" in str(e), e  # ...celles de la confiance ne le sont pas
            [_LECTEURS[True].release() for x in pris if x]
            pris = []
            debut = time.time()
            try:
                lire_page("https://exemple.org/", membre=True)
            except OSError as e:
                assert "trop lente" in str(e) and time.time() - debut < 3.6, e  # durée de membre : 1 s + 2 s de marge, pas celle de la confiance
        finally:
            socket.getaddrinfo = vrai_dns
            globals().update(reglages)
            [_LECTEURS[True].release() for x in pris if x]
        # controler_une : la preuve d'un membre est lue avec lire_page_membre, celle d'une clé de confiance avec lire_page
        c.db.execute("UPDATE taches SET etat='refuse'")
        c.proposer(m1, [{**faits(80, 1)[0], "preuves": [{"url": off, "citation": ph(80)}]}])
        vus, vrai = [], globals()["lire_page_membre"]
        globals()["lire_page_membre"] = lambda url: vus.append(url) or ph(80)
        vraie_video, globals()["disponibilite_video"] = globals()["disponibilite_video"], lambda u, d=None, confiance=False: "public"
        try:
            assert c.controler_une(file="membres") and vus == [off]
        finally:
            globals()["lire_page_membre"], globals()["disponibilite_video"] = vrai, vraie_video
        time.sleep(1.5)  # les fils de lecture bloqués plus haut finissent
        # 2 : le dossier d'échange garde le groupe du chef (installateur et guide de migration)
        ici = Path(__file__).resolve().parent / "vps"
        for f in (ici / "installer_vps.sh", ici / "README.md"):
            if f.exists():
                assert "-g argoveil -m 2750 /var/lib/argoveil-echange" in f.read_text(encoding="utf-8"), f
    finally:
        globals().update(reglages)
        c.db.close()
        d.cleanup()


def test_audit6():
    """Sixième audit de la 0.9.0 : échéance maximale d'une proposition de membre, purge des motifs de refus."""
    import tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    try:
        c.inviter("ana")
        m1 = c.qui(c.inscrire("203.0.113.5"))
        r = []
        c.proposer(m1, [{"texte": f"Le port du relais est {26000 + i}.", "type": "chiffre", **_YT} for i in range(2)], r)
        assert r == ["ajoute"] * 2
        _rv(c)
        t1, t2 = [x[0] for x in c.db.execute("SELECT id FROM taches ORDER BY id")]
        c.db.execute("DELETE FROM avis")  # les avis des auteurs (leur preuve) ne sont pas l objet de cet essai
        for t in (t1, t2):  # un avis d'une clé de confiance (« sans ») protège 30 jours, pas davantage
            c.db.execute("INSERT INTO avis VALUES(?, 'ana', 'sans', '[]', 'https://prive.example/x', 1)", (t,))
        c.db.execute("UPDATE taches SET etat='equipe' WHERE id=?", (t2,))
        c.db.execute("INSERT INTO refus VALUES(?, 'ana', 'https://prive.example/page', CAST(strftime('%s', 'now') AS REAL))", (t1,))
        c.db.execute("INSERT INTO refus VALUES(999, 'ana', 'autre fait', CAST(strftime('%s', 'now') AS REAL))")
        c.db.execute("INSERT INTO refus VALUES(998, 'ana', 'https://vieux.example/', CAST(strftime('%s', 'now', '-91 days') AS REAL))")  # motif de 91 jours, fait d'un autre état
        c.db.execute("UPDATE proposes SET jour=date('now', '-45 days')")
        assert c.expirer() == 0  # 45 jours, avis de confiance : protégées
        c.db.execute("UPDATE proposes SET jour=date('now', '-61 days')")
        assert c.expirer() == 2 and {x[0] for x in c.db.execute("SELECT etat FROM taches")} == {"expire"}  # 61 jours : plus rien ne les protège
        assert c.db.execute("SELECT COUNT(*) FROM avis").fetchone()[0] == 2 and c.db.execute("SELECT COUNT(*) FROM refus").fetchone()[0] == 2  # pas encore vidées ; le motif de 91 jours est déjà parti, selon sa propre date
        c.db.execute("UPDATE proposes SET jour=date('now', '-91 days') WHERE tache=?", (t1,))
        c.expirer()
        assert not c.db.execute("SELECT 1 FROM avis WHERE tache=?", (t1,)).fetchone() and not c.db.execute("SELECT 1 FROM refus WHERE tache=?", (t1,)).fetchone()
        assert c.db.execute("SELECT fait FROM taches WHERE id=?", (t1,)).fetchone()[0] == "{}"
        assert c.db.execute("SELECT 1 FROM avis WHERE tache=?", (t2,)).fetchone() and c.db.execute("SELECT 1 FROM refus WHERE tache=999").fetchone()  # le reste n'est pas touché
    finally:
        c.db.close()
        d.cleanup()


def test_audit7():
    """Septième audit de la 0.9.0 : le chef relit lui-même la source et les preuves d'un membre avant de donner son fait ; plafond par groupe réseau."""
    import tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    groupe_max = globals()["PROPOSITIONS_GROUPE_MAX"]
    try:
        c.inviter("ana")
        c.inviter("bob")
        m1 = c.qui(c.inscrire("203.0.113.5"))
        ph = lambda n: f"Le port du relais est {27000 + n} partout."  # noqa: E731
        fait = lambda n, **k: {"texte": f"Le port du relais est {27000 + n}.", "type": "chiffre", **k}  # noqa: E731
        pr = lambda n, url="https://minecraft.wiki/w/a", cit=None: {"preuves": [{"url": url + str(n), "citation": cit or ph(n)}]}  # noqa: E731
        src = lambda n: {"source": {"url": f"https://minecraft.wiki/w/a{n}"}}  # noqa: E731
        r = []
        c.proposer(m1, [fait(1, **pr(1), **src(1)), fait(2, **pr(2, cit="Le port du relais est 27002 partout, dit une notice que la page ne contient pas."), **src(2)), fait(3, **pr(3), **src(3)),
                        fait(4, **pr(4), **src(4)), fait(5, **pr(5), **src(5)), fait(6, **src(6)), fait(7, source={"video": "abc"}),
                        fait(8, **pr(8), source={"url": "https://www.youtube.com/watch?v=pubpubpub01"}), fait(9, **pr(9), source={"url": "https://youtu.be/prive000000"}),
                        fait(10, **pr(10), source={"url": "https://www.youtube.com/watch?v=inconnu0000"})], r)  # une vidéo ne suffit plus : la preuve de page est obligatoire
        assert r == ["ajoute"] * 5 + ["refuse"] * 2 + ["ajoute"] * 3  # une source web sans citation et une source sans adresse sont refusées tout de suite, sans rien télécharger
        r = []
        c.proposer(m1, [fait(13, source={"url": "https://www.youtube.com/watch?v=pubpubpub01"}, preuves=[])], r)
        assert r == ["refuse"]  # une vidéo seule n'est plus une preuve : citation publique seule
        t = lambda n: c.db.execute("SELECT id FROM taches WHERE fait LIKE ?", (f"%{27000 + n}.%",)).fetchone()[0]  # noqa: E731
        vivants = (1, 2, 3, 4, 5, 8, 9, 10)
        ids = {n: t(n) for n in vivants}
        etat = lambda n: tuple(c.db.execute("SELECT etat, fait, resultat FROM taches WHERE id=?", (ids[n],)).fetchone())  # noqa: E731
        assert [etat(n)[0] for n in vivants] == ["a_relire_source"] * 8
        assert c.donner("ana", hasard=lambda: 1) is None and "2700" not in json.dumps(c.pour_site())  # jamais donné (/tache), jamais sur le site avant la relecture
        pages = {"https://minecraft.wiki/w/a1": ph(1), "https://minecraft.wiki/w/a2": ph(2), "https://minecraft.wiki/w/a6": ph(6), "https://minecraft.wiki/w/a8": ph(8), "https://minecraft.wiki/w/a9": ph(9), "https://minecraft.wiki/w/a10": ph(10)}

        def lire(url):
            if url.endswith("a3"):
                raise urllib.error.HTTPError(url, 403, "Interdit", {}, None)
            if url.endswith("a4"):
                raise OSError("adresse privée refusée")
            if url.endswith("a5"):
                raise OSError("page trop lente")
            return pages[url]
        video = lambda u: {"pubpubpub01": "public", "prive000000": "private"}.get(u.split("=")[-1].split("/")[-1])  # noqa: E731 — « inconnu » : yt-dlp absent ou en panne (None)
        for _ in range(8):
            c.relire_source(lire, 1000.0, video=video)
        assert etat(1)[0] == "recu"  # source et preuve relues, citation retrouvée : il est contrôlé ensuite par la boucle comme avant
        for n, motif in ((2, "citation absente"), (3, "page refusee"), (4, "page refusee"), (9, "video non publique")):
            e = etat(n)
            assert e[0] == "refuse" and e[1] == "{}" and json.loads(e[2]) == {"motif": motif}, (n, e)
        assert etat(8)[0] == "recu"  # vidéo « public » et page relue : contrôlé ensuite
        assert etat(10)[0] == "a_relire_source" and etat(10)[1] != "{}"  # yt-dlp absent ou en panne : on ne sait pas, la proposition n'est pas vidée, nouvel essai plus tard
        assert etat(5)[0] == "a_relire_source"  # page momentanément lente : un nouvel essai plus tard
        assert not c.relire_source(lire, 1000.0, video=video)  # pas avant le délai
        assert c.relire_source(lire, 1700.0, video=video) and etat(5)[0] == "a_relire_source" and c.relire_source(lire, 2400.0, video=video) and etat(5)[0] == "refuse" and json.loads(etat(5)[2]) == {"motif": "page illisible"}
        assert "http" not in json.dumps([tuple(x) for x in c.db.execute("SELECT * FROM refus")]) + json.dumps([etat(n)[2] for n in vivants])  # aucun motif ne garde une adresse
        # une clé de confiance : sa preuve est relue par le chef avant tout (file « confiance »), puis contrôlée
        r = []
        c.proposer("ana", [fait(20, **pr(20), **src(20))], r)
        etat20 = lambda: c.db.execute("SELECT etat FROM taches WHERE fait LIKE ?", (f"%{27020}.%",)).fetchone()[0]  # noqa: E731
        assert r == ["ajoute"] and etat20() == "a_relire_source" and c.relire_source(lambda u: ph(20), 1000.0, video=video, file="confiance") and etat20() == "recu"
        # plafond par groupe réseau : 3 places pour un même groupe, les autres groupes ne sont pas touchés
        c.db.execute("UPDATE taches SET etat='refuse'")
        globals()["PROPOSITIONS_GROUPE_MAX"] = 3
        a, b = c.qui(c.inscrire("198.51.100.7")), c.qui(c.inscrire("198.51.100.8"))  # même /24 : même groupe
        autre = c.qui(c.inscrire("192.0.2.9"))
        ra, rb, rc = [], [], []
        c.proposer(a, [fait(30 + i, **_YT) for i in range(2)], ra)
        c.proposer(b, [fait(40 + i, **_YT) for i in range(3)], rb)
        c.proposer(autre, [fait(50 + i, **_YT) for i in range(3)], rc)
        assert ra == ["ajoute"] * 2 and rb == ["ajoute", "quota", "quota"] and rc == ["ajoute"] * 3
    finally:
        globals()["PROPOSITIONS_GROUPE_MAX"] = groupe_max
        c.db.close()
        d.cleanup()


def test_audit8():
    """Huitième audit de la 0.9.0 : source obligatoire et vidéos vérifiées par le chef, migration, essai de 7 jours, réserve des petits groupes, alternance."""
    import tempfile
    from unittest import mock
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    reglages = {k: globals()[k] for k in ("PROPOSITIONS_EN_ATTENTE_MAX", "PROPOSITIONS_RESERVE", "PROPOSITIONS_PETIT_GROUPE", "PREUVES_ATTENTE_MEMBRE", "PREUVES_ATTENTE_GROUPE", "disponibilite_video", "lire_page_membre")}
    ph = lambda n: f"Le port du relais est {28000 + n} partout."  # noqa: E731
    fait = lambda n, **k: {"texte": f"Le port du relais est {28000 + n}.", "type": "chiffre", **k}  # noqa: E731
    try:
        c.inviter("ana")
        c.inviter("serveur")
        # adresses : le nom du site ne compte pas la casse, le chemin la compte
        assert adresse_norm("https://WWW.Exemple.org/Page/A#x") == "exemple.org/Page/A" and adresse_norm("https://exemple.org/page/a") != adresse_norm("https://exemple.org/Page/A")
        assert adresse_exacte("HTTPS://WWW.Exemple.org/a/#x") == "https://www.exemple.org/a/" and len({adresse_exacte(u) for u in ("https://x.org/a", "http://x.org/a", "https://www.x.org/a", "https://x.org/a/")}) == 4
        # 1 : /source_publique : voir test_audit9 (empreinte du passage, a_retenter)
        # 2 : vidéos : seule « public » de yt-dlp passe ; pas de yt-dlp = « vérification impossible »
        with mock.patch.dict(os.environ, {"ARGOVEIL_YTDLP": str(Path(d.name) / "absent")}):
            assert disponibilite_video("https://www.youtube.com/watch?v=xxxxxxxxxxx") is None
        with mock.patch.dict(os.environ, {"ARGOVEIL_YTDLP": str(Path(__file__))}), mock.patch.object(subprocess, "run") as run:
            run.return_value = mock.Mock(returncode=0, stdout="public\n")
            assert disponibilite_video("https://www.youtube.com/watch?v=xxxxxxxxxxx") == "public"
            cmd = run.call_args.args[0]
            assert cmd[1:7] == ["--skip-download", "--no-playlist", "--print", "availability", "--ignore-config", "--no-cache-dir"] and cmd[-1] == "https://www.youtube.com/watch?v=xxxxxxxxxxx" and VIDEO_DELAI_S - 1 < run.call_args.kwargs["timeout"] <= VIDEO_DELAI_S
            run.return_value = mock.Mock(returncode=1, stdout="")
            assert disponibilite_video("https://www.youtube.com/watch?v=xxxxxxxxxxx") is None
            run.return_value = mock.Mock(returncode=0, stdout="private\npublic\n")
            assert disponibilite_video("https://www.youtube.com/watch?v=xxxxxxxxxxx") == "playlist"  # une liste de vidéos n'est jamais « public »
        # migration : les propositions de membres déjà là repassent par la relecture (une seule fois)
        m1 = c.qui(c.inscrire("198.51.100.7"))
        for i in (1, 2, 3):
            c.importer([fait(i)])
        ids = [x[0] for x in c.db.execute("SELECT id FROM taches ORDER BY id DESC LIMIT 3")][::-1]
        pour = {ids[0]: {"url": "https://minecraft.wiki/w/z1"}, ids[1]: {}, ids[2]: {"url": "https://www.youtube.com/watch?v=pubpubpub01"}}
        for t, src in pour.items():
            c.db.execute("UPDATE taches SET source=? WHERE id=?", (json.dumps(src), t))
            c.db.execute("INSERT INTO proposes VALUES(?,?, '2026-12-18')", (t, m1))
        c.db.execute("INSERT INTO avis VALUES(?, ?, 'pour', ?, '', 1)", (ids[0], m1, json.dumps([["https://minecraft.wiki/w/z1", "officielle", f"Citation : « {ph(1)} »"]])))
        c.db.execute("INSERT INTO avis VALUES(?, ?, 'pour', ?, '', 1)", (ids[2], m1, json.dumps([["https://minecraft.wiki/w/z3", "officielle", f"Citation : « {ph(3)} »"]])))  # la vidéo ne suffit pas : sa preuve de page
        c.db.execute("DELETE FROM meta WHERE cle='relecture_membres'")
        c.db.close()
        c = Chef(d.name)
        e = lambda t: tuple(c.db.execute("SELECT etat, fait, volontaire FROM taches WHERE id=?", (t,)).fetchone())  # noqa: E731
        assert e(ids[0])[0] == "a_relire_source" and e(ids[0])[2] == m1 and json.loads(c.db.execute("SELECT reponse FROM taches WHERE id=?", (ids[0],)).fetchone()[0])["preuves"][0]["citation"] == ph(1)
        assert e(ids[1])[:2] == ("refuse", "{}") and e(ids[2])[0] == "a_relire_source"  # sans adresse de source : refusée et vidée ; la vidéo attend yt-dlp
        c.db.close()
        c = Chef(d.name)
        assert e(ids[1])[0] == "refuse" and e(ids[0])[0] == "a_relire_source"  # une seule fois : rouvrir ne refait rien
        # 4 : une page web sans citation ne télécharge rien
        c.db.execute("UPDATE taches SET etat='a_relire_source', volontaire=?, reponse=NULL, source=?, fait=? WHERE id=?",
                     (m1, json.dumps({"url": "https://minecraft.wiki/w/jamais"}), json.dumps(fait(1)), ids[1]))
        vus = []
        while c.relire_source(lambda u: vus.append(u) or "", video=lambda u: "public"):
            pass
        assert "https://minecraft.wiki/w/jamais" not in vus and e(ids[1])[:2] == ("refuse", "{}")
        # alternance : une source, une réponse reçue, une source, une réponse reçue
        c.db.execute("UPDATE taches SET etat='refuse'")
        globals()["disponibilite_video"] = lambda u, delai=None, confiance=False: "public"
        try:
            r = []
            c.proposer(m1, [fait(10, **_YT), fait(11, **_YT), fait(12, preuves=[{"url": "https://minecraft.wiki/w/p", "citation": ph(12)}], source={"url": "https://minecraft.wiki/w/p"})], r)
            assert r == ["ajoute"] * 3
            t12 = c.db.execute("SELECT id FROM taches WHERE fait LIKE '%28012.%'").fetchone()[0]
            c.db.execute("UPDATE taches SET etat='recu' WHERE id=?", (t12,))  # sa source a déjà été relue : sa preuve attend le contrôle
            etats = lambda: sorted(x[0] for x in c.db.execute("SELECT etat FROM taches WHERE etat<>'refuse'"))  # noqa: E731
            tout = lambda u: _page_essai(c)(u) + " " + ph(12)  # noqa: E731 — la page contient les citations des trois faits
            for attendu in (["a_relire_source", "recu", "recu"], ["a_faire", "a_relire_source", "recu"], ["a_faire", "recu", "recu"], ["a_faire", "a_faire", "recu"], ["a_faire", "a_faire", "a_faire"]):
                assert c.controler_une(tout, file="membres") and etats() == attendu, attendu  # source, réponse reçue, source, réponse reçue : l'une après l'autre
            assert not c.controler_une(tout, file="membres")
        finally:
            globals().update(reglages)
        # 3 : période d'essai de 7 jours aussi pour /proposer (PROPOSES_NEUVE_PAR_JOUR), réserve des petits groupes sous saturation (plafond dur)
        c.db.execute("UPDATE taches SET etat='refuse'")
        globals()["PREUVES_ATTENTE_MEMBRE"] = globals()["PREUVES_ATTENTE_GROUPE"] = 10_000
        neuve = c.qui(c.inscrire("192.0.2.77"))
        r = []
        assert c.proposer(neuve, [fait(1000 + i, **_YT) for i in range(PROPOSES_NEUVE_PAR_JOUR + 2)], r) == PROPOSES_NEUVE_PAR_JOUR and r.count("quota") == 2
        c.db.execute("UPDATE inscrits SET quand=? WHERE nom=?", (time.time() - AGE_NEUVE_S - 5, neuve))
        r = []
        assert c.proposer(neuve, [fait(200 + i, **_YT) for i in range(5)], r) == 5  # plus de période d'essai : la limite normale (300 par jour)
        c.db.execute("UPDATE taches SET etat='refuse'")
        globals()["PROPOSITIONS_EN_ATTENTE_MAX"], globals()["PROPOSITIONS_RESERVE"], globals()["PROPOSITIONS_PETIT_GROUPE"] = 3, 2, 2
        a, b, g3 = (c.qui(c.inscrire(ip)) for ip in ("198.18.1.1", "198.19.2.2", "192.0.3.3"))
        c.db.execute("UPDATE inscrits SET quand=0")  # hors période d'essai
        ra, rb, rb2, rg = [], [], [], []
        c.proposer(a, [fait(300 + i, **_YT) for i in range(4)], ra)
        assert ra == ["ajoute"] * 3 + ["quota"]  # le groupe A remplit la file (3) ; son quatrième fait attend
        c.db.execute("UPDATE taches SET etat='refuse'")
        c.proposer(a, [fait(310 + i, **_YT) for i in range(3)], [])  # file pleine : 3 places de A
        c.proposer(b, [fait(320 + i, **_YT) for i in range(5)], rb)
        assert rb == ["ajoute"] * 2 + ["quota"] * 3  # un groupe absent de la file est admis dans la réserve, jusqu'à PETIT_GROUPE (ici 2) places
        c.proposer(b, [fait(330, **_YT)], rb2)
        assert rb2 == ["quota"]  # il n'est plus absent de la file : plus de réserve pour lui
        c.proposer(g3, [fait(340, **_YT)], rg)
        assert rg == ["quota"]  # plafond dur atteint : 3 + 2
    finally:
        globals().update(reglages)
        c.db.close()
        d.cleanup()


def test_audit9():
    """Neuvième audit de la 0.9.0 : /source_publique par empreinte du passage (publiques / a_retenter), écran de connexion, relecture de toutes les propositions,
    expiration sous saturation, filtre de données privées borné et sans retour arrière, adresses comparées exactement."""
    import tempfile
    from unittest import mock
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    reglages = {k: globals()[k] for k in ("PROPOSITIONS_EN_ATTENTE_MAX", "PROPOSITIONS_RESERVE", "SOURCE_BUDGET_S", "lire_page_source", "lire_page_source_confiance", "disponibilite_video", "PREUVES_ATTENTE_MEMBRE", "PREUVES_ATTENTE_GROUPE")}
    ph = lambda n: f"Le port du relais est {29000 + n} partout."  # noqa: E731
    fait = lambda n, **k: {"texte": f"Le port du relais est {29000 + n}.", "type": "chiffre", **k}  # noqa: E731
    try:
        c.inviter("ana")
        c.inviter("verif")
        c.role("verif", "verifier")
        # 1 : /source_publique : le chef lit LUI-MÊME la page et y retrouve le passage ; ce qui n'a pas pu être lu est « a_retenter » (jamais un refus)
        passage = "La notice officielle dit que le port du relais est 29500 partout."
        emp = lambda t: {"empreinte": C.empreinte_passage(t), "longueur": len(C.passage_normal(t))}  # noqa: E731
        pg = lambda u, t=passage: {"url": u, **emp(t)}  # noqa: E731
        appels = []

        def lire(url, apres):
            appels.append(url)
            if "prive" in url:
                raise urllib.error.HTTPError(url, 403, "Interdit", {}, None)
            if "reseau" in url:
                raise OSError("adresse privée refusée")
            if "pdf" in url:
                raise ValueError("PDF non relu par le chef")
            if "connexion" in url:
                raise ValueError("ecran de connexion")
            if "lent" in url or "dns" in url:
                raise OSError("page trop lente")
            return apres("Accueil. " + passage + " Fin de page.")
        video = lambda u, delai=None: "public" if "pub" in u else None if "occupe" in u else "private"  # noqa: E731
        base = "https://minecraft.wiki/w/a/"
        pages = [pg(base + "ok"), pg(base + "prive"), pg(base + "reseau"), pg(base + "pdf"), pg(base + "connexion"), pg(base + "lent"), pg(base + "dns"),
                 pg(base + "autre", "Une phrase que la page ne contient pas du tout, vraiment."), {"url": base + "sans"}, {"url": base + "court", "empreinte": "0" * 64, "longueur": 5},
                 {"url": "https://www.youtube.com/watch?v=pubpubpub01"}, {"url": "https://youtu.be/prive000000"}, {"url": "https://www.youtube.com/watch?v=occupe00000"}, "pas une adresse", 12]
        publiques, retenter = c.source_publique(pages, lire, video, 1000.0)
        assert publiques == [base + "ok", "https://www.youtube.com/watch?v=pubpubpub01"] and retenter == [base + "lent", base + "dns", "https://www.youtube.com/watch?v=occupe00000"]
        # tout le reste (403, réseau privé, PDF, écran de connexion, passage absent, sans empreinte, vidéo non publique, mal formé) est un refus sûr : dans AUCUNE liste
        n = len(appels)
        assert c.source_publique(pages, lire, video, 1100.0) == (publiques, retenter)
        assert appels[n:] == [base + "ok", base + "lent", base + "dns"]  # un accord n'est jamais gardé (relue) ; un refus sûr l'est un instant ; une panne jamais
        c.source_publique([pg(base + "prive")], lire, video, 1100.0 + SOURCE_NON_S + 1)
        assert appels[-1] == base + "prive"  # le refus mémorisé a une fin
        # la page change : l'accord d'avant ne vaut plus
        assert c.source_publique([pg(base + "ok")], lambda u, apres: apres("Accueil privé : rien de public ici."), video, 2000.0) == ([], [])
        # budget de l'appel dépassé : toutes les adresses non lues sont « a_retenter », aucune n'est perdue
        globals()["SOURCE_BUDGET_S"] = 0.05

        def lente(u, apres):
            time.sleep(0.1)
            return apres("Accueil. " + passage)
        vingt = [pg(f"https://minecraft.wiki/w/b/{i}") for i in range(SOURCES_PAR_APPEL)]
        publiques, retenter = c.source_publique(vingt, lente, video, 3000.0)
        assert publiques == ["https://minecraft.wiki/w/b/0"] and retenter == [f"https://minecraft.wiki/w/b/{i}" for i in range(1, SOURCES_PAR_APPEL)]
        globals()["SOURCE_BUDGET_S"] = reglages["SOURCE_BUDGET_S"]
        # places de lecture à part : celles de /source_publique pleines n'entament ni celles des membres ni celles de la confiance, et l'appel rend « a_retenter »
        pris = [_LECTEURS["source"].acquire(blocking=False) for _ in range(LECTEURS_SOURCE)]
        try:
            assert c.source_publique([pg("https://minecraft.wiki/w/c/ok")], None, video, 4000.0) == ([], ["https://minecraft.wiki/w/c/ok"])
            assert _LECTEURS[True].acquire(blocking=False) and _LECTEURS[False].acquire(blocking=False)
            _LECTEURS[True].release()
            _LECTEURS[False].release()
        finally:
            [_LECTEURS["source"].release() for x in pris if x]
        # yt-dlp : au plus YTDLP_MAX en même temps ; trop occupé = « on ne sait pas » (None), jamais un refus
        with mock.patch.dict(os.environ, {"ARGOVEIL_YTDLP": str(Path(__file__))}):
            pris = [_YTDLP[True].acquire(blocking=False) for _ in range(YTDLP_MAX - 1)]
            try:
                assert disponibilite_video("https://www.youtube.com/watch?v=xxxxxxxxxxx", delai=0.05) is None
            finally:
                [_YTDLP[True].release() for x in pris if x]
        # écran de connexion détecté par le chef (formulaire avec mot de passe, redirection vers /login) : page non publique ; page normale lue
        class Rep:
            def __init__(self, corps, final):
                self.corps, self.final, self.fait, self.headers = corps, final, False, mock.Mock(get_content_charset=lambda: "utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read1(self, n):
                if self.fait:
                    return b""
                self.fait = True
                return self.corps

            def geturl(self):
                return self.final
        texte_html = "<html><body><p>" + "Le port du relais est 29500 partout, dit la notice officielle du serveur. " * 3 + "</p>%s</body></html>"

        def lue(corps, final, url="https://minecraft.wiki/w/page"):
            with mock.patch.object(urllib.request.OpenerDirector, "open", lambda self, req, timeout=None: Rep(corps.encode(), final)):
                return _lire(url, _Lecture(5))
        assert "port du relais" in lue(texte_html % "", "https://minecraft.wiki/w/page")
        assert "port du relais" in lue(texte_html % "", "https://minecraft.wiki/w/page_renommee")  # page déplacée, même site à l'arrivée
        for final in ("https://docs.papermc.io/paper", "https://pirate.example/w/page"):
            try:
                lue(texte_html % "", final)
                raise SystemExit("page finale d'un autre site acceptée")
            except urllib.error.HTTPError as e:
                assert "autre site" in str(e)
        for ailleurs, definitif in (("https://docs.claude.com/x", False), ("https://minecraft.wiki/w/page", True)):  # un 403 en chemin n'est pas un refus de la page
            def refus(self, req, timeout=None, ailleurs=ailleurs):
                raise urllib.error.HTTPError(ailleurs, 403, "Interdit", {}, None)
            with mock.patch.object(urllib.request.OpenerDirector, "open", refus):
                try:
                    _lire("https://minecraft.wiki/w/page", _Lecture(5))
                    raise SystemExit("403 accepté")
                except OSError as e:
                    assert echec_definitif(e) is definitif
        detour = _Redir().redirect_request(urllib.request.Request("https://code.claude.com/docs/en/sdk/python"), None, 301, "", {}, "https://docs.claude.com/en/docs/agent-sdk/python")
        assert _Redir().redirect_request(detour, None, 301, "", {}, "https://code.claude.com/docs/en/agent-sdk/python") is not None  # aller-retour entre sites connus : suivi, puis jugé à l'arrivée
        for mauvais, final in ((texte_html % '<form><input type="password" name="p"></form>', "https://minecraft.wiki/w/page"), (texte_html % "", "https://minecraft.wiki/w/login?next=%2Fpage"),
                               (texte_html % "", "https://minecraft.wiki/w/sso/start"), (texte_html % "<input name=p TYPE=Password>", "https://minecraft.wiki/w/page")):
            try:
                lue(mauvais, final)
                raise AssertionError("écran de connexion accepté")
            except ValueError as e:
                assert "connexion" in str(e) and echec_definitif(e)
        # la route : « pages » seulement ; 20 au plus ; membre et tout ; un appel à la fois par clé
        s = serveur(c, "127.0.0.1", 0)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        cle_m, cle_v = c.inscrire("203.0.113.5"), "x"
        cle_v = c.inviter("verif2")
        c.role("verif2", "verifier")

        def appel(cle, corps):
            h = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=20)
            h.request("POST", "/source_publique", json.dumps(corps).encode(), {"Authorization": "Bearer " + cle})
            r = h.getresponse()
            res = (r.status, json.loads(r.read() or b"{}"))
            h.close()
            return res
        try:
            globals()["lire_page_source_confiance"] = globals()["lire_page_source"] = lambda u, apres=None, duree=None: apres("Accueil. " + passage) if "ok" in u else (_ for _ in ()).throw(urllib.error.HTTPError(u, 404, "x", {}, None))
            globals()["disponibilite_video"] = lambda u, delai=None, confiance=False: "public"
            assert appel(cle_m, {"pages": [pg("https://minecraft.wiki/w/e/ok"), pg("https://minecraft.wiki/w/e/non")]}) == (200, {"publiques": ["https://minecraft.wiki/w/e/ok"], "a_retenter": []})
            assert appel(cle_m, {"urls": ["https://minecraft.wiki/w/e/ok"]})[0] == 400  # l'ancien format n'est plus accepté
            assert appel(cle_v, {"pages": []})[0] == 200 and appel(cle_m, {"pages": [pg("https://minecraft.wiki/w/e/ok")] * 21})[0] == 400 and appel(cle_m, {"pages": "x"})[0] == 400
            entre, sortie = threading.Event(), threading.Event()

            def attend(u, apres=None, duree=None):
                entre.set()
                sortie.wait(5)
                return apres("Accueil. " + passage)
            globals()["lire_page_source"] = attend
            res = []
            fil = threading.Thread(target=lambda: res.append(appel(cle_m, {"pages": [pg("https://minecraft.wiki/w/f/ok")]})))
            fil.start()
            assert entre.wait(5)
            assert appel(cle_m, {"pages": [pg("https://minecraft.wiki/w/f/ok")]})[0] == 429  # un seul appel à la fois pour cette clé
            sortie.set()
            fil.join(10)
            assert res == [(200, {"publiques": ["https://minecraft.wiki/w/f/ok"], "a_retenter": []})]
        finally:
            s.shutdown()
            s.server_close()
            globals().update(reglages)
        assert not any(b"e.example" in x.read_bytes() for x in Path(d.name).glob("chef.sqlite*"))  # rien n'est gardé dans la base
        # 2 : une proposition de clé de confiance passe elle aussi par la relecture : ni donnée, ni sur le site avant
        pr = {"preuves": [{"url": "https://minecraft.wiki/w/p1", "citation": ph(1)}]}
        r = []
        assert c.proposer("ana", [fait(1, **pr), fait(2)], r) == 1 and r == ["ajoute", "refuse"]  # aucun fait diffusé sans source : ni adresse, ni preuve = refusé, même d'une invitation
        a_relire = lambda: c.db.execute("SELECT COUNT(*) FROM taches WHERE etat='a_relire_source'").fetchone()[0]  # noqa: E731
        assert a_relire() == 1 and "29001" not in json.dumps(c.pour_site()) and c.donner("verif", hasard=lambda: 1) is None
        # sa preuve est un écran de connexion servi depuis Internet : refusée et vidée, jamais donnée ni publiée
        def connexion(u):
            raise ValueError("ecran de connexion")
        assert c.relire_source(connexion, file="confiance") and a_relire() == 0
        t1 = c.db.execute("SELECT etat, fait, reponse FROM taches WHERE fait='{}'").fetchone()
        assert t1["etat"] == "refuse" and t1["reponse"] is None and "29001" not in json.dumps(c.pour_site())
        # la migration remet aussi en relecture les propositions de clés de confiance non publiées et les lignes « equipe » (une seule fois)
        m1 = c.qui(c.inscrire("198.51.100.7"))
        for i in (10, 11, 12, 13):
            c.importer([fait(i)])
        ids = [x[0] for x in c.db.execute("SELECT id FROM taches ORDER BY id DESC LIMIT 4")][::-1]
        for t, auteur, etat in ((ids[0], "ana", "a_faire"), (ids[1], "ana", "equipe"), (ids[2], "ana", "a_faire"), (ids[3], m1, "equipe")):
            c.db.execute("UPDATE taches SET etat=?, source=? WHERE id=?", (etat, json.dumps({"url": "https://minecraft.wiki/w/s%d" % t}), t))
            c.db.execute("INSERT INTO proposes VALUES(?,?, '2026-12-18')", (t, auteur))
        for t, i in ((ids[0], 10), (ids[1], 11), (ids[3], 13)):  # ana (ids 0 et 1) et le membre (id 3) ont une preuve ; id 2 : aucune
            c.db.execute("INSERT INTO avis VALUES(?, ?, 'pour', ?, '', 1)", (t, "ana" if t != ids[3] else m1, json.dumps([[f"https://minecraft.wiki/w/q{i}", "officielle", f"Citation : « {ph(i)} »"]])))
        c.db.execute("DELETE FROM meta WHERE cle IN ('relecture_toutes')")
        c.db.close()
        c = Chef(d.name)
        e = lambda t: c.db.execute("SELECT etat, volontaire FROM taches WHERE id=?", (t,)).fetchone()  # noqa: E731
        assert tuple(e(ids[0])) == ("a_relire_source", "ana") and tuple(e(ids[1])) == ("a_relire_source", "ana") and tuple(e(ids[3])) == ("a_relire_source", m1)
        assert e(ids[2])["etat"] == "refuse"  # clé de confiance, page web sans citation : la source est contrôlée comme celle d un membre
        c.db.execute("UPDATE taches SET etat='equipe' WHERE id=?", (ids[1],))
        c.db.close()
        c = Chef(d.name)
        assert e(ids[1])["etat"] == "equipe"  # une seule fois
        # 3 : file saturée (au-dessus de 5 000) : une proposition de membre non publiée expire après 7 jours au lieu de 60 ; hors saturation, elle reste
        c.db.execute("UPDATE taches SET etat='refuse'")
        globals()["PROPOSITIONS_RESERVE"] = 0
        globals()["PROPOSITIONS_EN_ATTENTE_MAX"] = 3
        globals()["PREUVES_ATTENTE_MEMBRE"] = globals()["PREUVES_ATTENTE_GROUPE"] = 10_000
        m2 = c.qui(c.inscrire("192.0.2.50"))
        r = []
        assert c.proposer(m2, [fait(20 + i, **_YT) for i in range(3)], r) == 3
        vieux = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 8 * 86400))
        c.db.execute("UPDATE proposes SET jour=? WHERE tache IN (SELECT id FROM taches WHERE fait LIKE '%2902%' AND fait NOT LIKE '%29022.%')", (vieux,))
        globals()["PROPOSITIONS_EN_ATTENTE_MAX"] = 4
        assert c.expirer() == 0  # pas de saturation : 8 jours ne suffisent pas
        globals()["PROPOSITIONS_EN_ATTENTE_MAX"] = 3  # la file est pleine (3 sur 3) : le seuil où /proposer bloque est aussi celui des 7 jours
        assert c.expirer() == 2 and c.db.execute("SELECT COUNT(*) FROM taches WHERE etat='expire'").fetchone()[0] == 2  # saturation : les deux de 8 jours expirent
        globals().update(reglages)
        # 4 : le filtre de données privées : champs bornés AVANT le verrou, expressions sans retour arrière quadratique
        for piege in ("a" * 100_000, "a." * 50_000, "a@" + "b" * 100_000, "1" * 100_000, "a:" + "/" * 100_000, "-" * 100_000, "a@a" * 30_000, ("a." * 1000 + "@") * 50, "10." * 30_000):
            debut = time.time()
            PRIVE.search(piege)
            assert time.time() - debut < 1, piege[:20]
        assert PRIVE.search("écris à jean.dupont" + "@" + "exemple.fr") and PRIVE.search("ip 192." + "168.1.20") and not PRIVE.search("Le port est 25565.")  # morceaux coupés : faux exemples
        enorme = "a." * 50_000
        debut = time.time()
        r = []
        c.proposer("ana", [fait(30, texte=enorme), fait(31, sujet=enorme), fait(32, preuves=[{"url": "https://minecraft.wiki/w/x", "citation": enorme}]), fait(33, source={"url": "https://minecraft.wiki/w/x/" + enorme}),
                           fait(34, **{"autre": enorme}), fait(35, theme=enorme), 5, "x" * 100_000] * 10, r)
        assert time.time() - debut < 1 and r.count("refuse") >= 60 and r.count("ajoute") <= 20, (time.time() - debut, r)
        # 5 : preuve et relecture : adresses comparées exactement (schéma, www, « / » final distincts)
        assert len(pages_a_relire({"url": "http://x.org/a/"}, {"preuves": [{"url": "https://x.org/a", "citation": "Une phrase assez longue pour compter."}]})) == 2
        assert len(pages_a_relire({"url": "https://x.org/a#ancre"}, {"preuves": [{"url": "https://X.org/a", "citation": "Une phrase assez longue pour compter."}]})) == 1
        assert pages_a_relire({"url": "https://x.org/a"}, None) == [("https://x.org/a", None)]  # toute clé : la source est contrôlée par le chef
    finally:
        globals().update(reglages)
        c.db.close()
        d.cleanup()


def test_audit10():
    """Dixième audit de la 0.9.0 : /source_publique au travail plafonné (calcul dans la place de lecture, yt-dlp dans le budget, plafond du jour, appels plafonnés, bloc Caddy à part),
    cache des refus avec la longueur, toute source contrôlée, groupes d'inscription, adresses par composants, fraude seulement avec 3 sites."""
    import tempfile
    from unittest import mock
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    reglages = {k: globals()[k] for k in ("SOURCES_PAR_JOUR", "INSCRIPTIONS_PAR_GROUPE", "lire_page_source", "lire_page_source_confiance", "disponibilite_video", "_lire", "SOURCE_BUDGET_S")}
    ph = lambda n: f"Le port du relais est {31000 + n} partout."  # noqa: E731
    fait = lambda n, **k: {"texte": f"Le port du relais est {31000 + n}.", "type": "chiffre", **k}  # noqa: E731
    passage = "La notice officielle dit que le port du relais est 31500 partout."
    emp = lambda t, **k: {"empreinte": C.empreinte_passage(t), "longueur": len(C.passage_normal(t)), **k}  # noqa: E731
    try:
        cle_ana = c.inviter("ana")
        # 1 : le calcul de l'empreinte se fait DANS la place de lecture (elle reste prise pendant le calcul)
        vues = []

        def dans_la_place(texte):
            libres = [_LECTEURS["source"].acquire(blocking=False) for _ in range(LECTEURS_SOURCE)]
            [_LECTEURS["source"].release() for x in libres if x]
            vues.append(sum(bool(x) for x in libres))
            return "ok"
        globals()["_lire"] = lambda url, lecture: "Accueil. " + passage
        assert lire_page("https://minecraft.wiki/w/x/a", membre="source", apres=dans_la_place) == "ok" and vues == [LECTEURS_SOURCE - 1]
        globals()["_lire"] = reglages["_lire"]
        # yt-dlp compte dans le budget de l'appel : le temps restant lui est passé ; tué au délai
        recus = []
        c.source_publique([{"url": "https://www.youtube.com/watch?v=pubpubpub01"}], None, lambda u, delai=None: recus.append(delai) or "public", 5000.0)
        assert 0 < recus[0] <= SOURCE_BUDGET_S
        with mock.patch.dict(os.environ, {"ARGOVEIL_YTDLP": str(Path(__file__))}), mock.patch.object(subprocess, "run") as run:
            run.return_value = mock.Mock(returncode=0, stdout="public\n")
            assert disponibilite_video("https://www.youtube.com/watch?v=xxxxxxxxxxx", 3) == "public" and run.call_args.kwargs["timeout"] <= 3
            assert disponibilite_video("https://www.youtube.com/watch?v=xxxxxxxxxxx", 0) is None  # plus de temps : « on ne sait pas »
        # cache des refus : la longueur fait partie de la clé (un refus à mauvaise longueur ne masque pas la bonne)
        u = "https://minecraft.wiki/w/g/page"
        page = lambda url, apres: apres("Accueil. " + passage + " Fin.")  # noqa: E731
        mauvaise = emp(passage, longueur=len(C.passage_normal(passage)) + 1)
        assert c.source_publique([{"url": u, **mauvaise}], page, None, 6000.0) == ([], [])
        assert c.source_publique([{"url": u, **emp(passage)}], page, None, 6001.0) == ([u], [])
        # plafond de pages par jour pour une clé membre
        globals()["SOURCES_PAR_JOUR"] = 5
        assert c.source_jour("m-x", 5, 1000.0) and not c.source_jour("m-x", 1, 1000.0) and c.source_jour("m-x", 5, 1000.0 + 86400)
        # la route : appels plafonnés pour tout le serveur (refus tout de suite), voie à part pour les invitations, plafond du jour en 429
        s = serveur(c, "127.0.0.1", 0)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        cle_m = c.inscrire("203.0.113.9")
        globals()["lire_page_source_confiance"] = globals()["lire_page_source"] = lambda url, apres=None, duree=None: apres("Accueil. " + passage)

        def appel(cle, corps):
            h = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=20)
            h.request("POST", "/source_publique", json.dumps(corps).encode(), {"Authorization": "Bearer " + cle})
            r = h.getresponse()
            res = (r.status, json.loads(r.read() or b"{}"))
            h.close()
            return res
        un = {"pages": [{"url": "https://minecraft.wiki/w/h/ok", **emp(passage)}]}
        try:
            globals()["SOURCES_PAR_JOUR"] = 2
            assert appel(cle_m, un)[0] == 200 and appel(cle_m, un)[0] == 200 and appel(cle_m, un)[0] == 429  # le 3e envoi dépasse le plafond du jour
            globals()["SOURCES_PAR_JOUR"] = 300
            pris = [_SOURCES_APPELS[True].acquire(blocking=False) for _ in range(SOURCES_APPELS[True])]
            try:
                debut = time.time()
                assert appel(cle_m, un)[0] == 429 and time.time() - debut < 1  # route pleine : refus immédiat, sans attente
                assert appel(cle_ana, un) == (200, {"publiques": ["https://minecraft.wiki/w/h/ok"], "a_retenter": []})  # la voie des invitations est à part
            finally:
                [_SOURCES_APPELS[True].release() for x in pris if x]
        finally:
            s.shutdown()
            s.server_close()
            globals().update(reglages)
        # Caddy : un bloc séparé, avec ses propres limites, avant le bloc général du chef
        caddy = (Path(__file__).parent / "vps" / "installer_vps.sh").read_text(encoding="utf-8")
        assert 0 < caddy.index("handle /chef/source_publique {") < caddy.index("handle /chef/* {") and "handle_path /chef/source_publique" not in caddy and caddy.count("uri strip_prefix /chef") == 2 and "max_conns_per_host 8" in caddy
        # 3 : une proposition de clé de confiance avec une vidéo ET une preuve de page est contrôlée par le chef avant tout ; sans preuve de page, jamais (même avec une vidéo)
        r = []
        assert c.proposer("ana", [fait(40, source={"url": "https://youtu.be/privee00000"}), fait(41, source={"url": "https://youtu.be/pubpubpub01"}), fait(42, source={"url": "https://minecraft.wiki/w/x"}),
                                  fait(44, source={"url": "https://youtu.be/pubpubpub01"}, preuves=[])], r) == 2
        assert r == ["ajoute", "ajoute", "refuse", "refuse"]  # une page web ou une vidéo sans preuve de page : refusée, pour toutes les clés
        assert not any("3104" in json.dumps(x) for x in c.pour_site()) and c.donner("ana") is None
        while c.relire_source(_page_essai(c), video=lambda u: "public" if "pub" in u else "private", file="confiance"):
            pass
        assert [x["texte"] for x in c.pour_site()] == ["Le port du relais est 31041."]
        # migration : une invitation avec vidéo et preuve de page repasse par le contrôle ; avec une vidéo seule, elle est refusée
        c.importer([fait(43), fait(45)])
        t, t2 = [x[0] for x in c.db.execute("SELECT id FROM taches ORDER BY id DESC LIMIT 2")][::-1]
        c.db.execute("UPDATE taches SET source=? WHERE id IN (?, ?)", (json.dumps({"url": "https://youtu.be/pubpubpub02"}), t, t2))
        c.db.execute("INSERT INTO proposes VALUES(?, 'ana', '2026-12-18')", (t,))
        c.db.execute("INSERT INTO proposes VALUES(?, 'ana', '2026-12-18')", (t2,))
        c.db.execute("INSERT INTO avis VALUES(?, 'ana', 'pour', ?, '', 1)", (t, json.dumps([["https://minecraft.wiki/w/z4", "officielle", f"Citation : « {ph(43)} »"]])))
        c.db.execute("DELETE FROM meta WHERE cle='relecture_toutes'")
        c.db.close()
        c = Chef(d.name)
        assert c.db.execute("SELECT etat FROM taches WHERE id=?", (t,)).fetchone()[0] == "a_relire_source" and c.db.execute("SELECT etat FROM taches WHERE id=?", (t2,)).fetchone()[0] == "refuse"
        # 4 : les inscriptions d'un même groupe réseau (/48 en IPv6) sont plafonnées aussi : plusieurs /64 d'un même réseau ne vident pas le quota de tous
        globals()["INSCRIPTIONS_PAR_GROUPE"] = 3
        res = [c.inscrire(cle_adresse(f"2001:db8:5:{i}::1")) for i in range(1, 6)]
        assert [x is not None for x in res] == [True] * 3 + [False] * 2 and c.inscrire(cle_adresse("2001:db8:6:1::1")) is not None
        globals()["INSCRIPTIONS_PAR_GROUPE"] = reglages["INSCRIPTIONS_PAR_GROUPE"]
        # 5 : adresses comparées par composants : nom du site sans casse, chemin et requête avec leur casse
        assert adresse_exacte("HTTPS://X.org/A?Q=1#f") == adresse_exacte("https://x.org/A?Q=1") and adresse_exacte("https://x.org?Page=A") != adresse_exacte("https://x.org?page=a")
        assert adresse_exacte("https://x.org/A") != adresse_exacte("https://x.org/a") and adresse_exacte("https://x.org") != adresse_exacte("https://x.org/")
        # 7 : « citation absente » : fraude seulement si la page existe et que la même clé a 3 citations absentes sur 3 sites différents
        actif = lambda nom: c.db.execute("SELECT actif FROM volontaires WHERE nom=?", (nom,)).fetchone()[0]  # noqa: E731
        m_meme, m_trois = c.qui(c.inscrire("198.18.7.1")), c.qui(c.inscrire("198.19.7.1"))
        for nom, sites in ((m_meme, ["https://minecraft.wiki/w/%d"] * 3), (m_trois, ["https://minecraft.wiki/w/%d", "https://docs.papermc.io/%d", "https://geysermc.org/%d"])):
            for i, modele in enumerate(sites):
                url = modele % i
                n = 50 + i + (10 if nom == m_trois else 0)
                c.proposer(nom, [fait(n, preuves=[{"url": url, "citation": ph(n)}], source={"url": url})])
                assert c.relire_source(lambda u: "Une page où la phrase annoncée n'est pas.", video=lambda u: "public", file="membres")
                if i < 2:
                    assert actif(nom) == 1
        assert actif(m_meme) == 1 and actif(m_trois) == 0  # trois fois le même site : refus simples ; trois sites différents : fraude
        assert c.db.execute("SELECT COUNT(*) FROM taches WHERE etat='refuse' AND fait='{}'").fetchone()[0] >= 6
    finally:
        globals().update(reglages)
        c.db.close()
        d.cleanup()


def test_audit13():
    """Treizième audit de la 0.9.0 : fiche publiée pour tous (Modrinth, Hangar), une vidéo n'est jamais une preuve, migration « citation seule », un refus du chef ne bloque
    plus pour toujours, citation comparée au passage exact."""
    import tempfile
    from unittest import mock
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    ph = lambda n: f"Le port du relais est {32000 + n} partout."  # noqa: E731
    mr = "https://modrinth.com/mod/essai"
    fait = lambda n, **k: {"texte": ph(n), "type": "chiffre", "source": {"url": mr}, "preuves": [{"url": mr, "citation": ph(n)}], **k}  # noqa: E731
    etat = lambda t: c.db.execute("SELECT etat, resultat FROM taches WHERE id=?", (t,)).fetchone()  # noqa: E731
    try:
        m1 = c.qui(c.inscrire("203.0.113.5"))
        c.inviter("ana")
        # 1 : une fiche non publiée (lien non répertorié) n'est ni annoncée publique ni lue pour une proposition ; inconnu = on réessaie plus tard
        statut = [""]
        vus = []
        lire = lambda u: vus.append(u) or ph(1) + " " + ph(2) + " " + ph(3)  # noqa: E731
        with mock.patch.object(C, "publication_confirmee", lambda u, delai=15: statut[0]):
            assert C.domaine_public_connu(mr)  # le domaine seul ne suffit plus
            c.proposer(m1, [fait(1), fait(2)], [])
            assert c.relire_source(lire, 1000.0, video=lambda u: "public") and not vus and {x[0] for x in c.db.execute("SELECT etat FROM taches")} == {"a_relire_source"}  # inconnu : rien lu, rien vidé
            statut[0] = "refus"
            assert c.relire_source(lire, 5000.0, video=lambda u: "public") and not vus and (e := etat(1))[0] == "refuse" and json.loads(e[1]) == {"motif": "page non publiee"}
            statut[0] = "public"
            assert c.relire_source(lire, 9000.0, video=lambda u: "public") and etat(2)[0] == "recu" and vus == [mr]
            pg = {"url": mr, "empreinte": C.empreinte_passage(ph(3)), "longueur": len(C.passage_normal(ph(3)))}
            ok = lambda u, apres: apres(ph(3))  # noqa: E731
            assert c.source_publique([pg], ok, None, 100.0) == ([mr], [])
            statut[0] = ""
            assert c.source_publique([pg], ok, None, 100.0) == ([], [mr])  # inconnu : à retenter
            statut[0] = "refus"
            assert c.source_publique([pg], ok, None, 100.0) == ([], [])  # non publiée : refus sûr
        # 2 : une vidéo n'est jamais une preuve : sans preuve de page, refusé ; avec les deux, seule la page reste ; une vidéo ancienne dans la base est refusée sans sauter la citation
        yt = "https://www.youtube.com/watch?v=pubpubpub01"
        r = []
        c.proposer(m1, [{**fait(4), "preuves": [{"url": yt, "citation": ph(4)}]}, {**fait(5), "preuves": [{"url": yt, "citation": ph(5)}, {"url": "https://minecraft.wiki/w/p", "citation": ph(5)}]}], r)
        assert r == ["refuse", "ajoute"]
        assert json.loads(c.db.execute("SELECT reponse FROM taches WHERE fait LIKE '%32005%'").fetchone()[0])["preuves"] == [{"url": "https://minecraft.wiki/w/p", "citation": ph(5)}]
        assert "32005" not in json.dumps(c.pour_site())  # jamais sur le site avant la relecture du chef
        c.db.execute("UPDATE taches SET etat='refuse'")
        c.db.execute("INSERT INTO taches(cle, fait, source, etat, volontaire, reponse) VALUES('v', ?, '{\"url\": \"https://minecraft.wiki/w/p\"}', 'a_relire_source', ?, ?)",
                     (json.dumps({"texte": ph(6), "type": "chiffre"}), m1, json.dumps({"preuves": [{"url": yt, "citation": ph(6)}], "conflit": False, "code": "confirme"})))
        t = c.db.execute("SELECT MAX(id) FROM taches").fetchone()[0]
        assert c.relire_source(lambda u: "", 20000.0, video=lambda u: "public") and json.loads(etat(t)[1]) == {"motif": "citation absente"}
        # 5 : le passage exact, ponctuation gardée (seuls espaces et casse sont normalisés)
        assert citation_exacte("Utiliser  --Port=25565 ici.", "Voir : utiliser --port=25565\nici. Fin") and not citation_exacte("Utiliser --port 25565 ici.", "Voir : utiliser --port=25565 ici. Fin")
        assert texte_dans_citation("a.b est ok.", "Note : A.B est ok. Suite") and not texte_dans_citation("a b est ok", "Note : a.b est ok. Suite") and not texte_dans_citation("port", "support")
        c.db.execute("UPDATE taches SET etat='refuse'")
        c.proposer(m1, [fait(7, texte="Le port du relais, est 32007 partout.")], r := [])
        assert r == ["refuse"]  # le texte n'est pas un morceau exact de la citation
        # 4 : un refus du chef (fait vidé) ne bloque pas pour toujours ; une proposition identique encore en attente reste un doublon
        c.proposer(m1, [fait(8)], r := [])
        t8 = c.db.execute("SELECT id FROM taches WHERE fait LIKE '%32008%'").fetchone()[0]
        statut = ["public"]
        with mock.patch.object(C, "publication_confirmee", lambda u, delai=15: "public"):
            assert r == ["ajoute"] and c.relire_source(lambda u: "Une autre page.", 30000.0, video=lambda u: "public") and etat(t8)[0] == "refuse" and c.db.execute("SELECT fait FROM taches WHERE id=?", (t8,)).fetchone()[0] == "{}"
            c.proposer("ana", [fait(8)], r := [])
            assert r == ["ajoute"] and etat(t8)[0] == "a_relire_source" and c.db.execute("SELECT auteur FROM proposes WHERE tache=?", (t8,)).fetchone()[0] == "ana"  # même fait, preuve relue ensuite
            c.proposer(m1, [fait(8)], r := [])
            assert r == ["doublon"]
            assert c.relire_source(lambda u: ph(8), 40000.0, video=lambda u: "public") and etat(t8)[0] == "recu"
        # 3 : migration « citation seule » : l'ancien texte avec son contexte local est refait depuis la preuve
        c.db.execute("UPDATE taches SET etat='refuse'")
        c.db.execute("INSERT INTO taches(cle, fait, source, etat) VALUES('vieux', ?, ?, 'a_faire')",
                     (json.dumps({"theme": "minecraft-serveur", "sujet": "Mon projet privé", "texte": "Mon projet privé : le port est 32009.", "type": "chiffre", "categorie": "jeux-video"}), json.dumps({"url": "https://minecraft.wiki/w/p"})))
        t9 = c.db.execute("SELECT MAX(id) FROM taches").fetchone()[0]
        c.db.execute("INSERT INTO proposes VALUES(?, ?, '2026-12-18')", (t9, m1))
        c.db.execute("INSERT INTO avis VALUES(?, ?, 'pour', ?, '', 1)", (t9, m1, json.dumps([["https://minecraft.wiki/w/p", "officielle", f"Citation : « {ph(9)} »"]])))
        c.db.execute("DELETE FROM meta WHERE cle='relecture_citation'")
        c.db.close()
        c = Chef(d.name)
        fait9 = json.loads(c.db.execute("SELECT fait FROM taches WHERE id=?", (t9,)).fetchone()[0])
        assert fait9 == {"theme": "divers", "sujet": "", "texte": ph(9), "type": "chiffre"} and etat(t9)[0] == "a_relire_source"
    finally:
        c.db.close()
        d.cleanup()


def test_audit14():
    """Quatorzième audit de la 0.9.0 : /reponse aux mêmes règles que /proposer (site connu, fiche publiée, pas de vidéo, citation exacte, aucun lien de réponse sur le site),
    redirections recontrôlées, votes du site migrés une seule fois, source nettoyée et publications héritées recontrôlées à la migration, fait expiré reproposable."""
    import tempfile
    from unittest import mock
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    ph = lambda n: f"Le port du relais est {33000 + n} partout."  # noqa: E731
    wiki = "https://minecraft.wiki/w/a"
    try:
        c.inviter("ana")
        m1 = c.qui(c.inscrire("203.0.113.5"))
        # 1 : /reponse : une preuve sur un site inconnu, une vidéo, une fiche non publiée ne sont ni lues ni montrées ; une citation qui n'est pas le passage exact est fausse
        fait = {"texte": "Le port du relais est 33001.", "type": "chiffre"}
        mr = "https://modrinth.com/mod/essai"
        lu = []
        rep = lambda *ps: {"preuves": [{"url": u, "citation": ph(1)} for u in ps], "conflit": False, "code": "confirme"}  # noqa: E731
        with mock.patch.object(C, "publication_confirmee", lambda u, delai=15: "public"):
            v, det = controler(fait, rep("https://exemple.org/a", "https://www.youtube.com/watch?v=pubpubpub01"), lambda u: lu.append(u) or ph(1))
        assert v == "ok" and det["confs"] == [] and not lu  # site inconnu et vidéo : jamais lus, jamais montrés
        with mock.patch.object(C, "publication_confirmee", lambda u, delai=15: "refus"):
            v, det = controler(fait, rep(mr), lambda u: lu.append(u) or ph(1))
        assert v == "ok" and det["confs"] == [] and det["sens"] == "sans" and not lu  # rien lu, rien montré
        v, det = controler(fait, rep(wiki), lambda u: "Le port du relais est 33001, partout.")
        assert v == "faux"  # la ponctuation compte
        v, det = controler(fait, rep(wiki), lambda u: "LE PORT  du relais\nest 33001 partout.")
        assert v == "ok" and [x[0] for x in det["confs"]] == [wiki]  # espaces et casse libres
        c.importer([fait])
        c.db.execute("INSERT INTO avis VALUES(1, 'ana', 'pour', ?, '', 1)", (json.dumps([[wiki, "officielle", f"Citation : « {ph(1)} »"]]),))
        assert [x for x in c.pour_site() if x.get("statut") == "en_attente"][0]["preuve"] == ""  # le lien d'une réponse (pas de l'auteur) ne se voit pas avant validation
        # 2 : une redirection, même sur le même site, repasse les contrôles (site connu, fiche publiée)
        redir = _Redir()
        req = urllib.request.Request("https://github.com/dep/a")
        for nouvelle, statut in (("https://github.com/settings/x", "public"), ("https://modrinth.com/mod/b", "refus")):
            req = urllib.request.Request(nouvelle.split("/")[0] + "//" + nouvelle.split("/")[2] + "/mod/a" if "modrinth" in nouvelle else "https://github.com/dep/a")
            with mock.patch.object(C, "publication_confirmee", lambda u, delai=15, statut=statut: statut):
                try:
                    redir.redirect_request(req, None, 302, "Found", {}, nouvelle)
                    raise AssertionError("redirection acceptée")
                except urllib.error.HTTPError:
                    pass
        with mock.patch.object(C, "publication_confirmee", lambda u, delai=15: "public"):
            assert redir.redirect_request(urllib.request.Request("https://github.com/dep/a"), None, 302, "Found", {}, "https://github.com/dep/b") is not None  # même site, page connue et publiée
        # 3 : les anciens votes du site ne sont repris qu'une fois, jamais d'un membre
        c.db.execute("INSERT INTO avis VALUES(1, ?, 'contre', '[]', ?, 1)", (m1, NOTE_VOTE_SITE))
        c.db.execute("DELETE FROM meta WHERE cle='votes_site_migres'")
        c.db.close()
        c = Chef(d.name)
        assert c.db.execute("SELECT 1 FROM avis WHERE volontaire=?", (m1,)).fetchone() and not c.db.execute("SELECT 1 FROM votes_site").fetchone()  # un membre qui choisit cette note : rien
        c.db.execute("DELETE FROM avis WHERE volontaire IN (?, 'ana')", (m1,))
        c.db.execute("INSERT INTO avis VALUES(1, 'ana', 'contre', '[]', ?, 1)", (NOTE_VOTE_SITE,))
        c.db.close()
        c = Chef(d.name)
        assert c.db.execute("SELECT 1 FROM avis WHERE volontaire='ana' AND sens='contre'").fetchone() and not c.db.execute("SELECT 1 FROM votes_site").fetchone()  # marqueur posé : plus jamais déduit d'une note
        # 4 : migration : source nettoyée, publication héritée recontrôlée (échec = retirée, nouvelle génération)
        c.importer([{"texte": ph(2), "type": "chiffre"}, {"texte": "Mon projet privé : le port est 33003.", "type": "chiffre"}, {"texte": ph(4), "type": "chiffre"}])
        t2, t3, t4 = [x[0] for x in c.db.execute("SELECT id FROM taches ORDER BY id DESC LIMIT 3")][::-1]
        for t, citation in ((t2, ph(2)), (t3, "Le port est 33003 partout, dit la page.")):
            c.db.execute("UPDATE taches SET etat='valide', resultat=?, pub=? WHERE id=?", (json.dumps({"texte": json.loads(c.db.execute("SELECT fait FROM taches WHERE id=?", (t,)).fetchone()[0])["texte"]}), 900 + t, t))
            c.db.execute("INSERT INTO proposes VALUES(?, ?, '2026-12-18')", (t, m1))
            c.db.execute("INSERT INTO avis VALUES(?, ?, 'pour', ?, '', 1)", (t, m1, json.dumps([[wiki, "officielle", f"Citation : « {citation} »"]])))
        _avis_confiance(c, t2, "33002")
        c.db.execute("UPDATE taches SET source=?, etat='a_faire' WHERE id=?", (json.dumps({"url": wiki, "video": "v", "minutage": "00:10"}), t4))
        c.db.execute("INSERT INTO proposes VALUES(?, ?, '2026-12-18')", (t4, m1))
        c.db.execute("INSERT INTO avis VALUES(?, ?, 'pour', ?, '', 1)", (t4, m1, json.dumps([[wiki, "officielle", f"Citation : « {ph(4)} »"]])))
        g = c.generation()
        c.db.execute("DELETE FROM meta WHERE cle IN ('relecture_citation', 'relecture_publiees_v2')")
        c.db.close()
        c = Chef(d.name)
        assert etat13(c, t2) == "a_relire_source" and etat13(c, t3) == "refuse"  # le texte privé n'est pas un morceau de la citation : retiré ; l'autre attend la relecture réelle de sa page
        assert [x for x in c.validee() if ph(2) in json.dumps(x)] == []  # pas servi en attendant
        _rv(c, lambda u: ph(2) + " " + ph(4) + " " + _SUITE)
        assert etat13(c, t2) == "valide" and c.db.execute("SELECT pub FROM taches WHERE id=?", (t2,)).fetchone()[0] == 900 + t2
        assert c.db.execute("SELECT pub, fait FROM taches WHERE id=?", (t3,)).fetchone()[:] == (None, "{}") and c.generation() != g
        assert json.loads(c.db.execute("SELECT source FROM taches WHERE id=?", (t4,)).fetchone()[0]) == {"url": wiki}  # la source ne garde que son adresse
        # 5 : un fait expiré reproposé avec une preuve neuve reprend sa place (voir aussi test_audit5)
        c.db.execute("UPDATE taches SET etat='expire' WHERE id=?", (t4,))
        r = []
        c.proposer(m1, [{"texte": ph(4), "type": "chiffre", "source": {"url": wiki}, "preuves": [{"url": wiki, "citation": ph(4)}]}], r)
        assert r == ["ajoute"] and etat13(c, t4) == "a_relire_source"
    finally:
        c.db.close()
        d.cleanup()


def test_audit22():
    """Index des requêtes critiques : /validee et MAX(pub) sans parcours ni tri temporaire ; /tache sans parcours complet (un tri reste, il dépend du volontaire) ; numéro de publication unique."""
    import tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    try:
        c = Chef(d.name)
        c.importer([{"theme": "minecraft-serveur", "sujet": "Port", "texte": f"Le port du relais est {39100 + i} partout.", "type": "chiffre"} for i in range(30)])
        plan = lambda q, p=(): [r[3] for r in c.db.execute("EXPLAIN QUERY PLAN " + q, p)]  # noqa: E731
        p = plan("SELECT id, resultat, pub FROM taches WHERE etat='valide' AND pub>? ORDER BY pub LIMIT ?", (0, 10))  # /validee
        assert p and all(x.startswith("SEARCH") for x in p) and not any("TEMP B-TREE" in x for x in p), p
        p = plan("SELECT COALESCE(MAX(pub), 0) FROM taches")
        assert all(x.startswith("SEARCH") for x in p), p
        choix = ("SELECT * FROM taches WHERE " + DONNABLE + " AND " + c.permis + " AND " + BESOIN +  # la requête de donner(), recopiée ici
                 " ORDER BY etat<>'a_faire', id IN (SELECT tache FROM prises WHERE volontaire=:nom), id IN (SELECT tache FROM avis) DESC, essais, id LIMIT 1")
        p = plan(choix.format("NOT IN"), {"nom": "x", "profil": "complet", "t": 1.0, "conf": 1})
        assert not [x for x in p if x.startswith("SCAN")] and "taches_etat_echeance" in " ".join(p), p  # file par index (multi-index OR) ; reste un tri pour ORDER BY (clé propre à chaque volontaire)
        # l'index unique : deux faits ne partagent jamais un numéro de publication
        c.db.execute("UPDATE taches SET etat='valide' WHERE id IN (1, 2)")
        try:
            c.db.execute("UPDATE taches SET pub=(SELECT pub FROM taches WHERE id=1) WHERE id=2")
            raise SystemExit("deux faits avec le même numéro de publication")
        except sqlite3.IntegrityError:
            pass
        # base déjà en service avec deux numéros identiques : l'index unique est sauté, les autres sont créés
        c.db.execute("DROP INDEX taches_pub_unique")
        c.db.execute("DROP INDEX taches_etat_pub")
        c.db.execute("UPDATE taches SET pub=1 WHERE id IN (1, 2)")
        c.db.close()
        c = Chef(d.name)
        noms = {x[0] for x in c.db.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        assert "taches_etat_pub" in noms and "taches_pub_unique" not in noms
        c.db.close()
    finally:
        d.cleanup()


def test_audit21():
    """Vingt et unième audit : installateur Caddy 2.6.2 (validation avant remplacement), GitHub épinglé à un SHA refusé, note libre d'un fait publié reconstruite."""
    import tempfile
    from unittest import mock
    sh = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "vps", "installer_vps.sh"), encoding="utf-8").read()
    assert 'BUFFERS="request_buffers 128KB' in sh and "response_buffers 4MB" in sh and sh.count("$BUFFERS") == 3 and "caddy_ok || {" in sh  # Caddy >= 2.8 exigé ; tampons sur les 2 blocs /chef et le site
    assert "dl.cloudsmith.io/public/caddy/stable/gpg.key" in sh and sh.index("if ! caddy_ok") < sh.index("Caddyfile.nouveau")  # sinon Caddy officiel, installé avant la configuration
    assert "Caddyfile.nouveau" in sh
    assert sh.index("caddy validate --config /etc/caddy/Caddyfile.nouveau") < sh.index("mv /etc/caddy/Caddyfile.nouveau /etc/caddy/Caddyfile")  # validé AVANT de remplacer la configuration active
    sha = "0123456789abcdef0123456789abcdef01234567"
    assert url_canonique("https://github.com/dep/a/blob/main/README.md") and url_canonique("https://gitlab.com/g/p/-/blob/main/x")
    for u in (f"https://github.com/dep/a/blob/{sha}/README.md", f"https://github.com/dep/a/commit/{sha}", f"https://github.com/dep/a/tree/{sha[:7]}", f"https://gitlab.com/g/p/-/blob/{sha}/x",
              f"https://github.com/dep/a/pull/3/files/{sha}", "https://github.com/dep/a/pull/3/commits", "https://github.com/dep/a/pull/3/files", f"https://github.com/dep/a/compare/main...{sha}",
              f"https://gitlab.com/g1/g2/g3/repo/-/blob/{sha}/x", f"https://gitlab.com/g1/g2/g3/repo/blob/{sha}/x", "https://gitlab.com/g1/g2/repo/-/merge_requests/4/diffs"):
        assert url_canonique(u) is None, u
        with mock.patch.object(C, "url_partageable", lambda x: x):  # défense en profondeur : même si le PC laissait passer l'adresse, le chef la refuse
            assert url_canonique(u) is None, u
    with mock.patch.object(C, "url_partageable", lambda x: x):
        assert url_canonique("https://github.com/dep/a/blob/main/README.md") and url_canonique("https://gitlab.com/g/p/-/blob/main/x")
    with mock.patch.object(C, "domaine_public_connu", lambda x: True), mock.patch.object(C, "url_partageable", lambda x: x):  # une redirection vers un commit est refusée même si le PC l'aurait laissée passer
        for cible in (f"https://github.com/dep/a/commit/{sha}", f"https://gitlab.com/g1/g2/g3/repo/blob/{sha}/x", "https://minecraft.wiki/w/Port?oldid=12", "https://minecraft.wiki/index.php?title=Port&diff=12"):
            try:
                _Redir().redirect_request(urllib.request.Request(cible.split("/blob/")[0].split("/commit/")[0].split("?")[0]), None, 302, "Found", {}, cible)
                raise SystemExit("redirection vers un SHA acceptée")
            except urllib.error.HTTPError:
                pass
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    try:
        c = Chef(d.name)
        m = c.qui(c.inscrire("198.51.1.9"))
        c.importer([{"theme": "minecraft-serveur", "sujet": "Port", "texte": "Le port du relais est 39001 partout.", "type": "chiffre"}])
        t = c.db.execute("SELECT id FROM taches").fetchone()[0]
        wiki = "https://minecraft.wiki/w/a"
        res = {"texte": "Le port du relais est 39001 partout.", "statut": "probable", "preuve": wiki, "note": f"Une seule source : [reconnue] {wiki} : https://youtu.be/dQw4w9WgXcQ?t=note-privee", "source": {"url": wiki}}
        c.db.execute("UPDATE taches SET etat='valide', pub=5, source=?, resultat=? WHERE id=?", (json.dumps({"url": wiki}), json.dumps(res), t))
        c.db.execute("INSERT INTO proposes VALUES(?, ?, '2026-12-18')", (t, m))
        c.db.execute("INSERT INTO avis VALUES(?, ?, 'pour', ?, '', 1)", (t, m, json.dumps([[wiki, "reconnue", "Citation : « Le port du relais est 39001 partout. »"]])))
        c.inviter("bob")
        propre, sale = [wiki, "officielle", "Citation : « Port 39001 : voir https://minecraft.wiki/w/Port »"], ["https://docs.papermc.io/x", "officielle", "Citation : « Port 39001 : voir https://youtu.be/dQw4w9WgXcQ?t=note-privee »"]
        c.db.execute("INSERT INTO avis VALUES(?, 'bob', 'pour', ?, '', 1)", (t, json.dumps([propre, sale])))
        c.db.execute("DELETE FROM meta WHERE cle='urls_canoniques_v3'"); c.db.execute("INSERT OR REPLACE INTO meta VALUES('urls_canoniques_v2', '1')")
        c.db.close()
        c = Chef(d.name)
        assert json.loads(c.db.execute("SELECT confs FROM avis WHERE volontaire='bob'").fetchone()[0]) == [propre]  # 22e audit : un lien privé dans la citation d'un avis de confiance ne revient jamais
        etat, resultat, rep = c.db.execute("SELECT etat, resultat, reponse FROM taches WHERE id=?", (t,)).fetchone()
        assert etat == "a_relire_source" and resultat is None and json.loads(rep)["republier"] and json.loads(rep)["preuves"][0]["url"] == wiki  # retiré provisoirement, note vidée
        c.db.close()
    finally:
        d.cleanup()


def test_audit20():
    """Vingtième audit de la 0.9.0 : client lent sans effet sur les autres, réponses de membres plafonnées et reprises par la confiance, anciennes adresses reconstruites à la migration."""
    import socket
    import tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    wiki = "https://minecraft.wiki/w/a"
    ph = lambda n: f"Le port du relais est {38000 + n} partout."  # noqa: E731
    s = serveur(c, "127.0.0.1", 0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    port = s.server_address[1]
    try:
        c.inviter("bob")
        cles = [c.inscrire(f"198.51.{i}.9") for i in range(2)]
        m = [c.qui(k) for k in cles]
        # 1 : requête sans clé valide avec un corps annoncé mais jamais envoyé : jamais attendu plus de CORPS_ANTICIPE_S, un autre client n'est pas gêné ; un gros corps n'est pas lu du tout
        lent = socket.create_connection(("127.0.0.1", port), timeout=10)
        lent.sendall(b"POST /etat HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer fausse\r\nContent-Length: 5000\r\n\r\nabc")
        gros = socket.create_connection(("127.0.0.1", port), timeout=10)
        gros.sendall(b"POST /etat HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer fausse\r\nContent-Length: 60000\r\n\r\n")
        t0 = time.time()
        h = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        h.request("POST", "/etat", b"{}", {"Authorization": "Bearer fausse"})
        assert h.getresponse().status == 401 and time.time() - t0 < 1  # un autre client n'attend pas
        h.close()
        rep_gros = gros.recv(2000).lower()
        assert rep_gros.startswith(b"http/1.") and b"connection: close" in rep_gros and time.time() - t0 < 1  # corps trop gros pour être lu : réponse tout de suite, sans l'attendre
        lent_rep = lent.recv(200).lower()
        assert lent_rep.startswith(b"http/1.") and b"connection: close" in lent_rep and time.time() - t0 < 1  # 401 : le corps annoncé n'est JAMAIS attendu, la connexion est fermée
        # clé valide, corps qui goutte-à-goutte : échéance globale (CORPS_LECTURE_S), pas un délai entre octets ; un autre client passe pendant ce temps
        lent2 = socket.create_connection(("127.0.0.1", port), timeout=10)
        lent2.sendall(f"POST /etat HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer {cles[0]}\r\nContent-Length: 50\r\n\r\n".encode())
        t1 = time.time()
        h = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        h.request("POST", "/etat", b"{}", {"Authorization": f"Bearer {cles[1]}"})
        assert h.getresponse().status == 200  # un autre client passe pendant que le lent goutte-à-goutte
        h.close()
        lent2.settimeout(0.5)
        rep2 = b""
        for _ in range(12):  # un octet toutes les 0,5 s : jamais 8 s de silence (PAUSE_OCTETS_S) mais bien plus lent que l'échéance
            lent2.sendall(b" ")
            try:
                rep2 = lent2.recv(200)
                break
            except socket.timeout:
                pass
        assert b" 408 " in rep2[:16] and time.time() - t1 < CORPS_LECTURE_S + 1.5  # lâché à l'échéance globale
        lent2.close()
        lent.close()
        gros.close()
        # 2 : au plus RECUS_ATTENTE_MAX réponses de membre en attente par clé ; la confiance reprend une tâche dont la réponse de membre attend
        c.importer([{"theme": "minecraft-serveur", "sujet": "Port", "texte": ph(i), "type": "chiffre"} for i in range(RECUS_ATTENTE_MAX + 2)])
        vide = lire_reponse({"preuves": [], "code": "introuvable"})
        for i in range(RECUS_ATTENTE_MAX):
            u = c.donner(m[0])
            assert u and c.recevoir(m[0], u["id"], u["jeton"], vide) == "recu"
        u = c.donner(m[0])
        assert u and c.recevoir(m[0], u["id"], u["jeton"], vide) == "trop_tard" and c.db.execute("SELECT etat FROM taches WHERE id=?", (u["id"],)).fetchone()[0] == "a_faire"
        autre = c.qui(c.inscrire("198.51.0.10"))  # autre clé du même réseau : le plafond est aussi par réseau
        u = c.donner(autre)
        assert u and c.recevoir(autre, u["id"], u["jeton"], vide) == "trop_tard"
        en_attente = c.db.execute("SELECT id FROM taches WHERE etat='recu' ORDER BY id").fetchall()
        assert len(en_attente) == RECUS_ATTENTE_MAX
        pris = {c.db.execute("SELECT id FROM taches WHERE etat='en_cours'").fetchone()}  # rien : la tâche refusée est libre
        c.db.execute("UPDATE taches SET etat='refuse'")  # la confiance n'a plus que les réponses de membres en attente
        c.db.execute("UPDATE taches SET etat='recu' WHERE id IN (?, ?)", (en_attente[0][0], en_attente[1][0]))
        assert c.pour(m[1]) == 0 and c.pour("bob") == 2  # la confiance les voit « à faire », un autre membre non
        v = c.donner("bob")
        assert v and c.db.execute("SELECT etat, reponse FROM taches WHERE id=?", (v["id"],)).fetchone()[:] == ("en_cours", None)
        # 3 : anciennes propositions : adresses reconstruites avant d'être servies ; non reconstruisible = retiré
        c.db.execute("DELETE FROM taches")
        c.importer([{"theme": "minecraft-serveur", "sujet": "Port", "texte": ph(10), "type": "chiffre"}, {"theme": "minecraft-serveur", "sujet": "Port", "texte": ph(11), "type": "chiffre"}])
        a, b = [x[0] for x in c.db.execute("SELECT id FROM taches ORDER BY id")]
        c.db.execute("UPDATE taches SET etat='a_faire', source=? WHERE id=?", (json.dumps({"url": "https://youtu.be/dQw4w9WgXcQ?t=note-privee"}), a))
        c.db.execute("UPDATE taches SET etat='a_faire', source=? WHERE id=?", (json.dumps({"url": "https://exemple.invalid/x"}), b))
        for t in (a, b):
            c.db.execute("INSERT INTO proposes VALUES(?, ?, '2026-12-18')", (t, m[0]))
        c.db.execute("INSERT INTO avis VALUES(?, ?, 'pour', ?, '', 1)", (a, m[0], json.dumps([[wiki + "?secret=1", "officielle", "Citation : « x »"]])))
        c.db.execute("DELETE FROM meta WHERE cle='urls_canoniques_v3'"); c.db.execute("INSERT OR REPLACE INTO meta VALUES('urls_canoniques_v2', '1')")
        c.db.close()
        c = Chef(d.name)
        assert json.loads(c.db.execute("SELECT source FROM taches WHERE id=?", (a,)).fetchone()[0]) == {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}
        assert json.loads(c.db.execute("SELECT confs FROM avis WHERE tache=?", (a,)).fetchone()[0])[0][0] == wiki
        assert c.db.execute("SELECT etat, fait FROM taches WHERE id=?", (b,)).fetchone()[:] == ("refuse", "{}")
    finally:
        s.shutdown()
        s.server_close()
        c.db.close()
        d.cleanup()


def test_audit19():
    """Dix-neuvième audit de la 0.9.0 : fait importé reconstruit des seuls champs autorisés (voir test_audit17), minutage jamais gardé, la confiance reprend un prêt de membre (voir test_audit18),
    republication rejugée (voir test_audit17), un refus avant lecture du corps ne coupe plus la connexion."""
    import tempfile
    from unittest import mock
    with mock.patch.object(C, "url_partageable", lambda u: u):  # défense en profondeur : même si la règle du PC laissait passer un minutage ou deux identités de wiki
        assert url_canonique("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=42") == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
        assert url_canonique("https://minecraft.wiki/w/a?title=Port&oldid=12") is None and url_canonique("https://minecraft.wiki/w/a?oldid=12") is None
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    s = serveur(c, "127.0.0.1", 0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        corps = b'{"x": "' + b"a" * 20000 + b'"}'
        codes = set()
        for _ in range(40):  # clé fausse + gros corps : la réponse 401/429 arrive toujours (jamais une connexion réinitialisée)
            h = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=10)
            h.request("POST", "/etat", corps, {"Authorization": "Bearer fausse"})
            r = h.getresponse()
            r.read()
            codes.add(r.status)
            h.close()
        assert codes <= {401, 429} and 401 in codes
    finally:
        s.shutdown()
        s.server_close()
        c.db.close()
        d.cleanup()


def test_audit18():
    """Dix-huitième audit de la 0.9.0 : « essais » n'use jamais par un membre, /etat et /tache ont la même règle, adresses reconstruites côté chef, accord de /source_publique par couple."""
    import tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    wiki = "https://minecraft.wiki/w/a"
    ph = lambda n: f"Le port du relais est {37000 + n} partout."  # noqa: E731
    try:
        c.inviter("bob")
        membres = [c.qui(c.inscrire(f"198.51.{i}.7")) for i in range(ESSAIS_MAX + 2)]
        c.importer([{"theme": "minecraft-serveur", "sujet": "Port", "texte": ph(1), "type": "chiffre"}])
        # 1 : des membres qui prennent et rendent sans fin n'usent aucun essai ; /etat (pour) et /tache (donner) disent la même chose, y compris au maximum d'essais
        for m in membres:
            u = c.donner(m)
            assert u and c.rendre(m, u["id"], u["jeton"])
        assert c.db.execute("SELECT essais, etat FROM taches").fetchone()[:] == (0, "a_faire")
        c.db.execute("UPDATE taches SET essais=?", (ESSAIS_MAX,))
        nouveau = c.qui(c.inscrire("198.52.1.7"))
        assert c.pour(nouveau) == 1 and c.pour("bob") == 1
        u = c.donner(nouveau)
        assert u and c.pour("bob") == 1  # la tâche est prêtée à un membre : la confiance peut la reprendre (la vérification n'est jamais bloquée par des prêts de membres)
        v = c.donner("bob")
        assert v and v["id"] == u["id"] and v["jeton"] != u["jeton"] and c.recevoir(nouveau, u["id"], u["jeton"], lire_reponse({"preuves": [], "code": "introuvable"})) == "trop_tard"
        assert c.db.execute("SELECT COUNT(*) FROM rendus WHERE volontaire=?", (nouveau,)).fetchone()[0] == 1  # un prêt repris compte dans le plafond de retours du membre
        c.db.execute("UPDATE taches SET etat='en_cours', volontaire=?, jeton='j', echeance=?", (nouveau, time.time() - 5))  # prêt de membre expiré : compté aussi
        assert c.donner("bob") and c.db.execute("SELECT COUNT(*) FROM rendus WHERE volontaire=?", (nouveau,)).fetchone()[0] == 2
        assert c.db.execute("SELECT etat FROM taches").fetchone()[0] == "en_cours" and not c.donner(c.qui(c.inscrire("198.53.1.7"))) # un membre ne reprend jamais un prêt
        c.db.execute("UPDATE taches SET etat='a_faire', volontaire=NULL, jeton=NULL")
        assert c.pour("bob") == 1 and c.donner("bob") and c.pour("bob") == 1  # la sienne reste « pour toi » tant qu'elle est prêtée
        # 3 : adresses reconstruites depuis l'identifiant public ; toute valeur hors format est refusée
        assert url_canonique("https://youtu.be/dQw4w9WgXcQ?t=42&note=secret#x") == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"  # jamais de minutage
        assert url_canonique("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=note-privee") == "https://www.youtube.com/watch?v=dQw4w9WgXcQ" and url_canonique("https://youtu.be/court") is None
        assert url_canonique("https://minecraft.wiki/w/a?title=Port&oldid=12&x=secret#f") == "https://minecraft.wiki/w/Port" and url_canonique("https://minecraft.wiki/index.php?oldid=12") is None and url_canonique("https://minecraft.wiki/w/a?title=Port&x=1") == "https://minecraft.wiki/w/Port" and url_canonique("https://exemple.invalid/x") is None
        assert fait_borne({"texte": ph(2), "type": "chiffre", "source": {"url": "https://youtu.be/court"}, "preuves": [{"url": wiki, "citation": ph(2)}]}) is None
        src, rep = fait_borne({"texte": ph(2), "type": "chiffre", "source": {"url": "https://youtu.be/dQw4w9WgXcQ?t=note-privee"}, "preuves": [{"url": wiki + "?secret=1#f", "citation": ph(2)}]})
        assert src == {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"} and rep["preuves"][0]["url"] == wiki
        assert lire_reponse({"code": "confirme", "preuves": [{"url": wiki + "?secret=1", "citation": ph(2)}, {"url": "https://exemple.invalid/x", "citation": ph(2)}]})["preuves"] == [{"url": wiki, "citation": ph(2)}]
        # 4 : /source_publique refuse une adresse non canonique sans la lire ; l'accord est par couple (adresse, empreinte) vérifié
        lues = []
        e1, e2 = C.empreinte_passage(ph(3)), C.empreinte_passage(ph(4))
        accords = []
        pub, ret = c.source_publique([{"url": wiki + "?secret=1", "empreinte": e1, "longueur": len(C.passage_normal(ph(3)))}], lambda u, apres: lues.append(u), None, 1000.0, accords=accords)
        assert (pub, ret, lues, accords) == ([], [], [], [])
        pub, ret = c.source_publique([{"url": wiki, "empreinte": e1, "longueur": len(C.passage_normal(ph(3)))}, {"url": wiki, "empreinte": e2, "longueur": len(C.passage_normal(ph(4)))}],
                                     lambda u, apres: apres(ph(3)), None, 1000.0, accords=accords)
        assert accords == [(wiki, e1)]  # seul le couple dont le passage a été retrouvé, jamais l'autre empreinte de la même adresse
        c.noter_sources("bob", accords, 1000.0)
        rep = {"code": "confirme", "preuves": [{"url": wiki, "citation": ph(3)}, {"url": wiki, "citation": ph(4)}], "preuves_contre": [], "conflit": False}
        assert c.preuves_vues("bob", rep, 1001.0)["preuves"] == [{"url": wiki, "citation": ph(3)}]
    finally:
        c.db.close()
        d.cleanup()


def test_audit17():
    """Dix-septième audit de la 0.9.0 : /reponse ne garde que les citations passées par /source_publique, anciens « contre » qui confirmaient invalidés, republication recalculée
    et jamais expirée pendant sa relecture, retrait signalé au site, importation avec le contrôle de /proposer (retours de membres : voir test_regles)."""
    import contextlib
    import io
    import tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    ph = lambda n: f"Le port du relais est {36000 + n} partout."  # noqa: E731
    wiki, off2 = "https://minecraft.wiki/w/a", "https://papermc.io/a"
    try:
        c.inviter("bob")
        c.inviter("zoe")
        m1 = c.qui(c.inscrire("203.0.113.5"))
        # 3 : une citation n'est gardée que si CETTE clé l'a fait reconnaître publique (même adresse, même empreinte) dans les dernières minutes
        c.noter_sources("bob", [(wiki, C.empreinte_passage(ph(1)))], 1000.0)
        rep = {"code": "confirme", "preuves": [{"url": wiki, "citation": ph(1)}, {"url": wiki, "citation": ph(2)}], "preuves_contre": [], "conflit": False}
        assert c.preuves_vues("bob", rep, 1001.0)["preuves"] == [{"url": wiki, "citation": ph(1)}]
        assert c.preuves_vues("zoe", rep, 1001.0)["preuves"] == [] and c.preuves_vues("bob", rep, 1000.0 + SOURCE_VUE_S + 1)["preuves"] == []
        assert len(c.preuves_vues("bob", rep, 1001.0)["preuves"]) == 1
        # bonus 19e : seule une citation ENTIÈRE égale au fait le confirme ; une réfutation qui le cite d'abord reste une contradiction
        assert citation_egale_fait(ph(5), ph(5).upper()) and not citation_egale_fait(ph(5), f"{ph(5)} Faux : c'est 36999 en réalité.")
        # 4 : un ancien « contre » de confiance dont la citation confirmait le fait est supprimé et le fait rejugé
        c.importer([{"theme": "minecraft-serveur", "sujet": "Port", "texte": ph(5), "type": "chiffre"}])
        t5 = c.db.execute("SELECT MAX(id) FROM taches").fetchone()[0]
        c.db.execute("UPDATE taches SET etat='equipe' WHERE id=?", (t5,))
        c.db.execute("INSERT INTO avis VALUES(?, 'bob', 'contre', ?, '', 1)", (t5, json.dumps([[off2, "officielle", f"Citation : « {ph(5)} »"]])))
        c.db.execute("INSERT INTO avis VALUES(?, 'zoe', 'sans', '[]', '', 2)", (t5,))
        neg = json.dumps([[off2, "officielle", "Citation : « Le port du relais n'est pas 36005 mais 36006. »"]])  # une vraie négation qui reprend le chiffre
        for i, (note, etat) in enumerate((("contredit", "equipe"), ("", "equipe")), 1):  # posée par controler : gardée ; d'avant (provenance incertaine) : supprimée
            c.importer([{"theme": "minecraft-serveur", "sujet": "Port", "texte": ph(50 + i), "type": "chiffre"}])
            tn = c.db.execute("SELECT MAX(id) FROM taches").fetchone()[0]
            c.db.execute("UPDATE taches SET etat=? WHERE id=?", (etat, tn))
            c.db.execute("INSERT INTO avis VALUES(?, 'bob', 'contre', ?, ?, 1)", (tn, neg, note))
            c.db.execute("INSERT INTO avis VALUES(?, 'zoe', 'sans', '[]', '', 2)", (tn,))
        c.db.execute("DELETE FROM meta WHERE cle='contre_confirmant_v2'")
        c.db.close()
        c = Chef(d.name)
        assert etat13(c, t5) == "a_faire" and [a["volontaire"] for a in c.avis(t5)] == ["zoe"]
        t7, t8 = t5 + 1, t5 + 2
        assert [a["volontaire"] for a in c.avis(t7)] == ["bob", "zoe"] and [a["volontaire"] for a in c.avis(t8)] == ["zoe"]
        conf = lambda nom, sens, confs: {"volontaire": nom, "sens": sens, "confs": confs, "note": "", "confiance": True, "groupe": None, "auteur": False}  # noqa: E731
        f5 = {"texte": ph(5)}
        assert c.juger([conf("bob", "contre", [[off2, "officielle", f"Citation : « {ph(5)} »"]]), conf("zoe", "sans", [])], f5) == "a_faire"  # la citation confirme : pas une contradiction
        assert c.juger([conf("bob", "contre", [[off2, "officielle", "Citation : « Le port du relais est 39999 partout. »"]]), conf("zoe", "sans", [])], f5) == "equipe"
        # 5 : republication : résultat recalculé d'après les pages relues, jamais expirée pendant la relecture ; retrait signalé au site
        c.importer([{"theme": "minecraft-serveur", "sujet": "Port", "texte": ph(6), "type": "chiffre"}])
        t6 = c.db.execute("SELECT MAX(id) FROM taches").fetchone()[0]
        c.db.execute("UPDATE taches SET etat='valide', pub=950, source=?, resultat=? WHERE id=?",
                     (json.dumps({"url": wiki}), json.dumps({"texte": ph(6), "statut": "non_verifie", "preuve": "", "note": "ancien"}), t6))
        c.db.execute("INSERT INTO proposes VALUES(?, ?, '2026-01-01')", (t6, m1))
        c.db.execute("INSERT INTO avis VALUES(?, ?, 'pour', ?, '', 1)", (t6, m1, json.dumps([[wiki, "officielle", f"Citation : « {ph(6)} »"]])))
        _avis_confiance(c, t6, "36006")
        # t9 : même chose, mais seul l'avis de son auteur (un membre) le portait : la page relue ne suffit pas, il retourne en file
        c.importer([{"theme": "minecraft-serveur", "sujet": "Port", "texte": ph(9), "type": "chiffre"}])
        t9 = c.db.execute("SELECT MAX(id) FROM taches").fetchone()[0]
        c.db.execute("UPDATE taches SET etat='valide', pub=951, source=?, resultat=? WHERE id=?", (json.dumps({"url": wiki}), json.dumps({"texte": ph(9), "statut": "verifie", "preuve": wiki, "note": "ancien"}), t9))
        c.db.execute("INSERT INTO proposes VALUES(?, ?, '2026-12-18')", (t9, m1))
        c.db.execute("INSERT INTO avis VALUES(?, ?, 'pour', ?, '', 1)", (t9, m1, json.dumps([[wiki, "officielle", f"Citation : « {ph(9)} »"]])))
        c.db.execute("DELETE FROM meta WHERE cle='relecture_publiees_v2'")
        c.db.close()
        c = Chef(d.name)
        assert etat13(c, t6) == "a_relire_source" and (c.dossier / "rafraichir").exists()
        with c.ecrire() as db:
            c.expirer(db, time.time() + 400 * 86400)
        assert etat13(c, t6) == "a_relire_source"  # sa proposition date de 2026-01-01 : elle aurait expiré
        _rv(c, lambda u: ph(6) + " " + ph(9) + " " + _SUITE)
        fin = json.loads(c.db.execute("SELECT resultat FROM taches WHERE id=?", (t6,)).fetchone()[0])
        assert etat13(c, t6) == "valide" and fin["preuve"] and fin["note"] != "ancien"
        assert etat13(c, t9) == "a_faire" and c.db.execute("SELECT pub, resultat FROM taches WHERE id=?", (t9,)).fetchone()[:] == (None, None)  # retour en file, plus publié
        # 6 : importation : mêmes contrôles que /proposer (preuve de page, citation qui contient le texte, site connu, page publiée)
        bon = {"texte": ph(7), "type": "chiffre", "theme": "minecraft-serveur", "sujet": "Port", "source": {"video": "v", "url": wiki}, "preuves": [{"url": wiki, "citation": ph(7)}]}
        oui = lambda u: "public"  # noqa: E731
        assert fait_importable(bon, oui) and not fait_importable(bon, lambda u: "refus") and not fait_importable(bon, lambda u: "")
        assert not fait_importable({k: v for k, v in bon.items() if k != "preuves"}, oui)  # sans preuve de page
        assert not fait_importable({**bon, "texte": "Autre chose entièrement."}, oui) and not fait_importable({**bon, "preuves": [{"url": "https://exemple.invalid/x", "citation": ph(7)}]}, oui)
        fichier = Path(d.name) / "a_importer.jsonl"
        fichier.write_text("\n".join(json.dumps(f) for f in (bon, {k: v for k, v in bon.items() if k != "preuves"} | {"texte": ph(8)})), encoding="utf-8")
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie):
            main([str(Path(d.name) / "cli"), "importer", str(fichier)])
        assert "1 fait(s) ajouté(s) en quarantaine" in sortie.getvalue() and "sur 2, 1 refusé(s)" in sortie.getvalue()
        ci = Chef(str(Path(d.name) / "cli"))  # quarantaine : jamais prêté ni publié avant la relecture de la page par le chef ; sujet et source nettoyés
        try:
            ci.inviter("ana")
            assert [x[0] for x in ci.db.execute("SELECT etat FROM taches")] == ["a_relire_source"] and ci.donner("ana") is None and ci.pour("ana") == 0 and ci.pour_site() == []
            _rv(ci, lambda u: "Une page qui ne contient pas la citation de l'import.")  # citation absente de la page : refusé, vidé
            assert ci.db.execute("SELECT etat, fait FROM taches").fetchone()[:] == ("refuse", "{}")
            autre = {**bon, "texte": ph(9), "preuves": [{"url": wiki, "citation": ph(9)}]}  # le premier est un « doublon » refusé : un autre fait
            assert ci.importer_relu([autre], lambda u: "public") == (1, 0)
            _rv(ci, lambda u: ph(9) + " " + _SUITE)
            tn = ci.db.execute("SELECT id, fait, source FROM taches WHERE etat<>'refuse'").fetchone()
            assert json.loads(tn["fait"]) == {"theme": "divers", "sujet": "", "texte": ph(9), "type": "chiffre"} and json.loads(tn["source"]) == {"url": wiki} and ci.donner("ana") is None  # relu, puis « recu » : l'auteur « import » est contrôlé avant tout prêt
            assert ci.controler_une(lambda u: ph(9) + " " + _SUITE) and ci.donner("ana")
        finally:
            ci.db.close()
        # 2 : un site sans aucun fait publiable est quand même écrasé (voir site/web.py test)
    finally:
        c.db.close()
        d.cleanup()


def test_audit16():
    """Seizième audit de la 0.9.0 : seule une décision de confiance étayée sort un fait de la file automatique ; « preuves_contre » est le seul champ de contradiction ;
    un fait publié gardé attend la relecture réelle de sa page (voir test_audit14 et test_audit15)."""
    import tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    wiki, off2 = "https://minecraft.wiki/w/a", "https://papermc.io/a"
    ph = lambda n: f"Le port du relais est {35000 + n} partout."  # noqa: E731
    try:
        c.inviter("bob")
        c.inviter("zoe")
        membres = [c.qui(c.inscrire(f"198.51.{i}.9")) for i in range(AVIS_MAX + 2)]
        c.importer([{"theme": "minecraft-serveur", "sujet": "Port", "texte": ph(1), "type": "chiffre"}, {"theme": "minecraft-serveur", "sujet": "Port", "texte": ph(2), "type": "chiffre"}])
        t1, t2 = [x[0] for x in c.db.execute("SELECT id FROM taches ORDER BY id")]
        # 1 : des avis de membres (« sans », « contre », « pour »), quel qu'en soit le nombre ou le groupe, ne mettent jamais un fait à l'équipe ; ceux qui l'y ont mis en sortent (une seule fois)
        for i, m in enumerate(membres):
            c.db.execute("INSERT INTO avis VALUES(?, ?, ?, '[]', '', ?)", (t1, m, ("sans", "contre", "pour")[i % 3], i))
        c.db.execute("UPDATE taches SET etat='equipe' WHERE id IN (?, ?)", (t1, t2))
        # t2 : une contradiction prouvée (page autre que celle de l'auteur), revue ensuite par une clé de confiance : elle reste à l'équipe
        c.db.execute("INSERT INTO avis VALUES(?, 'bob', 'contre', ?, '', 1)", (t2, json.dumps([[off2, "officielle", "Citation : « Le port du relais est 39999 partout. »"]])))
        c.db.execute("INSERT INTO avis VALUES(?, 'zoe', 'sans', '[]', '', 2)", (t2,))
        assert c.relancer() == 1 and etat13(c, t1) == "a_faire" and etat13(c, t2) == "equipe"
        c.db.execute("UPDATE taches SET etat='equipe' WHERE id=?", (t1,))
        c.db.execute("DELETE FROM meta WHERE cle='relance_file_auto_v3'")
        c.db.close()
        c = Chef(d.name)  # migration versionnée : une fois
        assert etat13(c, t1) == "a_faire" and etat13(c, t2) == "equipe"
        # 3 : seul « preuves_contre » est lu comme contradiction ; une citation qui confirme n'en est jamais une ; page relue, citation exacte
        fait = {"texte": ph(1)}
        rep = lire_reponse({"code": "contredit", "preuves": [], "preuves_contre": [{"url": wiki, "citation": "Le port du relais est 35999 partout."}]})
        assert rep["preuves_contre"] and controler(fait, rep, lambda u: "Le port du relais est 35999 partout.")[1]["sens"] == "contre"
        assert controler(fait, rep, lambda u: "Une autre page sans rien de tel.")[0] == "faux"  # citation absente de la page
        confirme = lire_reponse({"code": "contredit", "preuves": [{"url": wiki, "citation": ph(1)}], "preuves_contre": []})
        assert controler(fait, confirme, lambda u: ph(1))[1]["sens"] == "sans"  # « preuves » n'est jamais une contradiction
        reprise = lire_reponse({"code": "contredit", "preuves": [], "preuves_contre": [{"url": wiki, "citation": ph(1)}]})
        assert controler(fait, reprise, lambda u: ph(1))[1]["sens"] == "sans"  # et une citation qui reprend tous les éléments du fait confirme au lieu de contredire
        assert lire_reponse({"preuves": [], "conflit": True})["preuves_contre"] == [] and "preuves_contre" in lire_reponse({"code": "introuvable", "preuves": []})
        # 4 : /source_publique est ouverte à la clé « verifier » (flux : empreinte, puis citation)
        assert "/source_publique" in CHEMINS["verifier"] and "/proposer" not in CHEMINS["verifier"]
    finally:
        c.db.close()
        d.cleanup()


def test_audit15():
    """Quinzième audit de la 0.9.0 : /reponse sans note libre (code d'une liste fermée), un « contre » sans preuve ne compte pas, lignes publiées gardées refaites,
    réouverture remise à zéro, citations comparées avec leur ponctuation."""
    import tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    ph = lambda n: f"Le port du relais est {34000 + n} partout."  # noqa: E731
    wiki = "https://minecraft.wiki/w/a"
    off2 = "https://papermc.io/a"
    try:
        c.inviter("ana")
        c.inviter("bob")
        c.inviter("zoe")
        m1 = c.qui(c.inscrire("203.0.113.5"))
        # 1 : pas de note libre ; code d'une liste fermée ; une ancienne note n'est jamais rendue ni gardée
        rep = lire_reponse({"preuves": [{"url": wiki, "citation": ph(1)}], "note": "http://prive.example/x secret", "code": "preuve_non_publique"})
        assert rep == {"preuves": [{"url": wiki, "citation": ph(1)}], "preuves_contre": [], "conflit": False, "code": "preuve_non_publique"} and "note" not in rep
        assert lire_reponse({"preuves": [], "conflit": True})["code"] == "contredit" and lire_reponse({"preuves": []})["code"] == "introuvable"
        try:
            lire_reponse({"preuves": [], "code": "n'importe quoi"})
            raise AssertionError("code inconnu accepté")
        except ValueError:
            pass
        fait = {"texte": "Le port du relais est 34001.", "type": "chiffre"}
        v, det = controler(fait, rep, lambda u: ph(1))
        assert v == "ok" and det["sens"] == "sans" and det["confs"] == [] and det["note"] == "preuve_non_publique"  # seule une réponse qui confirme compte « pour »
        c.importer([fait])
        c.db.execute("INSERT INTO avis VALUES(1, 'ana', 'sans', '[]', ?, 1)", ("lien http://prive.example/x",))
        assert c.avis(1)[0]["note"] == ""  # jamais rendue
        c.db.execute("DELETE FROM meta WHERE cle='notes_effacees'")
        c.db.close()
        c = Chef(d.name)
        assert c.db.execute("SELECT note FROM avis WHERE tache=1").fetchone()[0] == ""  # effacée de la base, une fois
        # 2 : un « contre » d'une clé inscrite ne compte jamais ; un « contre » de confiance sans preuve non plus ; seule une contradiction prouvée puis revue par une clé de confiance va à l'équipe
        f = json.loads(c.db.execute("SELECT fait FROM taches WHERE id=1").fetchone()[0])
        contre = lambda nom, confs, **k: {"volontaire": nom, "sens": "contre", "confs": confs, "note": "", "confiance": nom != m1, "groupe": "g" + nom, "auteur": False, **k}  # noqa: E731
        sans = lambda nom: {"volontaire": nom, "sens": "sans", "confs": [], "note": "", "confiance": True, "groupe": "g" + nom, "auteur": False}  # noqa: E731
        preuve = [[off2, "officielle", "Citation : « Le port du relais est 39999 partout. »"]]  # une vraie contradiction (une autre valeur)
        assert c.juger([contre(m1, preuve), sans("ana")], f) == "a_faire"  # contre de membre : ignoré, même avec une preuve
        assert c.juger([contre("bob", []), sans("ana")], f) == "a_faire"  # contre de confiance sans preuve : ignoré
        assert c.juger([contre("bob", preuve), sans("ana")], f) == "equipe"  # contradiction prouvée, revue par une clé de confiance
        assert c.juger([contre("bob", preuve), {**sans(m1), "confiance": False}], f) == "a_faire"  # une inscrite ne la « revoit » pas
        assert [x["sens"] for x in c.retenus([contre(m1, preuve), {**sans(m1), "confiance": False, "groupe": "g" + m1}], f)] == ["sans"]  # son « contre » ignoré ne prend pas la voix de son groupe
        c.db.execute("DELETE FROM avis WHERE tache=1")
        c.db.execute("INSERT INTO avis VALUES(1, ?, 'contre', '[]', '', 1)", (m1,))
        c.db.execute("INSERT INTO avis VALUES(1, 'zoe', 'sans', '[]', '', 2)")
        c.db.execute("UPDATE taches SET etat='equipe' WHERE id=1")
        assert c.relancer() == 1 and etat13(c, 1) == "a_faire"  # bloqué sans contradiction prouvée : repart en file automatique
        c.db.execute("UPDATE taches SET etat='equipe' WHERE id=1")
        c.db.execute("DELETE FROM meta WHERE cle='relance_file_auto_v3'")
        c.db.close()
        c = Chef(d.name)
        assert etat13(c, 1) == "a_faire"  # idem à la migration, une fois
        # 3 : une ligne publiée gardée est refaite (fait sans contexte local, source et résultat propres) et la génération change
        c.importer([{"theme": "minecraft-serveur", "sujet": "Mon projet privé", "texte": ph(2), "type": "chiffre"}])
        t = c.db.execute("SELECT MAX(id) FROM taches").fetchone()[0]
        c.db.execute("UPDATE taches SET etat='valide', pub=900, source=?, resultat=? WHERE id=?",
                     (json.dumps({"url": wiki, "video": "v1"}), json.dumps({"theme": "minecraft-serveur", "sujet": "Mon projet privé", "texte": ph(2), "type": "chiffre", "source": {"video": "v1"}}), t))
        c.db.execute("INSERT INTO proposes VALUES(?, ?, '2026-12-18')", (t, m1))
        c.db.execute("INSERT INTO avis VALUES(?, 'ana', 'pour', ?, '', 1)", (t, json.dumps([[wiki, "officielle", f"Citation : « {ph(2)} »"]])))
        _avis_confiance(c, t, "34002")
        g = c.generation()
        c.db.execute("DELETE FROM meta WHERE cle='relecture_publiees_v2'")
        c.db.close()
        c = Chef(d.name)
        pub = json.loads(c.db.execute("SELECT resultat FROM taches WHERE id=?", (t,)).fetchone()[0])
        assert etat13(c, t) == "a_relire_source" and c.validee() == [] and "Mon projet privé" not in json.dumps(pub) and pub["source"] == {"url": wiki} and c.generation() != g  # retiré du service jusqu'à la vraie relecture
        assert json.loads(c.db.execute("SELECT source FROM taches WHERE id=?", (t,)).fetchone()[0]) == {"url": wiki}
        g2 = c.generation()
        _rv(c, lambda u: "Cette page ne dit plus rien de tel.")  # la page a changé : jamais remis en ligne, numéro jamais réutilisé
        assert etat13(c, t) == "refuse" and c.db.execute("SELECT pub FROM taches WHERE id=?", (t,)).fetchone()[0] is None and c.generation() != g2 and not c.db.execute("SELECT 1 FROM avis WHERE tache=?", (t,)).fetchone()
        assert int(c.db.execute("SELECT valeur FROM meta WHERE cle='pub_plancher'").fetchone()[0]) >= 900
        # 4 : un fait rouvert repart de zéro : ni essais, ni prises, ni anciens refus (les citations absentes restent pour la fraude)
        c.proposer(m1, [{"texte": ph(3), "type": "chiffre", "source": {"url": wiki}, "preuves": [{"url": wiki, "citation": ph(3)}]}], [])
        t3 = c.db.execute("SELECT MAX(id) FROM taches").fetchone()[0]
        c.db.execute("UPDATE taches SET etat='expire', essais=5 WHERE id=?", (t3,))
        c.db.execute("INSERT INTO prises VALUES(?, 'ana', 'k:ana', 1, NULL)", (t3,))
        c.db.execute("INSERT INTO refus VALUES(?, 'ana', 'phrase absente', ?)", (t3, time.time()))
        c.db.execute("INSERT INTO refus VALUES(?, ?, 'citation absente|exemple.org', ?)", (t3, m1, time.time()))
        r = []
        c.proposer(m1, [{"texte": ph(3), "type": "chiffre", "source": {"url": wiki}, "preuves": [{"url": wiki, "citation": ph(3)}]}], r)
        assert r == ["ajoute"] and c.db.execute("SELECT essais FROM taches WHERE id=?", (t3,)).fetchone()[0] == 0 and not c.db.execute("SELECT 1 FROM prises WHERE tache=?", (t3,)).fetchone()
        assert [x[0] for x in c.db.execute("SELECT raison FROM refus WHERE tache=?", (t3,))] == ["citation absente|exemple.org"]
        # 5 : la ponctuation compte quand on compare deux citations (« | » n'est pas un espace)
        assert preuve_propre({"texte": "Le port est 25565."}, ("https://minecraft.wiki/w/a", "officielle", "Citation : « Le port est 25565 | oui »"), set(), [C.passage_normal("Le port est 25565 oui")])
        assert not preuve_propre({"texte": "Le port est 25565."}, ("https://minecraft.wiki/w/a", "officielle", "Citation : « LE  port est 25565 oui »"), set(), [C.passage_normal("Le port est 25565 oui")])
    finally:
        c.db.close()
        d.cleanup()


def test_proprietaire():
    """Preuve du propriétaire : seule avec une source officielle, sinon une voix ; rien ne change pour les autres clés."""
    import tempfile
    fait = {"texte": "Le port par défaut est 25565.", "type": "chiffre"}
    off = ["https://minecraft.wiki/w/Server.properties", "officielle", "Citation : « Le port par défaut est 25565. »"]
    aut = ["https://a.example/p", "autre", "Citation : « Le port par défaut est 25565. »"]
    sans_cle = ["https://minecraft.wiki/w/Server.properties", "officielle", "Citation : « Le serveur écoute sur un port. »"]
    autre_site = ["https://b.example/q", "autre", "Citation : « Port 25565 utilisé partout ici. »"]
    contre = ["https://b.example/q", "autre", "Citation : « Le port par défaut est 39999. »"]
    with tempfile.TemporaryDirectory() as d:
        c = Chef(d)
        try:
            for nom, role in (("patron", "tout"), ("ami", "tout"), ("verif", "verifier")):
                c.inviter(nom, role)
            pc = c.qui(c.inscrire("198.51.100.9"))
            intrus = c.qui(c.inscrire("198.51.101.9"))

            def poser(texte, auteur, *avis):
                with c.ecrire() as db:
                    t = c.ajouter_fait(db, {**fait, "texte": fait["texte"] + texte}).lastrowid
                    db.execute("INSERT INTO proposes VALUES(?,?,'2026-12-19')", (t, auteur))
                    for nom, sens, confs in avis:
                        db.execute("INSERT INTO avis VALUES(?,?,?,?,'',?)", (t, nom, sens, json.dumps(confs), time.time()))
                return t
            officiel = poser("", "patron", ("patron", "pour", [off]))
            d_ami = poser(" a", "ami", ("ami", "pour", [off]))
            d_intrus = poser(" b", intrus, (intrus, "pour", [off]))
            sans_chiffre = poser(" c", "patron", ("patron", "pour", [sans_cle]))
            contredit = poser(" d", "patron", ("patron", "pour", [off]), ("verif", "contre", [contre]))
            seul = poser(" e", "patron", ("patron", "pour", [aut]))
            a_deux = poser(" f", "patron", ("patron", "pour", [aut]), (pc, "pour", [autre_site]))
            meme = poser(" g", "patron", ("patron", "pour", [aut]), (pc, "pour", [["https://a.example/z", "autre", autre_site[2]]]))
            # doc d'un outil : la phrase exacte de la page suffit, d'une clé connue ; reformulée, sur un site inconnu ou imité, ou venue d'une clé que personne ne connaît, non
            doc = lambda t, u="https://code.claude.com/docs/en/mcp": [u, "autre", f"Citation : « {t} »"]  # noqa: E731
            phrase = fait["texte"] + " h"
            exacte = poser(" h", "patron", ("patron", "pour", [doc(phrase)]))
            refuses = [poser(" i", "patron", ("patron", "pour", [doc("Par défaut, le port utilisé est 25565.")])),
                       poser(" j", "patron", ("patron", "pour", [doc(fait["texte"] + " j", "https://code.claude.com.exemple.net/docs/en/mcp")])),
                       poser(" k", "patron", ("patron", "pour", [doc(fait["texte"] + " k", "https://github.com/quelquun/projet/blob/main/README.md")])),
                       poser(" m", intrus, (intrus, "pour", [doc(fait["texte"] + " m")])),
                       poser(" n", "patron", ("patron", "pour", [doc(fait["texte"] + " n")]), ("verif", "contre", [contre]))]
            etats = lambda: {r["id"]: r["etat"] for r in c.db.execute("SELECT id, etat FROM taches")}  # noqa: E731
            ami = poser(" l", "ami", ("ami", "pour", [doc(fait["texte"] + " l")]))
            coupee = poser(" l2", "ami", ("ami", "pour", [doc(fait["texte"] + " l2")]))
            annonce = poser(" l4", "ami", ("ami", "pour", [doc(fait["texte"] + " l4")]))
            cases = [poser(x, "ami", ("ami", "pour", [doc(fait["texte"] + x)])) for x in (" l5", " l6")]
            retire = poser(" l3", "ami", ("ami", "pour", [doc(fait["texte"] + " l3")]))
            c.db.execute("INSERT INTO taches(cle, fait, source, etat) VALUES('vieux', ?, '{}', 'refuse')", (json.dumps({"texte": fait["texte"] + " l3."}),))
            c.db.execute("UPDATE taches SET etat='sans_preuve' WHERE id=?", (ami,))
            assert c.rejuger() == 0  # réglage absent, et aucune page relue : la règle stricte reste
            c.db.execute("DELETE FROM meta WHERE cle='docs_editeur_2'")
            lues, c.docs = [], None
            def lire_doc(u):
                lues.append(u)
                if len(lues) == 1:
                    raise OSError("panne")
                return Page("\n".join("- " + fait["texte"] + x for x in (" h.", " l.", " l3.", " m.", " n.")) + "\n- Never " + fait["texte"] + " l2.\n\nNe faites jamais ceci :\n\n- " + fait["texte"] + " l4.\n\n| Un nom | " + fait["texte"] + " l5 | " + fait["texte"] + " l6 |")
            for _ in range(20):
                if not c.relire_docs(lire_doc):
                    break
            assert etats()[ami] == etats()[exacte] == "valide" and len(lues) == 2, (etats()[ami], lues)  # une page en panne est relue une fois
            assert [etats()[x] for x in cases] == ["a_faire", "a_faire"]  # une case de tableau attend une deuxième preuve
            publie = json.loads(c.db.execute("SELECT resultat FROM taches WHERE id=?", (annonce,)).fetchone()[0])
            assert publie["texte"] == "Ne faites jamais ceci : " + fait["texte"] + " l4" and "entier" not in publie and publie["statut"] == "verifie", publie
            vu = controler({"texte": fait["texte"] + " l4", "type": "astuce"}, {"code": "confirme", "preuves": [{"url": "https://code.claude.com/docs/en/mcp", "citation": fait["texte"] + " l4."}]}, lambda u: lire_doc("x"))[1]
            lues.pop()
            assert vu["entier"] == publie["texte"] and len(vu["entieres"]) == 1, vu
            assert all(etats()[t] != "valide" for t in (coupee, retire, officiel, refuses[-1])) and etats()[refuses[3]] == "valide"  # même d'une clé inscrite, si la phrase est entière
            assert c.docs == () and c.relire_docs(lire_doc) is False
            c.docs = None
            assert c.relire_docs(lire_doc) is False and len(lues) == 2  # une seule fois
            assert not c.proprietaire(intrus, True) and not c.proprietaire("inconnu", True) and not c.proprietaire("verif", True)
            n = c.db.execute("SELECT count(*) FROM taches WHERE etat='valide'").fetchone()[0]
            assert c.proprietaire("patron", True) and c.rejuger() == 1 and etats()[officiel] == etats()[exacte] == "valide"
            assert json.loads(c.db.execute("SELECT resultat FROM taches WHERE id=?", (officiel,)).fetchone()[0])["statut"] == "verifie"
            assert json.loads(c.db.execute("SELECT resultat FROM taches WHERE id=?", (exacte,)).fetchone()[0])["statut"] == "verifie"
            avant = dict(c.db.execute("SELECT * FROM inscrits WHERE nom=?", (pc,)).fetchone())
            assert c.confiance(pc, True) and not c.confiance(pc, True) and not c.confiance("inconnu", True) and not c.membre(pc) and c.role(pc) == "membre"
            assert c.rejuger() == 1 and etats()[a_deux] == "valide" and c.rejuger() == 0
            assert all(etats()[t] != "valide" for t in (d_ami, d_intrus, sans_chiffre, contredit, seul, meme, *refuses[:3], refuses[4]))
            assert c.confiance(pc, False) and not c.confiance(pc, False) and dict(c.db.execute("SELECT * FROM inscrits WHERE nom=?", (pc,)).fetchone()) == avant
            assert c.proprietaire("patron", False) and c.juger(c.avis(officiel), fait) == "a_faire"
            assert c.db.execute("SELECT COUNT(DISTINCT pub) FROM taches WHERE etat='valide'").fetchone()[0] == n + 2  # chacun son numéro de publication
            # retrait par le propriétaire : plus servi, rien d'effacé, les PC relisent tout ; annulé : republié sous un numéro neuf
            avant, gen, haut = c.validee(), c.generation(), max(f["pub"] for f in c.validee_apres(0)[0])
            assert c.retirer_faits([officiel, officiel, seul, 999]) == 1 and len(c.validee()) == n + 1 and c.generation() != gen  # publiés seulement, une seule fois
            assert c.etat_membre("patron", "complet")["apports"]["refuses"] == 0  # retiré par le propriétaire : pas un refus
            assert c.retirer_faits([officiel]) == 0 and c.retirer_faits([seul], True) == 0 and c.rejuger() == 0 and etats()[officiel] == "refuse"
            assert f"C{officiel}" not in {f["id"] for f in c.pour_site()} and c.avis(officiel)
            assert c.retirer_faits([officiel], True) == 1 and c.validee() == avant and [f["n"] for f in c.validee_apres(haut)[0]] == [officiel]
            for faux in ("4", [str(officiel)], [True]):
                try:
                    c.retirer_faits(faux)
                    raise SystemExit("numéros invalides acceptés")
                except ValueError:
                    pass
        finally:
            c.db.close()


def test_relire():
    """Fait reformulé, prouvé par la doc officielle d'un outil : une autre clé de confiance, avec un modèle fort, relit la phrase ; « tout » le publie, sinon il reste en file."""
    import tempfile
    doc = lambda t, u="https://code.claude.com/docs/en/mcp": [u, "autre", f"Citation : « {t} »"]  # noqa: E731
    phrase = "To change the port, set MCP_PORT to 25565."
    with tempfile.TemporaryDirectory() as d:
        c = Chef(d)
        try:
            for nom, role in (("patron", "tout"), ("atelier", "tout"), ("ami", "tout")):
                c.inviter(nom, role)
                c.noter_profil(nom, "complet")
            membre = c.qui(c.inscrire("198.51.100.9"))

            def poser(n, conf, auteur="patron", *avis):
                with c.ecrire() as db:
                    t = c.ajouter_fait(db, {"texte": f"Pour changer le port, définissez MCP_PORT à 25565 ({n}).", "type": "chiffre"}).lastrowid
                    db.execute("INSERT INTO proposes VALUES(?,?,'2026-12-24')", (t, auteur))
                    for nom, sens, confs in ((auteur, "pour", [conf]), *avis):
                        db.execute("INSERT INTO avis VALUES(?,?,?,?,'',?)", (t, nom, sens, json.dumps(confs), time.time()))
                return t
            bon, partiel, deja_vu = poser("a", doc(phrase)), poser("b", doc(phrase)), poser("c", doc(phrase), "patron", ("atelier", "sans", []))
            exclus = [poser("d", doc(phrase, "https://code.claude.com/docs/en/changelog")), poser("e", doc("Fixed MCP_PORT not being read when set to 25565.")),
                      poser("f", doc(phrase, "https://a.example/p")), poser("g", doc("The server listens on a port.")), poser("h", doc(phrase), "ami"),
                      poser("i", doc(phrase), "patron", ("ami", "contre", [doc("The default MCP_PORT is 39999.", "https://b.example/q")]))]
            petit = poser("j", doc(phrase))
            c.db.execute("INSERT INTO avis_modele VALUES(?, 'patron', 1)", (petit,))
            assert c.relire("atelier", [], "fort") == []  # réglage « proprietaire » absent : rien à relire
            assert c.proprietaire("patron", True)
            lot = c.relire("atelier", [], "fort")
            assert [x["id"] for x in lot] == [bon, partiel, deja_vu] and lot[0]["citation"] == phrase and not {x["id"] for x in lot} & {*exclus, petit}
            assert c.relire("patron", [], "fort") == [] == c.relire("atelier", [], "petit")  # jamais son propre fait, jamais le petit modèle
            etat = lambda t: etat13(c, t)  # noqa: E731
            rep = lambda x, tout, **k: {"id": x["id"], "preuve": x["preuve"], "tout": tout, **k}  # noqa: E731
            c.relire("patron", [rep(lot[0], True)], "fort")
            c.relire("atelier", [rep(lot[0], True)], "petit")
            c.relire("atelier", [rep(lot[0], True, preuve="autre"), {"id": exclus[0], "preuve": "", "tout": True}, rep(lot[0], "oui")], "fort")
            assert etat(bon) == "a_faire" and not c.db.execute("SELECT 1 FROM relectures").fetchone()
            assert c.relire("atelier", [rep(lot[0], True), rep(lot[1], False), rep(lot[2], True)], "fort") == []
            assert [etat(t) for t in (bon, partiel, deja_vu)] == ["valide", "a_faire", "valide"] and all(etat(t) == "a_faire" for t in (*exclus, petit))
            fin = json.loads(c.db.execute("SELECT resultat FROM taches WHERE id=?", (bon,)).fetchone()[0])
            assert fin["statut"] == "verifie" and fin["preuve"] == doc("")[0], fin
            c.relire("ami", [rep(lot[1], True)], "fort")
            assert etat(partiel) == "a_faire" and c.rejuger() == 0  # déjà relu « pas tout » : aucun autre PC n'est essayé jusqu'à un « oui »
            c.db.execute("UPDATE volontaires SET actif=0 WHERE nom='atelier'")
            assert c.juger(c.avis(bon), json.loads(c.db.execute("SELECT fait FROM taches WHERE id=?", (bon,)).fetchone()[0])) == "a_faire"  # clé retirée : sa relecture ne compte plus
            c.db.execute("UPDATE volontaires SET actif=1 WHERE nom='atelier'")
            relu = lambda nom, profil="complet": c.etat_membre(nom, profil)["a_relire"]  # noqa: E731
            assert not relu("atelier") and poser("k", doc(phrase), "patron", ("atelier", "sans", []))
            assert not relu("atelier")  # il a encore une vérification à faire : pas besoin de le dire
            c.db.execute("INSERT INTO avis SELECT id, 'atelier', 'sans', '[]', '', 1 FROM taches WHERE id NOT IN (SELECT tache FROM avis WHERE volontaire='atelier')")
            c.lots_relire.clear()
            c.inviter("verif", "verifier")
            c.db.execute("INSERT INTO avis SELECT id, 'verif', 'sans', '[]', '', 1 FROM taches")
            assert relu("atelier") and not relu("atelier", "potato") and not relu(membre) and not relu("patron") and not relu("verif")
            pris = c.relire("atelier", [], "fort")
            assert pris and not relu("atelier")  # lot pris, rien rendu : on n'en reparle pas avant une heure
            c.lots_relire["atelier"] -= RELECTURE_ATTENTE_S
            assert relu("atelier")
            for t in ("Bug fixes: MCP_PORT set to 25565 was ignored.", "This release fixes MCP_PORT 25565.", "• Fixed MCP_PORT 25565", "Corrigé : MCP_PORT 25565"):
                assert CORRIGE.search(t), t
            assert not CORRIGE.search("The prefix of MCP_PORT is resolved at start.")
        finally:
            c.db.close()


def test_preuves_en_attente():
    """Une clé de confiance envoie plus de 20 faits d'un coup ; une clé inscrite toute seule reste à 20, et la confiance a aussi un plafond."""
    import tempfile
    fait = lambda i: (lambda t, u: {"id": f"p{i}", "texte": t, "type": "astuce", "source": {"url": u}, "preuves": [{"url": u, "citation": t}]})(f"La commande /essai{i} règle la limite du serveur à {i} joueurs.", f"https://minecraft.wiki/w/Page_{i}")  # noqa: E731
    avant, groupe, places = globals()["PREUVES_ATTENTE_CONFIANCE"], globals()["PROPOSITIONS_GROUPE_MAX"], globals()["PROPOSITIONS_EN_ATTENTE_MAX"]
    with tempfile.TemporaryDirectory() as d:
        c = Chef(d)
        try:
            c.inviter("patron", "tout")
            intrus = c.qui(c.inscrire("198.51.100.7"))
            envoi = lambda nom, n0, n: (lambda r: (c.proposer(nom, [fait(i) for i in range(n0, n0 + n)], r), r.count("ajoute"), r.count("quota"))[1:])([])  # noqa: E731
            assert envoi("patron", 0, 60) == (60, 0)
            assert envoi(intrus, 100, 30) == (PREUVES_ATTENTE_MEMBRE, 30 - PREUVES_ATTENTE_MEMBRE)
            globals()["PREUVES_ATTENTE_CONFIANCE"] = 70
            assert envoi("patron", 200, 30) == (10, 20)
            # machine du propriétaire, réseau déjà plein : elle envoie encore, une autre clé du même réseau non ; retirée de l'équipe, elle retrouve les limites
            globals()["PREUVES_ATTENTE_CONFIANCE"], globals()["PROPOSITIONS_GROUPE_MAX"] = avant, 20
            maison = c.qui(c.inscrire("198.51.100.8"))
            assert envoi(maison, 300, 5) == (0, 5) and c.equipe(maison, True)
            assert envoi(maison, 300, 100) == (100, 0) and envoi(maison, 400, 30) == (30, 0) and envoi(intrus, 500, 5) == (0, 5)
            voisin = c.qui(c.inscrire("198.51.100.9"))  # les 130 faits de la maison ne prennent la place de personne : seuls les 20 de l'intrus comptent
            globals()["PROPOSITIONS_GROUPE_MAX"], globals()["PROPOSITIONS_EN_ATTENTE_MAX"] = 22, 100  # 130 faits de la maison : la file des membres n'est pas pleine pour autant
            assert envoi(voisin, 550, 5) == (2, 3)
            c.db.execute("UPDATE proposes SET jour=? WHERE auteur=?", (time.strftime("%Y-%m-%d", time.gmtime(time.time() - 10 * 86400)), voisin))
            assert c.expirer() == 0  # ni « pleine » : leurs faits ne s'effacent pas au bout de 7 jours à cause d'elle
            globals()["PROPOSITIONS_EN_ATTENTE_MAX"] = 22
            assert c.expirer() == 2  # vraiment pleine de faits de membres : l'expiration rapide joue toujours
            assert envoi(maison, 600, PROPOSES_PAR_JOUR) == (PROPOSES_PAR_JOUR - 130, 130)
            c.db.executemany("INSERT INTO refus(tache, volontaire, raison, quand) VALUES(?, ?, 'essai', 1)", [(i, maison) for i in range(REFUS_MAX)])
            assert c.de_l_equipe(maison)
            c.ecarter_si_tricheur(c.db, maison)
            assert not c.de_l_equipe(maison) and envoi(maison, 1000, 5) == (0, 5)
        finally:
            globals()["PREUVES_ATTENTE_CONFIANCE"], globals()["PROPOSITIONS_GROUPE_MAX"], globals()["PROPOSITIONS_EN_ATTENTE_MAX"] = avant, groupe, places
            c.db.close()


def _avis_confiance(c, t, chiffre):
    """Essai : deux clés de confiance (bob, zoe) donnent leur « pour » avec une preuve de page chacune (deux sites officiels, phrases à elles) : un fait qui tient aux règles d'aujourd'hui."""
    for nom, url in (("bob", "https://minecraft.wiki/w/b"), ("zoe", "https://geysermc.org/b")):
        c.inviter(nom)
        c.db.execute("INSERT OR REPLACE INTO avis VALUES(?, ?, 'pour', ?, '', 3)", (t, nom, json.dumps([[url, "officielle", f"Citation : « Documentation : le port {chiffre} du relais. »"]])))


def etat13(c, t):
    return c.db.execute("SELECT etat FROM taches WHERE id=?", (t,)).fetchone()[0]


def test_audit11():
    """Onzième et douzième audits de la 0.9.0 : sites connus seulement (défense en profondeur), texte = citation prouvée sans contexte local, place yt-dlp de la confiance, quota du jour
    débité après admission, lecture bornée au temps restant, aucun fait sans source, fraude à 3 sites aussi dans /reponse, commande de restauration du journal documentée."""
    import tempfile
    from unittest import mock
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    reglages = {k: globals()[k] for k in ("SOURCES_PAR_JOUR", "lire_page_source", "lire_page_source_confiance", "_lire")}
    ph = lambda n: f"Le port du relais est {32000 + n} partout."  # noqa: E731
    fait = lambda n, **k: {"texte": f"Le port du relais est {32000 + n}.", "type": "astuce", **k}  # noqa: E731
    wiki = "https://minecraft.wiki/w/Serveur"
    try:
        c.inviter("ana")
        m = c.qui(c.inscrire("198.51.100.30"))
        # 1 : seuls les sites publics connus : /proposer (membre ou invitation) et /source_publique refusent le reste, sans aucune lecture réseau
        inconnu = "https://wiki.entreprise-privee.example/clients/projet-secret"
        prive = lambda n: fait(n, preuves=[{"url": inconnu, "citation": ph(n)}], source={"url": inconnu})  # noqa: E731
        for nom in ("ana", m):
            r = []
            assert c.proposer(nom, [prive(1), fait(2, preuves=[{"url": wiki, "citation": ph(2)}], source={"url": inconnu}), fait(3, preuves=[{"url": inconnu, "citation": ph(3)}], source={"url": wiki})], r) == 0
            assert r == ["refuse"] * 3
        lues = []
        pub, ret = c.source_publique([{"url": inconnu, "empreinte": C.empreinte_passage(ph(1)), "longueur": len(C.passage_normal(ph(1)))}], lambda u, apres: lues.append(u), None, 1000.0)
        assert (pub, ret) == ([], []) and lues == []  # refus sûr, aucune lecture
        # 2 : seul le texte de la citation prouvée est accepté ; le contexte local (sujet, thème, but, catégorie…) est refusé
        bonne = {"preuves": [{"url": wiki, "citation": ph(10)}], "source": {"url": wiki}}
        r = []
        assert c.proposer(m, [fait(10, **bonne), {**fait(10, **bonne), "id": "i1"}, fait(11, **bonne) | {"sujet": "Mon projet"}, fait(12, **bonne) | {"but": "mon projet"}, fait(13, **bonne) | {"theme": "perso"},
                              fait(14, **bonne) | {"categorie": "x"}, {"texte": "Le port du relais chez mon client Zorglub est 32010.", "type": "astuce", **bonne}], r) == 1
        assert r == ["ajoute", "doublon", "refuse", "refuse", "refuse", "refuse", "refuse"], r  # le dernier : texte qui n'est pas un morceau de la citation
        assert c.proposer("ana", [{"texte": "Le port du relais", "type": "astuce", **{"preuves": [{"url": wiki, "citation": ph(20)}], "source": {"url": wiki}}}]) == 1  # un morceau de la citation : accepté
        # 3 : aucun fait diffusé sans source (invitations comprises) ; migration comprise
        r = []
        assert c.proposer("ana", [fait(30), fait(31, source={"url": "https://youtu.be/pubpubpub01"})], r) == 1 and r == ["refuse", "ajoute"]
        c.importer([fait(32)])
        t = c.db.execute("SELECT MAX(id) FROM taches").fetchone()[0]
        c.db.execute("INSERT INTO proposes VALUES(?, 'ana', '2026-12-18')", (t,))
        c.db.execute("DELETE FROM meta WHERE cle='relecture_toutes'")
        c.db.close()
        c = Chef(d.name)
        assert c.db.execute("SELECT etat, fait FROM taches WHERE id=?", (t,)).fetchone()["etat"] == "refuse"
        # yt-dlp : une place réservée à la confiance ; les membres ne la prennent jamais
        with mock.patch.dict(os.environ, {"ARGOVEIL_YTDLP": str(Path(__file__))}), mock.patch.object(subprocess, "run") as run:
            run.return_value = mock.Mock(returncode=0, stdout="public\n")
            pris = [_YTDLP[True].acquire(blocking=False) for _ in range(YTDLP_MAX - 1)]  # la place des membres est prise
            try:
                assert disponibilite_video("https://youtu.be/xxxxxxxxxxx", 0.05) is None and disponibilite_video("https://youtu.be/xxxxxxxxxxx", 2, confiance=True) == "public"
            finally:
                [_YTDLP[True].release() for x in pris if x]
        # lecture web bornée au temps restant de l'appel
        durees = []
        globals()["_lire"] = lambda url, lecture: durees.append(lecture.duree) or "Accueil. " + ph(1)
        lire_page("https://minecraft.wiki/w/X", membre="source", duree=1.5)
        lire_page("https://minecraft.wiki/w/X", membre="source")
        assert durees == [1.5, PAGE_DUREE_MEMBRES_S]
        globals()["_lire"] = reglages["_lire"]
        vues = []
        globals()["lire_page_source"] = lambda u, apres=None, duree=None: vues.append(duree) or apres("Accueil. " + ph(1))
        c.source_publique([{"url": wiki, "empreinte": C.empreinte_passage(ph(1)), "longueur": len(C.passage_normal(ph(1)))}], None, None, 2000.0)
        assert 0 < vues[0] <= SOURCE_BUDGET_S
        # le quota du jour n'est débité qu'une fois l'appel admis
        s = serveur(c, "127.0.0.1", 0)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        cle_m = c.inscrire("203.0.113.40")
        globals()["lire_page_source"] = lambda u, apres=None, duree=None: apres("Accueil. " + ph(1))
        globals()["SOURCES_PAR_JOUR"] = 2

        def appel(cle, corps):
            h = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=20)
            h.request("POST", "/source_publique", json.dumps(corps).encode(), {"Authorization": "Bearer " + cle})
            r = h.getresponse()
            res = (r.status, json.loads(r.read() or b"{}"))
            h.close()
            return res
        deux = {"pages": [{"url": wiki, "empreinte": C.empreinte_passage(ph(1)), "longueur": len(C.passage_normal(ph(1)))}] * 2}
        try:
            pris = [_SOURCES_APPELS[True].acquire(blocking=False) for _ in range(SOURCES_APPELS[True])]
            try:
                assert appel(cle_m, deux)[0] == 429 and appel(cle_m, deux)[0] == 429  # route pleine : refus qui ne coûte rien sur le quota
            finally:
                [_SOURCES_APPELS[True].release() for x in pris if x]
            assert appel(cle_m, deux)[0] == 200 and appel(cle_m, deux)[0] == 429  # le quota (2) n'a été débité que par l'appel admis
        finally:
            s.shutdown()
            s.server_close()
            globals().update(reglages)
        # fraude et /reponse : une citation absente d'une page lue est un simple refus ; la clé n'est écartée qu'avec 3 sites différents
        actif = lambda nom: c.db.execute("SELECT actif FROM volontaires WHERE nom=?", (nom,)).fetchone()[0]  # noqa: E731
        m_meme, m_trois = c.qui(c.inscrire("198.18.9.1")), c.qui(c.inscrire("198.19.9.1"))
        for nom, sites in ((m_meme, ["https://minecraft.wiki/w/%d"] * 3), (m_trois, ["https://minecraft.wiki/w/%d", "https://docs.papermc.io/%d", "https://geysermc.org/%d"])):
            for i, modele in enumerate(sites):
                n, url = 60 + i + (10 if nom == m_trois else 0), modele % i
                c.proposer(nom, [fait(n, preuves=[{"url": url, "citation": ph(n)}], source={"url": url})])
                assert c.relire_source(lambda u: ph(n), video=lambda u: "public", file="membres") and c.controler_une(lambda u: "La page a changé : plus rien de cette phrase.")  # relue bonne, puis modifiée
                if i < 2:
                    assert actif(nom) == 1
        assert actif(m_meme) == 1 and actif(m_trois) == 0
        # la commande de restauration du journal des votes : vrais chemins et compte du service
        readme = (Path(__file__).parent / "vps" / "README.md").read_text(encoding="utf-8")
        assert ("sudo -u argoveil-site env SITE_ETAT=/var/lib/argoveil-site/etat SITE_SORTIE=/var/lib/argoveil-echange python3 -I -X utf8 /opt/argoveil/site_commune/site/web.py journal-nouveau" in readme
                and "systemctl stop argoveil-site" in readme)
    finally:
        globals().update(reglages)
        c.db.close()
        d.cleanup()


def test_audit2():
    """Second audit de la 0.9.0 : avis du site à part, secret de Caddy, réserves de débit, file des preuves, 30 jours, rôles, lots de votes, génération."""
    import tempfile
    off, phrase = "https://minecraft.wiki/w/a", "Le port par défaut est 25565 partout."
    fait = {"texte": "Le port par défaut est 25565.", "type": "chiffre", **_YT}

    def avis_de(c, nom, url=off, texte=phrase):
        t = c.donner(nom)
        assert t and c.recevoir(nom, t["id"], t["jeton"], lire_reponse({"preuves": [{"url": url, "citation": texte}]})) == "recu" and c.controler_une(lambda u: texte)
        return t["id"]

    def post(s, chemin, cle=None, ip="198.51.100.7", secret=None, corps=b"{}"):
        h = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=10)
        h.request("POST", chemin, corps, {"X-Forwarded-For": ip, **({EN_TETE_PROXY: secret} if secret else {}), **({"Authorization": "Bearer " + cle} if cle else {})})
        r = h.getresponse()
        r.read()
        h.close()
        return r.status
    # A : les avis du site restent une indication ; ils ne valident ni ne rejettent, même par dizaines, et aucun alias ne les rattache à une clé
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    try:
        [c.inviter(n) for n in ("ana", "bob")]
        c.importer([fait, {**fait, "texte": "Le port du proxy est 25577."}])
        avis_de(c, "ana")
        contre = [{"nom": f"v{i}", "id": "C1", "sens": "contre"} for i in range(60)]
        assert (c.votes_site(contre), c.votes_site(contre), c.votes_site(contre)) == (30, 30, 0)  # 30 nouveaux votants au plus par lecture
        assert c.etat()["taches"]["equipe"] == 0 and [a["volontaire"] for a in c.avis(1)] == ["ana"] and c.indication_site(1) == {"pour": 0, "contre": 60}
        assert c.votes_site([{"nom": "ana", "id": "C1", "sens": "pour"}]) == 1 and [a["volontaire"] for a in c.avis(1)] == ["ana"]  # même nom qu'une invitation : aucun lien
        avis_de(c, "bob", "https://geysermc.org/a")  # une autre source officielle : deux preuves indépendantes
        assert c.db.execute("SELECT etat FROM taches WHERE id=1").fetchone()[0] == "valide"  # 60 « C'est faux » n'ont rien bloqué
        c.votes_site([{"nom": f"p{i}", "id": "C2", "sens": "pour"} for i in range(30)])
        assert c.db.execute("SELECT etat FROM taches WHERE id=2").fetchone()[0] == "a_faire" and not c.db.execute("SELECT 1 FROM avis WHERE tache=2").fetchone()
        assert not c.db.execute("SELECT 1 FROM volontaires WHERE nom LIKE 'site-%' OR nom LIKE 'v%' OR nom LIKE 'p%'").fetchone()
        # lots de votes : lignes mal formées une par une, JSON trop imbriqué compris ; l'accusé ne dépend que des lignes numérotées
        f, accuse = Path(d.name) / "votes.jsonl", Path(d.name) / "accuse.json"
        lignes = [json.dumps({"seq": 5, "nom": "lea", "id": "C2", "sens": "pour"}), "{pas du json", "[" * 200000, json.dumps(["x"]), json.dumps({"seq": 9, "nom": 1, "id": "C2", "sens": "pour"}),
                  json.dumps({"seq": 7, "nom": "zoe", "id": "C2", "sens": "contre"}), json.dumps({"seq": 2 ** 70, "nom": "x", "id": "C2", "sens": "pour"})]
        f.write_text("\n".join(lignes), encoding="utf-8")
        votes = lire_votes(f)
        assert len(votes) == 5 and dernier_seq(votes) == 9 and c.votes_site(votes) == 3  # la ligne à seq géant est un vote valable, mais ne compte pas pour l accusé
        main([d.name, "votes", str(f), str(accuse)])
        assert json.loads(accuse.read_text(encoding="utf-8")) == {"seq": 9}
        f.write_text("", encoding="utf-8")
        main([d.name, "votes", str(f), str(accuse)])
        main([d.name, "votes", str(Path(d.name) / "absent.jsonl"), str(accuse)])
        main([d.name, "votes", d.name, str(accuse)])  # un dossier au lieu d'un fichier : ignoré, sans erreur
        assert json.loads(accuse.read_text(encoding="utf-8")) == {"seq": 9}  # rien de nouveau : l'accusé ne recule pas
        f.write_text(json.dumps({"seq": 12, "journal": "abc123", "nom": "lea", "id": "C2", "sens": "pour"}) + "\n", encoding="utf-8")
        main([d.name, "votes", str(f), str(accuse)])
        assert json.loads(accuse.read_text(encoding="utf-8")) == {"seq": 12, "journal": "abc123"}  # l'accusé reprend l'identifiant du journal du site : un autre journal n'est jamais couvert
        globals()["VOTES_OCTETS_MAX"] = 200
        try:
            f.write_text("".join(json.dumps({"seq": i + 1, "nom": "lea", "id": "C2", "sens": "pour"}) + "\n" for i in range(10)), encoding="utf-8")
            assert 0 < len(lire_votes(f)) < 5  # fichier trop gros : le début est lu, la ligne coupée est laissée
        finally:
            globals()["VOTES_OCTETS_MAX"] = 8_000_000
        # anciens avis « site-NOM » (avant l'audit) : repris à part, leurs volontaires disparaissent, le fait est rejugé sans eux
        c.db.execute("INSERT INTO volontaires(nom, empreinte, role) VALUES('site-lea', 'x', 'verifier')")
        c.db.execute("INSERT INTO avis VALUES(2, 'site-lea', 'contre', '[]', ?, 1)", (NOTE_VOTE_SITE,))
        avis_de(c, "ana", off, "Le port du proxy est 25577 partout.")
        assert sorted(a["sens"] for a in c.avis(2)) == ["contre", "pour"]
        c.db.execute("UPDATE taches SET etat='equipe' WHERE id=2")
        c.db.execute("DELETE FROM meta WHERE cle='votes_site_migres'")  # une base d'avant le marqueur
        c.db.close()
        c = Chef(d.name)
        assert not c.db.execute("SELECT 1 FROM volontaires WHERE nom='site-lea'").fetchone() and [a["volontaire"] for a in c.avis(2)] == ["ana"]
        assert c.db.execute("SELECT sens FROM votes_site WHERE nom='lea' AND tache=2").fetchone()[0] in ("pour", "contre")
        assert c.db.execute("SELECT etat FROM taches WHERE id=2").fetchone()[0] == "a_faire"
        # I : identifiant du curseur de publication
        g = c.generation()
        assert len(g) == 16 and main([d.name, "generation"]) is None
        c.db.close()
        c = Chef(d.name)
        assert c.generation() == g  # gardé dans la base
        n = c.nouvelle_generation()
        assert n != g and c.generation() == n and main([d.name, "generation", "nouvelle"]) is None and c.generation() != n
        # base remplacée par une copie plus ancienne (numéro maximal en recul par rapport à pub_vu.txt) : la génération change toute seule
        c.noter_pub_vu(c.db.execute("SELECT MAX(pub) FROM taches").fetchone()[0])
        assert (Path(d.name) / "pub_vu.txt").read_text(encoding="utf-8") == "1"
        avant = c.generation()
        c.db.execute("UPDATE taches SET etat='a_faire', pub=NULL")
        c.db.close()
        c = Chef(d.name)
        assert c.generation() != avant and (Path(d.name) / "pub_vu.txt").read_text(encoding="utf-8") == "0"
        c.db.close()
        c = Chef(d.name)
        g = c.generation()
        c.db.close()
        assert Chef(d.name).generation() == g  # puis stable
    finally:
        d.cleanup()
    # C : l'adresse n'est crue que si Caddy prouve que c'est lui ; sinon 127.0.0.1, sans privilège, un seul groupe pour tous
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    secret = "secret-de-caddy-pour-les-essais-0123456789"
    s = serveur(c, "127.0.0.1", 0, secret.encode())
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        assert [post(s, "/inscrire", ip=f"198.51.100.{i}", secret=secret) for i in (1, 1, 1, 2)] == [200] * 4  # adresses différentes, groupes différents
        assert post(s, "/inscrire", ip="198.51.100.1", secret=secret) == 429
        assert [post(s, "/inscrire", ip=f"203.0.113.{i}") for i in range(4)] == [200, 200, 200, 429]  # sans l'en-tête : tous « 127.0.0.1 »
        assert [post(s, "/inscrire", ip=f"203.0.114.{i}", secret="faux" * 10) for i in range(2)] == [429] * 2  # mauvais secret, même longueur d'ordre : pareil
        assert post(s, "/inscrire", ip="203.0.115.1", secret=secret[:-1] + "!") == 429  # presque juste : refusé
        groupes = [r[0] for r in c.db.execute("SELECT groupe FROM inscrits")]
        assert len(set(groupes)) == 2 and groupes.count(hmac.new(c.sel, groupe_adresse("127.0.0.1").encode(), hashlib.sha256).hexdigest()) == 3  # les 3 « sans en-tête » : un seul groupe
    finally:
        s.shutdown()
        s.server_close()
    s = serveur(c, "127.0.0.1", 0)  # pas de secret configuré : X-Forwarded-For n'est jamais cru, même avec un en-tête
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        assert post(s, "/inscrire", ip="192.0.2.77", secret=secret) == 429  # 127.0.0.1 a déjà ses trois inscriptions du jour
    finally:
        s.shutdown()
        s.server_close()
        c.db.close()
        d.cleanup()
    vrai = os.environ.get("ARGOVEIL_PROXY_SECRET")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as dd:
        fs = Path(dd) / "secret"
        try:
            os.environ.pop("ARGOVEIL_PROXY_SECRET", None)
            assert secret_proxy_depuis_env() is None
            fs.write_text("x" * 40 + "\n", encoding="utf-8")
            os.environ["ARGOVEIL_PROXY_SECRET"] = str(fs)
            assert secret_proxy_depuis_env() == b"x" * 40
            fs.write_text("court", encoding="utf-8")
            try:
                secret_proxy_depuis_env()
                raise AssertionError("secret trop court accepté")
            except SystemExit:
                pass
            os.environ["ARGOVEIL_PROXY_SECRET"] = str(Path(dd) / "absent")
            try:
                secret_proxy_depuis_env()
                raise AssertionError("secret absent accepté")
            except OSError:
                pass
        finally:
            os.environ.pop("ARGOVEIL_PROXY_SECRET", None)
            if vrai:
                os.environ["ARGOVEIL_PROXY_SECRET"] = vrai
    # /proposer : « id » posé par le PC, renvoyé dans « ids » (même ordre que « resultats ») ; invalide : ignoré
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    try:
        c.inviter("ana")
        r, ids = [], []
        faits = [{**fait, "texte": f"Réglage {i} à 25565.", "id": x} for i, x in enumerate(("a1b2:c3", "x" * 65, "avec espace", 12, None, "doublon"))]
        faits += [{**faits[0], "id": "dup-1"}, "pas un fait", {**fait, "texte": "Écris à moi" + "@exemple.fr.", "id": "prive"}]
        assert c.proposer("ana", faits, r, ids) == 6
        assert r == ["ajoute"] * 6 + ["doublon", "refuse", "refuse"] and ids == ["a1b2:c3", None, None, None, None, "doublon", "dup-1", None, "prive"]
        (Path(d.name) / "limites.json").write_text('{"ana": 1}', encoding="utf-8")
        r, ids = [], []
        assert c.proposer("ana", [{**fait, "texte": "Autre 1.", "id": "q1"}], r, ids) == 0 and r == ["quota"] and ids == ["q1"]  # repart plus tard : le PC le garde (résultat « quota »)
        cle = c.inviter("zoe")
        s = serveur(c, "127.0.0.1", 0)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            h = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=10)
            h.request("POST", "/proposer", json.dumps({"faits": [{**fait, "texte": "Via le réseau 25565.", "id": "net-1"}, {**fait, "texte": "Sans id 25565."}]}).encode(),
                      {"Authorization": "Bearer " + cle})
            rep = json.loads(h.getresponse().read())
            h.close()
            assert rep == {"ajoutes": 2, "resultats": ["ajoute", "ajoute"], "ids": ["net-1", None]}, rep
        finally:
            s.shutdown()
            s.server_close()
    finally:
        c.db.close()
        d.cleanup()
    # D : plafonds « pour tout le monde » réservés aux clés inscrites ; les clés de confiance ont leur réserve ; file des preuves prioritaire
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    anciens = {k: globals()[k] for k in ("TOUTES_PAR_MINUTE", "TOUTES_CONFIANCE_PAR_MINUTE", "VALIDEE_PAR_MINUTE", "VALIDEE_CONFIANCE_PAR_MINUTE")}
    globals().update(TOUTES_PAR_MINUTE=4, TOUTES_CONFIANCE_PAR_MINUTE=3, VALIDEE_PAR_MINUTE=2, VALIDEE_CONFIANCE_PAR_MINUTE=2)
    try:
        membres = [c.inscrire(f"198.51.100.{10 * i}") for i in range(1, 7)]
        sec = c.inviter("sec")
        ver = c.inviter("ver")
        s = serveur(c, "127.0.0.1", 0)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            assert [post(s, "/etat", m) for m in membres[:5]] == [200] * 4 + [429]  # le plafond commun des clés inscrites est atteint
            assert [post(s, "/validee", ver, corps=b'{"apres_pub": 0}')] == [200] and post(s, "/etat", ver) == 200 and post(s, "/etat", sec) == 200  # la réserve de confiance est intacte
            assert post(s, "/etat", ver) == 429  # elle a son propre plafond (3 en tout ici)
            assert post(s, "/etat", membres[5]) == 429
            c.db.execute("UPDATE inscrits SET travail_depuis=NULL")
            assert [post(s, "/validee", m, corps=b'{"apres_pub": 0}') for m in membres[:3]] == [429] * 3  # plafond global déjà plein
        finally:
            s.shutdown()
            s.server_close()
        # file des preuves : les clés de confiance d'abord ; une relecture sur QUART va aux clés inscrites
        c.importer([{**fait, "texte": f"Réglage {chr(97 + i)} à 25565."} for i in range(8)])
        mm = c.qui(c.inscrire("203.0.113.5"))
        ids = {}
        for nom in ("sec", mm, "ver"):
            t = c.donner(nom)
            ids[nom] = t["id"]
            assert c.recevoir(nom, t["id"], t["jeton"], lire_reponse({"preuves": [{"url": off, "citation": phrase}]})) == "recu"
        ordre = [c.prochaine_a_controler(time.time())["volontaire"] for _ in range(8)]
        assert ordre.count(mm) == 2 and ordre[QUART - 1] == mm and ordre[2 * QUART - 1] == mm and {x for x in ordre if x != mm} == {"sec", "ver"}
        assert all(ordre[i] != mm for i in (0, 1, 2)) and c.tour  # un tour par groupe dans la file de confiance
        # E : seul un fait proposé UNE FOIS VALIDÉ remet les 30 jours à zéro
        c.db.execute("UPDATE taches SET etat='a_faire', volontaire=NULL, jeton=NULL, reponse=NULL")
        c.db.execute("DELETE FROM avis")
        c.db.execute("UPDATE inscrits SET travail_depuis=?, derniere_aide=NULL WHERE nom=?", (123.0, mm))
        n = c.db.execute("SELECT COUNT(*) FROM taches").fetchone()[0]
        assert c.proposer(mm, [{**fait, "texte": "Le port du relais est 25599.", **_YT}]) == 1
        _rv(c)
        assert tuple(c.db.execute("SELECT travail_depuis, derniere_aide FROM inscrits WHERE nom=?", (mm,)).fetchone()) == (123.0, None)  # proposé : rien
        nouveau = n + 1
        c.db.execute("DELETE FROM avis WHERE tache=?", (nouveau,))  # la preuve de l'auteur n'est pas l'objet de cet essai : seuls comptent les avis de « sec » et « ver »
        phrase2 = "Le port du relais est 25599 partout."
        for nom in ("sec", "ver"):
            t = c.donner(nom, hasard=lambda: 1)
            while t["id"] != nouveau:  # les autres faits sont rendus : seul le fait proposé compte ici
                assert c.rendre(nom, t["id"], t["jeton"])
                c.db.execute("UPDATE taches SET etat='refuse' WHERE id=?", (t["id"],))
                t = c.donner(nom, hasard=lambda: 1)
            c.recevoir(nom, t["id"], t["jeton"], lire_reponse({"preuves": [{"url": off if nom == "sec" else "https://geysermc.org/a", "citation": phrase2}]}))
            assert c.controler_une(lambda url: phrase2)
            assert (c.db.execute("SELECT etat FROM taches WHERE id=?", (nouveau,)).fetchone()[0] == "valide") == (nom == "ver")
            if nom == "sec":
                assert c.db.execute("SELECT travail_depuis FROM inscrits WHERE nom=?", (mm,)).fetchone()[0] == 123.0
        assert c.db.execute("SELECT travail_depuis FROM inscrits WHERE nom=?", (mm,)).fetchone()[0] is None  # validé : remis à zéro
    finally:
        globals().update(anciens)
        c.db.close()
        d.cleanup()


def test_partage():
    import tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # Windows garde parfois chef.sqlite un instant
    c = Chef(d.name)
    for nom in ("ana", "bob"):
        c.inviter(nom)
    pv = lambda t: [{"url": "https://minecraft.wiki/w/Server", "citation": t}]  # noqa: E731
    f = {"texte": "Le port par défaut est 25565.", "type": "chiffre", "source": {"url": "https://youtu.be/vvvvvvvvvv1"}}
    contexte = [{**f, "sujet": "Port"}, {**f, "theme": "minecraft-serveur"}, {**f, "note": "rien"}, {**f, "categorie": "jeux-video"}, {**f, "source": {"video": "v1", "url": "https://youtu.be/vvvvvvvvvv1"}},
                {**f, "source": {"url": "https://youtu.be/vvvvvvvvvv1", "minutage": "00:01"}}]  # le contexte local ne part jamais : refusé
    prives = [{**f, "texte": t, "preuves": pv(t)} for t in ("Écris à moi" + "@exemple.fr.", "Le serveur est en 192." + "168.1.20.", "Dans C:" + "\\Users\\jean\\x.", "Clé ghp_" + "a" * 20)]  # coupés : faux exemples, pas pour la fouille
    r = []
    assert c.proposer("ana", [f, f, "pas un fait", *prives, *contexte], r) == 1 and c.proposer("ana", [f]) == 0
    assert r == ["ajoute", "doublon", "refuse"] + ["refuse"] * 4 + ["refuse"] * 6, r
    t = json.loads(c.db.execute("SELECT fait, source FROM taches").fetchone()["source"])
    assert t == {"url": "https://www.youtube.com/watch?v=vvvvvvvvvv1"}
    assert c.donner("ana") is None and c.donner("bob") is None  # la vidéo de la source attend d'abord le contrôle du chef, même pour une clé de confiance
    _rv(c)
    assert c.donner("ana") is None and c.donner("bob")["fait"]["texte"] == f["texte"]  # jamais son propre fait
    c.db.execute("UPDATE taches SET etat='valide', resultat=?", (json.dumps({"texte": "ok", "statut": "verifie"}),))
    k = Compteur(2)
    assert k.accepte("a", 0) and k.accepte("a", 1) and not k.accepte("a", 2) and k.accepte("b", 2) and k.accepte("a", 61)
    (Path(d.name) / "limites.json").write_text('{"bob": 1, "x": "beaucoup"}', encoding="utf-8")
    assert c.limites() == {"bob": 1}
    r = []
    assert c.proposer("bob", [{**f, "texte": "Un"}, {**f, "texte": "Deux"}], r) == 1 and r == ["ajoute", "quota"] and c.proposer("bob", [{**f, "texte": "Trois"}]) == 0
    c.db.execute("DELETE FROM taches WHERE id IN (SELECT tache FROM proposes WHERE auteur='bob')")
    c.db.execute("DELETE FROM proposes WHERE auteur='bob'")
    v = c.validee_depuis(0)
    assert [x["texte"] for x in v] == ["ok"] and c.validee_depuis(v[-1]["n"]) == []
    assert c.proposer("ana", [{**f, "texte": "Un second fait, pas encore vérifié."}]) == 1
    _rv(c)
    assert c.ranger([{**f, "texte": "Un second fait, pas encore vérifié.", "categorie": "jeux-video"}]) == 1
    s = c.pour_site()
    assert s[1]["categorie"] == "jeux-video"
    c.db.execute("UPDATE taches SET fait=json_remove(fait, '$.categorie'), source='{}' WHERE id=2")
    assert c.pour_site()[1]["categorie"] == "divers" and c.pour_site()[1]["preuve"]  # en attente : sa preuve ne le range pas, sinon il ne ressemblerait plus à un piège
    c.db.execute("UPDATE taches SET source=? WHERE id=2", (json.dumps(s[1]["source"]),))
    c.db.execute("UPDATE taches SET resultat=json_set(resultat, '$.preuve', 'https://docs.papermc.io/paper/x') WHERE id=1")
    assert c.pour_site()[0]["categorie"] == "jeux-video"  # validé : rangé d'après sa preuve
    c.db.execute("UPDATE taches SET resultat=json_remove(resultat, '$.preuve') WHERE id=1")
    assert [(x["id"], x["statut"], x["texte"]) for x in s] == [("C1", "verifie", "ok"), ("C2", "en_attente", "Un second fait, pas encore vérifié.")] and s[1]["preuve"] == "https://minecraft.wiki/w/essai"  # la page de la preuve de l auteur, relue par le chef
    assert c.importer([{**f, "texte": "Un fait importé de chez bob."}], auteur="bob") == 1
    permis = lambda nom: c.db.execute(f"SELECT 1 FROM taches WHERE id=3 AND {PERMIS.format('NOT IN')}", {"nom": nom}).fetchone()  # noqa: E731
    assert not permis("bob") and permis("ana")  # jamais son propre fait importé
    c.db.execute("DELETE FROM taches WHERE id=3")
    c.db.execute("DELETE FROM proposes WHERE tache=3")
    c.db.execute("INSERT INTO pieges VALUES(2)")
    assert [x["statut"] for x in c.pour_site()] == ["verifie", "en_attente"]  # un piège ressemble à n'importe quel fait en attente
    # la preuve de la personne qui partage : relue, elle devient son avis « pour »
    phrase = "Le port par défaut du serveur est 25565."
    g = {**f, "texte": phrase, "preuves": [{"url": "https://minecraft.wiki/w/serveur", "citation": phrase}]}
    assert c.proposer("bob", [g]) == 1 and c.etat()["taches"]["a_relire_source"] == 1 and len(c.pour_site()) == 2  # même une invitation : relue par le chef avant tout, et pas encore sur le site
    assert c.relire_source(lambda url: phrase, video=lambda u: "public") and c.etat()["taches"]["recu"] == 1
    assert c.controler_une(lambda url: phrase) and [(a["volontaire"], a["sens"]) for a in c.avis(3)] == [("bob", "pour")]
    assert c.etat()["taches"]["a_faire"] == 1  # il faut encore une autre personne
    assert [x["preuve"] for x in c.pour_site() if x["id"] == "C3"] == ["https://minecraft.wiki/w/serveur"]  # page relue, montrée sur le site
    c.db.execute("UPDATE taches SET etat='a_faire' WHERE id=1")
    c.db.execute("DELETE FROM avis WHERE tache=1")  # fait ancien : l'avis de l'auteur n'est pas encore donné
    vieux = [{**f, "preuves": [{"url": "https://minecraft.wiki/w/a", "citation": "rien"}]}]
    assert c.preuves_auteur("bob", vieux) == 0 and c.preuves_auteur("ana", [{**vieux[0], "preuves": []}]) == 0
    assert c.preuves_auteur("ana", vieux) == 1 and c.controler_une(lambda url: "page sans la phrase")
    assert c.db.execute("SELECT count(*) FROM refus WHERE volontaire='ana'").fetchone()[0] == 1  # preuve fausse : refusée, le fait reste à faire
    # avis à la main sur le site : une indication à part, jamais un avis du chef (voir aussi test_votes_site)
    votes = [{"nom": "moi", "id": "C3", "sens": "pour"}, {"nom": "lea", "id": "C3", "sens": "pour"}, {"nom": "lea", "id": "C3", "sens": "pour"},
             {"nom": "lea", "id": "C1", "sens": "piraté"}, {"nom": "lea", "id": "X1", "sens": "pour"}, {"nom": "lea", "id": "C2", "sens": "pour"}]  # C2 est un piège
    assert c.votes_site(votes) == 2 and c.votes_site(votes) == 0
    assert c.db.execute("SELECT etat FROM taches WHERE id=3").fetchone()[0] == "a_faire" and [a["volontaire"] for a in c.avis(3)] == ["bob"]
    assert not c.db.execute("SELECT 1 FROM volontaires WHERE nom IN ('moi', 'lea') OR nom LIKE 'site-%'").fetchone()  # aucun votant du site n'est un volontaire
    assert c.indication_site(3) == {"pour": 2, "contre": 0} and c.indication_site(2) == {"pour": 0, "contre": 0}
    assert c.votes_site([{"nom": "lea", "id": "C3", "sens": "contre"}]) == 1 and c.indication_site(3) == {"pour": 1, "contre": 1}  # changer d'avis remplace
    c.db.execute("UPDATE taches SET etat='equipe' WHERE id=3")
    assert c.a_trancher()[0]["indication_du_site"] == {"pour": 1, "contre": 1} and "volontaire" not in json.dumps(c.a_trancher()[0]["indication_du_site"])
    assert decider([{"sens": "pour", "confs": [["https://a.org", "officielle", ""]]}, {"sens": "pour", "confs": [["https://b.org", "autre", ""]]}]) == "valide"
    assert decider([{"sens": "pour", "confs": []}, {"sens": "pour", "confs": []}, {"sens": "pour", "confs": []}]) == "a_faire"  # trois « juste » sans preuve
    r = _Redir()
    try:
        r.redirect_request(urllib.request.Request("https://minecraft.wiki/w/a"), None, 302, "", {}, "https://pirate.example/b")
        raise AssertionError("redirection vers un autre site acceptée")
    except urllib.error.HTTPError:
        pass
    c.db.close()
    d.cleanup()


def test_profil():
    import tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    vieille = sqlite3.connect(Path(d.name) / "chef.sqlite")  # base d'avant 0.9.0 : pas de colonne « besoin »
    vieille.executescript(SCHEMA.replace(",\n  besoin TEXT NOT NULL DEFAULT 'texte')", ")"))
    vieille.execute("INSERT INTO taches(cle, fait, source) VALUES('k0', '{}', '{}')")
    vieille.commit()
    vieille.close()
    c = Chef(d.name)
    cle = c.inviter("pat")
    try:
        assert c.db.execute("SELECT besoin FROM taches").fetchone()[0] == "texte"
        c.db.execute("UPDATE taches SET etat='valide'")
        c.db.execute("INSERT INTO taches(cle, fait, source, besoin) VALUES('k1', '{}', '{}', 'video')")
        assert c.pour("pat", "potato") == 0 and c.donner("pat", profil="potato") is None  # une tâche vidéo : pas pour un potato
        assert c.pour("pat") == 1 and c.donner("pat")["id"] == 2
        c.rendre("pat", 2, c.db.execute("SELECT jeton FROM taches WHERE id=2").fetchone()[0])
        c.db.execute("INSERT INTO taches(cle, fait, source) VALUES('k2', '{}', '{}')")
        assert c.donner("pat", profil="potato")["id"] == 3
        s = serveur(c, "127.0.0.1", 0)
        threading.Thread(target=s.serve_forever, daemon=True).start()

        def poster(chemin, corps):
            h = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=10)
            h.request("POST", chemin, json.dumps(corps).encode(), {"Authorization": "Bearer " + cle})
            r = h.getresponse()
            r.read()
            h.close()
            return r.status
        assert [poster("/etat", x) for x in ({}, {"profil": "potato"}, {"profil": "complet"}, {"profil": "gpu"})] == [200, 200, 200, 400]
        assert [poster("/tache", x) for x in ({}, {"profil": "potato"}, {"profil": 1})] == [200, 200, 400]
        s.shutdown()
        s.server_close()
    finally:
        c.db.close()
        d.cleanup()


def test_petit_modele():
    """Le chef sait quel modèle a donné l'avis : annoncé (« petit » / « fort »), sinon d'après le profil pris à /tache (vieux PC : rien annoncé)."""
    import tempfile
    assert [lire_reponse({"preuves": [], "modele": m}).get("modele") for m in ("petit", "fort", "gros", None, 3)] == ["petit", "fort", None, None, None]
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    try:
        for nom in "abcde":
            c.inviter(nom)
        for i in range(6):
            c.db.execute("INSERT INTO taches(cle, fait, source) VALUES(?, '{}', '{}')", (f"k{i}",))
        vide = {"preuves": [], "preuves_contre": [], "conflit": False, "code": "introuvable"}

        def petit(nom, profil, modele):
            if profil:
                c.noter_profil(nom, profil)  # ce que /etat et /tache enregistrent
            t = c.donner(nom, profil=profil or "complet")
            assert c.recevoir(nom, t["id"], t["jeton"], {**vide, "modele": modele}) == "recu"
            return json.loads(c.db.execute("SELECT reponse FROM taches WHERE id=?", (t["id"],)).fetchone()[0])["petit"]
        assert petit("a", "potato", "petit") is True  # PC léger récent
        assert petit("b", "complet", None) is False  # vieux PC à carte graphique : fort
        assert petit("c", "potato", None) is True  # vieux PC léger (4B ou ChatGPT, on ne peut pas savoir) : petit, le plus prudent
        assert petit("d", "potato", "fort") is False  # ChatGPT seul récent : fort
        assert petit("e", "complet", "petit") is True  # il annonce petit : on le croit
        # phrase exacte de la doc de l'éditeur : suffit pour tout le monde, même membre ou petit modèle ; ni wiki, ni GitHub, ni forum, ni phrase reformulée, ni contradiction prouvée
        exact = {"texte": "Pour ce serveur, ajoutez un timeout de 1000 au moins."}
        def seul(url, cite="Par serveur. " + exact["texte"], fait_=exact, vue=True, **k):  # noqa: B008
            conf = [url, "autre", f"Citation : « {cite} »"]
            return c.juger([{"sens": "pour", "confs": [conf], "confiance": True, "groupe": "g", "auteur": True, "proprio": False, "petit": True, "entieres": {empreinte_preuve(conf)} if vue else set(), **k}], fait_)
        assert seul("https://code.claude.com/docs/fr/mcp") == seul("https://code.claude.com/docs/en/plugins/mods") == seul("https://docs.papermc.io/paper/x", confiance=False) == "valide"
        assert seul("https://docs.blender.org/..%2Fautre/x") == "a_faire"
        assert seul("https://help.autodesk.com/cloudhelp/2027/ENU/Maya-X/files/GUID-1.htm") == "valide" and seul("https://help.autodesk.com/view/MAYAUL/2027/ENU/?caas=caas/discussion/1.html") == "a_faire"
        assert seul("https://code.claude.com/docs/fr/mcp", vue=False) == "a_faire" == seul("https://code.claude.com/docs/fr/mcp", confiance=False, vue=False)  # phrase entière, vue par ce serveur, pour tous
        page = Page("x")
        page.html = ("<h1>Titre</h1><p>You should never\ncall os.remove on the data.<br>Ouvrez le <b>port\n25565</b>. Le reste, e.g. open port 25575. Do not edit server.properties now. Set the port\nto one, unless told.</p>"
                     "<p>Never do this:</p><ul><li>open every port</li></ul><p>Do not do any of these.</p><ul><li>close the case</li></ul><p>Faites ceci :</p><ul><li><p>fermez le port</p></li></ul><table><tr><td><p>a</p></td><td>never b</td></tr></table>"
                     "<h2>What not to do</h2><p>Share your key.</p><h2>Suite</h2><pre>un\ndeux</pre>")
        oui = ("You should never call os.remove on the data.", "Ouvrez le port 25565", "fermez le port", "a | never b", "deux", "Titre", "Set the port to one, unless told", "Faites ceci : fermez le port")
        non = ("call os.remove on the data.", "never call os.remove on the data.", "open port 25575.", "properties now.", "server.", "Set the port to one", "to one, unless told.", "open every port", "close the case", "never b", "b",
               "Share your key.", "", "absent", "Le reste, e.g.", "ouvrez")
        assert [x for x in oui if not phrase_entiere(x, page)] == [] == [x for x in non if phrase_entiere(x, page)]
        md = "# Titre\nYou should never\ncall it.\n\nVoici :\n\n- un point\n- un autre\n\nSuite ici\n"
        assert phrase_entiere("un point", md) and phrase_entiere("Suite ici", md) and not phrase_entiere("call it.", md)
        for titre, garde in (("Why can't I record in Windows?", True), ("Pourquoi je n'entends pas le son ?", True), ("Pourquoi mon micro ne marche pas ?", True), ("Why is my track not in sync?", True),
                             ("How not to secure your server?", False), ("Comment ne pas sécuriser son serveur ?", False), ("Why not use the reload command?", False), ("Pourquoi ne pas utiliser la commande reload ?", False),
                             ("Why isn't this a good idea?", False), ("Why don't we recommend this?", False), ("Why is it not recommended to do this?", False), ("Pourquoi n'est-il pas recommandé de faire ça ?", False),
                             ("Why isn't my old key safe?", False), ("Why should you never share your key?", False), ("Why is this not supported?", False), ("Why this does not work", False), ("What not to do?", False)):
            for corps in ("<p>Open the port 25565.</p>", "<ul><li>Open the port 25565.</li></ul>"):
                page = Page("x")  # les mots d'une page sont gardés avec elle
                page.html = f"<h2>{titre}</h2>{corps}"
                assert phrase_entiere("Open the port 25565.", page) is garde, (titre, corps)
        page = Page("x")
        page.html = "<h2>Why can't I record?</h2><p>Never do this:</p><ul><li>Open the port 25565.</li></ul>"
        assert not phrase_entiere("Open the port 25565.", page)  # la ligne au-dessus de la liste compte toujours
        page = Page("x")
        page.html = ("<h2>Ports</h2><p>Long début. Ne faites jamais ceci. Ça casse tout. Exemples :</p><ul><li>Ouvrir tous les ports.</li><li>Une phrase coupée, pas entière.</li></ul><h2>What not to do [edit]</h2><p>Share your key.</p>"
                     "<h2>Outils</h2><table><tr><th>Outil</th><th>Effet</th></tr><tr><td>Noise</td><td>Generates white noise</td></tr><tr><td>Deux</td></tr></table><p>Fin.</p>"
                     "<table><tr><th>Unsafe</th><th>Safe</th></tr><tr><td>Open all ports</td><td>Close all ports</td></tr></table><p>Ouvrir le port 25565.</p><h2>Jamais</h2><p>Lancer en root.</p><h2>Never</h2><p>Lancer en root.</p>")
        assert [avec_annonce(x, page) for x in ("Ouvrir tous les ports.", "Share your key.", "Generates white noise")] == ["Ne faites jamais ceci. Ça casse tout. Exemples : Ouvrir tous les ports.", "What not to do : Share your key.", ""]
        for html, seule, attendu in (("<h2>Common mistakes to avoid</h2><p>Always do this instead:</p><ul><li>Open it.</li><li>Close port 25575.</li></ul>", "Close port 25575.", "Common mistakes to avoid : Always do this instead: Open it. Close port 25575."),
                                     ("<h2>What not to do</h2><p>Share your key. It leaks.</p><p>Do the following instead.</p><p>Store it in a vault.</p>", "Store it in a vault.", "What not to do : Share your key. It leaks. Do the following instead. Store it in a vault."),
                                     ("<h2>What not to do</h2><p>Share your key. Instead, do this. Store it in a vault.</p>", "Store it in a vault.", "What not to do : Share your key. Instead, do this. Store it in a vault."),
                                     ("<h2>What not to do</h2><ul><li>Opening every port. Do this instead:<ul><li>Close port 25575.</li></ul></li></ul>", "Close port 25575.", "What not to do : Opening every port. Do this instead: Close port 25575."),
                                     ("<h2>What not to do</h2><ul><li>Open it. Instead, follow these steps.</li></ul><ul><li>Close port 25575.</li></ul>", "Close port 25575.", "What not to do : Open it. Instead, follow these steps. Close port 25575."),
                                     ("<h2>Ports</h2><p>Never do this:</p><ul><li>Open it.</li><li>Do this instead:</li><li>Close port 25575.</li></ul>", "Close port 25575.", ""),
                                     ("<h2>Ports</h2><p>Never do this:</p><ul><li>Open it.</li><li>Open every port now.</li></ul>", "Open every port now.", "Never do this : Open every port now."),
                                     ("<h2>Never share your key</h2><p>Keep it in a vault.</p>", "Keep it in a vault.", ""), ("<h2>What not to do</h2><p>" + "mot " * 200 + "</p><p>Store it in a vault.</p>", "Store it in a vault.", "")):
            autre = Page("x")
            autre.html = html
            assert avec_annonce(seule, autre) == attendu, (avec_annonce(seule, autre), attendu)
        assert [x for x in ("Une phrase coupée", "pas entière", "Deux", "Open all ports", "Ouvrir le port 25565.", "Lancer en root.", "white noise", "absent") if avec_annonce(x, page)] == []  # coupé, case d'un tableau, déjà clair, annoncé de deux façons
        page = Page("x")
        page.html = "<p>Ouvrez le port 25565.\u2060 Fermez le port 25575 (rcon, etc.). Puis relancez.</p>"
        assert phrase_entiere("Ouvrez le port 25565.\u2060", page) and phrase_entiere("Ouvrez le port 25565.", page) and phrase_entiere("Fermez le port 25575 (rcon, etc.).", page) and not phrase_entiere("le port 25575 (rcon, etc.).", page)
        debut = time.time()
        assert not phrase_entiere("a a", "a " * 300_000 + "b") and time.time() - debut < 8
        for u in ("https://minecraft.wiki/w/X", "https://github.com/ollama/ollama/blob/main/README.md", "https://learn.microsoft.com/en-us/answers/questions/1", "https://support.google.com/youtube/thread/1",
                  "https://claude.com/plugins/x", "https://blockbench.net/wiki/a", "https://support.google.com/youtube/community-video/1", "https://support.google.com/youtube/community-guide/1",
                  "https://learn.microsoft.com/en-us/%61nswers/1", "https://learn.microsoft.com/en-us/users/x", "https://learn.microsoft.com/en-us/collections/x", "https://mal.example/code.claude.com/docs/en/mcp", "https://code.claude.com.mal.example/docs/en/mcp", "https://claude.com/docs/../../x"):
            assert seul(u) == "a_faire", u
        assert seul("https://code.claude.com/docs/fr/mcp", "Pour ce serveur, un timeout de 1000 au moins est conseillé.") == "a_faire"  # reformulé
        assert seul("https://code.claude.com/docs/fr/mcp", auteur=False) == "a_faire"
        nie = {"sens": "contre", "confs": [["https://b.org/p", "autre", "Citation : « Ne mettez jamais un timeout de 1000. »"]], "confiance": True, "groupe": None, "petit": False}
        pour = {"sens": "pour", "confs": [["https://code.claude.com/docs/fr/mcp", "autre", f"Citation : « {exact['texte']} »"]], "confiance": True, "groupe": "g", "auteur": True, "petit": False}
        pour["entieres"] = {empreinte_preuve(pour["confs"][0])}
        assert c.juger([pour], exact) == "valide"
        for u in ("https://b.org/p", pour["confs"][0][0]):  # une contradiction tirée de la même page compte aussi
            assert c.juger([pour, {**nie, "confs": [[u, *nie["confs"][0][1:]]]}], exact) != "valide"
        assert [x["confs"][0][1] for x in c.retenus([pour], exact)] == ["officielle"]
        # preuve officielle du propriétaire jointe à son propre fait : suffit seule, sauf si c'est le petit modèle qui l'a trouvée
        fait = {"texte": "Le port par défaut est 25565."}
        off = [["https://a.org/p", "officielle", "Citation : « Le port par défaut est 25565 partout. »"]]
        aut = [["https://b.org/p", "autre", "Citation : « Default port: 25565, see the docs. »"]]
        proprio = lambda petit: {"sens": "pour", "confs": off, "confiance": True, "groupe": None, "auteur": True, "proprio": True, "petit": petit}  # noqa: E731
        autre = {"sens": "pour", "confs": aut, "confiance": True, "groupe": None, "petit": False}
        assert c.juger([proprio(False)], fait) == "valide" and c.juger([proprio(True)], fait) == "a_faire"
        assert c.juger([proprio(True), autre], fait) == "valide" and c.juger([proprio(True), {**autre, "petit": True}], fait) == "a_faire"
        c.inviter("f")
        assert petit("f", None, None) is True and c.est_petit(c.db, "c", None) and not c.est_petit(c.db, "b", None)  # clé jamais vue : petit
        # avis d'avant la 0.9.32 (aucune marque) : d'après le profil de la clé, jamais fort par défaut
        for nom in "abf":
            c.db.execute("INSERT INTO avis VALUES(99, ?, 'sans', '[]', '', 1)", (nom,))
        assert {a["volontaire"]: a["petit"] for a in c.avis(99)} == {"a": True, "b": False, "f": True}
    finally:
        c.db.close()
        d.cleanup()


def test_inscription():
    import tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    secret = b"secret-de-caddy-pour-les-essais-0123456789"
    s = serveur(c, "127.0.0.1", 0, secret)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def poster(chemin, cle=None, ip="198.51.100.7", corps=b"{}"):
        h = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=10)
        h.request("POST", chemin, corps, {"X-Forwarded-For": ip, EN_TETE_PROXY: secret.decode(), **({"Authorization": "Bearer " + cle} if cle else {})})
        r = h.getresponse()
        rep = json.loads(r.read() or b"{}")
        h.close()
        return r.status, rep
    try:
        c.importer([{"theme": "x", "sujet": "S", "texte": "Un fait à vérifier.", "type": "chiffre"}])
        c.db.execute("UPDATE taches SET etat='valide', resultat='{\"texte\": \"ok\"}'")
        # 3 inscriptions par jour et par adresse ; le nom n'est jamais celui que le PC donne
        cles = [poster("/inscrire", corps=b'{"nom": "pirate"}') for _ in range(4)]
        assert [x[0] for x in cles] == [200, 200, 200, 429] and len({x[1]["cle"] for x in cles[:3]}) == 3
        noms = [c.qui(x[1]["cle"]) for x in cles[:3]]
        assert len(set(noms)) == 3 and all(n.startswith(PREFIXE_MEMBRE) and "pirate" not in n for n in noms)
        assert all(x[1]["cle"].encode() not in (c.dossier / "chef.sqlite").read_bytes() for x in cles[:3])  # seule l'empreinte est gardée
        assert b"198.51.100.7" not in (c.dossier / "chef.sqlite").read_bytes()  # l'adresse non plus
        assert poster("/inscrire", ip="2001:db8:1:2::5")[0] == 200
        cle = cles[0][1]["cle"]
        # lecture : jamais sans clé ; « membre » = vérifier + proposer ; « verifier » = vérifier seulement
        assert poster("/lecture")[0] == 401 and poster("/validee")[0] == 401 and poster("/lecture", "fausse")[0] == 401
        assert [poster(p, cle)[0] for p in ("/validee", "/etat", "/tache", "/lecture")] == [200, 200, 200, 403]
        assert poster("/validee", cle)[1]["faits"][0]["texte"] == "ok"
        assert poster("/proposer", cle, corps=json.dumps({"faits": [{"texte": "Un fait proposé.", "type": "astuce", **_YT}]}).encode()) == (200, {"ajoutes": 1, "resultats": ["ajoute"], "ids": [None]})  # sans « id » : None, les PC qui n'en envoient pas marchent comme avant
        _rv(c)  # le chef relit la source (vidéo « public » pour l'essai) : le fait devient donnable
        c.inviter("serveur")
        main([d.name, "role", "serveur", "verifier"])
        v = c.inviter("serveur")
        assert poster("/proposer", v, corps=b'{"faits": []}')[0] == 403 and poster("/validee", v)[0] == 200
        assert c.role(noms[0]) == "membre" and c.chemins(noms[0]) == CHEMINS["membre"]  # une clé inscrite est « membre » dans la base
        main([d.name, "role", noms[0], "verifier"])
        assert c.chemins(noms[0]) == CHEMINS["verifier"]
        main([d.name, "role", noms[0], "membre"])
        # plafond pour tout le monde, puis le lendemain ça repart ; inscription coupée par le propriétaire
        t = time.time()
        n = sum(1 for i in range(INSCRIPTIONS_PAR_JOUR) if c.inscrire(cle_adresse(f"2001:db8:{i + 10:x}::1"), t))
        assert n == INSCRIPTIONS_PAR_JOUR - 4 and c.inscrire("2001:db8:ffff::/64", t) is None and c.inscrire("2001:db8:ffff::/64", t + 86400)
        assert c.db.execute("SELECT COUNT(*) FROM inscriptions").fetchone()[0] == 3  # les traces de la veille sont effacées (l'adresse, son groupe, son grand réseau)
        # 22e audit : 10 groupes d'un même réseau vident le plafond du jour ; ce réseau est bloqué, les autres entrent encore (3 fois au plus par grand réseau)
        t += 5 * 86400
        assert sum(1 for g in range(12) for i in range(INSCRIPTIONS_PAR_GROUPE) if c.inscrire(f"198.18.{g}.{i}", t)) == INSCRIPTIONS_PAR_JOUR
        assert c.inscrire("198.18.200.1", t) is None
        assert [bool(c.inscrire(f"203.0.{i}.1", t)) for i in range(INSCRIPTIONS_RESERVE + 1)] == [True] * INSCRIPTIONS_RESERVE + [False]
        assert c.inscrire("2001:db8:1::/64", t) and c.inscrire("198.18.200.1", t) is None
        main([d.name, "regler", "inscription", "non"])
        assert not c.reglage("inscription") and poster("/inscrire", ip="203.0.113.9")[0] == 403
        try:
            c.inviter(PREFIXE_MEMBRE + "x")
            raise AssertionError("nom réservé accepté")
        except ValueError:
            pass
        # clé neuve : petit quota de tâches par jour ; preuves inventées : écartée
        nom = noms[1]
        with c.ecrire() as db:
            assert c.peut_verifier(db, nom, t)
            db.executemany("INSERT INTO avis VALUES(?,?,?,?,?,?)", [(1000 + i, nom, "sans", "[]", "", t) for i in range(TACHES_PAR_JOUR_NEUVE)])
            assert not c.peut_verifier(db, nom, t) and c.peut_verifier(db, nom, t + AGE_NEUVE_S)
            db.execute("INSERT INTO proposes VALUES(1000,?,'x')", (nom,))
            assert c.peut_verifier(db, nom, t), "un fait proposé par la clé n'est pas une vérification"
            db.execute("DELETE FROM proposes WHERE tache=1000")
            db.execute("INSERT INTO meta VALUES(?,'1')", (f"equipe:{nom}",))
            assert c.peut_verifier(db, nom, t), "machine du propriétaire : pas d'essai de 7 jours"
            db.executemany("INSERT INTO rendus VALUES(?,?)", [(nom, t)] * RENDUS_PAR_JOUR)
            assert c.peut_verifier(db, nom, t), "ni plafond des tâches rendues"
            db.execute("DELETE FROM rendus")
            db.execute("DELETE FROM meta WHERE cle=?", (f"equipe:{nom}",))
            assert not c.peut_verifier(db, nom, t)
            db.executemany("INSERT INTO refus VALUES(?,?,?,?)", [(2000 + i, nom, "faux", t) for i in range(REFUS_MAX)])
            c.ecarter_si_tricheur(db, nom)
        assert c.qui(cles[1][1]["cle"]) is None and c.qui(cle) == noms[0]
        # cause d'une panne : comptée par jour ; code inconnu ou mal formé ignoré ; vieux jours effacés
        c.db.execute("INSERT INTO pannes VALUES('2020-01-01', 'x', 'web', 9)")
        for p in ("web", "web", "page", "inventée", ["web"], None):
            c.situation(noms[2], "rendue", "0.9.77", p)
        assert [tuple(r) for r in c.db.execute("SELECT nom, code, n FROM pannes ORDER BY code")] == [(noms[2], "page", 1), (noms[2], "web", 2)]
        # tâches rendues : comptées dans le plafond, pour une clé neuve comme pour une ancienne
        with c.ecrire() as db:
            db.executemany("INSERT INTO rendus VALUES(?,?)", [(noms[2], t)] * RENDUS_PAR_JOUR)
            assert not c.peut_verifier(db, noms[2], t)  # clé neuve
            db.execute("UPDATE inscrits SET quand=? WHERE nom=?", (t - AGE_NEUVE_S - 1, noms[2]))
            assert not c.peut_verifier(db, noms[2], t) and c.peut_verifier(db, noms[2], t + 86400) and c.peut_verifier(db, "serveur", t)
            db.execute("DELETE FROM rendus")
        # page illisible : la même tâche n'est pas redonnée à ce PC avant un jour, même à une machine du propriétaire ; autre panne : elle peut revenir
        for panne in ("web", "page"):
            avant, u = c.pour(noms[2], maintenant=t), c.donner(noms[2], maintenant=t)
            assert u and c.rendre(noms[2], u["id"], u["jeton"], t, panne) and c.pour(noms[2], maintenant=t) == avant - (panne == "page"), panne
            suivante = c.donner(noms[2], maintenant=t)
            assert panne == "web" or not suivante or suivante["id"] != u["id"]
            if suivante:
                c.rendre(noms[2], suivante["id"], suivante["jeton"], t)
        assert c.pour(noms[2], maintenant=t + 86401) == avant
        with c.ecrire() as db:
            db.execute("DELETE FROM rendus")
            db.execute("UPDATE prises SET pas_avant=NULL")
        u = c.donner(noms[2])
        assert u and c.rendre(noms[2], u["id"], u["jeton"]) and c.db.execute("SELECT COUNT(*) FROM rendus WHERE volontaire=?", (noms[2],)).fetchone()[0] == 1
        # même groupe d'adresses (/24 en IPv4, /64 en IPv6) = même empreinte, jamais l'adresse en clair
        assert groupe_adresse("198.51.100.7") == groupe_adresse("198.51.100.200") == "198.51.100.0/24" and groupe_adresse("2001:db8:1:2::/64") == groupe_adresse("2001:db8:1:ff::/64") == "2001:db8:1::/48" and groupe_adresse("2001:db8:1:100::/64") == groupe_adresse("2001:db8:1:2::/64") != groupe_adresse("2001:db9:1:2::/64")  # IPv6 : un /48 par groupe (un /56 ou un /48 par abonné)
        g = dict(c.db.execute("SELECT nom, groupe FROM inscrits").fetchall())
        assert g[noms[0]] == g[noms[2]] and len(g[noms[0]]) == 64 and b"198.51.100.0" not in (c.dossier / "chef.sqlite").read_bytes()
        assert c.inscrire("198.51.100.200") and len(set(c.db.execute("SELECT groupe FROM inscrits WHERE quand<=?", (t + 1,)).fetchall())) >= 2
        # une preuve ne compte que si une clé de confiance l'apporte elle-même ; plusieurs clés inscrites d'une même personne : une seule voix
        fait = {"texte": "Le port par défaut est 25565."}
        off = [["https://a.org/p", "officielle", "Citation : « Le port par défaut est 25565 partout. »"]]
        aut = [["https://b.org/p", "autre", "Citation : « Default port: 25565, see the docs. »"]]
        m = lambda sens, confs, groupe: {"sens": sens, "confs": confs, "confiance": False, "groupe": groupe}  # noqa: E731
        conf = lambda sens, confs, **x: {"sens": sens, "confs": confs, "confiance": True, "groupe": None, **x}  # noqa: E731
        assert c.decision([m("pour", off, "g1"), m("pour", aut, "g1")]) == "valide"  # sans la règle, deux clés suffiraient
        assert c.juger([m("pour", off, "g1"), m("pour", aut, "g1")], fait) == "a_faire"
        assert c.juger([m("pour", off, "g1"), m("pour", aut, "g2")], fait) == "a_faire"  # deux groupes, aucun de confiance
        assert c.juger([m("pour", off, "g1"), conf("pour", aut)], fait) == "a_faire"  # la preuve d'une clé inscrite ne compte jamais : une seule preuve de confiance ne suffit pas
        assert c.juger([conf("pour", off), conf("pour", aut)], fait) == "valide"  # deux avis de confiance, chacun avec sa preuve
        # petit modèle (Qwen3-4B) : il prépare, il ne valide jamais sans au moins un avis d'un modèle fort
        assert c.juger([conf("pour", off, petit=True)], fait) == "a_faire"  # un petit seul
        assert c.juger([conf("pour", off, petit=True), conf("pour", aut, petit=True)], fait) == "a_faire"  # deux petits : le fait reste proposé
        assert c.juger([conf("pour", off, petit=True), conf("pour", aut)], fait) == "valide" and c.juger([conf("pour", off), conf("pour", aut, petit=True)], fait) == "valide"  # petit + fort
        assert c.juger([conf("pour", off, petit=True), conf("pour", aut, petit=True), conf("pour", [["https://d.org/z", "officielle", "Citation : « Le port par défaut est 25565, voir d. »"]])], fait) == "valide"
        assert c.juger([conf("pour", off, petit=True), conf("contre", off, petit=True)], fait) != "valide" and c.juger([conf("pour", off), conf("sans", [], petit=True)], fait) == "a_faire"
        assert c.juger([m("sans", [], "g1"), m("sans", [], "g2")], fait) == "a_faire" and c.juger([conf("sans", []), conf("sans", [])], fait) == "sans_preuve"
        assert c.juger([m("sans", [], "g1"), conf("sans", [])], fait) == "a_faire"  # l'avis d'un membre ne compte pas
        assert c.juger([m(sens, [], f"g{i}") for i in range(AVIS_MAX + 3) for sens in ("pour", "sans", "contre")], fait) == "a_faire"  # quel que soit leur nombre ou leur groupe : jamais l'équipe
        # preuve hors sujet : vraie phrase, vraie page, mais sans le chiffre ou la commande du fait
        hors = [["https://c.org/p", "officielle", "Citation : « The default port is documented in the server guide. »"]]
        assert c.juger([conf("pour", off), conf("pour", hors)], fait) == "equipe" and not preuve_propre(fait, hors[0], set(), [])
        commande = {"texte": "La commande /plugins affiche la liste."}
        assert elements_cles_ok(commande, "Use /plugins to show the list.") and not elements_cles_ok(commande, "Use the plugin list command.")
        assert elements_cles_ok({"texte": "Mettre view_distance=10 dans server.properties."}, "view_distance=10 in server.properties")
        assert not elements_cles_ok({"texte": "Mettre view_distance=10 dans server.properties."}, "set the view distance to 10")
        assert not elements_cles_ok(fait, "Le port est 2556.") and elements_cles_ok({"texte": "Un fait sans chiffre."}, "Une phrase.")
        # l'auteur du fait : sa preuve ne compte pas, et celle d'une clé de confiance doit être différente de la sienne
        auteur = conf("pour", off, auteur=True)
        assert c.juger([auteur, conf("pour", aut)], fait) == "a_faire"
        assert c.juger([auteur, conf("pour", off)], fait) == "a_faire" and c.juger([auteur, conf("pour", [[off[0][0] + "/", "officielle", off[0][2]]])], fait) == "a_faire"
        assert c.juger([auteur, conf("pour", [["https://d.org/q", "officielle", off[0][2]]])], fait) == "a_faire"  # même phrase, autre adresse : toujours celle de l'auteur
        assert c.juger([auteur, conf("pour", [["https://d.org/q", "officielle", "Citation : « Port 25565 par défaut, documenté ici. »"]]), conf("pour", aut)], fait) == "valide"
        assert [(x["sens"], len(x["confs"])) for x in c.retenus([m("pour", off, "g1"), m("pour", off, "g1"), conf("pour", off)], fait)] == [("pour", 0), ("pour", 1)]
        with c.ecrire() as db:
            db.execute("INSERT OR REPLACE INTO avis VALUES(?,?,?,?,?,?)", (u["id"], noms[0], "pour", json.dumps(off), "", t))
            db.execute("INSERT INTO avis VALUES(?,?,?,?,?,?)", (u["id"], "serveur", "sans", "[]", "", t + 1))
        assert [(a["volontaire"], a["confiance"]) for a in c.avis(u["id"])] == [(noms[0], False), ("serveur", True)]

        # Une tâche vidéo seulement : aucune occasion pour le profil potato.
        with c.ecrire() as db:
            db.execute("UPDATE taches SET besoin='video' WHERE id=?", (u["id"],))
        jour = 86400
        maintenant = time.time()
        j31, j25 = maintenant - 31 * jour, maintenant - 25 * jour
        inactive = c.inscrire("203.0.113.11", j31)
        sans_travail = c.inscrire("203.0.113.12", j31)
        a_prevenir = c.inscrire("203.0.113.13", j25)
        assert c.donner(c.qui(inactive, j31), maintenant=j31)
        assert c.donner(c.qui(a_prevenir, j25), maintenant=j25)

        erreur = {"erreur": "Accès retiré : aucune aide depuis 30 jours. Réinscris-toi depuis Argoveil.", "code": "acces_retire"}
        assert poster("/etat", inactive) == (401, erreur)
        assert poster("/validee", inactive) == (401, erreur)
        code, etat = poster("/etat", sans_travail, corps=b'{"profil": "potato"}')
        assert code == 200 and etat["pour_toi"] == 0
        assert etat["acces_jusqu_au"] is None and etat["prevenir"] is False
        code, etat = poster("/etat", a_prevenir)
        assert code == 200 and etat["prevenir"] is True
        assert etat["acces_jusqu_au"] == time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(maintenant + 5 * jour))
        invitation = c.inviter("invite")
        assert c.donner("invite", maintenant=maintenant)
        assert c.qui(invitation, maintenant + 31 * jour) == "invite"
        assert c.qui(v, maintenant + 31 * jour) == "serveur"
        for cle_exemptee in (invitation, v):
            code, etat = poster("/etat", cle_exemptee)
            assert code == 200 and etat["acces_jusqu_au"] is None and etat["prevenir"] is False
    finally:
        s.shutdown()
        s.server_close()
        c.db.close()
        d.cleanup()


def test_videos():
    """Liste de vidéos commune : ajout, prêt unique, prêt expiré, échecs, plafond du jour, routes et rôles."""
    import tempfile
    from unittest.mock import patch
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        c = Chef(Path(d) / "chef")
        cles = {n: c.inviter(n) for n in ("ana", "bob", "cle", "dan")}
        lien = lambda n: f"https://www.youtube.com/watch?v=video{n:06d}"  # noqa: E731
        vue = lambda u: "unlisted" if "000003" in u else None if "000002" in u else "public"  # noqa: E731
        lignes = [f"{lien(n)} | minecraft | gérer un serveur" for n in (1, 1, 2, 3)]
        n, deja, refusees = c.ajouter_videos(["# note", "", *lignes, f"{lien(4)} | Mauvais Sujet | but", f"{lien(4)} | sujet", "https://exemple.org/?v=video000004 | sujet | but"], vue)
        assert (n, deja, len(refusees)) == (2, 1, 4), (n, deja, refusees)
        a = c.donner_video("ana", 1000.0)
        assert a["id"] == "video000001" and a["but"] == "gérer un serveur" and c.donner_video("ana", 1001.0) == a  # la même tant qu'elle n'est pas rendue
        b = c.donner_video("bob", 1000.0)
        assert b["id"] == "video000002" and c.donner_video("cle", 1000.0) is None  # jamais deux PC sur la même vidéo
        assert not c.finir_video("bob", a["id"], a["jeton"], True) and not c.finir_video("ana", a["id"], "faux", True)
        assert c.finir_video("ana", a["id"], a["jeton"], True) and not c.finir_video("ana", a["id"], a["jeton"], True)
        tard = 1001.0 + VIDEO_PRET_S
        x = c.donner_video("cle", tard)
        assert x["id"] == b["id"] and x["jeton"] != b["jeton"] and not c.finir_video("bob", b["id"], b["jeton"], True)  # prêt expiré : repartie à un autre
        assert c.finir_video("cle", x["id"], x["jeton"], False) and c.donner_video("cle", tard) is None  # ratée : plus jamais à ce PC
        for nom in ("ana", "dan"):
            v = c.donner_video(nom, tard)
            assert v["id"] == b["id"] and c.finir_video(nom, v["id"], v["jeton"], False)
        assert dict(c.db.execute("SELECT id, etat FROM videos").fetchall()) == {"video000001": "faite", "video000002": "ecartee"}
        assert c.ajouter_videos([f"{lien(n)} | minecraft | gérer un serveur" for n in range(10, 22)], vue)[0] == 12
        with patch.dict(globals(), VIDEOS_PAR_JOUR_CONFIANCE=3):  # clé de confiance : sa propre limite
            for _ in range(3):
                v = c.donner_video("ana", tard + 90_000)
                assert c.finir_video("ana", v["id"], v["jeton"], True)
            assert c.donner_video("ana", tard + 90_000) is None
            assert c.equipe("ana", True)  # machine du propriétaire : continue si elle n'a rien à vérifier, jusqu'à sa propre limite
            with patch.object(c, "pour", lambda nom, profil, t: profil == "complet"):
                assert c.donner_video("ana", tard + 90_000) is None
            with patch.object(c, "pour", lambda nom, profil, t: profil == "complet"):  # sans carte graphique : ce qu'il ne sait pas vérifier ne le retient pas
                c.noter_profil("ana", "potato")
                v = c.donner_video("ana", tard + 90_000)
                assert c.finir_video("ana", v["id"], v["jeton"], True)
                c.noter_profil("ana", "complet")
            with patch.dict(globals(), VIDEOS_PAR_JOUR_EQUIPE=3):
                assert c.donner_video("ana", tard + 90_000) is None
            v = c.donner_video("ana", tard + 90_000)
            assert c.finir_video("ana", v["id"], v["jeton"], True) and c.equipe("ana", False) and c.donner_video("ana", tard + 90_000) is None
        m = c.qui(c.inscrire("198.51.100.77"))
        for _ in range(VIDEOS_PAR_JOUR):
            v = c.donner_video(m, tard + 90_000)
            assert c.finir_video(m, v["id"], v["jeton"], True)
        assert c.donner_video(m, tard + 90_000) is None and c.donner_video("bob", tard + 200_000)
        s = serveur(c, "127.0.0.1", 0)
        threading.Thread(target=s.serve_forever, daemon=True).start()

        def poster(nom, chemin, **corps):
            req = urllib.request.Request(f"http://127.0.0.1:{s.server_address[1]}{chemin}", json.dumps(corps).encode(), {"Authorization": f"Bearer {cles[nom]}"})
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, None
        v = poster("dan", "/video", sait=True)[1]["video"]
        assert poster("dan", "/video_finie", id=v["id"], jeton=v["jeton"], ok="oui")[0] == 400
        assert poster("dan", "/video_finie", id=v["id"], jeton=v["jeton"], ok=True) == (200, {"notee": True})
        # la liste se vide : un seul PC de confiance dit ce qui manque au sujet le plus pauvre, le serveur trouve les vidéos, sans doublon
        assert poster("ana", "/video", sait=True)[1]["manques"] is None  # encore des vidéos à faire
        c.ajouter_videos([f"{lien(50)} | ia | économiser des jetons"], vue)
        c.db.execute("UPDATE videos SET etat='faite'")
        c.importer([{"theme": "minecraft", "sujet": "Port", "texte": f"Le port {n} est libre.", "type": "chiffre", "source": {"video": "dejavue0000"}} for n in range(3)])
        c.db.execute("UPDATE taches SET etat='valide'")
        c.db.execute("DELETE FROM videos_prises")
        # un sujet presque vide est complété même si la liste est pleine sur un autre, et les sujets passent à tour de rôle
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as autre_d:
            z = Chef(Path(autre_d) / "chef")
            for n in ("ana", "bob"):
                z.inviter(n)
            z.ajouter_videos([f"{lien(60 + k)} | ia | économiser des jetons" for k in range(8)] + [f"{lien(80)} | minecraft | gérer un serveur"], vue)
            assert z.sujet_a_completer("ana")["theme"] == "minecraft"
            assert [z.donner_video(n)["theme"] for n in ("ana", "bob")] == ["ia", "minecraft"]
            # deux chaînes sur un même sujet, plus une vidéo ajoutée à la main : chacune son tour, puis ce qui reste
            z.db.execute("DELETE FROM videos")
            for id_, chaine in [("a1", "yt:@a"), ("a2", "yt:@a"), ("a3", "yt:@a"), ("a4", "yt:@a"), ("b1", "yt:@b"), ("b2", "yt:@b"), ("main", None)]:
                z.db.execute("INSERT INTO videos(id, theme, but) VALUES(?,'divers','tout')", (id_,))
                if chaine:
                    z.db.execute("INSERT INTO chaines_vues VALUES(?,?,'',1)", (id_, chaine))
            z.db.commit()
            suite = []
            for k in range(7):
                v = z.donner_video("ana", 1e9 + 100_000 * k)  # plus d'un jour entre deux : l'ordre ne vient pas du compte des 24 h
                suite.append(v["id"])
                assert z.finir_video("ana", v["id"], v["jeton"], True)
            assert suite == ["a1", "b1", "main", "a2", "b2", "a3", "a4"], suite
            # la chaîne ne décide jamais du sujet : à égalité sur 24 h, c'est toujours celui de la plus ancienne vidéo qui passe
            for id_, theme in [("s1", "ia"), ("s2", "ia"), ("t1", "minecraft"), ("t2", "minecraft")]:
                z.db.execute("INSERT INTO videos(id, theme, but) VALUES(?,?,'tout')", (id_, theme))
            z.db.execute("INSERT INTO chaines_vues VALUES('t1','yt:@t','',1)")
            z.db.commit()
            for k, attendue in enumerate(["s1", "s2", "t1", "t2"]):
                v = z.donner_video("ana", 2e9 + 100_000 * k)
                assert v["id"] == attendue and z.finir_video("ana", v["id"], v["jeton"], True), (v, attendue)
            z.db.close()
        membre = c.inscrire("203.0.113.77")
        assert c.sujet_a_completer(c.qui(membre)) is None and c.noter_manques(c.qui(membre), "ia", ["prompt caching"]) == 0  # un inconnu ne choisit jamais les vidéos des autres
        r = poster("ana", "/video", sait=True)[1]
        assert r == {"video": None, "manques": {"theme": "ia", "but": "économiser des jetons", "deja": []}}, r
        assert poster("bob", "/video", sait=True)[1]["manques"] is None  # une demande par heure, à un seul PC
        assert poster("ana", "/videos_manques", theme="inconnu", notions=["prompt caching"])[1] == {"notees": 0}
        assert poster("ana", "/videos_manques", theme="ia", notions=["Prompt  caching", "prompt caching", "https://x.example/a", "a|b c d", "--exec calc; rm", 3, "x"])[1] == {"notees": 1}
        assert poster("ana", "/videos_manques", theme="ia", notions=["context window", "nothing here"])[1] == {"notees": 2}
        demandes = []

        def yt(q):
            demandes.append(q)
            return None if "nothing" in q else [
                {"id": "dejavue0000", "title": "Prompt caching", "duration": 300}, {"id": "video000050", "title": "Prompt caching", "duration": 300},
                {"id": "tropcourte0", "title": "Prompt caching", "duration": 20}, {"id": "troplongue0", "title": "Prompt caching", "duration": 9000},
                {"id": "endirect000", "title": "Prompt caching", "duration": None}, {"id": "horssujet00", "title": "Cooking bread", "duration": 300},
                {"id": "privee00000", "title": "Prompt caching", "duration": 300}, {"id": "bonne000000", "title": "Prompt caching and context window explained", "duration": 300},
                {"id": "seconde0000", "title": "Context window again", "duration": 300}]
        voir = lambda u: "private" if "privee" in u else "public"  # noqa: E731
        t0 = time.time()
        while c.chercher_videos(yt, voir, t0):
            pass
        assert [tuple(x) for x in c.db.execute("SELECT id, theme, but FROM videos WHERE auto=1 ORDER BY rowid")] == [("bonne000000", "ia", "économiser des jetons"), ("seconde0000", "ia", "économiser des jetons")]
        assert demandes[0].startswith("prompt caching 20") and c.sujet_a_completer("ana", t0 + 2 * MANQUES_PAUSE_S) is None  # une notion attend encore
        for n in range(1, CONTROLES_MAX):
            assert c.chercher_videos(yt, voir, t0 + n * (MANQUES_PAUSE_S + 1))
        assert dict(c.db.execute("SELECT notion, etat FROM videos_manques").fetchall()) == {"prompt caching": "trouvee", "context window": "trouvee", "nothing here": "rien"}
        tard = t0 + 9 * MANQUES_PAUSE_S
        assert c.sujet_a_completer("ana", tard)["theme"] == "minecraft"  # 3 notions cherchées pour « ia » : à l'autre sujet
        assert c.sujet_a_completer("ana", tard + 2 * MANQUES_PAUSE_S)["theme"] == "ia"  # rien répondu pour « minecraft » : pas redemandé en boucle
        with patch.dict(globals(), FAITS_ATTENTE_VIDEOS=-1):
            assert c.sujet_a_completer("ana", tard + 4 * MANQUES_PAUSE_S) is None  # trop de faits à vérifier : la vérification d'abord
        with patch.dict(globals(), VIDEOS_AUTO_PAR_JOUR=2):
            assert c.sujet_a_completer("ana", tard + 4 * MANQUES_PAUSE_S) is None
        # chaînes suivies : première lecture, nouveautés, panne, retrait ; un PC qui ne sait pas regarder une vidéo n'en reçoit pas
        def refus(*x):
            try:
                c.suivre_chaine(*x)
            except ValueError as e:
                return str(e)
        assert c.suivre_chaine("https://www.youtube.com/@Neuve/videos", "Jeux Vidéo", " créer  des jeux ", False) == "yt:@neuve" and c.suivre_chaine("youtube.com/@Vieille", "cuisine", "faire du pain", True) == "yt:@vieille"
        assert "déjà" in refus("https://www.youtube.com/@neuve", "x", "y", False) and "Instagram" in refus("https://www.instagram.com/abcd", "x", "y", False) and "sujet" in refus("youtube.com/@a_b", "!!", "y", False)
        assert "privé" in refus("youtube.com/@a_b", "x", "écrire à moi" + "@exemple.org", False) and refus("https://www.youtube.com/watch?v=video000001", "x", "y", False)
        onglets, lus = {"@Neuve/videos": [{"id": "ancienne000", "title": "A"}], "@Vieille/videos": [{"id": "vieille0001", "title": "V", "duration": 600}, {"id": "longue00000", "duration": 9000}, {"id": "endirect001", "live_status": "is_live"},
                                                                                     {"id": "membres0000", "availability": "subscriber_only"}, {"id": "video000001"}, {"id": "../../etc/x"}]}, []

        def page(u, *options):
            assert options == ("--playlist-end", str(CHAINE_VIDEOS))
            lus.append(u)
            return onglets.get(u.split(".com/")[1], [])
        prises = lambda: [x["id"] for x in c.db.execute("SELECT id FROM videos WHERE auto=2 ORDER BY rowid")]  # noqa: E731
        while c.lire_chaine(page, t0):
            pass
        assert len(lus) == 4 and prises() == ["vieille0001"], (lus, prises())
        assert not c.lire_chaine(page, t0 + 3700)  # pas avant six heures
        onglets["@Neuve/videos"].insert(0, {"id": "nouvelle000", "title": "N"})
        onglets["@Vieille/videos"][2] = {"id": "endirect001", "duration": 900}  # direct fini
        while c.lire_chaine(page, t0 + CHAINE_PAUSE_S):
            pass
        assert prises() == ["vieille0001", "nouvelle000", "endirect001"] and tuple(c.db.execute("SELECT theme, but FROM videos WHERE id='nouvelle000'").fetchone()) == ("jeux-video", "créer des jeux")
        assert c.lire_chaine(lambda *a: None, t0 + 2 * CHAINE_PAUSE_S) and c.db.execute("SELECT COUNT(*) FROM chaines WHERE panne>0").fetchone()[0] == 1 and len(prises()) == 3  # page illisible : rien de perdu
        assert c.suivre_chaine("youtube.com/@Vide", "x", "y", True) and c.lire_chaine(page, t0 + 10) and c.db.execute("SELECT lu>0, panne, introuvable FROM chaines WHERE cle='yt:@vide'").fetchone()[:] == (1, 0, 0)  # chaîne encore vide : ce n'est pas un mauvais lien
        def absente(u, *options):
            raise LookupError(u)
        assert c.suivre_chaine("youtube.com/@Absente", "x", "y", True) and c.lire_chaine(absente, t0 + 11) and c.db.execute("SELECT lu, panne>0, introuvable FROM chaines WHERE cle='yt:@absente'").fetchone()[:] == (0, 1, 1)
        c.db.execute("UPDATE chaines SET lu=9e9 WHERE cle<>'yt:@neuve'")
        c.db.execute("UPDATE chaines SET lu=1, panne=0 WHERE cle='yt:@neuve'")
        onglets["@Neuve/videos"] = [{"id": "nouvelle000", "title": "N"}, {"id": "remontee000", "title": "vieille vidéo, remontée car « ancienne000 » a été supprimée"}]
        assert c.lire_chaine(page, t0) and len(prises()) == 3
        assert c.oublier_chaine("yt:@vieille") and not c.oublier_chaine("yt:@vieille") and prises() == ["nouvelle000"]
        c.db.execute("UPDATE chaines SET lu=9e9 WHERE cle<>'yt:@neuve'")

        def retiree(u, *options):  # retirée pendant la lecture
            c.oublier_chaine("yt:@neuve")
            return [{"id": "tardive0000"}]
        assert c.lire_chaine(retiree, t0 + 9 * CHAINE_PAUSE_S) and not prises()
        c.db.execute("DELETE FROM videos_prises")
        c.db.execute("UPDATE videos SET etat='a_faire', volontaire=NULL, jeton=NULL")
        assert poster("bob", "/video") == (200, {"video": None, "manques": None}) and poster("dan", "/video", sait=False)[1]["video"] is None  # ancien PC, ou PC qui ne sait pas
        assert poster("bob", "/video", sait=True)[1]["video"] and [x[0] for x in c.db.execute("SELECT cle FROM meta WHERE cle LIKE 'videos:%' AND cle<>'videos:ana' AND cle<>'videos:dan'")] == ["videos:bob"]
        # compte TikTok : une seule page, l'adresse complète comme numéro, et seulement pour un PC qui sait la lire (0.9.64)
        c.db.execute("DELETE FROM chaines")
        c.db.execute("DELETE FROM videos")
        c.db.execute("DELETE FROM videos_prises")
        lus.clear()
        onglets["@A.b_C"] = [{"id": "7722257662485875999", "duration": 60}, {"id": "7722257662485875990", "duration": 9000}, {"id": "x/../1"}, {"id": None}]
        assert c.suivre_chaine("https://www.tiktok.com/@A.b_C?lang=fr", "divers", "tout", True) == "tt:@a.b_c" and c.lire_chaine(page, t0) and lus == ["https://www.tiktok.com/@A.b_C"]
        assert prises() == ["@A.b_C/video/7722257662485875999"]
        onglets["@A.b_C"].insert(0, {"id": "7722257662485876001"})
        assert c.lire_chaine(page, t0 + CHAINE_PAUSE_S) and prises() == ["@A.b_C/video/7722257662485875999", "@A.b_C/video/7722257662485876001"]
        assert poster("bob", "/video", sait=True)[1]["video"] is None
        v = poster("bob", "/video", sait=True, tiktok=True)[1]["video"]
        assert v["id"] == "@A.b_C/video/7722257662485875999" and poster("bob", "/video_finie", id=v["id"], jeton=v["jeton"], ok=True) == (200, {"notee": True})
        assert c.oublier_chaine("tt:@a.b_c") and prises() == [v["id"]]  # la vidéo pas encore prise quitte la liste
        c.db.execute("DELETE FROM chaines")
        # une seconde preuve doit venir d'un autre site : la confiance sait lesquels ont déjà servi
        c.db.execute("DELETE FROM taches")
        c.importer([{"theme": "ia", "sujet": "Cache", "texte": "Le cache dure 5 minutes.", "type": "chiffre", "source": {"video": "v"}}])
        x = c.donner("bob", hasard=lambda: 1)
        assert "sites" not in x and c.rendre("bob", x["id"], x["jeton"])
        c.db.execute("INSERT INTO avis(tache, volontaire, sens, confs, note, quand) VALUES(?, 'ana', 'pour', ?, '', 0)", (x["id"], json.dumps([["https://docs.claude.com/a", "autre", ""]])))
        with patch.object(index_docs, "pour_fait", lambda dossier, f: ["https://code.claude.com/docs/en/a", "https://docs.papermc.io/b"] if f.get("texte") else 1 / 0):
            x = c.donner("bob", hasard=lambda: 1)
        assert x["sites"] == ["claude.com"] and x["pages"] == ["https://docs.papermc.io/b"]  # adresses préparées, jamais d'un site qui a déjà prouvé le fait
        assert "pages" not in c.donner("bob", hasard=lambda: 1)
        c.role("dan", "verifier")
        assert poster("dan", "/video")[0] == 403 and poster("dan", "/videos_manques", theme="ia", notions=[])[0] == 403
        s.shutdown()
        s.server_close()
        c.db.close()


def test_faits_rendus():
    import tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c, jour = Chef(d.name), time.strftime("%Y-%m-%d")

    def dit(rendus, verifies):
        c.db.execute("DELETE FROM mesures")
        c.db.executemany("INSERT INTO mesures VALUES(?,'pc1',?,?,1,?)", [(jour, "fait rendu", rendus, rendus), (jour, "fait vérifié", verifies, 0)])
        c.regarde = (0.0, [])
        return c.a_regarder()
    assert dit(26, 1500) == []  # vu le 28/12/2026 : « échoue 96 % », alors que 2 % seulement étaient rendus
    assert dit(30, 70) == ["« fait rendu » échoue 30 % du temps (30 sur 100 en 3 jours)"]
    c.db.close()


def test_meme_fait():
    import tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    c.inviter("bob")
    url, long = "https://code.claude.com/docs/en/mcp", "Claude Code waits for a task's result when the variable is set to 1."

    ancien = lambda sujet, texte: c.importer([{"theme": "x", "sujet": sujet, "texte": texte, "type": "astuce", "source": {"url": url}}])  # noqa: E731  importé avant la 0.9 : avec un sujet

    def envoi(texte, page=url):  # un PC n'envoie jamais le sujet
        res = []
        c.proposer("bob", [{"texte": texte, "type": "astuce", "source": {"url": page}, "preuves": [{"url": page, "citation": texte}]}], res)
        return res[0]
    assert ancien("Attente", long) and ancien("Port A", "Valeur par défaut : 8")
    sans_point = "// " + long.rstrip(".")
    c.db.execute("INSERT INTO avis VALUES(1,'bob','pour','[]','',1)")  # une preuve déjà acceptée, un second avis attendu
    assert [c.db.execute("UPDATE taches SET etat=? WHERE id=1", (e,)) and envoi(sans_point) for e in ("a_faire", "en_cours")] == ["doublon"] * 2
    c.db.execute("UPDATE taches SET etat='valide', resultat='{}' WHERE id=1")
    assert envoi("// " + long.replace("'", "’").rstrip(".")) == "doublon"  # sans sujet, même phrase, même page
    assert "taches_page" in str([tuple(x) for x in c.db.execute("EXPLAIN QUERY PLAN SELECT fait FROM taches WHERE json_extract(source, '$.url')=? AND etat='valide'", ("u",))])
    assert envoi(long.replace("1", "0")) == "ajoute"  # un chiffre change : un autre fait
    assert envoi(long, url + "-servers") == "doublon" and envoi(long, "https://docs.ollama.com/mcp") == "ajoute"  # une autre adresse du même site ; un autre site
    vague, projet = "This value can be changed in the settings file of the project.", "The server listens on port 8000 until you change the configuration."
    for t, page, autre in ((vague, url, url + "-servers"), ("The block can be obtained by mining it with a pickaxe of any kind.", "https://minecraft.wiki/w/Stone", "https://minecraft.wiki/w/Andesite"), (projet, "https://github.com/a/un/blob/main/README.md", "https://github.com/a/deux/blob/main/README.md")):
        assert c.importer([{"theme": "x", "sujet": "S", "texte": t, "type": "astuce", "source": {"url": page}}])
        c.db.execute("UPDATE taches SET etat='valide', resultat='{}' WHERE id=(SELECT max(id) FROM taches)")
        assert envoi(t, autre) == "ajoute", t  # « this value » dépend de la page ; deux blocs d'un wiki ; deux projets de GitHub
    assert envoi("Valeur par défaut : 8") == "ajoute"  # court : peut servir à un autre réglage
    for a, b in (("-demo", "demo"), ("#minecraft:logs", "minecraft:logs"), (".minecraft", "minecraft"), ("//set", "set"), ("!ban", "ban")):
        assert [envoi(x + " fait partie du nom, ce n'est pas une puce de liste") for x in (a, b)] == ["ajoute", "ajoute"]
    c.db.execute("UPDATE taches SET etat='sans_preuve' WHERE id=1")
    assert envoi("// " + long) == "ajoute"  # l'ancien n'a pas trouvé sa preuve : la nouvelle a sa chance
    c.db.close()
    d.cleanup()


def test_recontrole():
    import contextlib, io, tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    url, phrase = "https://minecraft.wiki/w/Server", "Le port par défaut est 25565 partout."
    c.inviter("ana")
    c.importer([{"theme": "x", "sujet": "Port", "texte": phrase, "type": "chiffre"}])
    c.db.execute("UPDATE taches SET etat='valide', resultat=?", (json.dumps({"texte": phrase, "statut": "verifie", "preuve": url}),))
    c.db.execute("INSERT INTO avis VALUES(1,'ana','pour',?,'',?)", (json.dumps([[url, "officielle", f"Citation : « {phrase} »"]]), 1))  # dernier contrôle : 1970
    ligne = lambda: tuple(c.db.execute("SELECT etat, pub, resultat FROM taches").fetchone())  # noqa: E731
    avant, t0 = ligne(), time.time()

    def panne(u):
        raise OSError("panne")

    def cli(*a):
        o = io.StringIO()
        with contextlib.redirect_stdout(o):
            main([d.name, "recontrole", *a])
        return o.getvalue()
    assert not c.recontroler(panne) and ligne() == avant and cli().startswith("recontrôle éteint ; 1 fait(s) à revoir")
    assert cli("oui").startswith("recontrôle allumé")
    assert c.recontroler(panne, t0) and ligne() == avant and not c.etat_recontrole(t0)["a_recontroler"] and not c.recontroler(panne, t0 + 6 * 86400)  # panne : rien avant 7 jours
    t1 = t0 + 8 * 86400
    assert c.recontroler(lambda u: "Page refaite, tout autre texte.", t1) and ligne() == avant and len(c.validee_apres(0)[0]) == 1  # absente : toujours servi
    assert "phrase absente de la page" in cli() and not c.recontroler(panne, t1 + 86400)
    t2 = t1 + 91 * 86400

    def supprimee(u):
        raise urllib.error.HTTPError(u, 404, "", {}, None)
    assert c.recontroler(supprimee, t2) and "page supprimée, fermée ou illisible" in cli() and ligne() == avant
    t2 += 91 * 86400
    vague = "Le port est réglé dans un fichier."
    c.db.execute("INSERT INTO avis VALUES(1,'bob','pour',?,'',?)", (json.dumps([[url, "officielle", f"Citation : « {vague} »"]]), 1))
    assert c.recontroler(lambda u: vague + " Le port par défaut est 30000 partout.", t2) and "phrase absente de la page" in cli() and ligne() == avant  # le chiffre a changé
    t2 += 91 * 86400
    assert c.recontroler(lambda u: phrase, t2) and ligne()[:2] == avant[:2] and not c.etat_recontrole(t2)["a_recontroler"]
    assert c.validee_apres(0)[0][0]["verifie_le"] == time.strftime("%Y-%m-%d", time.localtime(t2))
    assert not c.recontroler(panne, t2 + 89 * 86400) and c.a_recontroler(t2 + 91 * 86400)
    assert cli("non").startswith("recontrôle éteint") and not c.recontroler(panne, t2 + 91 * 86400)
    c.db.close()
    d.cleanup()


def lire_votes(p):
    """Avis déposés par le compte du site : un fichier ordinaire (ni lien, ni tube) ; on lit au plus VOTES_OCTETS_MAX octets et VOTES_MAX lignes.
    Une ligne mal formée (JSON cassé, trop imbriqué) est sautée seule : un mauvais fichier ne fait jamais échouer le chef."""
    try:
        fd = os.open(p, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        return []
    if not stat.S_ISREG(os.fstat(fd).st_mode):  # avant fdopen : sous Linux un dossier s'ouvre, puis fdopen lève IsADirectoryError
        os.close(fd)
        print("fichier des avis du site refusé (pas un fichier ordinaire)", file=sys.stderr)
        return []
    with os.fdopen(fd, "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            print("fichier des avis du site refusé (pas un fichier ordinaire)", file=sys.stderr)
            return []
        brut = f.read(VOTES_OCTETS_MAX + 1)
    lignes = brut.decode("utf-8", "replace").splitlines()
    if len(brut) > VOTES_OCTETS_MAX:
        lignes = lignes[:-1]  # la dernière ligne est coupée : elle reviendra dans le lot suivant
    votes = []
    for ligne in lignes[:VOTES_MAX]:
        try:
            votes.append(json.loads(ligne))
        except (ValueError, RecursionError):
            continue
    return votes


def dernier_seq(votes, differes=()):
    """Accusé de réception rendu au site : le plus grand numéro de lot (« seq ») des lignes bien formées, mais jamais au-delà d'un avis laissé de côté
    (« differes ») : celui-là, et tout ce qui le suit, revient dans le lot suivant. 0 s'il n'y a rien à accuser."""
    maxi = max((v["seq"] for v in votes[:VOTES_MAX] if isinstance(v, dict) and type(v.get("seq")) is int and 0 < v["seq"] < 2**53), default=0)
    return min(maxi, min(differes) - 1) if differes else maxi


def main(args):
    if args == ["test"]:
        Chef.proposer = _avec_preuve(Chef.proposer)  # essai seulement : voir _avec_preuve
        test_petit_modele()
        Chef.profil_inconnu = "complet"  # les autres essais écrivent des avis sans PC derrière : comptés forts
        test_videos()
        test_partage()
        test_profil()
        test_proprietaire()
        test_relire()
        test_preuves_en_attente()
        test_inscription()
        test_meme_fait()
        test_faits_rendus()
        test_recontrole()
        return test()
    if len(args) < 2:
        raise SystemExit(__doc__)
    chef, ordre, reste = Chef(args[0]), args[1], args[2:]
    if ordre in ("importer", "pieges") and reste:
        p = Path(reste[0])
        faits = C.lire(p) if p.suffix == ".jsonl" else json.loads(p.read_text(encoding="utf-8")).get("faits", [])
        if ordre == "importer":  # les pièges sont des faits de l'équipe ; tout le reste : contrôle de /proposer, quarantaine, relecture de la page par le chef
            ajoutes, refuses = chef.importer_relu(faits)
            print(f"{ajoutes} fait(s) ajouté(s) en quarantaine (relus par le chef avant tout prêt) sur {len(faits)}, {refuses} refusé(s) (sans preuve de page publique, page inconnue ou non publiée)")
        else:
            print(f"{chef.importer(faits, True, reste[1] if len(reste) > 1 else '')} fait(s) ajouté(s) sur {len(faits)}")
    elif ordre == "inviter" and reste:
        adresse = reste[1] if len(reste) > 1 else f"http://127.0.0.1:{PORT}"
        cle = chef.inviter(reste[0])
        fiche = chef.dossier / "invitations" / f"{reste[0]}.json"
        C.ecrire_atomique(fiche, json.dumps({"adresse": adresse, "cle": cle}))
        print(f"Invitation écrite dans {fiche} : à donner seulement à cette personne.")  # la clé n'est jamais affichée
    elif ordre == "retirer" and reste:
        print("retiré" if chef.retirer(reste[0]) else "volontaire inconnu")
    elif ordre == "remettre" and reste:
        if chef.remettre(reste[0]):
            # une sanction (preuves inventées, pièges confirmés) n'est pas effacée : on la dit, elle peut le faire retirer de nouveau
            refus, rates = (chef.db.execute(q, (reste[0],)).fetchone()[0] for q in ("SELECT COUNT(*) FROM refus WHERE volontaire=?", "SELECT COUNT(*) FROM avis WHERE volontaire=? AND sens='pour' AND tache IN (SELECT tache FROM pieges)"))
            print("remis" + (f" ; attention : {refus} preuve(s) refusée(s) et {rates} piège(s) raté(s) restent comptés, il peut être retiré de nouveau" if refus or rates else ""))
        else:
            print("rien à remettre")
    elif ordre == "servir":
        servir(chef, reste[0] if reste else "127.0.0.1", int(reste[1]) if len(reste) > 1 else PORT)
    elif ordre == "etat":
        print(json.dumps({**chef.etat(), "detail_volontaires": chef.volontaires()}, ensure_ascii=False, indent=1))
    elif ordre == "a_trancher":
        print(json.dumps(chef.a_trancher(), ensure_ascii=False, indent=1))
    elif ordre == "trancher" and len(reste) == 2:
        chef.trancher(int(reste[0]), reste[1])
        print("décision enregistrée")
    elif ordre == "retirer_faits" and reste and reste[1:] in ([], ["annuler"]):
        n = chef.retirer_faits(json.loads(Path(reste[0]).read_text(encoding="utf-8")), bool(reste[1:]))
        print(f"{n} fait(s) {'remis' if reste[1:] else 'retirés'}")
    elif ordre == "exporter":
        for nom, faits in (("validee", chef.validee()), ("a_valider", chef.a_valider())):
            C.ecrire_jsonl(chef.dossier / f"{nom}.jsonl", faits)
            print(f"{nom}.jsonl : {len(faits)} fait(s)")
    elif ordre == "site" and reste:  # puis : site/web.py preparer FICHIER DOSSIER_DU_SITE
        faits = chef.pour_site()
        C.ecrire_jsonl(Path(reste[0]), faits)
        C.ecrire_atomique(Path(reste[0]).parent / A.FICHIER, json.dumps({f["id"]: f["categorie"] for f in faits if f.get("categorie") in A.NOMS}))
        C.ecrire_atomique(Path(reste[0]).parent / A.RAYONS, json.dumps({f["id"]: f["rayon"] for f in faits if "rayon" in f}))
        print(f"{reste[0]} : {sum(f['statut'] != 'en_attente' for f in faits)} validé(s), {sum(f['statut'] == 'en_attente' for f in faits)} en attente")
    elif ordre == "preuves" and len(reste) == 2:
        print(f"{chef.preuves_auteur(reste[1], C.lire(Path(reste[0])))} preuve(s) à contrôler ; la boucle du chef les relit")
    elif ordre == "votes" and reste:
        votes, differes = lire_votes(Path(reste[0])), []
        print(f"{chef.votes_site(votes, differes)} avis du site noté(s) (indication pour l'équipe), {len(differes)} remis au prochain lot")
        if len(reste) > 1 and (seq := dernier_seq(votes, differes)) > 0:  # accusé de réception : le site n'enverra plus que la suite ; sans ligne numérotée, l'accusé ne change pas
            journal = next((v["journal"] for v in votes if isinstance(v, dict) and isinstance(v.get("journal"), str) and len(v["journal"]) <= 64), None)  # l'identifiant du journal du site, repris tel quel
            C.ecrire_atomique(Path(reste[1]), json.dumps({"seq": seq, **({"journal": journal} if journal else {})}))
    elif ordre == "ranger" and reste:
        print(f"{chef.ranger(C.lire(Path(reste[0])))} fait(s) rangé(s) dans leur catégorie")
    elif ordre == "limite" and len(reste) == 2:
        l = chef.limites()
        l[reste[0]] = int(reste[1])
        C.ecrire_atomique(chef.dossier / "limites.json", json.dumps(l))
        print(f"{reste[0]} : {reste[1]} envoi(s) par jour")
    elif ordre == "regler" and len(reste) == 2 and reste[0] in REGLAGES_CHEF and reste[1] in ("oui", "non"):
        try:
            r = json.loads((chef.dossier / "reglages.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            r = {}
        C.ecrire_atomique(chef.dossier / "reglages.json", json.dumps({**r, reste[0]: reste[1] == "oui"}))
        print(f"{reste[0]} : {reste[1]}")
    elif ordre == "recontrole" and reste in ([], ["oui"], ["non"]):
        if reste:
            with chef.ecrire() as db:
                db.execute("INSERT INTO meta VALUES('recontrole', ?) ON CONFLICT(cle) DO UPDATE SET valeur=excluded.valeur", ("1" if reste[0] == "oui" else "0",))
        e = chef.etat_recontrole()
        print(f"recontrôle {'allumé' if e['actif'] else 'éteint'} ; {e['a_revoir']} fait(s) à revoir ; {len(e['a_recontroler'])} à recontrôler")
        for n in e["a_recontroler"]:
            print(f"C{n['id']}  {n['motif']}  {n['preuve']}  {n['texte']}")
    elif ordre == "role" and len(reste) == 2 and reste[1] in CHEMINS:
        print(f"{reste[0]} : {reste[1]}" if chef.role(reste[0], reste[1]) else "volontaire inconnu")
    elif ordre == "generation" and len(reste) <= 1 and reste in ([], ["nouvelle"]):
        print(chef.nouvelle_generation() if reste else chef.generation())
    elif ordre in ("confiance", "proprietaire", "equipe") and len(reste) == 2 and reste[1] in ("oui", "non"):
        print(f"{reste[0]} : {ordre} {reste[1]}" if getattr(chef, ordre)(reste[0], reste[1] == "oui") else "rien changé : clé inconnue, ou déjà comme ça")
    elif ordre == "rejuger":
        print(f"{chef.rejuger()} fait(s) validé(s)")
    elif ordre == "videos" and len(reste) <= 1:  # sans fichier : où en est la liste
        if reste:
            n, deja, refusees = chef.ajouter_videos(Path(reste[0]).read_text(encoding="utf-8-sig").splitlines())
            print(f"{n} vidéo(s) ajoutée(s), {deja} déjà dans la liste, {len(refusees)} refusée(s)", *refusees, sep="\n  ")
        print(json.dumps(dict(chef.db.execute("SELECT etat, COUNT(*) FROM videos GROUP BY etat").fetchall()), ensure_ascii=False))
    elif ordre == "chaine" and len(reste) == 5 and reste[0] == "ajouter" and reste[4] in ("oui", "non"):
        try:
            print(f"{chef.suivre_chaine(*reste[1:4], reste[4] == 'oui')} : suivie")
        except ValueError as e:
            raise SystemExit(str(e))
    elif ordre == "chaine" and len(reste) == 2 and reste[0] == "retirer":
        print(f"{reste[1]} : plus suivie" if chef.oublier_chaine(reste[1]) else "chaîne inconnue")
    elif ordre == "annoncer" and len(reste) == 1:
        print(f"{chef.version_publiee(reste[0])} annoncée aux Argoveil connectés")
    elif ordre == "pannes":
        lignes = chef.db.execute("SELECT jour, nom, code, n FROM pannes ORDER BY jour DESC, n DESC").fetchall()
        print("\n".join(f"{p['jour']}  {p['nom']}  {p['code']}  {p['n']} fois" for p in lignes) or "aucune panne signalée")
    elif ordre == "a_regarder" and reste in ([], ["vu"]):
        print("\n".join(chef.a_regarder(bool(reste))) or "rien à regarder")
        print("noté comme traité" if reste else "\n".join(f"{x['nom']}  {x['pc']}" for x in chef.db.execute("SELECT * FROM pcs ORDER BY nom")))
    elif ordre == "mesures":
        lignes = chef.db.execute("SELECT nom, cle, SUM(n) n, SUM(s) s, SUM(echecs) e FROM mesures GROUP BY nom, cle ORDER BY nom, s DESC").fetchall()
        print("\n".join(f"{x['nom']}  {x['cle']} : {x['n']} fois, {x['s'] / x['n']:.1f} s en moyenne, {x['e']} échec(s)" for x in lignes) or "aucune mesure reçue")
    elif ordre == "relancer":
        print(f"{chef.relancer()} tâche(s) remise(s) en file")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
