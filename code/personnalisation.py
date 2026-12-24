"""
personnalisation.py
Personnalisation et recommandation de contenus à partir du profil unifié.

Utilisé par le script 22 (évaluation sur tous les apprenants) et par l'onglet
« Personnalisation » du tableau de bord. Les deux partent des mêmes tables :

  comptes    : apprenant, plateforme, concept, nb   (événements par concept commun)
  resultats  : apprenant, resultat                  (finalResult d'OULAD, si connu)
  scores     : apprenant, plateforme, score         (score normalisé entre 0 et 1)
  activites  : apprenant, plateforme, concept, activite, nb

Principe, en trois étapes, toutes explicables :

1. Diagnostic. Le profil d'un apprenant est la part de ses événements dans chaque
   concept commun, toutes plateformes confondues. Il est comparé à celui des
   apprenants ayant réussi (Pass ou Distinction), l'apprenant lui-même exclu.
   Un concept est un « écart » quand sa part est sous le premier quartile du groupe
   de référence. Le score moyen aux évaluations est comparé de la même façon.

2. Recommandation pédagogique. Chaque écart sur un concept d'apprentissage devient
   une recommandation exprimée dans le vocabulaire commun (« s'auto-évaluer »...).

3. Recommandation de contenus. La recommandation est traduite en activités
   concrètes, sur chaque plateforme que l'apprenant utilise : les activités du
   même module rattachées à ce concept, que l'apprenant n'a pas encore ouvertes,
   classées selon le nombre d'apprenants ayant réussi qui les ont utilisées. Le
   lien concept -> activité passe par les règles d'alignement : la même
   recommandation se réalise par un quiz sur OULAD ou des cartes mémoire sur
   l'application mobile.

La comparaison « profils séparés / profil unifié » applique exactement la même
méthode à un profil calculé sur une seule plateforme (avec un groupe de référence
calculé lui aussi sur cette seule plateforme).

Aucune donnée démographique n'est utilisée. Le résultat final des autres
apprenants sert uniquement à définir le groupe de référence.
"""
from __future__ import annotations

import re

import pandas as pd

CONCEPTS = [
    "ContentInteractionEvent", "NavigationEvent", "AssessmentEvent",
    "ResourceConsultationEvent", "SelfAssessmentInteractionEvent",
    "SocialInteractionEvent", "EnrollmentEvent", "PassiveExplorationEvent",
    "InterfaceEvent", "ProgressionEvent",
]

# Concepts sur lesquels une recommandation pédagogique a un sens
CONCEPTS_APPRENTISSAGE = {
    "ContentInteractionEvent": "travailler les contenus du cours",
    "ResourceConsultationEvent": "consulter les ressources de référence",
    "SelfAssessmentInteractionEvent": "s'auto-évaluer régulièrement",
    "AssessmentEvent": "rendre les évaluations",
    "SocialInteractionEvent": "échanger avec les autres apprenants",
}

REUSSITE = {"Pass", "Distinction"}
MIN_EVENEMENTS = 5        # taille minimale d'un profil pour entrer dans la référence
MIN_REFERENCE = 10        # taille minimale du groupe de référence
N_CONTENUS = 3            # contenus proposés par recommandation et par plateforme

PLATEFORME_VERS_SOURCE = {"Moodle-OULAD": "OULAD", "JoWilder-Game": "JoWilder",
                          "MobileSimulee": "MobileSimulee"}


# ---------------------------------------------------------------------------
# Profils
# ---------------------------------------------------------------------------
def profils(comptes: pd.DataFrame, plateforme: str | None = None) -> pd.DataFrame:
    """Une ligne par apprenant : total d'événements et part de chaque concept."""
    c = comptes if plateforme is None else comptes[comptes["plateforme"] == plateforme]
    if c.empty:
        return pd.DataFrame(columns=["total", *CONCEPTS])
    tab = c.pivot_table(index="apprenant", columns="concept", values="nb",
                        aggfunc="sum", fill_value=0)
    for k in CONCEPTS:
        if k not in tab:
            tab[k] = 0
    tab = tab[CONCEPTS]
    total = tab.sum(axis=1)
    parts = tab.div(total.where(total > 0), axis=0).fillna(0)
    parts.insert(0, "total", total)
    return parts


