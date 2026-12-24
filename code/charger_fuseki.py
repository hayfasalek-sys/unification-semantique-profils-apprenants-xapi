"""
charger_fuseki.py
Charge l'ontologie et le graphe unifié dans Fuseki, puis vérifie le chargement.

Crée le jeu de données s'il n'existe pas (stockage TDB2), remplace son graphe par
défaut si on le demande, envoie les fichiers, puis exécute la requête de la
figure 6.1 pour contrôler les effectifs par plateforme.

Usage :
    python charger_fuseki.py                         fichiers par défaut, ajout
    python charger_fuseki.py --remplacer             vide d'abord le graphe par défaut
    python charger_fuseki.py fichier1.owl fichier2.ttl

Fichiers par défaut (dans BASE) : learner_ontology_v5.owl, puis le graphe le plus
complet disponible : resultats_fusion/unified_profiles_3_sources.ttl, sinon
unified_profiles_v5.ttl, sinon unified_profiles.ttl.

Variables d'environnement : FUSEKI_ADMIN_URL (http://localhost:3030),
FUSEKI_DATASET (unified_profiles), FUSEKI_ADMIN_PASSWORD, MEMOIRE_BASE.
"""
import argparse
import os
import sys
from pathlib import Path

import requests

import commun  # noqa: F401  (lit le fichier .env : mot de passe Fuseki, dossier des données)

sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(os.environ.get("MEMOIRE_BASE", str(Path(__file__).resolve().parent.parent)))
URL = os.environ.get("FUSEKI_ADMIN_URL", "http://localhost:3030").rstrip("/")
DATASET = os.environ.get("FUSEKI_DATASET", "unified_profiles")
AUTH = ("admin", os.environ.get("FUSEKI_ADMIN_PASSWORD", ""))

TYPES = {".owl": "application/rdf+xml", ".rdf": "application/rdf+xml", ".xml": "application/rdf+xml",
         ".ttl": "text/turtle", ".nt": "application/n-triples"}
REQUETE = """PREFIX :     <http://memoire-hayfa.org/learner-ontology#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?plateforme (COUNT(?e) AS ?nb)
WHERE { ?e :hasPlatform/:platformName ?plateforme ; a ?concept .
        ?concept rdfs:subClassOf :LearningEvent . }
GROUP BY ?plateforme ORDER BY ?plateforme"""


def fichiers_par_defaut() -> list[Path]:
    liste = [BASE / "learner_ontology_v5.owl"]
    for g in (BASE / "resultats_fusion" / "unified_profiles_3_sources.ttl",
              BASE / "unified_profiles_v5.ttl", BASE / "unified_profiles.ttl"):
        if g.exists():
            liste.append(g)
            break
    return liste


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fichiers", nargs="*")
    ap.add_argument("--remplacer", action="store_true", help="vider le graphe par défaut avant l'envoi")
    args = ap.parse_args()
    fichiers = [Path(f) for f in args.fichiers] or fichiers_par_defaut()
    absents = [str(f) for f in fichiers if not f.exists()]
    if absents:
        raise SystemExit(f"Fichiers introuvables : {absents}")

    s = requests.Session()
    s.auth = AUTH
    try:
        r = s.get(f"{URL}/$/ping", timeout=10)
    except requests.RequestException as exc:
        raise SystemExit(f"Fuseki injoignable à {URL} : {exc}\nLe conteneur est-il démarré ?")

    r = s.post(f"{URL}/$/datasets", data={"dbName": DATASET, "dbType": "tdb2"}, timeout=30)
    if r.status_code in (200, 201):
        print(f"Jeu de données « {DATASET} » créé (TDB2).")
    elif r.status_code == 409:
        print(f"Jeu de données « {DATASET} » déjà présent.")
    elif r.status_code in (401, 403):
        raise SystemExit("Accès administrateur refusé : vérifiez FUSEKI_ADMIN_PASSWORD.")
    else:
        raise SystemExit(f"Création du jeu de données refusée ({r.status_code}) : {r.text[:300]}")

    donnees = f"{URL}/{DATASET}/data"
    if args.remplacer:
        r = s.delete(donnees, params={"default": ""}, timeout=60)
        print(f"Graphe par défaut vidé ({r.status_code}).")
    for f in fichiers:
        type_mime = TYPES.get(f.suffix.lower())
        if type_mime is None:
            raise SystemExit(f"Format non reconnu : {f.name}")
        with open(f, "rb") as flux:
            r = s.post(donnees, params={"default": ""}, data=flux,
                       headers={"Content-Type": type_mime}, timeout=1800)
        if r.status_code not in (200, 201, 204):
            raise SystemExit(f"Envoi de {f.name} refusé ({r.status_code}) : {r.text[:300]}")
        print(f"Envoyé : {f.name} ({f.stat().st_size / 1e6:.1f} Mo)")

    r = s.post(f"{URL}/{DATASET}/sparql", data={"query": REQUETE},
               headers={"Accept": "application/sparql-results+json"}, timeout=300)
    r.raise_for_status()
    lignes = r.json()["results"]["bindings"]
    print("Contrôle (requête de la figure 6.1) : événements par plateforme")
    for b in lignes:
        print(f"  {b['plateforme']['value']:15s} {int(b['nb']['value']):>10,}".replace(",", " "))
    if not lignes:
        print("  Aucun événement : vérifiez que le graphe et l'ontologie sont bien chargés.")
    print(f"Point d'accès SPARQL : {URL}/{DATASET}/sparql")


if __name__ == "__main__":
    main()
