"""
06_check_duplicates.py
Étape 6 : diagnostic des doublons dans le LRS. Lecture seule : le script n'envoie que des
requêtes GET, ne supprime rien et n'écrit aucun fichier.

  python 06_check_duplicates.py                diagnostic du fichier source et du LRS
  python 06_check_duplicates.py --source       fichier source seulement, sans accès au LRS

Deux questions :
  1. Dans OULAD, le triplet (étudiant, ressource, jour) suffit-il à identifier une trace ?
  2. Le LRS contient-il chaque trace une fois et une seule ? Les identifiants déterministes
     (UUID v5) du script 02b permettent de le vérifier ligne par ligne.
"""
import json
import sys
import uuid
from collections import Counter

import pandas as pd
import requests

from commun import BASE, KEY, SECRET, page_suivante, url_statements

N_ROWS  = 5000     # même échantillon que le script 02b
HEADERS = {"X-Experience-API-Version": "1.0.3"}

# ------------------------------------------------------------------
# 1. Fichier source : les 5000 lignes converties par le script 02b
# ------------------------------------------------------------------
vle = pd.read_csv(BASE / "OULAD" / "studentVle.csv", nrows=N_ROWS)
print("--- Fichier source (studentVle.csv) ---")
print(f"Lignes converties                       : {len(vle)}")
print(f"Lignes complètes uniques                : {len(vle.drop_duplicates())}")
print(f"Triplets (étudiant, ressource, jour)    : "
      f"{len(vle.drop_duplicates(['id_student', 'id_site', 'date']))}")
if "--source" in sys.argv:
    sys.exit()

# ------------------------------------------------------------------
# 2. Lecture du LRS (100 déclarations par appel)
# ------------------------------------------------------------------
statements, url, params = [], url_statements(), {"limit": 100}
with requests.Session() as session:
    while url:
        r = session.get(url, params=params, auth=(KEY, SECRET), headers=HEADERS, timeout=60)
        r.raise_for_status()
        data = r.json()
        statements.extend(data["statements"])
        url, params = page_suivante(data.get("more")), None


def plateforme(st):
    return st.get("context", {}).get("platform") or "(non précisée)"


def contenu(st):
    """Ce que dit la déclaration, sans son identifiant ni ses dates d'envoi et de stockage."""
    acteur = st["actor"].get("account") or st["actor"].get("mbox")
    return json.dumps([acteur, st["verb"]["id"], st["object"].get("id"), st.get("timestamp"),
                       st.get("result"), st.get("context", {}).get("extensions")], sort_keys=True)


def version_uuid(st):
    try:
        return uuid.UUID(st["id"]).version
    except ValueError:
        return None


print("\n--- LRS ---")
print(f"Déclarations lues                       : {len(statements)}")
print(f"Identifiants uniques                    : {len({s['id'] for s in statements})}")

# Un contenu répété sous deux identifiants n'est un doublon d'envoi que si la source ne le
# répète pas elle-même : la partie 3 tranche pour les interactions OULAD.
print(f"\n{'Plateforme':28s} {'total':>6s} {'UUID v5':>8s} {'contenus répétés':>17s}")
for p, total in Counter(map(plateforme, statements)).most_common():
    lot = [s for s in statements if plateforme(s) == p]
    v5  = sum(version_uuid(s) == 5 for s in lot)
    print(f"{p[:28]:28s} {total:6d} {v5:8d} {total - len(set(map(contenu, lot))):17d}")

# ------------------------------------------------------------------
# 3. Interactions OULAD : comparaison ligne par ligne avec la source
# ------------------------------------------------------------------
attendus  = {str(uuid.uuid5(uuid.NAMESPACE_URL, f"oulad-vle/{i}")) for i in vle.index}
presents  = Counter(s["id"] for s in statements if plateforme(s) == "Moodle-OULAD"
                    and s["verb"]["id"].endswith("/interacted"))
manquants = attendus - set(presents)
en_trop   = set(presents) - attendus
repetes   = sum(n - 1 for n in presents.values())

print("\n--- Interactions OULAD : LRS comparé au fichier source ---")
print(f"Traces attendues                        : {len(attendus)}")
print(f"Déclarations présentes                  : {sum(presents.values())}")
print(f"Traces manquantes                       : {len(manquants)}")
print(f"Déclarations sans ligne source          : {len(en_trop)}")
print(f"Identifiants répétés                    : {repetes}")

propre = not (manquants or en_trop or repetes)
print("\n✓ Chaque trace est présente une fois et une seule" if propre
      else "\n✗ Le LRS ne correspond pas au fichier source")
sys.exit(0 if propre else 1)
