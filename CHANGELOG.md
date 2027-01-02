# Suivi des versions

Français | [English](CHANGELOG.en.md)

La plus récente est en haut. Le programme d'installation se trouve dans la page des [versions](../../releases).

## 0.9.89 — 02/01/2027

- **Plus de faits acceptés depuis les documentations officielles.** Une partie de l’aide d’Autodesk (Maya, 3ds Max…) compte maintenant comme une documentation d’éditeur. Une réponse placée sous une question de panne simple, comme « Pourquoi je n’arrive pas à enregistrer ? », n’est plus écartée à cause du « pas » du titre. Une ligne d’une liste précédée de « À ne pas faire : », ou une phrase sous un titre comme « Comment ne pas… ? », n’est plus écartée : ces mots sont gardés devant le fait, par exemple « À ne pas faire : ouvrir tous les ports ». Si tu participes à la base commune et que tu avais déjà la phrase seule, l’écran montre la version complète à sa place ; rien n’est effacé chez toi.
- **Un nom plus juste dans « Attend son tour ».** « Anciens faits à rechercher » devient « Faits à chercher encore » : ce sont souvent des faits récents. Cette ligne compte les faits non prouvés des sujets que tu ne suis pas et d’anciens faits à relire ; « Faits à chercher plus loin » compte ceux des sujets que tu suis. Seul le nom change.
- **Les recherches et les traductions passent avant la vidéo suivante.** Argoveil analyse une vidéo, puis termine les recherches et les traductions en attente avant d’en commencer une autre, sauf les deuxièmes recherches (voir ci-dessous). Avant, les faits à chercher encore et les traductions n’avançaient que d’un paquet entre deux groupes de vidéos, et ils s’entassaient. Une vidéo que tu viens de coller attend donc aussi, comme celles des comptes que tu suis. Après la mise à jour, il finit d’abord ce qui attend déjà : s’il y en a beaucoup, la prochaine vidéo peut attendre des heures, parfois plus d’un jour. Les vidéos ne restent pas bloquées pour autant. Une recherche ou une traduction qui échoue est reprise plus tard ou laissée de côté. Si la recherche web est saturée, les recherches reprennent une heure après et le reste continue. Les faits confiés à tes autres machines ne sont pas attendus. Si le quota ChatGPT réservé aux recherches est épuisé, les vidéos continuent. Si un sujet est « En priorité », les faits des autres sujets attendent la fin des vidéos, comme avant.
- **La deuxième recherche passe en dernier.** Un fait difficile à prouver avait droit à deux recherches de suite. La deuxième réussit rarement : environ 1 fois sur 100 sur un PC suivi pendant quatre jours. Comme elle était lancée très souvent, elle a quand même fourni plus d’un tiers des faits prouvés par ces deux recherches. Elle attend maintenant qu’il n’y ait plus rien d’autre à faire : ni vidéo, ni travail pour la base commune. Les premières recherches avancent plus vite et rien n’est abandonné, mais ces preuves-là arriveront plus tard, et rarement si ton PC a toujours du travail. « Attend son tour » compte ces deuxièmes recherches sur une ligne à part. Un fait confié à une autre de tes machines reçoit encore les deux de suite.

## 0.9.88 — 01/01/2027

- **Moins de faits en double.** Argoveil relit parfois la même page sous un autre sujet, et la même phrase entrait alors une deuxième fois dans ta base. Une phrase déjà vérifiée est maintenant reconnue, même avec le nom du logiciel devant. La base commune fait de même pour une longue phrase répétée dans la documentation d’un même logiciel. Dans ta base, rien n’est effacé : les doublons déjà là restent.
- **Le nom du logiciel est écrit plus souvent.** Quand un PC sans sujet lit une documentation officielle, environ la moitié des faits ne disaient pas de quel logiciel ils parlaient. Quand la page le donne, son nom passe maintenant devant : « FFmpeg : La taille de la fenêtre… ».
- **Moins de réponses hors sujet.** Avec la recherche par le sens, les faits trop éloignés de ta question sont retirés de la réponse de l’accueil, quelques secondes après Entrée, et des réponses données à ton IA. Si aucun fait ne convient, Argoveil le dit au lieu de remplir la liste. L’onglet de la base montre toujours tout.
- **Moins de traductions refusées à tort.** Le contrôle des mots à garder prenait parfois un morceau de phrase, comme « (ren) » ou « note: this », pour un mot à taper, et refusait une traduction correcte. Ces cas passent maintenant.

## 0.9.87 — 01/01/2027

- **Les mots à taper restent en anglais dans les traductions.** Une traduction pouvait changer un nom de réglage : « model: haiku » devenait « modèle : haiku », et la recopier ne marchait pas. L’IA reçoit maintenant la liste des mots à garder, et une traduction qui en perd un est refusée. Environ 1 traduction commune sur 100 est concernée : elles sont oubliées et l’IA les refait ; si elle se trompe encore, la phrase reste en anglais. Un nombre rond comme « 1,000 » s’écrit maintenant « 1 000 ». Seules les tournures faciles à reconnaître sont contrôlées ; la phrase d’origine reste toujours visible.
- **« À vérifier » dit ce qui a déjà été cherché.** Argoveil pouvait afficher « Rien à faire » alors que des milliers de faits restaient dans « À vérifier ». L’écran indique maintenant combien ont déjà été cherchés ou écartés sans preuve suffisante, et combien attendent encore une recherche.
- **Avec une carte AMD, l’analyse des vidéos prend moins de mémoire vive.** Le moteur qui lit les images réservait près de 5 Go au démarrage pour une très grande image qu’il ne lit jamais : il ne le fait plus. La partie qui cale les mots sur le son traite maintenant un passage à la fois, avec les mêmes mots et les mêmes temps sur l’essai, et rend sa mémoire avant la lecture des images. Sur un PC de 32 Go partagé avec un serveur de jeu, la mémoire pouvait manquer et des vidéos échouaient.
- **Les résultats s’affichent pendant que tu tapes.** À l’accueil et dans « Savoir », les faits qui contiennent tes mots apparaissent dès la troisième lettre, après une courte pause dans la frappe. Cette première recherche se fait par les mots, sans lancer l’IA. Appuie sur Entrée ou sur « Chercher » pour chercher aussi par le sens, comme avant.
- **Des faits aux titres plus clairs.** Quand un PC sans sujet lisait une documentation officielle, le fait commençait par une recherche en anglais et une adresse de site (« Colour, shading and light · docs.krita.org »). Ce n’est plus le cas pour les nouveaux faits ; les anciens ne changent pas.

## 0.9.86 — 28/12/2026

- **Un PC sans sujet aide à remplir les catégories presque vides.** Il regarde où la base commune a le moins de faits vérifiés (aujourd’hui le dessin, la musique et la vidéo), puis lit la documentation officielle de ces domaines. Quatre documentations de logiciels gratuits s’ajoutent pour cela : Kdenlive, Audacity, Ardour et Krita. Il le fait un tour sur deux : tes vidéos et le reste avancent entre deux. Si tu as choisi des sujets, rien ne change. La cuisine attend encore : aucun site de cuisine ne fait partie des sources de confiance.
- **La base commune avance plus à chaque tour.** Ton PC vérifie maintenant jusqu’à 10 faits à chaque tour au lieu de 5 : sur un PC mesuré, préparer l’IA et échanger prenait plus de temps que les vérifications. Un PC sans carte graphique avec le petit Qwen reste à 5.
- **Les échanges continuent pendant que tu travailles dans Blender.** Quand Blender ou un autre logiciel connu de 3D, de montage ou de dessin prend la carte graphique, Argoveil envoie encore tes faits prouvés et reçoit ceux des autres, toutes les dix minutes au plus, sans lancer l’IA. Pendant un jeu ou en plein écran, tout s’arrête comme avant. La version légère n’est pas concernée.
- **Une phrase de la documentation officielle suffit comme preuve.** Avant, le serveur attendait souvent une deuxième preuve sur un autre site, qui n’existe presque jamais pour ces phrases : des faits restaient bloqués et les PC les revérifiaient pour rien. Le serveur relit lui-même la page et refuse une phrase coupée. Un seul PC suffit alors, sans deuxième vérification. Cela vaut pour une liste fixe de documentations écrites par l’éditeur du logiciel, jamais pour les wikis ni GitHub.
- **Ton PC sait de quoi parle le fait qu’il vérifie.** Une phrase comme « ajoutez un délai » arrive maintenant avec le titre de sa page. Il cherche donc au bon endroit.

## 0.9.85 — 28/12/2026

- **Une documentation traduite n’est plus lue deux fois.** Quand une page existe aussi en anglais, Argoveil lit maintenant la version anglaise. Avant, la même page pouvait être lue en français puis en anglais, et vérifiée deux fois. Les faits déjà là ne sont pas retirés, et un lien que tu donnes toi-même reste lu.
- **Les traductions des faits communs sont partagées.** Chaque PC traduisait les mêmes phrases de son côté, et un PC réglé sur « ChatGPT seul » n’en traduisait aucune. Quand une phrase validée a déjà été traduite, tu reçois maintenant le français avec la base commune, et la phrase d’origine reste visible. Les autres arrivent en anglais ; ton PC les traduit s’il a le modèle local. Une traduction qui change un chiffre ou une commande est refusée.
- **Une vidéo refusée « pour un robot » est réessayée une fois.** Au moins 6 heures plus tard, Argoveil la remet à la fin de la file, une vidéo à la fois. Si elle échoue encore, elle reste dans les échecs.
- **Une page trop lente ne bloque plus la vérification.** Un site qui envoyait sa page au compte-gouttes pouvait retenir Argoveil très longtemps. Si le téléchargement dépasse 90 secondes, la page est abandonnée. Et si une tâche reste bloquée 40 minutes, Argoveil note l’endroit exact dans son journal d’erreurs, pour pouvoir le corriger.
- **La base commune n’accepte plus de code seul.** Une ligne de commande sans explication, ou des cases de tableau sans phrase, ne voulaient rien dire une fois sorties de leur page. Le serveur les refuse maintenant ; il peut aussi écarter quelques bons faits très courts. Les faits déjà là restent.
- **Les nouveaux faits communs disent de quoi ils parlent.** Quand la page a des titres, le serveur prend celui de la partie citée, avec le titre de la page. Le texte du fait ne change pas.

## 0.9.84 — 28/12/2026

- **Des sous-sujets plus clairs dans le ciel.** Si ton PC a une carte graphique et le modèle local, Argoveil range les faits dans des sous-sujets livrés avec lui, comme « Redstone et mécanismes », au lieu de les grouper par ressemblance. Une catégorie change quand la plupart de ses faits sont rangés. La base commune en profite à mesure que ses faits sont rangés. L’IA peut se tromper de sous-sujet pour certains faits, et le premier rangement peut durer plusieurs minutes.
- **La base commune se cherche aussi par le sens.** Dans « Savoir », la recherche dans la base commune ne trouvait que les faits contenant tes mots. Elle trouve maintenant aussi ceux qui parlent du même sujet avec d’autres mots, si la recherche par le sens est installée. Argoveil prépare ces faits peu à peu : au début, seule une partie est trouvée ainsi.
- **L’accueil met les réponses les plus utiles en tête.** Si la recherche par le sens est installée, un petit modèle relit les premiers résultats et les remet en ordre quelques secondes après ta question, comme dans « Savoir ».
- **La recherche par le sens ne s’arrête plus à 50 faits.** Dans « Savoir », les suivants sont maintenant dans la liste, après les plus proches. Si tu participes à la base commune, elle cherche aussi dans tes documents. Ce calcul se fait sur ton PC, rien n’est envoyé.
- **Un bouton pour apprendre ce qui manque.** Sous chaque réponse de l’accueil, « Apprendre ce sujet en continu » ouvre « Mes sujets » avec ta question déjà écrite. Rien ne change tant que tu n’as pas cliqué sur « Enregistrer ».
- **La base commune reconnaît mieux une phrase déjà vérifiée.** Une longue phrase prise sur la même page pouvait être ajoutée une seconde fois, par exemple quand il manquait le point final. Le serveur la refuse maintenant comme doublon. Les doublons déjà présents restent.
- **Sans carte graphique, l’IA du PC prend le relais de ChatGPT.** Avec la version légère et « ChatGPT et l’IA du PC », ChatGPT fait maintenant tout, vidéos comprises, jusqu’à la limite de quota choisie dans Réglages. Ensuite, l’IA du PC vérifie des faits de la base commune, lentement, jusqu’au retour de ChatGPT. Il faut avoir choisi « Base commune » et installé la version légère. Si tu avais déjà ce choix avec la version légère, Argoveil y utilisera donc ton quota ChatGPT.

## 0.9.83 — 28/12/2026

- **Un site qui répond mal n’arrête plus la tâche.** Quand un site envoyait une réponse mal formée, la tâche en cours s’arrêtait. Argoveil le traite maintenant comme un site en panne et continue avec le reste.
- **La base commune et ton propre travail passent chacun leur tour.** Si tu participes à la base commune, Argoveil fait une tâche pour elle, puis une pour toi. Avant, elle attendait souvent 30 minutes. Tes propres tâches peuvent donc prendre plus de temps. Un PC sans carte graphique adaptée et sans ChatGPT continue d’aider seulement la base commune. Le réglage caché qui réservait un PC à la base commune n’existe plus.

