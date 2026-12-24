"""
21_alignement_automatique.py
Couche d'automatisation de l'alignement : contrôle des 43 règles expertes et
proposition de règles pour les valeurs nouvelles. Aucun LLM.

Les 43 règles expertes restent la référence. Le script joue deux rôles.

1. CONTRÔLE (par défaut)
   Chaque méthode prédit, à l'aveugle, le concept de chacune des 43 valeurs
   sources ; elle ne lit jamais la colonne concept_commun pour prédire.
   Méthodes :
     lexical_noms   TF-IDF sur le seul nom de la valeur          (aucune aide humaine)
     lexical_desc   TF-IDF sur le nom et la description neutre
     embed_noms     embeddings de phrases sur le seul nom        (modèle d'encodage)
     embed_desc     embeddings sur le nom et la description neutre
     voisins_loo    cohérence interne : chaque règle prédite par ses 3 plus proches
                    voisines parmi les 42 autres (« leave-one-out »)
   Les descriptions et définitions sont celles de la fiche d'annotation à
   l'aveugle : elles ne contiennent aucun nom de concept.
   Pour chaque méthode : accord, kappa de Cohen avec intervalle de confiance
   (bootstrap, 2 000 tirages), rappel parmi les 3 premières propositions, accord
   par type de règle (direct, partiel, spécifique) et par plateforme.
   Chaque méthode produit aussi une fiche au format des annotateurs humains,
   que le script 14 lit directement.

2. ASSISTANCE (--proposer)
   Pour des valeurs sans règle, la couche propose les trois concepts les plus
   proches, avec leur score. Rien n'est classé automatiquement : la colonne
   « decision » reste à remplir par l'experte, puis la règle est ajoutée au
   fichier des règles avec la mention de son origine.

Usage :
    python 21_alignement_automatique.py                     contrôle des 43 règles
    python 21_alignement_automatique.py --sans-embeddings   méthodes lexicales et voisins seulement
    python 21_alignement_automatique.py --proposer          propositions pour la source mobile (10 valeurs)
    python 21_alignement_automatique.py --proposer mes_valeurs.csv   -> propositions_mes_valeurs.csv

Entrées : BASE/alignment_rules.csv ; descriptions_valeurs.csv et concepts.csv
(dans ce dossier) ; facultatif : fiche_annotation_alignement.xlsx (fiche vierge).
Sorties : BASE/resultats_alignement_auto/
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(os.environ.get("MEMOIRE_BASE", str(Path(__file__).resolve().parent.parent)))
ICI = Path(__file__).resolve().parent
RULES = BASE / "alignment_rules.csv"
DESCRIPTIONS = ICI / "descriptions_valeurs.csv"
CONCEPTS_CSV = ICI / "concepts.csv"
FICHE_VIERGE = ICI / "fiche_annotation_alignement.xlsx"
OUT = BASE / "resultats_alignement_auto"

MODELE = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"   # ~470 Mo
N_BOOT = 2000
K_VOISINS = 3
SEED = 42


# ---------------------------------------------------------------------------
# Données
# ---------------------------------------------------------------------------
def cle(r) -> str:
    return f"{r['source']}|{r['champ']}|{r['valeur']}|{r['name']}"


def lire_csv(p: Path) -> list[dict]:
    with open(p, encoding="utf-8") as f:
        lignes = list(csv.DictReader(f, delimiter=";"))
    for i, r in enumerate(lignes, 2):
        if None in r:
            raise SystemExit(f"{p.name}, ligne {i} : point-virgule en trop.")
    return lignes


def humaniser(nom: str) -> str:
    """notebook_click -> notebook click ; SelfAssessmentInteractionEvent -> self assessment interaction event"""
    nom = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", nom)
    return re.sub(r"[_\-/]+", " ", nom).strip().lower()


def texte_valeur(r: dict, avec_description: bool) -> str:
    nom = humaniser(r["valeur"]) + (f" {humaniser(r['name'])}" if r.get("name") else "")
    return f"{nom}. {r['description']}" if avec_description else nom


def texte_concept(c: dict) -> str:
    return f"{humaniser(c['concept'])}. {c['definition']}"


# ---------------------------------------------------------------------------
# Encodeurs : deux familles, même interface
# ---------------------------------------------------------------------------
class EncodeurTfidf:
    """Mots et n-grammes de caractères (3 à 5), appris sur les textes à comparer."""
    nom = "TF-IDF (mots + n-grammes de caractères)"

    def encoder(self, textes: list[str]) -> np.ndarray:
        from scipy.sparse import hstack
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.preprocessing import normalize
        mots = TfidfVectorizer(analyzer="word", ngram_range=(1, 1), sublinear_tf=True,
                               strip_accents="unicode", token_pattern=r"(?u)\b\w\w+\b")
        cars = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True,
                               strip_accents="unicode")
        X = hstack([mots.fit_transform(textes), cars.fit_transform(textes)]).tocsr()
        return normalize(X).toarray()


class EncodeurPhrases:
    """Embeddings de phrases (modèle d'encodage, sans génération de texte)."""

    def __init__(self, modele: str):
        from sentence_transformers import SentenceTransformer
        self.nom = modele
        self.m = SentenceTransformer(modele)

    def encoder(self, textes: list[str]) -> np.ndarray:
        return np.asarray(self.m.encode(textes, normalize_embeddings=True, show_progress_bar=False))


def similarites(enc, valeurs: list[str], concepts: list[str]) -> np.ndarray:
    """Matrice valeurs x concepts de similarité cosinus (encodage commun)."""
    V = enc.encoder(valeurs + concepts)
    return V[: len(valeurs)] @ V[len(valeurs):].T


# ---------------------------------------------------------------------------
# Méthodes
# ---------------------------------------------------------------------------
def predire_par_concepts(sim: np.ndarray, noms_concepts: list[str]) -> pd.DataFrame:
    ordre = np.argsort(-sim, axis=1)
    return pd.DataFrame({
        "prediction": [noms_concepts[o[0]] for o in ordre],
        "top3": [" ; ".join(noms_concepts[j] for j in o[:3]) for o in ordre],
        "score": [float(sim[i, o[0]]) for i, o in enumerate(ordre)],
        "marge": [float(sim[i, o[0]] - sim[i, o[1]]) for i, o in enumerate(ordre)],
    })


def predire_voisins_loo(V: np.ndarray, etiquettes: list[str], k: int = K_VOISINS) -> pd.DataFrame:
    """Chaque règle est prédite par ses k plus proches voisines parmi les autres (vote pondéré)."""
    S = V @ V.T
    np.fill_diagonal(S, -np.inf)
    preds, top3, scores = [], [], []
    for i in range(len(etiquettes)):
        vois = np.argsort(-S[i])[:k]
        votes = Counter()
        for j in vois:
            votes[etiquettes[j]] += max(S[i, j], 0) + 1e-9
        classes = [c for c, _ in votes.most_common()]
        preds.append(classes[0]); top3.append(" ; ".join(classes[:3]))
        scores.append(float(S[i, vois[0]]))
    return pd.DataFrame({"prediction": preds, "top3": top3, "score": scores, "marge": np.nan})


# ---------------------------------------------------------------------------
# Mesures
# ---------------------------------------------------------------------------
def kappa(a: np.ndarray, b: np.ndarray) -> float:
    po = float(np.mean(a == b))
    cats = np.union1d(a, b)
    pe = sum(float(np.mean(a == c)) * float(np.mean(b == c)) for c in cats)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def kappa_ic(a, b, rng) -> tuple[float, float]:
    n, ks = len(a), []
    for _ in range(N_BOOT):
        i = rng.integers(0, n, n)
        ks.append(kappa(a[i], b[i]))
    return tuple(np.percentile(ks, [2.5, 97.5]))


def fr(x, d=2) -> str:
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.{d}f}".replace(".", ",")


