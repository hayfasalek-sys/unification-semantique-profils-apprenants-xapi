import json
import uuid
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

# --- Configuration : à renseigner --------------------------------
# Clés du LRS : lues dans le fichier .env (voir commun.py), jamais écrites ici.
from commun import (BASE as DOSSIER_MEMOIRE, KEY, SECRET, url_statements,
                    dossier_jowilder, fichier_csv)

N_SESSIONS     = 5      # nombre de sessions de jeu à convertir
MAX_STATEMENTS = 5000   # plafond de sécurité (quota Veracity)

ENDPOINT = url_statements()
HEADERS  = {"Content-Type": "application/json",
            "X-Experience-API-Version": "1.0.3"}
DATA        = dossier_jowilder()                    # JOWILDER/
TRAIN_FILE  = fichier_csv(DATA, "train.csv")        # JOWILDER/train.csv/train.csv
LABELS_FILE = fichier_csv(DATA, "train_labels.csv")
BATCH    = 100

GAME     = "https://fielddaylab.wisc.edu/jowilder/"
VERBS    = GAME + "verbs/"
EXT      = GAME + "extensions/"
REF_DATE = datetime(2021, 1, 1, tzinfo=timezone.utc)

# --- Lecture des premières sessions, par morceaux -----------------
COLS = ["session_id", "index", "elapsed_time", "event_name", "name",
        "level", "level_group", "fqid", "room_fqid", "text_fqid",
        "hover_duration"]

frames, sessions = [], []
for chunk in pd.read_csv(TRAIN_FILE , usecols=COLS, chunksize=100_000):
    for sid in chunk["session_id"].unique():
        if sid not in sessions and len(sessions) < N_SESSIONS:
            sessions.append(sid)
    frames.append(chunk[chunk["session_id"].isin(sessions)])
    if len(sessions) >= N_SESSIONS and chunk["session_id"].iloc[-1] not in sessions:
        break

events = pd.concat(frames).head(MAX_STATEMENTS)
print(f"Sessions retenues : {sessions}")
print(f"Événements retenus : {len(events)}")

labels = pd.read_csv(LABELS_FILE)
labels["sid"] = labels["session_id"].str.split("_").str[0].astype("int64")
labels["question"] = labels["session_id"].str.split("_").str[1]
labels = labels[labels["sid"].isin(sessions)]
print(f"Réponses retenues  : {len(labels)}")


def clean(v):
    """Convertit NaN en None et les types numpy en types Python."""
    if pd.isna(v):
        return None
    return v.item() if hasattr(v, "item") else v


def actor(sid):
    # Identification par compte de jeu (et non par e-mail comme OULAD)
    return {"objectType": "Agent",
            "account": {"homePage": GAME, "name": f"session_{sid}"}}


def st_event(r):
    sid, ev = int(r["session_id"]), str(r["event_name"])
    obj = clean(r["fqid"]) or clean(r["room_fqid"]) or "unknown"
    return {
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL,
                             f"jowilder/{sid}/{int(r['index'])}/{int(r['elapsed_time'])}")),
        "actor": actor(sid),
        "verb": {"id": VERBS + ev, "display": {"en-US": ev}},
        "object": {"objectType": "Activity", "id": GAME + "objects/" + str(obj)},
        "context": {"platform": "JoWilder-Game",
                    "extensions": {
                        EXT + "name": clean(r["name"]),
                        EXT + "level": clean(r["level"]),
                        EXT + "level_group": clean(r["level_group"]),
                        EXT + "room": clean(r["room_fqid"]),
                        EXT + "text_fqid": clean(r["text_fqid"]),
                        EXT + "hover_duration": clean(r["hover_duration"]),
                        EXT + "elapsed_time_ms": int(r["elapsed_time"]),
                        EXT + "index": int(r["index"]),
                    }},
        "timestamp": (REF_DATE + timedelta(milliseconds=int(r["elapsed_time"]))).isoformat(),
    }


def st_answer(r):
    sid, q = int(r["sid"]), str(r["question"])
    return {
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"jowilder-answer/{sid}/{q}")),
        "actor": actor(sid),
        "verb": {"id": VERBS + "answered", "display": {"en-US": "answered"}},
        "object": {"objectType": "Activity", "id": GAME + "questions/" + q},
        "result": {"success": bool(r["correct"])},
        "context": {"platform": "JoWilder-Game"},
        "timestamp": REF_DATE.isoformat(),
    }


statements = [st_event(r) for _, r in events.iterrows()]
statements += [st_answer(r) for _, r in labels.iterrows()]
print(f"Statements préparés : {len(statements)}")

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