## 0.9.82 — 27/12/2026

- **Une longue vidéo n’est plus signalée comme bloquée.** Argoveil prévient la base commune quand une tâche n’avance plus depuis 45 minutes. Il comptait à tort une vidéo dont l’analyse dure plus longtemps, alors qu’elle avançait image par image.
- **Le titre des vidéos remplace leur code.** Pendant le tri et la vérification, l’accueil affichait un code comme « dQw4w9WgXcQ ». Il montre maintenant le titre de la vidéo, et la liste des vidéos aussi. Si Argoveil ne connaît pas le titre, il le dit et garde le code à côté.
- **Un message clair quand Codex manque.** Si tu as choisi ChatGPT sans avoir Codex sur ton PC, Argoveil écrivait seulement « Codex introuvable ». Il dit maintenant quoi faire : installer l’application Codex d’OpenAI et te connecter, ou choisir une autre IA dans les Réglages.
- **Les détails du travail sont traduits dans la version anglaise.** Des lignes comme « 3 vidéos à regarder » y restaient en français. Le texte de tes faits, lui, n’est pas modifié.
- **Une panne de GitHub n’est plus appelée « limite ».** Quand GitHub ne marche pas, Argoveil le dit et réessaie une heure plus tard, comme avant.
- **Plus de faits vérifiés rejoignent la base commune.** Un fait venu de TikTok, d’Instagram ou d’un petit site restait chez toi, même prouvé ensuite par une page connue, comme le wiki de Minecraft. Il est maintenant partagé avec cette page de preuve. Son lien d’origine n’est jamais envoyé. Tes documents, les liens privés et les données privées restent chez toi, comme avant.
- **Tes autres machines cherchent aussi ces faits-là.** Si tu as coché « Mes autres machines aident à vérifier », elles reçoivent le fait sans son lien d’origine.

## 0.9.81 — 27/12/2026

- **« Attend son tour » compte aussi la suite de la tâche en cours.** Argoveil traduit les faits par paquets de 100. Pendant un paquet, la ligne « Faits à traduire » disparaissait, même s’il en restait des milliers. Elle reste maintenant affichée avec le nombre de faits qui attendent après ce paquet. C’est pareil pour les vérifications, les pages, les documents, le tri et la recherche poussée.
- **Une page déjà lue n’est plus recalculée.** Pour trouver les bons passages d’une page web, Argoveil refaisait tout le calcul à chaque fait. Il garde maintenant ce calcul sur ton PC (environ 240 Mo au plus) et ne refait que ce qui a changé dans la page. Les passages choisis restent les mêmes.
- **Les petites tâches démarrent plus vite.** L’échange avec tes autres machines, la traduction ou le suivi des logiciels relisaient d’abord toute la base, pendant plusieurs secondes, sans en avoir besoin.
- **Argoveil envoie ses durées de travail et ses erreurs, et tu peux refuser.** Si tu participes à la base commune, ton PC envoie le temps et les échecs de chaque tâche, le type de chaque erreur et l’endroit du code où elle arrive, les tâches qui n’avancent plus, le nombre de vidéos qu’Argoveil n’a pas su analyser, et le genre de PC (carte graphique, mémoire, IA choisie). Cela sert à trouver ce qui bloque ou ralentit Argoveil. Jamais un fait, un sujet, une question, une adresse, un nom ni le texte de l’erreur. L’accueil l’annonce d’abord, et rien n’est compté avant. La case est cochée au départ : tu peux la décocher là ou dans Réglages.

## 0.9.80 — 27/12/2026

- **Le suivi des logiciels ne s’arrête plus au bout d’une vingtaine.** Sans clé, GitHub accepte 60 demandes par heure, et Argoveil attendait ensuite une heure. Les logiciels déjà connus sont maintenant contrôlés par leurs pages GitHub, qui ne comptent pas dans cette limite. Sur une vraie liste, 202 logiciels sur 214 sont passés d’un coup, en moins de deux minutes. Les nouveaux et ceux qui ont changé passent encore par la limite : ils peuvent attendre une heure ou plus.
- **Le détail de la tâche dit pourquoi le suivi s’arrête.** Quand la limite de GitHub est atteinte ou que GitHub ne répond pas, Argoveil écrit combien de logiciels restent à regarder dans une heure. Tu le vois en ouvrant la tâche dans « Dernières tâches finies ».

## 0.9.79 — 27/12/2026

- **Une seule base quand tu participes à la base commune.** Dans « Savoir », « Ma base » laisse sa place à la base commune, et tes faits vérifiés sur une page publique y sont envoyés tout seuls, puis validés. Une recherche ne montre plus deux fois le même fait, une fois avec ta phrase et une fois avec celle de la page. « À vérifier » garde ce qui n’a pas encore de preuve suffisante. « Seulement sur ce PC » garde tes documents et tes faits vérifiés qui ne sont pas dans la base commune, par exemple à cause d’une donnée privée. Rien n’est effacé. Si tu gardes tout chez toi, rien ne change.
- **Un écran de suivi plus simple.** « En ce moment » montre une seule tâche, avec un seul compteur et une seule barre. Ce qui attend est rangé à part, sous « Attend son tour », avec le nombre de faits, de pages ou de vidéos. Les cases numérotées ont disparu, et les dernières tâches finies sont repliées dans « Détails du travail ».
- **Un vrai compteur pour la base commune.** Argoveil affiche « 1 sur 20 faits vérifiés », puis « 2 sur 20 », dès qu’un fait est terminé. Le total est le nombre de faits prévus pour ce passage : 5 au plus sur la plupart des PC. Les faits qui n’ont pas pu être vérifiés sont comptés à part. Ce compteur remplace celui des faits vérifiés dans la journée.
- **L’étape de chaque fait est écrite.** Tu vois si Argoveil cherche sur le web, lit une page, choisit les passages utiles, attend la réponse de l’IA ou fait contrôler la preuve par le serveur. Dans « Détails du travail », chaque fait en cours a sa ligne.
- **Les anciens faits et les traductions avancent enfin.** La recherche poussée des anciens faits et la traduction des faits communs attendaient qu’il n’y ait plus aucune vidéo. Sur un PC bien rempli, leur tour ne venait presque jamais. Argoveil fait maintenant un paquet de chacun entre deux paquets de vidéos. Une vidéo que tu demandes passe toujours devant.
- **Un message clair quand ChatGPT ne répond pas.** Argoveil écrit « ChatGPT n’a pas répondu à temps », au lieu d’un long texte technique avec des noms de dossiers.

## 0.9.78 — 27/12/2026

- **ChatGPT muet ne bloque plus Argoveil.** Une demande restée sans réponse bloquait tout pendant 15 minutes. Elle est maintenant coupée bien plus tôt, au bout de 2 minutes environ si ChatGPT te répond d’habitude en moins d’une minute, puis refaite une fois avec deux fois plus de temps. Si elle échoue encore, un autre PC vérifiera ce fait et le tien passe au suivant. Après trois échecs, Argoveil s’arrête un moment et réessaie au bout de 1, 2, 5, puis 10 minutes.
- **Un suivi détaillé, quelle que soit la tâche.** Dans « Détails du travail », tu vois la tâche en cours et ses dernières lignes, avec chaque fait vérifié et son résultat. Une case « Base commune » compte les faits vérifiés aujourd’hui, et une liste montre les dernières tâches finies, avec leur durée.
- **Moins d’attente après une panne.** Une tâche arrêtée plusieurs fois de suite est réessayée au bout de 10 minutes au lieu de 30. Quand ton PC n’arrive plus à vérifier les faits des autres, par exemple si la recherche web est en panne, il réessaie au bout de 10 minutes au plus, au lieu d’une heure.
- **« ChatGPT seul » sans carte graphique vérifie beaucoup plus vite.** Avant, le processeur choisissait lui-même les passages de chaque page à montrer à ChatGPT, et cela pouvait prendre 40 secondes par page. ChatGPT reçoit maintenant plus de passages, choisis en un instant. Sur 277 vraies pages, la bonne phrase est gardée 256 fois, au lieu de 242. En échange, ChatGPT lit deux à trois fois plus de texte par page : ton quota baisse plus vite.
- **Les machines du créateur d’Argoveil vérifient plusieurs faits à la fois avec « ChatGPT seul ».** Leurs demandes partent ensemble à ChatGPT, jusqu’à 20 faits par passage. Rien ne change pour les autres PC, qui vérifient un fait à la fois.
- **Les machines du créateur d’Argoveil comptent aussi le temps passé et les échecs par opération**, pour trouver ce qui est lent. Seuls des nombres et des noms d’opérations partent, jamais un fait, un sujet ou un lien. Les autres PC ne comptent et n’envoient rien de cela.

## 0.9.77 — 27/12/2026

- **Sans sujet, ton PC fait grandir la base commune avec les faits qu’il a déjà trouvés.** Si tu as choisi la base commune, Argoveil continue de chercher la preuve de ses faits même quand leur sujet n’est plus dans ta liste. Avant, ces faits restaient bloqués, avec un message qui demandait de leur donner un but. Ceux qu’il arrive à prouver partent dans la base commune, sauf s’ils viennent d’une source privée. Un sujet que tu mets en pause reste en pause.
- **Retirer un sujet ne met plus de côté les faits qui attendaient leur vérification.** Avec la base commune, ils sont vérifiés comme les autres. Ceux mis de côté avant cette version ne sont pas repris.
- **« ChatGPT seul » sans carte graphique aide enfin aux faits confiés par tes autres machines.** Avant, le serveur ne les proposait pas à un PC réglé ainsi.
- **Partager ses faits ne réduit plus l’aide aux autres.** Un PC inscrit depuis moins de 7 jours peut faire 200 vérifications par jour. Les faits qu’il partageait étaient comptés dedans, il recevait donc moins de faits à vérifier. Ils ne comptent plus.
- **Un PC en panne ne tourne plus en boucle.** Si une seule page est illisible, Argoveil passe tout de suite au fait suivant. Si la recherche web ou le serveur ne répond plus trois fois de suite, il fait autre chose et réessaie après 2 minutes, puis de moins en moins souvent, au moins une fois par heure. Il signale aussi le type de panne à la base commune, sans rien dire de tes faits, pour qu’elle puisse être corrigée.

## 0.9.76 — 27/12/2026

- **Argoveil peut continuer sans sa fenêtre.** La première fois que tu fermes la fenêtre, il te demande s'il doit continuer à travailler, réduit près de l'horloge, ou se fermer complètement. Un clic sur l'icône rouvre la fenêtre. Ton choix se change dans Réglages, « Langue et mises à jour ».
- **Démarrer réduit.** Si tu coches « Ouvrir Argoveil quand Windows démarre », tu choisis aussi s'il s'ouvre avec sa fenêtre ou réduit. La question posée à la première fermeture le propose aussi.
- **Les machines du propriétaire du serveur ne sont plus freinées par la limite de leur connexion.** Quand plusieurs de ces machines partageaient la même connexion internet, leurs faits prouvés restaient bloqués si trop de faits attendaient déjà une vérification. Les limites restent les mêmes pour tous les autres, et chaque fait est contrôlé comme avant.
- **Pages déplacées.** Quand une page de documentation change d’adresse en passant par un autre site connu, le serveur commun la retrouve, à condition d’arriver sur le même site qu’au départ. Avant, ses faits attendaient sans fin.

## 0.9.75 — 26/12/2026

- **Le serveur commun prépare le travail.** Quand il donne un fait à vérifier, il y joint les pages des documentations de Claude Code ou de Paper qui semblent en parler. Argoveil les lit d'abord et ne cherche sur le web que si elles ne suffisent pas. Dans le doute, le serveur n'en joint aucune.
- **Moins de recherches web.** Pour un fait difficile, Argoveil cherche dans les principaux sites reconnus du sujet en une seule fois, au lieu d'une recherche par site.
- **Plus d'anciens faits vérifiés par tes autres machines.** Certains restaient sur ton PC parce qu'Argoveil ne savait pas si leur vidéo YouTube était publique. Il le demande maintenant, une fois par vidéo. Les faits d'une vidéo privée ou non répertoriée restent chez toi.

## 0.9.74 — 26/12/2026

- **Chercher plus longtemps.** Dans Réglages, « Moteur et modèles », tu peux coller une clé gratuite Keenable, TinyFish ou GitHub. Quand un moteur de recherche arrive à sa limite, Argoveil passe au suivant au lieu de s'arrêter. Les clés restent dans le coffre de Windows. Sans clé, rien ne change.
- **Le suivi des logiciels n'attend presque plus.** Argoveil demande les noms de versions par « git », qui ne compte pas dans la limite de 60 demandes par heure de GitHub. Il n'interroge le service limité que pour les logiciels qui ont bougé, et une fois par semaine pour les autres.
- **Lire les pages qui paraissent vides.** Quelques pages ne s'affichent que dans un vrai navigateur. Argoveil peut maintenant les ouvrir avec Obscura, à télécharger dans Réglages si tu le veux (73 Mo).

