"""
11b_migrer_graphe_v5.py
Migre le graphe unifié existant (OULAD + Jo Wilder) vers le modèle d'identité v5.

Dans le graphe v4, chaque événement de Jo Wilder est rattaché par hasLearner à
une session de jeu, traitée comme un apprenant. La migration :
  1. crée pour chaque session un apprenant non identifié (UnidentifiedLearner) :
     « la personne, inconnue, qui a joué cette session » ;
  2. relie la session à cet apprenant (sessionOfLearner) ;
  3. rattache chaque événement à sa session (inSession), puis à l'apprenant
     (hasLearner), exactement comme le ferait la chaîne de propriétés
     inSession o sessionOfLearner -> hasLearner ;
  4. transfère à l'apprenant les propriétés qui décrivent une personne
     (sourcePlatform, hasEvent, hasCompetency) ; l'identifiant de session
     (sourceLearnerId) devient sessionId, porté par la session.

Rien n'affirme que deux joueurs sont des personnes différentes (pas de
owl:differentFrom) : si un identifiant commun apparaissait, ils pourraient
être réunis. Les traces d'OULAD ne changent pas : la plateforme identifie
directement l'étudiant par l'identifiant de l'établissement.

Contrôles : effectifs avant et après, invariants du modèle v5, types des
littéraux, et HermiT (le graphe v4 avec l'ontologie v5 doit être incohérent,
le graphe migré cohérent).

Usage :
    python 11b_migrer_graphe_v5.py
    python 11b_migrer_graphe_v5.py --rapide      HermiT sur 2 000 événements seulement

Entrées (dans BASE) : unified_profiles.ttl, learner_ontology_v5.owl (script 10b)
Sorties (dans BASE) : unified_profiles_v5.ttl, rapport_migration_v5.md
"""
import argparse
import os
import random
import re
import sys
from collections import Counter
from pathlib import Path

from rdflib import OWL, RDF, RDFS, XSD, Graph, Literal, Namespace, URIRef

import commun  # Java pour HermiT, chargement des .owl sous Windows

sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(os.environ.get("MEMOIRE_BASE", str(Path(__file__).resolve().parent.parent)))
GRAPHE_V4 = BASE / "unified_profiles.ttl"
ONTOLOGIE_V5 = BASE / "learner_ontology_v5.owl"
GRAPHE_V5 = BASE / "unified_profiles_v5.ttl"
RAPPORT = BASE / "rapport_migration_v5.md"

NS = "http://memoire-hayfa.org/learner-ontology#"
O = Namespace(NS)


def local(x) -> str:
    s = str(x)
    return s.rsplit("#", 1)[-1].rsplit("/", 1)[-1]


def charger(chemin: Path) -> Graph:
    g = Graph()
    g.parse(chemin, format="xml" if chemin.suffix.lower() in (".owl", ".rdf", ".xml") else "turtle")
    return g


def sous_classes(onto: Graph, classe) -> set:
    res, pile = {classe}, [classe]
    while pile:
        c = pile.pop()
        for s in onto.subjects(RDFS.subClassOf, c):
            if s not in res:
                res.add(s); pile.append(s)
    return res


def proprietes_de(onto: Graph, classes: set, relation) -> set:
    return {p for c in classes for p in onto.subjects(relation, c)}


# ---------------------------------------------------------------------------
def migrer(g: Graph, onto: Graph) -> dict:
    personnes = sous_classes(onto, O.Learner)
    p_personne = proprietes_de(onto, personnes, RDFS.domain)          # sujet = une personne
    p_vers_personne = proprietes_de(onto, personnes, RDFS.range)      # objet = une personne
    sessions = sorted(set(g.subjects(RDF.type, O.GameSession)), key=str)
    st = Counter()
    for s in sessions:
        joueur = O["learner_" + local(s)]
        g.add((joueur, RDF.type, O.UnidentifiedLearner))
        g.add((joueur, RDF.type, O.Learner))
        g.add((joueur, RDFS.label, Literal(f"Apprenant non identifié de la session {local(s)}", lang="fr")))
        g.add((s, O.sessionOfLearner, joueur))
        st["apprenants_crees"] += 1
        for c in personnes:
            if (s, RDF.type, c) in g:
                g.remove((s, RDF.type, c)); st["types_personne_retires"] += 1
        # propriétés de personne portées par la session
        for p, o in list(g.predicate_objects(s)):
            if p in p_personne and p != O.sessionOfLearner:
                g.remove((s, p, o))
                if p == O.sourceLearnerId:
                    g.add((s, O.sessionId, Literal(str(o))))
                    st["identifiants_de_session"] += 1
                else:
                    g.add((joueur, p, o))
                    if p == O.hasEvent:
                        g.add((o, O.inSession, s))
                    st["proprietes_transferees"] += 1
        # liens vers la session alors qu'ils visent une personne
        for x, p in list(g.subject_predicates(s)):
            if p in p_vers_personne:
                g.remove((x, p, s))
                if p == O.hasLearner:
                    g.add((x, O.inSession, s))
                    g.add((x, O.hasLearner, joueur))
                    st["evenements_rattaches"] += 1
                else:
                    g.add((x, p, joueur))
                    st["autres_liens_redirigés"] += 1
        # le graphe produit par le script 11 ne porte pas l'identifiant de session :
        # on le reprend de l'IRI (GameSession_<identifiant>), qui vient de l'acteur xAPI
        if not any(True for _ in g.objects(s, O.sessionId)) and local(s).startswith("GameSession_"):
            g.add((s, O.sessionId, Literal(local(s)[len("GameSession_"):])))
            st["identifiants_deduits"] += 1
    st["sessions"] = len(sessions)
    return st


