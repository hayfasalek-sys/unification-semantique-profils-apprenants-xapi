"""
10b_ontologie_v5.py
Corrige le modèle d'identité de l'ontologie : version 4.1 -> version 5.

Le problème de la v4.1
----------------------
GameSession y est à la fois :
  - une sous-classe de Learner : une session serait un apprenant ;
  - le sujet de sessionOfLearner : une session appartient à un apprenant.
Ces deux lectures se contredisent. Une session de jeu est une période d'activité,
pas une personne. Tant qu'elle reste un Learner, on ne peut pas dire proprement
qu'un même apprenant a joué au jeu et suivi un cours.

Le modèle v5 : trois niveaux
----------------------------
  Learner          la personne, identité unifiée et indépendante des plateformes ;
                   Student : identifiée par l'établissement ;
                   UnidentifiedLearner : connue seulement par une plateforme
  PlatformAccount  un identifiant de la personne sur une plateforme (l'acteur xAPI)
  LearningSession  une période d'activité sur une plateforme ; GameSession en est une

Chaque événement garde son identité d'origine (viaAccount, inSession), comme il
garde son vocabulaire d'origine. Il reçoit l'apprenant par deux chaînes de
propriétés, que le raisonneur sait appliquer :
  viaAccount o accountOf        -> hasLearner
  inSession  o sessionOfLearner -> hasLearner

Les quatre classes de haut niveau sont disjointes : Learner, PlatformAccount,
LearningSession et LearningEvent. Traiter une session comme un apprenant rend
donc l'ontologie incohérente, et HermiT le détecte.

Usage :
    python 10b_ontologie_v5.py                      chemin par défaut ci-dessous
    python 10b_ontologie_v5.py mon_ontologie_v4.owl

Sorties (dans BASE) :
    learner_ontology_v5.owl            RDF/XML, à ouvrir dans Protégé
    modifications_v4_vers_v5.csv       chaque triplet retiré ou ajouté, avec son motif
"""
import csv
import os
import sys
from pathlib import Path

from rdflib import OWL, RDF, RDFS, XSD, BNode, Graph, Literal, Namespace, URIRef
from rdflib.collection import Collection

import commun  # Java pour HermiT, chargement des .owl sous Windows

sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(os.environ.get("MEMOIRE_BASE", str(Path(__file__).resolve().parent.parent)))
ENTREE = BASE / "learner_ontology_v4_crossplatform_corrige.owl"
SORTIE = BASE / "learner_ontology_v5.owl"

NS = "http://memoire-hayfa.org/learner-ontology#"
O = Namespace(NS)
ONTO = URIRef(NS)


def court(x) -> str:
    if isinstance(x, Literal):
        s = str(x)
        return f'"{s[:60]}…"' if len(s) > 60 else f'"{s}"'
    if isinstance(x, BNode):
        return "[nœud anonyme]"
    s = str(x)
    for pre, rempl in [(NS, ":"), (str(OWL), "owl:"), (str(RDFS), "rdfs:"), (str(RDF), "rdf:"),
                       (str(XSD), "xsd:")]:
        if s.startswith(pre):
            return rempl + s[len(pre):]
    return f"<{s}>"


