"""
04_check_ontology.py
Étape 4 : contrôle des espaces de noms de l'ontologie. Lecture seule.

  python 04_check_ontology.py                  contrôle learner_ontology_v5.owl
  python 04_check_ontology.py autre.owl        contrôle un autre fichier du dossier des données

Le script vérifie que :
  - tout ce que l'ontologie déclare ou type est dans l'espace de noms du mémoire ;
  - aucun IRI ne vient d'un espace de noms inattendu (faute de frappe, « file:// »...) ;
  - tout terme du mémoire employé comme propriété ou comme classe est bien déclaré.
Si learner_ontology_populated.owl (script 03) est présent, ses individus sont comptés aussi.
"""
import sys
from collections import Counter

from rdflib import Graph, OWL, RDF, RDFS, URIRef, XSD

from commun import BASE

NS        = "http://memoire-hayfa.org/learner-ontology#"
STANDARDS = {str(OWL): "OWL", str(RDF): "RDF", str(RDFS): "RDFS", str(XSD): "XSD"}
TYPES_DECLARATION = {OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty,
                     OWL.AnnotationProperty, OWL.NamedIndividual}

FICHIER = BASE / (sys.argv[1] if len(sys.argv) > 1 else "learner_ontology_v5.owl")
PEUPLEE = BASE / "learner_ontology_populated.owl"


def espace(iri):
    """Partie de l'IRI qui précède le nom local (jusqu'au dernier # ou /)."""
    iri = str(iri)
    coupe = iri.rfind("#") if "#" in iri else iri.rfind("/")
    return iri[:coupe + 1]


def charger(chemin):
    if not chemin.exists():
        raise SystemExit(f"Fichier introuvable : {chemin}")
    g = Graph()
    with open(chemin, "rb") as flux:
        g.parse(flux, format="xml", publicID=NS)
    return g


def types_hors_ns(g):
    """Sujets typés (classes, propriétés, individus) hors de l'espace de noms du mémoire."""
    return sorted({s for s in g.subjects(RDF.type, None)
                   if isinstance(s, URIRef) and not str(s).startswith(NS)
                   and str(s) != NS.rstrip("#")})      # l'ontologie elle-même


# ------------------------------------------------------------------
# 1. Espaces de noms employés
# ------------------------------------------------------------------
g = charger(FICHIER)
print(f"Fichier            : {FICHIER.name}")
print(f"Nombre de triplets : {len(g)}\n")

iris = {t for triplet in g for t in triplet if isinstance(t, URIRef)}
iris |= {o.datatype for o in g.objects() if getattr(o, "datatype", None)}
compte = Counter(espace(i) for i in iris if str(i) != NS.rstrip("#"))

print("IRI distincts par espace de noms :")
for ns, n in compte.most_common():
    nom = "mémoire" if ns == NS else STANDARDS.get(ns, "INATTENDU")
    print(f"  {nom:9s} {n:5d}  {ns}")
inattendus = sorted(i for i in iris if str(i) != NS.rstrip("#")
                    and espace(i) != NS and espace(i) not in STANDARDS)

# ------------------------------------------------------------------
# 2. Déclarations
# ------------------------------------------------------------------
print("\nTermes déclarés :")
for t in sorted(TYPES_DECLARATION):
    print(f"  {str(t).split('#')[-1]:19s} {len(set(g.subjects(RDF.type, t))):5d}")

declares  = {s for t in TYPES_DECLARATION for s in g.subjects(RDF.type, t)}
employes  = set(g.predicates()) | set(g.objects(None, RDF.type))
for p in (RDFS.subClassOf, RDFS.domain, RDFS.range, RDFS.subPropertyOf, OWL.inverseOf):
    employes |= set(g.objects(None, p))
non_declares = sorted(t for t in employes if isinstance(t, URIRef)
                      and str(t).startswith(NS) and t not in declares)
hors_ns = types_hors_ns(g)

# ------------------------------------------------------------------
# 3. Compte rendu (les trois comptes doivent être à 0)
# ------------------------------------------------------------------
print()
anomalies = 0
for libelle, liste in [("Sujets typés hors de l'espace de noms du mémoire", hors_ns),
                       ("IRI d'un espace de noms inattendu", inattendus),
                       ("Termes du mémoire employés sans être déclarés", non_declares)]:
    print(f"{libelle:50s}: {len(liste)}")
    for i in liste[:10]:
        print(f"    {i}")
    anomalies += len(liste)

# ------------------------------------------------------------------
# 4. Ontologie peuplée par le script 03 (facultatif)
# ------------------------------------------------------------------
if len(sys.argv) == 1 and PEUPLEE.exists():
    p = charger(PEUPLEE)
    print(f"\nOntologie peuplée ({PEUPLEE.name}) : {len(p)} triplets")
    for cls in ["Learner", "Activity", "Platform", "LearningEvent"]:
        print(f"  {cls:14s}: {len(set(p.subjects(RDF.type, URIRef(NS + cls))))} individus")
    hors = types_hors_ns(p)
    print(f"  Sujets typés hors de l'espace de noms : {len(hors)}")
    anomalies += len(hors)

print("\n✓ Aucune anomalie" if anomalies == 0 else f"\n✗ {anomalies} anomalie(s)")
sys.exit(1 if anomalies else 0)
