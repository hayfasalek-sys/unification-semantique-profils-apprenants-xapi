import json
import uuid
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

# --- Configuration : à renseigner --------------------------------
# Clés du LRS : lues dans le fichier .env (voir commun.py), jamais écrites ici.
from commun import BASE as DOSSIER_MEMOIRE, KEY, SECRET, url_statements

ENDPOINT = url_statements()
HEADERS  = {"Content-Type": "application/json",
            "X-Experience-API-Version": "1.0.3"}
BASE     = DOSSIER_MEMOIRE / "OULAD"
BATCH    = 100
EXT      = "http://oulad.ac.uk/extensions/"
REF_DATE = datetime(2013, 1, 1, tzinfo=timezone.utc)

# --- Lecture : dans OULAD, "?" signifie "valeur manquante" --------
def lire(nom, **kw):
    return pd.read_csv(BASE / nom, na_values="?", **kw)

# Périmètre : mêmes apprenants / modules que l'échantillon VLE envoyé
vle = lire("studentVle.csv", nrows=5000,
           usecols=["code_module", "code_presentation", "id_student"])
cle = vle.drop_duplicates()
print(f"Couples (module, session, apprenant) de référence : {len(cle)}")

assess = lire("studentAssessment.csv")
defs   = lire("assessments.csv")
regis  = lire("studentRegistration.csv")

assess = assess.merge(defs, on="id_assessment", how="left")
assess = assess.merge(cle, on=["code_module", "code_presentation", "id_student"])
regis  = regis.merge(cle, on=["code_module", "code_presentation", "id_student"])
print(f"Évaluations retenues : {len(assess)} | Inscriptions : {len(regis)}")


def actor(sid):
    return {"objectType": "Agent", "name": f"student_{sid}",
            "mbox": f"mailto:student_{sid}@oulad.ac.uk"}


def ts(days):
    return (REF_DATE + timedelta(days=int(days))).isoformat()


def st_assessment(idx, r):
    st = {
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"oulad-assess/{idx}")),
        "actor": actor(int(r["id_student"])),
        "verb": {"id": "http://adlnet.gov/expapi/verbs/completed",
                 "display": {"en-US": "completed"}},
        "object": {"objectType": "Activity",
                   "id": f"http://oulad.ac.uk/assessment/{int(r['id_assessment'])}",
                   "definition": {"type": "http://adlnet.gov/expapi/activities/assessment"}},
        "context": {"platform": "Moodle-OULAD",
                    "extensions": {
                        EXT + "module": str(r["code_module"]),
                        EXT + "assessment_type": str(r["assessment_type"]),
                        EXT + "date": int(r["date_submitted"]),
                    }},
        "timestamp": ts(r["date_submitted"]),
    }
    if pd.notna(r["weight"]):
        st["context"]["extensions"][EXT + "weight"] = float(r["weight"])
    # Pas de score vide : on n'ajoute le résultat que s'il existe
    if pd.notna(r["score"]):
        st["result"] = {"score": {"raw": float(r["score"]), "min": 0, "max": 100}}
    return st


def st_registration(idx, r, kind):
    verb = "registered" if kind == "reg" else "unregistered"
    day  = r["date_registration"] if kind == "reg" else r["date_unregistration"]
    return {
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"oulad-{kind}/{idx}")),
        "actor": actor(int(r["id_student"])),
        "verb": {"id": f"http://adlnet.gov/expapi/verbs/{verb}",
                 "display": {"en-US": verb}},
        "object": {"objectType": "Activity",
                   "id": f"http://oulad.ac.uk/module/{r['code_module']}/{r['code_presentation']}",
                   "definition": {"type": "http://adlnet.gov/expapi/activities/course"}},
        "context": {"platform": "Moodle-OULAD",
                    "extensions": {EXT + "module": str(r["code_module"]),
                                   EXT + "date": int(day)}},
        "timestamp": ts(day),
    }


statements = [st_assessment(i, r) for i, r in assess.iterrows()
              if pd.notna(r["date_submitted"])]
for i, r in regis.iterrows():
    if pd.notna(r["date_registration"]):
        statements.append(st_registration(i, r, "reg"))
    if pd.notna(r["date_unregistration"]):
        statements.append(st_registration(i, r, "unreg"))

nb_sans_score = sum(1 for s in statements
                    if s["verb"]["display"]["en-US"] == "completed" and "result" not in s)
print(f"Statements préparés : {len(statements)} "
      f"(dont {nb_sans_score} évaluations sans score)")

# --- Envoi par lots (identifiants déterministes : relançable) -----
ok = erreurs = 0
for start in range(0, len(statements), BATCH):
    lot = statements[start:start + BATCH]
    r = requests.post(ENDPOINT, auth=(KEY, SECRET),
                      headers=HEADERS, data=json.dumps(lot))
    if r.status_code in (200, 204):
        ok += len(lot)
    else:
        erreurs += len(lot)
        print(f"Lot {start} : HTTP {r.status_code} - {r.text[:200]}")
        if r.status_code == 401:
            raise SystemExit("401 : KEY ou SECRET incorrect. Arrêt.")

print(f"\nEnvoyés : {ok} | Erreurs : {erreurs}")