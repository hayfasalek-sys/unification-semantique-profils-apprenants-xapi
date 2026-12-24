"""
Tableau de bord du graphe unifié des profils apprenants.

Couche d'accès de l'architecture (chapitre 4) : l'application interroge le graphe
unifié en SPARQL, soit sur le serveur Apache Jena Fuseki, soit directement dans
les fichiers Turtle (ontologie enrichie + graphe unifié), et répond aux scénarios
d'usage S1 (vue inter-plateformes), S3 (traçabilité d'un alignement), S2
(résultats de l'analyse prédictive) et S4 (personnalisation et recommandation de
contenus à partir du profil unifié, module personnalisation.py).

Lancement :
    pip install -r requirements.txt
    streamlit run app.py
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import altair as alt
import pandas as pd
import requests
import streamlit as st

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import personnalisation as pz  # noqa: E402  (module partagé avec le script 22)

# ---------------------------------------------------------------------------
# Constantes du modèle (chapitre 5)
# ---------------------------------------------------------------------------
NS = "http://memoire-hayfa.org/learner-ontology#"
PREFIXES = f"""PREFIX :     <{NS}>
PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
"""
CONCEPTS = [
    "ContentInteractionEvent", "NavigationEvent", "AssessmentEvent",
    "ResourceConsultationEvent", "SelfAssessmentInteractionEvent",
    "SocialInteractionEvent", "EnrollmentEvent", "PassiveExplorationEvent",
    "InterfaceEvent", "ProgressionEvent",
]
VALUES_CONCEPTS = "VALUES ?concept { " + " ".join(f":{c}" for c in CONCEPTS) + " }"
TYPES_ALIGNEMENT = {"direct": "direct", "partiel": "partiel",
                    "specifique": "spécifique", "spécifique": "spécifique"}

ICI = Path(__file__).resolve().parent
DONNEES = ICI / "donnees"
FUSEKI_DEFAUT = os.environ.get("FUSEKI_URL", "http://localhost:3030/unified_profiles/sparql")

# Couleurs : une teinte fixe par plateforme, par type d'alignement et par concept
COULEURS_PLATEFORME = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#7a5cc4", "#e87ba4"]
COULEURS_TYPE = {"direct": "#2a78d6", "partiel": "#eda100", "spécifique": "#eb6834"}
COULEURS_CONCEPT = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4",
                    "#008300", "#7a5cc4", "#8c6d46", "#5b8fa8", "#9a9a9a"]

REQUETE_THESE = PREFIXES + """
SELECT ?plateforme ?concept (COUNT(?e) AS ?nb)
WHERE {
  ?e :hasPlatform/:platformName ?plateforme ;
     a ?concept .
  ?concept rdfs:subClassOf :LearningEvent .
}
GROUP BY ?plateforme ?concept
ORDER BY ?plateforme DESC(?nb)
"""


def local(x) -> str:
    """Nom local d'un IRI (après # ou le dernier /)."""
    s = str(x)
    for sep in ("#", "/"):
        if sep in s:
            s = s.rsplit(sep, 1)[-1]
    return s


def fr(x: float, d: int = 1) -> str:
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",")


def entier(x) -> str:
    return f"{int(x):,}".replace(",", " ")


# ---------------------------------------------------------------------------
# Accès aux données : Fuseki (HTTP) ou fichiers Turtle (rdflib)
# ---------------------------------------------------------------------------
def _json_vers_df(res: dict) -> pd.DataFrame:
    cols = res.get("head", {}).get("vars", [])
    lignes = []
    for b in res.get("results", {}).get("bindings", []):
        ligne = {}
        for c in cols:
            v = b.get(c)
            if v is None:
                ligne[c] = None
                continue
            val = v.get("value")
            dt = v.get("datatype", "")
            if v.get("type") in ("literal", "typed-literal") and dt.startswith(
                    "http://www.w3.org/2001/XMLSchema#"):
                t = dt.rsplit("#", 1)[-1]
                try:
                    if t in ("integer", "int", "long", "short", "nonNegativeInteger"):
                        val = int(val)
                    elif t in ("decimal", "double", "float"):
                        val = float(val)
                    elif t == "boolean":
                        val = val == "true"
                except ValueError:
                    pass
            ligne[c] = val
        lignes.append(ligne)
    return pd.DataFrame(lignes, columns=cols)