def score_moyen(scores: pd.DataFrame, plateforme: str | None = None) -> pd.Series:
    s = scores if plateforme is None else scores[scores["plateforme"] == plateforme]
    return s.groupby("apprenant")["score"].mean()


def reference(prof: pd.DataFrame, resultats: pd.DataFrame, scores_moy: pd.Series,
              exclure: str | None = None) -> dict | None:
    """Quartiles du groupe des apprenants ayant réussi (l'apprenant étudié exclu)."""
    ok = set(resultats.loc[resultats["resultat"].isin(REUSSITE), "apprenant"])
    ok.discard(exclure)
    grp = prof[prof.index.isin(ok) & (prof["total"] >= MIN_EVENEMENTS)]
    if len(grp) < MIN_REFERENCE:
        return None
    sc = scores_moy[scores_moy.index.isin(grp.index)]
    return {
        "n": len(grp),
        "q1": grp[CONCEPTS].quantile(0.25),
        "mediane": grp[CONCEPTS].median(),
        "total_mediane": float(grp["total"].median()),
        "score_q1": float(sc.quantile(0.25)) if len(sc) >= MIN_REFERENCE else None,
        "score_mediane": float(sc.median()) if len(sc) >= MIN_REFERENCE else None,
    }


# ---------------------------------------------------------------------------
# Diagnostic et recommandations pédagogiques
# ---------------------------------------------------------------------------
def diagnostic(apprenant: str, prof: pd.DataFrame, ref: dict | None,
               scores_moy: pd.Series) -> dict:
    """Écarts du profil de l'apprenant par rapport au groupe de référence."""
    if ref is None or apprenant not in prof.index:
        return {"disponible": False, "ecarts": [], "score": None, "alerte_score": False}
    p = prof.loc[apprenant]
    ecarts = []
    for c, libelle in CONCEPTS_APPRENTISSAGE.items():
        part, q1, med = float(p[c]), float(ref["q1"][c]), float(ref["mediane"][c])
        if med > 0 and part < q1:
            ecarts.append({"concept": c, "libelle": libelle, "part": part,
                           "q1": q1, "mediane": med,
                           "priorite": (med - part) / med})
    ecarts.sort(key=lambda e: -e["priorite"])
    sc = float(scores_moy[apprenant]) if apprenant in scores_moy.index else None
    alerte = (sc is not None and ref.get("score_q1") is not None and sc < ref["score_q1"])
    return {"disponible": True, "ecarts": ecarts, "score": sc, "alerte_score": alerte,
            "total": int(p["total"]), "reference": ref}


# ---------------------------------------------------------------------------
# Recommandation de contenus
# ---------------------------------------------------------------------------
_MODULE = re.compile(r"(?:Activity_\d+_|activities/|courses/)([A-Z]{3})")


def module_de(activite: str) -> str | None:
    m = _MODULE.search(str(activite))
    return m.group(1) if m else None


def modules_des_activites(activites: pd.DataFrame) -> dict:
    """
    Module de chaque activité : lu dans son identifiant quand il y figure
    (Activity_<site>_<module>, .../activities/<module>-...), sinon le module le plus
    fréquent parmi les apprenants qui l'ont utilisée (cas des évaluations OULAD).
    """
    mod = activites["activite"].map(module_de)
    connus = activites.assign(module=mod).dropna(subset=["module"])
    mod_appr = connus.groupby("apprenant")["module"].agg(lambda s: s.mode().iloc[0])
    res = dict(zip(connus["activite"], connus["module"]))
    inconnus = activites[mod.isna()].assign(module=lambda d: d["apprenant"].map(mod_appr))
    for act, m in inconnus.dropna(subset=["module"]).groupby("activite")["module"]:
        res[act] = m.mode().iloc[0]
    return res


