"""
16_jowilder_profils.py
Le même profil, appliqué à la seconde plateforme.

Les profils prédictifs du chapitre 7 n'ont été construits que pour OULAD.
Ce script construit, pour les sessions de Jo Wilder, des profils de même
structure, à partir du MÊME fichier de règles d'alignement, et mesure leur
valeur pour prédire les réponses aux questions de compréhension du jeu.

Il répond à deux questions :
  1. L'alignement couvre-t-il l'ensemble du jeu de données, et pas seulement
     les cinq sessions de l'échantillon de démonstration ?
  2. Les constats faits sur OULAD se retrouvent-ils sur une plateforme de
     nature différente : coût de l'abstraction (J2 contre J1b), apport des
     évaluations (J3 contre J2) ?

Tâche : pour chaque session et chacune des 18 questions, prédire une réponse
fausse (classe positive, comme l'échec sur OULAD), à partir des seules traces
antérieures à la question. Les questions 1 à 3 suivent les niveaux 0 à 4,
les questions 4 à 13 les niveaux 5 à 12, les questions 14 à 18 les niveaux
13 à 22 : les variables d'une question ne portent que sur les groupes de
niveaux qui la précèdent (aucune fuite d'information).

Profils comparés (tous incluent l'identifiant de la question, car la
difficulté varie beaucoup d'une question à l'autre) :
  J0  question seule              : identifiant de la question
  J1  mono-source brut            : J0 + volume d'activité (événements, durée,
                                    salles distinctes, événements récents)
  J1b témoin sans ontologie       : J1 + événements par couple natif (event_name, name)
  J2  aligné                      : J1 + événements par concept commun
  J2c concepts partagés seulement : J1 + les concepts présents dans OULAD ET Jo Wilder
  J3  + évaluations antérieures   : J2 + taux de réponses justes aux questions
                                    déjà posées (aucune pour les questions 1 à 3 :
                                    contrôle naturel, comme le module GGG)

Sorties (resultats_jowilder/) :
  couverture_alignement.csv    événements par couple, règle appliquée ou non
  resultats_jowilder.csv       AUC, écart type entre plis, F1, par modèle et profil
  resultats_jowilder_par_groupe.csv  AUC par groupe de questions (1-3, 4-13, 14-18)
  gains_jowilder.csv           différences d'AUC et IC à 95 % (rééchantillonnage
                               par session)
"""
import csv
import os
import sys
import time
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

BASE      = Path(os.environ.get("MEMOIRE_BASE", str(Path(__file__).resolve().parent.parent)))


def _jowilder() -> Path:
    """Le dossier Jo Wilder, quelle que soit la casse (JOWILDER, JoWilder…)."""
    for d in sorted(BASE.iterdir()) if BASE.exists() else []:
        if d.is_dir() and d.name.lower() == "jowilder":
            return d
    return BASE / "JOWILDER"


def _csv(dossier: Path, nom: str) -> Path:
    """Gère l'archive Kaggle décompressée en JOWILDER/train.csv/train.csv."""
    return dossier / nom / nom if (dossier / nom).is_dir() else dossier / nom


JOWILDER  = _jowilder()                        # dossier des fichiers Jo Wilder
EVENTS    = _csv(JOWILDER, "train.csv")        # traces de jeu (une ligne par action)
LABELS    = _csv(JOWILDER, "train_labels.csv") # réponses justes ou fausses aux 18 questions
RULES     = BASE / "alignment_rules.csv"
OUT_DIR   = BASE / "resultats_jowilder"
OUT_DIR.mkdir(exist_ok=True)

N_FOLDS      = 5
N_BOOTSTRAP  = 500
SEED         = 42
MAX_SESSIONS = None   # None = toutes ; mettre par exemple 3000 pour un premier essai rapide
CHUNK        = 2_000_000

GROUPES   = ["0-4", "5-12", "13-22"]                     # groupes de niveaux, dans l'ordre
QUESTIONS = {1: range(1, 4), 2: range(4, 14), 3: range(14, 19)}  # questions après chaque groupe
DERNIER_NIVEAU = {"0-4": 4, "5-12": 12, "13-22": 22}

