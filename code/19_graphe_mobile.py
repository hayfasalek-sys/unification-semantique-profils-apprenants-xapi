"""
19_graphe_mobile.py
Médiation de la source mobile simulée, réconciliation des identités (modèle v5)
et contrôles du graphe à trois sources.

Modèle d'identité v5 (script 10b) : trois niveaux
  Learner          la personne ; Student (identifiée par l'établissement),
                   UnidentifiedLearner (connue d'une seule plateforme)
  PlatformAccount  l'identifiant de plateforme ; ici MobileAccount
  LearningSession  la session ; GameSession pour Jo Wilder
Un événement mobile garde son identité d'origine (viaAccount -> compte). La
personne lui est attribuée par la chaîne de propriétés de l'ontologie :
  viaAccount o accountOf -> hasLearner
Le script matérialise cette chaîne par une requête CONSTRUCT, pour que Fuseki
et le tableau de bord, qui ne raisonnent pas, voient le résultat.

Étapes :
  1. lecture des déclarations xAPI (fichier du script 18, ou LRS avec --depuis-lrs) ;
  2. alignement, double typage, traçabilité ; une déclaration sans règle est
     comptée et écartée, jamais classée par défaut ;
  3. réconciliation : le registre de l'établissement donne un identifiant
     institutionnel commun ; une requête CONSTRUCT en déduit accountOf ; un
     compte absent du registre désigne un apprenant non identifié ;
  4. contrôles :
       V-a fidélité          journal natif = graphe, action par action ;
       V-b réconciliation    comptes reliés, aucun compte relié à deux personnes ;
       V-c répartition       concepts communs x trois plateformes (figure 6.1) ;
       V-d même apprenant    apprenants présents sur plusieurs plateformes, et le
                             profil unifié de l'un d'eux ;
       V-e temps             aucun événement hors du module ni après la désinscription ;
       V-f cohérence         HermiT : graphe à trois sources cohérent, et quatre
                             erreurs volontaires détectées, dont « une session
                             traitée comme un apprenant » (l'erreur du modèle v4).

Usage :
    python 19_graphe_mobile.py
    python 19_graphe_mobile.py --depuis-lrs            # relit les déclarations dans le LRS
    python 19_graphe_mobile.py --sans-raisonneur       # sans les tests HermiT
    python 19_graphe_mobile.py --coherence-rapide      # HermiT sur un échantillon

Entrées (dans BASE) : learner_ontology_v5.owl (script 10b), unified_profiles_v5.ttl
(script 11b, facultatif), source_mobile_simulee/ (scripts 17 et 18).

Sorties (dans BASE/resultats_fusion/) :
    graphe_mobile.ttl, graphe_identites.ttl, unified_profiles_3_sources.ttl
    controle_fidelite.csv, reconciliation.csv, repartition_3_plateformes.csv,
    apprenants_multi_plateformes.csv, profil_unifie_exemple.csv,
    controle_temporel.csv, coherence_hermit.csv
    requetes/*.rq                 les requêtes SPARQL utilisées
    rapport_graphe_mobile.md      synthèse, à reprendre aux chapitres 6 et 7
"""
import argparse
import json
import os
import random
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin

import numpy as np
import pandas as pd
from rdflib import OWL, RDF, RDFS, XSD, Graph, Literal, Namespace, URIRef

import mobile_commun as mc

sys.stdout.reconfigure(encoding="utf-8")

# --- Fichiers de la chaîne (à adapter si les noms diffèrent) -----------------
ONTOLOGIE = mc.BASE / "learner_ontology_v5.owl"        # script 10b (obligatoire)
GRAPHE_UNIFIE = mc.BASE / "unified_profiles_v5.ttl"    # script 11b (facultatif)
MODELE_URI_ETUDIANT = None    # ex. "http://memoire-hayfa.org/learner-ontology#Student_{}" ;
                              # None : déduit des individus Student du graphe unifié
OUT = mc.BASE / "resultats_fusion"

LRS_ENDPOINT = os.environ.get("LRS_ENDPOINT", "")
LRS_UTILISATEUR = os.environ.get("LRS_UTILISATEUR", "")
LRS_MOT_DE_PASSE = os.environ.get("LRS_MOT_DE_PASSE", "")

O = Namespace(mc.NS)
PREFIXES = f"""PREFIX :     <{mc.NS}>
PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX owl:  <http://www.w3.org/2002/07/owl#>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
"""
CONCEPTS = ["NavigationEvent", "ContentInteractionEvent", "ResourceConsultationEvent",
            "AssessmentEvent", "SelfAssessmentInteractionEvent", "SocialInteractionEvent",
            "EnrollmentEvent", "PassiveExplorationEvent", "InterfaceEvent", "ProgressionEvent"]

