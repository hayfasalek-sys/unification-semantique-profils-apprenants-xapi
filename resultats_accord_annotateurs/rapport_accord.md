# Accord inter-annotateurs sur les règles d'alignement

- fiche_encadrant : 81 lignes lues ; 0 valeur(s) de référence sans réponse ; 0 ligne(s) sans règle correspondante.
- fiche_annotatrice_externe : 81 lignes lues ; 0 valeur(s) de référence sans réponse ; 0 ligne(s) sans règle correspondante.

## Autrice / fiche_encadrant

| Sous-ensemble | n | Accord | Kappa de Cohen [IC 95 %] | Interprétation |
|---|---|---|---|---|
| Règles OULAD / Jo Wilder | 43 | 33 (76,7 %) | 0,73 [0,58 ; 0,87] | substantiel |
| Règles de la source mobile simulée | 9 | 7 (77,8 %) | 0,74 [0,39 ; 1,00] | substantiel |
| Décisions Moodle / Chamilo | 29 | 27 (93,1 %) | 0,91 [0,79 ; 1,00] | presque parfait |
| dont rattachées à un concept | 18 | 16 (88,9 %) | 0,87 [0,67 ; 1,00] | presque parfait |
| Ensemble | 81 | 67 (82,7 %) | 0,81 [0,70 ; 0,89] | substantiel |
| Ensemble, hors périmètre exclu | 70 | 56 (80,0 %) | 0,77 [0,65 ; 0,87] | substantiel |

Accord selon le type d'alignement de la règle :

| Type | n | Accords |
|---|---|---|
| direct | 31 | 25 |
| partiel | 24 | 16 |
| spécifique | 15 | 15 |
| hors périmètre | 11 | 11 |

Accord selon la certitude déclarée par l'annotateur :

| Certitude | n | Accords |
|---|---|---|
| 1 | 3 | 0 |
| 2 | 24 | 18 |
| 3 | 54 | 49 |

| Concept | Précision | Rappel | Effectif de référence |
|---|---|---|---|
| NavigationEvent | 0,71 | 0,50 | 10 |
| ContentInteractionEvent | 0,64 | 0,69 | 13 |
| ResourceConsultationEvent | 0,90 | 0,69 | 13 |
| AssessmentEvent | 1,00 | 1,00 | 7 |
| SelfAssessmentInteractionEvent | 1,00 | 0,83 | 6 |
| SocialInteractionEvent | 1,00 | 1,00 | 7 |
| EnrollmentEvent | 1,00 | 1,00 | 4 |
| PassiveExplorationEvent | 1,00 | 1,00 | 3 |
| InterfaceEvent | 0,62 | 1,00 | 5 |
| ProgressionEvent | 1,00 | 1,00 | 2 |
| HORS_PERIMETRE | 0,79 | 1,00 | 11 |

## Autrice / fiche_annotatrice_externe

| Sous-ensemble | n | Accord | Kappa de Cohen [IC 95 %] | Interprétation |
|---|---|---|---|---|
| Règles OULAD / Jo Wilder | 43 | 40 (93,0 %) | 0,92 [0,81 ; 1,00] | presque parfait |
| Règles de la source mobile simulée | 9 | 8 (88,9 %) | 0,87 [0,61 ; 1,00] | presque parfait |
| Décisions Moodle / Chamilo | 29 | 26 (89,7 %) | 0,87 [0,71 ; 1,00] | presque parfait |
| dont rattachées à un concept | 18 | 15 (83,3 %) | 0,81 [0,59 ; 1,00] | substantiel |
| Ensemble | 81 | 74 (91,4 %) | 0,90 [0,82 ; 0,97] | presque parfait |
| Ensemble, hors périmètre exclu | 70 | 63 (90,0 %) | 0,89 [0,80 ; 0,97] | presque parfait |

Accord selon le type d'alignement de la règle :

| Type | n | Accords |
|---|---|---|
| direct | 31 | 29 |
| partiel | 24 | 19 |
| spécifique | 15 | 15 |
| hors périmètre | 11 | 11 |

Accord selon la certitude déclarée par l'annotateur :

| Certitude | n | Accords |
|---|---|---|
| 1 | 6 | 3 |
| 2 | 28 | 24 |
| 3 | 47 | 47 |

| Concept | Précision | Rappel | Effectif de référence |
|---|---|---|---|
| NavigationEvent | 0,80 | 0,80 | 10 |
| ContentInteractionEvent | 1,00 | 0,92 | 13 |
| ResourceConsultationEvent | 1,00 | 0,77 | 13 |
| AssessmentEvent | 1,00 | 1,00 | 7 |
| SelfAssessmentInteractionEvent | 0,86 | 1,00 | 6 |
| SocialInteractionEvent | 1,00 | 1,00 | 7 |
| EnrollmentEvent | 1,00 | 1,00 | 4 |
| PassiveExplorationEvent | 1,00 | 1,00 | 3 |
| InterfaceEvent | 0,80 | 0,80 | 5 |
| ProgressionEvent | 1,00 | 1,00 | 2 |
| HORS_PERIMETRE | 0,79 | 1,00 | 11 |

## fiche_encadrant / fiche_annotatrice_externe

- Accord : 85,2 % ; kappa de Cohen : 0,83 (presque parfait)

- Kappa de Fleiss sur les 3 jugements : 0,85 (presque parfait)

15 valeur(s) sur 81 donnent lieu à au moins un désaccord (détail dans desaccords.csv).

Kappa interprété selon l'échelle de Landis et Koch (1977). IC à 95 % : 2 000 rééchantillonnages des valeurs, graine 42.

## Note sur les fiches

- `fiche_encadrant` : fiche remplie à l'aveugle par l'encadrant du mémoire (publiée dans ce dossier).
- `fiche_annotatrice_externe` : fiche remplie à l'aveugle par une enseignante-chercheuse extérieure au projet ; elle s'est appuyée sur un outil d'intelligence artificielle générative au cours de son travail, puis a examiné, corrigé au besoin et validé chacune de ses réponses, dont elle assume le contenu. À sa demande, cette fiche n'est pas publiée ; seuls les résultats ci-dessus et les valeurs en désaccord (desaccords.csv, comme dans l'annexe A du mémoire) le sont. Elle a signalé onze valeurs comme ambiguës (multi-étiquettes possibles).
- Commande (avec la seconde fiche, non publiée) : `python code/14_accord_annotateurs.py resultats_accord_annotateurs/fiche_encadrant.xlsx fiche_annotatrice_externe.xlsx`
