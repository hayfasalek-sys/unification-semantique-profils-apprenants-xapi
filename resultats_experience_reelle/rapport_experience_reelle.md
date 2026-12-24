# Expérience réelle : traces de Moodle et de Chamilo

> N = 1 participante. Les traces sont réelles : émises par les plateformes elles-mêmes, reçues par le LRS. Les chiffres valident la chaîne sur des données authentiques ; ils ne permettent aucune généralisation sur les apprenants.

Période : 2026-10-08T10:31:32Z au 2026-10-24T12:37:54Z. Déclarations des deux plateformes : 275 ; écartées : aucune.

## Verdicts des critères fixés avant la collecte

| critère | seuil | valeur | verdict |
|---|---|---|---|
| C1 émission | ≥ 95 % de déclarations exploitables par plateforme | Chamilo-Reel 100,0 % ; Moodle-Reel 100,0 % | satisfait |
| C2 alignement | ≥ 80 % des déclarations de la participante alignées, aucune classée par défaut | 177 sur 205 (86,3 %) | satisfait |
| C3 identité | comptes du registre reliés, 0 compte à deux personnes, 0 événement sans personne, profil multi-plateforme, HermiT conforme | 2/2 reliés ; 0 ; 0 ; 1/1 multi-plateformes ; HermiT 3/3 | satisfait |
| C4 fidélité au journal | ≥ 90 % des séances notées retrouvées, aucun jour de traces sans séance | 23/24 ; 0 jour(s) sans séance | satisfait |
| C5 personnalisation | descriptif (pas de seuil) | voir section 6 | — |

## 1. Émission (C1)

| plateforme | declarations | exploitables | avec_type | part_exploitables | delai_median_min | delai_p90_min | delai_max_min |
|---|---|---|---|---|---|---|---|
| Chamilo-Reel | 102 | 102 | 102 | 100,0 % | 0,9 | 2,3 | 19,0 |
| Moodle-Reel | 173 | 173 | 168 | 100,0 % | 0,7 | 1,1 | 2,8 |

Délais en minutes entre l'action (timestamp) et l'enregistrement par le LRS (stored).

## 2. Alignement (C2)

Règles validées : 29 (dont 11 hors périmètre). Déclarations de la participante :

| plateforme | aligné | hors périmètre | sans règle | non exploitable |
|---|---|---|---|---|
| Chamilo-Reel | 69 | 0 | 25 | 0 |
| Moodle-Reel | 108 | 3 | 0 | 0 |

Couples sans règle (comptés et écartés, jamais classés par défaut) :

| plateforme | verbe | type | nb |
|---|---|---|---|
| Chamilo-Reel | complete | lesson | 25 |

Propositions automatiques (script 21) contre vos décisions : première proposition juste 5/18, décision parmi les trois 14/18.

## 3. Identité (C3)

