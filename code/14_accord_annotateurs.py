"""
14_accord_annotateurs.py — Accord inter-annotateurs sur les règles d'alignement.

Compare le rattachement des valeurs sources aux concepts communs, tel que l'a
décidé l'autrice (fichiers de règles), à celui d'un ou plusieurs annotateurs
ayant rempli la fiche à l'aveugle (onglet « Annotation », colonne « Clé »).

La fiche du 7 décembre 2026 compte 81 valeurs : les 43 règles OULAD / Jo Wilder
(alignment_rules.csv), les 9 règles de la source mobile simulée
(code/alignment_rules_mobile.csv) et les 29 décisions Moodle / Chamilo de
l'expérience réelle (experience_reelle/alignment_rules_reel.csv), dont 11 hors
périmètre. « AUCUN (hors périmètre) » dans la fiche et HORS_PERIMETRE dans les
règles sont traités comme une même catégorie.

Mesures, par sous-ensemble : accord observé, kappa de Cohen avec intervalle de
confiance à 95 % (2 000 rééchantillonnages, graine 42, comme V6), kappa de Fleiss
s'il y a au moins deux annotateurs ; accord selon le type d'alignement et selon la
certitude déclarée ; précision et rappel par concept ; liste des désaccords.

Usage (depuis la racine du dépôt) :
    python code/14_accord_annotateurs.py fiche_A.xlsx [fiche_B.xlsx ...]
Options :
    --regles f1.csv,f2.csv,...   fichiers de règles (par défaut les trois ci-dessus)
    --sortie dossier             dossier de sortie (par défaut resultats_accord_annotateurs)

Sorties :
    rapport_accord.md, accord_par_sous_ensemble.csv, desaccords.csv,
    matrice_confusion_<annotateur>.csv, tableau_accord.tex
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter
from itertools import combinations
from pathlib import Path

import numpy as np
from openpyxl import load_workbook

REGLES_DEFAUT = ["alignment_rules.csv", "code/alignment_rules_mobile.csv",
                 "experience_reelle/alignment_rules_reel.csv"]
HORS = "HORS_PERIMETRE"
CONCEPTS = [
    "NavigationEvent", "ContentInteractionEvent", "ResourceConsultationEvent",
    "AssessmentEvent", "SelfAssessmentInteractionEvent", "SocialInteractionEvent",
    "EnrollmentEvent", "PassiveExplorationEvent", "InterfaceEvent", "ProgressionEvent", HORS,
]


def norm(c) -> str:
    c = str(c or "").strip()
    return HORS if c.upper().startswith(("AUCUN", "HORS")) else c


def lire_regles(fichiers: list[Path]) -> dict[str, dict]:
    ref = {}
    for f in fichiers:
        for r in csv.DictReader(open(f, encoding="utf-8"), delimiter=";"):
            cle = f"{r['source']}|{r['champ']}|{r['valeur']}|{r['name']}"
            ref[cle] = {"concept": norm(r["concept_commun"]), "type": r.get("type_alignement") or "",
                        "fichier": f.name, "source": r["source"]}
    return ref


def lire_fiche(chemin: Path) -> tuple[str, dict[str, dict]]:
    wb = load_workbook(chemin, data_only=True)
    ws = wb["Annotation"]
    entete = None
    rep = {}
    for row in ws.iter_rows(values_only=True):
        if entete is None:
            if row and "Clé" in row:
                entete = {v: i for i, v in enumerate(row) if v}
            continue
        cle = row[entete["Clé"]]
        if cle and "|" in str(cle):
            cert = row[entete.get("Certitude (1-3)", -1)] if "Certitude (1-3)" in entete else None
            rep[str(cle)] = {"concept": norm(row[entete["Concept choisi"]]),
                             "certitude": cert, "n": row[entete["N°"]]}
    nom = ""
    cons = [r[0] for r in wb["Consignes"].iter_rows(values_only=True)]
    for i, v in enumerate(cons):
        if str(v or "").startswith("Nom de l'annotateur"):
            nom = next((str(x) for x in cons[i + 1:] if x), "")
    return (nom.strip() or chemin.stem), rep


def cohen(a, b) -> tuple[float, float]:
    a, b = np.asarray(a), np.asarray(b)
    po = float(np.mean(a == b))
    pe = sum(np.mean(a == c) * np.mean(b == c) for c in set(a) | set(b))
    return po, (1.0 if pe == 1 else (po - pe) / (1 - pe))


def fleiss(jug: list[list[str]]) -> float:
    n, m = len(jug), len(jug[0])
    p_i, tot = [], Counter()
    for j in jug:
        c = Counter(j); tot.update(c)
        p_i.append((sum(v * v for v in c.values()) - m) / (m * (m - 1)))
    pe = sum((v / (n * m)) ** 2 for v in tot.values())
    return 1.0 if pe == 1 else (np.mean(p_i) - pe) / (1 - pe)


def ic_cohen(a, b, B=2000, graine=42):
    rng = np.random.default_rng(graine); a, b = np.asarray(a), np.asarray(b); n = len(a); v = []
    for _ in range(B):
        i = rng.integers(0, n, n); v.append(cohen(a[i], b[i])[1])
    return np.nanpercentile(v, [2.5, 97.5])


def interpretation(k: float) -> str:  # Landis et Koch (1977)
    for s, t in [(0.81, "presque parfait"), (0.61, "substantiel"), (0.41, "modéré"),
                 (0.21, "passable"), (0.0, "faible")]:
        if k >= s:
            return t
    return "inférieur au hasard"


def fr(x, d=2):
    return f"{x:.{d}f}".replace(".", ",").replace("-", "−")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("fiches", nargs="+", type=Path)
    ap.add_argument("--regles", default=",".join(REGLES_DEFAUT))
    ap.add_argument("--sortie", default="resultats_accord_annotateurs", type=Path)
    args = ap.parse_args()

    ref = lire_regles([Path(p) for p in args.regles.split(",")])
    fiches = [lire_fiche(p) for p in args.fiches]
    cles = [c for c in ref if all(c in r for _, r in fiches)]
    out = args.sortie; out.mkdir(parents=True, exist_ok=True)
    R = ["# Accord inter-annotateurs sur les règles d'alignement", ""]
    for nom, rep in fiches:
        manq = [c for c in ref if c not in rep or not rep[c]["concept"]]
        hors = [c for c in rep if c not in ref]
        R.append(f"- {nom} : {len(rep)} lignes lues ; {len(manq)} valeur(s) de référence sans réponse ; "
                 f"{len(hors)} ligne(s) sans règle correspondante.")
    R.append("")

    def f_(fichier):
        return lambda c: ref[c]["fichier"] == fichier
    sous = [
        ("Règles OULAD / Jo Wilder", f_("alignment_rules.csv")),
        ("Règles de la source mobile simulée", f_("alignment_rules_mobile.csv")),
        ("Décisions Moodle / Chamilo", f_("alignment_rules_reel.csv")),
        ("  dont rattachées à un concept", lambda c: ref[c]["fichier"] == "alignment_rules_reel.csv" and ref[c]["concept"] != HORS),
        ("Ensemble", lambda c: True),
        ("Ensemble, hors périmètre exclu", lambda c: ref[c]["concept"] != HORS),
    ]
    lignes_csv, tex = [], []
    for nom, rep in fiches:
        R += [f"## Autrice / {nom}", "", "| Sous-ensemble | n | Accord | Kappa de Cohen [IC 95 %] | Interprétation |",
              "|---|---|---|---|---|"]
        for titre, filtre in sous:
            ks = [c for c in cles if filtre(c)]
            if not ks:
                continue
            a = [ref[c]["concept"] for c in ks]; b = [rep[c]["concept"] or "(vide)" for c in ks]
            po, k = cohen(a, b); lo, hi = ic_cohen(a, b)
            nacc = sum(x == y for x, y in zip(a, b))
            R.append(f"| {titre.strip()} | {len(ks)} | {nacc} ({fr(100 * po, 1)} %) | {fr(k)} [{fr(lo)} ; {fr(hi)}] | {interpretation(k)} |")
            lignes_csv.append([nom, titre.strip(), len(ks), nacc, round(po, 4), round(k, 4), round(lo, 4), round(hi, 4)])
            tex.append((titre, len(ks), nacc, po, k, lo, hi))
        R += ["", "Accord selon le type d'alignement de la règle :", "", "| Type | n | Accords |", "|---|---|---|"]
        for ty, lib in [("direct", "direct"), ("partiel", "partiel"), ("specifique", "spécifique"), ("", "hors périmètre")]:
            ks = [c for c in cles if ref[c]["type"] == ty]
            if ks:
                R.append(f"| {lib} | {len(ks)} | {sum(ref[c]['concept'] == rep[c]['concept'] for c in ks)} |")
        R += ["", "Accord selon la certitude déclarée par l'annotateur :", "", "| Certitude | n | Accords |", "|---|---|---|"]
        for ce in [1, 2, 3, None]:
            ks = [c for c in cles if rep[c]["certitude"] == ce]
            if ks:
                R.append(f"| {ce if ce else 'non renseignée'} | {len(ks)} | {sum(ref[c]['concept'] == rep[c]['concept'] for c in ks)} |")
        R += ["", "| Concept | Précision | Rappel | Effectif de référence |", "|---|---|---|---|"]
        a = [ref[c]["concept"] for c in cles]; b = [rep[c]["concept"] for c in cles]
        for c in CONCEPTS:
            vp = sum(x == c and y == c for x, y in zip(a, b)); p = b.count(c); r = a.count(c)
            if p or r:
                R.append(f"| {c} | {fr(vp / p) if p else '—'} | {fr(vp / r) if r else '—'} | {r} |")
        R.append("")
        with open(out / f"matrice_confusion_{nom.replace(' ', '_')}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, delimiter=";"); cs = [c for c in CONCEPTS if c in a or c in b]
            w.writerow(["reference \\ annotateur"] + cs)
            for x in cs:
                w.writerow([x] + [sum(u == x and v == y for u, v in zip(a, b)) for y in cs])

    for (n1, r1), (n2, r2) in combinations(fiches, 2):
        a = [r1[c]["concept"] for c in cles]; b = [r2[c]["concept"] for c in cles]
        po, k = cohen(a, b)
        R += [f"## {n1} / {n2}", "", f"- Accord : {fr(100 * po, 1)} % ; kappa de Cohen : {fr(k)} ({interpretation(k)})", ""]
    if len(fiches) >= 2:
        kf = fleiss([[ref[c]["concept"]] + [r[c]["concept"] for _, r in fiches] for c in cles])
        R += [f"- Kappa de Fleiss sur les {len(fiches) + 1} jugements : {fr(kf)} ({interpretation(kf)})", ""]

    with open(out / "accord_par_sous_ensemble.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["annotateur", "sous_ensemble", "n", "accords", "accord", "kappa", "ic_bas", "ic_haut"]); w.writerows(lignes_csv)
    n_des = 0
    with open(out / "desaccords.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["cle", "fichier_regles", "type_alignement", "autrice"] + [f"{n}" for n, _ in fiches] + [f"certitude_{n}" for n, _ in fiches])
        for c in sorted(cles, key=lambda c: (ref[c]["fichier"], c)):
            v = [ref[c]["concept"]] + [r[c]["concept"] for _, r in fiches]
            if len(set(v)) > 1:
                n_des += 1
                w.writerow([c, ref[c]["fichier"], ref[c]["type"] or "hors périmètre"] + v + [r[c]["certitude"] for _, r in fiches])
    R += [f"{n_des} valeur(s) sur {len(cles)} donnent lieu à au moins un désaccord (détail dans desaccords.csv).", "",
          "Kappa interprété selon l'échelle de Landis et Koch (1977). IC à 95 % : 2 000 rééchantillonnages des valeurs, graine 42."]
    (out / "rapport_accord.md").write_text("\n".join(R) + "\n", encoding="utf-8")

    if len(fiches) == 1:
        T = ["\\begin{table}[htbp]", "\\centering", "\\small",
             "\\caption{Accord entre l'autrice et un second annotateur, à l'aveugle}", "\\label{tab:accord}",
             "\\begin{tabular}{Q{6.2cm} Q{0.8cm} Q{2.4cm} Q{3.4cm}}", "\\toprule",
             "\\textbf{Valeurs annotées} & \\textbf{n} & \\textbf{Accord} & \\textbf{Kappa [IC 95~\\%]} \\\\", "\\midrule"]
        for titre, n, nacc, po, k, lo, hi in tex:
            lib = ("\\quad " + titre.strip()) if titre.startswith("  ") else titre
            T.append(f"{lib} & {n} & {nacc} ({fr(100 * po, 1)}~\\%) & {fr(k)} [{fr(lo)} ; {fr(hi)}] \\\\")
        T += ["\\bottomrule", "\\end{tabular}", "\\end{table}"]
        (out / "tableau_accord.tex").write_text("\n".join(T) + "\n", encoding="utf-8")
    print("\n".join(R)); print(f"\nFichiers écrits dans {out.resolve()}")


if __name__ == "__main__":
    main()
