"""
10_extend_ontology.py
Enrichit learner_ontology.owl avec :
  - les 10 concepts communs (sous-classes de LearningEvent), mutuellement disjoints ;
  - Student et GameSession (sous-classes disjointes de Learner) ;
  - les propriétés de traçabilité de la source (sourceVerb, sourceName, ...) ;
  - les 43 règles d'alignement de alignment_rules.csv, chargées comme individus.
L'ontologie d'origine n'est pas modifiée : le résultat est écrit dans learner_ontology_v2.owl.
"""
import csv
import types

from owlready2 import (AllDisjoint, DataProperty, FunctionalProperty,
                       Thing, get_ontology)

from commun import BASE
SOURCE    = BASE / "learner_ontology.owl"
RULES_CSV = BASE / "alignment_rules.csv"
OUTPUT    = BASE / "learner_ontology_v2.owl"

# ------------------------------------------------------------------
# 1. Chargement (méthode qui fonctionne sous Windows)
# ------------------------------------------------------------------
onto = get_ontology("http://semanticweb.org")
with open(SOURCE, "rb") as f:
    onto.load(fileobj=f)
print(f"Ontologie chargée : {onto.base_iri}")

for name in ["Learner", "LearningEvent", "Platform"]:
    if onto[name] is None:
        raise SystemExit(f"Classe '{name}' introuvable dans {SOURCE.name}.")

# ------------------------------------------------------------------
# 2. Lecture des règles d'alignement
# ------------------------------------------------------------------
with open(RULES_CSV, encoding="utf-8") as f:
    rules = list(csv.DictReader(f, delimiter=";"))
concepts = sorted({r["concept_commun"] for r in rules})
print(f"Règles lues : {len(rules)} | Concepts communs : {len(concepts)}")

with onto:
    # --------------------------------------------------------------
    # 3. Concepts communs : sous-classes de LearningEvent, disjointes
    # --------------------------------------------------------------
    concept_classes = []
    for c in concepts:
        cls = onto[c] or types.new_class(c, (onto.LearningEvent,))
        concept_classes.append(cls)
    AllDisjoint(concept_classes)

    # --------------------------------------------------------------
    # 4. Deux types d'apprenants, disjoints
    #    (une session de jeu n'est pas un étudiant identifié)
    # --------------------------------------------------------------
    Student     = onto["Student"] or types.new_class("Student", (onto.Learner,))
    GameSession = onto["GameSession"] or types.new_class("GameSession", (onto.Learner,))
    AllDisjoint([Student, GameSession])

    # --------------------------------------------------------------
    # 5. Propriétés de traçabilité de la source
    # --------------------------------------------------------------
    def data_prop(name, rng, domain):
        p = onto[name] or types.new_class(name, (DataProperty, FunctionalProperty))
        p.range = [rng]
        p.domain = [domain]
        return p

    data_prop("sourceVerb", str, onto.LearningEvent)    # vocabulaire d'origine
    data_prop("sourceName", str, onto.LearningEvent)    # précision (name de Jo Wilder)
    data_prop("success", bool, onto.LearningEvent)      # réponse juste / fausse
    data_prop("score", float, onto.LearningEvent)       # score sur 100 (OULAD)

    # --------------------------------------------------------------
    # 6. Règles d'alignement comme individus (alignement déclaratif)
    # --------------------------------------------------------------
    AlignmentRule = onto["AlignmentRule"] or types.new_class("AlignmentRule", (Thing,))
    for name in ["ruleSource", "ruleField", "ruleValue", "ruleName",
                 "targetConcept", "alignmentType", "justification"]:
        data_prop(name, str, AlignmentRule)

    for i, r in enumerate(rules, start=1):
        rule = AlignmentRule(f"Rule_{i:02d}_{r['source']}_{r['valeur']}"
                             + (f"_{r['name']}" if r["name"] else ""))
        rule.ruleSource    = r["source"]
        rule.ruleField     = r["champ"]
        rule.ruleValue     = r["valeur"]
        rule.ruleName      = r["name"] or None
        rule.targetConcept = r["concept_commun"]
        rule.alignmentType = r["type_alignement"]
        rule.justification = r["justification"]

# ------------------------------------------------------------------
# 7. Contrôles et sauvegarde
# ------------------------------------------------------------------
print("\nSous-classes de LearningEvent :")
for c in sorted(onto.LearningEvent.subclasses(), key=lambda x: x.name):
    print(f"  - {c.name}")
print("Sous-classes de Learner :", sorted(c.name for c in onto.Learner.subclasses()))
print("Règles d'alignement chargées :", len(list(onto.AlignmentRule.instances())))

onto.save(file=str(OUTPUT), format="rdfxml")
print(f"\n✓ Ontologie enrichie sauvegardée : {OUTPUT}")