def interpretation(k: float) -> str:
    for s, t in [(0.81, "presque parfait"), (0.61, "substantiel"), (0.41, "modéré"),
                 (0.21, "passable"), (0.0, "faible")]:
        if k >= s:
            return t
    return "inférieur au hasard"


# ---------------------------------------------------------------------------
# Fiche au format des annotateurs (lue par le script 14)
# ---------------------------------------------------------------------------
def ecrire_fiche(chemin: Path, nom: str, reponses: dict[str, str]) -> None:
    from openpyxl import Workbook, load_workbook
    if FICHE_VIERGE.exists():
        wb = load_workbook(FICHE_VIERGE)
        c = wb["Consignes"]
        for row in c.iter_rows(min_col=1, max_col=1):
            if str(row[0].value or "").startswith("Nom de l'annotateur"):
                c.cell(row=row[0].row + 1, column=1, value=nom)
        a = wb["Annotation"]
        for r in range(6, a.max_row + 1):
            k = a.cell(row=r, column=8).value
            if k in reponses:
                a.cell(row=r, column=5, value=reponses[k])
    else:
        wb = Workbook()
        c = wb.active; c.title = "Consignes"
        c["A1"] = "Nom de l'annotateur ou de l'annotatrice :"; c["A2"] = nom
        a = wb.create_sheet("Annotation")
        for j, h in enumerate(["N°", "Plateforme", "Valeur source", "Description", "Concept choisi",
                               "Certitude (1-3)", "Commentaire", "Clé"], 1):
            a.cell(row=4, column=j, value=h)
        for i, (k, v) in enumerate(sorted(reponses.items()), 6):
            a.cell(row=i, column=1, value=i - 5); a.cell(row=i, column=5, value=v)
            a.cell(row=i, column=8, value=k)
    wb.save(chemin)


