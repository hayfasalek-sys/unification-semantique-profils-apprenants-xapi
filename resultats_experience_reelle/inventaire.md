# Inventaire des traces réelles

Déclarations des deux plateformes : **134** ; écartées : aucune.

## Par plateforme

| plateforme | declarations | comptes | premiere | derniere |
|---|---|---|---|---|
| Chamilo-Reel | 36 | 2 | 2026-10-08T21:51:21Z | 2026-10-13T21:43:52Z |
| Moodle-Reel | 98 | 2 | 2026-10-08T10:31:32Z | 2026-10-13T21:42:36Z |

## Comptes vus (pour remplir registre_identites.csv)

| plateforme | compte | declarations |
|---|---|---|
| Chamilo-Reel | mbox a***@example.org | 8 |
| Chamilo-Reel | mbox a***@gmail.com | 28 |
| Moodle-Reel | account http://localhost:8080 / admin | 62 |
| Moodle-Reel | account http://localhost:8080 / etudiant01 | 36 |

## Vocabulaire : verbe x type d'activité

| plateforme | verbe | type | nb | comptes | exemples | regle |
|---|---|---|---|---|---|---|
| Chamilo-Reel | viewed | resource | 24 | 2 | Etape 1. Series / auto_evaluation_1 / ÉTAPE 2 - DataFrame | ContentInteractionEvent |
| Chamilo-Reel | answered | question | 10 | 2 | Que renvoie df.shape ? / Quel paramètre de read_csv indique le séparateur des colonnes ? / Quelle fonction charge un fichier CSV dans un DataFrame ? | AssessmentEvent |
| Chamilo-Reel | complete | assessment | 2 | 2 | Auto-évaluation 1 | AssessmentEvent |
| Moodle-Reel | create | cmi.interaction | 20 | 1 | T1Q1 / T1Q2 / T1Q3 | HORS_PERIMETRE |
| Moodle-Reel | viewed | course | 14 | 2 | Introduction à la science des données / Introduction à la science des données. / Universite-experience | NavigationEvent |
| Moodle-Reel | viewed | assessment | 8 | 2 | Test 1 / Test 2 / Test 3 | SelfAssessmentInteractionEvent |
| Moodle-Reel | login | lms | 6 | 2 | Universite-experience | NavigationEvent |
| Moodle-Reel | answered | cmi.interaction | 5 | 1 | T1Q1 / T1Q2 / T1Q3 | AssessmentEvent |
| Moodle-Reel | create | section | 5 | 1 | Introduction à la science des données. Section 0 / Introduction à la science des données. Section 1 / Introduction à la science des données. Section 2 | HORS_PERIMETRE |
| Moodle-Reel | toured | sans_type | 5 | 2 |  | InterfaceEvent |
| Moodle-Reel | viewed | page | 5 | 2 | Nettoyer un jeu de données / Qu'est-ce que la science des données ? | ContentInteractionEvent |
| Moodle-Reel | create | assessment | 4 | 1 | Test 1 / Test 2 / Test 3 | HORS_PERIMETRE |
| Moodle-Reel | create | page | 4 | 1 | Choisir un graphique / Nettoyer un jeu de données / Qu'est-ce que la science des données ? | HORS_PERIMETRE |
| Moodle-Reel | enrolled | course | 3 | 2 | Introduction à la science des données. | EnrollmentEvent |
| Moodle-Reel | viewed | forum | 3 | 2 | Questions sur le cours | SocialInteractionEvent |
| Moodle-Reel | create | link | 2 | 1 | Article de référence / Galerie de graphiques | HORS_PERIMETRE |
| Moodle-Reel | create | resource | 2 | 1 | Fiche nettoyage / fiche régression | HORS_PERIMETRE |
| Moodle-Reel | completed | attempt | 1 | 1 | Test 1 Attempt 1 | AssessmentEvent |
| Moodle-Reel | create | course | 1 | 1 | Introduction à la science des données. | HORS_PERIMETRE |
| Moodle-Reel | create | discussion | 1 | 1 | clarification chapitre 1 | SocialInteractionEvent |
| Moodle-Reel | create | forum | 1 | 1 | Questions sur le cours | HORS_PERIMETRE |
| Moodle-Reel | edited | course | 1 | 1 | Introduction à la science des données | HORS_PERIMETRE |
| Moodle-Reel | imported | file | 1 | 1 | Questions in gift format | HORS_PERIMETRE |
| Moodle-Reel | leave | course | 1 | 1 | Introduction à la science des données. | EnrollmentEvent |
| Moodle-Reel | receive | review | 1 | 1 | Review | ResourceConsultationEvent |
| Moodle-Reel | start | attempt | 1 | 1 | Test 1 Attempt 1 | SelfAssessmentInteractionEvent |
| Moodle-Reel | subscribed | discussion | 1 | 1 | clarification chapitre 1 | HORS_PERIMETRE |
| Moodle-Reel | viewed | link | 1 | 1 | Article de référence | ResourceConsultationEvent |
| Moodle-Reel | viewed | resource | 1 | 1 | Fiche nettoyage | ResourceConsultationEvent |

**0** couples sans règle, écrits dans `valeurs_a_aligner.csv`. Étape suivante :

```
python 21_alignement_automatique.py --proposer "C:\chemin\vers\le\depot\resultats_experience_reelle\valeurs_a_aligner.csv"
```

Puis remplissez `decision`, `type_alignement` et `justification` dans `resultats_alignement_auto/propositions_valeurs_a_aligner.csv`, sans regarder vos profils, et lancez `python 23_experience_reelle.py --valider-regles`.
