# Source mobile simulée : graphe, identités et contrôles (modèle v5)

> Données synthétiques. Ce rapport vérifie le fonctionnement de la chaîne ; ses effectifs ne décrivent aucun usage réel.

## V-a. Fidélité de la chaîne

17 544 événements natifs, 17 544 déclarations xAPI, 17 213 événements dans le graphe et 331 déclarations écartées faute de règle. Résultat : **conforme**.

| action_native | verbe | type_activite | concept | type_alignement | journal | graphe | ecartes_non_alignes | conforme |
|---|---|---|---|---|---|---|---|---|
| app_opened | launched | application | NavigationEvent | partiel | 4 171 | 4 171 | 0 | oui |
| lesson_viewed | viewed | lesson | ContentInteractionEvent | direct | 3 945 | 3 945 | 0 | oui |
| flashcard_flipped | flipped | flashcard | SelfAssessmentInteractionEvent | partiel | 3 803 | 3 803 | 0 | oui |
| quiz_completed | completed | assessment | AssessmentEvent | direct | 1 305 | 1 305 | 0 | oui |
| glossary_searched | searched | glossary | ResourceConsultationEvent | direct | 1 037 | 1 037 | 0 | oui |
| pdf_downloaded | downloaded | file | ResourceConsultationEvent | partiel | 943 | 943 | 0 | oui |
| study_group_message | posted | discussion | SocialInteractionEvent | direct | 919 | 919 | 0 | oui |
| notification_opened | opened | notification | InterfaceEvent | partiel | 1 004 | 1 004 | 0 | oui |
| streak_reached | reached | streak | ProgressionEvent | partiel | 86 | 86 | 0 | oui |
| reminder_set | scheduled | reminder | (aucune règle) |  | 331 | 0 | 331 | oui |

## V-b. Réconciliation des identités

Les liens `accountOf` sont déduits par la requête CONSTRUCT `requetes/reconciliation.rq` à partir de l'identifiant institutionnel du registre ; les liens `hasLearner` des événements mobiles, par la chaîne `viaAccount o accountOf` (`requetes/chaine_hasLearner.rq`).

| indicateur | valeur | commentaire |
|---|---|---|
| Étudiants de la population (registre) | 303 |  |
| Comptes mobiles présents dans les déclarations | 236 |  |
| Comptes reliés à un étudiant (CONSTRUCT) | 226 | 95,8 % des comptes |
| Comptes reliés à un apprenant non identifié | 10 | absents du registre |
| Comptes reliés à plusieurs personnes | 0 | doit être 0 |
| Étudiants ayant un compte mobile relié | 226 | 74,6 % de la population |
| Événements mobiles attribués à un étudiant | 16 563 | 96,2 % des événements alignés |
| Liens hasLearner déduits par la chaîne | 17 213 | = 17 213 événements alignés |
| Étudiants du graphe unifié reconnus | 303 |  |
| Étudiants du registre absents du graphe unifié | 0 |  |

## V-c. Répartition par concept commun et par plateforme

Requête de la figure 6.1, appliquée sans modification au graphe à trois sources.

| concept | JoWilder-Game | MobileSimulee | Moodle-OULAD |
|---|---|---|---|
| NavigationEvent | 2 154 | 4 171 | 1 399 |
| ContentInteractionEvent | 2 071 | 3 945 | 1 920 |
| ResourceConsultationEvent | 64 | 1 980 | 868 |
| AssessmentEvent | 90 | 1 305 | 1 324 |
| SelfAssessmentInteractionEvent | 0 | 3 803 | 0 |
| SocialInteractionEvent | 0 | 919 | 813 |
| EnrollmentEvent | 0 | 0 | 347 |
| PassiveExplorationEvent | 553 | 0 | 0 |
| InterfaceEvent | 144 | 1 004 | 0 |
| ProgressionEvent | 14 | 86 | 0 |

Concepts présents dans au moins deux plateformes : NavigationEvent, ContentInteractionEvent, ResourceConsultationEvent, AssessmentEvent, SocialInteractionEvent, InterfaceEvent, ProgressionEvent.

## V-d. Le même apprenant sur plusieurs plateformes

Apprenants dont les traces proviennent d'au moins deux plateformes : **0** sans la réconciliation, **226** avec. Requête : `requetes/apprenants_multi_plateformes.rq`.

| plateformes | apprenants |
|---|---|
| Moodle-OULAD + MobileSimulee | 226 |