@st.cache_data(show_spinner=False, ttl=300)
def requete_fuseki(url: str, q: str) -> pd.DataFrame:
    r = requests.post(url, data={"query": q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=60)
    r.raise_for_status()
    return _json_vers_df(r.json())


@st.cache_resource(show_spinner="Chargement des fichiers Turtle…")
def charger_graphe(cle: str, contenus: tuple[tuple[str, bytes], ...]):
    import rdflib
    g = rdflib.Graph()
    for nom, data in contenus:
        fmt = "xml" if nom.lower().endswith((".owl", ".rdf", ".xml")) else "turtle"
        try:
            g.parse(data=data, format=fmt)
        except Exception:
            g.parse(data=data, format="xml" if fmt == "turtle" else "turtle")
    return g


@st.cache_data(show_spinner=False)
def requete_locale(cle: str, q: str) -> pd.DataFrame:
    g = st.session_state["_graphe"]
    res = g.query(q)
    cols = [str(v) for v in res.vars]
    lignes = []
    for row in res:
        ligne = {}
        for c, v in zip(cols, row):
            if v is None:
                ligne[c] = None
            elif hasattr(v, "toPython") and v.__class__.__name__ == "Literal":
                ligne[c] = v.toPython()
            else:
                ligne[c] = str(v)
        lignes.append(ligne)
    return pd.DataFrame(lignes, columns=cols)


def sparql(q: str, avec_prefixes: bool = True) -> pd.DataFrame:
    """Exécute une requête SELECT sur la source choisie."""
    q = (PREFIXES + q) if avec_prefixes else q
    src = st.session_state["source"]
    if src["mode"] == "fuseki":
        return requete_fuseki(src["url"], q)
    return requete_locale(src["cle"], q)


# ---------------------------------------------------------------------------
# Règles d'alignement : lues dans le graphe (individus AlignmentRule),
# à défaut dans le fichier CSV utilisé par la chaîne de traitement
# ---------------------------------------------------------------------------
def regles_csv() -> pd.DataFrame:
    df = pd.read_csv(DONNEES / "alignment_rules.csv", sep=";", dtype=str).fillna("")
    df["valeur_source"] = df.apply(
        lambda r: r["valeur"] + (f" / {r['name']}" if r["name"] else ""), axis=1)
    df["type"] = df["type_alignement"].map(TYPES_ALIGNEMENT)
    df["source"] = df["source"].replace({"JoWilder": "Jo Wilder"})
    return df.rename(columns={"concept_commun": "concept"})[
        ["source", "valeur_source", "concept", "type", "justification"]]


def regles_graphe() -> pd.DataFrame | None:
    """Reconstruit la table des règles à partir des individus AlignmentRule,
    sans présupposer le nom des propriétés : chaque colonne est reconnue
    d'après ses valeurs."""
    try:
        brut = sparql("SELECT ?r ?p ?o WHERE { ?r a :AlignmentRule ; ?p ?o . "
                      "FILTER(?p != rdf:type) }")
    except Exception:
        return None
    if brut.empty:
        return None
    brut["p"] = brut["p"].map(local)
    brut["o"] = brut["o"].map(lambda v: local(v) if str(v).startswith("http") else str(v))
    tab = brut.pivot_table(index="r", columns="p", values="o", aggfunc="first")
    colonnes = {}
    for c in tab.columns:
        vals = set(tab[c].dropna().astype(str))
        if vals and vals <= set(CONCEPTS):
            colonnes.setdefault("concept", c)
        elif vals and {v.lower() for v in vals} <= set(TYPES_ALIGNEMENT):
            colonnes.setdefault("type", c)
        elif vals and {v.replace(" ", "").lower() for v in vals} <= {"oulad", "jowilder", "mobilesimulee",
                                                                    "moodle-reel", "chamilo-reel"}:
            colonnes.setdefault("source", c)
    for c in tab.columns:
        if c in colonnes.values():
            continue
        vals = set(tab[c].dropna().astype(str))
        if vals and len(vals) <= 3 and all("_" in v or v == "verb" for v in vals):
            colonnes.setdefault("champ", c)
    restantes = [c for c in tab.columns if c not in colonnes.values()]
    if restantes:
        longueur = {c: tab[c].dropna().astype(str).str.len().mean() for c in restantes}
        colonnes["justification"] = max(longueur, key=longueur.get)
        autres = sorted((c for c in restantes if c != colonnes["justification"]),
                        key=lambda c: -tab[c].nunique())
        if autres:
            tab["valeur_source"] = tab[autres].fillna("").astype(str).agg(
                lambda r: " / ".join(v for v in r if v and v != "nan"), axis=1)
    if not {"concept", "type"} <= set(colonnes):
        return None
    df = pd.DataFrame({k: tab[v] for k, v in colonnes.items() if k != "champ"})
    if "valeur_source" in tab:
        df["valeur_source"] = tab["valeur_source"]
    df["type"] = df["type"].str.lower().map(TYPES_ALIGNEMENT)
    if "source" in df:
        df["source"] = df["source"].replace({"JoWilder": "Jo Wilder"})
    for c in ["source", "valeur_source", "concept", "type", "justification"]:
        if c not in df:
            df[c] = ""
    return df[["source", "valeur_source", "concept", "type", "justification"]].reset_index(drop=True)


def meme_plateforme(source: str, plateforme: str) -> bool:
    """Rapproche la source d'une règle (« Jo Wilder », « OULAD ») du nom de
    plateforme du graphe (« JoWilder-Game », « Moodle-OULAD »)."""
    def n(x: str) -> str:
        return x.replace(" ", "").replace("_", "").lower()
    s, p = n(source), n(plateforme)
    return s == p or s in p.split("-")


# ---------------------------------------------------------------------------
# Interface
# ---------------------------------------------------------------------------
st.set_page_config(page_title="Profils apprenants unifiés", page_icon="🔗",
                   layout="wide")
st.title("Profils apprenants unifiés")
st.caption("Graphe unifié des traces de plusieurs plateformes (OULAD, Jo Wilder, "
           "application mobile simulée) — ontologie "
           f"`{NS}`")

with st.sidebar:
    st.header("Source des données")
    mode = st.radio("Interroger", ["Serveur Fuseki", "Fichiers Turtle"],
                    help="Fuseki : le point d'accès SPARQL du triplestore. "
                         "Fichiers : l'ontologie enrichie et le graphe unifié, "
                         "chargés en mémoire.")
    if mode == "Serveur Fuseki":
        url = st.text_input("Point d'accès SPARQL", FUSEKI_DEFAUT)
        st.session_state["source"] = {"mode": "fuseki", "url": url}
    else:
        fichiers = st.file_uploader(
            "Ontologie enrichie et graphe unifié (.ttl, .owl)",
            type=["ttl", "owl", "rdf", "xml"], accept_multiple_files=True)
        chemins = st.text_input(
            "… ou chemins des fichiers sur cet ordinateur",
            placeholder="ontologie_v2.ttl ; unified_profiles.ttl",
            help="Plusieurs chemins séparés par un point-virgule.")
        contenus_liste = [(f.name, f.getvalue()) for f in (fichiers or [])]
        for ch in [c.strip() for c in chemins.split(";") if c.strip()]:
            chemin = Path(ch).expanduser()
            if chemin.is_file():
                contenus_liste.append((chemin.name, chemin.read_bytes()))
            else:
                st.error(f"Fichier introuvable : {chemin}")
        if not contenus_liste:
            st.info("Déposez au moins le graphe unifié (par exemple "
                    "`unified_profiles.ttl`) et, de préférence, l'ontologie "
                    "enrichie qui contient les règles d'alignement.")
            st.stop()
        contenus = tuple(sorted(contenus_liste))
        cle = hashlib.sha1(b"".join(n.encode() + d for n, d in contenus)).hexdigest()
        st.session_state["_graphe"] = charger_graphe(cle, contenus)
        st.session_state["source"] = {"mode": "local", "cle": cle}
        st.caption(f"{entier(len(st.session_state['_graphe']))} triplets chargés")

# Vérification de la connexion et indicateurs généraux
try:
    indic = sparql("""
SELECT ?plateforme (COUNT(DISTINCT ?e) AS ?evenements)
       (COUNT(DISTINCT ?l) AS ?apprenants) (COUNT(DISTINCT ?a) AS ?activites)
WHERE {
  ?e :hasPlatform/:platformName ?plateforme .
  OPTIONAL { ?e :hasLearner ?l }
  OPTIONAL { ?e :hasActivity ?a }
}
GROUP BY ?plateforme ORDER BY ?plateforme""")
except requests.RequestException as exc:
    st.error(f"Impossible de joindre le serveur Fuseki : {exc}\n\n"
             "Vérifiez que le conteneur est démarré et que le nom du jeu de "
             "données dans l'adresse est correct, ou choisissez « Fichiers "
             "Turtle » dans le panneau de gauche.")
    st.stop()
except Exception as exc:  # erreur de requête ou de fichier
    st.error(f"La requête a échoué : {exc}")
    st.stop()

if indic.empty:
    st.warning("Aucun événement trouvé : le graphe ne contient pas de triplets "
               "`:hasPlatform/:platformName`. Vérifiez que le graphe unifié "
               "est bien chargé.")
    st.stop()

plateformes = indic["plateforme"].astype(str).tolist()
couleur_plat = alt.Scale(domain=plateformes,
                         range=COULEURS_PLATEFORME[:len(plateformes)])

regles = regles_graphe()
origine_regles = "le graphe (individus AlignmentRule)"
if regles is None:
    regles = regles_csv()
    origine_regles = "le fichier alignment_rules.csv"

onglets = st.tabs(["Vue d'ensemble", "Traçabilité", "Profil apprenant",
                   "Personnalisation", "Règles d'alignement",
                   "Résultats prédictifs", "Requête SPARQL"])

# ---------------------------------------------------------------------------
# 1. Vue d'ensemble (scénario S1)
# ---------------------------------------------------------------------------
with onglets[0]:
    st.subheader("Activité des apprenants par concept commun")
    st.caption("Scénario S1 : une seule requête, formulée sur les concepts "
               "communs, interroge toutes les plateformes.")
    cols = st.columns(len(plateformes) + 1)
    for c, (_, r) in zip(cols, indic.iterrows()):
        c.metric(f'{r["plateforme"]} (événements)', entier(r["evenements"]))
        c.caption(f"{entier(r['apprenants'])} apprenants · "
                  f"{entier(r['activites'])} activités")
    cols[-1].metric("Ensemble (événements)", entier(indic["evenements"].sum()))
    cols[-1].caption(f"{len(plateformes)} plateformes")

    rep = sparql(f"""
SELECT ?plateforme ?concept (COUNT(?e) AS ?nb)
WHERE {{
  {VALUES_CONCEPTS}
  ?e a ?concept ; :hasPlatform/:platformName ?plateforme .
}}
GROUP BY ?plateforme ?concept""")
    if rep.empty:
        st.warning("Aucun événement typé par un concept commun.")
    else:
        rep["concept"] = rep["concept"].map(local)
        rep["nb"] = rep["nb"].astype(int)
        rep["part"] = rep["nb"] / rep.groupby("plateforme")["nb"].transform("sum")
        presents = rep.groupby("concept")["plateforme"].nunique()
        partages = set(presents[presents == len(plateformes)].index)
        rep["statut"] = rep["concept"].map(
            lambda c: "partagé" if c in partages else "propre à une plateforme")
        part_partage = rep[rep["statut"] == "partagé"].groupby("plateforme")["nb"].sum() \
            / rep.groupby("plateforme")["nb"].sum()

        st.markdown(
            f"**{len(partages)} concepts sur {rep['concept'].nunique()} observés** "
            "sont présents dans toutes les plateformes ; ils regroupent "
            + ", ".join(f"{fr(100 * v)} % des événements de {k}"
                        for k, v in part_partage.items()) + ".")

        ordre = rep.groupby("concept")["nb"].sum().sort_values(ascending=False).index.tolist()
        barres = alt.Chart(rep).mark_bar(cornerRadiusEnd=3).encode(
            y=alt.Y("concept:N", sort=ordre, title=None, axis=alt.Axis(labelLimit=320)),
            yOffset="plateforme:N",
            x=alt.X("part:Q", title="Part des événements de la plateforme",
                    axis=alt.Axis(format="%")),
            color=alt.Color("plateforme:N", scale=couleur_plat, title="Plateforme",
                            legend=alt.Legend(orient="top")),
            tooltip=[alt.Tooltip("plateforme:N", title="Plateforme"),
                     alt.Tooltip("concept:N", title="Concept"),
                     alt.Tooltip("nb:Q", title="Événements", format=","),
                     alt.Tooltip("part:Q", title="Part", format=".1%")],
        ).properties(height=34 * rep["concept"].nunique() + 40)
        st.altair_chart(barres, width="stretch")

        st.markdown("**Répartition par plateforme**")
        dom = sorted(rep["concept"].unique(), key=CONCEPTS.index)
        sc = alt.Scale(domain=dom, range=[COULEURS_CONCEPT[CONCEPTS.index(c)] for c in dom])
        camemberts = alt.Chart(rep).mark_arc(
            innerRadius=55, outerRadius=115, stroke="white", strokeWidth=2).encode(
            theta=alt.Theta("nb:Q", stack=True),
            color=alt.Color("concept:N", scale=sc, title="Concept",
                            legend=alt.Legend(orient="bottom", columns=3, labelLimit=260)),
            tooltip=[alt.Tooltip("plateforme:N", title="Plateforme"),
                     alt.Tooltip("concept:N", title="Concept"),
                     alt.Tooltip("nb:Q", title="Événements", format=","),
                     alt.Tooltip("part:Q", title="Part", format=".1%")],
        ).properties(width=250, height=250).facet(
            facet=alt.Facet("plateforme:N", title=None,
                            header=alt.Header(labelFontSize=14, labelFontWeight="bold")),
            columns=len(plateformes))
        st.altair_chart(camemberts)

        st.caption("Les effectifs bruts ne se comparent pas d'une plateforme à "
                   "l'autre : un événement OULAD agrège les clics d'une journée "
                   "sur une ressource, un événement Jo Wilder est une action "
                   "unitaire. Seules les répartitions internes ont un sens.")
        with st.expander("Tableau des effectifs"):
            tableau = rep.pivot_table(index="concept", columns="plateforme",
                                      values="nb", fill_value=0).astype(int)
            st.dataframe(tableau.loc[[c for c in ordre if c in tableau.index]],
                         width="stretch")

# ---------------------------------------------------------------------------
# 2. Traçabilité (scénario S3)
# ---------------------------------------------------------------------------
with onglets[1]:
    st.subheader("Pourquoi un événement a-t-il été classé dans ce concept ?")
    st.caption("Scénario S3 : le vocabulaire d'origine est conservé dans le "
               "graphe et chaque règle d'alignement porte sa justification.")
    c1, c2 = st.columns(2)
    plat = c1.selectbox("Plateforme", plateformes, key="tr_plat")
    concepts_plat = sparql(f"""
SELECT DISTINCT ?concept WHERE {{
  {VALUES_CONCEPTS}
  ?e a ?concept ; :hasPlatform/:platformName "{plat}" .
}}""")
    liste_concepts = sorted((local(c) for c in concepts_plat["concept"]),
                            key=CONCEPTS.index)
    if not liste_concepts:
        st.info("Aucun événement pour cette plateforme.")
    else:
        concept = c2.selectbox("Concept commun", liste_concepts, key="tr_concept")
        origines = sparql(f"""
SELECT ?verbe ?precision (COUNT(?e) AS ?nb) WHERE {{
  ?e a :{concept} ; :hasPlatform/:platformName "{plat}" .
  OPTIONAL {{ ?e :sourceVerb ?verbe }}
  OPTIONAL {{ ?e :sourceName ?precision }}
}}
GROUP BY ?verbe ?precision ORDER BY DESC(?nb)""")
        st.markdown("**Vocabulaire d'origine regroupé sous ce concept**")
        if not origines.empty:
            origines["verbe"] = origines["verbe"].map(
                lambda v: local(v) if v else "—")
            origines["precision"] = origines["precision"].fillna("—")
            st.dataframe(origines.rename(columns={
                "verbe": "Verbe d'origine", "precision": "Précision (name)",
                "nb": "Événements"}), hide_index=True, width="stretch")

        st.markdown("**Règles d'alignement correspondantes**")
        candidates = regles[(regles["concept"] == concept)
                            & regles["source"].map(lambda s: meme_plateforme(str(s), plat))]
        st.dataframe(candidates.rename(columns={
            "source": "Source", "valeur_source": "Valeur source",
            "concept": "Concept", "type": "Type", "justification": "Justification"}),
            hide_index=True, width="stretch")
        st.caption(f"Règles lues dans {origine_regles}.")

        st.markdown("**Inspecter un événement**")
        exemples = sparql(f"""
SELECT ?e WHERE {{ ?e a :{concept} ; :hasPlatform/:platformName "{plat}" . }}
LIMIT 50""")
        if not exemples.empty:
            choix = st.selectbox("Événement (50 premiers)", exemples["e"].tolist(),
                                 format_func=local, key="tr_evt")
            triplets = sparql(f"SELECT ?propriete ?valeur WHERE {{ <{choix}> ?propriete ?valeur }}")
            triplets["propriete"] = triplets["propriete"].map(local)
            triplets["valeur"] = triplets["valeur"].map(
                lambda v: local(v) if str(v).startswith(NS) else str(v))
            st.dataframe(triplets.rename(columns={"propriete": "Propriété",
                                                  "valeur": "Valeur"}),
                         hide_index=True, width="stretch")
            litteraux = {local(v).lower() for v in triplets["valeur"].astype(str)}
            def score(v: str) -> int:
                return sum(p.strip().lower() in litteraux
                           for p in str(v).split("/") if p.strip())
            scores = candidates["valeur_source"].map(score)
            meilleures = candidates[(scores == scores.max()) & (scores > 0)] \
                if len(candidates) else candidates
            if len(candidates) == 1 or len(meilleures) == 1:
                r = (meilleures if len(meilleures) == 1 else candidates).iloc[0]
                st.success(f"Règle appliquée : **{r['valeur_source']} → {r['concept']}** "
                           f"({r['type']}). {r['justification']}")
            elif len(candidates) > 1:
                st.info("Le vocabulaire conservé dans cet événement ne suffit pas "
                        "à désigner une seule règle parmi les candidates ci-dessus. "
                        "Pour une interaction OULAD, la règle dépend du type "
                        "d'activité de la ressource, retrouvé dans le catalogue de "
                        "la plateforme lors de la construction du graphe "
                        "(section 5.3 du mémoire).")

# ---------------------------------------------------------------------------
# 3. Profil d'un apprenant
# ---------------------------------------------------------------------------
with onglets[2]:
    st.subheader("Profil d'un apprenant")
    st.caption("Le profil est calculé à la demande à partir des événements de "
               "l'apprenant, exprimés dans les concepts communs.")
    plat = st.selectbox("Plateforme", plateformes, key="pr_plat")
    apprenants = sparql(f"""
SELECT ?l (COUNT(?e) AS ?nb) WHERE {{
  ?e :hasLearner ?l ; :hasPlatform/:platformName "{plat}" .
}}
GROUP BY ?l ORDER BY DESC(?nb) LIMIT 300""")
    if apprenants.empty:
        st.info("Aucun apprenant relié aux événements de cette plateforme.")
    else:
        apprenants["nb"] = apprenants["nb"].astype(int)
        lab = dict(zip(apprenants["l"], apprenants["nb"]))
        l = st.selectbox("Apprenant (300 plus actifs)", apprenants["l"].tolist(),
                         format_func=lambda x: f"{local(x)} ({entier(lab[x])} événements)",
                         key="pr_l")
        types_l = sparql(f"SELECT ?t WHERE {{ <{l}> a ?t }}")
        nature = ", ".join(local(t) for t in types_l["t"]) if not types_l.empty else "—"
        prof = sparql(f"""
SELECT ?concept (COUNT(?e) AS ?nb) WHERE {{
  {VALUES_CONCEPTS}
  ?e :hasLearner <{l}> ; a ?concept .
}}
GROUP BY ?concept""")
        c1, c2, c3 = st.columns(3)
        c1.metric("Événements", entier(lab[l]))
        c2.metric("Concepts couverts", f"{len(prof)} / {len(CONCEPTS)}")
        c3.metric("Type d'apprenant", nature)
        if not prof.empty:
            prof["concept"] = prof["concept"].map(local)
            prof["nb"] = prof["nb"].astype(int)
            ch = alt.Chart(prof).mark_bar(cornerRadiusEnd=3, color="#2a78d6").encode(
                y=alt.Y("concept:N", sort="-x", title=None, axis=alt.Axis(labelLimit=320)),
                x=alt.X("nb:Q", title="Événements"),
                tooltip=[alt.Tooltip("concept:N", title="Concept"),
                         alt.Tooltip("nb:Q", title="Événements")],
            ).properties(height=34 * len(prof) + 30)
            st.altair_chart(ch, width="stretch")

        num = sparql(f"""
SELECT ?propriete (COUNT(?v) AS ?n) (SUM(?v) AS ?somme) (AVG(?v) AS ?moyenne)
       (MIN(?v) AS ?min) (MAX(?v) AS ?max)
WHERE {{ ?e :hasLearner <{l}> ; ?propriete ?v . FILTER(isNumeric(?v)) }}
GROUP BY ?propriete""")
        if not num.empty:
            num["propriete"] = num["propriete"].map(local)
            st.markdown("**Valeurs observées** (propriétés numériques des événements)")
            st.dataframe(num.rename(columns={"propriete": "Propriété", "n": "Nombre",
                                             "somme": "Somme", "moyenne": "Moyenne",
                                             "min": "Min", "max": "Max"}),
                         hide_index=True, width="stretch")
            axe = st.selectbox("Répartir les événements selon",
                               num["propriete"].tolist(), key="pr_axe")
            serie = sparql(f"""
SELECT ?v ?concept WHERE {{
  {VALUES_CONCEPTS}
  ?e :hasLearner <{l}> ; a ?concept ; :{axe} ?v .
}}""")
            if not serie.empty:
                serie["concept"] = serie["concept"].map(local)
                serie["v"] = pd.to_numeric(serie["v"], errors="coerce")
                dom = sorted(serie["concept"].unique(), key=CONCEPTS.index)
                sc = alt.Scale(domain=dom,
                               range=[COULEURS_CONCEPT[CONCEPTS.index(c)] for c in dom])
                hist = alt.Chart(serie).mark_bar().encode(
                    x=alt.X("v:Q", bin=alt.Bin(maxbins=30), title=axe),
                    y=alt.Y("count():Q", title="Événements"),
                    color=alt.Color("concept:N", scale=sc, title="Concept",
                                    legend=alt.Legend(labelLimit=260)),
                    tooltip=[alt.Tooltip("concept:N", title="Concept"),
                             alt.Tooltip("count():Q", title="Événements")],
                ).properties(height=260)
                st.altair_chart(hist, width="stretch")

# ---------------------------------------------------------------------------
# 4. Personnalisation à partir du profil unifié (scénario S4)
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner="Calcul des profils…", ttl=300)
def tables_personnalisation(cle_source: str):
    comptes = sparql(f"""
SELECT ?apprenant ?plateforme ?concept (COUNT(?e) AS ?nb) WHERE {{
  {VALUES_CONCEPTS}
  ?e :hasLearner ?apprenant ; a ?concept ; :hasPlatform/:platformName ?plateforme .
}} GROUP BY ?apprenant ?plateforme ?concept""")
    resultats = sparql("SELECT ?apprenant ?resultat WHERE { ?apprenant :finalResult ?resultat }")
    sc = sparql("""
SELECT ?apprenant ?plateforme ?s ?ss ?ok WHERE {
  ?e a :AssessmentEvent ; :hasLearner ?apprenant ; :hasPlatform/:platformName ?plateforme .
  OPTIONAL { ?e :score ?s } OPTIONAL { ?e :scoreScaled ?ss } OPTIONAL { ?e :success ?ok }
}""")
    activites = sparql(f"""
SELECT ?apprenant ?plateforme ?concept ?activite (COUNT(?e) AS ?nb) WHERE {{
  {VALUES_CONCEPTS}
  ?e :hasLearner ?apprenant ; a ?concept ; :hasActivity ?activite ;
     :hasPlatform/:platformName ?plateforme .
}} GROUP BY ?apprenant ?plateforme ?concept ?activite""")
    for df in (comptes, activites):
        if not df.empty:
            df["concept"] = df["concept"].map(local)
            df["nb"] = df["nb"].astype(int)
    def norm(r):
        if pd.notna(r.get("s")):
            return float(r["s"]) / 100
        if pd.notna(r.get("ss")):
            return float(r["ss"])
        if pd.notna(r.get("ok")):
            return 1.0 if str(r["ok"]).lower() in ("true", "1") else 0.0
        return None
    scores = pd.DataFrame(columns=["apprenant", "plateforme", "score"])
    if not sc.empty:
        sc["score"] = sc.apply(norm, axis=1)
        scores = sc.dropna(subset=["score"])[["apprenant", "plateforme", "score"]]
    resultats = resultats.drop_duplicates("apprenant")
    return comptes, resultats, scores, activites


