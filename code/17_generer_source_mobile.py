"""
17_generer_source_mobile.py
Génère une source SIMULÉE : le journal d'une application mobile de révision,
utilisée par les mêmes étudiants qu'OULAD.

Par défaut, la population est celle de la démonstration du chapitre 6 : les
inscriptions présentes dans les 5 000 premières lignes de studentVle.csv
(303 inscriptions du module AAA). L'option --tout couvre toutes les inscriptions.

L'application a son propre vocabulaire, ses propres identifiants de comptes et
des horodatages absolus : elle reproduit les hétérogénéités syntaxique,
sémantique, temporelle et d'identité décrites au chapitre 2.

Usage :
    python 17_generer_source_mobile.py                 # démonstration, alpha = 0,3
    python 17_generer_source_mobile.py --alpha 0.6
    python 17_generer_source_mobile.py --tout          # toutes les inscriptions

Sorties (dossier BASE/source_mobile_simulee/) :
    journal_mobile.csv              journal natif de l'application
    registre_identites.csv          registre de l'établissement (identifiant institutionnel,
                                    id_student OULAD, compte mobile)
    verite_simulation_AUDIT.csv     variables latentes : pour l'audit, jamais comme variable
    parametres_generation.json      paramètres, graine et effectifs
"""
import argparse
import json
import sys
from datetime import datetime, timezone

import pandas as pd

import mobile_commun as mc

sys.stdout.reconfigure(encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--alpha", type=float, default=0.3,
                    help="force du signal propre à la source mobile (0 = aucun)")
    ap.add_argument("--tout", action="store_true", help="toutes les inscriptions d'OULAD")
    ap.add_argument("--lignes-demo", type=int, default=5000,
                    help="nombre de lignes de studentVle définissant la démonstration")
    ap.add_argument("--graine", type=int, default=mc.SEED)
    args = ap.parse_args()

    if not mc.OULAD.exists():
        raise SystemExit(f"Dossier OULAD introuvable : {mc.OULAD}\n"
                         "Corrigez BASE dans mobile_commun.py ou la variable MEMOIRE_BASE.")
    out = mc.DOSSIER_MOBILE
    out.mkdir(parents=True, exist_ok=True)

    if args.tout:
        print("Population : toutes les inscriptions d'OULAD.")
        cles = None
    else:
        tete = mc.lire_oulad("studentVle.csv", nrows=args.lignes_demo, usecols=mc.KEYS)
        cles = tete.drop_duplicates()
        print(f"Population : inscriptions des {args.lignes_demo:,} premières lignes de "
              f"studentVle.csv, soit {len(cles):,} inscriptions "
              f"({', '.join(sorted(cles['code_module'].unique()))}).")

    insc = mc.preparer_inscriptions(cles)
    res = mc.generer_source_mobile(insc, alpha=args.alpha, graine=args.graine)
    journal, registre, verite = res["journal"], res["registre"], res["verite"]

    journal.to_csv(out / "journal_mobile.csv", index=False)
    registre.to_csv(out / "registre_identites.csv", index=False, sep=";")
    verite.to_csv(out / "verite_simulation_AUDIT.csv", index=False, sep=";", decimal=",")

    n_etu = len(registre)
    installe = verite.drop_duplicates("id_student")["installe"].sum()
    relie = (registre["compte_mobile"] != "").sum()
    resume = {
        "avertissement": "Données synthétiques : ne pas présenter comme des observations.",
        "date_generation": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "alpha": args.alpha, "graine": args.graine, "population_complete": args.tout,
        "parametres": {k: (list(v) if isinstance(v, tuple) else v) for k, v in mc.PARAMS.items()},
        "probabilites_actions": mc.PROBA_ACTIONS,
        "inscriptions": len(insc), "etudiants": n_etu,
        "etudiants_avec_application": int(installe),
        "comptes_rattaches_au_registre": int(relie),
        "evenements": len(journal),
        "evenements_par_action": journal["action"].value_counts().to_dict(),
    }
    (out / "parametres_generation.json").write_text(
        json.dumps(resume, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\nInscriptions : {len(insc):,} ; étudiants : {n_etu:,}")
    print(f"Étudiants ayant installé l'application : {installe:,} ({installe / n_etu:.1%})")
    print(f"Comptes rattachés au registre : {relie:,} ({relie / max(installe, 1):.1%} des comptes)")
    print(f"Événements générés : {len(journal):,}")
    print(journal["action"].value_counts().to_string())
    print(f"\nFichiers écrits dans : {out}")
    print("Rappel : données synthétiques, à déclarer comme telles dans le mémoire.")


if __name__ == "__main__":
    main()
