"""
mobile_commun.py — Éléments partagés par les scripts 17 à 20 (source mobile simulée).

Ce module définit :
  - les chemins (mêmes conventions que les scripts 12 à 16) ;
  - le vocabulaire de l'application mobile simulée et sa traduction en xAPI ;
  - le calendrier qui relie les jours de module d'OULAD à des dates absolues ;
  - le générateur de la source simulée, rattaché aux inscriptions réelles d'OULAD ;
  - la médiation (identités, temps, concepts) utilisée par le script 20.

Les données produites sont SYNTHÉTIQUES. Elles servent à éprouver la chaîne
d'unification (QR2) et à calibrer l'analyse prédictive (QR3), jamais à
montrer que la fusion améliore la prédiction dans la réalité.
"""
from __future__ import annotations

import csv
import os
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

import commun  # noqa: F401  (lit le fichier .env : accès au LRS, dossier des données)

# ---------------------------------------------------------------------------
# Chemins (identiques aux scripts 12 à 16)
# ---------------------------------------------------------------------------
BASE = Path(os.environ.get("MEMOIRE_BASE", str(Path(__file__).resolve().parent.parent)))
OULAD = BASE / "OULAD"
RULES = BASE / "alignment_rules.csv"                    # les 43 règles du mémoire
ICI = Path(__file__).resolve().parent
RULES_MOBILE = ICI / "alignment_rules_mobile.csv"       # les 9 règles de la source simulée
EXTENSION = ICI / "ontologie_extension_mobile.ttl"
DOSSIER_MOBILE = BASE / "source_mobile_simulee"

KEYS = ["code_module", "code_presentation", "id_student"]
SEED = 42

# ---------------------------------------------------------------------------
# Identité de la plateforme simulée
# ---------------------------------------------------------------------------
PLATEFORME = "MobileSimulee"
DOMAINE = "https://revision-mobile.example"          # domaine réservé (RFC 2606) : aucun site réel
NS = "http://memoire-hayfa.org/learner-ontology#"
EXT_SIMULE = f"{DOMAINE}/xapi/extensions/simulated"
EXT_APPAREIL = f"{DOMAINE}/xapi/extensions/device"
ADL = "http://adlnet.gov/expapi"
TINCAN = "http://id.tincanapi.com/verb"

# Vocabulaire natif de l'application -> verbe et type d'activité xAPI.
# Le vocabulaire est volontairement différent de celui d'OULAD et de Jo Wilder :
# verbes en partie normalisés (ADL, registre Tin Can), en partie propres à l'éditeur.
ACTIONS = {
    "app_opened":          dict(verbe="launched",   verbe_iri=f"{ADL}/verbs/launched",
                                affichage="a lancé",     type="application",
                                type_iri=f"{DOMAINE}/xapi/activity-types/application",
                                nom="Application de révision"),
    "lesson_viewed":       dict(verbe="viewed",     verbe_iri=f"{TINCAN}/viewed",
                                affichage="a consulté",  type="lesson",
                                type_iri=f"{ADL}/activities/lesson", nom="Fiche de cours"),
    "flashcard_flipped":   dict(verbe="flipped",    verbe_iri=f"{DOMAINE}/xapi/verbs/flipped",
                                affichage="a retourné",  type="flashcard",
                                type_iri=f"{DOMAINE}/xapi/activity-types/flashcard",
                                nom="Carte mémoire"),
    "quiz_completed":      dict(verbe="completed",  verbe_iri=f"{ADL}/verbs/completed",
                                affichage="a terminé",   type="assessment",
                                type_iri=f"{ADL}/activities/assessment", nom="Quiz de révision"),
    "glossary_searched":   dict(verbe="searched",   verbe_iri=f"{DOMAINE}/xapi/verbs/searched",
                                affichage="a cherché",   type="glossary",
                                type_iri=f"{DOMAINE}/xapi/activity-types/glossary",
                                nom="Entrée du glossaire"),
    "pdf_downloaded":      dict(verbe="downloaded", verbe_iri=f"{TINCAN}/downloaded",
                                affichage="a téléchargé", type="file",
                                type_iri=f"{ADL}/activities/file", nom="Document PDF"),
    "study_group_message": dict(verbe="posted",     verbe_iri=f"{DOMAINE}/xapi/verbs/posted",
                                affichage="a publié",    type="discussion",
                                type_iri=f"{DOMAINE}/xapi/activity-types/discussion",
                                nom="Groupe de révision"),
    "notification_opened": dict(verbe="opened",     verbe_iri=f"{DOMAINE}/xapi/verbs/opened",
                                affichage="a ouvert",    type="notification",
                                type_iri=f"{DOMAINE}/xapi/activity-types/notification",
                                nom="Notification"),
    "streak_reached":      dict(verbe="reached",    verbe_iri=f"{DOMAINE}/xapi/verbs/reached",
                                affichage="a atteint",   type="streak",
                                type_iri=f"{DOMAINE}/xapi/activity-types/streak",
                                nom="Série de jours consécutifs"),
    "reminder_set":        dict(verbe="scheduled",  verbe_iri=f"{DOMAINE}/xapi/verbs/scheduled",
                                affichage="a programmé", type="reminder",
                                type_iri=f"{DOMAINE}/xapi/activity-types/reminder",
                                nom="Rappel de révision"),
}
CLE_VERS_ACTION = {(a["verbe"], a["type"]): k for k, a in ACTIONS.items()}