REQ_RECONCILIATION = PREFIXES + """
# Réconciliation : un compte désigne l'étudiant qui partage son identifiant institutionnel
CONSTRUCT { ?compte :accountOf ?etudiant }
WHERE {
  ?compte   a :PlatformAccount ; :institutionalId ?id .
  ?etudiant a :Student         ; :institutionalId ?id .
}
"""
REQ_CHAINE = PREFIXES + """
# Matérialisation de la chaîne de propriétés de l'ontologie : viaAccount o accountOf -> hasLearner
CONSTRUCT { ?e :hasLearner ?personne }
WHERE { ?e :viaAccount ?compte . ?compte :accountOf ?personne . }
"""
REQ_REPARTITION = PREFIXES + """
# Requête de la figure 6.1, inchangée : elle couvre la troisième plateforme sans modification
SELECT ?plateforme ?concept (COUNT(?e) AS ?nb)
WHERE {
  ?e :hasPlatform/:platformName ?plateforme ;
     a ?concept .
  ?concept rdfs:subClassOf :LearningEvent .
}
GROUP BY ?plateforme ?concept
ORDER BY ?plateforme DESC(?nb)
"""
REQ_MULTI = PREFIXES + """
# Apprenants (personnes) dont les traces proviennent de plusieurs plateformes
SELECT ?apprenant (COUNT(DISTINCT ?plateforme) AS ?plateformes) (COUNT(?e) AS ?evenements)
       (GROUP_CONCAT(DISTINCT ?plateforme; separator=" + ") AS ?liste)
WHERE {
  ?e :hasLearner ?apprenant ;
     :hasPlatform/:platformName ?plateforme .
}
GROUP BY ?apprenant
HAVING (COUNT(DISTINCT ?plateforme) >= 2)
ORDER BY DESC(?evenements)
"""
REQ_PROFIL = PREFIXES + """
# Profil unifié d'un apprenant : une seule requête, quelle que soit la plateforme
SELECT ?plateforme ?concept (COUNT(DISTINCT ?e) AS ?nb)
WHERE {
  ?e :hasLearner <%s> ;
     :hasPlatform/:platformName ?plateforme ;
     a ?concept .
  ?concept rdfs:subClassOf :LearningEvent .
}
GROUP BY ?plateforme ?concept
ORDER BY ?plateforme ?concept
"""
REQ_TRACABILITE = PREFIXES + """
# Scénario S3 pour la source mobile : d'un événement à son compte, à sa personne et à sa règle
SELECT ?e ?compte ?personne ?verbe ?nom ?concept ?type ?justification
WHERE {
  ?e :hasPlatform/:platformName ?p ; :viaAccount ?compte ; :hasLearner ?personne ;
     :sourceVerb ?verbe ; :sourceName ?nom ; a ?concept .
  FILTER(STR(?p) = "MobileSimulee")
  ?concept rdfs:subClassOf :LearningEvent .
  ?r a :AlignmentRule ; :ruleSource ?src ; :ruleValue ?v ; :ruleName ?n ;
     :targetConcept ?cible ; :alignmentType ?type ; :justification ?justification .
  FILTER(STR(?src) = "MobileSimulee" && STR(?v) = STR(?verbe) && STR(?n) = STR(?nom)
         && STR(?cible) = STRAFTER(STR(?concept), "#"))
}
LIMIT 5
"""
REQ_TEMPS = PREFIXES + """
SELECT ?compte ?horodatage ?cours
WHERE {
  ?e :hasPlatform/:platformName ?p ; :viaAccount ?compte ; :timestamp ?horodatage ; :courseRef ?cours .
  FILTER(STR(?p) = "MobileSimulee")
}
"""


def local(x) -> str:
    s = str(x)
    for sep in ("#", "/"):
        if sep in s:
            s = s.rsplit(sep, 1)[-1]
    return s


def requete(g: Graph, q: str) -> pd.DataFrame:
    res = g.query(q)
    return pd.DataFrame([[None if v is None else v.toPython() if isinstance(v, Literal) else str(v)
                          for v in row] for row in res], columns=[str(v) for v in res.vars])


def charger(chemin: Path) -> Graph:
    g = Graph()
    fmt = "xml" if chemin.suffix.lower() in (".owl", ".rdf", ".xml") else "turtle"
    g.parse(chemin, format=fmt)
    return g


def S(v) -> Literal:
    """Littéral xsd:string, comme dans l'ontologie v4.1."""
    return Literal(v, datatype=XSD.string)


# ---------------------------------------------------------------------------
# 1. Lecture des déclarations
# ---------------------------------------------------------------------------
def est_mobile(d: dict) -> bool:
    return (d.get("context", {}).get("platform") == mc.PLATEFORME
            or d.get("actor", {}).get("account", {}).get("homePage") == mc.DOMAINE)


def lire_declarations(depuis_lrs: bool) -> list[dict]:
    if not depuis_lrs:
        chemin = mc.DOSSIER_MOBILE / "declarations_xapi_mobile.jsonl"
        with open(chemin, encoding="utf-8") as f:
            decl = [json.loads(l) for l in f if l.strip()]
        print(f"Déclarations lues dans {chemin.name} : {len(decl):,}")
        return [d for d in decl if est_mobile(d)]
    import requests
    if not (LRS_ENDPOINT and LRS_UTILISATEUR and LRS_MOT_DE_PASSE):
        raise SystemExit("Renseignez LRS_ENDPOINT, LRS_UTILISATEUR et LRS_MOT_DE_PASSE.")
    url = LRS_ENDPOINT.rstrip("/") + "/statements?limit=100"
    entetes = {"X-Experience-API-Version": "1.0.3"}
    decl, pages = [], 0
    with requests.Session() as s:
        s.auth = (LRS_UTILISATEUR, LRS_MOT_DE_PASSE)
        while url:
            r = s.get(url, headers=entetes, timeout=60)
            r.raise_for_status()
            corps = r.json()
            decl += [d for d in corps.get("statements", []) if est_mobile(d)]
            pages += 1
            plus = corps.get("more")
            url = urljoin(LRS_ENDPOINT, plus) if plus else None
            if pages % 50 == 0:
                print(f"  {pages} pages lues, {len(decl):,} déclarations mobiles")
    print(f"Déclarations mobiles lues dans le LRS : {len(decl):,} ({pages} pages)")
    return decl


