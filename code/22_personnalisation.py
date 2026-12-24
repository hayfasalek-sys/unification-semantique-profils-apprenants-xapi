"""
22_personnalisation.py
Personnalisation et recommandation de contenus : profils séparés contre profil unifié.

Pour chaque apprenant présent sur plusieurs plateformes, la même méthode de
personnalisation (personnalisation.py) est appliquée deux fois :
  - sur le profil d'une seule plateforme (OULAD), comme le ferait un système isolé ;
  - sur le profil unifié, qui réunit toutes ses traces.
Le script compte ce que l'unification change :
  - recommandations évitées : un écart visible sur OULAD seul, alors que l'apprenant
    pratique déjà cette activité sur une autre plateforme ;
  - recommandations nouvelles : un écart que seul le profil global fait apparaître ;
  - alertes sur les scores, avec ou sans les évaluations des autres plateformes ;
  - contenus proposés : sur combien de plateformes une recommandation devient réalisable.

Entrée (BASE) : resultats_fusion/unified_profiles_3_sources.ttl (script 19), sinon
unified_profiles_v5.ttl ; alignment_rules.csv et alignment_rules_mobile.csv.
Sorties (BASE/resultats_personnalisation/) :
  personnalisation_par_apprenant.csv, recommandations_contenus.csv,
  rapport_personnalisation.md

Données mobiles simulées : les chiffres montrent ce que le mécanisme change, pas
l'effet d'une personnalisation réelle sur l'apprentissage, qui demanderait une
expérimentation avec des apprenants.
"""
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
from rdflib import RDF, Graph, Namespace

import commun  # noqa: F401  (lit le fichier .env)
import personnalisation as pz

sys.stdout.reconfigure(encoding="utf-8")

BASE = commun.BASE
ICI = Path(__file__).resolve().parent
O = Namespace("http://memoire-hayfa.org/learner-ontology#")
OUT = BASE / "resultats_personnalisation"
PLATEFORME_SEULE = "Moodle-OULAD"


def local(x) -> str:
    s = str(x)
    return s.rsplit("#", 1)[-1] if "#" in s else s


def charger() -> Graph:
    for f in (BASE / "resultats_fusion" / "unified_profiles_3_sources.ttl",
              BASE / "unified_profiles_v5.ttl"):
        if f.exists():
            print(f"Lecture de {f.name}…")
            g = Graph()
            g.parse(f, format="turtle")
            print(f"  {len(g):,} triplets".replace(",", " "))
            return g
    raise SystemExit("Graphe introuvable : lancez d'abord les scripts 11b et 19.")


def tables(g: Graph):
    """Les quatre tables de personnalisation.py, lues directement dans le graphe."""
    nom_plat = {p: str(n) for p, n in g.subject_objects(O.platformName)}
    concepts = {O[c]: c for c in pz.CONCEPTS}
    comptes, scores, activites = Counter(), [], Counter()
    for e in set(g.subjects(RDF.type, O.LearningEvent)):
        l = g.value(e, O.hasLearner)
        p = nom_plat.get(g.value(e, O.hasPlatform))
        if l is None or p is None:
            continue
        cs = [concepts[t] for t in g.objects(e, RDF.type) if t in concepts]
        if not cs:
            continue
        c, ln = cs[0], local(l)
        comptes[(ln, p, c)] += 1
        a = g.value(e, O.hasActivity)
        if a is not None:
            activites[(ln, p, c, str(a))] += 1
        if c == "AssessmentEvent":
            s = g.value(e, O.score)
            ss = g.value(e, O.scoreScaled)
            ok = g.value(e, O.success)
            val = (float(s) / 100 if s is not None else float(ss) if ss is not None
                   else (1.0 if ok.toPython() else 0.0) if ok is not None else None)
            if val is not None:
                scores.append((ln, p, val))
    comptes = pd.DataFrame([(*k, v) for k, v in comptes.items()],
                           columns=["apprenant", "plateforme", "concept", "nb"])
    activites = pd.DataFrame([(*k, v) for k, v in activites.items()],
                             columns=["apprenant", "plateforme", "concept", "activite", "nb"])
    scores = pd.DataFrame(scores, columns=["apprenant", "plateforme", "score"])
    resultats = pd.DataFrame([(local(l), str(r)) for l, r in g.subject_objects(O.finalResult)],
                             columns=["apprenant", "resultat"]).drop_duplicates("apprenant")
    return comptes, resultats, scores, activites


