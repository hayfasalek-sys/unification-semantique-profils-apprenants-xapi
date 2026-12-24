import re

import requests
from rdflib import Graph, Literal, Namespace, RDF

# ------------------------------------------------------------------
# Configuration : les clés du LRS se lisent dans le fichier .env (voir commun.py)
# ------------------------------------------------------------------
from commun import BASE, KEY, SECRET, page_suivante, url_statements

HEADERS  = {"X-Experience-API-Version": "1.0.3"}

OUTPUT = BASE / "xapi_profiles.ttl"

NS  = Namespace("http://memoire-hayfa.org/learner-ontology#")
EXT = "http://oulad.ac.uk/extensions/"

# ------------------------------------------------------------------
# 1. Lecture des statements (100 par page = 1 appel API par page)
# ------------------------------------------------------------------
statements = []
url, params, pages = url_statements(), {"limit": 100}, 0

while url:
    r = requests.get(url, params=params, auth=(KEY, SECRET), headers=HEADERS)
    r.raise_for_status()
    data = r.json()
    statements.extend(data["statements"])
    pages += 1
    more = data.get("more")
    url, params = page_suivante(more), None

print(f"Statements téléchargés : {len(statements)} ({pages} appels API)")

# ------------------------------------------------------------------
# 2. Conversion xAPI -> RDF (dédoublonnage par IRI d'événement)
# ------------------------------------------------------------------
g = Graph()
g.bind("", NS)

platform = NS["Platform_OULAD"]
g.add((platform, RDF.type, NS.Platform))
g.add((platform, NS.platformName, Literal("Moodle-OULAD")))

events = set()

for st in statements:
    sid    = re.search(r"student_(\d+)", st["actor"]["mbox"]).group(1)
    site   = st["object"]["id"].rstrip("/").split("/")[-1]
    ext    = st["context"]["extensions"]
    module = ext[EXT + "module"]
    clicks = int(ext[EXT + "clicks"])
    date   = int(ext[EXT + "date"])
    result = ext[EXT + "final_result"]

    learner  = NS[f"Learner_{sid}"]
    activity = NS[f"Activity_{site}_{module}"]
    event    = NS[f"Event_{st['id']}"]
    
    if event in events:
        continue  # même statement déjà lu
    events.add(event)

    g.add((learner, RDF.type, NS.Learner))
    g.add((learner, NS.studentId, Literal(sid)))
    g.add((learner, NS.finalResult, Literal(result)))

    g.add((activity, RDF.type, NS.Activity))
    g.add((activity, NS.moduleCode, Literal(module)))
    g.add((activity, NS.isPartOf, platform))

    g.add((event, RDF.type, NS.LearningEvent))
    g.add((event, NS.sumClicks, Literal(clicks)))
    g.add((event, NS.eventDate, Literal(date)))
    g.add((event, NS.hasLearner, learner))
    g.add((event, NS.hasActivity, activity))
    g.add((event, NS.hasPlatform, platform))

print(f"Événements uniques      : {len(events)}")
print(f"Doublons ignorés        : {len(statements) - len(events)}")
print(f"Triplets générés        : {len(g)}")

g.serialize(destination=str(OUTPUT), format="turtle")
print(f"\n✓ Fichier écrit : {OUTPUT}")