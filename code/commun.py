"""
commun.py
Réglages partagés par les scripts 01 à 11 : dossier des données, accès au LRS,
emplacement des fichiers Jo Wilder.

Les clés du LRS ne sont plus écrites dans les scripts. Elles se lisent, dans cet ordre :
  1. dans les variables d'environnement (Docker les fournit à partir du fichier .env) ;
  2. sinon, dans le fichier .env placé à côté des scripts (exécution sans Docker).
"""
import os
from pathlib import Path
from urllib.parse import urljoin

RACINE = Path(__file__).resolve().parent   # dossier des scripts, où se trouve .env


def _lire_env(chemin: Path) -> None:
    """Charge un fichier .env simple (CLE=valeur) sans écraser l'environnement."""
    if not chemin.exists():
        return
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#") or "=" not in ligne:
            continue
        cle, valeur = ligne.split("=", 1)
        os.environ.setdefault(cle.strip(), valeur.strip().strip('"').strip("'"))


_lire_env(RACINE / ".env")
if not os.environ.get("MEMOIRE_BASE") and os.environ.get("MEMOIRE_DIR"):
    os.environ["MEMOIRE_BASE"] = os.environ["MEMOIRE_DIR"]   # même dossier pour tous les scripts

# Dossier des données : MEMOIRE_BASE (Docker : /data), sinon MEMOIRE_DIR du fichier .env
BASE = Path(os.environ.get("MEMOIRE_BASE")
            or os.environ.get("MEMOIRE_DIR")
            or str(Path(__file__).resolve().parent.parent))

# ------------------------------------------------------------------
# LRS
# ------------------------------------------------------------------
# LRS_ENDPOINT se termine par /xapi/, par exemple https://votre-lrs.lrs.io/xapi/
LRS_ENDPOINT = os.environ.get("LRS_ENDPOINT", "").strip()
KEY = os.environ.get("LRS_UTILISATEUR", "").strip()
SECRET = os.environ.get("LRS_MOT_DE_PASSE", "").strip()
HEADERS = {"Content-Type": "application/json", "X-Experience-API-Version": "1.0.3"}


def url_statements() -> str:
    """Adresse de la ressource statements ; s'arrête si le LRS n'est pas configuré."""
    if not (LRS_ENDPOINT and KEY and SECRET):
        raise SystemExit("Accès au LRS non configuré : renseignez LRS_ENDPOINT, LRS_UTILISATEUR "
                         "et LRS_MOT_DE_PASSE dans le fichier .env (voir .env.example).")
    return LRS_ENDPOINT.rstrip("/") + "/statements"


def page_suivante(more: str | None) -> str | None:
    """Adresse complète de la page suivante à partir du champ « more » du LRS."""
    return urljoin(LRS_ENDPOINT, more) if more else None


# ------------------------------------------------------------------
# Jo Wilder
# ------------------------------------------------------------------
def dossier_jowilder() -> Path:
    """Le dossier Jo Wilder, quelle que soit la casse (JOWILDER, JoWilder…)."""
    for d in sorted(BASE.iterdir()) if BASE.exists() else []:
        if d.is_dir() and d.name.lower() == "jowilder":
            return d
    return BASE / "JOWILDER"


def fichier_csv(dossier: Path, nom: str) -> Path:
    """
    Le fichier nom (ex. train.csv). Après décompression de l'archive Kaggle, il se
    trouve parfois dans un dossier du même nom : JOWILDER/train.csv/train.csv.
    """
    chemin = dossier / nom
    if chemin.is_dir():
        chemin = chemin / nom
    return chemin


# ------------------------------------------------------------------
# Java (pour le raisonneur HermiT, appelé par owlready2)
# ------------------------------------------------------------------
def trouver_java() -> str | None:
    """
    Chemin de java : JAVA_EXE (fichier .env), sinon le PATH, sinon les dossiers
    d'installation habituels sous Windows, y compris le Java fourni avec Protégé.
    """
    import glob
    import shutil
    if os.environ.get("JAVA_EXE") and Path(os.environ["JAVA_EXE"]).exists():
        return os.environ["JAVA_EXE"]
    trouve = shutil.which("java")
    if trouve:
        return trouve
    racines = [os.environ.get("JAVA_HOME", ""), os.environ.get("ProgramFiles", r"C:\Program Files"),
               os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), str(Path.home())]
    motifs = ["bin/java.exe", "*/bin/java.exe", "*/*/bin/java.exe", "*/jre/bin/java.exe",
              "*/*/jre/bin/java.exe", "*/*/*/jre/bin/java.exe"]
    for r in filter(None, racines):
        for m in motifs:
            for c in sorted(glob.glob(os.path.join(r, m))):
                return c
    return None


def preparer_hermit(owlready2) -> str | None:
    """Indique à owlready2 où est Java. Renvoie un message d'erreur si Java est introuvable."""
    java = trouver_java()
    if java is None:
        return ("Java introuvable : HermiT en a besoin. Installez Java (par exemple Temurin, "
                "https://adoptium.net) ou indiquez son chemin dans .env : JAVA_EXE=C:/.../bin/java.exe")
    owlready2.JAVA_EXE = java
    return None


def charger_owl(monde, chemin) -> None:
    """
    Charge un fichier .owl dans un monde owlready2 en passant par le fichier ouvert.
    Sous Windows, le chargement par adresse « file:///C:/... » échoue (OSError) :
    owlready2 en retire « file:// » et tente d'ouvrir « /C:/... ». C'est la même
    correction que dans le script 03.
    """
    onto = monde.get_ontology("http://memoire-hayfa.org/controle/")
    with open(chemin, "rb") as flux:
        onto.load(fileobj=flux)