def corriger(g: Graph) -> list[tuple[str, str, str]]:
    journal = []

    def retirer(t, motif):
        if t in g:
            g.remove(t)
            journal.append(("retiré", " ".join(court(x) for x in t), motif))

    def ajouter(t, motif):
        if t not in g:
            g.add(t)
            journal.append(("ajouté", " ".join(court(x) for x in t), motif))

    def remplacer(s, p, nouveau, motif):
        for o in list(g.objects(s, p)):
            if o != nouveau:
                retirer((s, p, o), motif)
        ajouter((s, p, nouveau), motif)

    # --- 1. Une session n'est pas un apprenant ---------------------------------
    retirer((O.GameSession, RDFS.subClassOf, O.Learner),
            "une session de jeu est une période d'activité, pas une personne")
    retirer((O.GameSession, OWL.disjointWith, O.Student),
            "remplacée par la disjonction des classes de haut niveau")
    retirer((O.Student, OWL.disjointWith, O.GameSession),
            "remplacée par la disjonction des classes de haut niveau")
    ajouter((O.LearningSession, RDF.type, OWL.Class), "niveau « session »")
    ajouter((O.LearningSession, RDFS.label, Literal("Learning session")), "niveau « session »")
    ajouter((O.LearningSession, RDFS.comment, Literal(
        "A period of activity on one platform. It belongs to a learner but is not a learner.")),
        "niveau « session »")
    ajouter((O.GameSession, RDFS.subClassOf, O.LearningSession), "une session de jeu est une session")
    remplacer(O.GameSession, RDFS.comment, Literal(
        "Play session in a serious game, the only unit identified by Jo Wilder. It is not a learner: "
        "it belongs to the learner who played it (sessionOfLearner), who may be an identified "
        "Student or an UnidentifiedLearner."), "définition corrigée")

    # --- 2. La personne -----------------------------------------------------
    remplacer(O.Learner, RDFS.comment, Literal(
        "A person who learns: the unified identity, independent of any platform. Platform "
        "accounts and sessions are linked to it; they are not learners themselves."),
        "Learner désigne désormais la personne")
    ajouter((O.UnidentifiedLearner, RDF.type, OWL.Class), "apprenant connu d'une seule plateforme")
    ajouter((O.UnidentifiedLearner, RDFS.subClassOf, O.Learner), "apprenant connu d'une seule plateforme")
    ajouter((O.UnidentifiedLearner, RDFS.label, Literal("Unidentified learner")),
            "apprenant connu d'une seule plateforme")
    ajouter((O.UnidentifiedLearner, RDFS.comment, Literal(
        "A learner known only through one platform (a game session, an account absent from the "
        "institutional registry). Deliberately not disjoint from Student: under the open-world "
        "assumption, this person may be a student who has not been identified.")),
        "apprenant connu d'une seule plateforme")

    # --- 3. L'identifiant de plateforme -------------------------------------
    ajouter((O.PlatformAccount, RDF.type, OWL.Class), "niveau « identifiant de plateforme »")
    ajouter((O.PlatformAccount, RDFS.label, Literal("Platform account")),
            "niveau « identifiant de plateforme »")
    ajouter((O.PlatformAccount, RDFS.comment, Literal(
        "An identifier of a learner on one platform, as recorded in the xAPI actor (account or "
        "address). It designates a person only through accountOf.")),
        "niveau « identifiant de plateforme »")
    for p, dom, rng, motif in [
        (O.accountOf, O.PlatformAccount, O.Learner, "relie un identifiant de plateforme à la personne"),
        (O.holdsAccount, O.Learner, O.PlatformAccount, "inverse de accountOf"),
        (O.viaAccount, O.LearningEvent, O.PlatformAccount, "identité sous laquelle la trace a été enregistrée"),
        (O.inSession, O.LearningEvent, O.LearningSession, "session au cours de laquelle la trace a été produite"),
    ]:
        ajouter((p, RDF.type, OWL.ObjectProperty), motif)
        ajouter((p, RDFS.domain, dom), motif)
        ajouter((p, RDFS.range, rng), motif)
    ajouter((O.accountOf, RDF.type, OWL.FunctionalProperty), "un identifiant désigne au plus une personne")
    ajouter((O.holdsAccount, OWL.inverseOf, O.accountOf), "inverse de accountOf")

    # --- 4. Sessions : domaine et portée corrigés ----------------------------
    remplacer(O.sessionOfLearner, RDFS.domain, O.LearningSession,
              "toute session appartient à un apprenant")
    remplacer(O.sessionOfLearner, RDFS.range, O.Learner,
              "l'apprenant peut ne pas être un étudiant identifié")
    remplacer(O.hasSession, RDFS.domain, O.Learner, "inverse de sessionOfLearner")
    remplacer(O.hasSession, RDFS.range, O.LearningSession, "inverse de sessionOfLearner")

    # --- 5. Rattachement des événements par chaînes de propriétés -------------
    for chaine, motif in [((O.viaAccount, O.accountOf), "événement -> identifiant -> personne"),
                          ((O.inSession, O.sessionOfLearner), "événement -> session -> personne")]:
        deja = any(list(Collection(g, l)) == list(chaine)
                   for l in g.objects(O.hasLearner, OWL.propertyChainAxiom))
        if not deja:
            l = BNode()
            Collection(g, l, list(chaine))
            g.add((O.hasLearner, OWL.propertyChainAxiom, l))
            journal.append(("ajouté", f":hasLearner owl:propertyChainAxiom ( {court(chaine[0])} "
                                      f"{court(chaine[1])} )", motif))

    # --- 6. Identifiants -----------------------------------------------------
    for p, dom, motif in [(O.institutionalId, None, "identifiant attribué par l'établissement, pivot de la réconciliation"),
                          (O.sessionId, O.LearningSession, "identifiant de session fourni par la plateforme")]:
        ajouter((p, RDF.type, OWL.DatatypeProperty), motif)
        ajouter((p, RDFS.range, XSD.string), motif)
        if dom is not None:
            ajouter((p, RDFS.domain, dom), motif)

    # --- 7. Disjonction des classes de haut niveau ---------------------------
    existe = False
    for b in g.subjects(RDF.type, OWL.AllDisjointClasses):
        membres = set(Collection(g, next(g.objects(b, OWL.members))))
        if {O.Learner, O.PlatformAccount, O.LearningSession, O.LearningEvent} <= membres:
            existe = True
    if not existe:
        b, l = BNode(), BNode()
        Collection(g, l, [O.Learner, O.PlatformAccount, O.LearningSession, O.LearningEvent])
        g.add((b, RDF.type, OWL.AllDisjointClasses))
        g.add((b, OWL.members, l))
        journal.append(("ajouté", "AllDisjointClasses( :Learner :PlatformAccount :LearningSession "
                                  ":LearningEvent )", "une personne, un identifiant, une session et "
                                                      "un événement sont des choses distinctes"))

    # --- 8. Version ---------------------------------------------------------
    remplacer(ONTO, OWL.versionInfo, Literal("5.0"), "nouvelle version")
    remplacer(ONTO, RDFS.comment, Literal(
        "Version 5.0: identity is modelled on three levels (person, platform account, session). "
        "A game session is no longer a learner."), "nouvelle version")
    return journal


