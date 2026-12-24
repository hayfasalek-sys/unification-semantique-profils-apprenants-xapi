# Protocole de l'expérience réelle

**Mémoire :** Une approche d'unification sémantique des profils apprenants multi-plateformes via le standard xAPI (MR-SII, ISIGK)
**Autrice et participante :** Hayfa Salek. **Encadrant :** Dr Anis Kalboussi
**Protocole fixé le :** 6 octobre 2026, avant toute collecte. **Horodaté le :** 12 octobre 2026 (OpenTimestamps), avant toute collecte.
**Calendrier décalé le :** 12 octobre 2026, de trois jours, à la suite d'une panne matérielle (9 au 11 octobre) survenue avant toute collecte. Mesures, critères et seuils inchangés.

Ce protocole fixe ce qui sera mesuré et les critères de réussite avant la collecte. Les seuils ci-dessous sont aussi écrits dans le script `23_experience_reelle.py`. Ils ne seront pas modifiés après la collecte.

## 1. Objet

La chaîne d'unification a été éprouvée sur des données publiques et rejouées (OULAD, Jo Wilder), puis sur une source mobile simulée. L'expérience vérifie qu'elle fonctionne aussi sur des **traces réelles** :
- émises par deux plateformes du marché, avec leurs plugins standard ;
- produites par une vraie personne, qui est inscrite sur les deux plateformes sous deux identités différentes.

Elle complète l'évaluation de la chaîne (alignement, identité, graphe) et de la personnalisation à partir du profil unifié (objectif 5 du sujet).

Ce que l'expérience ne cherche pas à montrer :
- un effet de la personnalisation sur l'apprentissage ;
- une propriété générale des apprenants. Avec une seule participante, aucune généralisation n'est possible.

## 2. Dispositif