Comptes vus : 4 ; reliés à une personne par le registre (CONSTRUCT) : 2 ; apprenants non identifiés (un par compte hors registre, par exemple l'administrateur) : 2 ; liens hasLearner déduits par la chaîne viaAccount o accountOf : 206 ; sessions Moodle : 45.

- Comptes du registre reliés à leur personne : 2/2
- Comptes reliés à deux personnes : 0
- Événements alignés de la participante sans lien vers sa personne : 0

Apprenants présents sur plusieurs plateformes :

| apprenant | plateformes | evenements |
|---|---|---|
| Student_ETU-2026-001 | 2 | 177 |

Cohérence (HermiT) :

| cas | attendu | obtenu | conforme |
|---|---|---|---|
| 1_graphe_experience_reelle | cohérent | cohérent | oui |
| 2_compte_de_deux_etudiants | incohérent | incohérent | oui |
| 3_session_traitee_comme_apprenant | incohérent | incohérent | oui |

## 4. Fidélité au journal de bord (C4)

| date | plateforme | dans_le_journal | declarations |
|---|---|---|---|
| 2026-10-08 | Chamilo-Reel | oui | 7 |
| 2026-10-08 | Moodle-Reel | oui | 9 |
| 2026-10-12 | Chamilo-Reel | oui | 20 |
| 2026-10-12 | Moodle-Reel | oui | 24 |
| 2026-10-13 | Chamilo-Reel | oui | 1 |
| 2026-10-13 | Moodle-Reel | oui | 3 |
| 2026-10-14 | Moodle-Reel | oui | 3 |
| 2026-10-15 | Chamilo-Reel | oui | 7 |
| 2026-10-15 | Moodle-Reel | oui | 12 |
| 2026-10-16 | Chamilo-Reel | oui | 1 |
| 2026-10-16 | Moodle-Reel | oui | 4 |
| 2026-10-17 | Moodle-Reel | oui | 4 |
| 2026-10-18 | Chamilo-Reel | oui | 11 |
| 2026-10-18 | Moodle-Reel | oui | 11 |
| 2026-10-19 | Chamilo-Reel | oui | 0 |
| 2026-10-19 | Moodle-Reel | oui | 3 |
| 2026-10-20 | Moodle-Reel | oui | 4 |
| 2026-10-21 | Chamilo-Reel | oui | 14 |
| 2026-10-21 | Moodle-Reel | oui | 15 |
| 2026-10-22 | Chamilo-Reel | oui | 14 |
| 2026-10-22 | Moodle-Reel | oui | 4 |
| 2026-10-23 | Moodle-Reel | oui | 3 |
| 2026-10-24 | Chamilo-Reel | oui | 19 |
| 2026-10-24 | Moodle-Reel | oui | 12 |

## 5. Profils séparés et profil unifié

Part des événements par concept commun, plateforme par plateforme puis toutes plateformes réunies :

| profil | total | ContentInteraction | Navigation | Assessment | ResourceConsultation | SelfAssessmentInteraction | SocialInteraction | Enrollment | Interface |
|---|---|---|---|---|---|---|---|---|---|
| Student_ETU-2026-001 · Chamilo-Reel | 69 | 43,5 % | · | 56,5 % | · | · | · | · | · |
| Student_ETU-2026-001 · Moodle-Reel | 108 | 6,5 % | 28,7 % | 27,8 % | 9,3 % | 12,0 % | 10,2 % | 2,8 % | 2,8 % |
| Student_ETU-2026-001 · profil unifié | 177 | 20,9 % | 17,5 % | 39,0 % | 5,6 % | 7,3 % | 6,2 % | 1,7 % | 1,7 % |

Figure : `fig_profils_reels.pdf`.

Part du profil que chaque plateforme voit seule :

| apprenant | Chamilo-Reel | Moodle-Reel |
|---|---|---|
| Student_ETU-2026-001 | 39,0 % | 61,0 % |

Concepts visibles sur une seule plateforme (invisibles pour l'autre) :

| personne | concept | plateforme |
|---|---|---|
| Student_ETU-2026-001 | EnrollmentEvent | Moodle-Reel |
| Student_ETU-2026-001 | InterfaceEvent | Moodle-Reel |
| Student_ETU-2026-001 | NavigationEvent | Moodle-Reel |
| Student_ETU-2026-001 | ResourceConsultationEvent | Moodle-Reel |
| Student_ETU-2026-001 | SelfAssessmentInteractionEvent | Moodle-Reel |
| Student_ETU-2026-001 | SocialInteractionEvent | Moodle-Reel |

## 6. Personnalisation (C5, descriptif)

Groupe de référence : 233 apprenants ayant réussi (Pass ou Distinction), graphe à trois sources. La même méthode que le script 22 (`personnalisation.py`) est appliquée au profil de chaque plateforme, puis au profil unifié, avec la même référence.

> Illustratif : la référence vient d'OULAD, dont les traces sont agrégées par jour ; les traces réelles sont des actions isolées. La comparaison profil séparé / profil unifié reste valable, car les deux utilisent la même référence.

| personne | profil_separe | recos_profil_separe | recos_profil_unifie | evitees | nouvelles | alerte_score_separe | alerte_score_unifie |
|---|---|---|---|---|---|---|---|
| Student_ETU-2026-001 | Chamilo-Reel | consulter les ressources de référence, s'auto-évaluer régulièrement, échanger avec les autres apprenants | consulter les ressources de référence | s'auto-évaluer régulièrement, échanger avec les autres apprenants | aucune | non | non |
| Student_ETU-2026-001 | Moodle-Reel | travailler les contenus du cours | consulter les ressources de référence | travailler les contenus du cours | consulter les ressources de référence | non | non |

## 7. Traçabilité d'un événement (scénario S3)

Déclaration `563b1413-cc0a-4f57-a2f4-0126434c773e` (Moodle-Reel, 2026-10-24T12:37:25Z) : verbe `completed`, type `attempt` -> règle Moodle-Reel/completed/attempt -> concept `AssessmentEvent` ; compte `Account_MoodleReel_etudiant01` -> personne `Student_ETU-2026-001`.

## Limites

- Une seule participante, qui est aussi l'autrice de l'hypothèse : comportement non représentatif.
- Le contenu des cours et la répartition entre plateformes ont été fixés par le protocole.
- La personnalisation produite n'a pas été suivie d'une mesure d'effet sur l'apprentissage.
- Le registre des identités est tenu à la main, comme le ferait le service informatique d'un établissement ; la réconciliation n'est pas automatique.
