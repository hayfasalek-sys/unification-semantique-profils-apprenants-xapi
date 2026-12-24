
import pandas as pd

from commun import dossier_jowilder

DATA = dossier_jowilder()

pd.set_option("display.max_columns", None)
pd.set_option("display.width", 200)

print(f"Dossier trouvé : {DATA.exists()}\n")

print("=== Fichiers ===")
for f in sorted(DATA.rglob("*.csv")):
    if not f.is_file():
        continue  # ignore les dossiers nommés *.csv
    print(f"\n=== {f.relative_to(DATA)} ===")
    try:
        df = pd.read_csv(f, nrows=5)
        print(f"Colonnes ({len(df.columns)}) : {list(df.columns)}")
        print(df.head())
    except PermissionError:
        print("  Accès refusé : fichier ouvert ailleurs ou verrouillé.")