# ---------------------------------------------------------------------------
# 2. Graphe mobile : alignement, double typage, traçabilité, identité d'origine
# ---------------------------------------------------------------------------
def numero_regle_max(onto: Graph) -> int:
    nums = [int(m.group(1)) for s in onto.subjects(RDF.type, O.AlignmentRule)
            if (m := re.match(r"Rule_(\d+)_", local(s)))]
    return max(nums, default=43)


def construire_graphe_mobile(decl: list[dict], regles: list[dict], premier_num: int) -> tuple[Graph, dict]:
    g = Graph()
    g.bind("", O)
    cle_regle = {(r["valeur"], r["name"]): r for r in regles if r["champ"] == "verb"}
    plat = O[f"Platform_{mc.PLATEFORME}"]
    g.add((plat, RDF.type, O.Platform))
    g.add((plat, O.platformName, Literal(mc.PLATEFORME)))
    g.add((plat, O.isSimulated, Literal(True)))

    # Règles, au format des 43 règles de l'ontologie (Rule_NN_Source_valeur_name)
    for i, r in enumerate(regles, premier_num):
        ru = O[f"Rule_{i:02d}_{r['source']}_{r['valeur']}_{r['name']}"]
        g.add((ru, RDF.type, OWL.NamedIndividual))
        g.add((ru, RDF.type, O.AlignmentRule))
        for p, v in [("ruleSource", r["source"]), ("ruleField", r["champ"]),
                     ("ruleValue", r["valeur"]), ("ruleName", r["name"]),
                     ("targetConcept", r["concept_commun"]),
                     ("alignmentType", r["type_alignement"]),
                     ("justification", r["justification"])]:
            g.add((ru, O[p], S(v)))

    vus, comptes, activites = set(), set(), set()
    non_alignes, alignes = Counter(), Counter()
    doublons = 0
    for d in decl:
        if d["id"] in vus:
            doublons += 1
            continue
        vus.add(d["id"])
        verbe = local(d["verb"]["id"])
        typ = local(d["object"]["definition"]["type"])
        regle = cle_regle.get((verbe, typ))
        if regle is None:
            non_alignes[(verbe, typ)] += 1
            continue
        alignes[(verbe, typ)] += 1
        ev = O["Event_MobileSimulee_" + d["id"].replace("-", "")]
        compte = O["MobileAccount_" + d["actor"]["account"]["name"]]
        act = URIRef(d["object"]["id"])
        g.add((ev, RDF.type, O.LearningEvent))
        g.add((ev, RDF.type, O[regle["concept_commun"]]))            # double typage
        g.add((ev, O.viaAccount, compte))                             # identité d'origine
        g.add((ev, O.hasActivity, act))
        g.add((ev, O.hasPlatform, plat))
        g.add((ev, O.sourceVerb, Literal(verbe)))
        g.add((ev, O.sourceName, Literal(typ)))
        g.add((ev, O.timestamp, Literal(d["timestamp"], datatype=XSD.dateTime)))
        g.add((ev, O.courseRef, Literal(local(d["context"]["contextActivities"]["grouping"][0]["id"]))))
        g.add((ev, O.statementId, Literal(d["id"])))
        g.add((ev, O.isSimulated, Literal(True)))
        sc = d.get("result", {}).get("score")
        if sc is not None:
            g.add((ev, O.scoreRaw, Literal(sc["raw"], datatype=XSD.decimal)))
            g.add((ev, O.scoreMax, Literal(sc["max"], datatype=XSD.decimal)))
            g.add((ev, O.scoreScaled, Literal(sc["scaled"], datatype=XSD.decimal)))
        if compte not in comptes:
            comptes.add(compte)
            g.add((compte, RDF.type, O.MobileAccount))
            g.add((compte, RDF.type, O.PlatformAccount))   # explicite pour les requêtes sans raisonneur
        if act not in activites:
            activites.add(act)
            g.add((act, RDF.type, O.Activity))
            g.add((act, O.isPartOf, plat))
    stats = {"declarations": len(decl), "doublons": doublons, "alignes": alignes,
             "non_alignes": non_alignes, "comptes": len(comptes), "activites": len(activites)}
    return g, stats


# ---------------------------------------------------------------------------
# 3. Identités : registre, réconciliation, chaîne de propriétés
# ---------------------------------------------------------------------------
def etudiants_du_graphe(g: Graph, ids_registre: set[str]) -> tuple[dict, int]:
    """id_student -> URI des individus Student : par studentId, sinon par l'IRI."""
    corresp, ambigus = {}, 0
    for s in set(g.subjects(RDF.type, O.Student)):
        cand = [str(o) for o in g.objects(s, O.studentId) if str(o) in ids_registre]
        if not cand:
            groupes = re.findall(r"\d+", local(s))
            cand = [x for x in groupes if x in ids_registre] or groupes[-1:]
        if cand:
            if cand[0] in corresp and corresp[cand[0]] != s:
                ambigus += 1
            corresp.setdefault(cand[0], s)
    return corresp, ambigus


