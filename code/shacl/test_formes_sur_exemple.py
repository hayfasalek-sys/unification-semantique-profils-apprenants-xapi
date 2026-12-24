import sys, rdflib, pyshacl
from pathlib import Path
D = str(Path(__file__).with_name("formes_learner_v5.ttl"))
data = """@prefix : <http://memoire-hayfa.org/learner-ontology#> . @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
:NavigationEvent rdfs:subClassOf :LearningEvent . :AssessmentEvent rdfs:subClassOf :LearningEvent .
:Student rdfs:subClassOf :Learner . :GameSession rdfs:subClassOf :LearningSession . :UnidentifiedLearner rdfs:subClassOf :Learner .
:p1 a :Student . :u1 a :UnidentifiedLearner . :s1 a :GameSession ; :sessionOfLearner :u1 . :plt a :Platform .
:e1 a :LearningEvent, :NavigationEvent ; :hasLearner :p1 ; :hasPlatform :plt ; :sourceVerb "homepage" .
:e2 a :LearningEvent, :NavigationEvent, :AssessmentEvent ; :hasLearner :s1 ; :hasPlatform :plt ; :sourceVerb "x" .
:e3 a :LearningEvent, :NavigationEvent ; :inSession :s1 ; :hasLearner :p1 ; :hasPlatform :plt ; :sourceVerb "y" .
"""
g = rdflib.Graph().parse(data=data, format="turtle")
ok, rg, txt = pyshacl.validate(g, shacl_graph=rdflib.Graph().parse(D), inference="rdfs", advanced=True)
print(ok); print("\n".join(l for l in txt.splitlines() if "Message" in l or "Focus" in l))
