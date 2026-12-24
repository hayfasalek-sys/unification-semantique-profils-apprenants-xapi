"""
24_qr3_complements.py  (option B, items 3, 4 et 5)
Reprend à l'identique la construction des profils du script 13, puis ajoute :
  - item 3 : sensibilité au délai de communication des notes (0, 7, 14, 21 jours) ;
  - item 4 : profils à deux niveaux (concepts communs + types natifs) ;
  - item 5 : un troisième modèle (gradient boosting) et l'AUC-PR.

Rappel du script 13 :

Profils comparés, pour les mêmes inscriptions OULAD :
  P1  mono-source brut          : clics VLE agrégés, sans couche sémantique
  P1b témoin sans ontologie     : P1 + clics par les 20 activity_type bruts
  P2  mono-source aligné        : P1 + clics par les 5 concepts communs (ontologie)
  P3a P2 + évaluations seules
  P3b P2 + inscription seule
  P3  profil unifié             : P2 + évaluations + inscription
Seuils de coupure : 30, 60, 90 et 120 jours après le début du module.
"""
import csv
import sys
from pathlib import Path
 
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

sys.stdout.reconfigure(encoding="utf-8")   # évite les erreurs d'accents sous Windows

import os
BASE    = Path(os.environ.get("MEMOIRE_BASE", str(Path(__file__).resolve().parent.parent)))
OULAD   = BASE / "OULAD"
RULES   = BASE / "alignment_rules.csv"
OUT_DIR = BASE / "resultats_QR3_complements"
OUT_DIR.mkdir(exist_ok=True)

CUTOFFS     = [30, 60, 90, 120]
N_FOLDS     = 5
N_BOOTSTRAP = 500
SEED        = 42
KEYS        = ["code_module", "code_presentation", "id_student"]


def lire(nom, **kw):
    return pd.read_csv(OULAD / nom, na_values="?", **kw)


# ------------------------------------------------------------------
# 1. Règles d'alignement OULAD : activity_type -> concept commun
# ------------------------------------------------------------------
with open(RULES, encoding="utf-8") as f:
    type_to_concept = {r["valeur"]: r["concept_commun"]
                       for r in csv.DictReader(f, delimiter=";")
                       if r["source"] == "OULAD" and r["champ"] == "activity_type"}
CONCEPTS = sorted(set(type_to_concept.values()))
ATYPES   = sorted(type_to_concept)
print(f"Concepts OULAD issus de l'ontologie : {CONCEPTS}")

vle_def = lire("vle.csv", usecols=["id_site", "activity_type"])
site_type = vle_def.set_index("id_site")["activity_type"]
site_concept = vle_def.assign(concept=vle_def["activity_type"].map(type_to_concept)) \
                      .set_index("id_site")["concept"]
if site_concept.isna().any():
    raise SystemExit("Un activity_type n'a pas de règle dans alignment_rules.csv.")

# ------------------------------------------------------------------
# 2. Lecture de studentVle par morceaux (fichier de 443 Mo)
# ------------------------------------------------------------------
print("Lecture de studentVle.csv (quelques minutes)...")
parts = []
for chunk in lire("studentVle.csv", chunksize=1_000_000,
                  dtype={"id_student": "int32", "id_site": "int32",
                         "date": "int16", "sum_click": "int32"}):
    chunk = chunk[chunk["date"] <= max(CUTOFFS)]
    chunk["concept"] = chunk["id_site"].map(site_concept)
    chunk["atype"] = chunk["id_site"].map(site_type)
    parts.append(chunk)
clicks = pd.concat(parts, ignore_index=True)
for col in ["code_module", "code_presentation", "concept", "atype"]:
    clicks[col] = clicks[col].astype("category")
print(f"Interactions retenues (jour <= {max(CUTOFFS)}) : {len(clicks):,}")

info    = lire("studentInfo.csv")
regis   = lire("studentRegistration.csv")
assess  = lire("studentAssessment.csv").merge(lire("assessments.csv"), on="id_assessment")
defs    = lire("assessments.csv")