## 0.9.73 — 26/12/2026

- **Le suivi de logiciels ne se bloque plus sur un projet.** Quand GitHub refusait une recherche annexe, le suivi s'arrêtait et reprenait toujours sur le même projet. Il continue maintenant avec les suivants et refait cette recherche un autre jour.

## 0.9.72 — 26/12/2026

- **Une étape en panne ne bloque plus le reste.** Avant, une seule étape qui s'arrêtait plusieurs fois retenait tout pendant 30 minutes. Elle est maintenant mise de côté seule, tes vidéos et vérifications continuent, et l'accueil te dit laquelle attend, avec « Réessayer maintenant ». Si les mises à jour automatiques sont activées, une réparation est installée sans attendre la fin de ce délai.

## 0.9.71 — 26/12/2026

- **L'étape « Tes autres machines » fonctionne.** Dans la 0.9.70, elle s'arrêtait sur une erreur et bloquait le reste chez ceux qui avaient coché la case.
- **Décocher « Mes autres machines aident à vérifier » reprend toujours tes faits.** Si le serveur était injoignable, ou si l'envoi était en cours, des faits pouvaient rester sur le serveur jusqu'à 8 jours. Argoveil arrête maintenant l'envoi et réessaie jusqu'à les avoir repris, y compris quand tu choisis « Garder chez moi ».

## 0.9.70 — 26/12/2026

- **Tes autres machines répondent sans attendre.** L'envoi de tes anciens faits et le retour des réponses attendaient jusqu'à 30 minutes, avec l'étape « Base commune ». Ils passent maintenant entre deux tâches, et dès que tu coches la case. Tous tes anciens faits à revoir partent d'un coup, au lieu de 200 à la fois.

## 0.9.69 — 26/12/2026

- **ChatGPT : moins de temps perdu quand Codex ne répond pas.** Une demande restée 15 minutes sans réponse était refaite aussitôt : jusqu'à 30 minutes perdues. Elle ne l'est plus. Argoveil note aussi la durée de chaque demande, sans son contenu, pour choisir plus tard un délai plus juste.
- **Tes autres machines vérifient tes faits.** Si tu as plusieurs PC reliés et que le propriétaire du serveur les a regroupés, une case (décochée au départ) confie tes anciens faits à revoir à tes autres machines en passant par le serveur. Personne d'autre ne les voit, et ils sont effacés du serveur dès que ta réponse est rangée. Les faits avec une donnée privée, ou dont la source n'est pas publique, ne partent pas.
- **« Reprendre » n'est plus oublié.** Si tu cliquais sur « Reprendre » alors qu'une autre raison de pause durait encore (carte graphique prise, jeu, heures choisies), ton clic était perdu : Argoveil demandait un second clic, ou attendait son délai. Il garde maintenant ton clic et repart dès que c'est possible, jamais pendant un jeu. En attendant, le bouton « Pause » permet de changer d'avis.
- **Les anciens faits à vérifier avancent enfin.** Ils attendaient la fin de toutes les vidéos et de tous les faits neufs : sur un PC bien rempli, leur tour n'arrivait jamais. Quand des faits neufs demandent une recherche plus poussée, une recherche sur deux est maintenant pour les anciens. Une vidéo que tu as demandée passe toujours avant eux.

## 0.9.68 — 26/12/2026

- **L'application en anglais est mieux traduite.** Les catégories de la carte du ciel, la raison pour laquelle un fait reste chez toi et environ 90 messages (sauvegardes, documents, base commune, test de la machine) s'affichaient encore en français. La notification de mise à jour s'affiche maintenant dans ta langue, et un test vérifie que ces messages restent traduits.

## 0.9.67 — 25/12/2026

- **L'accueil dit ce qui attend, et pourquoi.** Il compte les faits dont le sujet n'a pas de but, ceux dont tu as mis le sujet en pause, et les faits vérifiés gardés seulement chez toi. Les sujets sont nommés, et un bouton mène au bon réglage. « Voir ce qui a été partagé » compte maintenant les faits gardés, raison par raison.
- **Base commune : des faits plus clairs.** Un fait reçu sans titre en a maintenant un, tiré de l'adresse de sa page (« Boss bar · minecraft.wiki »). Si ta fenêtre est en français, l'IA de ton PC traduit les faits écrits en anglais, une fois les vidéos finies. La phrase d'origine reste affichée dessous, et c'est elle que lit ton IA branchée. Une traduction qui change un chiffre ou une commande est refusée. La version légère et « ChatGPT seul » gardent les faits en anglais.
- **Base commune : retirer des faits publiés.** Le propriétaire du serveur peut retirer d'anciens faits réécrits qui ne sont plus bien prouvés. Rien n'est effacé et le retrait peut être annulé.

## 0.9.66 — 25/12/2026

- **Ton IA branchée peut proposer un sujet.** Demande-lui d'ajouter un sujet à apprendre ou d'en mettre un en pause : la proposition s'affiche sur l'accueil d'Argoveil, avec « Accepter » et « Refuser ». Rien ne change sans ton clic.
- **« Ma base » ne montre plus que les faits vérifiés** et ce qui vient de tes documents. Les autres sont dans une partie à côté, « À vérifier » : rien n'est effacé, et un fait rejoint ta base si Argoveil trouve une preuve. L'accueil répond avec les faits vérifiés, et signale toujours ce qui est contredit.

## 0.9.65 — 25/12/2026

- **Ouvrir Argoveil quand Windows démarre.** Nouvelle case dans « Réglages », décochée au départ. Utile si le PC redémarre tout seul : Argoveil rouvre sa fenêtre après l'ouverture de ta session et reprend le travail.
- **Vérification : moins de bonnes preuves perdues.** L'IA doit recopier la phrase de la page qui prouve le fait, et Argoveil vérifie que cette phrase y est. Il la refusait si l'IA l'avait raccourcie par « ... », avait oublié un signe de mise en forme, ou si le fait était seulement une commande courte (« /advisor opus »). Argoveil retrouve maintenant le vrai passage dans la page. Un nom écrit avec d'autres majuscules, ou « slash » au lieu de « / », ne fait plus refuser la preuve non plus.
- **Base commune : les chaînes d'un même sujet passent à tour de rôle.** Les vidéos d'une deuxième chaîne attendaient que toutes celles de la première soient données. Dans un même sujet, le serveur prend maintenant une vidéo de chaque chaîne, l'une après l'autre.

## 0.9.64 — 24/12/2026

- **Base commune : des comptes TikTok suivis par le serveur**, en plus des chaînes YouTube. Leurs vidéos vont seulement aux PC à jour (0.9.64). Un fait trouvé dans une de ces vidéos est partagé avec la page qui le prouve comme source ; les faits de tes propres vidéos TikTok restent chez toi, comme avant.

## 0.9.63 — 24/12/2026

- **Base commune : une deuxième lecture au lieu d'une deuxième source.** Un fait traduit ou reformulé depuis la documentation officielle d'un outil restait en attente, car aucun autre site n'en parle. Pour les faits du propriétaire de la base, un autre PC de confiance, avec une carte graphique, relit maintenant la phrase déjà trouvée : si elle dit tout le fait, il est validé, sinon il reste en attente. Mesuré sur 149 faits relus à la main : 77 bons acceptés sur 124, et 2 mal prouvés acceptés sur 25. Les corrections de défauts (« corrigé : … ») sont écartées depuis.
- **Base commune : des chaînes YouTube suivies par le serveur.** Le propriétaire de la base choisit des chaînes ; le serveur les regarde toutes les 6 heures et met leurs nouvelles vidéos dans la liste commune, analysée par les PC qui aident. Un PC de confiance en prend 20 par jour au plus, au lieu de 5.
- **Vidéos communes : seulement pour les PC qui savent les analyser.** Un PC avec une carte graphique mais sans moteur vidéo installé pouvait prendre une vidéo et la garder deux jours sans rien en faire. Les versions plus anciennes n'en reçoivent plus jusqu'à leur mise à jour.

## 0.9.62 — 24/12/2026

- **Version légère : moins de mémoire.** L'IA qui vérifie des faits sur le processeur prend 2,9 Go au lieu de 4,6 (mesuré sur un petit PC). Elle lit environ 10 % moins vite et écrit à la même vitesse.

## 0.9.61 — 24/12/2026

- **Base commune : compteur juste.** L'accueil pouvait afficher « 4 sur 3 pour cette étape ».
- **Base commune : l'avancement se voit.** Pendant la vérification, l'accueil montre le fait en cours (« fait 3 sur 5 ») et le nombre de faits vérifiés aujourd'hui, au lieu de rester sur le même chiffre.
- **Tes faits partagés : phrase plus claire.** « En attente » laissait croire que tes faits n'étaient pas partis. Ils sont bien partagés, mais pas encore validés.

## 0.9.60 — 24/12/2026

- **Mise à jour automatique : moins souvent retardée.** GitHub permet 60 demandes par heure à une même connexion internet. Le suivi des projets s'arrête maintenant quand il en reste moins de 10, pour laisser de la place à la mise à jour d'Argoveil, et continue une heure plus tard.
- **Cartes AMD : plus d'essai de démarrage demandé.** Avec un moteur vidéo branché à la main sur une carte AMD, Argoveil attendait un essai que ces cartes ne peuvent pas faire : ce PC n'analysait rien et ne vérifiait rien pour la base commune.

## 0.9.59 — 24/12/2026

- **Cartes AMD : la vérification garde plus de bonnes preuves.** Argoveil y utilise maintenant le modèle de sens, qui choisit le bon passage dans une page. Mesuré sur une RX 5700 XT avec 120 preuves relues une par une : 43 bonnes preuves gardées sur 75, contre 28 avant ; en échange, 8 mauvaises passent sur 45, contre 2 avant. C'est le niveau mesuré sur une carte NVIDIA RTX 2080 Ti (39 et 9). Choisir le passage prend du temps : environ 17 secondes par preuve au lieu de 12. Ce modèle est installé avec le moteur vidéo.
- **Cartes AMD : images lues plus vite.** 13,4 secondes par lecture au lieu de 15,4, avec un peu plus de mots lus à l'écran. Argoveil propose de mettre à jour le moteur vidéo.
- **Page « Ajouter » plus courte.** Le formulaire pour suivre une chaîne est replié : l'avancement de tes vidéos remonte.

## 0.9.58 — 24/12/2026

- **Moins de bonnes preuves refusées.** Quand le petit relecteur juge qu'une page ne prouve pas tout le fait, l'IA locale relit maintenant l'extrait en cherchant ce qui manque. Si elle ne trouve aucun manque, la preuve est gardée. Mesuré sur des preuves relues une par une : sur 50 bonnes preuves refusées à tort, 12 sont rattrapées ; sur 22 refusées avec raison, 1 passe. Cette relecture prend environ 5 secondes par preuve refusée par le petit relecteur. Mesures faites avec Qwen3.5-9B sur une carte NVIDIA. Rien ne change sans le petit relecteur, avec ChatGPT, ni avec la vérification sur le processeur, qui n'a pas été mesurée.
- **Documentations officielles de Ray et de Xinference reconnues**, pour les faits qui parlent de ces outils et seulement avec les pages « latest ». La plupart des faits « Probable » déjà prouvés par ces pages remontent tout seuls quand Argoveil suit les projets GitHub de ta base ; ceux qui vantent une vitesse ou un gain restent « Probable ». Ces deux sites rejoignent aussi les sites connus du partage.

## 0.9.57 — 24/12/2026

- **La documentation officielle de vLLM est reconnue.** Un fait sur vLLM prouvé par docs.vllm.ai restait « Probable » : ce site manquait dans la liste des documentations officielles. Il compte maintenant comme officiel, pour les faits qui parlent de vLLM et seulement avec les pages « latest » et « stable » : les pages d'anciennes versions peuvent être dépassées. Les faits déjà dans ta base sont remontés tout seuls au prochain suivi des projets GitHub. Ce site rejoint aussi les sites connus du partage.
- **Adresses piégées refusées.** Une adresse qui contient un retour en arrière (« /../ ») ou une barre inversée ne peut plus compter comme la documentation officielle d'un outil. Le partage la refusait déjà.

## 0.9.56 — 24/12/2026

- **Base commune mieux rangée.** Les faits partagés arrivent sans catégorie, car rien de personnel ne part de chez toi : 2 460 sur 3 620 tombaient dans « Divers ». Ils sont maintenant rangés d'après l'adresse de leur preuve : une page du wiki Minecraft va dans « Jeux vidéo », par exemple. Sans IA, et sans rien changer dans la base. Sur 6 112 faits déjà classés par l'IA, l'adresse donne la même catégorie 5 953 fois. Un site qu'Argoveil ne connaît pas encore va toujours dans « Divers ».
- **Anciens faits écartés à tort, relus une fois.** Les faits marqués « absent de la vidéo » par les versions d'avant sont relus avec le bon passage, puis cherchés sur le web. Cela passe après toutes les vidéos en attente, à raison de 13 secondes par fait environ. Le gain est modeste : sur 60 faits essayés, 9 deviennent « Probable » et aucun « Vérifié », car beaucoup n'existent que dans la vidéo. Cette relecture demande une carte graphique ou le mode « ChatGPT seul ».