def cle_source() -> str:
    s = st.session_state["source"]
    return s.get("url") or s.get("cle", "")


with onglets[3]:
    st.subheader("Personnalisation à partir du profil unifié")
    st.caption("Scénario S4. Le profil global d'un apprenant, réunissant ses traces de "
               "toutes les plateformes, est comparé à celui des apprenants ayant réussi. "
               "Les écarts donnent des recommandations exprimées dans les concepts communs, "
               "puis traduites en contenus concrets sur chaque plateforme grâce aux règles "
               "d'alignement.")
    comptes, resultats_pz, scores_pz, activites_pz = tables_personnalisation(cle_source())
    if comptes.empty:
        st.info("Aucun événement relié à un apprenant.")
    elif resultats_pz.empty:
        st.info("Le graphe ne contient aucun résultat final (finalResult) : le groupe de "
                "référence ne peut pas être formé.")
    else:
        base_pz = Path(os.environ.get("MEMOIRE_BASE") or os.environ.get("MEMOIRE_DIR") or DONNEES)
        regles_pz = pz.regles_depuis_csv(DONNEES / "alignment_rules.csv",
                                         ICI.parent / "alignment_rules_mobile.csv",
                                         base_pz / "experience_reelle" / "alignment_rules_reel.csv")
        resume = (comptes.groupby("apprenant")
                  .agg(plateformes=("plateforme", "nunique"), evenements=("nb", "sum"))
                  .sort_values(["plateformes", "evenements"], ascending=False))
        resume = resume[resume.index.isin(set(resultats_pz["apprenant"]))
                        | (resume["plateformes"] >= 2)].head(400)
        a = st.selectbox(
            "Apprenant (d'abord les apprenants présents sur plusieurs plateformes)",
            resume.index.tolist(), key="pz_l",
            format_func=lambda x: f"{local(x)} — {resume.loc[x, 'plateformes']} plateforme(s), "
                                  f"{entier(resume.loc[x, 'evenements'])} événements")

        # 1. Profils séparés et profil global
        st.markdown("#### 1. Profils séparés et profil global")
        c_a = comptes[comptes["apprenant"] == a]
        vues = [(p, c_a[c_a["plateforme"] == p]) for p in sorted(c_a["plateforme"].unique())]
        vues.append(("Profil unifié", c_a))
        lignes_v = []
        for nom, d in vues:
            tot = d["nb"].sum()
            for c, n in d.groupby("concept")["nb"].sum().items():
                lignes_v.append({"profil": nom, "concept": c, "nb": int(n),
                                 "part": n / tot if tot else 0})
        dv = pd.DataFrame(lignes_v)
        if not dv.empty:
            dom = [c for c in CONCEPTS if c in set(dv["concept"])]
            sc_c = alt.Scale(domain=dom, range=[COULEURS_CONCEPT[CONCEPTS.index(c)] for c in dom])
            ordre = [n for n, _ in vues]
            ch = alt.Chart(dv).mark_bar().encode(
                y=alt.Y("profil:N", sort=ordre, title=None, axis=alt.Axis(labelLimit=200)),
                x=alt.X("part:Q", stack="normalize", title="Part des événements",
                        axis=alt.Axis(format="%")),
                color=alt.Color("concept:N", scale=sc_c, title="Concept",
                                legend=alt.Legend(labelLimit=260)),
                tooltip=[alt.Tooltip("profil:N", title="Profil"),
                         alt.Tooltip("concept:N", title="Concept"),
                         alt.Tooltip("nb:Q", title="Événements"),
                         alt.Tooltip("part:Q", title="Part", format=".1%")],
            ).properties(height=max(46 * len(ordre) + 40, 260))
            st.altair_chart(ch, width="stretch")
            st.caption(f"Sans unification, {len(vues) - 1} profil(s) séparé(s), chacun partiel ; "
                       "avec l'unification, un seul profil, exprimé dans les mêmes concepts.")

        # 2. Diagnostic sur le profil unifié
        st.markdown("#### 2. Diagnostic")
        diag = pz.personnaliser(a, comptes, resultats_pz, scores_pz)
        if not diag["disponible"]:
            st.info("Diagnostic impossible : groupe de référence trop petit ou apprenant "
                    "sans événement.")
        else:
            ref = diag["reference"]
            m1, m2, m3 = st.columns(3)
            m1.metric("Événements (profil unifié)", entier(diag["total"]))
            m2.metric("Score moyen aux évaluations",
                      "—" if diag["score"] is None else f"{fr(100 * diag['score'], 0)} %",
                      None if diag["score"] is None or ref["score_mediane"] is None else
                      f"{fr(100 * (diag['score'] - ref['score_mediane']), 0)} pts / médiane",
                      delta_color="normal")
            m3.metric("Groupe de référence (réussite)", f"{ref['n']} apprenants")
            prof_a = pz.profils(comptes).loc[a]
            tab_d = pd.DataFrame([{
                "Concept": c, "Pratique": lib,
                "Part de l'apprenant": f"{fr(100 * prof_a[c], 1)} %",
                "Médiane (réussite)": f"{fr(100 * ref['mediane'][c], 1)} %",
                "1er quartile (réussite)": f"{fr(100 * ref['q1'][c], 1)} %",
                "Diagnostic": "écart" if any(e["concept"] == c for e in diag["ecarts"]) else "conforme",
            } for c, lib in pz.CONCEPTS_APPRENTISSAGE.items()])
            st.dataframe(tab_d, hide_index=True, width="stretch")
            if diag["alerte_score"]:
                st.warning("Score moyen sous le premier quartile du groupe de référence : "
                           "un accompagnement sur les évaluations est à envisager.")

            # 3. Recommandations et contenus
            st.markdown("#### 3. Recommandations et contenus proposés")
            if not diag["ecarts"]:
                st.success("Aucun écart : la répartition des activités de cet apprenant est "
                           "comparable à celle des apprenants ayant réussi.")
            mods = pz.modules_des_activites(activites_pz) if not activites_pz.empty else {}
            for e in diag["ecarts"]:
                st.markdown(f"**{e['libelle'].capitalize()}** — part {fr(100 * e['part'], 1)} % "
                            f"contre {fr(100 * e['mediane'], 1)} % chez les apprenants ayant réussi "
                            f"(concept `{e['concept']}`)")
                cts = pz.contenus(a, e["concept"], activites_pz, resultats_pz, regles_pz,
                                  modules=mods)
                if cts:
                    st.dataframe(pd.DataFrame([{
                        "Plateforme": c["plateforme"], "Contenu": local(c["activite"]),
                        "Utilisé par (apprenants ayant réussi)": c["utilisee_par_reussite"],
                        "Pourquoi ce concept (règles d'alignement)": c["regles"],
                    } for c in cts]), hide_index=True, width="stretch")
                else:
                    st.caption("Aucun contenu non encore ouvert dans les modules de l'apprenant.")

            # 4. Ce que change l'unification
            st.markdown("#### 4. Profil séparé ou profil unifié : ce qui change")
            plats_a = sorted(c_a["plateforme"].unique())
            if len(plats_a) < 2:
                st.caption("Apprenant présent sur une seule plateforme : les deux profils "
                           "sont identiques.")
            else:
                seule = st.selectbox("Profil séparé de la plateforme", plats_a, key="pz_seule",
                                     index=plats_a.index("Moodle-OULAD") if "Moodle-OULAD" in plats_a else 0)
                cmp_ = pz.comparer(a, comptes, resultats_pz, scores_pz, seule)
                ref_globale = False
                if not cmp_["mono"]["disponible"] and diag["disponible"]:
                    # Plateforme sans groupe de référence propre (expérience réelle, une seule
                    # participante) : même référence que le profil unifié, comme le script 23.
                    mono = pz.diagnostic(a, pz.profils(comptes, seule), diag["reference"],
                                         pz.score_moyen(scores_pz, seule))
                    r_m, r_u = {e["concept"] for e in mono["ecarts"]}, {e["concept"] for e in diag["ecarts"]}
                    cmp_ = {"mono": mono, "unifie": diag, "evitees": sorted(r_m - r_u),
                            "nouvelles": sorted(r_u - r_m)}
                    ref_globale = True
                if not cmp_["mono"]["disponible"]:
                    st.caption("Pas de groupe de référence sur cette plateforme seule.")
                else:
                    if ref_globale:
                        st.caption("Aucun groupe de référence sur cette plateforme seule : les deux "
                                   "profils sont comparés au même groupe, celui du profil unifié.")
                    k1, k2 = st.columns(2)
                    k1.markdown(f"**Profil {seule} seul** ({entier(cmp_['mono']['total'])} événements)")
                    k1.markdown("\n".join(f"- {e['libelle']}" for e in cmp_["mono"]["ecarts"])
                                or "- aucune recommandation")
                    k2.markdown(f"**Profil unifié** ({entier(cmp_['unifie']['total'])} événements)")
                    k2.markdown("\n".join(f"- {e['libelle']}" for e in cmp_["unifie"]["ecarts"])
                                or "- aucune recommandation")
                    lib = pz.CONCEPTS_APPRENTISSAGE
                    if cmp_["evitees"]:
                        st.info("Recommandations évitées grâce à l'unification (déjà pratiquées "
                                "sur une autre plateforme) : "
                                + ", ".join(lib[c] for c in cmp_["evitees"]))
                    if cmp_["nouvelles"]:
                        st.info("Écarts visibles seulement sur le profil unifié : "
                                + ", ".join(lib[c] for c in cmp_["nouvelles"]))
                    if not (cmp_["evitees"] or cmp_["nouvelles"]):
                        st.caption("Pour cet apprenant, les deux profils donnent les mêmes "
                                   "recommandations.")
        st.caption("Recommandations descriptives, sans attribut démographique (exigence E5) : "
                   "elles signalent un écart avec les apprenants ayant réussi et ne constituent "
                   "pas une décision. Les traces mobiles sont simulées ; l'effet de ces "
                   "recommandations sur l'apprentissage n'a pas été mesuré.")