# ------------------------------------------------------------------
# 0. Vérification des fichiers
# ------------------------------------------------------------------
for p in (EVENTS, LABELS, RULES):
    if not p.exists():
        contenu = sorted(x.name for x in p.parent.iterdir()) if p.parent.exists() else "dossier absent"
        raise SystemExit(f"Fichier introuvable : {p}\nContenu de {p.parent} : {contenu}\n"
                         "Adaptez JOWILDER, EVENTS ou LABELS en haut du script.")

# ------------------------------------------------------------------
# 1. Règles d'alignement Jo Wilder : (event_name, name) -> concept commun
# ------------------------------------------------------------------
with open(RULES, encoding="utf-8") as f:
    regles = list(csv.DictReader(f, delimiter=";"))
couple_to_concept = {(r["valeur"], r["name"]): r["concept_commun"]
                     for r in regles if r["source"] == "JoWilder" and r["champ"] == "event_name"}
CONCEPTS_JW = sorted(set(couple_to_concept.values()))
CONCEPTS_OULAD = {r["concept_commun"] for r in regles
                  if r["source"] == "OULAD" and r["champ"] == "activity_type"}
PARTAGES = sorted(set(CONCEPTS_JW) & CONCEPTS_OULAD)
print(f"Concepts Jo Wilder : {CONCEPTS_JW}")
print(f"Concepts partagés avec les clics OULAD : {PARTAGES}")

# ------------------------------------------------------------------
# 2. Lecture des traces par morceaux et agrégation par (session, groupe)
# ------------------------------------------------------------------
colonnes = pd.read_csv(EVENTS, nrows=0).columns
requises = {"session_id", "elapsed_time", "event_name", "name", "level", "level_group"}
if not requises <= set(colonnes):
    raise SystemExit(f"Colonnes manquantes dans {EVENTS.name} : {requises - set(colonnes)}")
avec_salle = "room_fqid" in colonnes
usecols = sorted(requises | ({"room_fqid"} if avec_salle else set()))

print("Lecture des traces de jeu (plusieurs minutes pour le fichier complet)...")
t0 = time.time()
morceaux, salles, couples_vus = [], [], []
sessions_gardees = None
for chunk in pd.read_csv(EVENTS, usecols=usecols, chunksize=CHUNK,
                         dtype={"session_id": "int64", "event_name": "category",
                                "name": "category", "level_group": "category",
                                "level": "int16", "elapsed_time": "float64"}):
    if MAX_SESSIONS is not None:
        if sessions_gardees is None:
            sessions_gardees = set()
        nouvelles = [s for s in chunk["session_id"].unique() if s not in sessions_gardees]
        place = MAX_SESSIONS - len(sessions_gardees)
        sessions_gardees.update(nouvelles[:max(place, 0)])
        chunk = chunk[chunk["session_id"].isin(sessions_gardees)]
        if chunk.empty:
            break
    chunk["event_name"] = chunk["event_name"].astype(str)
    chunk["name"] = chunk["name"].astype(str).replace({"nan": ""})
    chunk["couple"] = chunk["event_name"] + " / " + chunk["name"]
    chunk["concept"] = [couple_to_concept.get(k, "NON_ALIGNE")
                        for k in zip(chunk["event_name"], chunk["name"])]
    chunk["level_group"] = chunk["level_group"].astype(str)
    chunk["recent"] = chunk["level"] == chunk["level_group"].map(DERNIER_NIVEAU)
    k = ["session_id", "level_group"]
    agg = chunk.groupby(k).agg(n_events=("event_name", "size"),
                               t_min=("elapsed_time", "min"), t_max=("elapsed_time", "max"),
                               recent_events=("recent", "sum"))
    par_concept = chunk.pivot_table(index=k, columns="concept", values="level",
                                    aggfunc="size", fill_value=0).add_prefix("concept_")
    par_couple = chunk.pivot_table(index=k, columns="couple", values="level",
                                   aggfunc="size", fill_value=0).add_prefix("couple_")
    morceaux.append(agg.join(par_concept).join(par_couple))
    couples_vus.append(chunk.groupby(["event_name", "name"]).size())
    if avec_salle:
        salles.append(chunk[k + ["room_fqid"]].drop_duplicates())
    print(f"  {sum(len(m) for m in morceaux):,} agrégats (session, groupe) — {time.time() - t0:.0f} s")

