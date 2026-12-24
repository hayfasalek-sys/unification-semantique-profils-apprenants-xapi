# Contrôle automatique des 43 règles d'alignement

Les règles expertes servent de référence ; chaque méthode prédit le concept à l'aveugle. Un accord élevé ne prouve pas que les règles sont justes, et un désaccord ne prouve pas qu'elles sont fausses : il signale les valeurs à réexaminer.

Règles : 43 (20 directes, 10 partielles, 13 spécifiques). Intervalles de confiance du kappa : bootstrap, 2000 tirages. Méthode des voisins : 3 plus proches règles, encodage « sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 ».

| Méthode | Accord | Kappa [IC 95 %] | Lecture | Rappel top 3 | Direct | Partiel | Spécifique | OULAD | Jo Wilder |
|---|---|---|---|---|---|---|---|---|---|
| lexical_noms | 0,16 | 0,05 [-0,05 ; 0,18] | faible | 0,49 | 0,20 | 0,20 | 0,08 | 0,17 | 0,15 |
| lexical_desc | 0,30 | 0,22 [0,07 ; 0,36] | passable | 0,60 | 0,45 | 0,20 | 0,15 | 0,30 | 0,30 |
| embed_noms | 0,23 | 0,18 [0,06 ; 0,30] | faible | 0,51 | 0,10 | 0,10 | 0,54 | 0,26 | 0,20 |
| embed_desc | 0,21 | 0,14 [0,03 ; 0,27] | faible | 0,60 | 0,05 | 0,30 | 0,38 | 0,22 | 0,20 |
| voisins_loo | 0,67 | 0,62 [0,43 ; 0,77] | substantiel | 0,91 | 0,55 | 0,90 | 0,69 | 0,57 | 0,80 |

## Hypothèse fixée avant l'exécution

Si le typage des règles repère bien les cas ambigus, l'accord des méthodes automatiques doit être plus élevé sur les règles directes que sur les règles partielles.

- lexical_noms : direct 0,20 contre partiel 0,20 (non conforme)
- lexical_desc : direct 0,45 contre partiel 0,20 (conforme)
- embed_noms : direct 0,10 contre partiel 0,10 (non conforme)
- embed_desc : direct 0,05 contre partiel 0,30 (non conforme)
- voisins_loo : direct 0,55 contre partiel 0,90 (non conforme)

## Valeurs à réexaminer

Valeurs pour lesquelles au moins la moitié des méthodes proposent un autre concept que l'experte (détail dans `desaccords.csv`).

| Valeur | Type | Concept expert | Méthodes en désaccord |
|---|---|---|---|
| page | direct | ContentInteractionEvent | 5 / 5 |
| url | direct | ResourceConsultationEvent | 5 / 5 |
| glossary | direct | ResourceConsultationEvent | 5 / 5 |
| repeatactivity | partiel | ContentInteractionEvent | 4 / 5 |
| sharedsubpage | direct | NavigationEvent | 4 / 5 |
| oucontent | direct | ContentInteractionEvent | 4 / 5 |
| folder | direct | NavigationEvent | 4 / 5 |
| forumng | specifique | SocialInteractionEvent | 4 / 5 |
| externalquiz | partiel | SelfAssessmentInteractionEvent | 4 / 5 |
| quiz | partiel | SelfAssessmentInteractionEvent | 4 / 5 |
| subpage | direct | NavigationEvent | 4 / 5 |
| object_hover / basic | specifique | PassiveExplorationEvent | 4 / 5 |
| object_hover / undefined | specifique | PassiveExplorationEvent | 4 / 5 |
| map_click / close | specifique | InterfaceEvent | 4 / 5 |
| notebook_click / basic | direct | ResourceConsultationEvent | 4 / 5 |
| oucollaborate | specifique | SocialInteractionEvent | 4 / 5 |
| ouwiki | specifique | SocialInteractionEvent | 4 / 5 |
| map_click / basic | direct | NavigationEvent | 4 / 5 |
| ouelluminate | specifique | SocialInteractionEvent | 4 / 5 |
| map_click / undefined | partiel | NavigationEvent | 4 / 5 |
| notebook_click / next | direct | ResourceConsultationEvent | 4 / 5 |
| notebook_click / prev | direct | ResourceConsultationEvent | 4 / 5 |
| notification_click / basic | partiel | ContentInteractionEvent | 4 / 5 |
| notebook_click / open | direct | ResourceConsultationEvent | 4 / 5 |
| object_click / basic | direct | ContentInteractionEvent | 3 / 5 |
| dualpane | partiel | ContentInteractionEvent | 3 / 5 |
| homepage | direct | NavigationEvent | 3 / 5 |
| notebook_click / close | specifique | InterfaceEvent | 3 / 5 |
| checkpoint / basic | specifique | ProgressionEvent | 3 / 5 |
| observation_click / basic | direct | ContentInteractionEvent | 3 / 5 |
| cutscene_click / basic | direct | ContentInteractionEvent | 3 / 5 |
| completed | direct | AssessmentEvent | 3 / 5 |
| questionnaire | partiel | SelfAssessmentInteractionEvent | 3 / 5 |
| dataplus | partiel | ResourceConsultationEvent | 3 / 5 |
| navigate_click / undefined | direct | NavigationEvent | 3 / 5 |
| map_hover / basic | specifique | PassiveExplorationEvent | 3 / 5 |

Les fiches `fiches/fiche_auto_*.xlsx` se lisent avec le script 14 :
`python 14_accord_annotateurs.py alignment_rules.csv fiche_A.xlsx fiches/fiche_auto_embed_desc.xlsx`