## 0.9.55 — 23/12/2026

- **Moins de faits écartés à tort.** Avant de vérifier un fait sur le web, Argoveil relit l'endroit de la vidéo d'où il vient. Sur une longue vidéo aux écrans très chargés, il relisait souvent le mauvais endroit et écartait le fait comme « absent de la vidéo ». Il cherche maintenant près du minutage du fait et donne plus de poids aux mots rares. Mesuré sur une vidéo de ce type : 221 faits écartés sur 240 sont retrouvés. Sans l'IA, le bon passage est donné pour 677 faits sur 762, contre 224 (mesure faite sur 121 vidéos au plus).
- **Chiffres mieux surveillés.** L'IA repère mal un chiffre modifié. Si un chiffre du fait manque dans le passage relu, le fait n'est plus jamais accepté sur la seule foi de la vidéo : il passe par la recherche web. Si le mauvais chiffre figure ailleurs dans le même passage, ce contrôle peut encore le laisser passer.
- **Vérification plus longue sur certaines vidéos**, surtout aux écrans chargés : davantage de faits vont jusqu'à la recherche web. Un fait retrouvé dans la vidéo n'est pas encore un fait vérifié.
- **Pas concernés :** les faits déjà vérifiés ou déjà écartés ne sont pas repris.

## 0.9.54 — 23/12/2026

- **Une vraie barre pendant le tri des faits.** Avec une seule vidéo à trier, la barre restait à 0 jusqu'à la fin. Elle avance maintenant à chaque partie lue et montre les parties lues, les faits trouvés et une estimation du temps restant, après environ une minute. Le titre de la vidéo s'affiche quand elle est seule à être triée. Le nombre de faits peut baisser un peu quand des doublons sont retirés.
- **Relecture des écrans difficiles :** Argoveil dit quel passage est en cours. La barre repart de zéro à chaque passage.
- **Après une pause**, l'ancien avancement du tri ne revient plus pendant que l'IA se charge. Le tri d'une vidéo interrompue recommence toujours depuis son début.
- **Rien ne change dans les faits trouvés.** Avec ChatGPT seul, le tri n'a pas de parties à lire : l'affichage reste comme avant.

## 0.9.53 — 23/12/2026

- **Écrans pleins de petit texte mieux lus.** Quand Windows voit beaucoup de texte à l'écran, l'IA du PC reçoit tout de suite l'image en grand. Avant, elle la recevait réduite et devinait une partie des mots. Mesuré sur la minute la plus chargée d'une vidéo : 95 % des mots écrits par l'IA sont aussi vus par Windows, contre 73 %, et elle retrouve 55 % du texte vu par Windows, contre 31 %. En échange, un peu moins de nombres et d'adresses confirmés par Windows : 126 au lieu de 142, surtout des lignes de journal technique. Des erreurs restent possibles. Il faut une carte NVIDIA avec au moins 7 Go libres ; sinon, rien ne change.
- **Vidéos en hindi transcrites plus vite.** Argoveil recommençait plusieurs fois la même transcription pour rien. Sur les 6 premières minutes d'une vidéo : 3 min 30 au lieu de 23 min 30, avec presque la même quantité de texte. Les autres langues n'ont pas été mesurées.
- **Après une pause**, Windows ne relit plus tout l'écran depuis le début : il ne refait qu'environ une minute du travail fait avant l'arrêt.
- **Durée de lecture.** Un écran plein de texte reste très long à lire : 17 minutes pour cette seule minute de vidéo, contre 19 et demie avec la 0.9.52 et 11 avec la 0.9.51, qui lisait bien moins de texte. Une vidéo ordinaire peut aussi prendre plus de temps qu'avec la 0.9.52 : 92 secondes au lieu de 80, et 149 au lieu de 109, sur deux vidéos de moins d'une minute essayées une seule fois.
- **Correction des notes de la 0.9.52 :** les 18 minutes au lieu de 23 ne valent que pour les 6 vidéos essayées. Sur une vidéo pleine de texte, les relectures peuvent prendre bien plus de temps que ce gain.
- **Pas concernés :** les vidéos déjà analysées, et celles que ChatGPT regarde lui-même.

## 0.9.52 — 23/12/2026

- **Moins de faits oubliés.** Après le premier tri, l'IA du PC relit ce qui est dit dans la vidéo et cherche seulement ce qui manque. Essayé 3 fois sur 4 vidéos, avec 80 faits de référence : environ 2 oubliés par essai, contre 9 avant. Il y a aussi plus de faits à vérifier ensuite, environ 20 % de plus dans cet essai.
- **Lecture des images plus rapide** avec une carte NVIDIA qui a assez de mémoire libre : jusqu'à 3 groupes d'images lus en même temps. Sur 6 vidéos et une RTX 2080 Ti, environ 18 minutes au lieu de 23. Avec moins de 7,4 Go libres ou une carte AMD, Argoveil lit un seul groupe à la fois, comme avant, et les relectures ci-dessous peuvent ajouter un peu de temps.
- **Plus de texte lu à l'écran.** Les longues lignes ne sont plus coupées à 160 signes. Quand Windows voit des mots que l'IA a manqués, l'image est relue seule.
- **Moins de nombres inventés.** Quand un texte est très petit, l'IA écrivait parfois un nombre ou une adresse au hasard. Si Windows ne les voit pas à l'écran, l'image est relue en plus grand ; ce qui reste douteux est marqué et toujours cherché sur le web. Ce contrôle demande une carte NVIDIA avec au moins 7 Go libres, et un écran assez rempli pour que Windows le lise bien.
- **Après une pause**, les images déjà relues ne sont pas relues une seconde fois.
- **Pas concernés :** les vidéos déjà analysées, et celles que ChatGPT regarde lui-même.

## 0.9.51 — 23/12/2026

- **Des faits qui se comprennent seuls.** L'IA du PC écrit maintenant une phrase complète, avec le nom du logiciel ou du jeu devant quand la vidéo ou la page le donne : « Claude Code : La commande `/config` ouvre les réglages », au lieu de « /config ». Sur 12 vidéos relues, 71 faits avant et 73 après, pour la même durée de lecture.
- **Moins de faits en anglais.** Un fait resté en anglais est traduit par l'IA du PC. Argoveil compare la traduction à l'original : si un nombre, une commande, une unité courante ou une négation diffère, il la refuse et le fait reste en anglais. Ce contrôle ne voit pas toutes les erreurs de sens. Le texte d'origine est gardé dans ta base. Sur 981 faits essayés, 822 traductions ont été acceptées ; une phrase maladroite reste possible.
- **Plus de numéro de fait en double.** Quand des faits avaient été retirés de la base, Argoveil pouvait redonner un numéro déjà pris et confondre deux faits. Les doubles déjà présents ne sont pas changés.
- **Comptes suivis :** un compte TikTok dont le nom ressemble à une adresse YouTube est bien lu comme un compte TikTok.
- **Pas concernés :** les faits déjà dans ta base, et les vidéos que ChatGPT regarde lui-même.

## 0.9.50 — 23/12/2026

- **Suivre une chaîne ou un compte.** Dans « Ajouter », colle le lien d'une chaîne YouTube ou d'un compte TikTok. Argoveil regarde toutes les 6 heures si une vidéo est sortie, te prévient et l'analyse avant les autres vidéos. Tu peux aussi demander ses 50 dernières vidéos. **Instagram n'est pas possible :** il exige d'être connecté et interdit la lecture automatique des comptes.
- **Ce qui est contredit se voit.** Quand un fait faux ou contredit répond à ta question, l'Accueil le montre à part, sous « Attention, contredit ». Avant, il disait seulement n'avoir rien de bon.
- **« Vérifié » est plus précis.** Tu lis maintenant « Lu sur une page de référence » quand la seule preuve est la page d'où vient le fait, et « Vérifié, recoupé ailleurs » quand une page d'un autre site le confirme. Aucun fait ne change de statut.
- **Une vidéo ratée dit pourquoi**, avec son titre et quoi faire : vidéo privée, refusée par le site, plus de place sur le disque… Les vidéos ratées avant cette version affichent souvent « cause inconnue ».
- **Premier lancement en 4 écrans** au lieu de 9. Les choix conseillés sont déjà cochés et le téléchargement vient en dernier : dès qu'il est fini, le travail démarre tout seul.
- **L'Accueil montre l'avancement** de l'étape en cours et le dernier fait gardé.
- **Des mots plus simples :** « l'IA du PC » et « ChatGPT » partout à l'écran, à la place des noms techniques. Le bord des champs se voit mieux.

## 0.9.49 — 22/12/2026

- **Moins de fausses preuves.** Argoveil acceptait parfois une page qui parle d'autre chose portant le même nom : la commande `/help` d'un jeu pour celle d'un logiciel, par exemple. Quand une page semble prouver un fait tiré d'une vidéo, l'IA de ton PC vérifie maintenant qu'elle parle bien de la même chose que la vidéo. Sinon, la page est refusée et la suivante est lue.
- **Mesuré sur 206 cas réels** relus à la main, dont une partie a servi au réglage : 46 pages hors sujet refusées sur 47, 151 bonnes gardées sur 159. Compte environ 1 seconde de plus par page acceptée.
- **Pas concernés pour l'instant :** la base commune, les documents et l'analyse par ChatGPT. Les faits déjà dans ta base ne sont pas revus d'un coup.

## 0.9.48 — 22/12/2026

- **Une interface plus simple.** Le menu passe de 9 pages à 5 : Accueil, Ajouter, Savoir, Idées et Réglages. L'Accueil garde l'essentiel : ta question, ce qu'Argoveil fait en ce moment et ta base.
- **Toutes les options au même endroit.** Réglages tient en 8 lignes, avec une phrase d'explication et ton choix actuel à droite. Clique sur une ligne pour l'ouvrir. « Mes sujets », « Mon IA » (devenu « Relier mon IA »), « Consignes IA » (devenu « Examiner un lien »), « Pause 2 heures » et l'Aide y sont maintenant. Tes réglages ne changent pas.
- **« Demander conseil »** s'ouvre depuis l'Accueil, sous la question.
- **Textes plus courts** sur le partage et sur ChatGPT. Ce qui est envoyé ou partagé reste écrit en entier.
- **Cartes AMD : plus de blocage après le passage à la version complète.** Argoveil réclamait un essai de la machine que les cartes AMD ne peuvent pas faire, et rien ne démarrait. Il propose maintenant d'installer le moteur vidéo, et le bouton d'essai n'apparaît plus avec ces cartes.
- **Corrigé :** revoir l'explication du début vidait des réglages à l'écran, et enregistrer juste après pouvait effacer tes sujets. Changer de langue ne fait plus perdre un sujet en cours d'écriture. Le bouton du dossier du moteur n'enregistre plus un choix de partage pas encore confirmé.

## 0.9.47 — 22/12/2026

- **Des faits classés « avis » par erreur sont enfin vérifiés.** L'IA range parfois un fait dans une catégorie inventée, comme « commande » ou « réglage ». Argoveil le prenait alors pour un simple avis et ne le vérifiait jamais. Il est maintenant vérifié comme les autres. Les anciens faits touchés repartent aussi en vérification, sans rien effacer ; ceux d'un sujet sans but, ou en pause, attendent que tu le reprennes.
- **Preuves plus sûres.** Si un fait cite un paquet (`@auteur/nom`), un identifiant à points (`com.auteur.jeu`) ou une commande (`/nom`), la page doit l'écrire aussi, sinon elle ne compte pas comme preuve. Sur 178 preuves déjà acceptées et relues ainsi, 4 étaient fausses ou incomplètes.
- **Moteur d'IA arrêté en pleine vérification : les faits ne sont plus mis de côté.** Argoveil s'arrête et reprend au même fait. Avant, il classait les suivants « hors sujet ».
- **17 documentations officielles de plus** sont reconnues, dont Playwright, Next.js, Supabase, Blockbench, Fabric et NeoForge.
- **Cartes AMD : essai plus long.** Toujours sur une seule carte, une Radeon RX 5700 XT : 6 autres vidéos regardées sans erreur, 973 mots dits sur 974 comme avec une carte NVIDIA, mais 619 mots écrits à l'écran sur 791. Le texte à l'écran reste donc moins complet.

## 0.9.46 — 22/12/2026

- **Les cartes AMD d'au moins 8 Go peuvent regarder les vidéos (nouveau, encore jeune).** Argoveil reconnaît la carte et propose la version complète. Essayé sur une seule carte, une Radeon RX 5700 XT : sur 3 vidéos, 563 mots dits sur 566 et 397 mots écrits à l'écran sur 428 sont les mêmes qu'avec une carte NVIDIA. C'est plus lent : environ 9 minutes pour une vidéo d'une minute pleine de texte. Le banc d'essai ne connaît pas encore ces cartes.
- **Déjà en version légère avec une carte AMD ? Rien ne change tout seul.** Choisis la version complète dans Réglages si tu la veux. À la première installation, une carte NVIDIA en panne à côté d'une AMD d'au moins 8 Go donne maintenant la version complète, avec la carte AMD.
- **Moins de répétitions.** Un fait relevé deux fois dans la même vidéo ou la même page, avec le même sujet et le même texte, ou une même commande, n'est plus gardé qu'une fois dès le tri. Sur 18 793 faits relevés, cela en retire 891. La vérification en écartait déjà presque tous, mais après les avoir étudiés pour rien.
- **Avec une carte NVIDIA, il n'y a rien à retélécharger.**