# ---------------------------------------------------------------------------
# 5. Règles d'alignement
# ---------------------------------------------------------------------------
with onglets[4]:
    st.subheader("Règles d'alignement")
    st.caption(f"{len(regles)} règles, lues dans {origine_regles}.")
    c1, c2 = st.columns(2)
    srcs = sorted(regles["source"].dropna().astype(str).unique())
    f_src = c1.multiselect("Source", srcs, default=srcs)
    typs = [t for t in ["direct", "partiel", "spécifique"] if t in set(regles["type"])]
    f_typ = c2.multiselect("Type d'alignement", typs, default=typs)
    vue = regles[regles["source"].isin(f_src) & regles["type"].isin(f_typ)]
    comptes = vue.groupby(["source", "type"]).size().reset_index(name="regles")
    if not comptes.empty:
        ch = alt.Chart(comptes).mark_bar().encode(
            y=alt.Y("source:N", title=None),
            x=alt.X("regles:Q", title="Règles", stack="zero"),
            color=alt.Color("type:N", title="Type",
                            scale=alt.Scale(domain=list(COULEURS_TYPE),
                                            range=list(COULEURS_TYPE.values()))),
            order=alt.Order("type:N"),
            tooltip=[alt.Tooltip("source:N", title="Source"),
                     alt.Tooltip("type:N", title="Type"),
                     alt.Tooltip("regles:Q", title="Règles")],
        ).properties(height=110)
        st.altair_chart(ch, width="stretch")
    st.dataframe(vue.rename(columns={
        "source": "Source", "valeur_source": "Valeur source", "concept": "Concept",
        "type": "Type", "justification": "Justification"}),
        hide_index=True, width="stretch", height=420)

