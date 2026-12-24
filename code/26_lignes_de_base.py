"""26_lignes_de_base.py (option B, item 1) : la médiation comparée à deux lignes de base.

Trois représentations des mêmes déclarations :
  B0  union xAPI brute   : l'analyste regroupe les déclarations par VERBE, seul champ sémantique commun du standard.
                           Pour ne pas défavoriser B0, chaque verbe reçoit le concept le plus fréquent parmi ses
                           déclarations (choix « oracle », la meilleure correspondance possible au niveau du verbe).
                           Pas de modèle d'identité : un acteur xAPI = un apprenant.
  B1  normalisation à la collecte : chaque déclaration est réécrite vers un concept commun dès la collecte
                           (comme un profil xAPI imposé) ; le vocabulaire natif et la règle ne sont pas conservés.
  M   médiation (ce travail) : double typage, vocabulaire natif, règles typées et justifiées, identité à trois niveaux.

Référence : la classification par les règles expertes. La comparaison B0 / M mesure donc ce que perd un alignement
au niveau du verbe par rapport à un alignement au niveau du couple (verbe, type) ; elle ne prouve pas que les règles
sont justes (c'est l'objet de l'accord inter-annotateurs). La question d'identité, elle, a une référence indépendante :
le registre des comptes de l'expérience réelle.
"""
import os, sys
from pathlib import Path
import pandas as pd, numpy as np, rdflib
from sklearn.metrics import f1_score
BASE = Path(os.environ.get("MEMOIRE_BASE", str(Path(__file__).resolve().parent.parent)))
L = "http://memoire-hayfa.org/learner-ontology#"
out = []

def oracle_par_verbe(df):
    # carte apprise sur les déclarations couvertes par une règle (B0 ignore qu'une déclaration est « sans règle »)
    conn = df[df["concept"].notna() & (df["concept"] != "SansRegle")]
    m = conn.groupby("verbe")["concept"].agg(lambda s: s.value_counts().idxmax())
    return df["verbe"].map(m), m

def evaluer(nom, df):
    """df : une ligne par déclaration ; colonnes plateforme, acteur, personne, verbe, type, concept (expert)."""
    b0, carte = oracle_par_verbe(df)
    ok = df["concept"].notna() & (df["concept"] != "SansRegle")
    res = {"jeu": nom, "declarations": len(df)}
    # CQ1 : classement de chaque déclaration dans un concept commun (requête S1)
    res["CQ1_exactitude_B0"] = (b0[ok] == df.loc[ok, "concept"]).mean()
    res["CQ1_F1macro_B0"] = f1_score(df.loc[ok, "concept"], b0[ok], average="macro")
    res["CQ1_exactitude_B1_M"] = 1.0
    # CQ2 : part de chaque concept par plateforme ; plus grand écart absolu (points de %)
    def parts(col, garde):
        x = df[garde].assign(c=col[garde]); x = x[x["c"] != "HorsPerimetre"]
        return x.groupby("plateforme")["c"].value_counts(normalize=True).unstack(fill_value=0)
    # référence : déclarations alignées ; B0 : toutes celles qu'il classe (y compris celles sans règle)
    ref, p0 = parts(df["concept"], ok), parts(b0, b0.notna())
    res["CQ2_detail"] = "; ".join(f"{pl} {c} : réf {ref.loc[pl].get(c,0)*100:.1f} % / B0 {p0.loc[pl].get(c,0)*100:.1f} %"
                                  for pl in ref.index for c in ["AssessmentEvent", "ContentInteractionEvent", "ResourceConsultationEvent", "NavigationEvent"])
    p0 = p0.reindex(index=ref.index, columns=ref.columns.union(p0.columns), fill_value=0)
    ref = ref.reindex(columns=p0.columns, fill_value=0)
    res["CQ2_ecart_max_parts_B0_pts"] = float((ref - p0).abs().max().max() * 100)
    # erreurs de B0 les plus lourdes : verbes qui recouvrent plusieurs concepts
    poly = df[ok].groupby("verbe")["concept"].nunique()
    res["verbes_polysemiques"] = ", ".join(f"{v} ({n})" for v, n in poly[poly > 1].items())
    out.append(res)
    return res, carte

