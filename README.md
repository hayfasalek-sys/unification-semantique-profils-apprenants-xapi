<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo_fond_bleu.png">
    <img src="docs/images/logo.png" alt="Logo du mémoire : unification sémantique des profils apprenants" width="130">
  </picture>
</p>

# Unification sémantique des profils apprenants multi-plateformes via xAPI

Code, ontologie et résultats du mémoire de Mastère de recherche de Hayfa Salek (2026).

*English version below.*

---

## Français

### Sujet

Un même apprenant laisse des traces dans plusieurs environnements : une plateforme de cours (LMS), un jeu sérieux, une application mobile. Chaque environnement décrit ces traces avec son propre vocabulaire, ce qui empêche de construire un profil unique. Ce dépôt met en œuvre une chaîne qui :

1. convertit les traces de deux jeux de données publics (OULAD, LMS de l'Open University ; Jo Wilder, jeu sérieux) en déclarations **xAPI** stockées dans un LRS ;
2. les aligne sur une **ontologie** OWL (`learner_ontology_v5.owl`) grâce à 43 **règles d'alignement** typées (direct, partiel, spécifique) et justifiées : chaque événement garde son vocabulaire natif et reçoit un concept commun (navigation, contenu, ressource, auto-évaluation, évaluation, social, inscription) ;
3. réconcilie les identités (personne, compte, session) dans un graphe RDF unifié, interrogeable en **SPARQL** (Apache Jena Fuseki) et contrôlé par HermiT et **SHACL** ;
4. évalue l'apport du profil unifié : couverture et cohérence de l'alignement, prédiction de l'échec (QR3), transfert entre modules, réplication sur Jo Wilder, source mobile simulée, personnalisation, et une expérience réelle avec Moodle et Chamilo.

### Structure du dépôt

```
.
├── README.md, LICENSE, requirements.txt, .gitignore
├── learner_ontology_v5.owl                     ontologie (v5, modèle d'identité à trois niveaux)
├── alignment_rules.csv                         les 43 règles d'alignement
├── unified_profiles_v5.ttl                     graphe unifié (échantillons OULAD + Jo Wilder)
├── experience_reelle/                          règles et catalogue de l'expérience Moodle/Chamilo
├── resultats_*/  resultats_*.csv               résultats produits par les scripts
├── resultats_accord_annotateurs/               accord à l'aveugle avec deux annotateurs (81 décisions)
├── docs/images/                                logo du mémoire et image d'aperçu du dépôt
└── code/
    ├── 01_ … 30_*.py, 28_echelle_mesurer.sh    scripts numérotés (ordre ci-dessous)
    ├── commun.py, mobile_commun.py, personnalisation.py
    ├── charger_fuseki.py                       chargement de l'ontologie et du graphe dans Fuseki
    ├── construire_fiche.py                     fiche d'annotation à l'aveugle
    ├── shacl/                                  formes SHACL et tests de mutation
    ├── tableau_de_bord/                        interface Streamlit
    ├── experience_reelle/                      Moodle + Chamilo sous Docker, guide et protocole
    ├── Dockerfile, docker-compose.yml, tout_lancer.sh
    ├── requirements.txt
    └── .env.example                            modèle du fichier de configuration
```

### Installation

Prérequis : Python 3.12 ou 3.13 ; Java (pour le raisonneur HermiT via owlready2) ; facultativement Docker et Apache Jena Fuseki.

```bash
git clone https://github.com/hayfasalek-sys/unification-semantique-profils-apprenants-xapi.git && cd unification-semantique-profils-apprenants-xapi
python -m venv .venv && source .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r requirements.txt
cp code/.env.example code/.env                          # puis complétez code/.env
```

Le fichier `code/.env` ne sert qu'aux étapes qui utilisent un LRS, Fuseki ou l'expérience réelle. Les scripts lisent les données à la racine du dépôt (ou dans `MEMOIRE_BASE` / `MEMOIRE_DIR` si ces variables sont définies).

Avec Docker (Fuseki + tableau de bord + chaîne) :

```bash
cd code
docker compose build
docker compose up -d fuseki tableau_de_bord        # http://localhost:3030 et http://localhost:8501
docker compose run --rm chaine bash tout_lancer.sh  # ajouter --complet pour les analyses longues
```

### Données

Les données brutes ne sont pas redistribuées ici. Téléchargez-les et placez-les à la racine du dépôt :

| Jeu | Source | Emplacement attendu |
|---|---|---|
| OULAD (Open University Learning Analytics Dataset), licence CC BY 4.0 | https://analyse.kmi.open.ac.uk/open-dataset ; article : Kuzilek, Hlosta et Zdrahal (2017), *Scientific Data* 4, 170171, https://doi.org/10.1038/sdata.2017.171 | `OULAD/` (`courses.csv`, `studentInfo.csv`, `studentVle.csv`, `vle.csv`, `assessments.csv`, `studentAssessment.csv`, `studentRegistration.csv`) |
| Jo Wilder (Field Day Lab), version de la compétition Kaggle « Predict Student Performance from Game Play », soumise au règlement de la compétition | https://www.kaggle.com/competitions/predict-student-performance-from-game-play/data | `JOWILDER/train.csv` (ou `JOWILDER/train.csv/train.csv`) et `train_labels.csv` |

Le graphe `unified_profiles_v5.ttl` contient les échantillons utilisés dans le mémoire (environ 6 700 événements OULAD et 5 sessions Jo Wilder). Les traces brutes et le registre d'identités de l'expérience réelle sont publiés sous une forme pseudonymisée (`resultats_experience_reelle/traces_brutes_pseudonymisees.jsonl`, `registre_identites_pseudonymise.csv`) : nom d'utilisateur et adresse électronique remplacés par `etudiant01`, noms remplacés, adresse et clé du LRS masquées. Les versions d'origine restent hors du dépôt.

### Ordre d'exécution

| Étape | Scripts | Rôle |
|---|---|---|
| Exploration | 01, 08 | Exploration d'OULAD et de Jo Wilder |
| Envoi au LRS (une fois, à la main) | 02b, 07, 09 | Conversion en xAPI et envoi des traces, évaluations, inscriptions et sessions de jeu |
| Construction de l'ontologie et du graphe | 03, 05, 10, 11, 10b, 11b | Graphe de référence et relecture du LRS (V1), enrichissement de l'ontologie, application des 43 règles, modèle d'identité v5 et rattachement des événements. Leurs résultats, `learner_ontology_v5.owl` et `unified_profiles_v5.ttl`, sont fournis : les ontologies intermédiaires (v1, v4.1) et le graphe v4 dont ces scripts partent ne sont pas inclus, ces scripts sont donc donnés pour documentation. |
| Contrôles ponctuels (lecture seule) | 04, 06 | Espaces de noms de l'ontologie (04) ; doublons et traces manquantes dans le LRS, par comparaison avec `studentVle.csv` (06 ; sans accès au LRS : `06_check_duplicates.py --source`) |
| Source mobile simulée | 17, 18, 19 | Génération, conversion xAPI, graphe à trois sources et réconciliation |
| Personnalisation | 22 | Recommandation à partir du profil unifié |
| Alignement automatique | 21 | Contrôle des règles et propositions sans LLM |
| Fuseki | `charger_fuseki.py` | Chargement de l'ontologie et du graphe |
| Analyses longues (`--complet`) | 12, 13, 15, 16 | QR3 : profils prédictifs et ablations, transfert entre modules, réplication Jo Wilder |
| Accord inter-annotateurs | 14 | Kappa de Cohen (IC à 95 %) entre les règles et deux fiches remplies à l'aveugle (la seconde n'est pas publiée, à la demande de l'annotatrice) : encadrant 67/81, kappa 0,81 (0,73 sur les 43 règles) ; annotatrice extérieure, qui s'est appuyée sur un outil d'IA générative puis a examiné, corrigé au besoin et validé chacune de ses réponses, 74/81, kappa 0,90 ; kappa de Fleiss (3 jugements) 0,85 → `resultats_accord_annotateurs/` |
| Expérience réelle | 23 (voir `code/experience_reelle/GUIDE_INSTALLATION.md`) | Traces xAPI réelles de Moodle et Chamilo |
| Compléments | 24 à 30, `shacl/` | Délai des notes, profils à deux niveaux, gradient boosting (24) ; profil complet sans ontologie comparé à P3 (29) ; profil fait des seules évaluations, sans les clics (30) ; alignement sur OULAD et Jo Wilder complets (25) ; lignes de base (26) ; passage à l'échelle Fuseki/TDB2 (27, 28) ; validation SHACL |

`code/tout_lancer.sh` enchaîne les étapes de la source simulée à Fuseki (et les analyses longues avec `--complet`).

### Citer ce travail

Hayfa Salek (2026). *Unification sémantique des profils apprenants multi-plateformes via xAPI*. Mémoire de Mastère de recherche.

### Licence

Code sous licence MIT (voir `LICENSE`). Les jeux de données restent soumis à leurs licences respectives.

---

## English

### Topic

A learner leaves traces in several environments: a learning management system (LMS), a serious game, a mobile app. Each one describes those traces with its own vocabulary, which prevents building a single learner profile. This repository implements a pipeline that:

1. converts traces from two public datasets (OULAD, the Open University LMS; Jo Wilder, a serious game) into **xAPI** statements stored in a Learning Record Store;
2. aligns them with an OWL **ontology** (`learner_ontology_v5.owl`) through 43 typed (direct, partial, specific) and justified **alignment rules**: every event keeps its native vocabulary and receives a shared concept (navigation, content, resource, self-assessment, assessment, social, enrolment);
3. reconciles identities (person, account, session) in a unified RDF graph, queried with **SPARQL** (Apache Jena Fuseki) and checked with HermiT and **SHACL**;
4. evaluates what the unified profile adds: alignment coverage and consistency, dropout/failure prediction (RQ3), transfer across modules, replication on Jo Wilder, a simulated mobile source, personalisation, and a real experiment with Moodle and Chamilo.

### Repository layout

See the tree in the French section. The ontology, alignment rules, graph and `resultats_*` (results) sit at the root; all code is in `code/`.

### Installation

Requirements: Python 3.12 or 3.13; Java (for the HermiT reasoner through owlready2); optionally Docker and Apache Jena Fuseki.

```bash
git clone https://github.com/hayfasalek-sys/unification-semantique-profils-apprenants-xapi.git && cd unification-semantique-profils-apprenants-xapi
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp code/.env.example code/.env                          # then fill in code/.env
```

`code/.env` is only needed for steps that use an LRS, Fuseki or the real experiment. Scripts read data from the repository root (or from `MEMOIRE_BASE` / `MEMOIRE_DIR` when set). With Docker, run the commands shown in the French section from `code/`.

### Data

Raw data are not redistributed. Download them and place them at the repository root:

- **OULAD** (CC BY 4.0): https://analyse.kmi.open.ac.uk/open-dataset ; Kuzilek, Hlosta & Zdrahal (2017), *Scientific Data* 4, 170171, https://doi.org/10.1038/sdata.2017.171 → `OULAD/`
- **Jo Wilder** (Field Day Lab), Kaggle "Predict Student Performance from Game Play" release, subject to the competition rules: https://www.kaggle.com/competitions/predict-student-performance-from-game-play/data → `JOWILDER/train.csv` and `train_labels.csv`

The `unified_profiles_v5.ttl` graph contains the samples used in the thesis. Raw traces and the identity register of the real experiment are published in pseudonymised form (`resultats_experience_reelle/traces_brutes_pseudonymisees.jsonl`, `registre_identites_pseudonymise.csv`): user name and e-mail replaced by `etudiant01`, names replaced, LRS address and key masked. The original files stay out of the repository.

### Run order

| Step | Scripts | Purpose |
|---|---|---|
| Exploration | 01, 08 | Explore OULAD and Jo Wilder |
| LRS upload (once, manually) | 02b, 07, 09 | Convert to xAPI and send to the LRS |
| Ontology and graph construction | 03, 05, 10, 11, 10b, 11b | Reference graph and LRS read-back (V1), ontology enrichment, the 43 rules, v5 identity model and event linking. Their outputs, `learner_ontology_v5.owl` and `unified_profiles_v5.ttl`, are provided; the intermediate ontologies (v1, v4.1) and v4 graph these scripts start from are not included, so they are given for documentation. |
| One-off checks (read-only) | 04, 06 | Ontology namespaces (04); duplicate and missing statements in the LRS, compared with `studentVle.csv` (06; without LRS access: `06_check_duplicates.py --source`) |
| Simulated mobile source | 17, 18, 19 | Generation, xAPI conversion, three-source graph and reconciliation |
| Personalisation | 22 | Recommendations from the unified profile |
| Automatic alignment | 21 | Rule check and proposals without an LLM |
| Fuseki | `charger_fuseki.py` | Load ontology and graph |
| Long analyses (`--complet`) | 12, 13, 15, 16 | RQ3 predictive profiles and ablations, transfer, Jo Wilder replication |
| Inter-annotator agreement | 14 | Cohen's kappa (95% CI) between the rules and two blind annotations (the second sheet is not published, at the annotator's request): supervisor 67/81, kappa 0.81 (0.73 on the 43 rules); external annotator, who used a generative AI tool during her work, then examined, corrected where needed and validated each of her answers, 74/81, kappa 0.90; Fleiss' kappa (3 judgements) 0.85 → `resultats_accord_annotateurs/` |
| Real experiment | 23 (see `code/experience_reelle/GUIDE_INSTALLATION.md`) | Real xAPI traces from Moodle and Chamilo |
| Complements | 24–30, `shacl/` | Grade-release delay, two-level profiles, gradient boosting (24); full profile without ontology vs P3 (29); assessment-only profile, without clicks (30); alignment on full datasets (25); baselines (26); Fuseki/TDB2 scalability (27, 28); SHACL validation |

`code/tout_lancer.sh` runs the steps from the simulated source to Fuseki (plus the long analyses with `--complet`).

### Citation

Hayfa Salek (2026). *Semantic unification of multi-platform learner profiles via xAPI*. Research Master's thesis.

### Licence

Code released under the MIT licence (see `LICENSE`). Datasets remain under their own licences.