# ---------------------------------------------------------------------------
# 6. Résultats prédictifs (scénario S2)
# ---------------------------------------------------------------------------
with onglets[5]:
    st.subheader("Prédiction précoce de l'échec ou de l'abandon")
    st.caption("Scénario S2. Résultats de la validation V4 sur l'ensemble "
               "d'OULAD (scripts 12 et 13), lus dans le dossier donnees/ : ils "
               "ne sont pas recalculés par l'application.")
    auc = pd.read_csv(DONNEES / "resultats_auc.csv", sep=";")
    gains = pd.read_csv(DONNEES / "gains_auc.csv", sep=";")
    modele = st.radio("Modèle", sorted(auc["modele"].unique()), horizontal=True)
    profils = st.multiselect("Profils", ["P1", "P1b", "P2", "P3a", "P3b", "P3"],
                             default=["P1", "P1b", "P2", "P3"])
    d = auc[(auc["modele"] == modele) & auc["profil"].isin(profils)]
    pal = {"P1": "#9a9a9a", "P1b": "#eda100", "P2": "#1baf7a", "P3a": "#e87ba4",
           "P3b": "#8c6d46", "P3": "#2a78d6"}
    base = alt.Chart(d).encode(
        x=alt.X("seuil_jours:O", title="Seuil de coupure (jours)",
                axis=alt.Axis(labelAngle=0)),
        y=alt.Y("auc:Q", title="AUC", scale=alt.Scale(domain=[0.6, 0.9])),
        color=alt.Color("profil:N", title="Profil",
                        scale=alt.Scale(domain=list(pal), range=list(pal.values()))),
        tooltip=[alt.Tooltip("profil:N", title="Profil"),
                 alt.Tooltip("seuil_jours:O", title="Seuil"),
                 alt.Tooltip("auc:Q", title="AUC", format=".3f")])
    st.altair_chart((base.mark_line(strokeWidth=2) + base.mark_point(size=60, filled=True))
                    .properties(height=320), width="stretch")

    g = gains[gains["modele"] == modele]
    comp = st.selectbox("Comparaison", g["comparaison"].unique().tolist())
    gg = g[g["comparaison"] == comp]
    barres = alt.Chart(gg).mark_bar(color="#2a78d6", size=34).encode(
        x=alt.X("seuil_jours:O", title="Seuil de coupure (jours)",
                axis=alt.Axis(labelAngle=0)),
        y=alt.Y("gain:Q", title="Différence d'AUC"),
        tooltip=[alt.Tooltip("gain:Q", title="Gain", format="+.3f"),
                 alt.Tooltip("ic_bas:Q", title="IC bas", format="+.3f"),
                 alt.Tooltip("ic_haut:Q", title="IC haut", format="+.3f")])
    trait = alt.Chart(gg).mark_rule(color="#222222", strokeWidth=1.5).encode(
        x="seuil_jours:O", y="ic_bas:Q", y2="ic_haut:Q")
    bas = alt.Chart(gg).mark_tick(color="#222222", size=14, thickness=1.5).encode(
        x="seuil_jours:O", y="ic_bas:Q")
    haut = alt.Chart(gg).mark_tick(color="#222222", size=14, thickness=1.5).encode(
        x="seuil_jours:O", y="ic_haut:Q")
    st.altair_chart((barres + trait + bas + haut).properties(height=260), width="stretch")
    st.caption("Intervalles de confiance à 95 % estimés par 500 rééchantillonnages "
               "appariés ; un gain est significatif si l'intervalle exclut zéro.")

# ---------------------------------------------------------------------------
# 7. Requête SPARQL libre
# ---------------------------------------------------------------------------
with onglets[6]:
    st.subheader("Requête SPARQL")
    st.caption("La requête proposée est celle de la figure 6.1 du mémoire. "
               "Seules les requêtes de lecture (SELECT) sont exécutées.")
    q = st.text_area("Requête", REQUETE_THESE.strip(), height=280)
    if st.button("Exécuter", type="primary"):
        corps = " ".join(l for l in q.upper().splitlines() if not l.strip().startswith("PREFIX"))
        if any(m in corps for m in ("INSERT", "DELETE", "DROP", "CLEAR", "LOAD", "CREATE")):
            st.error("Seules les requêtes de lecture sont autorisées.")
        else:
            try:
                res = sparql(q, avec_prefixes=False)
                for c in res.columns:
                    if res[c].map(type).nunique() > 1 or res[c].astype(str).str.startswith(NS).any():
                        res[c] = res[c].map(lambda v: local(v) if str(v).startswith(NS) else str(v))
                st.success(f"{len(res)} ligne(s)")
                st.dataframe(res, hide_index=True, width="stretch")
            except Exception as exc:
                st.error(f"Erreur : {exc}")