def invariants(g: Graph, onto: Graph) -> list[tuple[str, int, str]]:
    personnes = sous_classes(onto, O.Learner)
    sess = sous_classes(onto, O.LearningSession)
    indiv_sess = {x for c in sess for x in g.subjects(RDF.type, c)}
    indiv_pers = {x for c in personnes for x in g.subjects(RDF.type, c)}
    evts = set(g.subjects(RDF.type, O.LearningEvent))
    jw = {e for e in evts if any(True for _ in g.objects(e, O.inSession))}
    return [
        ("Individus à la fois session et personne", len(indiv_sess & indiv_pers), "0"),
        ("Événements rattachés par hasLearner à une session", sum(1 for e in evts for l in g.objects(e, O.hasLearner) if l in indiv_sess), "0"),
        ("Événements sans apprenant (hasLearner)", sum(1 for e in evts if not any(True for _ in g.objects(e, O.hasLearner))), "0"),
        ("Sessions sans apprenant (sessionOfLearner)", sum(1 for s in indiv_sess if not any(True for _ in g.objects(s, O.sessionOfLearner))), "0"),
        ("Événements de session dont l'apprenant diffère de celui de la session",
         sum(1 for e in jw if set(g.objects(e, O.hasLearner)) != {l for s in g.objects(e, O.inSession) for l in g.objects(s, O.sessionOfLearner)}), "0"),
    ]


def types_litteraux(g: Graph, onto: Graph) -> list[tuple[str, str, str, int]]:
    """Littéraux dont le type diffère de la portée déclarée (HermiT les jugerait incohérents)."""
    portee = {p: r for p, r in onto.subject_objects(RDFS.range)
              if (p, RDF.type, OWL.DatatypeProperty) in onto and str(r).startswith(str(XSD))}
    ecarts = Counter()
    for p, r in portee.items():
        for o in g.objects(None, p):
            if isinstance(o, Literal):
                dt = o.datatype or (XSD.string if o.language is None else RDF.langString)
                compatibles = {r} | ({XSD.integer, XSD.int, XSD.long, XSD.nonNegativeInteger}
                                     if r == XSD.decimal else set())
                if dt not in compatibles:
                    ecarts[(local(p), local(r), local(dt))] += 1
    return [(p, r, d, n) for (p, r, d), n in ecarts.items()]


def hermit(onto: Graph, g: Graph, nom: str, n_max: int | None) -> str:
    try:
        import owlready2
    except ImportError:
        return "non vérifié (owlready2 absent)"
    probleme = commun.preparer_hermit(owlready2)
    if probleme:
        print("  " + probleme)
        return "non vérifié (Java introuvable)"
    if n_max is not None:
        evts = sorted(set(g.subjects(RDF.type, O.LearningEvent)), key=str)
        random.Random(42).shuffle(evts)
        garde = set(evts[:n_max])
        h = Graph()
        voisins = set()
        for e in garde:
            for p, o in g.predicate_objects(e):
                h.add((e, p, o)); voisins.add(o)
        for v in voisins:
            if isinstance(v, URIRef):
                for p, o in g.predicate_objects(v):
                    if not (p == O.hasEvent and o not in garde):
                        h.add((v, p, o))
        g = h
    tout = Graph(); tout += onto; tout += g
    f = BASE / f"_test_{nom}.owl"
    tout.serialize(f, format="xml")
    monde = owlready2.World()
    try:
        commun.charger_owl(monde, f)
        owlready2.sync_reasoner_hermit(monde, infer_property_values=False, debug=0)
        res = "cohérent"
    except owlready2.OwlReadyInconsistentOntologyError:
        res = "incohérent"
    except Exception as exc:
        res = f"non vérifié ({type(exc).__name__})"
        print(f"  HermiT ({nom}) : {exc}")
    f.unlink(missing_ok=True)
    return res