## 0.9.45 — 22/12/2026

- **Carte NVIDIA en panne à côté d'une autre carte : Argoveil choisit la version légère.** Quand une carte NVIDIA est présente mais ne répond pas (pilote absent, ou carte en erreur), Argoveil la croyait « inconnue » et proposait la version complète, qui ne peut pas marcher. Il propose maintenant la version légère et le dit clairement. Une version complète déjà choisie par erreur, sans moteur installé, passe d'elle-même en version légère.

## 0.9.44 — 22/12/2026

- **Certificat refusé : le nouvel essai marche vraiment.** En 0.9.43, Windows ajoutait bien le certificat racine manquant, mais Argoveil gardait l'ancienne liste de certificats racine jusqu'à son redémarrage, et l'erreur revenait. Chaque essai relit maintenant les certificats racine de Windows.

## 0.9.43 — 22/12/2026

- **Téléchargement du moteur : un certificat refusé n'arrête plus tout.** GitHub sert maintenant ses fichiers avec un nouveau certificat. Sur certains PC, Windows n'avait pas encore le certificat « racine » qui le valide, et le téléchargement s'arrêtait avec « Le certificat du serveur de ffmpeg.zip est refusé ». Argoveil demande alors à Windows de valider l'adresse, ce qui ajoute le certificat manquant, puis réessaie. L'empreinte de chaque fichier est toujours contrôlée.

## 0.9.42 — 21/12/2026

- **La limite de ChatGPT suit ton quota de la semaine.** La part que tu gardes (par exemple 50 %) se compte maintenant sur le quota de la semaine. Le quota de 5 heures sert jusqu'au bout : Argoveil s'arrête seulement quand il est vide, puis reprend quand il revient. Avant, la même limite s'appliquait aux deux, et Argoveil s'arrêtait souvent alors qu'il restait beaucoup de quota pour la semaine.

## 0.9.41 — 20/12/2026

- **Un moteur d'IA plus rapide pour les cartes NVIDIA.** Le petit modèle qui choisit les passages des pages lit presque deux fois plus vite (41 morceaux par seconde au lieu de 23). Sur 70 vrais faits, la vérification passe d'environ 17 min 30 à 13 min 30. Sur 48 groupes d'images de 6 vraies vidéos et sur 60 faits à juger, la justesse reste la même, sans aucune fausse preuve acceptée.
- **Une mise à jour du moteur, à lancer depuis Argoveil.** Le bouton « Mettre à jour le moteur » retélécharge les programmes, environ 880 Mo. Avant ce clic, Argoveil continue avec l'ancien moteur.
- **La version légère n'a rien à retélécharger.** Avant, tout changement du moteur pour les cartes NVIDIA lui faisait tout reprendre.
- **Sécurité : une adresse TikTok est contrôlée en entier**, et plus seulement par sa fin.

## 0.9.40 — 20/12/2026

- **La vérification est plus rapide.** Sur 70 vrais faits, avec une carte graphique de 11 Go : 17 min 30 au lieu de 26 min, avec autant de faits « Vérifié ». Argoveil ne lit plus les pages qui ne peuvent rien changer au résultat, et une page déjà lue n'est pas relue pour le fait suivant.
- **Le bon passage est trouvé plus souvent.** Avec une carte graphique de 10 Go ou plus, l'IA reçoit 8 passages de la page au lieu de 4, sans texte en double. Sur 277 vraies pages, la bonne phrase est dedans 258 fois au lieu de 242.
- **Les longues pages sont mieux lues.** La toute fin d'une page pouvait être oubliée, et un tableau de chiffres ou un texte en chinois pouvait faire abandonner la lecture par le sens. C'est corrigé.
- **Les très grandes pages sont lues jusqu'à 10 Mo**, au lieu de 3 Mo. Au-delà, Argoveil le note dans son journal.

## 0.9.39 — 20/12/2026

- **Des idées mieux choisies.** Un second contrôle écarte les idées banales, vagues ou d'un autre domaine. S'il n'y a rien de vraiment utile, Argoveil ne propose rien.
- **Deux boutons sous chaque idée : « Utile » et « Pas utile ».** Une idée « Pas utile » n'est plus montrée, et l'IA tient compte de tes avis pour les suivantes.
- **Avec « Astra + Qwen », ChatGPT choisit aussi les idées**, au plus une fois par jour et par sujet, dans la limite de quota choisie. Il reçoit tes buts et des faits tirés de tes vidéos. Sans quota, Qwen le fait sur ton PC. Avec « Qwen seul », rien n'est envoyé.
- **L'installation du moteur d'analyse ne s'arrête plus** quand Windows bloque un fichier un instant.

## 0.9.38 — 20/12/2026

- **Les anciens faits « Probable » sont recomptés.** Si la page qui les prouve est maintenant reconnue comme officielle, ils passent en « Vérifié ». Avant, seuls les nouveaux faits en profitaient. Un chiffre de performance ou un éloge n'est jamais recompté ainsi.
- **15 documentations officielles de plus**, chacune seulement pour son outil : QGIS, DJI, Filmora, LTX, Meshy, PolyAI, Heroicons, TypeGPU, Phoenix, Hermes Agent, RedAmon, OpenAI, Chrome, LiteRT et Blender (développeurs).

## 0.9.37 — 20/12/2026

- **Une vidéo que YouTube refuse au hasard n'est plus classée en échec dès le premier refus.** Argoveil réessaie jusqu'à 3 fois. Une vidéo supprimée est toujours signalée tout de suite.

## 0.9.36 — 20/12/2026

- **Nouvelle page « Idées ».** Une fois par jour, l'IA choisit au plus 3 idées à essayer par sujet, dans ce que tes vidéos montrent. Chaque idée garde sa vidéo d'origine. Ce sont des pistes, pas des faits vérifiés.
- **La page d'un projet GitHub compte comme officielle pour ce projet**, s'il est assez connu et s'il n'est pas une copie. Elle ne confirme jamais un chiffre de performance ni un éloge : le projet parle de lui-même.
- **Une simple description d'écran que le web ne peut pas confirmer est classée « montré dans la vidéo »**, au lieu de « non vérifié ».
- **La phrase de la preuve est surlignée** quand tu ouvres la page de la source, si le navigateur la retrouve.
- **Les vidéos s'ouvrent dans une petite fenêtre**, au bon moment, sans quitter Argoveil (YouTube et TikTok).
- **Pause de 2 heures** : Argoveil repart tout seul ensuite.
- **Une notification Windows** quand tes vidéos sont finies ou quand Argoveil a besoin de toi. Elle se coupe dans les Réglages.
- **Le formulaire pour signaler un problème est aussi en anglais.**

## 0.9.35 — 20/12/2026

- **Des faits plus courts et plus clairs quand ChatGPT regarde tes vidéos.** Une phrase = une seule idée, et le logiciel dont on parle est toujours nommé.
- **Un fait vu à l'écran n'est plus jeté parce qu'il n'est pas dit à voix haute.** Il est maintenant cherché sur le web, comme les autres.
- **Plus de documentations officielles reconnues** : Docker, Git, GitLab, GitHub, Python, MDN, Vulkan, FFmpeg, DaVinci Resolve, Auto-Editor, OpenClaw, aide de YouTube et BentoBox. Chacune compte seulement pour son propre outil.
- **Moins de notions hors de tes buts**, et moins de temps perdu à rechercher des faits longs ou chiffrés que le web ne confirme presque jamais.
- **Les publications TikTok en photos sont analysées** avec leur image de couverture, leur son et leur texte. Elles tombaient en erreur. TikTok ne donne pas les autres photos.
- **Nouveau, en option : un petit modèle relit les preuves** (Réglages, 0,41 Go, au processeur). Avec l'IA des petits PC, sur 448 faits faux de notre examen, 40 sont acceptés au lieu de 162 ; en échange, 363 faits justes sur 448 sont gardés au lieu de 399. Avec le plus gros modèle, le gain n'est pas net.
- **Une vidéo effacée ou une page coupée n'arrête plus l'étape en cours.**

## 0.9.34 — 19/12/2026

- **Argoveil continue de travailler quand sa fenêtre est cachée derrière d'autres.** Windows et Edge peuvent endormir une fenêtre que tu ne vois plus : Argoveil la croyait fermée, s'arrêtait, et « Reprendre » n'y changeait rien. Il demande maintenant à Windows si sa fenêtre est encore ouverte.
- **Rien ne change quand tu la fermes** : le travail s'arrête, comme avant.

## 0.9.33 — 19/12/2026

- **L'état et la pause sont séparés.** En haut, un texte dit ce que fait Argoveil (« Vérifie des faits », « Analyse une vidéo »…) et un vrai bouton « Pause » est à côté. Avant, il fallait deviner que « Travail en cours » mettait en pause.
- **Ajouter une vidéo se voit tout de suite** sur l'accueil, au-dessus de « En ce moment ».
- **Les preuves sont en phrases simples** : « Confirmé par tel site », avec la citation. Un fait seulement probable dit « Appuyé par ». La note complète reste dans « Détail du contrôle ».
- **La page « Mon IA » est moins technique** : un bouton « Copier le message », et le texte compliqué est replié.
- **« Demander » devient « Demander conseil »**, pour ne plus le confondre avec la recherche immédiate de l'accueil.
- **La liste du Savoir montre le début de chaque fait**, pour distinguer ceux qui ont le même titre.

## 0.9.32 — 19/12/2026

- **Un petit PC prépare, un modèle fort décide.** L'IA légère des petits PC acceptait trop de faits faux : 25 sur 40 dans nos essais, même avec une seconde lecture. Elle continue de chercher la page et la phrase utiles, mais un fait de la base commune n'est validé ou écarté qu'avec l'avis d'au moins un modèle plus fort, sur carte graphique ou par ChatGPT.
- **Les faits déjà validés ne changent pas.** Un fait préparé par de petits PC reste proposé aux PC plus puissants ; s'il y en a peu de connectés, il attend un peu plus longtemps.
- **Si tu aides avec « ChatGPT seul » sans carte graphique, installe cette version.** Les versions d'avant ne disent pas au serveur quel modèle elles emploient : leur avis compte comme celui d'un petit modèle jusqu'à la mise à jour.

## 0.9.31 — 19/12/2026

- **Un nouveau visage, dans le même esprit.** L'Accueil s'ouvre sous une coupole d'observatoire, avec une seule grande question. Le menu passe en haut, et les lettres sont plus faciles à lire.
- **Un ciel plus clair.** Chaque sujet a maintenant sa place, sa constellation et son nom. Une boussole montre où tu en es : tout le ciel, un sujet ou une étoile. La liste est à droite, avec un bouton pour voir la vidéo à la bonne minute.
- **Moins de faux faits validés.** Avant de marquer un fait « Vérifié » ou « Probable », l'IA de ton PC le compare une seconde fois à la page, et un fait dont un mot a été changé est refusé d'office. Sur 80 cas d'essai avec l'IA la plus utilisée, les faux acceptés passent de 17 à 6 sur 40. La vérification prend environ un quart de temps en plus, et deux vrais faits sur 40 attendent un nouvel essai.
- **Choix de l'IA à l'installation plus sûr.** Deux pages web de l'essai avaient changé, et la bonne IA pouvait être refusée de justesse. Ces deux pages sont retirées de l'essai.

## 0.9.30 — 19/12/2026

- **Les petits PC aident plus vite la base commune.** Pour vérifier un fait, Argoveil choisit d'abord les morceaux de page les plus prometteurs au lieu de tout relire. Sur six longues pages d'essai, ce choix prend 2,5 fois moins de temps, avec presque la même précision (132 bons passages sur 141, contre 133).
- **Argoveil dit pourquoi il attend**, avec le bouton utile à côté : installer le moteur, reprendre, réessayer, changer les heures ou ajouter une vidéo. En haut, « À jour » remplace « Travail en cours » quand il n'y a rien à faire.
- **Un menu plus court** : Accueil, Demander, Savoir et Réglages. Le reste est rangé dans « Plus ».
- **L'Accueil montre ce que tu apportes** à la base commune : faits partagés, validés et en attente.

## 0.9.29 — 19/12/2026

- **Les mises à jour toutes seules n'attendent plus six heures.** Avant chaque nouvelle tâche, Argoveil regarde s'il y a une nouvelle version. S'il y en a une, il l'installe, se rouvre, puis continue. La tâche en cours finit toujours, et rien ne s'installe pendant un jeu ou une pause.
- **Restaurer une sauvegarde échoue moins souvent.** Windows refusait parfois de déplacer un dossier qu'un autre programme était en train de lire. Argoveil réessaie maintenant pendant quelques secondes.

## 0.9.28 — 19/12/2026

