"""
23_experience_reelle.py
Expérience réelle : vos traces sur Moodle et Chamilo, installés chez vous, qui
émettent eux-mêmes leurs déclarations xAPI vers votre LRS. Le script refait, sur
ces traces réelles, tout le chemin du mémoire : inventaire du vocabulaire,
alignement, identité (modèle v5), graphe, contrôles, profils séparés et profil
unifié, personnalisation.

Trois étapes, dans l'ordre (voir experience_reelle/GUIDE_INSTALLATION.md) :

  1. Inventaire, après les premières séances :
         python 23_experience_reelle.py --inventaire
     Lit le LRS (déclarations reçues depuis EXPERIENCE_DEBUT), garde celles des deux
     plateformes, dresse l'inventaire « verbe x type d'activité » et écrit
     valeurs_a_aligner.csv pour le script 21.

  2. Alignement, décidé par vous avant toute analyse des profils :
         python 21_alignement_automatique.py --proposer <données>/resultats_experience_reelle/valeurs_a_aligner.csv
     vous remplissez decision, type_alignement et justification, puis :
         python 23_experience_reelle.py --valider-regles
     Vos décisions vont dans <données>/experience_reelle/alignment_rules_reel.csv ;
     l'accord entre les propositions automatiques et vos décisions est mesuré.

  3. Analyse, à la fin de l'expérience :
         python 23_experience_reelle.py
     Graphe, réconciliation des identités par le registre, contrôles, comparaison
     au journal de bord, profils par plateforme et profil unifié, personnalisation.
     Les critères fixés dans PROTOCOLE_ETUDE.md reçoivent un verdict.

Options : --hors-ligne (relit traces_brutes.jsonl au lieu d'interroger le LRS),
          --fichier traces.jsonl, --depuis AAAA-MM-JJ, --sans-raisonneur,
          --sans-reference (pas de groupe de référence OULAD pour la personnalisation).

Entrées, dans <données>/experience_reelle/ (copiées depuis experience_reelle/modeles/
au premier lancement ; elles contiennent vos identifiants : ne les publiez pas) :
  registre_identites.csv    vos identifiants sur chaque plateforme
  journal_de_bord.csv       vos séances, notées au fil de l'expérience
  alignment_rules_reel.csv  vos règles validées (étape 2)
  catalogue_cours.csv       facultatif : activités des cours absentes des traces
Sorties : <données>/resultats_experience_reelle/
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import importlib
import json
import os
import re
import shutil
import sys
import unicodedata
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import pandas as pd
from rdflib import OWL, RDF, RDFS, XSD, Graph, Literal, Namespace, URIRef

import commun
import personnalisation as pz

sys.stdout.reconfigure(encoding="utf-8")

BASE = commun.BASE
ICI = Path(__file__).resolve().parent
MODELES = ICI / "experience_reelle" / "modeles"
ENTREES = BASE / "experience_reelle"
OUT = BASE / "resultats_experience_reelle"
CACHE = OUT / "traces_brutes.jsonl"
ONTOLOGIE = BASE / "learner_ontology_v5.owl"
EXTENSION = ICI / "ontologie_extension_mobile.ttl"
REGLES = ENTREES / "alignment_rules_reel.csv"
REGISTRE = ENTREES / "registre_identites.csv"
JOURNAL = ENTREES / "journal_de_bord.csv"
CATALOGUE = ENTREES / "catalogue_cours.csv"
PROPOSITIONS = BASE / "resultats_alignement_auto" / "propositions_valeurs_a_aligner.csv"

NS = "http://memoire-hayfa.org/learner-ontology#"
O = Namespace(NS)
PLATEFORMES = {"Moodle-Reel": os.environ.get("MOODLE_URL", "http://localhost:8080"),
               "Chamilo-Reel": os.environ.get("CHAMILO_URL", "http://localhost:8082")}
COURT = {"Moodle-Reel": "MoodleReel", "Chamilo-Reel": "ChamiloReel"}
HORS_PERIMETRE = "HORS_PERIMETRE"
VOIDED = "http://adlnet.gov/expapi/verbs/voided"
FUSEAU = timezone(timedelta(hours=1))          # Tunisie : UTC+1, sans heure d'été
TYPES_OK = {"direct", "partiel", "specifique"}
COLONNES_REGLES = ["source", "champ", "valeur", "name", "concept_commun", "type_alignement",
                   "justification", "origine", "date_decision"]
EXEMPLES_REGISTRE = {"nom_utilisateur_moodle", "adresse.differente@exemple.org"}
# Objets qui désignent une tentative ou une réponse, et non le contenu lui-même :
# le contenu à recommander est alors l'activité qui les contient (le quiz, la discussion).
TYPES_ENVELOPPES = {"attempt", "question", "forum-reply", "cmi.interaction"}
TYPES_CADRE = {"course", "lms", "section", "attempt", ""}

# Libellés français des verbes et des types d'activité les plus courants, pour les
# descriptions neutres que lit le script 21 (aucun nom de concept n'y figure).
VERBES_FR = {"viewed": "a consulté", "answered": "a répondu", "completed": "a terminé",
             "complete": "a terminé", "started": "a commencé", "start": "a commencé",
             "submit": "a soumis", "submitted": "a soumis", "login": "s'est connecté",
             "logout": "s'est déconnecté", "create": "a créé", "created": "a créé",
             "replied": "a répondu dans une discussion", "commented": "a commenté",
             "scored": "a obtenu une note", "registered": "s'est inscrit", "launched": "a lancé",
             "searched": "a cherché", "edited": "a modifié", "downloaded": "a téléchargé"}
TYPES_FR = {"page": "page de cours", "resource": "ressource", "link": "lien externe",
            "assessment": "test", "attempt": "tentative de test", "question": "question",
            "course": "cours", "lms": "plateforme", "forum": "forum", "discussion": "discussion",
            "forum-reply": "réponse dans un forum", "lesson": "parcours", "book": "livre",
            "collection": "dossier", "assignment": "devoir", "glossary": "glossaire",
            "media": "média", "section": "section du cours", "webpage": "étiquette"}

# Critères fixés avant la collecte (PROTOCOLE_ETUDE.md, 6 octobre 2026). Ne pas modifier.
SEUIL_EXPLOITABLES = 0.95      # C1 : part des déclarations exploitables, par plateforme
SEUIL_ALIGNES = 0.80           # C2 : part des déclarations de la participante alignées
SEUIL_JOURNAL = 0.90           # C4 : part des séances du journal retrouvées dans les traces

REQ_RECONCILIATION = f"""PREFIX : <{NS}>
# Réconciliation : un compte désigne l'étudiant qui partage son identifiant institutionnel
CONSTRUCT {{ ?compte :accountOf ?etudiant }}
WHERE {{
  ?compte   a :PlatformAccount ; :institutionalId ?id .
  ?etudiant a :Student         ; :institutionalId ?id .
}}"""
REQ_CHAINE = f"""PREFIX : <{NS}>
# Chaîne de propriétés de l'ontologie, matérialisée : viaAccount o accountOf -> hasLearner
CONSTRUCT {{ ?e :hasLearner ?personne }}
WHERE {{ ?e :viaAccount ?compte . ?compte :accountOf ?personne . }}"""
REQ_MULTI = f"""PREFIX : <{NS}>
SELECT ?apprenant (COUNT(DISTINCT ?plateforme) AS ?plateformes) (COUNT(?e) AS ?evenements)
WHERE {{ ?e :hasLearner ?apprenant ; :hasPlatform/:platformName ?plateforme . }}
GROUP BY ?apprenant
HAVING (COUNT(DISTINCT ?plateforme) >= 2)"""


# ---------------------------------------------------------------------------
# Outils
# ---------------------------------------------------------------------------
def local(x) -> str:
    s = str(x or "").rstrip("/")
    for sep in ("#", "/"):
        if sep in s:
            s = s.rsplit(sep, 1)[-1]
    return s


def sans_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def S(v) -> Literal:
    return Literal(str(v), datatype=XSD.string)


def premier_texte(carte) -> str:
    """Premier libellé d'une carte de langues. Chamilo y laisse des entités HTML (« &#233; ») :
    elles sont décodées pour l'affichage ; identifiants, verbes et types ne sont pas touchés."""
    if isinstance(carte, dict) and carte:
        return html.unescape(str(next(iter(carte.values())))).strip()
    return ""