def graphe_identites(registre: pd.DataFrame, corresp: dict, gm: Graph) -> tuple[Graph, dict]:
    gi = Graph()
    gi.bind("", O)
    absents = 0
    for r in registre.itertuples(index=False):
        etu = corresp.get(str(r.id_student))
        if etu is None:
            if MODELE_URI_ETUDIANT:
                etu = URIRef(MODELE_URI_ETUDIANT.format(r.id_student))
            elif corresp:                      # graphe unifié chargé, étudiant hors démonstration
                absents += 1
                continue
            else:
                etu = O[f"Student_{r.id_student}"]
            gi.add((etu, O.studentId, S(str(r.id_student))))
        gi.add((etu, RDF.type, O.Student))
        gi.add((etu, O.institutionalId, S(r.id_institutionnel)))
        if r.compte_mobile:
            compte = O["MobileAccount_" + r.compte_mobile]
            gi.add((compte, RDF.type, O.MobileAccount))
            gi.add((compte, RDF.type, O.PlatformAccount))
            gi.add((compte, O.institutionalId, S(r.id_institutionnel)))
    # 1. Réconciliation par l'identifiant institutionnel (règle déclarative)
    n_lies = 0
    for t in list(gi.query(REQ_RECONCILIATION)):
        gi.add(t); n_lies += 1
    # 2. Comptes absents du registre : un apprenant non identifié par compte
    lies = set(gi.subjects(O.accountOf, None))
    n_non = 0
    for c in sorted(set(gm.subjects(RDF.type, O.MobileAccount)) - lies, key=str):
        p = O["UnidentifiedLearner_" + local(c)]
        gi.add((p, RDF.type, O.UnidentifiedLearner))
        gi.add((p, RDF.type, O.Learner))
        gi.add((p, RDFS.label, Literal(f"Apprenant non identifié du compte {local(c)}", lang="fr")))
        gi.add((c, O.accountOf, p))
        n_non += 1
    # 3. Chaîne viaAccount o accountOf -> hasLearner, matérialisée
    tmp = Graph(); tmp += gm; tmp += gi
    n_ch = 0
    for t in list(tmp.query(REQ_CHAINE)):
        gi.add(t); n_ch += 1
    return gi, {"reconcilies": n_lies, "non_identifies": n_non, "hasLearner_deduits": n_ch,
                "etudiants_absents_du_graphe": absents}


# ---------------------------------------------------------------------------
# 4-f. Cohérence (HermiT via owlready2)
# ---------------------------------------------------------------------------
def extraire(g: Graph, evenements: list) -> Graph:
    """Les événements donnés et le voisinage immédiat de leurs objets."""
    h, voisins = Graph(), set()
    garde = set(evenements)
    for e in evenements:
        for p, o in g.predicate_objects(e):
            h.add((e, p, o)); voisins.add(o)
    for v in list(voisins):
        if isinstance(v, URIRef):
            for p, o in g.predicate_objects(v):
                if not (p == O.hasEvent and o not in garde):
                    h.add((v, p, o)); voisins.add(o)
    for v in voisins:
        if isinstance(v, URIRef):
            for p, o in g.predicate_objects(v):
                if p in (RDF.type, O.institutionalId, O.studentId, O.platformName):
                    h.add((v, p, o))
    return h