def contenus(apprenant: str, concept: str, activites: pd.DataFrame,
             resultats: pd.DataFrame, regles: pd.DataFrame,
             n: int = N_CONTENUS, modules: dict | None = None) -> list[dict]:
    """
    Activités concrètes pour un concept, sur chaque plateforme de l'apprenant,
    dans ses modules, non encore ouvertes, classées par usage des apprenants
    ayant réussi. Chaque proposition rappelle la règle d'alignement qui la relie
    au concept.
    """
    a_l = activites[activites["apprenant"] == apprenant]
    if a_l.empty:
        return []
    deja = set(a_l["activite"])
    mod_act = modules if modules is not None else modules_des_activites(activites)
    mes_modules = {mod_act.get(a) for a in deja} - {None}
    ok = set(resultats.loc[resultats["resultat"].isin(REUSSITE), "apprenant"])
    ok.discard(apprenant)
    sortie = []
    for plat in sorted(a_l["plateforme"].unique()):
        cand = activites[(activites["plateforme"] == plat) & (activites["concept"] == concept)
                         & ~activites["activite"].isin(deja)]
        if mes_modules:
            mod = cand["activite"].map(mod_act)
            cand = cand[mod.isin(mes_modules) | (mod.isna() & (plat == "JoWilder-Game"))]
        if cand.empty:
            continue
        rang = (cand[cand["apprenant"].isin(ok)].groupby("activite")["apprenant"]
                .nunique().sort_values(ascending=False).head(n))
        src = PLATEFORME_VERS_SOURCE.get(plat, plat)
        r = regles[(regles["source"] == src) & (regles["concept"] == concept)]
        via = ", ".join(sorted({f"{v}" for v in r["valeur_source"]})) or "—"
        types = ", ".join(sorted(set(r["type"]))) or "—"
        for act, nb_ok in rang.items():
            sortie.append({"plateforme": plat, "activite": str(act),
                           "utilisee_par_reussite": int(nb_ok),
                           "regles": via, "type_alignement": types})
    return sortie


# ---------------------------------------------------------------------------
# Profils séparés contre profil unifié
# ---------------------------------------------------------------------------
def personnaliser(apprenant: str, comptes: pd.DataFrame, resultats: pd.DataFrame,
                  scores: pd.DataFrame, plateforme: str | None = None) -> dict:
    """Diagnostic d'un apprenant, sur le profil unifié (plateforme=None) ou sur une seule plateforme."""
    prof = profils(comptes, plateforme)
    sm = score_moyen(scores, plateforme)
    ref = reference(prof, resultats, sm, exclure=apprenant)
    return diagnostic(apprenant, prof, ref, sm)


def comparer(apprenant: str, comptes: pd.DataFrame, resultats: pd.DataFrame,
             scores: pd.DataFrame, plateforme_seule: str) -> dict:
    """Recommandations obtenues sur une seule plateforme et sur le profil unifié."""
    mono = personnaliser(apprenant, comptes, resultats, scores, plateforme_seule)
    uni = personnaliser(apprenant, comptes, resultats, scores, None)
    r_mono = {e["concept"] for e in mono["ecarts"]}
    r_uni = {e["concept"] for e in uni["ecarts"]}
    return {"mono": mono, "unifie": uni,
            "evitees": sorted(r_mono - r_uni),     # écart apparent, comblé sur une autre plateforme
            "nouvelles": sorted(r_uni - r_mono),   # écart visible seulement sur le profil global
            "communes": sorted(r_mono & r_uni)}


def regles_depuis_csv(*chemins) -> pd.DataFrame:
    """Table source / valeur_source / concept / type, à partir des fichiers de règles."""
    frames = []
    for ch in chemins:
        try:
            df = pd.read_csv(ch, sep=";", dtype=str).fillna("")
        except FileNotFoundError:
            continue
        df["valeur_source"] = df.apply(
            lambda r: r["valeur"] + (f" / {r['name']}" if r["name"] else ""), axis=1)
        frames.append(df.rename(columns={"concept_commun": "concept",
                                         "type_alignement": "type"})
                      [["source", "valeur_source", "concept", "type"]])
    return pd.concat(frames, ignore_index=True) if frames else \
        pd.DataFrame(columns=["source", "valeur_source", "concept", "type"])
