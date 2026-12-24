import csv
import re
from collections import Counter

import pandas as pd
import requests
from rdflib import Graph, Literal, Namespace, OWL, RDF, XSD

# --- Configuration : clés du LRS lues dans le fichier .env (voir commun.py)
from commun import BASE, KEY, SECRET, page_suivante, url_statements

HEADERS  = {"X-Experience-API-Version": "1.0.3"}
RULES    = BASE / "alignment_rules.csv"
VLE_CSV  = BASE / "OULAD" / "vle.csv"
OUTPUT   = BASE / "unified_profiles.ttl"

NS       = Namespace("http://memoire-hayfa.org/learner-ontology#")
OU_EXT   = "http://oulad.ac.uk/extensions/"
JW       = "https://fielddaylab.wisc.edu/jowilder/"
JW_EXT   = JW + "extensions/"

# ------------------------------------------------------------------
# 1. Table d'alignement : (source, valeur, name) -> (concept, type)
# ------------------------------------------------------------------
with open(RULES, encoding="utf-8") as f:
    rules = {(r["source"], r["valeur"], r["name"]): (r["concept_commun"], r["type_alignement"])
             for r in csv.DictReader(f, delimiter=";")}

# Type de ressource OULAD : id_site -> activity_type
vle = pd.read_csv(VLE_CSV, na_values="?")
site_type = dict(zip(vle["id_site"].astype(str), vle["activity_type"]))

# ------------------------------------------------------------------
# 2. Lecture de tous les statements du LRS (100 par appel)
# ------------------------------------------------------------------
statements, url, params = [], url_statements(), {"limit": 100}
while url:
    r = requests.get(url, params=params, auth=(KEY, SECRET), headers=HEADERS)
    r.raise_for_status()
    data = r.json()
    statements.extend(data["statements"])
    more = data.get("more")
    url, params = page_suivante(more), None
print(f"Statements téléchargés : {len(statements)}")


def safe(text):
    """Rend une valeur utilisable dans une IRI."""
    return re.sub(r"[^A-Za-z0-9_]", "_", str(text))


# ------------------------------------------------------------------
# 3. Construction du graphe unifié
# ------------------------------------------------------------------
g = Graph()
g.bind("", NS)
g.add((NS.elapsedTimeMs, RDF.type, OWL.DatatypeProperty))   # temps Jo Wilder

platforms = {"OULAD": NS.Platform_OULAD, "JoWilder": NS.Platform_JoWilder}
g.add((NS.Platform_OULAD, RDF.type, NS.Platform))
g.add((NS.Platform_OULAD, NS.platformName, Literal("Moodle-OULAD")))
g.add((NS.Platform_JoWilder, RDF.type, NS.Platform))
g.add((NS.Platform_JoWilder, NS.platformName, Literal("JoWilder-Game")))

stats      = Counter()   # (source, concept)
align_type = Counter()   # (source, type d'alignement)
unaligned  = Counter()   # clés sans règle
autres     = Counter()   # déclarations d'autres sources, laissées au script 19
events     = set()