# Recombinaison : une session peut être coupée entre deux morceaux
tout = pd.concat(morceaux).fillna(0)
somme = [c for c in tout.columns if c not in ("t_min", "t_max")]
agg = tout.groupby(level=[0, 1])[somme].sum()
agg["t_min"] = tout.groupby(level=[0, 1])["t_min"].min()
agg["t_max"] = tout.groupby(level=[0, 1])["t_max"].max()

# ------------------------------------------------------------------
# 3. Couverture de l'alignement sur le jeu de données complet
# ------------------------------------------------------------------
cv = pd.concat(couples_vus).groupby(level=[0, 1]).sum().rename("evenements").reset_index()
cv["concept"] = [couple_to_concept.get(k, "") for k in zip(cv["event_name"], cv["name"])]
cv["regle"] = np.where(cv["concept"] != "", "oui", "non")
cv = cv.sort_values("evenements", ascending=False)
cv.to_csv(OUT_DIR / "couverture_alignement.csv", index=False, sep=";")
total = cv["evenements"].sum()
couvert = cv.loc[cv["regle"] == "oui", "evenements"].sum()
print(f"\nCouverture : {couvert:,} événements alignés sur {total:,} "
      f"({100 * couvert / total:.2f} %), {int((cv['regle'] == 'non').sum())} couple(s) sans règle")
for _, r in cv[cv["regle"] == "non"].iterrows():
    print(f"  sans règle : {r['event_name']} / {r['name']} ({r['evenements']:,} événements)")

# ------------------------------------------------------------------
# 4. Variables cumulées avant chaque groupe de questions
# ------------------------------------------------------------------
col_concepts = [f"concept_{c}" for c in CONCEPTS_JW]
col_couples = sorted(c for c in agg.columns if c.startswith("couple_"))
for c in col_concepts:
    if c not in agg.columns:
        agg[c] = 0

etapes = []
for g, qs in QUESTIONS.items():
    groupes = GROUPES[:g]
    sel = agg[agg.index.get_level_values(1).isin(groupes)]
    cumul = sel[["n_events", "recent_events"] + col_concepts + col_couples] \
        .groupby(level=0).sum()
    # les événements « récents » sont ceux du dernier niveau du dernier groupe joué
    dernier = agg.xs(GROUPES[g - 1], level=1, drop_level=True) if GROUPES[g - 1] in \
        agg.index.get_level_values(1) else None
    cumul["recent_events"] = dernier["recent_events"].reindex(cumul.index).fillna(0) \
        if dernier is not None else 0
    t = sel.groupby(level=0).agg(t_min=("t_min", "min"), t_max=("t_max", "max"))
    cumul["duration_s"] = (t["t_max"] - t["t_min"]) / 1000
    if avec_salle:
        s = pd.concat(salles)
        s = s[s["level_group"].isin(groupes)].drop_duplicates(["session_id", "room_fqid"])
        cumul["n_rooms"] = s.groupby("session_id").size().reindex(cumul.index).fillna(0)
    else:
        cumul["n_rooms"] = 0
    cumul["etape"] = g
    etapes.append(cumul.reset_index().rename(columns={"index": "session_id"}))
feat = pd.concat(etapes, ignore_index=True)
# durée : valeurs aberrantes (sessions laissées ouvertes) tronquées au 99e centile
feat["duration_s"] = feat["duration_s"].clip(upper=feat["duration_s"].quantile(0.99))

