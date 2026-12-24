"""
18_mobile_vers_xapi.py
Convertit le journal natif de l'application mobile simulée en déclarations
xAPI 1.0.3, vérifie leur structure et la fidélité de la conversion, puis, sur
demande, les envoie au LRS par lots de 100.

Choix de conversion, identiques à ceux des scripts d'OULAD et de Jo Wilder :
  - identifiant de déclaration déterministe (UUID v5) : un nouvel envoi ne crée
    pas de doublon ;
  - acteur sous la forme d'un compte propre à l'application (homePage + name) :
    l'application ne connaît pas l'identité institutionnelle ;
  - le vocabulaire natif n'est pas normalisé : la médiation sémantique reste
    l'affaire de la couche suivante (script 19) ;
  - context.platform = « MobileSimulee » et une extension « simulated » = true
    signalent les données synthétiques dans chaque déclaration.

Usage :
    python 18_mobile_vers_xapi.py              # conversion et vérifications
    python 18_mobile_vers_xapi.py --envoyer    # + envoi au LRS

Pour l'envoi, renseignez LRS_ENDPOINT, LRS_UTILISATEUR et LRS_MOT_DE_PASSE
ci-dessous (ou dans des variables d'environnement du même nom), comme dans
votre script d'envoi d'OULAD.

Sorties (dossier BASE/source_mobile_simulee/) :
    declarations_xapi_mobile.jsonl     une déclaration par ligne
    controle_conversion.csv            effectifs par action et par verbe
"""
import argparse
import json
import os
import re
import sys
import uuid

import pandas as pd

import mobile_commun as mc

sys.stdout.reconfigure(encoding="utf-8")

LRS_ENDPOINT = os.environ.get("LRS_ENDPOINT", "")          # ex. https://xxxx.lrs.io/xapi/
LRS_UTILISATEUR = os.environ.get("LRS_UTILISATEUR", "")
LRS_MOT_DE_PASSE = os.environ.get("LRS_MOT_DE_PASSE", "")
TAILLE_LOT = 100

NS_UUID = uuid.uuid5(uuid.NAMESPACE_URL, mc.DOMAINE)
RE_HORODATAGE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$")


def vers_declaration(r) -> dict:
    a = mc.ACTIONS[r.action]
    decl = {
        "id": str(uuid.uuid5(NS_UUID, f"{mc.PLATEFORME}|{r.event_id}")),
        "actor": {"objectType": "Agent",
                  "account": {"homePage": mc.DOMAINE, "name": r.app_user_id}},
        "verb": {"id": a["verbe_iri"], "display": {"fr-FR": a["affichage"], "en-US": a["verbe"]}},
        "object": {"objectType": "Activity",
                   "id": f"{mc.DOMAINE}/activities/{r.item_id}",
                   "definition": {"type": a["type_iri"],
                                  "name": {"fr-FR": f"{a['nom']} {r.item_id}"}}},
        "context": {
            "platform": mc.PLATEFORME,
            "language": "fr-FR",
            "contextActivities": {"grouping": [{
                "objectType": "Activity",
                "id": f"{mc.DOMAINE}/courses/{r.course_ref}",
                "definition": {"type": "http://adlnet.gov/expapi/activities/course"}}]},
            "extensions": {mc.EXT_SIMULE: True, mc.EXT_APPAREIL: r.device},
        },
        "timestamp": r.timestamp,
    }
    if r.action == "quiz_completed":
        k = int(r.score)
        decl["result"] = {"score": {"raw": k, "min": 0, "max": 10, "scaled": round(k / 10, 4)},
                          "completion": True}
    return decl


def verifier(decl: dict) -> list[str]:
    """Contrôles de structure xAPI 1.0.3 utiles ici (pas un validateur complet)."""
    err = []
    try:
        if uuid.UUID(decl["id"]).version != 5:
            err.append("id non UUID v5")
    except (KeyError, ValueError):
        err.append("id absent ou invalide")
    acc = decl.get("actor", {}).get("account", {})
    if not (acc.get("homePage", "").startswith("https://") and acc.get("name")):
        err.append("acteur : compte incomplet")
    for champ in (decl.get("verb", {}).get("id", ""), decl.get("object", {}).get("id", "")):
        if not re.match(r"^https?://", champ):
            err.append(f"IRI invalide : {champ!r}")
    if not decl.get("verb", {}).get("display"):
        err.append("verbe sans display")
    if not RE_HORODATAGE.match(decl.get("timestamp", "")):
        err.append("horodatage non ISO 8601")
    if decl.get("context", {}).get("extensions", {}).get(mc.EXT_SIMULE) is not True:
        err.append("marque « simulated » absente")
    sc = decl.get("result", {}).get("score")
    if sc is not None:
        if not (sc["min"] <= sc["raw"] <= sc["max"]) or not (0 <= sc["scaled"] <= 1):
            err.append("score hors bornes")
        if abs(sc["scaled"] - sc["raw"] / sc["max"]) > 1e-3:
            err.append("score normalisé incohérent")
    return err