# ---------------------------------------------------------------------------
# Paramètres du générateur (fixés avant toute analyse ; voir le mode d'emploi)
# ---------------------------------------------------------------------------
PARAMS = dict(
    beta=0.0,                 # poids de l'engagement OULAD des 30 premiers jours. Laissé à 0 :
                              # ces clics ne figurent pas tels quels dans P3, et un beta positif
                              # donnerait au contrôle négatif un léger gain légitime qui
                              # brouillerait sa lecture
    install_a=1.7, install_b=0.5,   # P(installer) = sigmoïde(a + b z) : environ 83 %
    taux_rattachement=0.97,   # comptes présents dans le registre de l'établissement
    jours_semaine_a=-0.7, jours_semaine_b=0.6,  # jours actifs par semaine = exp(a + b z)
    bruit_hebdo=0.3,          # variation d'une semaine à l'autre (log-normale)
    actions_a=0.6, actions_b=0.3,   # actions par jour actif = 1 + Poisson(exp(a + b z))
    p_notification=0.2,       # part des sessions ouvertes depuis une notification
    rho_quiz=0.7,             # corrélation entre z et l'aptitude aux quiz
    quiz_a=0.4, quiz_b=0.9,   # score ~ Binomiale(10, sigmoïde(a + b z_quiz))
    series=(3, 7, 14, 30),    # paliers de jours consécutifs
    part_android=0.6,
    longueur_defaut=269,
)
PROBA_ACTIONS = {             # actions d'une session, hors ouverture et séries
    "lesson_viewed": 0.30, "flashcard_flipped": 0.30, "quiz_completed": 0.10,
    "glossary_searched": 0.08, "pdf_downloaded": 0.07, "study_group_message": 0.07,
    "reminder_set": 0.03,
}
NOTIFICATIONS = ["notif-rappel-quotidien", "notif-nouveau-quiz", "notif-message-groupe",
                 "notif-serie-en-danger"]
CATALOGUE = {                 # nombre d'éléments par type, par module
    "lesson_viewed": ("L", 40), "flashcard_flipped": ("C", 25), "quiz_completed": ("Q", 20),
    "glossary_searched": ("G", 150), "pdf_downloaded": ("D", 15), "study_group_message": ("groupe", 12),
}


# ---------------------------------------------------------------------------
# Calendrier : OULAD compte en jours depuis le début du module.
# Hypothèse documentée : les présentations « B » commencent en février et les
# présentations « J » en octobre (documentation d'OULAD) ; le jour exact n'étant
# pas publié, on retient le 1er du mois.
# ---------------------------------------------------------------------------
def debut_presentation(code: str) -> date:
    annee, lettre = int(code[:4]), code[4].upper()
    mois = {"B": 2, "J": 10}.get(lettre)
    if mois is None:
        raise ValueError(f"Présentation inconnue : {code}")
    return date(annee, mois, 1)