def iri_sure(u: str) -> URIRef:
    """IRI utilisable en Turtle : les caractères interdits sont encodés."""
    return URIRef(quote(u, safe=":/?#[]@!$&'()*+,;=%-._~"))


def lire_csv_souple(chemin: Path) -> list[dict]:
    """CSV à point-virgule, en UTF-8 ou dans l'encodage d'Excel sous Windows."""
    if chemin.suffix.lower() in (".xlsx", ".xlsm", ".xls"):
        raise SystemExit(f"{chemin.name} est un classeur Excel : cette étape attend un fichier CSV.")
    lignes = None
    for enc in ("utf-8-sig", "cp1252"):
        try:
            with open(chemin, encoding=enc, newline="") as f:
                lignes = list(csv.DictReader(f, delimiter=";"))
            break
        except UnicodeDecodeError:
            continue
    if lignes is None:
        raise SystemExit(f"{chemin.name} : encodage illisible (ni UTF-8 ni Windows-1252).")
    for i, r in enumerate(lignes, 2):
        if None in r:
            raise SystemExit(f"{chemin.name}, ligne {i} : trop de colonnes "
                             "(un point-virgule dans un texte ?). Remplacez-le par une virgule.")
    return [{k.strip(): (v or "").strip() for k, v in r.items()} for r in lignes]