# ------------------------------------------------------------------
# 5. Réponses aux questions et réponses antérieures
# ------------------------------------------------------------------
lab = pd.read_csv(LABELS)
lab[["session_id", "q"]] = lab["session_id"].astype(str).str.extract(r"^(\d+)_q(\d+)$")
lab = lab.dropna(subset=["session_id", "q"])
lab["session_id"] = lab["session_id"].astype("int64")
lab["q"] = lab["q"].astype(int)
lab["etape"] = lab["q"].map({q: g for g, qs in QUESTIONS.items() for q in qs})
lab["y"] = (lab["correct"] == 0).astype(int)        # classe positive : réponse fausse

# taux de réponses justes aux questions des étapes précédentes (connues avant la question)
prev = []
for g in QUESTIONS:
    avant = lab[lab["etape"] < g].groupby("session_id")["correct"].agg(["mean", "size"])
    avant = avant.rename(columns={"mean": "prev_correct_rate", "size": "n_prev_questions"})
    avant["etape"] = g
    prev.append(avant.reset_index())
prev = pd.concat(prev, ignore_index=True)

df = lab.merge(feat, on=["session_id", "etape"], how="inner") \
        .merge(prev, on=["session_id", "etape"], how="left")
df["prev_correct_rate"] = df["prev_correct_rate"].fillna(0)
df["n_prev_questions"] = df["n_prev_questions"].fillna(0)
q_dummies = pd.get_dummies(df["q"], prefix="q").astype(int)
df = pd.concat([df, q_dummies], axis=1).reset_index(drop=True)
print(f"\nLignes (session, question) : {len(df):,} — {df['session_id'].nunique():,} sessions — "
      f"{df['y'].mean():.1%} de réponses fausses")

f0  = list(q_dummies.columns)
f1  = f0 + ["n_events", "duration_s", "n_rooms", "recent_events"]
f1b = f1 + col_couples
f2  = f1 + col_concepts
f2c = f1 + [f"concept_{c}" for c in PARTAGES]
f3  = f2 + ["prev_correct_rate", "n_prev_questions"]
profiles = {"J0_question_seule": f0, "J1_mono_brut": f1, "J1b_temoin_sans_onto": f1b,
            "J2_aligne": f2, "J2c_concepts_partages": f2c, "J3_plus_evaluations": f3}
for k, v in profiles.items():
    print(f"  {k:24s} {len(v)} variables")

# ------------------------------------------------------------------
# 6. Modèles, validation croisée groupée par session, intervalles de confiance
# ------------------------------------------------------------------
MODELS = {
    "RegLog": lambda: make_pipeline(StandardScaler(),
                                    LogisticRegression(max_iter=2000, class_weight="balanced")),
    "RandomForest": lambda: RandomForestClassifier(n_estimators=200, min_samples_leaf=5,
                                                   class_weight="balanced", n_jobs=-1,
                                                   random_state=SEED),
}

y = df["y"].to_numpy()
sess = df["session_id"].to_numpy()
etape = df["etape"].to_numpy()
folds = list(StratifiedGroupKFold(N_FOLDS, shuffle=True, random_state=SEED)
             .split(df, y, groups=sess))

# Rééchantillonnage par session : les 18 réponses d'un même élève ne sont pas
# indépendantes, on tire donc des sessions et non des lignes. Chaque tirage est
# représenté par un poids par ligne (nombre de fois où sa session est tirée), et
# l'AUC pondérée est calculée en temps linéaire sur des prédictions triées une fois.
uniq, inv = np.unique(sess, return_inverse=True)


def preparer(p):
    ordre = np.argsort(p, kind="mergesort")
    ps = p[ordre]
    debuts = np.flatnonzero(np.r_[True, ps[1:] != ps[:-1]])   # groupes d'ex aequo
    return ordre, debuts


