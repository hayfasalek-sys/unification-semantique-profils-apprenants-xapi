import json
import uuid
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

# ------------------------------------------------------------------
# CONFIGURATION : à modifier
# ------------------------------------------------------------------
# Clés du LRS : lues dans le fichier .env (voir commun.py), jamais écrites ici.
from commun import BASE as DOSSIER_MEMOIRE, KEY, SECRET, url_statements

N_ROWS = 5000      # 100 pour les tests, puis 5000

# ------------------------------------------------------------------
# Paramètres fixes
# ------------------------------------------------------------------
ENDPOINT = url_statements()
HEADERS  = {"Content-Type": "application/json",
            "X-Experience-API-Version": "1.0.3"}

BASE     = DOSSIER_MEMOIRE / "OULAD"
BATCH    = 100
EXT      = "http://oulad.ac.uk/extensions/"

# OULAD donne des jours relatifs au début du module : on ancre sur une
# date de référence fixe (la vraie valeur reste dans l'extension "date").
REF_DATE = datetime(2013, 1, 1, tzinfo=timezone.utc)


# ------------------------------------------------------------------
# Données
# ------------------------------------------------------------------
vle  = pd.read_csv(BASE / "studentVle.csv", nrows=N_ROWS)
info = pd.read_csv(BASE / "studentInfo.csv")
results = (info.drop_duplicates("id_student")
               .set_index("id_student")["final_result"].to_dict())


def build_statement(idx, row):
    sid = int(row["id_student"])
    return {
        # Identifiant déterministe : même ligne CSV -> même UUID
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"oulad-vle/{idx}")),
        "actor": {
            "objectType": "Agent",
            "name": f"student_{sid}",
            "mbox": f"mailto:student_{sid}@oulad.ac.uk",
        },
        "verb": {
            "id": "http://adlnet.gov/expapi/verbs/interacted",
            "display": {"en-US": "interacted"},
        },
        "object": {
            "objectType": "Activity",
            "id": f"http://oulad.ac.uk/vle/{int(row['id_site'])}",
            "definition": {
                "name": {"en-US": f"VLE Resource {int(row['id_site'])}"},
                "type": "http://adlnet.gov/expapi/activities/module",
            },
        },
        "context": {
            "platform": "Moodle-OULAD",
            "extensions": {
                EXT + "module": str(row["code_module"]),
                EXT + "clicks": int(row["sum_click"]),
                EXT + "date": int(row["date"]),
                EXT + "final_result": str(results.get(sid, "Unknown")),
            },
        },
        "timestamp": (REF_DATE + timedelta(days=int(row["date"]))).isoformat(),
    }


statements = [build_statement(i, r) for i, r in vle.iterrows()]
print(f"Statements préparés : {len(statements)}")

# ------------------------------------------------------------------
# Envoi par lots
# ------------------------------------------------------------------
ok = deja_presents = erreurs = appels = 0

for start in range(0, len(statements), BATCH):
    lot = statements[start:start + BATCH]
    r = requests.post(ENDPOINT, auth=(KEY, SECRET),
                      headers=HEADERS, data=json.dumps(lot))
    appels += 1

    if r.status_code in (200, 204):
        ok += len(lot)

    elif r.status_code == 409:
        # Un identifiant existe déjà : on renvoie un par un pour
        # identifier ceux qui sont nouveaux et ceux déjà présents.
        for st in lot:
            r1 = requests.post(ENDPOINT, auth=(KEY, SECRET),
                               headers=HEADERS, data=json.dumps(st))
            appels += 1
            if r1.status_code in (200, 204):
                ok += 1
            elif r1.status_code == 409:
                deja_presents += 1
            else:
                erreurs += 1
                print(f"Erreur HTTP {r1.status_code} : {r1.text[:150]}")

    else:
        erreurs += len(lot)
        print(f"Lot {start} : HTTP {r.status_code} - {r.text[:200]}")
        if r.status_code == 401:
            raise SystemExit("401 : KEY ou SECRET incorrect. Arrêt.")

print("\n--- Compte rendu ---")
print(f"Envoyés (acceptés)      : {ok}")
print(f"Déjà présents (ignorés) : {deja_presents}")
print(f"Erreurs                 : {erreurs}")
print(f"Appels API utilisés     : {appels}")