# ---------- Jeu 1 : échantillons OULAD + Jo Wilder (graphe unifié v5, 11 761 déclarations) ----------
g = rdflib.Graph().parse(BASE / "unified_profiles_v5.ttl")
q = f"""PREFIX : <{L}> SELECT ?e ?pn ?v ?n ?c ?l WHERE {{ ?e :hasPlatform/:platformName ?pn ; :sourceVerb ?v ; a ?c ; :hasLearner ?l .
        FILTER(?c != :LearningEvent) OPTIONAL {{ ?e :sourceName ?n }} }}"""
rows = [[str(x).split("#")[-1] if x is not None else None for x in r] for r in g.query(q)]
d1 = pd.DataFrame(rows, columns=["e", "plateforme", "verbe", "type", "concept", "personne"])
d1 = d1[d1["concept"].str.endswith("Event")]
print(f"Jeu 1 : {len(d1)} déclarations")
r1, c1 = evaluer("OULAD + Jo Wilder (échantillons)", d1)

# ---------- Jeu 2 : expérience réelle Moodle + Chamilo (déclarations de la participante) ----------
d2 = pd.read_csv(BASE / "reel" / "traces_normalisees.csv", sep=";")
d2 = d2[d2["personne"].notna()].rename(columns={"verbe": "verbe", "compte": "acteur"})
d2["concept"] = d2["concept"].where(d2["statut"] == "aligné",
                                    d2["statut"].map({"hors périmètre": "HorsPerimetre", "sans règle": "SansRegle"}))
print(f"Jeu 2 : {len(d2)} déclarations de la participante")
r2, c2 = evaluer("Moodle + Chamilo (expérience réelle)", d2)
# CQ3 identité : retrouver toutes les traces de la participante (référence : registre des comptes)
tot = len(d2[d2["statut"] == "aligné"])
par_acteur = d2[d2["statut"] == "aligné"].groupby("acteur").size()
r2["CQ3_rappel_B0_B1_meilleur_acteur"] = par_acteur.max() / tot
r2["CQ3_rappel_M"] = 1.0
# CQ7 déclarations sans règle : B0 les classe d'office avec leur verbe
sr = d2[d2["statut"] == "sans règle"]
r2["CQ7_sans_regle"] = len(sr)
r2["CQ7_classees_d_office_par_B0"] = ", ".join(f"{v}/{t} -> {c2.get(v)} ({n})" for (v, t), n in sr.groupby(["verbe", "type"]).size().items())

# ---------- Questions qualitatives : que peut-on demander à chaque représentation ? ----------
cq = pd.DataFrame([
 ("CQ1", "S1", "Répartition des événements par concept commun, toutes plateformes", "partiel (verbe)", "oui", "oui"),
 ("CQ2", "S1", "Comparer la part d'une activité (ex. évaluations) entre plateformes", "partiel (verbe)", "oui", "oui"),
 ("CQ3", "S4", "Toutes les traces d'une personne, toutes plateformes", "non (un acteur = un apprenant)", "non", "oui"),
 ("CQ4", "S3", "Pour un événement : vocabulaire d'origine, règle appliquée, justification", "verbe seul", "non", "oui"),
 ("CQ5", "S2", "Analyse fine propre à une plateforme (clics par type d'activité natif OULAD)", "non (OULAD : un seul verbe)", "non", "oui"),
 ("CQ6", "S3", "Lister les correspondances partielles ou spécifiques (où la comparaison est fragile)", "non", "non", "oui"),
 ("CQ7", "S3", "Repérer les déclarations qu'aucune règle ne couvre", "non (classées d'office)", "selon le profil", "oui"),
], columns=["question", "scenario", "intitule", "B0_union_xapi", "B1_normalisation", "M_mediation"])

D = BASE / "resultats_lignes_de_base"; D.mkdir(exist_ok=True)
pd.DataFrame(out).T.to_csv(D / "mesures.csv", sep=";", header=False)
cq.to_csv(D / "questions_competence.csv", sep=";", index=False)
pd.Series(c1).to_csv(D / "carte_oracle_verbe_jeu1.csv", sep=";"); pd.Series(c2).to_csv(D / "carte_oracle_verbe_jeu2.csv", sep=";")
for r in out:
    print("\n" + "\n".join(f"  {k} : {v:.3f}" if isinstance(v, float) else f"  {k} : {v}" for k, v in r.items()))
print("\n", cq.to_string(index=False))