base = info[KEYS + ["final_result"]].merge(regis, on=KEYS, how="left")
base["y"] = base["final_result"].isin(["Fail", "Withdrawn"]).astype(int)


# ------------------------------------------------------------------
# 3. Construction des profils pour un seuil donné
# ------------------------------------------------------------------
def build_profiles(c, delai=0):
    # Population : inscriptions encore actives au seuil
    pop = base[~(base["date_unregistration"] <= c)].copy()

    vle = clicks[clicks["date"] <= c]

    # --- P1 : mono-source brut (une plateforme, sans sémantique) ----
    g = vle.groupby(KEYS, observed=True)
    p1 = pd.DataFrame({
        "total_clicks":  g["sum_click"].sum(),
        "active_days":   g["date"].nunique(),
        "n_resources":   g["id_site"].nunique(),
        "recent_clicks": vle[vle["date"] > c - 14].groupby(KEYS, observed=True)["sum_click"].sum(),
    })

    # --- P2 : mêmes clics, répartis par concept commun --------------
    p2 = vle.pivot_table(index=KEYS, columns="concept", values="sum_click",
                         aggfunc="sum", observed=True)
    p2 = p2.reindex(columns=CONCEPTS).add_prefix("clicks_")

    # --- P1b : témoin, mêmes clics par les 20 types bruts (sans ontologie)
    p1b = vle.pivot_table(index=KEYS, columns="atype", values="sum_click",
                          aggfunc="sum", observed=True)
    p1b = p1b.reindex(columns=ATYPES).add_prefix("type_")

    # --- P3 : + évaluations et inscription (sources ajoutées) -------
    sub = assess[assess["date_submitted"] <= c]
    ga  = sub.groupby(KEYS)
    due = defs[defs["date"] <= c].groupby(["code_module", "code_presentation"]).size() \
                                 .rename("n_due").reset_index()
    sub_note = sub[sub["date_submitted"] + delai <= c]   # note connue delai jours après le dépôt
    p3 = pd.DataFrame({
        "n_submitted": ga.size(),
        "mean_score":  sub_note.groupby(KEYS)["score"].mean(),
        "n_late":      sub[sub["date_submitted"] > sub["date"]].groupby(KEYS).size(),
    })

    df = pop.set_index(KEYS).join(p1).join(p1b).join(p2).join(p3).reset_index()
    df = df.merge(due, on=["code_module", "code_presentation"], how="left")
    df["n_due"] = df["n_due"].fillna(0)
    df["n_submitted"] = df["n_submitted"].fillna(0)
    df["n_missed"] = (df["n_due"] - df["n_submitted"]).clip(lower=0)
    df["mean_score"] = df["mean_score"].fillna(0)          # 0 = aucune note disponible
    df["reg_days_before"] = -df["date_registration"].fillna(df["date_registration"].median())

    eval_feats = ["n_submitted", "mean_score", "n_late", "n_missed"]
    f1  = list(p1.columns)
    f1b = f1 + list(p1b.columns)
    f2  = f1 + list(p2.columns)
    f3a = f2 + eval_feats
    f3b = f2 + ["reg_days_before"]
    f3  = f2 + eval_feats + ["reg_days_before"]
    toutes = list(dict.fromkeys(f1b + f3))      # sans doublons
    df[toutes] = df[toutes].fillna(0)
    f2n = f1b + list(p2.columns)                 # deux niveaux : natifs + concepts
    f3n = f3 + list(p1b.columns)
    return df, {"P2N_natifs_plus_concepts": f2n, "P3N_unifie_plus_natifs": f3n,
                "P1_mono_brut": f1, "P1b_temoin_sans_onto": f1b, "P2_mono_aligne": f2,
                "P3a_P2_plus_evaluations": f3a, "P3b_P2_plus_inscription": f3b,
                "P3_unifie": f3}


# ------------------------------------------------------------------
# 4. Modèles et validation croisée (groupes = étudiants)
# ------------------------------------------------------------------
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score
MODELS = {
    "GradBoost": lambda: HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05,
                                                        class_weight="balanced", random_state=SEED),
    "RegLog": lambda: make_pipeline(StandardScaler(),
                                    LogisticRegression(max_iter=2000, class_weight="balanced")),
    "RandomForest": lambda: RandomForestClassifier(n_estimators=200, min_samples_leaf=5,
                                                   class_weight="balanced", n_jobs=-1,
                                                   random_state=SEED),
}


