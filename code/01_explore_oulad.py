import pandas as pd

from commun import BASE

DATA_PATH = BASE / "OULAD"

student_info = pd.read_csv(DATA_PATH / "studentInfo.csv")
student_vle  = pd.read_csv(DATA_PATH / "studentVle.csv")
student_reg  = pd.read_csv(DATA_PATH / "studentRegistration.csv")

print("=== studentInfo ===")
print(f"Lignes : {len(student_info)}")
print(f"Colonnes : {list(student_info.columns)}")
print(f"Résultats : {student_info['final_result'].value_counts().to_dict()}\n")

print("=== studentVle (interactions LMS) ===")
print(f"Lignes : {len(student_vle)}")
print(f"Colonnes : {list(student_vle.columns)}")
print(f"Apprenants uniques : {student_vle['id_student'].nunique()}\n")

print("=== studentRegistration ===")
print(f"Lignes : {len(student_reg)}")
print(f"Colonnes : {list(student_reg.columns)}\n")

print("=== Résumé global ===")
print(f"Apprenants uniques : {student_info['id_student'].nunique()}")
print(f"Modules : {student_info['code_module'].unique()}")
print(f"Périodes : {student_info['code_presentation'].unique()}")