def jour_module(horodatage: pd.Series, code_presentation: pd.Series) -> pd.Series:
    """Convertit un horodatage absolu (UTC) en jour de module à la manière d'OULAD."""
    t = pd.to_datetime(horodatage, utc=True, format="ISO8601").dt.tz_localize(None)
    debuts = {c: pd.Timestamp(debut_presentation(c)) for c in pd.unique(code_presentation)}
    d0 = code_presentation.map(debuts)
    return ((t - d0) // pd.Timedelta(days=1)).astype("int64")


# ---------------------------------------------------------------------------
# Lecture des fichiers
# ---------------------------------------------------------------------------
def lire_oulad(nom: str, **kw) -> pd.DataFrame:
    return pd.read_csv(OULAD / nom, na_values="?", **kw)


def lire_regles(chemin: Path, source: str | None = None) -> list[dict]:
    with open(chemin, encoding="utf-8") as f:
        regles = list(csv.DictReader(f, delimiter=";"))
    for i, r in enumerate(regles, 2):
        if None in r or any(v is None for v in r.values()):
            raise SystemExit(f"{chemin.name}, ligne {i} : nombre de colonnes incorrect "
                             "(un point-virgule dans la justification ?).")
    return [r for r in regles if source is None or r["source"] == source]


def regles_mobiles(chemin: Path = RULES_MOBILE) -> dict[tuple[str, str], str]:
    """(verbe, type d'activité) -> concept commun, pour la source simulée."""
    return {(r["valeur"], r["name"]): r["concept_commun"]
            for r in lire_regles(chemin, PLATEFORME) if r["champ"] == "verb"}


def longueurs_modules() -> pd.DataFrame:
    """Durée de chaque présentation (courses.csv), ou valeur par défaut."""
    chemin = OULAD / "courses.csv"
    if chemin.exists():
        c = lire_oulad("courses.csv")
        return c.rename(columns={"module_presentation_length": "longueur"})[
            ["code_module", "code_presentation", "longueur"]]
    print(f"  courses.csv absent : durée de {PARAMS['longueur_defaut']} jours pour tous les modules.")
    return pd.DataFrame(columns=["code_module", "code_presentation", "longueur"])


def clics_30_jours(cles: pd.DataFrame | None = None) -> pd.Series:
    """Clics VLE des 30 premiers jours, par inscription (lecture par morceaux)."""
    parts = []
    for ch in lire_oulad("studentVle.csv", chunksize=1_000_000,
                         usecols=KEYS + ["date", "sum_click"],
                         dtype={"id_student": "int32", "date": "int16", "sum_click": "int32"}):
        ch = ch[ch["date"] <= 30]
        if cles is not None:
            ch = ch.merge(cles[KEYS], on=KEYS)
        parts.append(ch.groupby(KEYS, observed=True)["sum_click"].sum())
    s = pd.concat(parts).groupby(level=list(range(len(KEYS)))).sum()
    s.name = "clics30"
    return s


def preparer_inscriptions(cles: pd.DataFrame | None = None,
                          clics30: pd.Series | None = None) -> pd.DataFrame:
    """Inscriptions OULAD avec issue, désinscription, durée et clics des 30 premiers jours."""
    info = lire_oulad("studentInfo.csv", usecols=KEYS + ["final_result"])
    regis = lire_oulad("studentRegistration.csv")
    insc = info.merge(regis, on=KEYS, how="left")
    if cles is not None:
        insc = insc.merge(cles[KEYS].drop_duplicates(), on=KEYS)
    insc = insc.merge(longueurs_modules(), on=["code_module", "code_presentation"], how="left")
    insc["longueur"] = insc["longueur"].fillna(PARAMS["longueur_defaut"]).astype(int)
    if clics30 is None and PARAMS["beta"] == 0:
        insc["clics30"] = 0.0             # inutile quand beta = 0 : lecture évitée
    else:
        if clics30 is None:
            print("Lecture des clics des 30 premiers jours...")
            clics30 = clics_30_jours(insc if cles is not None else None)
        insc = insc.merge(clics30.reset_index(), on=KEYS, how="left")
        insc["clics30"] = insc["clics30"].fillna(0)
    insc["y"] = insc["final_result"].isin(["Fail", "Withdrawn"]).astype(int)
    return insc.reset_index(drop=True)


# ---------------------------------------------------------------------------
# Générateur
# ---------------------------------------------------------------------------
def _standardiser(x: np.ndarray) -> np.ndarray:
    sd = x.std()
    return (x - x.mean()) / sd if sd > 0 else np.zeros_like(x, dtype=float)


def _sigmoide(x):
    return 1.0 / (1.0 + np.exp(-x))


def generer_source_mobile(insc: pd.DataFrame, alpha: float, graine: int = SEED,
                          jour_max: int | None = None, params: dict | None = None) -> dict:
    """
    Génère le journal natif de l'application pour les inscriptions données.

    Variable latente d'usage, par inscription :
        z = alpha * s + beta * e + sqrt(1 - alpha² - beta²) * bruit
    s : issue du module standardisée (réussite +, échec ou abandon -) ;
    e : log des clics OULAD des 30 premiers jours, standardisé.
    alpha règle le signal propre à la source mobile. Avec beta = 0 (valeur par
    défaut), alpha = 0 rend la source mobile indépendante de l'issue et de toutes
    les données OULAD : c'est le contrôle négatif. z est ensuite standardisée,
    pour que le volume d'usage ne dépende pas de alpha.

    Retourne journal (format natif), registre (identités) et verite (variables
    latentes, pour l'audit uniquement : ne jamais s'en servir comme variable).
    """
    p = dict(PARAMS, **(params or {}))
    beta = p["beta"]
    if alpha < 0 or alpha ** 2 + beta ** 2 > 1:
        raise ValueError("Il faut alpha >= 0 et alpha² + beta² <= 1.")
    flux = [np.random.default_rng(s) for s in np.random.SeedSequence(graine).spawn(10)]
    r_lat, r_inst, r_jours, r_hebdo, r_act, r_score, r_heure, r_items, r_ids, r_quiz = flux

    insc = insc.reset_index(drop=True)
    n = len(insc)
    s = _standardiser(1.0 - 2.0 * insc["y"].to_numpy(float))
    e = _standardiser(np.log1p(insc["clics30"].to_numpy(float)))
    z = alpha * s + beta * e + np.sqrt(1 - alpha ** 2 - beta ** 2) * r_lat.standard_normal(n)
    z = _standardiser(z)      # même volume d'usage quel que soit alpha : seul le lien à l'issue change
    zq = p["rho_quiz"] * z + np.sqrt(1 - p["rho_quiz"] ** 2) * r_quiz.standard_normal(n)

    # --- Comptes : un par étudiant, installation et rattachement -----------
    etu = pd.DataFrame({"id_student": insc["id_student"], "z": z}).groupby("id_student")["z"].mean()
    n_etu = len(etu)
    installe = r_inst.random(n_etu) < _sigmoide(p["install_a"] + p["install_b"] * etu.to_numpy())
    relie = installe & (r_inst.random(n_etu) < p["taux_rattachement"])
    hexa = r_ids.integers(0, 16 ** 10, n_etu)
    comptes = np.array([f"m-{h:010x}" for h in hexa])
    perm = r_ids.permutation(n_etu)
    id_inst = np.array([f"ETU-{1_000_000 + int(k):07d}" for k in perm])
    android = r_ids.random(n_etu) < p["part_android"]
    etu_df = pd.DataFrame({"id_student": etu.index, "installe": installe, "relie": relie,
                           "compte": comptes, "id_institutionnel": id_inst,
                           "appareil": np.where(android, "android", "ios")})
    registre = etu_df[["id_institutionnel", "id_student"]].copy()
    registre["compte_mobile"] = np.where(etu_df["relie"], etu_df["compte"], "")

    ins = insc.merge(etu_df, on="id_student", how="left")
    debut = ins["date_registration"].fillna(0).clip(lower=0).to_numpy(int)
    fin = ins["longueur"].to_numpy(int) - 1
    desinsc = ins["date_unregistration"].to_numpy(float)
    fin = np.where(np.isnan(desinsc), fin, np.minimum(fin, np.nan_to_num(desinsc) - 1)).astype(int)
    if jour_max is not None:
        fin = np.minimum(fin, jour_max)
    fin = np.where(ins["installe"].to_numpy(), fin, -1)

    # --- Jours actifs -------------------------------------------------------
    D = int(max(fin.max(), 0)) + 1
    lam = np.exp(p["jours_semaine_a"] + p["jours_semaine_b"] * z)                  # par semaine
    sem = int(np.ceil(D / 7))
    hebdo = np.exp(p["bruit_hebdo"] * r_hebdo.standard_normal((n, sem)) - p["bruit_hebdo"] ** 2 / 2)
    jours = np.arange(D)
    p_jour = 1 - np.exp(-(lam[:, None] * hebdo[:, jours // 7]) / 7)
    actif = r_jours.random((n, D)) < p_jour
    actif &= (jours[None, :] >= debut[:, None]) & (jours[None, :] <= fin[:, None])

    # Séries de jours consécutifs (paliers 3, 7, 14, 30)
    serie = np.zeros((n, D), dtype=np.int16)
    run = np.zeros(n, dtype=np.int16)
    for d in range(D):
        run = (run + 1) * actif[:, d]
        serie[:, d] = run

    i_act, d_act = np.nonzero(actif)
    n_sess = len(i_act)
    if n_sess == 0:
        journal = pd.DataFrame(columns=["event_id", "app_user_id", "timestamp", "action",
                                        "item_id", "course_ref", "score", "device"])
        return {"journal": journal, "registre": registre,
                "verite": _verite(ins, z, zq, s, e)}

    # --- Événements de chaque session ----------------------------------------
    k = r_act.poisson(np.exp(p["actions_a"] + p["actions_b"] * z[i_act]))
    noms = list(PROBA_ACTIONS)
    pr = np.array([PROBA_ACTIONS[a] for a in noms]); pr /= pr.sum()

    # ouverture : application ou notification
    ouvre_notif = r_act.random(n_sess) < p["p_notification"]
    ev_sess = [np.arange(n_sess)]
    ev_act = [np.where(ouvre_notif, "notification_opened", "app_opened")]
    ev_rang = [np.zeros(n_sess, int)]
    # séries atteintes ce jour-là
    niveau = serie[i_act, d_act]
    a_serie = np.isin(niveau, p["series"])
    ev_sess.append(np.nonzero(a_serie)[0])
    ev_act.append(np.full(a_serie.sum(), "streak_reached"))
    ev_rang.append(np.ones(a_serie.sum(), int))
    # actions de la session
    rep = np.repeat(np.arange(n_sess), k)
    ev_sess.append(rep)
    ev_act.append(np.array(noms)[r_act.choice(len(noms), size=len(rep), p=pr)])
    ev_rang.append(2 + (np.arange(len(rep)) - np.repeat(np.cumsum(k) - k, k)))

    sess = np.concatenate(ev_sess); act = np.concatenate(ev_act); rang = np.concatenate(ev_rang)
    ordre = np.lexsort((rang, sess))
    sess, act, rang = sess[ordre], act[ordre], rang[ordre]
    ins_i = i_act[sess]
    jour = d_act[sess]

    # --- Horodatage : début de session entre 7 h et 23 h, écarts exponentiels --
    debut_sess = (7 * 3600 + r_heure.random(n_sess) * 16 * 3600).astype(np.int64)
    ecart = np.where(rang == 0, 0, np.ceil(r_heure.exponential(75, len(sess)))).astype(np.int64)
    ecart = np.where(act == "streak_reached", 2, ecart)
    cum = pd.Series(ecart).groupby(sess).cumsum().to_numpy()
    secondes = np.minimum(debut_sess[sess] + cum, 24 * 3600 - 1)
    d0 = ins["code_presentation"].map(lambda c: np.datetime64(debut_presentation(c), "s")).to_numpy()
    t = d0[ins_i].astype("datetime64[s]") + (jour.astype(np.int64) * 86400 + secondes).astype("timedelta64[s]")
    horodatage = np.char.add(np.datetime_as_string(t, unit="s").astype(str), "Z")

    # --- Éléments, scores ----------------------------------------------------
    module = ins["code_module"].to_numpy()[ins_i]
    pres = ins["code_presentation"].to_numpy()[ins_i]
    item = np.full(len(sess), "", dtype=object)
    for a, (pref, nb) in CATALOGUE.items():
        m = act == a
        num = r_items.integers(1, nb + 1, m.sum())
        if a == "study_group_message":
            item[m] = [f"{mo}-{pr_}-groupe{j:02d}" for mo, pr_, j in zip(module[m], pres[m], num)]
        elif a == "glossary_searched":
            item[m] = [f"{mo}-G{j:03d}" for mo, j in zip(module[m], num)]
        else:
            item[m] = [f"{mo}-{pref}{j:02d}" for mo, j in zip(module[m], num)]
    m = act == "notification_opened"
    item[m] = np.array(NOTIFICATIONS)[r_items.integers(0, len(NOTIFICATIONS), m.sum())]
    item[act == "app_opened"] = "app"
    item[act == "reminder_set"] = "rappel"
    m = act == "streak_reached"
    item[m] = [f"serie-{v}j" for v in niveau[sess[m]]]

    score = np.full(len(sess), np.nan)
    m = act == "quiz_completed"
    score[m] = r_score.binomial(10, _sigmoide(p["quiz_a"] + p["quiz_b"] * zq[ins_i[m]]))

    journal = pd.DataFrame({
        "app_user_id": ins["compte"].to_numpy()[ins_i],
        "timestamp": horodatage,
        "action": act,
        "item_id": item,
        "course_ref": np.char.add(np.char.add(module.astype(str), "-"), pres.astype(str)),
        "score": pd.array(score, dtype="Int64"),
        "device": ins["appareil"].to_numpy()[ins_i],
    }).sort_values(["app_user_id", "timestamp"], kind="stable").reset_index(drop=True)
    journal.insert(0, "event_id", journal["app_user_id"] + "-"
                   + (journal.groupby("app_user_id").cumcount() + 1).map("{:05d}".format))
    journal = journal.sort_values(["timestamp", "event_id"], kind="stable").reset_index(drop=True)
    return {"journal": journal, "registre": registre, "verite": _verite(ins, z, zq, s, e)}


def _verite(ins, z, zq, s, e) -> pd.DataFrame:
    v = ins[KEYS + ["installe", "relie", "compte", "id_institutionnel"]].copy()
    v["z"], v["z_quiz"], v["s_issue"], v["e_engagement"] = z, zq, s, e
    return v


# ---------------------------------------------------------------------------
# Médiation : identités, temps et concepts (utilisée par le script 20)
# ---------------------------------------------------------------------------
def mediation(journal: pd.DataFrame, registre: pd.DataFrame,
              regles: dict[tuple[str, str], str]) -> tuple[pd.DataFrame, dict]:
    """
    Applique au journal natif les trois opérations de la couche de médiation :
      1. identité : compte mobile -> id_student, par le registre de l'établissement ;
      2. temps    : horodatage absolu -> jour de module, par le calendrier ;
      3. sens     : (verbe, type d'activité) -> concept commun, par les règles.
    Les événements sans compte rattaché ou sans règle sont écartés et comptés.
    """
    stats = {"evenements": len(journal)}
    reg = registre[registre["compte_mobile"].astype(str) != ""]
    j = journal.merge(reg[["compte_mobile", "id_student"]], left_on="app_user_id",
                      right_on="compte_mobile", how="inner")
    stats["non_rattaches"] = stats["evenements"] - len(j)
    mp = j["course_ref"].str.split("-", n=1, expand=True)
    j["code_module"], j["code_presentation"] = mp[0], mp[1]
    j["jour"] = jour_module(j["timestamp"], j["code_presentation"])
    cle = j["action"].map(lambda a: (ACTIONS[a]["verbe"], ACTIONS[a]["type"]))
    j["concept"] = cle.map(regles)
    stats["non_alignes"] = int(j["concept"].isna().sum())
    j = j[j["concept"].notna()]
    stats["retenus"] = len(j)
    j["score_echelle"] = j["score"].astype(float) / 10.0
    return j[KEYS + ["jour", "concept", "action", "score_echelle"]], stats
