
import pandas as pd
from owlready2 import get_ontology

# ------------------------------------------------------------------
# 1. Chemins
# ------------------------------------------------------------------
from commun import BASE

ONTOLOGY_PATH = BASE / "learner_ontology.owl"
DATA_PATH     = BASE / "OULAD"
OUTPUT        = BASE / "learner_ontology_populated.owl"

# Nombre d'interactions à charger (augmentez après un premier test réussi)
N_ROWS = 5000

# ------------------------------------------------------------------
# 2. Chargement de l'ontologie
# ------------------------------------------------------------------
# CORRECTION DÉFINITIVE POUR WINDOWS :
# On crée un conteneur vide avec un IRI temporaire, puis on charge via open()
onto = get_ontology("http://semanticweb.org")
with open(ONTOLOGY_PATH, "rb") as f:
    onto.load(fileobj=f)

print(f"Ontologie chargée : {onto.base_iri}")
print(f"Classes           : {list(onto.classes())}")
print(f"Object properties : {list(onto.object_properties())}")
print(f"Data properties   : {list(onto.data_properties())}")

# ------------------------------------------------------------------
# 3. Chargement des données OULAD
# ------------------------------------------------------------------
student_info = pd.read_csv(DATA_PATH / "studentInfo.csv")
student_vle  = pd.read_csv(DATA_PATH / "studentVle.csv", nrows=N_ROWS)

# Dictionnaire id_student -> résultat final (évite une recherche par ligne)
results = (
    student_info.drop_duplicates("id_student")
    .set_index("id_student")["final_result"]
    .to_dict()
)

print(f"\nDonnées chargées : {len(student_vle)} interactions")

# ------------------------------------------------------------------
# 4. Peuplement de l'ontologie
# ------------------------------------------------------------------
with onto:
    # Accès direct aux classes
    Learner       = onto.Learner
    Activity      = onto.Activity
    Platform      = onto.Platform
    LearningEvent = onto.LearningEvent

    # Une seule plateforme pour OULAD
    platform_oulad = Platform("Platform_OULAD")
    platform_oulad.platformName = ["Moodle-OULAD"]

    # Caches pour ne créer chaque apprenant / activité qu'une seule fois
    learners   = {}
    activities = {}
    created    = 0

    for idx, row in student_vle.iterrows():
        student_id = int(row["id_student"])
        site_id    = int(row["id_site"])
        module     = str(row["code_module"])
        date       = int(row["date"])

        # Learner
        if student_id not in learners:
            learner = Learner(f"Learner_{student_id}")
            learner.studentId   = [str(student_id)]
            learner.finalResult = [str(results.get(student_id, "Unknown"))]
            learners[student_id] = learner
        learner = learners[student_id]

        # Activity
        act_key = (site_id, module)
        if act_key not in activities:
            activity = Activity(f"Activity_{site_id}_{module}")
            activity.moduleCode = [module]
            activity.isPartOf   = [platform_oulad]
            activities[act_key] = activity
        activity = activities[act_key]

        # LearningEvent (Optimisé avec l'index de ligne 'idx' pour éviter les écrasements d'URI)
        event = LearningEvent(f"Event_{student_id}_{site_id}_{date}_{idx}")
        event.sumClicks   = [int(row["sum_click"])]
        event.eventDate   = [date]
        event.hasLearner  = [learner]
        event.hasActivity = [activity]
        event.hasPlatform = [platform_oulad]

        created += 1

print(f"\nApprenants créés  : {len(learners)}")
print(f"Activités créées  : {len(activities)}")
print(f"Événements créés  : {created}")

# ------------------------------------------------------------------
# 5. Sauvegarde
# ------------------------------------------------------------------
onto.save(file=str(OUTPUT), format="rdfxml")
print(f"\n✓ Ontologie sauvegardée : {OUTPUT}")