Profil unifié de `Student_1942396` : 479 événements sur 2 plateformes avec la réconciliation, 16 sans. La requête (`requetes/profil_unifie.rq`) part de la personne et ne mentionne aucun identifiant de plateforme : les comptes sont résolus en amont par la réconciliation.

| plateforme | concept | nb |
|---|---|---|
| MobileSimulee | AssessmentEvent | 43 |
| MobileSimulee | ContentInteractionEvent | 111 |
| MobileSimulee | InterfaceEvent | 20 |
| MobileSimulee | NavigationEvent | 72 |
| MobileSimulee | ProgressionEvent | 4 |
| MobileSimulee | ResourceConsultationEvent | 57 |
| MobileSimulee | SelfAssessmentInteractionEvent | 129 |
| MobileSimulee | SocialInteractionEvent | 27 |
| Moodle-OULAD | AssessmentEvent | 5 |
| Moodle-OULAD | ContentInteractionEvent | 5 |
| Moodle-OULAD | EnrollmentEvent | 1 |
| Moodle-OULAD | NavigationEvent | 4 |
| Moodle-OULAD | ResourceConsultationEvent | 1 |

## V-e. Cohérence temporelle

Horodatages absolus convertis en jours de module avec le calendrier retenu (présentations B : 1er février ; J : 1er octobre).

| controle | nombre |
|---|---|
| Événements contrôlés (comptes réconciliés) | 16 563 |
| Sans inscription OULAD correspondante | 0 |
| Avant le début du module (jour < 0) | 0 |
| Après la fin du module | 0 |
| Le jour de la désinscription ou après | 0 |

## V-f. Cohérence logique (HermiT)

Ontologie v5 et extension mobile. Le cas 1 porte sur le graphe à trois sources (complet) et doit être cohérent. Les cas 2 à 5 ajoutent une erreur volontaire à un échantillon d'au plus 300 événements ; le raisonneur doit la détecter. Le cas 5 reproduit l'erreur du modèle v4 : un événement rattaché à une session comme à un apprenant.

| cas | evenements | triplets | attendu | obtenu | conforme | fichier |
|---|---|---|---|---|---|---|
| 1_graphe_trois_sources | 28 974 | 318 130 | cohérent | cohérent | oui |  |
| 2_sameAs_compte_personne | 300 | 5 268 | incohérent | incohérent | oui |  |
| 3_compte_de_deux_etudiants | 300 | 5 270 | incohérent | incohérent | oui |  |
| 4_evenement_de_deux_concepts | 300 | 5 268 | incohérent | incohérent | oui |  |
| 5_session_traitee_comme_apprenant | 300 | 5 269 | incohérent | incohérent | oui |  |

## Traçabilité (scénario S3)

D'un événement mobile à son compte d'origine, à la personne et à la règle appliquée.

| e | compte | personne | verbe | nom | concept | type | justification |
|---|---|---|---|---|---|---|---|
| Event_MobileSimulee_57359ded565e5e3899d6d7acd0f85211 | MobileAccount_m-191b2db885 | Student_2376496 | flipped | flashcard | SelfAssessmentInteractionEvent | partiel | Carte mémoire retournée : l'apprenant se teste, mais aucun résultat n'est enregistré |
| Event_MobileSimulee_492c107ccedf5036b75192aa308c7233 | MobileAccount_m-800813d1be | Student_404804 | flipped | flashcard | SelfAssessmentInteractionEvent | partiel | Carte mémoire retournée : l'apprenant se teste, mais aucun résultat n'est enregistré |
| Event_MobileSimulee_bff23fb6e79c534495435d791bd2ab75 | MobileAccount_m-02f87f0934 | Student_295741 | flipped | flashcard | SelfAssessmentInteractionEvent | partiel | Carte mémoire retournée : l'apprenant se teste, mais aucun résultat n'est enregistré |
| Event_MobileSimulee_854eb8a637d7543e8a46fcd781057264 | MobileAccount_m-016cdaa6c2 | Student_1942396 | flipped | flashcard | SelfAssessmentInteractionEvent | partiel | Carte mémoire retournée : l'apprenant se teste, mais aucun résultat n'est enregistré |
| Event_MobileSimulee_686f358c677f562a86cf0afbcf87013c | MobileAccount_m-7ddb6de9e2 | Student_2586560 | flipped | flashcard | SelfAssessmentInteractionEvent | partiel | Carte mémoire retournée : l'apprenant se teste, mais aucun résultat n'est enregistré |