for st in statements:
    ext  = st.get("context", {}).get("extensions", {})
    verb = st["verb"]["display"]["en-US"]
    obj  = st["object"]["id"]

    # --- Les autres sources du même LRS (ex. l'application mobile simulée,
    #     traitée par le script 19) ne sont pas lues ici : leur acteur est aussi
    #     un compte et serait sinon pris pour une session de jeu.
    plateforme = st.get("context", {}).get("platform")
    if plateforme not in ("Moodle-OULAD", "JoWilder-Game"):
        autres[plateforme] += 1
        continue

    # --- Source, apprenant et clé d'alignement ---------------------
    if "account" in st["actor"]:                                   # Jo Wilder
        source  = "JoWilder"
        sid     = st["actor"]["account"]["name"].replace("session_", "")
        learner = NS[f"GameSession_{sid}"]
        g.add((learner, RDF.type, NS.GameSession))
        if verb == "answered":
            key, src_name = ("JoWilder", "answered", ""), None
        else:
            src_name = ext.get(JW_EXT + "name")
            key = ("JoWilder", verb, src_name or "")
        activity = NS["JW_" + safe(obj.replace(JW, ""))]
    else:                                                          # OULAD
        source  = "OULAD"
        sid     = re.search(r"student_(\d+)", st["actor"]["mbox"]).group(1)
        learner = NS[f"Student_{sid}"]
        g.add((learner, RDF.type, NS.Student))
        g.add((learner, NS.studentId, Literal(sid)))
        src_name = None
        if verb == "interacted":
            site = obj.rstrip("/").split("/")[-1]
            src_name = site_type.get(site, "unknown")
            key = ("OULAD", src_name, "")
            activity = NS[f"Activity_{site}_{ext.get(OU_EXT + 'module', '')}"]
            if OU_EXT + "final_result" in ext:
                g.set((learner, NS.finalResult, Literal(ext[OU_EXT + "final_result"])))
        else:
            key = ("OULAD", verb, "")
            activity = NS["OU_" + safe(obj.replace("http://oulad.ac.uk/", ""))]

    concept, atype = rules.get(key, (None, None))
    if concept is None:
        unaligned[key] += 1
        continue

    # --- Événement -------------------------------------------------
    event = NS[f"Event_{st['id']}"]
    if event in events:
        continue
    events.add(event)
    stats[(source, concept)] += 1
    align_type[(source, atype)] += 1

    g.add((event, RDF.type, NS.LearningEvent))
    g.add((event, RDF.type, NS[concept]))          # concept commun
    g.add((event, NS.sourceVerb, Literal(verb)))   # vocabulaire d'origine
    if src_name:
        g.add((event, NS.sourceName, Literal(src_name)))
    g.add((event, NS.hasLearner, learner))
    g.add((event, NS.hasActivity, activity))
    g.add((event, NS.hasPlatform, platforms[source]))
    g.add((activity, RDF.type, NS.Activity))
    g.add((activity, NS.isPartOf, platforms[source]))

    # --- Valeurs propres à chaque source --------------------------
    if OU_EXT + "clicks" in ext:
        g.add((event, NS.sumClicks, Literal(int(ext[OU_EXT + "clicks"]))))
    if OU_EXT + "date" in ext:
        g.add((event, NS.eventDate, Literal(int(ext[OU_EXT + "date"]))))
    if JW_EXT + "elapsed_time_ms" in ext:
        g.add((event, NS.elapsedTimeMs, Literal(int(ext[JW_EXT + "elapsed_time_ms"]))))
    score = st.get("result", {}).get("score", {}).get("raw")
    if score is not None:
        g.add((event, NS.score, Literal(float(score), datatype=XSD.decimal)))
    if "success" in st.get("result", {}):
        g.add((event, NS.success, Literal(bool(st["result"]["success"]))))

# ------------------------------------------------------------------
# 4. Compte rendu (résultats pour QR1 / QR2)
# ------------------------------------------------------------------
print(f"Événements alignés : {len(events)} | Triplets : {len(g)}")
print("\nRépartition par source et concept commun :")
for (src, c), n in sorted(stats.items()):
    print(f"  {src:9s} {c:32s} {n:6d}")
print("\nType d'alignement des événements :")
for (src, t), n in sorted(align_type.items()):
    print(f"  {src:9s} {t:11s} {n:6d}")
if autres:
    print(f"\nDéclarations d'autres sources, ignorées ici : {dict(autres)}")
print(f"\nStatements sans règle d'alignement : {sum(unaligned.values())}")
for k, n in unaligned.most_common(10):
    print(f"  {k} : {n}")

g.serialize(destination=str(OUTPUT), format="turtle")
print(f"\n✓ Graphe unifié écrit : {OUTPUT}")