def relire(decl: dict) -> dict:
    """Reconstitue la ligne native à partir de la déclaration (contrôle de fidélité)."""
    verbe = decl["verb"]["id"].rstrip("/").rsplit("/", 1)[-1]
    typ = decl["object"]["definition"]["type"].rstrip("/").rsplit("/", 1)[-1]
    sc = decl.get("result", {}).get("score")
    return {
        "app_user_id": decl["actor"]["account"]["name"],
        "timestamp": decl["timestamp"],
        "action": mc.CLE_VERS_ACTION[(verbe, typ)],
        "item_id": decl["object"]["id"].rsplit("/activities/", 1)[-1],
        "course_ref": decl["context"]["contextActivities"]["grouping"][0]["id"].rsplit("/", 1)[-1],
        "score": None if sc is None else sc["raw"],
        "device": decl["context"]["extensions"][mc.EXT_APPAREIL],
    }


def envoyer(declarations: list[dict]) -> None:
    import requests
    if not (LRS_ENDPOINT and LRS_UTILISATEUR and LRS_MOT_DE_PASSE):
        raise SystemExit("Renseignez LRS_ENDPOINT, LRS_UTILISATEUR et LRS_MOT_DE_PASSE.")
    url = LRS_ENDPOINT.rstrip("/") + "/statements"
    entetes = {"X-Experience-API-Version": "1.0.3", "Content-Type": "application/json"}
    ok = conflits = 0
    with requests.Session() as s:
        s.auth = (LRS_UTILISATEUR, LRS_MOT_DE_PASSE)
        for i in range(0, len(declarations), TAILLE_LOT):
            lot = declarations[i:i + TAILLE_LOT]
            r = s.post(url, json=lot, headers=entetes, timeout=60)
            if r.status_code in (200, 204):
                ok += len(lot)
            elif r.status_code == 409:
                conflits += len(lot)        # déjà présentes avec un contenu différent
            else:
                raise SystemExit(f"Lot {i // TAILLE_LOT + 1} refusé ({r.status_code}) : {r.text[:300]}")
            if (i // TAILLE_LOT) % 20 == 0:
                print(f"  {i + len(lot):,} / {len(declarations):,} déclarations envoyées")
    print(f"Envoi terminé : {ok:,} acceptées, {conflits:,} en conflit (lot déjà présent et différent).")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--envoyer", action="store_true", help="envoyer les déclarations au LRS")
    args = ap.parse_args()

    dossier = mc.DOSSIER_MOBILE
    journal = pd.read_csv(dossier / "journal_mobile.csv", dtype={"score": "Int64"},
                          keep_default_na=False, na_values=[""])
    print(f"Journal natif : {len(journal):,} événements, {journal['app_user_id'].nunique():,} comptes")

    declarations = [vers_declaration(r) for r in journal.itertuples(index=False)]

    # Écriture immédiate, avant les contrôles affichés
    with open(dossier / "declarations_xapi_mobile.jsonl", "w", encoding="utf-8") as f:
        for d in declarations:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")

    # 1. Structure
    erreurs = {}
    for d in declarations:
        for e in verifier(d):
            erreurs[e] = erreurs.get(e, 0) + 1
    ids = [d["id"] for d in declarations]
    if len(set(ids)) != len(ids):
        erreurs["identifiants en double"] = len(ids) - len(set(ids))
    print("Structure xAPI : " + ("conforme pour toutes les déclarations" if not erreurs
                                 else f"ANOMALIES {erreurs}"))

    # 2. Fidélité : la déclaration permet de reconstituer exactement la ligne native
    def texte(df):
        return df.apply(lambda col: col.map(lambda v: "" if pd.isna(v) else str(v)))
    relu = texte(pd.DataFrame([relire(d) for d in declarations]))
    natif = texte(journal.drop(columns=["event_id"]).reset_index(drop=True))
    ecarts = int((natif != relu[natif.columns]).any(axis=1).sum())
    print(f"Fidélité : {len(journal) - ecarts:,} / {len(journal):,} lignes reconstituées à l'identique")

    # 3. Effectifs par action et par verbe
    ctrl = journal["action"].value_counts().rename("journal_natif").to_frame()
    ctrl["verbe_xapi"] = [mc.ACTIONS[a]["verbe_iri"] for a in ctrl.index]
    ctrl["type_activite"] = [mc.ACTIONS[a]["type"] for a in ctrl.index]
    ctrl["declarations"] = pd.Series([relire(d)["action"] for d in declarations]).value_counts()
    ctrl.index.name = "action"
    ctrl.to_csv(dossier / "controle_conversion.csv", sep=";")
    print(ctrl.to_string())

    print(f"\n{len(declarations):,} déclarations écrites dans "
          f"{dossier / 'declarations_xapi_mobile.jsonl'}")
    print("Exemple :")
    exemple = next(d for d in declarations if "result" in d)
    print(json.dumps(exemple, ensure_ascii=False, indent=2))

    if erreurs or ecarts:
        raise SystemExit("Contrôles en échec : corriger avant d'envoyer ou de construire le graphe.")
    if args.envoyer:
        envoyer(declarations)


if __name__ == "__main__":
    main()
