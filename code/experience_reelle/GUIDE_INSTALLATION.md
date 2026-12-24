# Expérience réelle : installation et déroulement

Deux plateformes installées chez vous émettent elles-mêmes leurs traces xAPI vers votre LRS Veracity. Vous les utilisez comme apprenante pendant une douzaine de jours. Le script 23 refait ensuite, sur ces traces réelles, tout le chemin du mémoire : alignement, identité, graphe, profils et personnalisation.

| Plateforme | Rôle dans l'expérience | Identifie l'apprenante par | Adresse |
|---|---|---|---|
| Moodle 4.5 + plugin Logstore xAPI | LMS de l'université : cours « Introduction à la science des données » | son nom d'utilisateur (`account`) | http://localhost:8080 |
| Chamilo 1.11 + plugin Experience API (xAPI) | Plateforme de formation : cours « Python pour l'analyse de données » | son adresse électronique (`mbox`) | http://localhost:8082 |

Les deux plateformes diffèrent donc sur les deux plans étudiés dans le mémoire :
- **le vocabulaire** : verbes et types d'activité propres à chaque plugin ;
- **l'identité** : un nom d'utilisateur d'un côté, une adresse électronique de l'autre. Rien dans les traces ne permet de les relier ; seul le registre des identités le fait.

Le protocole (critères fixés avant la collecte) est dans `PROTOCOLE_ETUDE.md`. Horodatez-le **avant** le premier jour de collecte (empreinte SHA-256 et OpenTimestamps) : cette date prouve que les critères n'ont pas été choisis après coup.

## Calendrier

Calendrier décalé de trois jours le 12 octobre (panne matérielle du 9 au 11 octobre, avant toute collecte).

| Dates | Étape | Durée |
|---|---|---|
| 7 et 8 octobre | Installation de Moodle puis de Chamilo, plugins, contrôle d'envoi (étapes 1 et 2) | 3 h environ |
| 8 octobre | Création des deux cours et du registre (étape 3) | 3 h environ |
| 12 octobre | Séance pilote, inventaire, règles, horodatage du protocole (étape 4) | 2 h environ |
| 13 au 24 octobre | Collecte : 30 à 45 minutes par jour (étape 5) | 12 jours |
| 25 octobre | Analyse (étape 6), puis rédaction | 1 h |

Toutes les commandes se tapent dans le terminal de VS Code, **depuis le dossier `code`** (celui qui contient `.env`).

---

## 0. Avant de commencer