- **Argoveil peut se mettre à jour tout seul.** Nouvelle case dans les Réglages, décochée au départ : « Installer les mises à jour toutes seules ». Six heures après sa sortie, une nouvelle version s'installe sans clic. Argoveil finit d'abord l'étape en cours, n'installe rien pendant un jeu ou une pause, puis se ferme et se rouvre tout seul. Ta base et tes réglages restent en place. Une version retirée entre-temps n'est pas installée. Si une installation échoue, Argoveil n'insiste pas et te laisse cliquer.
- **L'ancienne page se ferme avant l'installation**, au lieu de rester à l'écran jusqu'au retour d'Argoveil.
- **Un sujet tout neuf démarre tout de suite.** La version complète cherche maintenant une vidéo par jour pour chacun de tes sujets ; avant, elle attendait d'avoir déjà des connaissances dessus.

## 0.9.27 — 19/12/2026

- **« ChatGPT seul » peut chercher des vidéos tout seul, même sans carte graphique.** Nouvelle case, décochée au départ, sous la limite de quota : « Chercher aussi des vidéos sur mes sujets ». Argoveil trouve chaque jour au moins une vidéo par sujet, si YouTube en a une nouvelle, et ChatGPT la regarde dans la limite choisie.
- **La base commune remplit sa liste sujet par sujet.** Elle ne cherchait de nouvelles vidéos que si toute la liste était presque vide : cent vidéos sur un sujet empêchaient les autres d'en recevoir. Elle complète maintenant chaque sujet qui en manque, et les vidéos sont données à tour de rôle entre les sujets.

## 0.9.26 — 19/12/2026

- **« ChatGPT seul » analyse enfin les vidéos sur un PC sans carte graphique.** La version légère les bloquait toujours, même quand ChatGPT faisait tout le travail. Elle prend maintenant tes vidéos et, si tu as coché la case, celles de la base commune. Environ 210 Mo de petits outils se téléchargent tout seuls, une seule fois.
- **En version légère, « ChatGPT seul » s'occupe aussi de la suite** : trier les faits, les vérifier sur le web et répondre à ton IA, dans la limite de quota que tu as choisie. Argoveil n'y cherche pas de vidéos tout seul.
- **La recherche de ce qui manque à la base commune est plus précise** : notions mieux choisies, vidéos plus proches du sujet, sujets servis à tour de rôle.

## 0.9.25 — 19/12/2026

- **Aider aussi avec des vidéos.** Nouvelle case, décochée au départ : quand tu n'as plus de vidéo en attente, ton PC analyse une vidéo publique de la liste commune (5 par jour au plus, version complète seulement). Ce que la vidéo cite sans l'expliquer est ensuite cherché sur des pages web et vérifié, même si tu n'as pas choisi ce sujet.
- **La base commune trouve elle-même ses prochaines vidéos.** Quand la liste se vide, un PC de confiance repère ce qui manque au sujet le moins fourni, et le serveur cherche des vidéos publiques jamais vues. Le propriétaire choisit toujours les sujets.
- **Les vérifications servent plus souvent.** Une seconde preuve venue du même site ne compte pas : les PC de confiance savent maintenant quels sites ont déjà servi et cherchent ailleurs.

## 0.9.24 — 19/12/2026

- **Une mise à jour est annoncée bien plus vite.** Quand une version sort, la base commune le dit aux Argoveil connectés, qui vont la chercher sans attendre les 6 heures. Le fichier vient toujours de GitHub, il est toujours contrôlé, et rien ne s'installe sans ton clic. Il faut avoir choisi « Base commune ».

## 0.9.23 — 19/12/2026

- **L'aide à la base commune perd beaucoup moins de temps.** Argoveil lisait souvent des pages dont la preuve n'a pas le droit de partir, et tout ce travail était perdu. Il regarde maintenant 20 résultats au lieu de 5 et écarte ces pages avant de les lire. La liste des sites acceptés ne change pas.
- **L'étape « Ciel du savoir » ne peut plus recommencer sans fin.** Si deux faits portaient le même numéro, l'étape tournait en boucle et retenait le reste du travail.
- **Serveur : une clé de confiance envoie jusqu'à 500 faits d'un coup**, au lieu de 20. Pour les autres, la limite ne change pas.

## 0.9.22 — 19/12/2026

- **Les faits partagés ne restent plus bloqués à l'envoi.** Quand le serveur ne peut pas vérifier une vidéo YouTube, le fait part quand même, avec sa page de preuve comme source et sans le lien de la vidéo. Avec une vidéo privée ou non répertoriée, le fait reste toujours chez toi.
- **L'envoi est plus rapide** : 100 pages et 30 vidéos contrôlées par passage, au lieu de 30 et 10.
- **Un fait gardé parce que sa page ne répondait pas est réessayé chaque jour**, et non plus chaque semaine.
- **Serveur : la documentation officielle d'un outil est enfin reconnue** (Claude, NVIDIA, llama.cpp…) quand le fait est une phrase exacte de la page. Ces faits restaient en attente pour rien.

## 0.9.21 — 19/12/2026

- **Un PC qui n'a rien à vérifier reprend bien plus vite.** Il demandait du travail toutes les 10 minutes. Il regarde maintenant chaque minute, sans charger d'IA, et reprend dès qu'un fait l'attend.

## 0.9.20 — 19/12/2026

- **On sait enfin pourquoi un PC n'aide pas la base commune.** Argoveil dit au serveur s'il peut aider, et sinon pourquoi : quota trop bas, Codex absent, en pause… Il envoie seulement cette raison et sa version, jamais le nom d'un jeu, d'un fichier ou d'un compte.

## 0.9.19 — 18/12/2026

- **Quota ChatGPT : mets 0 pour enlever la limite.** Un nombre négatif ou au-dessus de 95 ne peut plus être tapé.
- **Mise à jour bloquée, « DeleteFile a échoué ; code 5 »** : si un programme d'Argoveil était encore ouvert, l'installation s'arrêtait au milieu et Argoveil ne s'ouvrait plus. L'installateur ferme maintenant lui-même tous les programmes d'Argoveil avant de remplacer les fichiers. Il ne touche à aucun autre programme.

## 0.9.18 — 18/12/2026

- **Tes réglages s'appliquent dès le clic** : avant, un choix comme « Astra + Qwen » s'allumait à l'écran mais n'était enregistré qu'avec le bouton tout en bas, puis attendait la fin des vidéos en cours. Le partage avec la base commune demande toujours « Enregistrer ».
- **« Astra + Qwen » : tu choisis aussi la limite** de quota où Astra s'arrête ; Qwen prend la suite.
- **Bouton « Envoyer mon journal à l'équipe »** (Accueil, Détails du travail, Journal ; ou Réglages) : tu lis le rapport, puis tu l'envoies d'un clic. Les chemins, adresses, clés, le nom de ton compte Windows et celui de ton PC sont retirés. Il est effacé du serveur après 30 jours.

## 0.9.17 — 18/12/2026

- **ChatGPT seul : tu choisis où il s'arrête** : deux nombres dans les Réglages et au premier lancement, pour le travail de fond (50 % de quota restant au départ) et pour tes vidéos et demandes (20 %). L'Accueil les rappelle.
- **Cartes graphiques de moins de 6 Go** : certaines (4 Go par exemple) étaient mises en version complète, que le moteur refusait ensuite. Le PC restait bloqué sur « Il manque le moteur vidéo ». Il passe maintenant tout seul en version légère.
- **ChatGPT seul ne réclame plus rien** : l'installation devient facultative, et l'Accueil montre ce que fait Argoveil ou pourquoi il attend (Codex absent, quota…).
- **Version légère** : l'écran d'installation n'annonce plus la taille de la version complète.

## 0.9.16 — 18/12/2026

- **ChatGPT seul aide vraiment sans IA locale** : un PC sans grosse carte graphique (version légère) attendait quand même l'IA locale, et n'aidait jamais la base commune. ChatGPT vérifie maintenant les faits à sa place, et les 2,5 Go de l'IA locale ne sont plus téléchargés.
- **ChatGPT seul aide dès la première ouverture** : la vérification d'un fait s'arrêtait sur une erreur tant que le moteur n'était pas installé.
- **Choix possible sur tous les PC** : au premier lancement, « ChatGPT seul » peut être choisi même si le PC ne peut pas analyser de vidéos.

## 0.9.15 — 18/12/2026

- **Fermer la fenêtre ferme vraiment Argoveil** : le programme et son modèle s'arrêtent complètement en 30 secondes environ. Avant, il restait en pause en arrière-plan. Réduire la fenêtre ne l'arrête pas.
- **Mises à jour vues plus vite** : Argoveil regarde maintenant s'il y a une nouvelle version chaque fois que sa fenêtre s'ouvre (10 minutes au moins entre deux demandes). Avant, il continuait en arrière-plan quand on fermait la fenêtre, et rouvrir l'icône ne cherchait rien avant 6 heures.
- **Toujours la plus récente** : une version déjà téléchargée est remplacée si une plus récente sort avant son installation.

## 0.9.14 — 18/12/2026

- **Quota gardé aussi en mode « Astra + Qwen »** : avant chaque vidéo, Argoveil regarde le quota ChatGPT. S'il reste 20 % ou moins (5 heures ou semaine), ou si le quota est illisible, Qwen regarde la vidéo à la place d'Astra.

## 0.9.13 — 18/12/2026

- **Vidéos par Astra, moins de quota** : la réflexion est réglée au niveau bas. Sur la vidéo d'essai, presque autant de faits (25 contre 26) pour moins de la moitié du texte lu par l'IA.
- **Vidéos perdues** : la réponse d'Astra a maintenant une forme imposée. Une réponse mal écrite pouvait faire perdre l'analyse.
- **Astra ne voit que la vidéo** : Codex ne peut plus lancer de commandes sur le PC ni chercher sur le web pendant une analyse. Avant, il allait lire ses propres historiques pour connaître le quota.

## 0.9.12 — 18/12/2026

- **Base commune tout de suite** : sur une nouvelle installation, la base commune est lue dès qu'elle est choisie, sans attendre le moteur vidéo ni l'essai de vitesse.
- **Trois façons de travailler** : « Astra + Qwen », « Qwen seul » ou « ChatGPT seul (Astra) ». Avec la troisième, l'abonnement ChatGPT fait les vidéos, les vérifications et l'aide à la base commune ; Qwen n'est jamais utilisé.
- **Quota ménagé** : chaque tâche a son modèle (Astra pour les vidéos, Sol pour juger les preuves, Luna pour les petites tâches), les demandes partent par paquets, et une part du quota reste toujours pour toi. Sans quota, le travail attend et repart tout seul.

## 0.9.11 — 18/12/2026

- **Base commune, faits bloqués** : un fait dont la phrase est bien sur la page n'est plus refusé pour une apostrophe ou un tiret écrit autrement. La phrase part maintenant telle que la page l'écrit. Les vérifications en profitent aussi.
- **Nouvel essai chaque semaine** : un fait gardé sur le PC parce que sa page n'a pas pu être confirmée est retenté une fois par semaine, avec tous les contrôles de confidentialité.
- **Faits gardés** : la raison est conservée pour les 5 000 derniers (200 avant).

## 0.9.10 — 18/12/2026

- **Vérification qui ne se bloque plus** : la réponse de l'IA a maintenant une longueur limitée. Sur un PC sans carte graphique, une seule page pouvait prendre plus de 10 minutes et arrêter toute la vérification.
- **Page trop lente** : elle est laissée de côté et la page suivante est lue.
- **Base commune** : pendant ses 7 premiers jours, un nouveau PC peut faire 200 vérifications par jour (10 avant) et envoyer 100 faits par jour (30 avant).

## 0.9.9 — 18/12/2026

- **Carte de la base commune** : dans « Savoir », deux boutons, « Ma base » et « Base commune ». La carte commune montre les faits validés et ceux qui attendent une vérification, bien marqués. Elle apparaît seulement avec le choix « Base commune » et se met à jour chaque heure.
- **Vérification indépendante** : un fait en attente arrive sans sa preuve, et jamais avec le nom de la personne qui l'a proposé.
- **Faits sans titre** : les premiers mots du fait servent de titre.

## 0.9.8 — 18/12/2026

- **Inscriptions à la base commune** : un abus venu de quelques réseaux ne peut plus bloquer les nouveaux participants pour la journée.

## 0.9.7 — 18/12/2026

- **Confidentialité, wikis** : une ancienne version d'une page n'est plus jamais utilisée comme source. La phrase doit être sur la page actuelle.
- **Confidentialité, base commune** : une ancienne preuve dont la citation contient un lien qui n'est pas sous sa forme publique est retirée du serveur.

## 0.9.6 — 18/12/2026

- **Sujet facultatif** : au premier lancement, on peut démarrer sans écrire de sujet, par exemple pour seulement aider la base commune.
- **Base commune** : l'envoi ne ralentit plus à mesure qu'il avance.

## 0.9.5 — 18/12/2026

- **Page d'accueil de l'installateur** : elle annonce avant d'installer la place à prévoir et la carte graphique utile pour l'analyse des vidéos.

## 0.9.4 — 18/12/2026