def tests_coherence(tbox: Graph, abox: Graph, complet: bool) -> pd.DataFrame:
    """
    Cas 1 sur le graphe à trois sources (complet ou échantillon) ; cas 2 à 5 sur un
    échantillon d'au plus 300 événements, auquel on ajoute une erreur volontaire. Les
    fichiers .owl ne sont conservés que si un cas n'est pas conforme.
    """
    try:
        import owlready2
    except ImportError:
        owlready2 = None
        complet = False
        print("  owlready2 absent (pip install owlready2) : les cas sont écrits pour être "
              "vérifiés dans Protégé.")
    java_absent = False
    if owlready2 is not None:
        import commun
        probleme = commun.preparer_hermit(owlready2)
        if probleme:
            print("  " + probleme)
            java_absent = True
    dossier = OUT / "tests_coherence"
    dossier.mkdir(exist_ok=True)
    evs = sorted(set(abox.subjects(RDF.type, O.LearningEvent)), key=str)
    random.Random(42).shuffle(evs)
    mob = [e for e in evs if (e, O.hasPlatform, O[f"Platform_{mc.PLATEFORME}"]) in abox]
    autres = [e for e in evs if e not in set(mob)]
    petit = extraire(abox, mob[:200] + autres[:100])
    grand = abox if complet else extraire(abox, mob[:2000] + autres[:1000])

    compte = next((c for c in petit.subjects(O.accountOf, None)
                   if (c, RDF.type, O.MobileAccount) in petit
                   and any((p, RDF.type, O.Student) in petit for p in petit.objects(c, O.accountOf))), None)
    etu = next(petit.objects(compte, O.accountOf)) if compte is not None else None
    ev0 = mob[0] if mob else None

    cas = [("1_graphe_trois_sources", "cohérent", grand, Graph())]
    if compte is not None:
        g2 = Graph(); g2.add((compte, OWL.sameAs, etu))
        cas.append(("2_sameAs_compte_personne", "incohérent", petit, g2))
        g3 = Graph()
        autre = O["Student_test_autre"]
        for t in [(autre, RDF.type, O.Student), (compte, O.accountOf, autre),
                  (autre, OWL.differentFrom, etu)]:
            g3.add(t)
        cas.append(("3_compte_de_deux_etudiants", "incohérent", petit, g3))
    if ev0 is not None:
        g4 = Graph()
        types = set(petit.objects(ev0, RDF.type))
        g4.add((ev0, RDF.type, next(O[c] for c in CONCEPTS if O[c] not in types)))
        cas.append(("4_evenement_de_deux_concepts", "incohérent", petit, g4))
        g5 = Graph()
        for t in [(O.GameSession_test, RDF.type, O.GameSession), (ev0, O.hasLearner, O.GameSession_test)]:
            g5.add(t)
        cas.append(("5_session_traitee_comme_apprenant", "incohérent", petit, g5))

    lignes = []
    for nom, attendu, ab, ajout in cas:
        g = Graph()
        for src in (tbox, ab, ajout):
            for t in src:
                g.add(t)
        chemin = dossier / f"test_{nom}.owl"
        g.serialize(chemin, format="xml")
        if owlready2 is None:
            obtenu = "non vérifié : owlready2 absent"
        elif java_absent:
            obtenu = "non vérifié : Java introuvable"
        else:
            monde = owlready2.World()
            try:
                commun.charger_owl(monde, chemin)
                owlready2.sync_reasoner_hermit(monde, infer_property_values=False, debug=0)
                obtenu = "cohérent"
            except owlready2.OwlReadyInconsistentOntologyError:
                obtenu = "incohérent"
            except Exception as exc:                          # Java absent, etc.
                obtenu = f"non vérifié : {type(exc).__name__}"
                print(f"  {nom} : {exc}")
        n_ev = len(set(ab.subjects(RDF.type, O.LearningEvent)))
        lignes.append({"cas": nom, "evenements": n_ev, "triplets": len(g), "attendu": attendu,
                       "obtenu": obtenu, "conforme": obtenu == attendu, "fichier": chemin.name})
        print(f"  {nom:36s} {n_ev:>7,} événements  attendu {attendu:10s} obtenu {obtenu}")
    res = pd.DataFrame(lignes)
    if res["conforme"].all():
        for f in dossier.glob("test_*.owl"):
            f.unlink()
        dossier.rmdir()
        res["fichier"] = ""
    return res


# ---------------------------------------------------------------------------
def nb(x) -> str:
    """Entier à la française : 7 908."""
    return f"{int(x):,}".replace(",", " ")


def pct(x: float) -> str:
    return f"{100 * x:.1f}".replace(".", ",") + " %"


def cellule(v) -> str:
    if isinstance(v, (bool, np.bool_)):
        return "oui" if v else "non"
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    if isinstance(v, (int, np.integer)):
        return nb(v)
    return str(v)