**Fichier `.env`.** Ouvrez `.env.example` et copiez dans votre `.env` le bloc « Expérience réelle ». Choisissez les mots de passe : au moins 8 caractères, avec majuscule, minuscule, chiffre et « _ » ou « - », **sans espace, sans `$` ni `#`** (l'image Moodle transmet ces valeurs sans guillemets). Gardez :
- `MOODLE_URL=http://localhost:8080` et `CHAMILO_URL=http://localhost:8082` : le script 23 reconnaît les traces des deux plateformes à ces adresses ;
- `EXPERIENCE_DEBUT=2026-10-08` : le jour où vous créerez les cours. Le script 23 ne lit que les déclarations reçues depuis cette date.

**Mémoire de Docker.** Votre ordinateur a 11 Go de mémoire. Si Docker devient lent, créez ou modifiez `C:\Users\<vous>\.wslconfig` :

```
[wsl2]
memory=7GB
swap=4GB
```

puis redémarrez Docker Desktop. Vous pouvez faire tourner Moodle, Chamilo et Fuseki en même temps ; arrêtez ce qui ne sert pas.

---

## 1. Moodle

### 1.1 Démarrer

```
docker compose --env-file .env -f experience_reelle/docker-compose.yml --profile moodle up -d
docker compose --env-file .env -f experience_reelle/docker-compose.yml logs -f moodle
```

Le premier démarrage installe Moodle : comptez 5 à 10 minutes. Quand le journal ne bouge plus et ne montre pas d'erreur, faites Ctrl+C. Le journal s'arrête, Moodle continue de tourner.

Ouvrez http://localhost:8080 et connectez-vous : identifiant `admin`, mot de passe `MOODLE_ADMIN_PASSWORD`.

> Si l'image ne se télécharge pas (« manifest unknown »), mettez dans `.env` : `MOODLE_IMAGE=erseco/alpine-moodle:v4.5.14`, ou `MOODLE_IMAGE=ghcr.io/erseco/alpine-moodle:v4.5.15`, puis relancez la commande.

### 1.2 Installer le plugin Logstore xAPI

1. Sur https://moodle.org/plugins/logstore_xapi, onglet *Versions*, téléchargez une version qui indique **Moodle 4.5** parmi les versions prises en charge. Ne décompressez pas le fichier ZIP.
2. Dans Moodle : *Administration du site > Plugins > Installer des plugins*. Déposez le ZIP, puis cliquez sur *Installer le plugin depuis le fichier ZIP*.
3. Cliquez sur *Continuer*, puis sur *Mettre à jour la base de données Moodle maintenant*.

Si Moodle refuse parce qu'un dossier n'est pas accessible en écriture, installez le plugin par la ligne de commande. Remplacez `logstore_xapi.zip` par le nom du fichier téléchargé et placez-le dans `code` :

```
docker compose --env-file .env -f experience_reelle/docker-compose.yml cp logstore_xapi.zip moodle:/tmp/xapi.zip
docker compose --env-file .env -f experience_reelle/docker-compose.yml exec moodle sh -c "cd /var/www/html/admin/tool/log/store && unzip -o /tmp/xapi.zip"
docker compose --env-file .env -f experience_reelle/docker-compose.yml exec moodle php /var/www/html/admin/cli/upgrade.php --non-interactive
```

### 1.3 Régler le plugin

Après l'installation, Moodle affiche les réglages du plugin. Vous les retrouvez ensuite dans *Administration du site > Plugins > Journaux > Logstore xAPI*. Les intitulés sont en anglais :

| Réglage | Valeur |
|---|---|
| LRS endpoint | `https://votre-lrs.lrs.io/xapi/` |
| LRS auth key | votre clé Veracity (`LRS_UTILISATEUR` dans `.env`) |
| LRS auth secret | votre secret Veracity (`LRS_MOT_DE_PASSE`) |
| Send statements by scheduled task? | coché |
| Identify users by email | **décoché** |
| Identify users by username | **coché** |
| Include actions with these routes | tout coché (laissez la valeur par défaut) |

Enregistrez.

**Pourquoi le nom d'utilisateur ?** Sur Chamilo, vous serez identifiée par une adresse électronique. Les deux plateformes vous désignent ainsi de deux façons sans rapport, comme dans la réalité. C'est la situation que le modèle d'identité v5 doit résoudre.

### 1.4 Activer le journal xAPI

*Administration du site > Plugins > Journaux > Gérer les journaux* (« Manage log stores ») : cliquez sur l'œil de la ligne *Logstore xAPI* pour l'activer.

### 1.5 Créer votre compte d'étudiante

*Administration du site > Utilisateurs > Ajouter un utilisateur* :
- **Nom d'utilisateur** : par exemple `etudiant01`. C'est lui qui part dans les traces.
- **Adresse électronique** : n'importe laquelle, mais **différente** de celle que vous utiliserez sur Chamilo.

Notez le nom d'utilisateur : il ira dans le registre (étape 3).

### 1.6 Créer le cours

*Administration du site > Cours > Gérer les cours et catégories > Créer un cours* : « Introduction à la science des données », format thématique, 4 sections. Contenu proposé ; des textes courts écrits par vous suffisent :

| Section | Activités |
|---|---|
| Généralités | Forum « Questions sur le cours » |
| 1. Données et questions | Page « Qu'est-ce que la science des données ? » ; URL vers une ressource ouverte ; Test 1 |
| 2. Préparer les données | Page « Nettoyer un jeu de données » ; Fichier (un PDF) ; Test 2 |
| 3. Visualiser | Page « Choisir un graphique » ; URL ; Test 3 |
| 4. Modéliser | Page « Régression et classification » ; Fichier ; Test 4 |

Chaque test : 5 questions à choix multiple, note sur 10, 2 tentatives autorisées.

Inscrivez votre compte d'étudiante au cours : *Participants > Inscrire des utilisateurs*, rôle Étudiant.

**Ouvrez une fois chaque activité avec le compte admin.** Le LRS connaît ainsi tout le cours, ce qui permet au script 23 de recommander des contenus que vous n'avez pas encore ouverts. Le compte admin n'est pas dans le registre : il devient un « apprenant non identifié » et n'entre pas dans votre profil.

### 1.7 Vérifier l'envoi

1. Ouvrez une fenêtre de navigation privée et connectez-vous avec votre compte d'étudiante.
2. Ouvrez une page du cours.
3. Attendez 5 minutes : la tâche planifiée de Moodle envoie les traces par lots.
4. Lancez :

```
python 23_experience_reelle.py --inventaire
```

Le tableau « Par plateforme » doit afficher `Moodle-Reel`. Si rien n'arrive au bout de 10 minutes, consultez le tableau « En cas de problème » en fin de guide.

---

## 2. Chamilo

### 2.1 Construire et démarrer

```
docker compose --env-file .env -f experience_reelle/docker-compose.yml --profile chamilo up -d --build
```

La première fois, Docker construit l'image : il télécharge PHP, puis l'archive officielle de Chamilo (370 Mo). Comptez 10 à 20 minutes.

### 2.2 Installer Chamilo

Ouvrez http://localhost:8082. L'assistant d'installation démarre ; sinon, ouvrez http://localhost:8082/main/install/index.php.

1. **Langue** : Français. Vérification des prérequis : tout doit être vert ou orange. Cliquez sur *Nouvelle installation*.
2. **Licence** : acceptez.
3. **Base de données** :

| Champ | Valeur |
|---|---|
| Hôte | `chamilo_db` |
| Port | `3306` |
| Identifiant | `chamilo` |
| Mot de passe | `CHAMILO_DB_PASSWORD` (dans `.env`) |
| Nom de la base | `chamilo` |

   L'avertissement « une base de données de même nom existe déjà » est normal : Docker l'a créée vide.
4. **Configuration** :
   - administrateur : identifiant `admin` et un mot de passe de votre choix ;
   - nom de la plateforme : `Formation` ;
   - institution : `ISIGK` ;
   - URL : laissez `http://localhost:8082/`. Elle doit rester identique à `CHAMILO_URL`.
5. Lancez l'installation, puis connectez-vous en `admin`.

### 2.3 Activer et régler le plugin xAPI

1. *Administration > Plugins* : cochez **Experience API (xAPI)**, puis *Activer les plugins sélectionnés*.
2. Cliquez sur *Configurer*, sur la ligne du plugin :

| Réglage | Valeur |
|---|---|
| Point d'entrée LRS (LRS endpoint) | `https://votre-lrs.lrs.io/xapi` |
| Utilisateur LRS | votre clé Veracity |
| Mot de passe LRS | votre secret Veracity |
| Cron: LRS endpoint, user, password | vides |
| Namespace UUID | ne pas modifier |
| Élément de parcours visionné | coché |
| Parcours terminé | coché |
| Exercice terminé | coché |
| Question d'exercice répondue | coché |
| Événements de portfolio | décoché |

Enregistrez.

Chamilo garde les déclarations dans sa base. Le service `chamilo_cron` du fichier Docker les envoie au LRS toutes les deux minutes : vous n'avez rien à lancer.

### 2.4 Créer votre compte et le cours

*Administration > Utilisateurs > Ajouter un utilisateur* :
- profil Apprenant ;
- une **autre adresse électronique** que sur Moodle. Par exemple, votre adresse avec un suffixe : `prenom.nom+chamilo@…` arrive dans la même boîte.

Créez le cours « Python pour l'analyse de données » (*Administration > Cours > Créer un cours*) et inscrivez-y votre compte.

Dans le cours, créez **un parcours** (outil *Parcours*) de 8 étapes. Chaque étape est un document créé dans Chamilo, quelques lignes et un exemple de code :
1. Series
2. DataFrame
3. Lire un CSV
4. Sélectionner
5. Filtrer
6. Grouper (groupby)
7. Fusionner
8. Tracer un graphique

Ajoutez au parcours **3 exercices d'auto-évaluation** (outil *Exercices*), placés après les étapes 3, 6 et 8 : 4 questions chacun, tentatives illimitées, correction affichée à la fin.

**Important.** Le plugin ne trace que les **parcours** et les **exercices**. Un document ouvert hors parcours ne produit aucune déclaration. Suivez donc le cours par le parcours.

Comme sur Moodle, parcourez une fois le parcours avec le compte admin, en vue apprenant.

### 2.5 Vérifier l'envoi

1. Avec votre compte d'apprenante (fenêtre privée), ouvrez la première étape du parcours.
2. Attendez 2 à 3 minutes.
3. Lancez `python 23_experience_reelle.py --inventaire` : `Chamilo-Reel` doit apparaître.

Pour voir ce que fait l'envoi :

```
docker compose --env-file .env -f experience_reelle/docker-compose.yml logs --tail 20 chamilo_cron
```

« No statements to process » signifie que tout est parti.

---

## 3. Registre des identités et journal de bord

Le premier lancement du script 23 a copié trois fichiers dans `C:\chemin\vers\le\depot\experience_reelle\`. Ils contiennent vos identifiants : ils restent dans votre dossier de données, hors du dossier de code, et ne se publient pas.

**`registre_identites.csv`** joue le rôle de l'annuaire de l'université : il relie chaque compte à un même identifiant institutionnel. Remplacez les deux exemples :

```
id_institutionnel;plateforme;type_identifiant;homepage;identifiant;remarque
ETU-2026-001;Moodle-Reel;account;http://localhost:8080;etudiant01;compte Moodle
ETU-2026-001;Chamilo-Reel;mbox;;prenom.nom+chamilo@exemple.org;compte Chamilo
```

Le tableau « Comptes vus » de `inventaire.md` vous montre les comptes tels qu'ils arrivent au LRS.

**`journal_de_bord.csv`** : une ligne par séance et par plateforme, remplie le jour même. Le script compare ce journal aux traces (critère C4).

```
date;plateforme;debut;fin;activites;remarque
2026-10-13;Moodle-Reel;20:00;20:35;Page de la section 1;
2026-10-13;Chamilo-Reel;20:40;21:05;étapes 1 et 2;
```

**`catalogue_cours.csv`** est facultatif. Il sert à lister les activités qu'aucun compte n'a ouvertes, et que les traces ne peuvent donc pas faire connaître.

---

## 4. Séance pilote, inventaire et règles (avant la collecte)

1. **Séance pilote.** Avec vos deux comptes d'apprenante, faites une séance courte sur chaque plateforme. Utilisez chaque sorte d'activité au moins une fois : page, URL, fichier, test et forum sur Moodle ; étape de parcours et exercice sur Chamilo. Notez-la dans le journal avec la remarque « pilote ».
2. **Inventaire.**

   ```
   python 23_experience_reelle.py --inventaire
   ```

   Le script écrit `resultats_experience_reelle/inventaire.md`, qui contient tous les couples « verbe x type d'activité » reçus, et `valeurs_a_aligner.csv`.
3. **Propositions.** Le script 21 les produit, sans LLM :

   ```
   python 21_alignement_automatique.py --proposer "C:/chemin/vers/le/depot/resultats_experience_reelle/valeurs_a_aligner.csv"
   ```

4. **Vos décisions.** Ouvrez `resultats_alignement_auto/propositions_valeurs_a_aligner.csv` dans Excel. Pour chaque ligne, remplissez :
   - `decision` : un des 10 concepts communs, ou `AUCUN` pour une valeur hors périmètre (connexion, déconnexion…) ;
   - `type_alignement` : `direct`, `partiel` ou `specifique` ;
   - `justification` : une phrase, **sans point-virgule**.

   Décidez comme pour les 43 règles, à partir du sens de l'action et sans regarder vos profils. Enregistrez au format « CSV (séparateur : point-virgule) ».
5. **Validation.**

   ```
   python 23_experience_reelle.py --valider-regles
   ```

   Vos décisions vont dans `experience_reelle/alignment_rules_reel.csv`, avec la date. Le script affiche l'accord entre les propositions automatiques et vos décisions : c'est un résultat à reprendre au chapitre 6, à côté du 5/9 et du 6/9 de la source mobile.

Si un couple nouveau apparaît pendant la collecte, refaites les étapes 2 à 5. La date de décision distingue ces règles tardives, à mentionner dans le mémoire.

---

## 5. Collecte (13 au 24 octobre)

Chaque jour, 30 à 45 minutes. Les 12 jours forment 4 blocs de 3 jours, un par section du cours Moodle :

| Jour du bloc | Moodle (université) | Chamilo (formation) |
|---|---|---|
| 1er jour | la page de la section | deux étapes du parcours |
| 2e jour | la ressource de la section (URL ou fichier) ; le forum si vous avez une question | — |
| 3e jour | le test de la section | deux étapes du parcours, puis l'exercice qui les suit s'il y en a un |

Le parcours Chamilo n'a que 8 étapes : elles sont réparties sur les 4 blocs, et le dernier bloc sert à revoir. Plan jour par jour, précisé le 12 octobre, avant la collecte :

| Jour | Date | Moodle (université) | Chamilo (formation) |
|---|---|---|---|
| 1 | mar. 13 oct. | Page « Qu'est-ce que la science des données ? » | Étapes 1 et 2 |
| 2 | mer. 14 oct. | Article de référence (URL) ; forum si question | — |
| 3 | jeu. 15 oct. | Test 1 | Étape 3, puis Auto-évaluation 1 |
| 4 | ven. 16 oct. | Page « Nettoyer un jeu de données » | Étapes 4 et 5 |
| 5 | sam. 17 oct. | Fiche nettoyage (fichier) ; forum si question | — |
| 6 | dim. 18 oct. | Test 2 | Étape 6, puis Auto-évaluation 2 |
| 7 | lun. 19 oct. | Page « Choisir un graphique » | Étape 7 |
| 8 | mar. 20 oct. | Galerie de graphiques (URL) ; forum si question | — |
| 9 | mer. 21 oct. | Test 3 | Étape 8, puis Auto-évaluation 3 |
| 10 | jeu. 22 oct. | Page « Régression et classification » | Relire deux étapes au choix |
| 11 | ven. 23 oct. | Fiche régression (fichier) ; forum si question | — |
| 12 | sam. 24 oct. | Test 4 | Refaire une auto-évaluation au choix |

Écrivez dans le forum au moins trois fois pendant la période : une question ou une réponse.

Ce plan fixe ce qui est disponible et le rythme. Pour le reste, apprenez normalement : relisez une étape, refaites un test ou un exercice si vous le souhaitez. Ne regardez pas vos profils avant la fin de la collecte. Remplissez le journal de bord chaque soir.

Arrêter les plateformes le soir est inutile. Si vous éteignez l'ordinateur, relancez Docker Desktop le lendemain : les conteneurs redémarrent seuls.

---

## 6. Analyse (25 octobre)

```
python 23_experience_reelle.py
```

Le script lit le LRS, puis construit le graphe et fait les contrôles. Il écrit dans `resultats_experience_reelle/` :

| Fichier | Contenu |
|---|---|
| `rapport_experience_reelle.md` | Verdicts des critères C1 à C4, émission, alignement, identité, journal, profils, personnalisation, traçabilité d'un événement |
| `fig_profils_reels.pdf` | Profils Moodle seul, Chamilo seul et profil unifié (figure pour le chapitre 7) |
| `graphe_experience_reelle.ttl` | Le graphe (modèle v5) |
| `profils_reels.csv`, `personnalisation_reelle.csv`, `recommandations_reelles.csv`, `verdicts_criteres.csv` | Tableaux |
| `traces_normalisees.csv` | Une ligne par déclaration, sans adresse électronique |

Pour voir vos données dans le tableau de bord, chargez le graphe dans Fuseki, en plus du graphe à trois sources :

```
python charger_fuseki.py "C:/chemin/vers/le/depot/resultats_experience_reelle/graphe_experience_reelle.ttl"
```

Dans l'onglet *Personnalisation*, choisissez `Student_ETU-2026-001` : profils Moodle-Reel et Chamilo-Reel, profil unifié, diagnostic et comparaison.

Les fichiers à m'envoyer :
- `rapport_experience_reelle.md` ;
- `fig_profils_reels.png` ;
- `inventaire.md`.

Ne m'envoyez pas `traces_brutes.jsonl` : il contient votre adresse électronique.

---

## 7. Arrêter, reprendre, sauvegarder

```
docker compose --env-file .env -f experience_reelle/docker-compose.yml --profile moodle --profile chamilo stop
docker compose --env-file .env -f experience_reelle/docker-compose.yml --profile moodle --profile chamilo up -d
```

**N'utilisez pas `down -v`** pendant l'expérience : cette commande efface les deux sites. Les traces, elles, sont en sécurité dans le LRS.

---

## En cas de problème

| Symptôme | Cause probable | Que faire |
|---|---|---|
| `required variable MOODLE_ADMIN_PASSWORD is missing` | bloc « Expérience réelle » absent de `.env`, ou `--env-file .env` oublié | compléter `.env` ; garder `--env-file .env` dans la commande |
| Téléchargement d'image interrompu : `short read`, `unexpected EOF` | connexion lente ou instable, plusieurs couches téléchargées en même temps | Docker Desktop > *Settings > Docker Engine* : ajouter `"max-concurrent-downloads": 1`, *Apply & restart* ; puis télécharger chaque image seule avec `docker pull` en boucle (PowerShell : `do { docker pull postgres:16-alpine } until ($LASTEXITCODE -eq 0)`) ; les couches déjà reçues sont gardées |
| Moodle redémarre en boucle : « Options non reconnues » | espace dans le nom du site ou dans un mot de passe | corriger `.env` ou le fichier Docker, puis repartir de zéro : `down -v` puis `up -d` (seulement avant d'avoir créé le cours) |
| Port 8080 ou 8082 déjà utilisé | un autre programme occupe le port | Moodle : arrêter ce programme (le port de Moodle doit être 8080 dehors comme dedans) ; Chamilo : changer `"8082:80"` en `"8092:80"` **et** `CHAMILO_URL`, avant l'installation de Chamilo |
| Moodle : `ERR_TOO_MANY_REDIRECTS` | port de `MOODLE_URL` différent de 8080 | `MOODLE_URL=http://localhost:8080` et ports `"8080:8080"`, puis `up -d` ; effacer les cookies de localhost |
| Moodle : aucune trace dans le LRS | journal xAPI non activé (1.4), clé erronée, ou envoi pas encore fait | vérifier 1.3 et 1.4 ; *Administration du site > Serveur > Tâches > Tâches programmées* : la tâche du plugin xAPI doit tourner ; attendre 5 minutes |
| Moodle : erreurs d'envoi | adresse du LRS incomplète | « LRS endpoint » doit se terminer par `/xapi/` |
| Chamilo : aucune trace | plugin non configuré, cases non cochées, ou document ouvert hors parcours | vérifier 2.3 ; suivre le cours par le parcours ; lire `logs chamilo_cron` |
| `logs chamilo_cron` montre « Class 'Http\Adapter\Guzzle7\Client' not found » | défaut de l'archive Chamilo 1.11.38 : le plugin xAPI appelle l'adaptateur Guzzle 7, l'archive fournit Guzzle 6 (corrigé dans le Dockerfile pour les nouvelles installations) | `docker compose --env-file .env -f experience_reelle/docker-compose.yml exec chamilo sed -i "s/Guzzle7/Guzzle6/" /var/www/html/plugin/xapi/src/XApiPlugin.php` ; les déclarations en attente partent au passage suivant (2 min) |
| `logs chamilo_cron` montre « Base table or view not found: 1146 » | le plugin xAPI n'est pas encore installé (ses tables n'existent pas) : normal avant 2.3 | rien à faire. Pendant l'expérience, ne jamais *désinstaller* le plugin : cela supprime ses tables, donc les déclarations en attente, et remet ses réglages par défaut (le désactiver ne supprime rien) |
| `logs chamilo_cron` montre « Error in statement: » à chaque passage pour la même déclaration | le LRS refuse cette déclaration ; Chamilo la garde et la représente toutes les 2 minutes, les autres partent normalement | `experience_reelle/diag_xapi.php` (lecture seule) affiche les déclarations en attente, adresse masquée |
| `logs chamilo_cron` montre « 401 » | clé ou secret Veracity erronés | corriger dans *Configurer* (2.3) |
| Construction de l'image Chamilo : erreur `apt-get` ou `404 Not Found` | Debian 11 n'est plus suivie | le Dockerfile utilise une copie figée des dépôts (snapshot.debian.org) ; si ce site est lent, relancer simplement la construction |
| L'assistant Chamilo ne trouve pas la base | `chamilo_db` pas encore prêt | attendre 30 secondes ; sinon, identifiant `root` et `CHAMILO_DB_ROOT_PASSWORD` |
| Script 23 : « Aucune déclaration ne correspond au registre » | identifiant mal recopié | comparer le registre au tableau « Comptes vus » de `inventaire.md` |
| Script 23 : « trop de colonnes » | point-virgule dans une justification ou une remarque | le remplacer par une virgule |

## Et Open edX ?

Il n'est pas dans le kit. Tutor, l'outil d'installation d'Open edX, demande à lui seul environ 8 Go de mémoire. Sur votre ordinateur, il ne tiendrait pas à côté de Moodle et de Chamilo. Deux plateformes réelles qui diffèrent par le vocabulaire et par l'identité suffisent à l'expérience. Dans le mémoire, une troisième plateforme réelle (MOOC) peut figurer parmi les perspectives.