- **Installateur en français ou en anglais** : la langue est demandée au début de l'installation. La désinstallation aussi est traduite.
- **Une seule fenêtre** : après une mise à jour ou une relance, l'ancienne fenêtre d'Argoveil se ferme toute seule.

## 0.9.3 — 18/12/2026

- **Ciel du savoir** : les lueurs de couleur ajoutées en 0.9.2 sont retirées. Quand les groupes se chevauchaient, elles cachaient les étoiles. Les étoiles sont plus grosses quand il y en a moins.
- **Site** : il affiche de nouveau ses textes et son titre.

## 0.9.2 — 18/12/2026

- **Langue** : au premier démarrage, choix Français ou English (modifiable dans Réglages) ; README et aides aussi en anglais. Quelques messages rares et les faits de la base restent en français.
- **Ciel du savoir plus lisible** : les étoiles ne sont plus toutes reliées entre elles. Chaque groupe a une lueur ; pointe ou choisis une étoile pour voir seulement ses faits proches. En s'approchant, les noms des groupes apparaissent, comme sur une carte. Un groupe sans nom prend le titre de son étoile la plus reliée.
- **Base commune** : sur un PC qui a beaucoup de travail en attente, elle ne passait jamais. Elle passe maintenant à son tour, au plus toutes les 30 minutes.
- **Installateur** : sa fabrication s'arrête si le Python fourni ne démarre pas. Les premiers installateurs 0.9.0 et 0.9.1 avaient ce défaut (raccourci sans effet) : installe la nouvelle version par-dessus, ta base n'est pas touchée.

## 0.9.1 — 18/12/2026

- **Premier lancement : « Comment veux-tu utiliser Argoveil ? »** Juste après la mesure de ton PC, une seule étape regroupe tes choix, en phrases simples : ce que tu veux (chercher dans ta base, toujours là ; analyser tes vidéos ; aider la base commune), le moteur d'analyse et quand Argoveil reprend après tes jeux. Ce que ton PC ne peut pas faire est grisé avec la raison, et la proposition suit la mesure. Rien n'est partagé si la case « Aider la base commune » n'est pas cochée. Tout se change ensuite dans Réglages. Tes sujets restent à la dernière étape.
- **Choix du moteur d'analyse des vidéos** au premier lancement et dans Réglages : **Qwen sur ce PC** (par défaut : gratuit, illimité, rien ne sort du PC) ou **GPT-6.3 Astra par Codex** (ton application Codex et ton abonnement ChatGPT ; voit l'image et le son ; environ 4 % du quota de 5 h par vidéo de 7 min ; la vidéo est envoyée à OpenAI). Astra rend ses faits au même format que le tri de Qwen : la vérification, la base et la base commune ne changent pas. Si Codex manque, n'est pas connecté, n'a plus de quota ou répond mal : un message clair dans le journal, et les vidéos du lot sont analysées avec Qwen (un seul essai, pas de boucle). La transcription reste faite sur ton PC, comme avec Qwen : la vérification « le fait est-il dans la vidéo ? » s'appuie sur elle, jamais sur les faits d'Astra ; un fait qu'Astra a seulement vu à l'écran garde cette marque et son minutage, et part toujours à la recherche web. Un tri dont toutes les vidéos viennent d'Astra ne démarre pas Qwen.
- **Correction : test du serveur de la base commune sous Linux.** Si un dossier se trouve à la place du fichier des avis du site, il est refusé proprement (rien n'est lu), au lieu d'une erreur.
- **Sécurité : analyse par Astra.** Une vidéo piégée ne peut plus glisser de faux champs (citation, source…) dans les faits d'Astra : seules les informations attendues sont gardées, et un fait d'Astra n'est validé que par la transcription ou la recherche web. Codex et PowerShell sont cherchés seulement à leurs vrais emplacements (jamais un faux programme posé dans un dossier). Un lot tout Astra ne réveille plus Qwen à cause d'une description de vidéo.

## 0.9.0 — 18/12/2026

### Nouveautés
- **Premier lancement guidé** : Argoveil regarde ton PC (carte graphique, mémoire, processeur, place sur les disques), sans rien envoyer sur internet, et te propose la version **Complète** (analyse de vidéos, et tout ce que fait la légère) ou **Légère** (recherche et vérification, sans vidéos). Un PC trop faible n'a que la légère, avec la raison. Puis tu choisis **Garder chez moi** ou **Base commune**. Les deux choix se changent dans Réglages.
- **Version légère** pour un PC sans carte graphique : elle lit et cherche dans la base commune (par les mots et par le sens, au processeur) et peut aider à vérifier des faits (lent, environ 10 minutes par fait, à partir de 4 Go de mémoire libre). L'IA de vérification (Qwen3-4B, 2,5 Go) se télécharge quand tu choisis la base commune.
- **Base commune qui grandit avec toi** : avec « Base commune », Argoveil s'inscrit tout seul, partage tes faits vérifiés et aide à vérifier. Avec « Garder chez moi », rien ne part et la base commune n'est pas lue. Les tâches sont réparties selon la machine (texte ou vidéo).
- **Voir ce qui a été partagé** (lecture seule) : les derniers faits envoyés, et ceux qui partiront au prochain passage, avec la raison de ceux qui restent chez toi.
- **Écran plus simple** : un petit bouton « Travail en cours » / « En pause » en haut à droite, et une seule barre de recherche qui cherche dans ta base et dans la base commune en montrant d'où vient chaque fait.
- **Argoveil ne travaille que fenêtre ouverte** (tu peux la réduire). Fenêtre fermée depuis 90 s : pause, et le modèle est relâché. Plus de lancement caché au démarrage de Windows.
- **Moins de pertes** : l'envoi à la base commune ne perd et ne double aucun fait ; si le serveur est restauré, ton PC repart proprement de zéro ; la synchronisation ne manque plus aucun fait validé.

### Sécurité et vie privée
- **Rien de privé ne part.** Un fait n'est partagé que si sa source est une page ou une vidéo **publique**, relue sans se connecter à un compte, avec la phrase exacte qui justifie le fait. Restent chez toi : vidéos non répertoriées ou privées, documents, liens de partage, liens locaux ou avec jeton, et tout fait qui contient e-mail, téléphone, adresse privée, chemin personnel, jeton ou nom de compte. Seuls des sites publics connus sont acceptés (sites officiels, YouTube, wikis, dépôts GitHub/GitLab sur une branche ou une étiquette). Les liens sont nettoyés.
- **Invitation modifiée refusée** : l'adresse doit être celle de `app\version.json`.
- **Pas de PDF** pour les tâches de la base commune. Ta base personnelle ne change pas.
- **Moteur d'IA local protégé** par une clé aléatoire, avec plafond de mémoire ; s'il ne peut pas être verrouillé, il ne démarre pas.
- **Serveur de la base commune, plus aucune lecture sans clé** (cela vaut aussi pour les PC en 0.8.x : ils ne reçoivent plus la base commune sans clé, mais leur mise à jour par GitHub continue de marcher).
- **Une personne = une voix** : plusieurs clés d'un même réseau comptent pour une seule ; un fait n'est validé qu'avec deux preuves de deux sites différents et l'avis d'un vérificateur de confiance. Les avis donnés sur le site ne décident plus rien.
- **Un faux fait ne passe plus** : le serveur relit lui-même chaque source et chaque preuve, retrouve la citation exacte, refuse les vidéos comme seule preuve, les fiches non publiées et les adresses non canoniques. Plafonds par clé, par réseau et global contre la saturation, délai de 30 jours, expiration des propositions non traitées.
- **Serveur durci** : le chef et le site tournent sur deux comptes séparés (un site compromis ne lit ni la base ni les clés), services verrouillés, administration de Caddy coupée, SSH réservé à ton adresse, fail2ban.

### À savoir pour les hébergeurs du serveur commun
- **Caddy 2.8 ou plus est nécessaire** : l'installateur remplace le Caddy d'Ubuntu (2.6.2) par celui du dépôt officiel de Caddy (clé signée). Il n'écrase la configuration active que si `caddy validate` réussit.
- **Les migrations sont automatiques** au premier démarrage du chef (rôles des clés, numéros de publication, adresses, anciennes propositions relues, identifiant de génération). Une clé sans rôle connu reçoit `verifier` : donne `tout` à l'invitation du propriétaire (`chef.py … role NOM tout`).
- **Faire une sauvegarde avant** et suivre `chef/vps/README.md`, « Migration d'un serveur déjà installé (0.8.9 → 0.9.0) » (retour arrière inclus). Après toute restauration de sauvegarde : `chef.py DOSSIER generation nouvelle`.
- Détails techniques de chaque contrôle : `docs/TECHNIQUE.md`.

## 0.8.9 (17 décembre 2026)

- **Base commune plus sûre** (audit de sécurité fait avec Codex et Gemini) : le serveur limite les connexions, les clés fausses et les lectures en rafale ; une page de preuve lente ne peut plus bloquer les validations ; seuls les champs publics sortent, sans donnée privée.
- **Ton PC mieux protégé** : Argoveil n'envoie ta clé qu'à l'adresse officielle de la base commune ; il refuse une réponse piégée (trop grosse, mal formée, liens douteux) ; les pages lues sur le web ne peuvent plus viser ton réseau local.
- **Validation plus stricte** : il faut maintenant 2 preuves relues par le serveur, dont une officielle. Un « C'est juste » donné sur le site sans preuve ne valide plus jamais un fait tout seul (l'équipe relit) ; une preuve qui redirige vers un autre site est refusée.
- **Sauvegardes** : `chef/vps/sauvegarder.sh` et `argoveil-sauvegarde.timer` copient la base chaque nuit (14 archives gardées).
- **Rien ne se perd** : si la limite du jour est atteinte, tes faits à partager restent sur ton PC et repartent le lendemain.
- **Vérificateur automatique pour serveur** (`chef/vps/verificateur`) : un petit modèle sur le processeur donne le 2e avis aux faits de la base commune, avec la recherche par le sens, dans des plafonds de processeur et de mémoire.

## 0.8.8 (17 décembre 2026)

- **Mises à jour en un clic** : Argoveil regarde toutes les 6 heures s'il existe une nouvelle version, la télécharge et la contrôle tout seul, puis te prévient par une notification Windows. Un clic sur « Installer maintenant » (ou sur « Installer et redémarrer » dans Argoveil) l'installe sans fenêtre, et Argoveil se rouvre tout seul avec tes données. Plus besoin de le rouvrir depuis le menu Démarrer.

## 0.8.7 (17 décembre 2026)

- **Serveur de la base mieux protégé** : la lecture publique est limitée à 30 demandes par minute et par adresse internet. Une invitation permet 300 envois par jour, sauf si la personne qui gère le serveur en accorde plus (`chef.py DOSSIER limite NOM N`).

## 0.8.6 (17 décembre 2026)

- **La base commune est en ligne** : Argoveil la reçoit tout seul, sans invitation, si tu gardes le choix « Ma base + la base commune ». Seuls les faits validés par plusieurs personnes arrivent.

## 0.8.5 (17 décembre 2026)

- **Choix de la base** dans « Mes sujets » : « Ma base + la base commune » ou « Seulement ma base ». Ta recherche et ton IA suivent ce choix.
- **Base commune sans invitation** : Argoveil reçoit les faits validés de la base commune dès qu’elle est en ligne, en lecture seule. Rien de toi ne part, seulement le numéro du dernier fait reçu. Avec « Seulement ma base », Argoveil ne la contacte pas.
- Serveur de la base : lecture publique `/lecture`, sans clé ; un fait qui contient une donnée privée n’en sort jamais.

## 0.8.4 (17 décembre 2026)

- **Base commune sur un serveur loué** : installation en une commande pour Ubuntu 24.04 (`chef/vps/`). Le site des étoiles et le serveur de la base passent en https, avec un certificat automatique ; le reste du serveur est fermé. Rien ne change dans le logiciel lui-même.

## 0.8.3 (17 décembre 2026)

- **Vérifier depuis le site, sans rien installer** : sur le site de la base commune, chaque fait en attente montre sa preuve et deux boutons, « C’est juste » et « C’est faux ». Une personne invitée lit la page, puis donne son avis. Il compte comme celui d’un volontaire, et le fait change d’état dans l’heure.
- Ton avis sur tes propres faits ne compte pas, et un même avis n’est jamais compté deux fois.

## 0.8.2 (17 décembre 2026)

- **Ta vérification compte** : un fait partagé part avec sa preuve (la page et la phrase qui le prouve). Le serveur de la base commune relit la page ; si la phrase y est, ta vérification compte comme 1er avis. Avec une source officielle, une seule autre personne suffit pour le valider.
- Une preuve que le serveur ne retrouve pas (page changée) n'est pas comptée : le fait attend alors deux autres personnes, comme avant.

## 0.8.1 (17 décembre 2026)

- **Le site de la base commune** montre ses étoiles : les faits validés et, à part, ceux qui attendent encore la vérification d'une autre personne, marqués « En attente de validation ».
- **Catégories** : un fait partagé garde la catégorie choisie chez toi. Les faits de la base commune se rangent dans les bonnes catégories du ciel, chez toi comme sur le site.

## 0.8.0 (17 décembre 2026)

