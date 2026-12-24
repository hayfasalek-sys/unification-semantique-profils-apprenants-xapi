"""Injecte quatre erreurs dans le graphe réel (comme V2/V5) et vérifie que SHACL les signale."""
import re, subprocess, sys
L = "http://memoire-hayfa.org/learner-ontology#"; T = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
lignes = open("reel.nt").read().splitlines()
def premier(motif): return next(l.split(" ")[0] for l in lignes if motif in l)
e1 = premier('sourceName> "oucontent"'); e2 = premier('sourceVerb> "cutscene_click"'); e3 = premier('sourceName> "forumng"')
sess = next(l.split(" ")[0] for l in lignes if l.endswith(f"<{L}GameSession> ."))
mut = [l for l in lignes if l != f"{e3} {T} <{L}SocialInteractionEvent> ."]
mut += [f"{e1} {T} <{L}AssessmentEvent> .",                     # M1 : événement classé dans deux concepts
        f"{e2} <{L}hasLearner> {sess} .",                         # M2 : session traitée comme une personne
        f"<{L}Acc_test> {T} <{L}PlatformAccount> .", f"<{L}Acc_test> <{L}accountOf> <{L}Student_2364471> .",
        f"<{L}Acc_test> <{L}accountOf> <{L}Student_705379> .",   # M3 : compte relié à deux personnes
        f"{e3} {T} <{L}NavigationEvent> ."]                       # M4 : forum classé en navigation, contre sa règle
open("mut.nt", "w").write("\n".join(mut) + "\n")