def out_of_fold(df, feats, make_model, folds):
    proba = np.zeros(len(df))
    fold_auc = []
    for tr, te in folds:
        m = make_model().fit(df.iloc[tr][feats], df.iloc[tr]["y"])
        proba[te] = m.predict_proba(df.iloc[te][feats])[:, 1]
        fold_auc.append(roc_auc_score(df.iloc[te]["y"], proba[te]))
    return proba, fold_auc


def bootstrap_delta(y, pa, pb, ids, rng):
    """IC à 95 % de AUC(pb) - AUC(pa), par rééchantillonnage des ÉTUDIANTS.

    Une même étudiante peut avoir plusieurs inscriptions (plusieurs modules) :
    on tire les étudiants avec remise et on prend toutes leurs lignes.
    """
    uniques = np.unique(ids)
    lignes = {u: np.where(ids == u)[0] for u in uniques}
    deltas = []
    for _ in range(N_BOOTSTRAP):
        tirage = rng.choice(uniques, size=len(uniques), replace=True)
        i = np.concatenate([lignes[u] for u in tirage])
        if y[i].min() == y[i].max():
            continue
        deltas.append(roc_auc_score(y[i], pb[i]) - roc_auc_score(y[i], pa[i]))
    return np.percentile(deltas, [2.5, 97.5])



rows, rng = [], np.random.default_rng(SEED)
COMPAR = [("P1_mono_brut", "P3_unifie"), ("P1b_temoin_sans_onto", "P2_mono_aligne"),
          ("P1b_temoin_sans_onto", "P2N_natifs_plus_concepts"), ("P3_unifie", "P3N_unifie_plus_natifs")]
DELAIS = [0, 7, 14, 21]
for c in CUTOFFS:
    for delai in DELAIS:
        df, profiles = build_profiles(c, delai)
        if delai:   # le délai ne touche que les profils qui contiennent les évaluations
            profiles = {k: v for k, v in profiles.items() if k in ("P1_mono_brut", "P3_unifie")}
        y = df["y"].to_numpy()
        folds = list(StratifiedGroupKFold(N_FOLDS, shuffle=True, random_state=SEED)
                     .split(df, y, groups=df["id_student"]))
        for mname, make_model in MODELS.items():
            probas = {}
            for pname, feats in profiles.items():
                p, fold_auc = out_of_fold(df, feats, make_model, folds)
                probas[pname] = p
                rows.append({"seuil": c, "delai_notes": delai, "modele": mname, "profil": pname,
                             "n_variables": len(feats), "AUC": roc_auc_score(y, p),
                             "AUC_ecart_type_plis": np.std(fold_auc),
                             "AUC_PR": average_precision_score(y, p), "taux_positifs": y.mean(),
                             "F1": f1_score(y, p >= 0.5)})
                print(f"seuil {c:3d} délai {delai:2d} {mname:12s} {pname:28s} AUC {rows[-1]['AUC']:.3f}  AUC-PR {rows[-1]['AUC_PR']:.3f}  F1 {rows[-1]['F1']:.3f}", flush=True)
            for a, b in COMPAR:
                if a in probas and b in probas:
                    lo, hi = bootstrap_delta(y, probas[a], probas[b], df["id_student"].to_numpy(), rng)
                    d = roc_auc_score(y, probas[b]) - roc_auc_score(y, probas[a])
                    rows.append({"seuil": c, "delai_notes": delai, "modele": mname,
                                 "profil": f"Gain {b} vs {a}", "AUC": d, "IC95_bas": lo, "IC95_haut": hi})
                    print(f"   gain {b} vs {a} : {d:+.3f} [{lo:+.3f} ; {hi:+.3f}]", flush=True)
        pd.DataFrame(rows).to_csv(OUT_DIR / "resultats_QR3_complements.csv", index=False, sep=";", decimal=",")
print(f"Résultats écrits dans : {OUT_DIR}")
