"""
15_transfert_modules.py
Transfert entre modules : les concepts communs se transportent-ils mieux que
les types d'activité natifs d'un contexte à l'autre ?

Le script 13 montre que, dans une validation croisée ordinaire, le profil
témoin P1b (clics par les 20 types d'activité natifs) prédit un peu mieux que
P2 (clics par les 5 concepts communs). Mais les types natifs sont propres à
chaque module : tous les modules n'utilisent pas les mêmes. La question est
donc de savoir lequel des deux découpages résiste le mieux quand le modèle est
appliqué à un module qu'il n'a jamais vu.

Protocole (« leave-one-module-out ») :
  - pour chacun des 7 modules, entraînement sur les 6 autres, test sur lui ;
  - les étudiants inscrits au module de test sont retirés de l'entraînement,
    pour qu'aucun étudiant ne figure à la fois dans l'entraînement et le test ;
  - même population, mêmes profils, mêmes modèles et même graine que le script 13.

Comparaison principale, pour chaque profil :
  AUC intra     = AUC sur le module, prédictions de la validation croisée groupée
                  ordinaire (le module figure dans l'entraînement) ;
  AUC transfert = AUC sur le module, modèle entraîné sans ce module ;
  perte         = AUC intra - AUC transfert.
Hypothèse : la perte est plus faible pour P2 que pour P1b.

Sorties (resultats_transfert/) :
  transfert_par_module.csv     AUC intra et transfert par seuil, modèle, profil, module
  transfert_synthese.csv       moyennes sur les modules, pertes, comparaison P2 / P1b
  transfert_gains_IC.csv       différences d'AUC (prédictions hors module regroupées),
                               intervalles de confiance à 95 %
  usage_types_par_module.csv   part des clics de chaque type d'activité, par module
"""
import csv
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

sys.stdout.reconfigure(encoding="utf-8")   # évite les erreurs d'accents sous Windows

BASE    = Path(os.environ.get("MEMOIRE_BASE", str(Path(__file__).resolve().parent.parent)))
OULAD   = BASE / "OULAD"
RULES   = BASE / "alignment_rules.csv"
OUT_DIR = BASE / "resultats_transfert"
OUT_DIR.mkdir(exist_ok=True)

CUTOFFS     = [30, 60, 90, 120]
N_FOLDS     = 5
N_BOOTSTRAP = 500
SEED        = 42
KEYS        = ["code_module", "code_presentation", "id_student"]
PROFILS_ETUDIES = ["P1_mono_brut", "P1b_temoin_sans_onto", "P2_mono_aligne",
                   "P3a_P2_plus_evaluations", "P3_unifie"]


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

vle_def = lire("vle.csv", usecols=["id_site", "activity_type"])
site_type = vle_def.set_index("id_site")["activity_type"]
site_concept = vle_def.assign(concept=vle_def["activity_type"].map(type_to_concept)) \
                      .set_index("id_site")["concept"]
if site_concept.isna().any():
    raise SystemExit("Un activity_type n'a pas de règle dans alignment_rules.csv.")

# ------------------------------------------------------------------
# 2. Lecture de studentVle par morceaux (identique au script 13)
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

# Part des clics de chaque type d'activité dans chaque module (aide à l'interprétation)
usage = clicks.groupby(["code_module", "atype"], observed=False)["sum_click"].sum().unstack(fill_value=0)
usage = usage.reindex(columns=ATYPES, fill_value=0)
(usage.div(usage.sum(axis=1), axis=0) * 100).round(2) \
    .to_csv(OUT_DIR / "usage_types_par_module.csv", sep=";", decimal=",")
absents = {m: [t for t in ATYPES if usage.loc[m, t] == 0] for m in usage.index}
print("Types d'activité absents de chaque module :")
for m, ts in absents.items():
    print(f"  {m} : {len(ts)} absent(s) {ts}")

info    = lire("studentInfo.csv")
regis   = lire("studentRegistration.csv")
assess  = lire("studentAssessment.csv").merge(lire("assessments.csv"), on="id_assessment")
defs    = lire("assessments.csv")

base = info[KEYS + ["final_result"]].merge(regis, on=KEYS, how="left")
base["y"] = base["final_result"].isin(["Fail", "Withdrawn"]).astype(int)