def tableau_md(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lignes = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        lignes.append("| " + " | ".join(str(r[c]) for c in cols) + " |")
    return "\n".join(lignes)


def pct(a, b) -> str:
    return f"{100 * a / b:.1f} %".replace(".", ",") if b else "—"


def main():
    OUT.mkdir(exist_ok=True)
    g = charger()
    comptes, resultats, scores, activites = tables(g)
    regles = pz.regles_depuis_csv(BASE / "alignment_rules.csv", ICI / "alignment_rules_mobile.csv",
                                  BASE / "alignment_rules_mobile.csv")
    regles["source"] = regles["source"].replace({"Jo Wilder": "JoWilder"})
    plats = comptes.groupby("apprenant")["plateforme"].nunique()
    sur_oulad = set(comptes.loc[comptes["plateforme"] == PLATEFORME_SEULE, "apprenant"])
    multi = sorted(a for a in plats.index if plats[a] >= 2 and a in sur_oulad)
    print(f"Apprenants : {len(plats):,} ; sur plusieurs plateformes dont OULAD : {len(multi):,}"
          .replace(",", " "))
    if not multi:
        raise SystemExit("Aucun apprenant multi-plateforme : lancez le script 19 (réconciliation).")

    mods = pz.modules_des_activites(activites)
    lignes, recos = [], []
    for a in multi:
        cmp_ = pz.comparer(a, comptes, resultats, scores, PLATEFORME_SEULE)
        mono, uni = cmp_["mono"], cmp_["unifie"]
        if not (mono["disponible"] and uni["disponible"]):
            continue
        nb_plat_reco = []
        for e in uni["ecarts"]:
            cts = pz.contenus(a, e["concept"], activites, resultats, regles, modules=mods)
            nb_plat_reco.append(len({c["plateforme"] for c in cts}))
            for c in cts:
                recos.append({"apprenant": a, "concept": e["concept"],
                              "recommandation": e["libelle"], **c})
        lignes.append({
            "apprenant": a,
            "resultat": dict(zip(resultats["apprenant"], resultats["resultat"])).get(a, ""),
            "evenements_oulad": mono["total"], "evenements_unifie": uni["total"],
            "reco_oulad": len(mono["ecarts"]), "reco_unifie": len(uni["ecarts"]),
            "evitees": " ".join(cmp_["evitees"]), "nouvelles": " ".join(cmp_["nouvelles"]),
            "alerte_score_oulad": mono["alerte_score"], "alerte_score_unifie": uni["alerte_score"],
            "reco_realisables_2_plateformes": sum(1 for n in nb_plat_reco if n >= 2),
        })
    df = pd.DataFrame(lignes)
    df.to_csv(OUT / "personnalisation_par_apprenant.csv", sep=";", index=False)
    pd.DataFrame(recos).to_csv(OUT / "recommandations_contenus.csv", sep=";", index=False)

    n = len(df)
    change = (df["evitees"] != "") | (df["nouvelles"] != "")
    ev = Counter(c for s in df["evitees"] for c in s.split())
    nv = Counter(c for s in df["nouvelles"] for c in s.split())
    par_concept = pd.DataFrame([{
        "concept": c, "recommandation": pz.CONCEPTS_APPRENTISSAGE[c],
        "évitées": ev.get(c, 0), "nouvelles": nv.get(c, 0)}
        for c in pz.CONCEPTS_APPRENTISSAGE])
    alerte = pd.crosstab(df["alerte_score_oulad"], df["alerte_score_unifie"])
    reco_tot = int(df["reco_unifie"].sum())
    rapport = [
        "# Personnalisation : profils séparés contre profil unifié", "",
        "> Données mobiles simulées. Ces chiffres décrivent ce que l'unification change dans "
        "les recommandations produites, et non l'effet de ces recommandations sur l'apprentissage.", "",
        "Même méthode dans les deux cas (`personnalisation.py`) : le profil est comparé à celui des "
        "apprenants ayant réussi (Pass ou Distinction), calculé de la même façon ; un concept "
        "d'apprentissage dont la part est sous le premier quartile de ce groupe donne une "
        "recommandation. Profil séparé : traces d'OULAD seules. Profil unifié : toutes les traces "
        "de la personne, réunies par la réconciliation des identités.", "",
        f"Apprenants comparés (présents sur OULAD et au moins une autre plateforme) : **{n}**.", "",
        "## Ce que l'unification change", "",
        "| Indicateur | Valeur |", "|---|---|",
        f"| Recommandations par apprenant, profil OULAD seul (moyenne) | {df['reco_oulad'].mean():.2f} |".replace(".", ","),
        f"| Recommandations par apprenant, profil unifié (moyenne) | {df['reco_unifie'].mean():.2f} |".replace(".", ","),
        f"| Apprenants dont les recommandations changent | {int(change.sum())} ({pct(change.sum(), n)}) |",
        f"| Recommandations évitées (activité déjà pratiquée sur une autre plateforme) | {sum(ev.values())} |",
        f"| Recommandations nouvelles (écart visible seulement sur le profil global) | {sum(nv.values())} |",
        f"| Recommandations du profil unifié réalisables sur au moins deux plateformes | "
        f"{int(df['reco_realisables_2_plateformes'].sum())} sur {reco_tot} ({pct(df['reco_realisables_2_plateformes'].sum(), reco_tot)}) |",
        "", "## Par concept", "", tableau_md(par_concept), "",
        "## Alerte sur les scores (score moyen sous le premier quartile du groupe de référence)", "",
        "Lignes : alerte avec les seules évaluations d'OULAD ; colonnes : avec toutes les évaluations.", "",
        alerte.to_markdown() if hasattr(alerte, "to_markdown") and _tabulate() else alerte.to_string(), "",
        "## Exemple", "",
    ]
    ex = df[change].head(1)
    if len(ex):
        a = ex.iloc[0]["apprenant"]
        cmp_ = pz.comparer(a, comptes, resultats, scores, PLATEFORME_SEULE)
        rapport += [f"`{a}` : profil OULAD seul ({cmp_['mono']['total']} événements) contre "
                    f"profil unifié ({cmp_['unifie']['total']} événements).", "",
                    "- Recommandations sur OULAD seul : " +
                    (", ".join(e["libelle"] for e in cmp_["mono"]["ecarts"]) or "aucune"),
                    "- Recommandations sur le profil unifié : " +
                    (", ".join(e["libelle"] for e in cmp_["unifie"]["ecarts"]) or "aucune"), ""]
        for e in cmp_["unifie"]["ecarts"]:
            for c in pz.contenus(a, e["concept"], activites, resultats, regles, modules=mods):
                rapport.append(f"  - {e['libelle']} : `{local(c['activite'])}` sur {c['plateforme']} "
                               f"(utilisée par {c['utilisee_par_reussite']} apprenants ayant réussi ; "
                               f"règles : {c['regles']})")
    (OUT / "rapport_personnalisation.md").write_text("\n".join(rapport) + "\n", encoding="utf-8")
    print("\n".join(rapport[8:20]))
    print(f"\nRésultats écrits dans : {OUT}")


def _tabulate() -> bool:
    try:
        import tabulate  # noqa: F401
        return True
    except ImportError:
        return False


if __name__ == "__main__":
    main()