def verifier(chemin: Path) -> None:
    """Contrôles HermiT : cohérence, classes insatisfiables, erreur v4 détectée, chaînes et contre-épreuve."""
    try:
        import owlready2
    except ImportError:
        print("owlready2 absent : ouvrez learner_ontology_v5.owl dans Protégé et lancez HermiT.")
        return
    probleme = commun.preparer_hermit(owlready2)
    if probleme:
        print("  Contrôles HermiT non effectués. " + probleme)
        return
    base = Graph().parse(chemin, format="xml")
    dossier = chemin.parent / "tests_v5"
    dossier.mkdir(exist_ok=True)

    def raisonner(g: Graph, nom: str, inferer=False):
        f = dossier / f"{nom}.owl"
        g.serialize(f, format="xml")
        monde = owlready2.World()
        commun.charger_owl(monde, f)
        try:
            owlready2.sync_reasoner_hermit(monde, infer_property_values=inferer, debug=0)
        except owlready2.OwlReadyInconsistentOntologyError:
            return "incohérente", monde
        return "cohérente", monde

    # 1. Ontologie seule
    etat, monde = raisonner(base, "ontologie_v5")
    insat = [c.name for c in monde.inconsistent_classes()] if etat == "cohérente" else []
    print(f"  Ontologie v5 : {etat} ; classes insatisfiables : {insat or 'aucune'}")

    # 2. L'erreur de la v4 : un événement rattaché (hasLearner) à une session de jeu
    g = Graph(); g += base
    g.add((O.test_session, RDF.type, O.GameSession))
    g.add((O.test_evenement, RDF.type, O.NavigationEvent))
    g.add((O.test_evenement, O.hasLearner, O.test_session))
    etat2, _ = raisonner(g, "test_session_comme_apprenant")
    print(f"  Événement rattaché à une session comme à un apprenant (modèle v4) : {etat2} "
          f"(attendu : incohérente)")

    # 3. Les chaînes de propriétés donnent bien l'apprenant
    g = Graph(); g += base
    for t in [(O.test_etudiant, RDF.type, O.Student), (O.test_compte, RDF.type, O.PlatformAccount),
              (O.test_compte, O.accountOf, O.test_etudiant),
              (O.test_e1, RDF.type, O.AssessmentEvent), (O.test_e1, O.viaAccount, O.test_compte),
              (O.test_joueur, RDF.type, O.UnidentifiedLearner), (O.test_session, RDF.type, O.GameSession),
              (O.test_session, O.sessionOfLearner, O.test_joueur),
              (O.test_e2, RDF.type, O.NavigationEvent), (O.test_e2, O.inSession, O.test_session)]:
        g.add(t)
    etat3, monde = raisonner(g, "test_chaines", inferer=True)
    rg = monde.as_rdflib_graph()
    e1 = {str(o) for o in rg.objects(O.test_e1, O.hasLearner)}
    e2 = {str(o) for o in rg.objects(O.test_e2, O.hasLearner)}
    ok = str(O.test_etudiant) in e1 and str(O.test_joueur) in e2
    print(f"  Chaînes de propriétés : {etat3} ; hasLearner inféré pour les deux événements : "
          f"{'oui' if ok else 'NON'}")

    # 4. Contre-épreuve : sans le lien accountOf, rien n'est inféré pour l'événement du compte
    g.remove((O.test_compte, O.accountOf, O.test_etudiant))
    _, monde = raisonner(g, "test_contre_epreuve", inferer=True)
    e1 = {str(o) for o in monde.as_rdflib_graph().objects(O.test_e1, O.hasLearner)}
    print(f"  Contre-épreuve sans accountOf : hasLearner inféré pour l'événement du compte : "
          f"{'NON (attendu)' if not e1 else 'oui (ANOMALIE)'}")
    for f in dossier.glob("*.owl"):
        f.unlink()
    dossier.rmdir()


def main():
    entree = Path(sys.argv[1]) if len(sys.argv) > 1 else ENTREE
    if not entree.exists():
        cands = sorted(p.name for p in BASE.glob("*.owl"))
        raise SystemExit(f"Ontologie introuvable : {entree}\nFichiers .owl dans {BASE} : {cands or 'aucun'}")
    g = Graph()
    g.parse(entree, format="xml" if entree.suffix.lower() in (".owl", ".rdf", ".xml") else "turtle")
    g.bind("", O)
    n0 = len(g)
    journal = corriger(g)
    g.serialize(SORTIE, format="xml")
    with open(BASE / "modifications_v4_vers_v5.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["operation", "triplet", "motif"])
        w.writerows(journal)
    print(f"{entree.name} : {n0} triplets -> {SORTIE.name} : {len(g)} triplets "
          f"({sum(j[0] == 'retiré' for j in journal)} retirés, {sum(j[0] == 'ajouté' for j in journal)} ajoutés)")
    for op, t, motif in journal:
        print(f"  {op:7s} {t}  ({motif})")
    print("Vérifications HermiT :")
    verifier(SORTIE)


if __name__ == "__main__":
    main()