# ---------------------------------------------------------------------------
_CACHE: dict = {}


def encodeurs(sans_embeddings: bool):
    if sans_embeddings in _CACHE:
        return _CACHE[sans_embeddings]
    encs = {"lexical": EncodeurTfidf()}
    if not sans_embeddings:
        try:
            encs["embed"] = EncodeurPhrases(MODELE)
        except Exception as exc:     # bibliothèque absente ou modèle non téléchargeable
            print(f"Embeddings indisponibles ({type(exc).__name__} : {exc}).\n"
                  "  pip install sentence-transformers, et une connexion pour le premier "
                  "téléchargement du modèle ; ou relancez avec --sans-embeddings.")
    _CACHE[sans_embeddings] = encs
    return encs


def controle(args) -> None:
    regles = lire_csv(RULES)
    desc = {cle(r): r["description"] for r in lire_csv(DESCRIPTIONS)}
    concepts = lire_csv(CONCEPTS_CSV)
    noms_c = [c["concept"] for c in concepts]
    manquantes = [cle(r) for r in regles if cle(r) not in desc]
    if manquantes:
        raise SystemExit(f"Description absente pour : {manquantes}")
    items = [dict(r, description=desc[cle(r)]) for r in regles]
    ref = np.array([r["concept_commun"] for r in items])
    types = np.array([r["type_alignement"] for r in items])
    sources = np.array([r["source"] for r in items])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "fiches").mkdir(exist_ok=True)

    preds = {}
    for famille, enc in encodeurs(args.sans_embeddings).items():
        for avec, suffixe in [(False, "noms"), (True, "desc")]:
            textes = [texte_valeur(r, avec) for r in items]
            sim = similarites(enc, textes, [texte_concept(c) for c in concepts])
            preds[f"{famille}_{suffixe}"] = predire_par_concepts(sim, noms_c)
    # cohérence interne : voisins dans l'espace le plus riche disponible
    enc_v = encodeurs(args.sans_embeddings)
    enc_v = enc_v.get("embed", enc_v["lexical"])
    V = enc_v.encoder([texte_valeur(r, True) for r in items])
    preds["voisins_loo"] = predire_voisins_loo(V, list(ref))

    rng = np.random.default_rng(SEED)
    lignes, detail = [], pd.DataFrame({"cle": [cle(r) for r in items], "source": sources,
                                       "valeur": [r["valeur"] + (f" / {r['name']}" if r["name"] else "") for r in items],
                                       "type_alignement": types, "concept_expert": ref})
    for m, p in preds.items():
        pr = p["prediction"].to_numpy()
        k = kappa(ref, pr); lo, hi = kappa_ic(ref, pr, rng)
        top3 = np.mean([ref[i] in p["top3"].iloc[i].split(" ; ") for i in range(len(ref))])
        ligne = {"methode": m, "accord": float(np.mean(ref == pr)), "kappa": k, "IC95_bas": lo,
                 "IC95_haut": hi, "rappel_top3": top3}
        for t in ["direct", "partiel", "specifique"]:
            sel = types == t
            ligne[f"accord_{t}"] = float(np.mean(ref[sel] == pr[sel])) if sel.any() else np.nan
        for s in ["OULAD", "JoWilder"]:
            sel = sources == s
            ligne[f"accord_{s}"] = float(np.mean(ref[sel] == pr[sel]))
        lignes.append(ligne)
        detail[f"{m}"] = pr
        detail[f"{m}_top3"] = p["top3"]
        ecrire_fiche(OUT / "fiches" / f"fiche_auto_{m}.xlsx", f"auto_{m}",
                     dict(zip(detail["cle"], pr)))
    res = pd.DataFrame(lignes)
    res.to_csv(OUT / "accord_methodes.csv", sep=";", index=False, decimal=",")
    detail.to_csv(OUT / "predictions_detaillees.csv", sep=";", index=False)

    # Valeurs sur lesquelles toutes les méthodes contredisent l'experte
    meth = list(preds)
    detail["n_methodes_en_desaccord"] = sum((detail[m] != detail["concept_expert"]).astype(int) for m in meth)
    diff = detail.sort_values("n_methodes_en_desaccord", ascending=False)
    diff[diff["n_methodes_en_desaccord"] > 0][["valeur", "source", "type_alignement", "concept_expert",
                                                 "n_methodes_en_desaccord"] + meth] \
        .to_csv(OUT / "desaccords.csv", sep=";", index=False)

    n_types = Counter(types)
    L = ["# Contrôle automatique des 43 règles d'alignement", "",
         "Les règles expertes servent de référence ; chaque méthode prédit le concept à l'aveugle. "
         "Un accord élevé ne prouve pas que les règles sont justes, et un désaccord ne prouve pas "
         "qu'elles sont fausses : il signale les valeurs à réexaminer.", "",
         f"Règles : {len(items)} ({n_types['direct']} directes, {n_types['partiel']} partielles, "
         f"{n_types['specifique']} spécifiques). Intervalles de confiance du kappa : bootstrap, "
         f"{N_BOOT} tirages. Méthode des voisins : {K_VOISINS} plus proches règles, encodage "
         f"« {enc_v.nom} ».", "",
         "| Méthode | Accord | Kappa [IC 95 %] | Lecture | Rappel top 3 | Direct | Partiel | Spécifique | OULAD | Jo Wilder |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for r in res.itertuples():
        L.append(f"| {r.methode} | {fr(r.accord)} | {fr(r.kappa)} [{fr(r.IC95_bas)} ; {fr(r.IC95_haut)}] | "
                 f"{interpretation(r.kappa)} | {fr(r.rappel_top3)} | {fr(r.accord_direct)} | "
                 f"{fr(r.accord_partiel)} | {fr(r.accord_specifique)} | {fr(r.accord_OULAD)} | {fr(r.accord_JoWilder)} |")
    L += ["", "## Hypothèse fixée avant l'exécution", "",
          "Si le typage des règles repère bien les cas ambigus, l'accord des méthodes automatiques "
          "doit être plus élevé sur les règles directes que sur les règles partielles.", ""]
    for r in res.itertuples():
        if not np.isnan(r.accord_partiel):
            verdict = "conforme" if r.accord_direct > r.accord_partiel else "non conforme"
            L.append(f"- {r.methode} : direct {fr(r.accord_direct)} contre partiel "
                     f"{fr(r.accord_partiel)} ({verdict})")
    L += ["", "## Valeurs à réexaminer", "",
          "Valeurs pour lesquelles au moins la moitié des méthodes proposent un autre concept que "
          "l'experte (détail dans `desaccords.csv`).", "",
          "| Valeur | Type | Concept expert | Méthodes en désaccord |", "|---|---|---|---|"]
    for r in diff[diff["n_methodes_en_desaccord"] >= max(1, len(meth) / 2)].itertuples():
        L.append(f"| {r.valeur} | {r.type_alignement} | {r.concept_expert} | "
                 f"{r.n_methodes_en_desaccord} / {len(meth)} |")
    L += ["", "Les fiches `fiches/fiche_auto_*.xlsx` se lisent avec le script 14 :",
          "`python 14_accord_annotateurs.py alignment_rules.csv fiche_A.xlsx fiches/fiche_auto_embed_desc.xlsx`"]
    (OUT / "rapport_alignement_auto.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:len(res) + 9]))
    print(f"\nRésultats écrits dans : {OUT}")


def proposer(args) -> None:
    """Mode assistance : trois propositions par valeur, à valider par l'experte."""
    concepts = lire_csv(CONCEPTS_CSV)
    noms_c = [c["concept"] for c in concepts]
    chemin = Path(args.proposer) if args.proposer != "mobile" else DESCRIPTIONS
    valeurs = [r for r in lire_csv(chemin) if args.proposer != "mobile" or r["source"] == "MobileSimulee"]
    regles = lire_csv(RULES)
    connues = {cle(r) for r in regles}
    valeurs = [v for v in valeurs if cle(v) not in connues]
    if not valeurs:
        raise SystemExit("Aucune valeur nouvelle : toutes ont déjà une règle.")
    OUT.mkdir(parents=True, exist_ok=True)
    encs = encodeurs(args.sans_embeddings)
    enc = encs.get("embed", encs["lexical"])
    sim = similarites(enc, [texte_valeur(v, True) for v in valeurs], [texte_concept(c) for c in concepts])
    ordre = np.argsort(-sim, axis=1)
    lignes = []
    for i, v in enumerate(valeurs):
        o = ordre[i]
        ligne = {k: v[k] for k in ("source", "champ", "valeur", "name", "description")}
        for rang in range(3):
            ligne[f"proposition_{rang + 1}"] = noms_c[o[rang]]
            ligne[f"score_{rang + 1}"] = round(float(sim[i, o[rang]]), 3)
        ligne["marge"] = round(float(sim[i, o[0]] - sim[i, o[1]]), 3)
        ligne["decision"] = ""            # à remplir : un concept, ou AUCUN
        ligne["type_alignement"] = ""     # à remplir : direct, partiel ou specifique
        ligne["justification"] = ""       # à remplir
        ligne["origine"] = f"proposée automatiquement ({enc.nom}), validée par l'experte"
        lignes.append(ligne)
    df = pd.DataFrame(lignes)
    # Source mobile : propositions_a_valider.csv ; autre fichier : propositions_<nom du fichier>.csv,
    # pour ne pas écraser les propositions déjà validées de la source mobile
    sortie = OUT / ("propositions_a_valider.csv" if args.proposer == "mobile"
                    else f"propositions_{chemin.stem}.csv")
    df.to_csv(sortie, sep=";", index=False)

    # Si des règles existent déjà pour ces valeurs (source simulée), on mesure les propositions
    for cand in (BASE / "alignment_rules_mobile.csv", ICI / "alignment_rules_mobile.csv",
                 ICI.parent / "fusion_simulee" / "alignment_rules_mobile.csv"):
        if args.proposer == "mobile" and cand.exists():
            reg = {cle(r): r["concept_commun"] for r in lire_csv(cand)}
            ev = [(reg[cle(v)], df.iloc[i]) for i, v in enumerate(valeurs) if cle(v) in reg]
            if ev:
                t1 = np.mean([c == l["proposition_1"] for c, l in ev])
                t3 = np.mean([c in (l["proposition_1"], l["proposition_2"], l["proposition_3"]) for c, l in ev])
                print(f"Comparaison avec les {len(ev)} règles de {cand.name} : première proposition "
                      f"juste {t1:.0%}, règle parmi les trois propositions {t3:.0%}.")
            break
    print(df[["valeur", "name", "proposition_1", "score_1", "proposition_2", "proposition_3", "marge"]]
          .to_string(index=False))
    print(f"\n{len(df)} valeurs à valider dans {sortie}.")
    print("Remplissez decision, type_alignement et justification ; une marge faible signale "
          "une valeur ambiguë. Rien n'est ajouté aux règles sans votre décision.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sans-embeddings", action="store_true")
    ap.add_argument("--proposer", nargs="?", const="mobile", default=None,
                    help="fichier de valeurs (source;champ;valeur;name;description) ; "
                         "sans argument : les 10 valeurs de la source mobile")
    args = ap.parse_args()
    if not RULES.exists():
        raise SystemExit(f"Fichier des règles introuvable : {RULES}")
    if args.proposer:
        proposer(args)
    else:
        controle(args)


if __name__ == "__main__":
    main()