def comptes(g: Graph) -> dict:
    q = f"""PREFIX : <{NS}>
    SELECT ?plateforme (COUNT(DISTINCT ?e) AS ?ev) (COUNT(DISTINCT ?l) AS ?app) WHERE {{
      ?e :hasPlatform/:platformName ?plateforme . OPTIONAL {{ ?e :hasLearner ?l }} }}
    GROUP BY ?plateforme"""
    return {str(r[0]): (int(r[1]), int(r[2])) for r in g.query(q)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rapide", action="store_true", help="HermiT sur 2 000 événements")
    args = ap.parse_args()
    for f in (GRAPHE_V4, ONTOLOGIE_V5):
        if not f.exists():
            raise SystemExit(f"Fichier introuvable : {f}\n(lancez d'abord 10b_ontologie_v5.py ; "
                             f"fichiers .ttl présents : {sorted(p.name for p in BASE.glob('*.ttl'))})")
    onto = charger(ONTOLOGIE_V5)
    print(f"Lecture de {GRAPHE_V4.name}...")
    g = charger(GRAPHE_V4)
    n_v4 = len(g)
    avant = comptes(g)
    g_v4 = Graph(); g_v4 += g
    n_max = 2000 if args.rapide else None

    print("HermiT sur le graphe v4 avec l'ontologie v5 (attendu : incohérent)...")
    h_avant = hermit(onto, g_v4, "v4", n_max)
    st = migrer(g, onto)
    apres = comptes(g)
    inv = invariants(g, onto)
    lit = types_litteraux(g, onto)
    print("HermiT sur le graphe migré (attendu : cohérent)...")
    h_apres = hermit(onto, g, "v5", n_max)
    g.bind("", O)
    g.serialize(GRAPHE_V5, format="turtle")

    # --- Rapport ---------------------------------------------------------------
    L = ["# Migration du graphe unifié vers le modèle d'identité v5", "",
         f"Graphe v4 : {n_v4:,} triplets ; graphe v5 : {len(g):,} triplets.".replace(",", " "), "",
         "## Opérations", "", "| Opération | Nombre |", "|---|---|"]
    for k, lib in [("sessions", "Sessions de jeu"),
                   ("apprenants_crees", "Apprenants non identifiés créés (un par session)"),
                   ("evenements_rattaches", "Événements rattachés à leur session et à leur apprenant"),
                   ("identifiants_de_session", "Identifiants de session déplacés (sourceLearnerId vers sessionId)"),
                   ("identifiants_deduits", "Identifiants de session repris de l'IRI de la session (sessionId)"),
                   ("proprietes_transferees", "Propriétés de personne transférées à l'apprenant"),
                   ("types_personne_retires", "Types de personne retirés des sessions"),
                   ("autres_liens_redirigés", "Autres liens redirigés vers l'apprenant")]:
        L.append(f"| {lib} | {st.get(k, 0):,} |".replace(",", " "))
    L += ["", "## Effectifs par plateforme", "",
          "| Plateforme | Événements v4 | Événements v5 | « Apprenants » v4 | Apprenants v5 |",
          "|---|---|---|---|---|"]
    for p in sorted(set(avant) | set(apres)):
        a, b = avant.get(p, (0, 0)), apres.get(p, (0, 0))
        L.append(f"| {p} | {a[0]:,} | {b[0]:,} | {a[1]:,} | {b[1]:,} |".replace(",", " "))
    L += ["", "Le nombre d'événements ne change pas. Pour Jo Wilder, les « apprenants » v4 étaient "
          "des sessions ; en v5, ce sont des apprenants non identifiés, un par session.", "",
          "## Invariants du modèle v5", "", "| Contrôle | Obtenu | Attendu |", "|---|---|---|"]
    L += [f"| {c} | {n} | {a} |" for c, n, a in inv]
    L += ["", "## Types des littéraux", ""]
    if lit:
        L += ["Littéraux dont le type diffère de la portée déclarée dans l'ontologie (HermiT les juge "
              "incohérents ; corriger le script de construction du graphe ou la portée) :", "",
              "| Propriété | Portée | Type trouvé | Nombre |", "|---|---|---|---|"]
        L += [f"| {p} | {r} | {d} | {n} |" for p, r, d, n in lit]
    else:
        L.append("Tous les littéraux respectent la portée déclarée de leur propriété.")
    L += ["", "## Cohérence (HermiT)", "",
          f"Portée : {'2 000 événements tirés au hasard' if n_max else 'graphe complet'}.", "",
          "| Graphe | Résultat | Attendu |", "|---|---|---|",
          f"| v4, avec l'ontologie v5 | {h_avant} | incohérent |",
          f"| v5 (migré) | {h_apres} | cohérent |"]
    RAPPORT.write_text("\n".join(L) + "\n", encoding="utf-8")

    print(f"Sessions migrées : {st['sessions']:,} ; événements rattachés : {st.get('evenements_rattaches', 0):,}")
    for c, n, a in inv:
        print(f"  {c} : {n} (attendu {a})")
    if lit:
        print(f"  Littéraux de type inattendu : {lit}")
    print(f"HermiT : v4 {h_avant} (attendu incohérent) ; v5 {h_apres} (attendu cohérent)")
    print(f"Écrit : {GRAPHE_V5.name}, {RAPPORT.name}")


if __name__ == "__main__":
    main()