# ------------------------------------------------------------------
# 3. Construction des profils pour un seuil donné (identique au script 13)
# ------------------------------------------------------------------
def build_profiles(c):
    pop = base[~(base["date_unregistration"] <= c)].copy()
    vle = clicks[clicks["date"] <= c]

    g = vle.groupby(KEYS, observed=True)
    p1 = pd.DataFrame({
        "total_clicks":  g["sum_click"].sum(),
        "active_days":   g["date"].nunique(),
        "n_resources":   g["id_site"].nunique(),
        "recent_clicks": vle[vle["date"] > c - 14].groupby(KEYS, observed=True)["sum_click"].sum(),
    })
    p2 = vle.pivot_table(index=KEYS, columns="concept", values="sum_click",
                         aggfunc="sum", observed=True)
    p2 = p2.reindex(columns=CONCEPTS).add_prefix("clicks_")
    p1b = vle.pivot_table(index=KEYS, columns="atype", values="sum_click",
                          aggfunc="sum", observed=True)
    p1b = p1b.reindex(columns=ATYPES).add_prefix("type_")

    sub = assess[assess["date_submitted"] <= c]
    ga  = sub.groupby(KEYS)
    due = defs[defs["date"] <= c].groupby(["code_module", "code_presentation"]).size() \
                                 .rename("n_due").reset_index()
    p3 = pd.DataFrame({
        "n_submitted": ga.size(),
        "mean_score":  ga["score"].mean(),
        "n_late":      sub[sub["date_submitted"] > sub["date"]].groupby(KEYS).size(),
    })

    df = pop.set_index(KEYS).join(p1).join(p1b).join(p2).join(p3).reset_index()
    df = df.merge(due, on=["code_module", "code_presentation"], how="left")
    df["n_due"] = df["n_due"].fillna(0)
    df["n_submitted"] = df["n_submitted"].fillna(0)
    df["n_missed"] = (df["n_due"] - df["n_submitted"]).clip(lower=0)
    df["mean_score"] = df["mean_score"].fillna(0)
    df["reg_days_before"] = -df["date_registration"].fillna(df["date_registration"].median())

    eval_feats = ["n_submitted", "mean_score", "n_late", "n_missed"]
    f1  = list(p1.columns)
    f1b = f1 + list(p1b.columns)
    f2  = f1 + list(p2.columns)
    f3a = f2 + eval_feats
    f3  = f2 + eval_feats + ["reg_days_before"]
    toutes = list(dict.fromkeys(f1b + f3))
    df[toutes] = df[toutes].fillna(0)
    profils = {"P1_mono_brut": f1, "P1b_temoin_sans_onto": f1b, "P2_mono_aligne": f2,
               "P3a_P2_plus_evaluations": f3a, "P3_unifie": f3}
    return df.reset_index(drop=True), {k: profils[k] for k in PROFILS_ETUDIES}


MODELS = {
    "RegLog": lambda: make_pipeline(StandardScaler(),
                                    LogisticRegression(max_iter=2000, class_weight="balanced")),
    "RandomForest": lambda: RandomForestClassifier(n_estimators=200, min_samples_leaf=5,
                                                   class_weight="balanced", n_jobs=-1,
                                                   random_state=SEED),
}


def auc_ou_nan(y, p):
    return roc_auc_score(y, p) if len(set(y)) == 2 else np.nan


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


# ------------------------------------------------------------------
# 4. Validation intra (comme le script 13) et transfert entre modules
# ------------------------------------------------------------------
par_module, gains, rng = [], [], np.random.default_rng(SEED)