def ecrire_csv(chemin: Path, lignes: list[dict], colonnes: list[str]) -> None:
    with open(chemin, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=colonnes, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(lignes)


def pct(a, b) -> str:
    return f"{100 * a / b:.1f} %".replace(".", ",") if b else "—"


def tableau_md(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lignes = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        lignes.append("| " + " | ".join(str(r[c]).replace("|", "/") for c in cols) + " |")
    return "\n".join(lignes)


def preparer_entrees() -> None:
    """Au premier lancement, copie les modèles dans le dossier des données."""
    ENTREES.mkdir(parents=True, exist_ok=True)
    copies = []
    for nom in ("registre_identites.csv", "journal_de_bord.csv", "catalogue_cours.csv"):
        if not (ENTREES / nom).exists() and (MODELES / nom).exists():
            shutil.copy(MODELES / nom, ENTREES / nom)
            copies.append(nom)
    if copies:
        print(f"Modèles copiés dans {ENTREES} : {', '.join(copies)}. Complétez-les ; "
              "ils contiennent vos identifiants, ne les publiez pas.")


# ---------------------------------------------------------------------------
# 1. Lecture des déclarations
# ---------------------------------------------------------------------------
def depuis_iso(jour: str) -> str:
    d = datetime.fromisoformat(jour).replace(tzinfo=FUSEAU)
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def lire_lrs(depuis: str | None) -> list[dict]:
    import requests
    url = commun.url_statements()
    params = {"limit": 500}
    if depuis:
        params["since"] = depuis_iso(depuis)
        print(f"Lecture du LRS : déclarations reçues depuis le {depuis}")
    else:
        print("EXPERIENCE_DEBUT absent du fichier .env : lecture de tout le LRS (plus long).")
    decl, pages = [], 0
    with requests.Session() as s:
        s.auth = (commun.KEY, commun.SECRET)
        s.headers.update({"X-Experience-API-Version": "1.0.3"})
        r = s.get(url, params=params, timeout=60)
        while True:
            r.raise_for_status()
            corps = r.json()
            decl += corps.get("statements", [])
            pages += 1
            if pages % 20 == 0:
                print(f"  {pages} pages, {len(decl):,} déclarations".replace(",", " "))
            suivante = commun.page_suivante(corps.get("more"))
            if not suivante:
                break
            r = s.get(suivante, timeout=60)
    print(f"  {len(decl):,} déclarations lues ({pages} pages)".replace(",", " "))
    return decl


def charger_declarations(args) -> list[dict]:
    if args.fichier:
        chemin = Path(args.fichier)
    elif args.hors_ligne:
        chemin = CACHE
        if not chemin.exists():
            raise SystemExit(f"{chemin} absent : lancez d'abord le script sans --hors-ligne.")
    else:
        decl = lire_lrs(args.depuis or os.environ.get("EXPERIENCE_DEBUT", "").strip() or None)
        OUT.mkdir(parents=True, exist_ok=True)
        with open(CACHE, "w", encoding="utf-8") as f:
            for d in decl:
                f.write(json.dumps(d, ensure_ascii=False) + "\n")
        return decl
    with open(chemin, encoding="utf-8") as f:
        decl = [json.loads(l) for l in f if l.strip()]
    print(f"Déclarations lues dans {chemin.name} : {len(decl):,}".replace(",", " "))
    return decl


# ---------------------------------------------------------------------------
# 2. Normalisation : une ligne par déclaration des deux plateformes
# ---------------------------------------------------------------------------
def activites_du_contexte(d: dict) -> list[dict]:
    ca = (d.get("context") or {}).get("contextActivities") or {}
    res = []
    for cle in ("parent", "grouping", "category", "other"):
        v = ca.get(cle) or []
        res += [v] if isinstance(v, dict) else list(v)
    return res


def plateforme_de(d: dict) -> str | None:
    acteur = d.get("actor") or {}
    urls = [(acteur.get("account") or {}).get("homePage"), (d.get("object") or {}).get("id")]
    urls += [a.get("id") for a in activites_du_contexte(d)]
    for nom, url in PLATEFORMES.items():
        base = url.rstrip("/")
        if any(u and (u.rstrip("/") == base or u.startswith(base + "/") or u.startswith(base + "?"))
               for u in urls):
            return nom
    return None


def norm_mbox(x: str) -> str:
    x = x.strip().lower()
    return x if x.startswith("mailto:") else "mailto:" + x


def cle_acteur(a: dict) -> tuple[str, str] | None:
    """Identifiant xAPI de l'acteur : (type, valeur normalisée)."""
    if a.get("mbox"):
        return ("mbox", norm_mbox(a["mbox"]))
    if a.get("mbox_sha1sum"):
        return ("mbox_sha1sum", a["mbox_sha1sum"].lower())
    acc = a.get("account") or {}
    if acc.get("name"):
        return ("account", f"{str(acc.get('homePage', '')).rstrip('/')}|{acc['name']}")
    if a.get("openid"):
        return ("openid", a["openid"])
    return None


def iri_compte(plat: str, cle: tuple[str, str]) -> URIRef:
    typ, val = cle
    if typ == "account":
        suffixe = re.sub(r"[^A-Za-z0-9_-]", "_", val.split("|", 1)[1])
    else:                       # adresse électronique : seule son empreinte entre dans le graphe
        suffixe = typ + "_" + hashlib.sha1(val.encode("utf-8")).hexdigest()[:12]
    return O[f"Account_{COURT[plat]}_{suffixe}"]


def masquer(cle: tuple[str, str]) -> str:
    typ, val = cle
    if typ == "mbox":
        adr = val[len("mailto:"):]
        nom, _, dom = adr.partition("@")
        return f"mbox {nom[:1]}***@{dom}"
    if typ == "account":
        return "account " + val.replace("|", " / ")
    return f"{typ} {val[:8]}…"


def contenu_de(d: dict, typ: str) -> tuple[str, str]:
    """Contenu pédagogique visé : l'objet, ou l'activité qui contient une tentative ou une réponse."""
    obj = d.get("object") or {}
    if typ in TYPES_ENVELOPPES:
        for a in activites_du_contexte(d):
            t = local((a.get("definition") or {}).get("type", ""))
            if a.get("id") and t not in TYPES_CADRE and t not in TYPES_ENVELOPPES:
                return a["id"], premier_texte((a.get("definition") or {}).get("name"))
    return obj.get("id", ""), premier_texte((obj.get("definition") or {}).get("name"))


def horodatage_utc(x) -> str | None:
    if not x:
        return None
    try:
        t = pd.Timestamp(x)
        t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
        return t.strftime("%Y-%m-%dT%H:%M:%SZ")
    except (ValueError, TypeError):
        return None


def normaliser(decl: list[dict]) -> tuple[pd.DataFrame, Counter]:
    annulees = {(d.get("object") or {}).get("id") for d in decl
                if (d.get("verb") or {}).get("id") == VOIDED}
    vus, lignes, ecartees = set(), [], Counter()
    for d in decl:
        plat = plateforme_de(d)
        if plat is None:
            ecartees["autre source (OULAD, Jo Wilder, mobile simulée...)"] += 1
            continue
        if (d.get("verb") or {}).get("id") == VOIDED:
            ecartees["déclaration d'annulation"] += 1
            continue
        sid = d.get("id")
        if sid in annulees:
            ecartees["déclaration annulée"] += 1
            continue
        if sid and sid in vus:
            ecartees["doublon"] += 1
            continue
        vus.add(sid)
        verbe_iri = (d.get("verb") or {}).get("id", "")
        obj = d.get("object") or {}
        defn = obj.get("definition") or {}
        type_iri = defn.get("type", "")
        typ = local(type_iri) if type_iri else "sans_type"
        cle = cle_acteur(d.get("actor") or {})
        cours = next((a["id"] for a in activites_du_contexte(d)
                      if a.get("id") and local((a.get("definition") or {}).get("type", "")) == "course"), "")
        res = d.get("result") or {}
        sc = res.get("score") or {}
        echelle = sc.get("scaled")
        if echelle is None and sc.get("raw") is not None and sc.get("max"):
            echelle = float(sc["raw"]) / float(sc["max"])
        contenu, nom_contenu = contenu_de(d, typ)
        ts = horodatage_utc(d.get("timestamp"))
        manque = [n for n, ok in [("id", sid), ("acteur", cle), ("verbe", verbe_iri),
                                  ("objet", obj.get("id")), ("horodatage", ts)] if not ok]
        lignes.append({
            "id": sid or "", "plateforme": plat,
            "acteur_type": cle[0] if cle else "", "acteur_cle": "|".join(cle) if cle else "",
            "compte": local(iri_compte(plat, cle)) if cle else "",
            "verbe": local(verbe_iri), "verbe_iri": verbe_iri,
            "verbe_affiche": premier_texte((d.get("verb") or {}).get("display")),
            "type": typ, "type_iri": type_iri,
            "activite": obj.get("id", ""), "nom_activite": premier_texte(defn.get("name")),
            "contenu": contenu, "nom_contenu": nom_contenu or premier_texte(defn.get("name")),
            "cours": cours, "session": (d.get("context") or {}).get("registration", "") or "",
            "horodatage": ts, "stocke": horodatage_utc(d.get("stored")),
            "score_brut": sc.get("raw"), "score_max": sc.get("max"), "score_echelle": echelle,
            "succes": res.get("success"), "type_present": bool(type_iri),
            "exploitable": not manque, "manque": " ".join(manque),
        })
    return pd.DataFrame(lignes), ecartees


# ---------------------------------------------------------------------------
# Inventaire (étape 1)
# ---------------------------------------------------------------------------
def lire_regles(chemin: Path = REGLES) -> list[dict]:
    if not chemin.exists():
        return []
    regles = lire_csv_souple(chemin)
    manquantes = set(COLONNES_REGLES[:7]) - set(regles[0]) if regles else set()
    if manquantes:
        raise SystemExit(f"{chemin.name} : colonnes absentes : {', '.join(sorted(manquantes))}")
    return [r for r in regles if r["champ"] == "verb"]


def index_regles(regles: list[dict]) -> dict:
    return {(r["source"], r["valeur"], r["name"]): r for r in regles}


def inventaire(df: pd.DataFrame, ecartees: Counter) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    regles = index_regles(lire_regles())
    if df.empty:
        raise SystemExit("Aucune déclaration de Moodle ou de Chamilo dans le LRS pour cette période. "
                         "Vérifiez la configuration des plugins (GUIDE_INSTALLATION.md, étape de contrôle) "
                         "et les adresses MOODLE_URL et CHAMILO_URL du fichier .env.")
    inv = (df.groupby(["plateforme", "verbe", "type"])
           .agg(nb=("id", "size"), comptes=("acteur_cle", "nunique"),
                verbe_iri=("verbe_iri", "first"), type_iri=("type_iri", "first"),
                verbe_affiche=("verbe_affiche", "first"),
                exemples=("nom_activite", lambda s: " | ".join(sorted({x for x in s if x})[:3])))
           .reset_index().sort_values(["plateforme", "nb"], ascending=[True, False]))
    inv["regle"] = [regles.get((p, v, t), {}).get("concept_commun", "")
                    for p, v, t in zip(inv["plateforme"], inv["verbe"], inv["type"])]
    inv.to_csv(OUT / "inventaire_valeurs.csv", sep=";", index=False)

    nouvelles = inv[inv["regle"] == ""]
    valeurs = []
    for r in nouvelles.itertuples(index=False):
        verbe = VERBES_FR.get(r.verbe, r.verbe_affiche or r.verbe)
        typ = TYPES_FR.get(r.type, r.type)
        desc = f"Action « {verbe} » (verbe xAPI {r.verbe}) sur un élément de type « {typ} » (type xAPI {r.type})"
        if r.exemples:
            desc += f", par exemple : {r.exemples}"
        valeurs.append({"source": r.plateforme, "champ": "verb", "valeur": r.verbe, "name": r.type,
                        "description": re.sub(r"[;\r\n]+", ",", desc)})
    ecrire_csv(OUT / "valeurs_a_aligner.csv", valeurs, ["source", "champ", "valeur", "name", "description"])

    comptes = (df.groupby(["plateforme", "acteur_cle"]).size().rename("declarations").reset_index())
    comptes["compte"] = [masquer(tuple(k.split("|", 1))) if k else "(acteur absent)"
                         for k in comptes["acteur_cle"]]
    L = ["# Inventaire des traces réelles", "",
         f"Déclarations des deux plateformes : **{len(df)}** ; écartées : "
         + (", ".join(f"{k} {v}" for k, v in ecartees.items()) or "aucune") + ".", "",
         "## Par plateforme", "",
         tableau_md(df.groupby("plateforme").agg(declarations=("id", "size"),
                                                 comptes=("acteur_cle", "nunique"),
                                                 premiere=("horodatage", "min"),
                                                 derniere=("horodatage", "max")).reset_index()), "",
         "## Comptes vus (pour remplir registre_identites.csv)", "",
         tableau_md(comptes[["plateforme", "compte", "declarations"]]), "",
         "## Vocabulaire : verbe x type d'activité", "",
         tableau_md(inv[["plateforme", "verbe", "type", "nb", "comptes", "exemples", "regle"]]), "",
         f"**{len(nouvelles)}** couples sans règle, écrits dans `valeurs_a_aligner.csv`. Étape suivante :", "",
         "```",
         f"python 21_alignement_automatique.py --proposer \"{OUT / 'valeurs_a_aligner.csv'}\"",
         "```", "",
         "Puis remplissez `decision`, `type_alignement` et `justification` dans "
         "`resultats_alignement_auto/propositions_valeurs_a_aligner.csv`, sans regarder vos profils, "
         "et lancez `python 23_experience_reelle.py --valider-regles`.", ""]
    (OUT / "inventaire.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L[:12]))
    print(inv[["plateforme", "verbe", "type", "nb", "regle"]].to_string(index=False))
    print(f"\n{len(nouvelles)} couples sans règle -> {OUT / 'valeurs_a_aligner.csv'}")
    print(f"Inventaire complet : {OUT / 'inventaire.md'}")


# ---------------------------------------------------------------------------
# Validation des règles (étape 2)
# ---------------------------------------------------------------------------
def valider_regles(chemin: Path) -> None:
    if not chemin.exists():
        raise SystemExit(f"{chemin} introuvable : lancez d'abord le script 21 avec --proposer.")
    if chemin.suffix.lower() in (".xlsx", ".xlsm"):
        # Classeur de décisions : onglet « decisions », mêmes colonnes que le CSV des propositions
        feuille = pd.read_excel(chemin, sheet_name="decisions", dtype=str).fillna("")
        props = [{str(k).strip(): str(v).strip() for k, v in r.items()} for r in feuille.to_dict("records")]
    else:
        props = lire_csv_souple(chemin)
    existantes = lire_regles() if REGLES.exists() else []
    connues = {(r["source"], r["champ"], r["valeur"], r["name"]): r for r in existantes}
    nouvelles, erreurs, conflits, attente, accord = [], [], [], 0, []
    aujourd_hui = date.today().isoformat()
    for i, r in enumerate(props, 2):
        dec = r.get("decision", "")
        if not dec:
            attente += 1
            continue
        d_norm = sans_accents(dec).upper().replace(" ", "_")
        if d_norm in ("AUCUN", "AUCUNE", "HORS_PERIMETRE"):
            concept = HORS_PERIMETRE
        elif dec in pz.CONCEPTS:
            concept = dec
        else:
            erreurs.append(f"ligne {i} : décision « {dec} » inconnue (un concept commun, ou AUCUN)")
            continue
        typ = sans_accents(r.get("type_alignement", "")).lower()
        if concept != HORS_PERIMETRE and typ not in TYPES_OK:
            erreurs.append(f"ligne {i} : type_alignement « {r.get('type_alignement', '')} » "
                           "(direct, partiel ou specifique)")
            continue
        if not r.get("justification"):
            erreurs.append(f"ligne {i} : justification vide")
            continue
        cle = (r["source"], r["champ"], r["valeur"], r["name"])
        if concept != HORS_PERIMETRE:
            props3 = [r.get(f"proposition_{k}", "") for k in (1, 2, 3)]
            accord.append({"source": r["source"], "valeur": r["valeur"], "name": r["name"],
                           "decision": concept, "proposition_1": props3[0],
                           "premiere_juste": concept == props3[0], "parmi_trois": concept in props3,
                           "marge": r.get("marge", "")})
        if cle in connues:
            if connues[cle]["concept_commun"] != concept:
                conflits.append(f"{'/'.join(cle)} : déjà {connues[cle]['concept_commun']}, "
                                f"proposé maintenant {concept}")
            continue
        nouvelles.append({"source": r["source"], "champ": r["champ"], "valeur": r["valeur"],
                          "name": r["name"], "concept_commun": concept,
                          "type_alignement": typ if concept != HORS_PERIMETRE else "",
                          "justification": r["justification"],
                          "origine": r.get("origine") or "proposée automatiquement, validée par l'experte",
                          "date_decision": aujourd_hui})
    if erreurs:
        raise SystemExit("Rien n'a été écrit. À corriger dans " + chemin.name + " :\n  - "
                         + "\n  - ".join(erreurs))
    ENTREES.mkdir(parents=True, exist_ok=True)
    ecrire_csv(REGLES, existantes + nouvelles, COLONNES_REGLES)
    OUT.mkdir(parents=True, exist_ok=True)
    if accord:
        pd.DataFrame(accord).to_csv(OUT / "accord_propositions.csv", sep=";", index=False)
    print(f"Règles ajoutées : {len(nouvelles)} ; déjà présentes : {len(existantes)} ; "
          f"valeurs encore sans décision : {attente}.")
    print(f"Fichier des règles : {REGLES}")
    for c in conflits:
        print(f"  Conflit non modifié (à trancher à la main dans {REGLES.name}) : {c}")
    if accord:
        a = pd.DataFrame(accord)
        print(f"Accord des propositions automatiques avec vos décisions ({len(a)} valeurs alignées) : "
              f"première proposition {int(a['premiere_juste'].sum())}/{len(a)}, "
              f"décision parmi les trois {int(a['parmi_trois'].sum())}/{len(a)}.")


# ---------------------------------------------------------------------------
# 3. Analyse : registre, graphe, contrôles
# ---------------------------------------------------------------------------
def lire_registre() -> pd.DataFrame:
    if not REGISTRE.exists():
        raise SystemExit(f"{REGISTRE} introuvable.")
    lignes = lire_csv_souple(REGISTRE)
    if not lignes:
        raise SystemExit(f"{REGISTRE.name} est vide : indiquez vos identifiants sur chaque plateforme.")
    if any(r["identifiant"] in EXEMPLES_REGISTRE for r in lignes):
        raise SystemExit(f"{REGISTRE.name} contient encore les exemples : remplacez-les par vos identifiants.")
    reg = pd.DataFrame(lignes)
    inconnues = set(reg["plateforme"]) - set(PLATEFORMES)
    if inconnues:
        raise SystemExit(f"{REGISTRE.name} : plateforme inconnue {inconnues} (Moodle-Reel ou Chamilo-Reel).")
    cles = []
    for r in reg.itertuples(index=False):
        if r.type_identifiant == "account":
            cles.append(("account", f"{r.homepage.rstrip('/')}|{r.identifiant}"))
        elif r.type_identifiant == "mbox":
            cles.append(("mbox", norm_mbox(r.identifiant)))
        else:
            raise SystemExit(f"{REGISTRE.name} : type_identifiant « {r.type_identifiant} » (account ou mbox).")
    reg["cle"] = ["|".join(c) for c in cles]
    reg["compte"] = [local(iri_compte(p, c)) for p, c in zip(reg["plateforme"], cles)]
    reg["derive"] = False
    sha = reg[reg["type_identifiant"] == "mbox"].copy()      # même adresse, transmise sous forme d'empreinte
    if len(sha):
        sha["cle"] = ["mbox_sha1sum|" + hashlib.sha1(k.split("|", 1)[1].encode()).hexdigest()
                      for k in sha["cle"]]
        sha["compte"] = [local(iri_compte(p, tuple(k.split("|", 1))))
                         for p, k in zip(sha["plateforme"], sha["cle"])]
        sha["derive"] = True
        reg = pd.concat([reg, sha], ignore_index=True)
    return reg


def numero_premiere_regle() -> int:
    """Les règles réelles suivent les 43 règles du mémoire et celles de la source mobile."""
    n = 43
    if ONTOLOGIE.exists():
        txt = ONTOLOGIE.read_text(encoding="utf-8", errors="ignore")
        n = max([int(x) for x in re.findall(r"Rule_(\d+)_", txt)] or [43])
    mob = ICI / "alignment_rules_mobile.csv"
    if mob.exists():
        n += sum(1 for _ in open(mob, encoding="utf-8")) - 1
    return n + 1


def construire_graphe(df: pd.DataFrame, regles: list[dict], registre: pd.DataFrame) -> tuple[Graph, Graph, dict]:
    g = Graph()
    g.bind("", O)
    for plat in sorted(df["plateforme"].unique()):
        p = O[f"Platform_{COURT[plat]}"]
        g.add((p, RDF.type, O.Platform))
        g.add((p, O.platformName, S(plat)))
        g.add((p, O.isSimulated, Literal(False)))
    for i, r in enumerate([r for r in regles if r["concept_commun"] != HORS_PERIMETRE],
                          numero_premiere_regle()):
        ru = O[re.sub(r"[^A-Za-z0-9_-]", "_", f"Rule_{i:02d}_{COURT.get(r['source'], r['source'])}"
                                                f"_{r['valeur']}_{r['name']}")]
        g.add((ru, RDF.type, OWL.NamedIndividual))
        g.add((ru, RDF.type, O.AlignmentRule))
        for prop, v in [("ruleSource", r["source"]), ("ruleField", r["champ"]),
                        ("ruleValue", r["valeur"]), ("ruleName", r["name"]),
                        ("targetConcept", r["concept_commun"]),
                        ("alignmentType", r["type_alignement"]), ("justification", r["justification"])]:
            g.add((ru, O[prop], S(v)))

    comptes, activites, sessions = set(), set(), set()
    for r in df[df["statut"] == "aligné"].itertuples(index=False):
        plat = O[f"Platform_{COURT[r.plateforme]}"]
        ev = O[f"Event_{COURT[r.plateforme]}_" + re.sub(r"[^A-Za-z0-9]", "", r.id)]
        compte = O[r.compte]
        act = iri_sure(r.activite)
        g.add((ev, RDF.type, O.LearningEvent))
        g.add((ev, RDF.type, O[r.concept]))                     # double typage
        g.add((ev, O.viaAccount, compte))                        # identité d'origine
        g.add((ev, O.hasActivity, act))
        g.add((ev, O.hasPlatform, plat))
        g.add((ev, O.sourceVerb, S(r.verbe)))
        g.add((ev, O.sourceName, S(r.type)))
        g.add((ev, O.timestamp, Literal(r.horodatage, datatype=XSD.dateTime)))
        g.add((ev, O.statementId, S(r.id)))
        g.add((ev, O.isSimulated, Literal(False)))
        if r.cours:
            g.add((ev, O.courseRef, S(r.cours)))
        if pd.notna(r.score_echelle):
            g.add((ev, O.scoreScaled, Literal(round(float(r.score_echelle), 4), datatype=XSD.decimal)))
        if pd.notna(r.score_brut):
            g.add((ev, O.scoreRaw, Literal(float(r.score_brut), datatype=XSD.decimal)))
        if pd.notna(r.score_max):
            g.add((ev, O.scoreMax, Literal(float(r.score_max), datatype=XSD.decimal)))
        if r.succes is not None and pd.notna(r.succes):
            g.add((ev, O.success, Literal(bool(r.succes))))
        if r.session:                                           # Moodle : la session de connexion
            se = O[f"Session_{COURT[r.plateforme]}_" + re.sub(r"[^A-Za-z0-9]", "", r.session)]
            g.add((ev, O.inSession, se))
            if se not in sessions:
                sessions.add(se)
                g.add((se, RDF.type, O.LearningSession))
                g.add((se, O.sessionId, S(r.session)))
        if compte not in comptes:
            comptes.add(compte)
            g.add((compte, RDF.type, O.PlatformAccount))
        if act not in activites:
            activites.add(act)
            g.add((act, RDF.type, O.Activity))
            g.add((act, O.isPartOf, plat))
            if r.nom_activite:
                g.add((act, RDFS.label, Literal(r.nom_activite)))

    # Identités : registre, réconciliation, apprenants non identifiés, chaîne de propriétés
    gi = Graph()
    gi.bind("", O)
    vus_dans_traces = {local(c) for c in comptes}
    for r in registre.drop_duplicates("compte").itertuples(index=False):
        if r.derive and r.compte not in vus_dans_traces:
            continue
        etu = O["Student_" + re.sub(r"[^A-Za-z0-9_-]", "_", r.id_institutionnel)]
        gi.add((etu, RDF.type, O.Student))
        gi.add((etu, O.institutionalId, S(r.id_institutionnel)))
        gi.add((O[r.compte], RDF.type, O.PlatformAccount))
        gi.add((O[r.compte], O.institutionalId, S(r.id_institutionnel)))
    n_lies = 0
    for t in list(gi.query(REQ_RECONCILIATION)):
        gi.add(t)
        n_lies += 1
    lies = set(gi.subjects(O.accountOf, None))
    n_non = 0
    for c in sorted(comptes - lies, key=str):
        p = O["UnidentifiedLearner_" + local(c)]
        gi.add((p, RDF.type, O.UnidentifiedLearner))
        gi.add((p, RDF.type, O.Learner))
        gi.add((c, O.accountOf, p))
        n_non += 1
    tmp = Graph()
    tmp += g
    tmp += gi
    n_ch = 0
    for t in list(tmp.query(REQ_CHAINE)):
        gi.add(t)
        n_ch += 1
    return g, gi, {"comptes": len(comptes), "activites": len(activites), "sessions": len(sessions),
                   "relies": n_lies, "non_identifies": n_non, "hasLearner": n_ch}


def coherence(G: Graph, sans_raisonneur: bool) -> pd.DataFrame:
    """HermiT : le graphe est cohérent ; deux erreurs volontaires sont détectées."""
    if sans_raisonneur:
        return pd.DataFrame()
    if not ONTOLOGIE.exists():
        print(f"  {ONTOLOGIE.name} absent : contrôles HermiT non faits (lancez 10b_ontologie_v5.py).")
        return pd.DataFrame()
    try:
        import owlready2
    except ImportError:
        print("  owlready2 absent : contrôles HermiT non faits.")
        return pd.DataFrame()
    probleme = commun.preparer_hermit(owlready2)
    if probleme:
        print("  " + probleme)
        return pd.DataFrame()
    tbox = Graph()
    tbox.parse(ONTOLOGIE, format="xml")
    if EXTENSION.exists():
        tbox.parse(EXTENSION, format="turtle")
    compte = next((c for c, p in G.subject_objects(O.accountOf) if (p, RDF.type, O.Student) in G), None)
    cas = [("1_graphe_experience_reelle", "cohérent", Graph())]
    if compte is not None:
        g2 = Graph()
        autre, etu = O["Student_test_autre"], G.value(compte, O.accountOf)
        for t in [(autre, RDF.type, O.Student), (compte, O.accountOf, autre), (autre, OWL.differentFrom, etu)]:
            g2.add(t)
        cas.append(("2_compte_de_deux_etudiants", "incohérent", g2))
    ev = next(iter(G.subjects(O.inSession, None)), None)
    if ev is not None:
        g3 = Graph()
        g3.add((ev, O.hasLearner, G.value(ev, O.inSession)))
        cas.append(("3_session_traitee_comme_apprenant", "incohérent", g3))
    dossier = OUT / "tests_coherence"
    dossier.mkdir(exist_ok=True)
    lignes = []
    for nom, attendu, ajout in cas:
        g = Graph()
        for src in (tbox, G, ajout):
            g += src
        chemin = dossier / f"test_{nom}.owl"
        g.serialize(chemin, format="xml")
        monde = owlready2.World()
        try:
            commun.charger_owl(monde, chemin)
            owlready2.sync_reasoner_hermit(monde, infer_property_values=False, debug=0)
            obtenu = "cohérent"
        except owlready2.OwlReadyInconsistentOntologyError:
            obtenu = "incohérent"
        except Exception as exc:
            obtenu = f"non vérifié : {type(exc).__name__}"
            print(f"  {nom} : {exc}")
        lignes.append({"cas": nom, "attendu": attendu, "obtenu": obtenu, "conforme": obtenu == attendu})
        print(f"  {nom:36s} attendu {attendu:10s} obtenu {obtenu}")
    res = pd.DataFrame(lignes)
    if res["conforme"].all():
        shutil.rmtree(dossier, ignore_errors=True)
    return res


def comparer_journal(df_p: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Séances notées (jour x plateforme) contre jours où la participante a des traces."""
    if not JOURNAL.exists():
        return pd.DataFrame(), {}
    j = pd.DataFrame(lire_csv_souple(JOURNAL))
    if j.empty:
        return pd.DataFrame(), {}
    iso = pd.to_datetime(j["date"], format="%Y-%m-%d", errors="coerce")
    j["date"] = iso.fillna(pd.to_datetime(j["date"], format="%d/%m/%Y", errors="coerce")).dt.date.astype(str)
    j["plateforme"] = ["Moodle-Reel" if "moodle" in x.lower() else "Chamilo-Reel" if "chamilo" in x.lower()
                       else x for x in j["plateforme"]]
    notees = set(zip(j["date"], j["plateforme"]))
    t = df_p.assign(date=(pd.to_datetime(df_p["horodatage"], utc=True) + pd.Timedelta(hours=1))
                    .dt.date.astype(str))
    traces = t.groupby(["date", "plateforme"]).size()
    lignes = [{"date": d, "plateforme": p, "dans_le_journal": (d, p) in notees,
               "declarations": int(traces.get((d, p), 0))}
              for d, p in sorted(notees | set(traces.index))]
    res = pd.DataFrame(lignes)
    n_notees = len(notees)
    retrouvees = sum(1 for d, p in notees if traces.get((d, p), 0) > 0)
    return res, {"seances": n_notees, "retrouvees": retrouvees,
                 "traces_sans_seance": int(((~res["dans_le_journal"]) & (res["declarations"] > 0)).sum())}


# ---------------------------------------------------------------------------
# Profils et personnalisation
# ---------------------------------------------------------------------------
def reference_oulad(sans_reference: bool):
    """Groupe de référence : apprenants ayant réussi, dans le graphe à trois sources (script 19)."""
    if sans_reference:
        return None, "non utilisé (--sans-reference)"
    try:
        m22 = importlib.import_module("22_personnalisation")
        g = m22.charger()
        c, r, s, _ = m22.tables(g)
    except SystemExit as e:
        return None, f"indisponible ({e})"
    ref = pz.reference(pz.profils(c), r, pz.score_moyen(s))
    if ref is None:
        return None, "indisponible (moins de 10 apprenants ayant réussi)"
    return ref, f"{ref['n']} apprenants ayant réussi (Pass ou Distinction), graphe à trois sources"


def contenus_reels(personne: str, concept: str, al: pd.DataFrame, catalogue: pd.DataFrame,
                   regles: list[dict], n: int = pz.N_CONTENUS) -> list[dict]:
    """Contenus non encore ouverts, sur chaque plateforme de la personne, rattachés au concept."""
    mes = al[al["personne"] == personne]
    deja = set(mes["contenu"])
    sortie = []
    for plat in sorted(mes["plateforme"].unique()):
        cand = al[(al["plateforme"] == plat) & (al["concept"] == concept) & ~al["contenu"].isin(deja)]
        rang = (cand.groupby("contenu").agg(nom=("nom_contenu", "first"), comptes=("compte", "nunique"))
                .reset_index().sort_values(["comptes", "nom"], ascending=[False, True]))
        props = [(x.contenu, x.nom, "traces") for x in rang.itertuples(index=False)]
        if len(catalogue):
            cat = catalogue[(catalogue["plateforme"] == plat) & (catalogue["concept"] == concept)
                            & ~catalogue["activite"].isin(deja | set(rang["contenu"]))]
            props += [(x.activite, x.nom, "catalogue") for x in cat.itertuples(index=False)]
        via = ", ".join(sorted(f"{r['valeur']}/{r['name']}" for r in regles
                               if r["source"] == plat and r["concept_commun"] == concept)) or "—"
        for act, nom, origine in props[:n]:
            sortie.append({"plateforme": plat, "contenu": act, "nom": nom, "origine": origine, "regles": via})
    return sortie


def figure_profils(prof: pd.DataFrame, chemin: Path) -> bool:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return False
    concepts = [c for c in pz.CONCEPTS if c in prof.columns and prof[c].sum() > 0]
    fig, ax = plt.subplots(figsize=(8, 0.6 * len(prof) + 1.6))
    gauche = [0.0] * len(prof)
    for c in concepts:
        ax.barh(prof.index, prof[c], left=gauche, label=c.replace("Event", ""))
        gauche = [a + b for a, b in zip(gauche, prof[c])]
    ax.set_xlim(0, 1)
    ax.set_xlabel("Part des événements")
    ax.invert_yaxis()
    ax.legend(fontsize=7, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.25))
    fig.tight_layout()
    fig.savefig(chemin.with_suffix(".pdf"))
    fig.savefig(chemin.with_suffix(".png"), dpi=150)
    plt.close(fig)
    return True


def verdict(ok) -> str:
    return "—" if ok is None else ("satisfait" if ok else "non satisfait")


def analyser(args) -> None:
    preparer_entrees()
    regles = lire_regles()
    if not regles:
        raise SystemExit(f"{REGLES} absent ou vide : faites d'abord l'inventaire (--inventaire), "
                         "le script 21 --proposer, puis --valider-regles.")
    registre = lire_registre()
    OUT.mkdir(parents=True, exist_ok=True)
    decl = charger_declarations(args)
    df, ecartees = normaliser(decl)
    if df.empty:
        raise SystemExit("Aucune déclaration de Moodle ou de Chamilo pour cette période.")

    # --- Alignement --------------------------------------------------------
    idx = index_regles(regles)
    df["concept"] = [idx.get((p, v, t), {}).get("concept_commun")
                     for p, v, t in zip(df["plateforme"], df["verbe"], df["type"])]
    df["statut"] = ["sans règle" if not ok or pd.isna(c) else
                    ("hors périmètre" if c == HORS_PERIMETRE else "aligné")
                    for c, ok in zip(df["concept"], df["exploitable"])]
    df.loc[~df["exploitable"], "statut"] = "non exploitable"
    cle_vers_id = dict(zip(registre["cle"], registre["id_institutionnel"]))
    df["personne"] = [("Student_" + re.sub(r"[^A-Za-z0-9_-]", "_", cle_vers_id[k])) if k in cle_vers_id else None
                      for k in df["acteur_cle"]]
    personnes = sorted(df["personne"].dropna().unique())
    if not personnes:
        raise SystemExit("Aucune déclaration ne correspond au registre : comparez registre_identites.csv "
                         "aux comptes listés dans inventaire.md (lancez --inventaire).")
    df_p = df[df["personne"].notna()]

    # --- Graphe ------------------------------------------------------------
    print("Construction du graphe (modèle v5)…")
    g, gi, st = construire_graphe(df, regles, registre)
    G = Graph()
    G.bind("", O)
    G += g
    G += gi
    G.serialize(OUT / "graphe_experience_reelle.ttl", format="turtle")
    print(f"  {len(G):,} triplets ; {st['comptes']} comptes ; {st['relies']} reliés par le registre ; "
          f"{st['non_identifies']} non identifiés ; {st['hasLearner']} liens hasLearner déduits"
          .replace(",", " "))

    # --- Contrôles ---------------------------------------------------------
    emission = (df.groupby("plateforme").agg(declarations=("id", "size"), exploitables=("exploitable", "sum"),
                                             avec_type=("type_present", "sum")).reset_index())
    emission["part_exploitables"] = [pct(a, b) for a, b in zip(emission["exploitables"], emission["declarations"])]
    retard = df.dropna(subset=["stocke", "horodatage"]).assign(
        delai=lambda d: (pd.to_datetime(d["stocke"], utc=True) - pd.to_datetime(d["horodatage"], utc=True))
        .dt.total_seconds() / 60)
    if len(retard):
        r = retard.groupby("plateforme")["delai"].agg(["median", lambda s: s.quantile(0.9), "max"])
        r.columns = ["delai_median_min", "delai_p90_min", "delai_max_min"]
        r = r.round(1).astype(str).replace(r"\.", ",", regex=True)
        emission = emission.merge(r.reset_index(), on="plateforme", how="left")
    c1 = all(a >= SEUIL_EXPLOITABLES * b for a, b in zip(emission["exploitables"], emission["declarations"]))

    couverture = (df_p.groupby(["plateforme", "statut"]).size().unstack(fill_value=0).reset_index())
    for col in ("aligné", "hors périmètre", "sans règle", "non exploitable"):
        if col not in couverture:
            couverture[col] = 0
    n_p, n_al = len(df_p), int((df_p["statut"] == "aligné").sum())
    c2 = n_al >= SEUIL_ALIGNES * n_p
    sans_regle = (df[df["statut"] == "sans règle"].groupby(["plateforme", "verbe", "type"]).size()
                  .rename("nb").reset_index())

    ev_p = {O[f"Event_{COURT[r.plateforme]}_" + re.sub(r"[^A-Za-z0-9]", "", r.id)]: r.personne
            for r in df_p[df_p["statut"] == "aligné"].itertuples(index=False)}
    sans_personne = sum(1 for e, p in ev_p.items() if (e, O.hasLearner, O[p]) not in G)
    deux_personnes = sum(1 for c in set(G.subjects(O.accountOf, None))
                         if len(set(G.objects(c, O.accountOf))) > 1)
    comptes_registre = set(registre.loc[~registre["derive"] | registre["compte"].isin(set(df["compte"])), "compte"])
    registre_relies = sum(1 for c in comptes_registre if (O[c], O.accountOf, None) in G)
    multi = pd.DataFrame([[str(v) for v in row] for row in G.query(REQ_MULTI)],
                         columns=["apprenant", "plateformes", "evenements"])
    multi["apprenant"] = multi["apprenant"].map(local)
    print("Contrôles de cohérence (HermiT)…")
    hermit = coherence(G, args.sans_raisonneur)
    c3 = (registre_relies == len(comptes_registre) and deux_personnes == 0 and sans_personne == 0
          and all(p in set(multi["apprenant"]) for p in personnes)
          and (hermit.empty or bool(hermit["conforme"].all())))
    journal, jst = comparer_journal(df_p)
    c4 = None if not jst else (jst["retrouvees"] >= SEUIL_JOURNAL * jst["seances"]
                              and jst["traces_sans_seance"] == 0)

    # --- Profils -----------------------------------------------------------
    al = df[df["statut"] == "aligné"].copy()
    al_p = al[al["personne"].notna()]
    comptes = (al_p.groupby(["personne", "plateforme", "concept"]).size().rename("nb").reset_index()
               .rename(columns={"personne": "apprenant"}))
    ev_sc = al_p[al_p["concept"] == "AssessmentEvent"].copy()
    ev_sc["score"] = [float(s) if pd.notna(s) else
                      (float(bool(ok)) if ok is not None and pd.notna(ok) else None)
                      for s, ok in zip(ev_sc["score_echelle"], ev_sc["succes"])]
    scores = (ev_sc.dropna(subset=["score"]).rename(columns={"personne": "apprenant"})
              [["apprenant", "plateforme", "score"]])
    plats = sorted(al_p["plateforme"].unique())
    lignes_prof = []
    for p in personnes:
        for nom, plat in [(x, x) for x in plats] + [("profil unifié", None)]:
            pr = pz.profils(comptes, plat)
            if p in pr.index:
                lignes_prof.append(pr.loc[p].rename(f"{p} · {nom}"))
    prof = pd.DataFrame(lignes_prof)
    prof.to_csv(OUT / "profils_reels.csv", sep=";", decimal=",")
    fig = prof.drop(columns="total")
    if len(personnes) == 1:              # une seule participante : « Moodle-Reel seul », « profil unifié »
        fig.index = [i.split(" · ", 1)[1] + ("" if i.endswith("profil unifié") else " seul") for i in fig.index]
    fig_ok = figure_profils(fig, OUT / "fig_profils_reels")
    prof_md = prof.copy()
    prof_md["total"] = prof_md["total"].astype(int)
    for c in pz.CONCEPTS:
        prof_md[c] = prof_md[c].map(lambda x: pct(x, 1) if x else "·")
    prof_md = prof_md.loc[:, (prof_md != "·").any()]
    prof_md.columns = [c.replace("Event", "") for c in prof_md.columns]
    vis = comptes.groupby(["apprenant", "plateforme"])["nb"].sum().unstack(fill_value=0)
    vis_part = vis.div(vis.sum(axis=1), axis=0)
    seuls = []
    for p in personnes:
        cp = comptes[comptes["apprenant"] == p].groupby("concept")["plateforme"].agg(set)
        seuls += [{"personne": p, "concept": c, "plateforme": next(iter(s))} for c, s in cp.items() if len(s) == 1]

    # --- Personnalisation --------------------------------------------------
    catalogue = pd.DataFrame(lire_csv_souple(CATALOGUE)) if CATALOGUE.exists() else pd.DataFrame()
    if len(catalogue) and not {"plateforme", "activite", "nom", "concept"} <= set(catalogue.columns):
        catalogue = pd.DataFrame()
    print("Groupe de référence pour la personnalisation…")
    ref, ref_txt = reference_oulad(args.sans_reference)
    print(f"  {ref_txt}")
    perso, recos = [], []
    for p in personnes:
        uni = pz.diagnostic(p, pz.profils(comptes), ref, pz.score_moyen(scores))
        r_uni = {e["concept"] for e in uni["ecarts"]}
        for plat in plats:
            mono = pz.diagnostic(p, pz.profils(comptes, plat), ref, pz.score_moyen(scores, plat))
            r_mono = {e["concept"] for e in mono["ecarts"]}
            dispo = mono["disponible"] and uni["disponible"]
            if not dispo:
                perso.append({"personne": p, "profil_separe": plat, "disponible": False,
                              "recos_profil_separe": "profil ou référence indisponible"})
                continue
            perso.append({"personne": p, "profil_separe": plat, "disponible": True,
                          "recos_profil_separe": ", ".join(pz.CONCEPTS_APPRENTISSAGE[c] for c in sorted(r_mono)) or "aucune",
                          "recos_profil_unifie": ", ".join(e["libelle"] for e in uni["ecarts"]) or "aucune",
                          "evitees": ", ".join(pz.CONCEPTS_APPRENTISSAGE[c] for c in sorted(r_mono - r_uni)) or "aucune",
                          "nouvelles": ", ".join(pz.CONCEPTS_APPRENTISSAGE[c] for c in sorted(r_uni - r_mono)) or "aucune",
                          "alerte_score_separe": mono["alerte_score"], "alerte_score_unifie": uni["alerte_score"]})
        for e in uni["ecarts"]:
            for c in contenus_reels(p, e["concept"], al, catalogue, regles):
                recos.append({"personne": p, "recommandation": e["libelle"], "concept": e["concept"], **c})
    perso = pd.DataFrame(perso)
    perso.to_csv(OUT / "personnalisation_reelle.csv", sep=";", index=False)
    pd.DataFrame(recos).to_csv(OUT / "recommandations_reelles.csv", sep=";", index=False)
    colonnes_traces = ["id", "plateforme", "compte", "personne", "verbe", "type", "concept", "statut",
                       "activite", "nom_activite", "contenu", "cours", "horodatage", "stocke",
                       "score_echelle", "succes"]
    df[colonnes_traces].to_csv(OUT / "traces_normalisees.csv", sep=";", index=False)

    # --- Rapport -----------------------------------------------------------
    criteres = pd.DataFrame([
        {"critère": "C1 émission", "seuil": f"≥ {SEUIL_EXPLOITABLES * 100:.0f} % de déclarations exploitables par plateforme",
         "valeur": " ; ".join(f"{r.plateforme} {r.part_exploitables}" for r in emission.itertuples()),
         "verdict": verdict(c1)},
        {"critère": "C2 alignement", "seuil": f"≥ {SEUIL_ALIGNES * 100:.0f} % des déclarations de la participante alignées, aucune classée par défaut",
         "valeur": f"{n_al} sur {n_p} ({pct(n_al, n_p)})", "verdict": verdict(c2)},
        {"critère": "C3 identité", "seuil": "comptes du registre reliés, 0 compte à deux personnes, 0 événement sans personne, profil multi-plateforme, HermiT conforme",
         "valeur": f"{registre_relies}/{len(comptes_registre)} reliés ; {deux_personnes} ; {sans_personne} ; "
                   f"{sum(p in set(multi['apprenant']) for p in personnes)}/{len(personnes)} multi-plateformes ; "
                   + ("HermiT non lancé" if hermit.empty else f"HermiT {int(hermit['conforme'].sum())}/{len(hermit)}"),
         "verdict": verdict(c3)},
        {"critère": "C4 fidélité au journal", "seuil": f"≥ {SEUIL_JOURNAL * 100:.0f} % des séances notées retrouvées, aucun jour de traces sans séance",
         "valeur": (f"{jst['retrouvees']}/{jst['seances']} ; {jst['traces_sans_seance']} jour(s) sans séance"
                    if jst else "journal vide"), "verdict": verdict(c4)},
        {"critère": "C5 personnalisation", "seuil": "descriptif (pas de seuil)", "valeur": "voir section 6", "verdict": "—"},
    ])
    criteres.to_csv(OUT / "verdicts_criteres.csv", sep=";", index=False)
    periode = f"{df['horodatage'].min()} au {df['horodatage'].max()}"
    L = ["# Expérience réelle : traces de Moodle et de Chamilo", "",
         f"> N = {len(personnes)} participante. Les traces sont réelles : émises par les plateformes "
         "elles-mêmes, reçues par le LRS. Les chiffres valident la chaîne sur des données authentiques ; "
         "ils ne permettent aucune généralisation sur les apprenants.", "",
         f"Période : {periode}. Déclarations des deux plateformes : {len(df)} ; écartées : "
         + (", ".join(f"{k} {v}" for k, v in ecartees.items()) or "aucune") + ".", "",
         "## Verdicts des critères fixés avant la collecte", "", tableau_md(criteres), "",
         "## 1. Émission (C1)", "", tableau_md(emission), "",
         "Délais en minutes entre l'action (timestamp) et l'enregistrement par le LRS (stored).", "",
         "## 2. Alignement (C2)", "",
         f"Règles validées : {len(regles)} (dont {sum(r['concept_commun'] == HORS_PERIMETRE for r in regles)} "
         "hors périmètre). Déclarations de la participante :", "", tableau_md(couverture), ""]
    if len(sans_regle):
        L += ["Couples sans règle (comptés et écartés, jamais classés par défaut) :", "", tableau_md(sans_regle), ""]
    if (OUT / "accord_propositions.csv").exists():
        a = pd.read_csv(OUT / "accord_propositions.csv", sep=";")
        L += [f"Propositions automatiques (script 21) contre vos décisions : première proposition juste "
              f"{int(a['premiere_juste'].sum())}/{len(a)}, décision parmi les trois "
              f"{int(a['parmi_trois'].sum())}/{len(a)}.", ""]
    L += ["## 3. Identité (C3)", "",
          f"Comptes vus : {st['comptes']} ; reliés à une personne par le registre (CONSTRUCT) : {st['relies']} ; "
          f"apprenants non identifiés (un par compte hors registre, par exemple l'administrateur) : "
          f"{st['non_identifies']} ; liens hasLearner déduits par la chaîne viaAccount o accountOf : "
          f"{st['hasLearner']} ; sessions Moodle : {st['sessions']}.", "",
          f"- Comptes du registre reliés à leur personne : {registre_relies}/{len(comptes_registre)}",
          f"- Comptes reliés à deux personnes : {deux_personnes}",
          f"- Événements alignés de la participante sans lien vers sa personne : {sans_personne}", "",
          "Apprenants présents sur plusieurs plateformes :", "", tableau_md(multi), ""]
    if not hermit.empty:
        L += ["Cohérence (HermiT) :", "", tableau_md(hermit.replace({True: "oui", False: "non"})), ""]
    L += ["## 4. Fidélité au journal de bord (C4)", ""]
    L += ([tableau_md(journal.replace({True: "oui", False: "non"})), ""] if len(journal)
          else ["Journal de bord vide.", ""])
    L += ["## 5. Profils séparés et profil unifié", "",
          "Part des événements par concept commun, plateforme par plateforme puis toutes plateformes réunies :", "",
          tableau_md(prof_md.reset_index().rename(columns={"index": "profil"})), ""]
    if fig_ok:
        L += ["Figure : `fig_profils_reels.pdf`.", ""]
    L += ["Part du profil que chaque plateforme voit seule :", "",
          tableau_md(vis_part.apply(lambda col: col.map(lambda x: pct(x, 1))).reset_index()), ""]
    if seuls:
        L += ["Concepts visibles sur une seule plateforme (invisibles pour l'autre) :", "",
              tableau_md(pd.DataFrame(seuls)), ""]
    L += ["## 6. Personnalisation (C5, descriptif)", "",
          f"Groupe de référence : {ref_txt}. La même méthode que le script 22 (`personnalisation.py`) "
          "est appliquée au profil de chaque plateforme, puis au profil unifié, avec la même référence.", "",
          "> Illustratif : la référence vient d'OULAD, dont les traces sont agrégées par jour ; les traces "
          "réelles sont des actions isolées. La comparaison profil séparé / profil unifié reste valable, "
          "car les deux utilisent la même référence.", ""]
    if len(perso):
        L += [tableau_md(perso.drop(columns=["disponible"]).fillna("").replace({True: "oui", False: "non"})), ""]
    if recos:
        L += ["Contenus proposés pour les recommandations du profil unifié :", "",
              tableau_md(pd.DataFrame(recos)[["recommandation", "plateforme", "nom", "origine", "regles"]]), ""]
    exemple = al_p.head(1)
    if len(exemple):
        e = exemple.iloc[0]
        L += ["## 7. Traçabilité d'un événement (scénario S3)", "",
              f"Déclaration `{e['id']}` ({e['plateforme']}, {e['horodatage']}) : verbe `{e['verbe']}`, "
              f"type `{e['type']}` -> règle {e['plateforme']}/{e['verbe']}/{e['type']} -> concept "
              f"`{e['concept']}` ; compte `{e['compte']}` -> personne `{e['personne']}`.", ""]
    L += ["## Limites", "",
          "- Une seule participante, qui est aussi l'autrice de l'hypothèse : comportement non représentatif.",
          "- Le contenu des cours et la répartition entre plateformes ont été fixés par le protocole.",
          "- La personnalisation produite n'a pas été suivie d'une mesure d'effet sur l'apprentissage.",
          "- Le registre des identités est tenu à la main, comme le ferait le service informatique d'un "
          "établissement ; la réconciliation n'est pas automatique.", ""]
    (OUT / "rapport_experience_reelle.md").write_text("\n".join(L), encoding="utf-8")
    print()
    print(tableau_md(criteres))
    print(f"\nRésultats écrits dans : {OUT}")
    print("Pour voir ces données dans le tableau de bord :\n"
          f"  python charger_fuseki.py \"{OUT / 'graphe_experience_reelle.ttl'}\"")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--inventaire", action="store_true", help="étape 1 : inventaire du vocabulaire")
    ap.add_argument("--valider-regles", nargs="?", const=str(PROPOSITIONS), default=None,
                    help="étape 2 : vos décisions -> alignment_rules_reel.csv")
    ap.add_argument("--hors-ligne", action="store_true", help="relit traces_brutes.jsonl")
    ap.add_argument("--fichier", help="déclarations à lire (JSON Lines) au lieu du LRS")
    ap.add_argument("--depuis", help="date de début (AAAA-MM-JJ) ; par défaut EXPERIENCE_DEBUT")
    ap.add_argument("--sans-raisonneur", action="store_true")
    ap.add_argument("--sans-reference", action="store_true")
    args = ap.parse_args()
    if args.valider_regles:
        valider_regles(Path(args.valider_regles))
    elif args.inventaire:
        preparer_entrees()
        df, ecartees = normaliser(charger_declarations(args))
        inventaire(df, ecartees)
    else:
        analyser(args)


if __name__ == "__main__":
    main()