| Plateforme | Version | Émission xAPI | Identifiant de l'apprenante dans les traces |
|---|---|---|---|
| Moodle (LMS de l'université) | 4.5 LTS | plugin Logstore xAPI, envoi par tâche planifiée | `account` : nom d'utilisateur et adresse du site |
| Chamilo (plateforme de formation) | 1.11.38 | plugin Experience API (xAPI), envoi par tâche planifiée | `mbox` : adresse électronique, différente de celle du compte Moodle |

Les deux plateformes envoient leurs déclarations au même LRS (Veracity). Aucune déclaration n'est écrite à la main ni modifiée. Le registre des identités tient le rôle de l'annuaire de l'établissement : il associe chaque compte à un identifiant institutionnel. C'est le seul lien entre les deux identités.

## 3. Participante et éthique

- **Une participante :** l'autrice, qui consent à l'utilisation de ses propres traces. Aucune donnée d'un tiers n'est collectée. Les comptes administrateurs servent à créer les cours ; leurs traces ne sont pas rattachées à une personne.
- **Données personnelles :**
  - adresses électroniques et noms d'utilisateur restent dans le dossier de données local ;
  - le graphe ne contient que l'empreinte SHA-1 de l'adresse électronique ;
  - les fichiers publiés ou annexés au mémoire ne contiennent aucun identifiant en clair.
- **Biais connu :** la participante connaît l'hypothèse. Trois mesures le limitent :
  - le plan d'utilisation est fixé à l'avance ;
  - les règles d'alignement sont décidées avant de regarder les profils ;
  - les profils ne sont pas consultés avant la fin de la collecte.

## 4. Déroulement

| Étape | Dates | Contenu |
|---|---|---|
| Installation et cours | 7 et 8 octobre | Moodle et Chamilo, plugins, comptes ; création des deux cours (`GUIDE_INSTALLATION.md`) |
| Pilote et règles | 12 octobre | Une séance sur chaque plateforme, inventaire du vocabulaire, propositions du script 21, décisions d'alignement datées |
| Collecte | 13 au 24 octobre | 30 à 45 minutes par jour selon le plan du guide (étape 5) ; journal de bord rempli chaque soir |
| Analyse | 25 octobre | `python 23_experience_reelle.py` |

Les deux cours :
- **Moodle** : « Introduction à la science des données ». 4 sections : pages, liens, fichiers, 4 tests notés et un forum.
- **Chamilo** : « Python pour l'analyse de données ». Un parcours de 8 étapes et 3 exercices d'auto-évaluation.

Le partage des rôles reproduit le scénario du sujet : un cours universitaire d'un côté, une formation complémentaire de l'autre.

## 5. Mesures

| Mesure | Définition |
|---|---|
| E1 Émission | Part des déclarations exploitables (identifiant, acteur, verbe, objet, horodatage) par plateforme ; délai entre l'action et l'enregistrement par le LRS |
| E2 Alignement | Inventaire des couples « verbe x type d'activité » ; part des déclarations alignées, hors périmètre et sans règle ; accord des propositions du script 21 avec les décisions de l'experte (première proposition, trois premières) |
| E3 Identité | Comptes reliés à une personne par le registre (règle CONSTRUCT) ; comptes reliés à deux personnes ; événements sans personne ; présence de la participante sur deux plateformes ; contrôles HermiT |
| E4 Fidélité | Séances du journal de bord (jour x plateforme) retrouvées dans les traces, et jours de traces sans séance notée |
| E5 Profils et personnalisation | Profil Moodle seul, Chamilo seul et profil unifié. La méthode du script 22 est appliquée à chaque profil séparé et au profil unifié, avec le même groupe de référence (apprenants d'OULAD ayant réussi) : recommandations évitées, recommandations nouvelles, contenus proposés sur chaque plateforme |

## 6. Critères fixés avant la collecte

| Critère | Seuil | Raison du seuil |
|---|---|---|
| C1 Émission | ≥ 95 % de déclarations exploitables, sur chaque plateforme | Plugins standard : un taux plus bas signalerait un défaut de configuration ou de format ; la marge couvre les incidents ponctuels |
| C2 Alignement | ≥ 80 % des déclarations de la participante alignées sur un concept commun, et aucune classée par défaut | Moodle émet des événements techniques (connexion, déconnexion) qui sortent légitimement du périmètre pédagogique ; les traces d'OULAD, entièrement couvertes par les 43 règles, n'en contenaient pas |
| C3 Identité | Tous les comptes du registre reliés à leur personne ; 0 compte relié à deux personnes ; 0 événement aligné de la participante sans lien vers elle ; profil présent sur les deux plateformes ; HermiT : graphe cohérent et erreurs volontaires détectées | Exigences du modèle v5, identiques à celles du script 19 |
| C4 Fidélité | ≥ 90 % des séances notées retrouvées dans les traces, et aucun jour de traces sans séance notée | Tolère un oubli d'envoi sur une dizaine de séances ; un jour de traces sans séance signalerait une attribution erronée |
| C5 Personnalisation | Descriptif, sans seuil | Une seule participante : on décrit ce que l'unification change pour elle, sans conclure à un effet |

## 7. Règles de conduite

- Les seuils ne changent pas après la collecte. Un critère non satisfait est rapporté tel quel, avec l'analyse de sa cause.
- Les règles d'alignement des deux plateformes sont décidées après l'inventaire du pilote, avant toute consultation des profils. Elles ne sont jamais modifiées pour améliorer un résultat. Une règle ajoutée pendant la collecte, pour un couple nouveau, garde sa date et est signalée.
- Aucune trace n'est supprimée ni modifiée. Les déclarations sans règle sont comptées et écartées, jamais classées par défaut.
- Le journal de bord est rempli le jour même.

## 8. Limites annoncées

- **N = 1** et participante autrice de l'hypothèse : les profils obtenus ne représentent aucun public.
- **Durée courte**, 12 jours, et cours construits pour l'expérience.
- **Groupe de référence de la personnalisation issu d'OULAD** : traces agrégées par jour, alors que les traces réelles sont des actions isolées. Les diagnostics sont illustratifs. La comparaison entre profil séparé et profil unifié reste valable, car elle utilise la même référence des deux côtés.
- **Registre tenu à la main** : la réconciliation suppose un annuaire, comme dans un établissement réel. Elle n'est pas automatique.
- **Pas de mesure d'effet** des recommandations sur l'apprentissage.