for c in CUTOFFS:
    df, profiles = build_profiles(c)
    y = df["y"].to_numpy()
    modules = sorted(df["code_module"].astype(str).unique())
    mod = df["code_module"].astype(str).to_numpy()
    print(f"\n=== Seuil {c} jours : {len(df):,} inscriptions, {len(modules)} modules ===")

    folds = list(StratifiedGroupKFold(N_FOLDS, shuffle=True, random_state=SEED)
                 .split(df, y, groups=df["id_student"]))

    for mname, make_model in MODELS.items():
        p_intra, p_transf = {}, {}
        for pname, feats in profiles.items():
            X = df[feats]
            # (a) intra : validation croisée groupée ordinaire
            pi = np.zeros(len(df))
            for tr, te in folds:
                pi[te] = make_model().fit(X.iloc[tr], y[tr]).predict_proba(X.iloc[te])[:, 1]
            # (b) transfert : un module laissé de côté à chaque fois
            pt = np.full(len(df), np.nan)
            for m in modules:
                te = np.where(mod == m)[0]
                etu_test = set(df.loc[te, "id_student"])
                tr = np.where((mod != m) & ~df["id_student"].isin(etu_test).to_numpy())[0]
                pt[te] = make_model().fit(X.iloc[tr], y[tr]).predict_proba(X.iloc[te])[:, 1]
            p_intra[pname], p_transf[pname] = pi, pt
            for m in modules:
                idx = mod == m
                a_i, a_t = auc_ou_nan(y[idx], pi[idx]), auc_ou_nan(y[idx], pt[idx])
                par_module.append({"seuil": c, "modele": mname, "profil": pname, "module": m,
                                   "AUC_intra": a_i, "AUC_transfert": a_t, "perte": a_i - a_t})

        # Différences d'AUC sur l'ensemble des prédictions hors module
        for a, b in [("P1b_temoin_sans_onto", "P2_mono_aligne"),
                     ("P1_mono_brut", "P2_mono_aligne"),
                     ("P1_mono_brut", "P3_unifie")]:
            for nom, pr in [("intra", p_intra), ("transfert", p_transf)]:
                lo, hi = bootstrap_delta(y, pr[a], pr[b], df["id_student"].to_numpy(), rng)
                gains.append({"seuil": c, "modele": mname, "validation": nom,
                              "comparaison": f"{b} - {a}",
                              "dAUC": roc_auc_score(y, pr[b]) - roc_auc_score(y, pr[a]),
                              "IC95_bas": lo, "IC95_haut": hi})

        # Affichage
        t = pd.DataFrame([r for r in par_module if r["seuil"] == c and r["modele"] == mname])
        moy = t.groupby("profil")[["AUC_intra", "AUC_transfert", "perte"]].mean()
        print(f"  {mname}")
        for pname in profiles:
            r = moy.loc[pname]
            print(f"    {pname:26s} intra {r['AUC_intra']:.3f}  transfert {r['AUC_transfert']:.3f}"
                  f"  perte {r['perte']:+.3f}")
        piv = t.pivot(index="module", columns="profil", values="AUC_transfert")
        n_mieux = int((piv["P2_mono_aligne"] > piv["P1b_temoin_sans_onto"]).sum())
        print(f"    P2 transfère mieux que P1b dans {n_mieux} module(s) sur {len(piv)}")

# ------------------------------------------------------------------
# 5. Synthèse
# ------------------------------------------------------------------
pm = pd.DataFrame(par_module)
pm.to_csv(OUT_DIR / "transfert_par_module.csv", index=False, sep=";", decimal=",")
pd.DataFrame(gains).to_csv(OUT_DIR / "transfert_gains_IC.csv", index=False, sep=";", decimal=",")

synth = pm.groupby(["seuil", "modele", "profil"])[["AUC_intra", "AUC_transfert", "perte"]] \
          .mean().reset_index()
lignes = []
for (c, m), t in pm.groupby(["seuil", "modele"]):
    piv_t = t.pivot(index="module", columns="profil", values="AUC_transfert")
    piv_p = t.pivot(index="module", columns="profil", values="perte")
    d = piv_t["P2_mono_aligne"] - piv_t["P1b_temoin_sans_onto"]
    lignes.append({"seuil": c, "modele": m,
                   "P2_moins_P1b_transfert_moyenne": d.mean(),
                   "modules_P2_meilleur": int((d > 0).sum()), "n_modules": int(d.notna().sum()),
                   "perte_P1b_moyenne": piv_p["P1b_temoin_sans_onto"].mean(),
                   "perte_P2_moyenne": piv_p["P2_mono_aligne"].mean()})
synth.to_csv(OUT_DIR / "transfert_synthese.csv", index=False, sep=";", decimal=",")
pd.DataFrame(lignes).to_csv(OUT_DIR / "transfert_P2_vs_P1b.csv", index=False, sep=";", decimal=",")
print("\nComparaison P2 / P1b en transfert :")
print(pd.DataFrame(lignes).round(3).to_string(index=False))
print(f"\nRésultats écrits dans : {OUT_DIR}")