def auc_ponderee(prep, w):
    ordre, debuts = prep
    ys, ws = y[ordre], w[ordre]
    wp = np.add.reduceat(ws * ys, debuts)
    wn = np.add.reduceat(ws * (1 - ys), debuts)
    neg_dessous = np.cumsum(wn) - wn
    return float(np.sum(wp * (neg_dessous + 0.5 * wn)) / (wp.sum() * wn.sum()))


def bootstrap_delta(pa, pb, rng):
    prep_a, prep_b, deltas = preparer(pa), preparer(pb), []
    for _ in range(N_BOOTSTRAP):
        w = np.bincount(rng.integers(0, len(uniq), len(uniq)), minlength=len(uniq))[inv] \
            .astype(float)
        if (w * y).sum() == 0 or (w * (1 - y)).sum() == 0:
            continue
        deltas.append(auc_ponderee(prep_b, w) - auc_ponderee(prep_a, w))
    return np.percentile(deltas, [2.5, 97.5])


rows, par_groupe, gains, rng = [], [], [], np.random.default_rng(SEED)
for mname, make_model in MODELS.items():
    probas = {}
    for pname, feats in profiles.items():
        t1 = time.time()
        X = df[feats]
        p, fold_auc = np.zeros(len(df)), []
        for tr, te in folds:
            p[te] = make_model().fit(X.iloc[tr], y[tr]).predict_proba(X.iloc[te])[:, 1]
            fold_auc.append(roc_auc_score(y[te], p[te]))
        probas[pname] = p
        rows.append({"modele": mname, "profil": pname, "n_variables": len(feats),
                     "AUC": roc_auc_score(y, p), "AUC_ecart_type_plis": np.std(fold_auc),
                     "F1": f1_score(y, p >= 0.5)})
        for g, qs in QUESTIONS.items():
            idx = etape == g
            par_groupe.append({"modele": mname, "profil": pname,
                               "questions": f"{min(qs)}-{max(qs)}",
                               "AUC": roc_auc_score(y[idx], p[idx])})
        print(f"  {mname:12s} {pname:24s} AUC = {rows[-1]['AUC']:.3f} "
              f"(+/- {rows[-1]['AUC_ecart_type_plis']:.3f})  F1 = {rows[-1]['F1']:.3f}  "
              f"[{time.time() - t1:.0f} s]")

    for a, b in [("J0_question_seule", "J1_mono_brut"),            # apport des traces
                 ("J1_mono_brut", "J2_aligne"),                    # découpage ontologique
                 ("J1b_temoin_sans_onto", "J2_aligne"),            # ontologie vs couples natifs
                 ("J2c_concepts_partages", "J2_aligne"),           # concepts propres au jeu
                 ("J2_aligne", "J3_plus_evaluations")]:            # apport des évaluations
        lo, hi = bootstrap_delta(probas[a], probas[b], rng)
        d = roc_auc_score(y, probas[b]) - roc_auc_score(y, probas[a])
        gains.append({"modele": mname, "comparaison": f"{b} - {a}", "dAUC": d,
                      "IC95_bas": lo, "IC95_haut": hi})
        print(f"  {mname:12s} {b} - {a} : dAUC = {d:+.3f} [{lo:+.3f} ; {hi:+.3f}]")

    # contrôle naturel : questions 1 à 3, aucune évaluation antérieure
    idx = etape == 1
    d1 = roc_auc_score(y[idx], probas["J3_plus_evaluations"][idx]) - \
        roc_auc_score(y[idx], probas["J2_aligne"][idx])
    print(f"  {mname:12s} contrôle naturel, questions 1-3 : J3 - J2 = {d1:+.3f} (attendu : proche de 0)")

pd.DataFrame(rows).to_csv(OUT_DIR / "resultats_jowilder.csv", index=False, sep=";", decimal=",")
pd.DataFrame(par_groupe).to_csv(OUT_DIR / "resultats_jowilder_par_groupe.csv",
                                index=False, sep=";", decimal=",")
pd.DataFrame(gains).to_csv(OUT_DIR / "gains_jowilder.csv", index=False, sep=";", decimal=",")
print(f"\nRésultats écrits dans : {OUT_DIR}")