def tableau_md(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]
    lignes = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in df.itertuples(index=False):
        lignes.append("| " + " | ".join(cellule(v) for v in r) + " |")
    return "\n".join(lignes)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--depuis-lrs", action="store_true")
    ap.add_argument("--sans-raisonneur", action="store_true")
    ap.add_argument("--coherence-rapide", action="store_true",
                    help="cas 1 de HermiT sur 3 000 événements au lieu du graphe complet")
    args = ap.parse_args()
    if not ONTOLOGIE.exists():
        raise SystemExit(f"Ontologie v5 introuvable : {ONTOLOGIE}\nLancez d'abord 10b_ontologie_v5.py.")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "requetes").mkdir(exist_ok=True)
    rapport = ["# Source mobile simulée : graphe, identités et contrôles (modèle v5)", "",
               "> Données synthétiques. Ce rapport vérifie le fonctionnement de la chaîne ; "
               "ses effectifs ne décrivent aucun usage réel.", ""]

    onto = charger(ONTOLOGIE)
    tbox = Graph(); tbox += onto; tbox += charger(mc.EXTENSION)

    # --- Règles -----------------------------------------------------------
    regles = mc.lire_regles(mc.RULES_MOBILE, mc.PLATEFORME)
    premier = numero_regle_max(onto) + 1
    print(f"Règles de la source mobile : {len(regles)} (Rule_{premier:02d} à Rule_{premier + len(regles) - 1:02d})")

    # --- 1-2. Graphe mobile -------------------------------------------------
    decl = lire_declarations(args.depuis_lrs)
    gm, st = construire_graphe_mobile(decl, regles, premier)
    n_al, n_nal = sum(st["alignes"].values()), sum(st["non_alignes"].values())
    print(f"Événements alignés : {n_al:,} ; non alignés (écartés) : {n_nal:,} ; "
          f"doublons : {st['doublons']:,} ; comptes : {st['comptes']:,}")

    # --- 3. Identités -------------------------------------------------------
    registre = pd.read_csv(mc.DOSSIER_MOBILE / "registre_identites.csv", sep=";", dtype=str,
                           keep_default_na=False)
    g_unifie = None
    if GRAPHE_UNIFIE.exists():
        print(f"Chargement du graphe unifié v5 : {GRAPHE_UNIFIE.name}")
        g_unifie = charger(GRAPHE_UNIFIE)
        if any(True for s in g_unifie.subjects(RDF.type, O.GameSession)
               for _ in g_unifie.subjects(O.hasLearner, s)):
            raise SystemExit("Ce graphe rattache encore des événements à des sessions (modèle v4) : "
                             "lancez 11b_migrer_graphe_v5.py.")
        corresp, ambigus = etudiants_du_graphe(g_unifie, set(registre["id_student"]))
        print(f"  {len(corresp):,} étudiants du graphe reconnus ({ambigus} identifiants ambigus)")
        if not corresp:
            print("  Aucun individu Student reconnu : vérifiez MODELE_URI_ETUDIANT.")
    else:
        corresp, ambigus = {}, 0
        v4 = mc.BASE / "unified_profiles.ttl"
        conseil = " ; lancez 11b_migrer_graphe_v5.py sur unified_profiles.ttl" if v4.exists() else ""
        print(f"Graphe unifié v5 absent ({GRAPHE_UNIFIE.name}){conseil}. Les étudiants sont créés "
              "à partir du registre.")
    gi, sti = graphe_identites(registre, corresp, gm)
    print(f"Réconciliation : {sti['reconcilies']:,} comptes reliés à un étudiant (CONSTRUCT), "
          f"{sti['non_identifies']:,} à un apprenant non identifié ; "
          f"{sti['hasLearner_deduits']:,} liens hasLearner déduits par la chaîne")

    G = Graph()
    for src in (tbox, g_unifie, gm, gi):
        if src is not None:
            G += src
    G_sans = Graph()                 # même graphe, sans la réconciliation
    for src in (tbox, g_unifie, gm):
        if src is not None:
            G_sans += src

    # --- V-a. Fidélité -------------------------------------------------------
    journal = pd.read_csv(mc.DOSSIER_MOBILE / "journal_mobile.csv", usecols=["action"])
    natif = journal["action"].value_counts()
    cpt = requete(gm, PREFIXES + """SELECT ?verbe ?nom (COUNT(?e) AS ?nb) WHERE {
        ?e :sourceVerb ?verbe ; :sourceName ?nom } GROUP BY ?verbe ?nom""")
    cpt_graphe = {(r.verbe, r.nom): int(r.nb) for r in cpt.itertuples()}
    regle_de = {(r["valeur"], r["name"]): r for r in regles}
    fid = []
    for action, a in mc.ACTIONS.items():
        cle = (a["verbe"], a["type"])
        regle = regle_de.get(cle)
        fid.append({"action_native": action, "verbe": a["verbe"], "type_activite": a["type"],
                    "concept": regle["concept_commun"] if regle else "(aucune règle)",
                    "type_alignement": regle["type_alignement"] if regle else "",
                    "journal": int(natif.get(action, 0)),
                    "graphe": cpt_graphe.get(cle, 0),
                    "ecartes_non_alignes": st["non_alignes"].get(cle, 0)})
    fid = pd.DataFrame(fid)
    fid["conforme"] = fid["journal"] == fid["graphe"] + fid["ecartes_non_alignes"]
    fid.to_csv(OUT / "controle_fidelite.csv", sep=";", index=False)
    ok_fid = bool(fid["conforme"].all()) and len(decl) == len(journal)
    print(f"V-a fidélité : {'conforme' if ok_fid else 'ÉCARTS'} "
          f"({len(journal):,} lignes natives, {len(decl):,} déclarations)")
    rapport += ["## V-a. Fidélité de la chaîne", "",
                f"{nb(len(journal))} événements natifs, {nb(len(decl))} déclarations xAPI, "
                f"{nb(n_al)} événements dans le graphe et {nb(n_nal)} déclarations écartées faute de "
                f"règle. Résultat : **{'conforme' if ok_fid else 'écarts à examiner'}**.", "",
                tableau_md(fid), ""]

    # --- V-b. Réconciliation des identités ------------------------------------
    rec = requete(G, PREFIXES + """SELECT ?c ?p ?etudiant WHERE {
        ?c a :MobileAccount ; :accountOf ?p .
        BIND(EXISTS { ?p a :Student } AS ?etudiant) }""")
    multi = int((rec.groupby("c")["p"].nunique() > 1).sum()) if len(rec) else 0
    comptes_vus = set(map(str, gm.subjects(RDF.type, O.MobileAccount)))
    rec_vus = rec[rec["c"].isin(comptes_vus)]
    n_etu = int(rec_vus["etudiant"].astype(bool).sum())
    n_non = int((~rec_vus["etudiant"].astype(bool)).sum())
    personnes_etu = rec_vus.loc[rec_vus["etudiant"].astype(bool), "p"].nunique()
    ev_par_pers = requete(gi, PREFIXES + "SELECT ?p (COUNT(?e) AS ?nb) WHERE { ?e :hasLearner ?p } GROUP BY ?p")
    ev_par_pers["nb"] = ev_par_pers["nb"].astype(int)
    etus = set(rec_vus.loc[rec_vus["etudiant"].astype(bool), "p"])
    ev_etu = int(ev_par_pers.loc[ev_par_pers["p"].isin(etus), "nb"].sum())
    pop = len(registre)
    reco = pd.DataFrame([
        ("Étudiants de la population (registre)", pop, ""),
        ("Comptes mobiles présents dans les déclarations", len(comptes_vus), ""),
        ("Comptes reliés à un étudiant (CONSTRUCT)", n_etu, f"{pct(n_etu / max(len(comptes_vus), 1))} des comptes"),
        ("Comptes reliés à un apprenant non identifié", n_non, "absents du registre"),
        ("Comptes reliés à plusieurs personnes", multi, "doit être 0"),
        ("Étudiants ayant un compte mobile relié", personnes_etu, f"{pct(personnes_etu / max(pop, 1))} de la population"),
        ("Événements mobiles attribués à un étudiant", ev_etu, f"{pct(ev_etu / max(n_al, 1))} des événements alignés"),
        ("Liens hasLearner déduits par la chaîne", sti["hasLearner_deduits"], f"= {nb(n_al)} événements alignés"),
    ], columns=["indicateur", "valeur", "commentaire"])
    if g_unifie is not None:
        reco.loc[len(reco)] = ("Étudiants du graphe unifié reconnus", len(corresp), "")
        reco.loc[len(reco)] = ("Étudiants du registre absents du graphe unifié",
                               sti["etudiants_absents_du_graphe"], "")
    reco.to_csv(OUT / "reconciliation.csv", sep=";", index=False)
    print("V-b réconciliation :")
    print(reco.to_string(index=False))
    rapport += ["## V-b. Réconciliation des identités", "",
                "Les liens `accountOf` sont déduits par la requête CONSTRUCT `requetes/reconciliation.rq` "
                "à partir de l'identifiant institutionnel du registre ; les liens `hasLearner` des "
                "événements mobiles, par la chaîne `viaAccount o accountOf` (`requetes/chaine_hasLearner.rq`).",
                "", tableau_md(reco), ""]

    # --- V-c. Répartition par concept et par plateforme -----------------------
    rep = requete(G, REQ_REPARTITION)
    rep["concept"] = rep["concept"].map(local)
    rep["nb"] = rep["nb"].astype(int)
    piv = rep.pivot_table(index="concept", columns="plateforme", values="nb", aggfunc="sum",
                          fill_value=0).reindex(CONCEPTS, fill_value=0)
    parts = (piv / piv.sum()).round(4).add_suffix(" (part)")
    pd.concat([piv, parts], axis=1).to_csv(OUT / "repartition_3_plateformes.csv", sep=";",
                                           decimal=",")
    communs = piv.index[(piv > 0).sum(axis=1) >= 2].tolist()
    print(f"V-c répartition : plateformes {list(piv.columns)} ; concepts partagés par au moins "
          f"deux plateformes : {len(communs)}")
    print(piv.to_string())
    rapport += ["## V-c. Répartition par concept commun et par plateforme", "",
                "Requête de la figure 6.1, appliquée sans modification au graphe à trois sources.", "",
                tableau_md(piv.reset_index()), "",
                f"Concepts présents dans au moins deux plateformes : {', '.join(communs)}.", ""]

    # --- V-d. Le même apprenant sur plusieurs plateformes -----------------------
    multi_av = requete(G_sans, REQ_MULTI)
    multi_ap = requete(G, REQ_MULTI)
    multi_ap.to_csv(OUT / "apprenants_multi_plateformes.csv", sep=";", index=False)
    combis = multi_ap["liste"].value_counts().rename_axis("plateformes").reset_index(name="apprenants") \
        if len(multi_ap) else pd.DataFrame(columns=["plateformes", "apprenants"])
    print(f"V-d apprenants présents sur au moins deux plateformes : {len(multi_av):,} sans "
          f"réconciliation, {len(multi_ap):,} avec")
    rapport += ["## V-d. Le même apprenant sur plusieurs plateformes", "",
                f"Apprenants dont les traces proviennent d'au moins deux plateformes : **{nb(len(multi_av))}** "
                f"sans la réconciliation, **{nb(len(multi_ap))}** avec. Requête : `requetes/apprenants_multi_plateformes.rq`.",
                "", tableau_md(combis), ""]
    if len(multi_ap):
        etu = multi_ap.iloc[0]["apprenant"]
        prof = requete(G, REQ_PROFIL % etu)
        prof["concept"] = prof["concept"].map(local)
        prof["nb"] = prof["nb"].astype(int)
        prof.to_csv(OUT / "profil_unifie_exemple.csv", sep=";", index=False)
        sans = requete(G_sans, REQ_PROFIL % etu)
        n_sans = int(sans["nb"].astype(int).sum()) if len(sans) else 0
        print(f"    profil de {local(etu)} : {prof['nb'].sum():,} événements sur "
              f"{prof['plateforme'].nunique()} plateformes (sans réconciliation : {n_sans:,})")
        rapport += [f"Profil unifié de `{local(etu)}` : {nb(prof['nb'].sum())} événements sur "
                    f"{prof['plateforme'].nunique()} plateformes avec la réconciliation, {nb(n_sans)} sans. "
                    "La requête (`requetes/profil_unifie.rq`) part de la personne et ne mentionne aucun "
                    "identifiant de plateforme : les comptes sont résolus en amont par la réconciliation.", "", tableau_md(prof), ""]

    # --- V-e. Cohérence temporelle -------------------------------------------
    tps = requete(gm, REQ_TEMPS)
    tps["compte"] = tps["compte"].map(lambda x: local(x)[len("MobileAccount_"):])
    reg = registre[registre["compte_mobile"] != ""][["compte_mobile", "id_student"]]
    tps = tps.merge(reg, left_on="compte", right_on="compte_mobile")
    mp = tps["cours"].str.split("-", n=1, expand=True)
    tps["code_module"], tps["code_presentation"] = mp[0], mp[1]
    tps["id_student"] = tps["id_student"].astype(int)
    tps["horodatage"] = tps["horodatage"].astype(str)
    tps["jour"] = mc.jour_module(tps["horodatage"], tps["code_presentation"])
    insc = mc.lire_oulad("studentRegistration.csv").merge(
        mc.longueurs_modules(), on=["code_module", "code_presentation"], how="left")
    insc["longueur"] = insc["longueur"].fillna(mc.PARAMS["longueur_defaut"])
    tps = tps.merge(insc, on=mc.KEYS, how="left")
    viol = pd.DataFrame([
        ("Événements contrôlés (comptes réconciliés)", len(tps)),
        ("Sans inscription OULAD correspondante", int(tps["longueur"].isna().sum())),
        ("Avant le début du module (jour < 0)", int((tps["jour"] < 0).sum())),
        ("Après la fin du module", int((tps["jour"] >= tps["longueur"]).sum())),
        ("Le jour de la désinscription ou après", int((tps["jour"] >= tps["date_unregistration"]).sum())),
    ], columns=["controle", "nombre"])
    viol.to_csv(OUT / "controle_temporel.csv", sep=";", index=False)
    ok_tps = int(viol["nombre"].iloc[1:].sum()) == 0
    print(f"V-e temps : {'conforme' if ok_tps else 'ANOMALIES'} "
          f"(jours {tps['jour'].min()} à {tps['jour'].max()})")
    rapport += ["## V-e. Cohérence temporelle", "",
                "Horodatages absolus convertis en jours de module avec le calendrier retenu "
                "(présentations B : 1er février ; J : 1er octobre).", "", tableau_md(viol), ""]

    # --- V-f. HermiT -------------------------------------------------------------
    if not args.sans_raisonneur:
        print("V-f cohérence (HermiT) :")
        abox = Graph()
        for src in (g_unifie, gm, gi):
            if src is not None:
                abox += src
        coh = tests_coherence(tbox, abox, complet=not args.coherence_rapide)
        coh.to_csv(OUT / "coherence_hermit.csv", sep=";", index=False)
        rapport += ["## V-f. Cohérence logique (HermiT)", "",
                    "Ontologie v5 et extension mobile. Le cas 1 porte sur le graphe à trois sources "
                    f"({'complet' if not args.coherence_rapide else 'échantillon'}) et doit être cohérent. "
                    "Les cas 2 à 5 ajoutent une erreur volontaire à un échantillon d'au plus 300 événements ; "
                    "le raisonneur doit la détecter. Le cas 5 reproduit l'erreur du modèle v4 : "
                    "un événement rattaché à une session comme à un apprenant.", "",
                    tableau_md(coh), ""]

    # --- Traçabilité S3 et écriture --------------------------------------------
    tr = requete(G, REQ_TRACABILITE)
    if len(tr):
        for c in ("e", "compte", "personne", "concept"):
            tr[c] = tr[c].map(local)
        rapport += ["## Traçabilité (scénario S3)", "",
                    "D'un événement mobile à son compte d'origine, à la personne et à la règle appliquée.",
                    "", tableau_md(tr), ""]
    for nom, q in [("reconciliation", REQ_RECONCILIATION), ("chaine_hasLearner", REQ_CHAINE),
                   ("repartition_3_plateformes", REQ_REPARTITION),
                   ("apprenants_multi_plateformes", REQ_MULTI),
                   ("profil_unifie", REQ_PROFIL % "URI_DE_L_APPRENANT"),
                   ("tracabilite_mobile", REQ_TRACABILITE)]:
        (OUT / "requetes" / f"{nom}.rq").write_text(q.strip() + "\n", encoding="utf-8")

    gm.serialize(OUT / "graphe_mobile.ttl", format="turtle")
    gi.serialize(OUT / "graphe_identites.ttl", format="turtle")
    if g_unifie is not None:
        g3 = Graph(); g3 += g_unifie; g3 += gm; g3 += gi
        g3.bind("", O)
        g3.serialize(OUT / "unified_profiles_3_sources.ttl", format="turtle")
        print(f"Graphe à trois sources : {len(g3):,} triplets (unified_profiles_3_sources.ttl)")
    (OUT / "rapport_graphe_mobile.md").write_text("\n".join(rapport), encoding="utf-8")
    print(f"\nGraphe mobile : {len(gm):,} triplets ; identités et réconciliation : {len(gi):,} triplets")
    print(f"Résultats écrits dans : {OUT}")


if __name__ == "__main__":
    main()
