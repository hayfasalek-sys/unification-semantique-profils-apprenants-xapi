"""25_v3_complet.py (option B, item 6) : V3 sur l'intégralité d'OULAD (et de Jo Wilder si jw_couples.csv est fourni).
Compte les événements par concept commun et par type d'alignement, avec le même fichier de règles."""
import csv, os, sys
from pathlib import Path
import pandas as pd
BASE = Path(os.environ.get("MEMOIRE_BASE", str(Path(__file__).resolve().parent.parent))); O = BASE / "OULAD"
regles = list(csv.DictReader(open(BASE / "alignment_rules.csv", encoding="utf-8"), delimiter=";"))
R = {(r["source"], r["valeur"], r["name"]): (r["concept_commun"], r["type_alignement"]) for r in regles}
lignes = []
# OULAD : interactions (une ligne de studentVle = un événement), évaluations rendues, inscriptions, désinscriptions
vle = pd.read_csv(O / "vle.csv", usecols=["id_site", "activity_type"]).set_index("id_site")["activity_type"]
n_type = pd.Series(dtype="int64")
for ch in pd.read_csv(O / "studentVle.csv", usecols=["id_site"], chunksize=2_000_000):
    n_type = n_type.add(ch["id_site"].map(vle).value_counts(), fill_value=0)
for t, n in n_type.items(): lignes.append(("OULAD", t, *R[("OULAD", t, "")], int(n)))
lignes.append(("OULAD", "completed", *R[("OULAD", "completed", "")], len(pd.read_csv(O / "studentAssessment.csv"))))
reg = pd.read_csv(O / "studentRegistration.csv", na_values="?")
lignes.append(("OULAD", "registered", *R[("OULAD", "registered", "")], int(reg["date_registration"].notna().sum() + reg["date_registration"].isna().sum())))
lignes.append(("OULAD", "unregistered", *R[("OULAD", "unregistered", "")], int(reg["date_unregistration"].notna().sum())))
# Jo Wilder : couples comptés sur le PC (fichier jw_couples.csv), plus une réponse par session et par question
jw = BASE / "jw_couples.csv"
if jw.exists():
    sans_regle = 0
    for r in csv.DictReader(open(jw, encoding="utf-8"), delimiter=";"):
        if r["event_name"] == "TOTAL": continue
        k = ("JoWilder", r["event_name"], r["name"])
        if k in R: lignes.append(("Jo Wilder", f"{r['event_name']} / {r['name']}", *R[k], int(r["n"])))
        else: sans_regle += int(r["n"]); print("SANS RÈGLE :", k, r["n"])
    lab = BASE / "train_labels.csv"
    if lab.exists(): lignes.append(("Jo Wilder", "answered", *R[("JoWilder", "answered", "")], sum(1 for _ in open(lab)) - 1))
df = pd.DataFrame(lignes, columns=["plateforme", "valeur", "concept", "type", "n"])
df.to_csv(BASE / "resultats_v3_complet.csv", sep=";", index=False)
for p, g in df.groupby("plateforme"):
    tot = g["n"].sum(); print(f"\n{p} : {tot:,} événements")
    print((g.groupby("type")["n"].sum() / tot * 100).round(1).to_string())
    print((g.groupby("concept")["n"].sum() / tot * 100).round(1).sort_values(ascending=False).to_string())
tot = df["n"].sum(); print(f"\nEnsemble : {tot:,}"); print((df.groupby("type")["n"].sum() / tot * 100).round(1).to_string())