- **Nouveau : la base commune ouvre, sur invitation.** Dans **Mes sujets**, colle le fichier d'invitation reçu pour la rejoindre.
- **Tu choisis ce qui part** : la liste de tes faits vérifiés s'affiche avec leur preuve et la phrase qui les prouve. Tu coches, tu partages. Seuls partent le fait, sa vidéo et sa source ; rien de tes documents, de tes sujets ni de tes réglages. Ce que tu ne coches pas ne t'est plus proposé.
- **D'autres personnes revérifient** chaque fait partagé avant qu'il entre dans la base commune. Personne ne vérifie ses propres faits.
- **Les faits validés par les autres** arrivent dans **Savoir** et chez ton IA branchée, marqués « base commune ».
- **« J'aide la base commune »** : quand tes sujets et tes vidéos sont finis, ton ordinateur vérifie quelques faits pour tout le monde. Il s'arrête dès que tu joues.
- Tu peux quitter la base commune quand tu veux ; les faits déjà reçus restent.

## 0.7.9 (17 décembre 2026)

- **Licence** : Argoveil est sous licence GPL-3.0 (fichier `LICENSE`).
- **Mises à jour** : le dépôt devient public ; Argoveil peut maintenant te proposer lui-même les nouvelles versions (rien n'est installé sans ton clic).

## 0.7.8 (17 décembre 2026)

- **Plus rapide** : le choix de l'étape suivante prend 1,4 s au lieu de 5 s (les réglages ne sont plus relus 15 000 fois). Le moteur vidéo n'attend plus 60 s pour rien à la fin d'un lot.
- **Moins d'appels au web** : une page déjà lue n'est pas retéléchargée pendant une revérification, une recherche identique faite il y a moins de 10 minutes est réutilisée, et quand le moteur de recherche dit « trop d'appels », tout le monde attend une seule fois.
- **Plus clair** : la fenêtre « Aide » peut se fermer ; le premier lancement ne montre que tes sujets ; « Qwen » devient « ton IA locale » ; brancher une autre IA est dit facultatif ; les deux zones de l'Accueil sont expliquées.
- **Messages** : à l'ajout d'une vidéo, à l'enregistrement ou quand Argoveil est arrêté, le message dit maintenant clairement quoi faire ; les tailles de téléchargement sont les mêmes partout ; meilleures étiquettes pour les lecteurs d'écran.

## 0.7.7 (17 décembre 2026)

- **Corrigé** : certaines vidéos YouTube échouaient au téléchargement, car le composant qui résout les défis de YouTube était trop vieux pour yt-dlp, l'outil de téléchargement. Il passe en 0.9.0, et le contrôle du moteur vérifie maintenant ce point.
- **Corrigé** : une vidéo remise dans la file n'est plus renvoyée en échec à cause d'un ancien bilan.
- **Plus rapide** : la recherche poussée ne lance sa 2e recherche que si la 1re n'a rien tranché. Moitié moins d'appels au web pour un fait vite prouvé.
- **Amélioré** : les faits qui citent une version ou une année sont revus tous les 30 jours au lieu de 90.

## 0.7.6 (17 décembre 2026)

- **Corrigé** : les commandes « pause » et « reprendre » envoyées par un outil marchaient, mais répondaient parfois par une coupure de connexion. Argoveil lit maintenant la demande en entier avant de répondre.

## 0.7.5 (17 décembre 2026)

- **Nouveau** : la recherche poussée reprend aussi les faits « En conflit », et les « Non vérifié » pour lesquels aucune page n'avait été trouvée, après les « Probable ». Plus de sources pour trancher un conflit, une seconde chance pour un fait mal cherché. Un fait toujours sans conclusion attend un mois avant un nouvel essai.
- Les avis, les publicités et les erreurs de lecture de la vidéo ne sont pas repris : le web ne peut pas les vérifier.

## 0.7.4 (17 décembre 2026)

- **Sécurité** : seule la fenêtre d'Argoveil ouverte par ton compte Windows peut lire ta base. Si un autre compte du même PC lance Argoveil, il a sa propre copie, sur un autre port, et ne voit pas la tienne.
- **Corrigé** : avec deux cartes NVIDIA, Argoveil utilise partout la carte qu'il a choisie.
- **Corrigé** : si le dossier du moteur sur C: est refusé, Argoveil prend un dossier de ton profil à la place.
- **Corrigé** : avant le grand téléchargement, Argoveil vérifie que tous les fichiers sont encore en ligne, au lieu de le découvrir après des gigaoctets.
- **Corrigé** : « Retester ma machine » refait vraiment toutes les mesures.
- **Corrigé** : la pause pendant un jeu lit la carte graphique d'une façon qui marche dans toutes les langues de Windows.
- **Changé** : les tailles annoncées sont les vraies : 11 à 18 Go à télécharger, 17 à 24 Go de place selon ta carte.
- **À savoir** : après cette mise à jour, ferme puis rouvre la fenêtre d'Argoveil.

## 0.7.3 (17 décembre 2026)

- **Nouveau** : si un fichier du moteur vidéo disparaît (souvent l'antivirus), Argoveil le voit et propose un bouton « Réparer ».
- **Nouveau** : une carte « Besoin d'aide ? » dans Réglages, et le bouton « ? » s'appelle maintenant « Aide ».
- **Changé** : des mots plus clairs : « Mes sujets » au lieu de « Mes buts », « Consignes IA » au lieu de « Skills », « Demande n° 11 » au lieu de « D011 ».
- **Corrigé** : une coupure d'internet pendant le grand téléchargement ne demande plus de relancer à la main : Argoveil réessaie jusqu'à 5 fois et reprend là où il en était.
- **Corrigé** : la désinstallation lit bien un dossier du moteur dont le nom a des accents, propose d'effacer un moteur à moitié installé et dit ce qui n'a pas pu être retiré.
- **Corrigé** : une panne de YouTube passait pour « aucun résultat » et une chaîne pouvait être oubliée pour toujours. Argoveil réessaie maintenant une heure plus tard, et revoit les chaînes inconnues tous les 30 jours.

## 0.7.2 (17 décembre 2026)

- **Nouveau** : avant le grand téléchargement, Argoveil vérifie ta carte graphique et dit clairement ce qui ne va pas : pas de carte NVIDIA, pilote absent ou trop ancien, carte trop petite ou trop vieille. Rien de lourd n'est téléchargé pour rien.
- **Nouveau** : sur une base vide, l'Accueil propose « Ajoute ta première vidéo ».
- **Nouveau** : une [aide à l'installation](docs/AIDE_INSTALLATION.md) pour l'alerte de Windows, l'antivirus et le composant Visual C++.
- **Corrigé** : si le moteur vidéo tombait en panne au chargement, Argoveil pouvait relancer la même vidéo sans fin. Il réessaie maintenant trois fois, puis attend.
- **Corrigé** : la vidéo, sa bande-son et ses images restaient sur le disque après l'analyse. Ils sont effacés une fois l'analyse rangée, et le disque ne se remplit plus.
- **Corrigé** : quand la recherche web est saturée, Argoveil attend un peu puis réessaie, au lieu de laisser des informations sans vérification.

## 0.7.1 (17 décembre 2026)

- **Nouveau** : à l'installation, une case (cochée) lance Argoveil quand Windows démarre. Il travaille alors sans ouvrir sa fenêtre. Pour l'enlever : réinstaller en décochant la case, ou retirer « Argoveil » des applications de démarrage de Windows.

## 0.7.0 (17 décembre 2026)

- **Nouveau** : la page « Demander ». Pose une question sur n’importe quel sujet. Argoveil lit plusieurs pages, les compare, te pose jusqu’à trois questions si c’est utile, puis te donne la solution qu’il choisit pour toi, les autres solutions et les sources.
- **Nouveau** : quand une page explique tout, la réponse contient une fiche à suivre (ce qu’il te faut, puis les étapes).
- **Nouveau** : pour les sujets où une erreur peut faire mal ou coûter cher, il cherche d’abord des sites officiels et te prévient quand il n’en trouve pas.
- **Nouveau** : ton IA branchée peut lancer une demande, te poser les questions et te lire la réponse.
- **Changé** : avant d’analyser une nouvelle vidéo, même demandée en premier, Argoveil finit tout le reste : vérifications, recherches poussées, projets GitHub à suivre, vieilles informations à revoir et étoiles à placer.
- **Ajouté** : une page pour soutenir le projet. Les dons ne sont pas encore ouverts.
- **Corrigé** : un modèle manquait dans la liste des licences.

## 0.6.0 (17 décembre 2026)

- **Nouveau** : le ciel du savoir est rangé par grandes catégories (Jeux vidéo, Intelligence artificielle, Création 3D…). L'IA du PC range chaque information d'après ce qu'elle dit.
- **Nouveau** : l'onglet « Skills ». Colle l'adresse d'un skill sur GitHub : Argoveil le lit sans l'installer, explique à quoi il sert et signale ce qui demande de l'attention.
- **Nouveau** : Argoveil lit aussi tes fichiers Word, Excel, PowerPoint, PDF et texte. Ils restent sur ton PC.
- **Nouveau** : dans les Réglages, sauvegarder et restaurer toutes tes données.
- **Nouveau** : « Signaler un problème » prépare un rapport que tu relis avant de l'envoyer toi-même.
- **Nouveau** : la recherche met les réponses les plus utiles en premier. Il faut télécharger un petit modèle de 0,6 Go dans les Réglages.
- **Changé** : « Reprendre » relance le travail tout de suite. Le délai ne sert plus qu'après un jeu.
- **Corrigé** : à la fin de l'explication (bouton « ? »), la liste des sujets recouvrait les réglages.
- **Retiré** : Context7, et Stack Overflow comme source.

## 0.5.0 (17 décembre 2026)

- **Nouveau** : le ciel du savoir est refait. La liste des sujets est à gauche ; passer la souris sur un sujet éclaire sa partie du ciel, un clic dessus le rapproche et montre ses sous-sujets.
- **Nouveau** : les étoiles sont rangées par sens. Un trait relie deux informations vraiment proches, et une étoile choisie montre ses voisines.
- **Nouveau** : l'IA du PC trouve et nomme les sous-sujets. Les nouvelles informations prennent leur place toutes seules, sans déplacer les autres.
- **Ajouté** : un bouton « Voir la suite » dans les résultats. Avant, seuls les 30 premiers étaient visibles.
- **Corrigé** : sur l'Accueil, les lignes du travail en cours étaient coupées. Elles sont maintenant entières.

## 0.4.5 (17 décembre 2026)

- **Corrigé** : Argoveil prenait de plus en plus de mémoire vive. Sur le PC d'essai, la mémoire occupée est passée de 29 à 19 Go pendant la vérification, et elle ne monte plus.

## 0.4.4 (17 décembre 2026)

- **Interne** : des vidéos peuvent passer avant tout le reste de la file. Il n'y a pas encore de bouton dans la fenêtre.

## 0.4.3 (17 décembre 2026)

- **Ajouté** : les fiches de Modrinth servent de source pour les plugins Minecraft (versions compatibles, date de mise à jour, licence).

## 0.4.2 (17 décembre 2026)

- **Corrigé** : certaines informations tirées des tableaux des pages web étaient trop courtes pour être comprises seules. Elles sont maintenant écrites en phrases complètes.

## 0.4.1 (16 décembre 2026)

- **Ajouté** : l'Accueil montre le travail étape par étape, avec ce qui reste à faire.
- **Ajouté** : on peut choisir le dossier du moteur vidéo, pas seulement le disque.
- **Corrigé** : une mise à jour coupée par l'arrêt du PC se termine à la prochaine ouverture de Windows.

## 0.4.0 (16 décembre 2026)

- **Ajouté** : un seul programme installe Argoveil, puis le moteur vidéo et les IA adaptées à la carte graphique. Le téléchargement reprend après une coupure.
- **Corrigé** : une page web mal codée pouvait bloquer la vérification.

## 0.3.0 (16 décembre 2026)

- **Ajouté** : le logo, et des sujets que chacun écrit lui-même.
- **Ajouté** : l'IA de la personne peut lire la base et demander une recherche, avec son accord.
- **Ajouté** : une nouvelle page de présentation.

## 0.2.2 (16 décembre 2026)

- **Amélioré** : la page « Savoir » et son ciel d'étoiles sont refaits.

## 0.2.1 (16 décembre 2026)

- **Corrigé** : une question posée à la base ne part plus en entier sur Internet, seulement des mots-clés.
- **Corrigé** : « 179 % » et « 179 $ » ne sont plus confondus.
- **Corrigé** : quand une page renvoie vers un autre site, c'est le site d'arrivée qui compte.
- **Corrigé** : un ancien prix n'est plus reconfirmé sans regarder si la page le donne encore comme actuel.
- **Corrigé** : après une pause, les informations déjà vérifiées entrent dans la base dès la reprise.
- **Corrigé** : deux sujets qui cherchent la même notion ne s'écrasent plus.

## 0.2.0 (16 décembre 2026)

- **Ajouté** : le premier programme d'installation, sans le moteur vidéo.
- **Ajouté** : le ciel du savoir, l'avis de mise à jour et le suivi des projets GitHub.
