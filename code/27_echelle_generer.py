"""27_echelle_generer.py (option B, item 7) : graphes OULAD de taille croissante, même structure que unified_profiles_v5.ttl.
Chaque interaction donne un événement à double typage (9 triplets), comme dans le graphe v5 ; les étudiants et les activités
sont créés au fil de l'eau. Sortie N-Triples : echelle_<N>.nt"""
import csv, os, sys, uuid
from pathlib import Path
import pandas as pd
BASE = Path(os.environ.get("MEMOIRE_BASE", str(Path(__file__).resolve().parent.parent))); OUT = Path(sys.argv[1])
TAILLES = [int(x) for x in sys.argv[2].split(",")]
L = "http://memoire-hayfa.org/learner-ontology#"; RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"; XI = "http://www.w3.org/2001/XMLSchema#integer"
R = {r["valeur"]: r["concept_commun"] for r in csv.DictReader(open(BASE / "alignment_rules.csv", encoding="utf-8"), delimiter=";") if r["champ"] == "activity_type"}
vle = pd.read_csv(BASE / "OULAD" / "vle.csv", usecols=["id_site", "activity_type"]).set_index("id_site")["activity_type"].to_dict()
NS = uuid.UUID("6f1c2a52-8e1b-4c1e-9a55-000000000027")
def u(x): return f"<{L}{x}>"
fichiers = {n: open(OUT / f"echelle_{n}.nt", "w") for n in TAILLES}
vus_e, vus_a = set(), set(); i = 0; maxn = max(TAILLES)
entete = [f'{u("Platform_OULAD")} <{RDF}> {u("Platform")} .', f'{u("Platform_OULAD")} {u("platformName")} "Moodle-OULAD" .']
for f in fichiers.values(): f.write("\n".join(entete) + "\n")
for ch in pd.read_csv(BASE / "OULAD" / "studentVle.csv", chunksize=500_000):
    lignes = []
    for mod, pres, st, site, date, clicks in ch.itertuples(index=False):
        if i >= maxn: break
        t = vle[site]; c = R[t]; e = u(f"Event_{uuid.uuid5(NS, str(i))}"); s = u(f"Student_{st}"); a = u(f"Activity_{site}_{mod}")
        b = [f"{e} <{RDF}> {u(c)} .", f"{e} <{RDF}> {u('LearningEvent')} .", f"{e} {u('hasActivity')} {a} .", f"{e} {u('hasLearner')} {s} .",
             f"{e} {u('hasPlatform')} {u('Platform_OULAD')} .", f'{e} {u("sourceVerb")} "interacted" .', f'{e} {u("sourceName")} "{t}" .',
             f'{e} {u("eventDate")} "{date}"^^<{XI}> .', f'{e} {u("sumClicks")} "{clicks}"^^<{XI}> .']
        if st not in vus_e:
            vus_e.add(st); b += [f"{s} <{RDF}> {u('Student')} .", f'{s} {u("studentId")} "{st}" .']
        if (site, mod) not in vus_a:
            vus_a.add((site, mod)); b += [f"{a} <{RDF}> {u('Activity')} .", f"{a} {u('isPartOf')} {u('Platform_OULAD')} ."]
        lignes.append((i, "\n".join(b))); i += 1
    for n, f in fichiers.items():
        f.write("\n".join(x for j, x in lignes if j < n) + "\n")
    if i >= maxn: break
for f in fichiers.values(): f.close()
print("événements écrits :", i)
