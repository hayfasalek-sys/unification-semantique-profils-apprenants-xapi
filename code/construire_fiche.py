"""Construit la fiche d'annotation à l'aveugle des 43 valeurs sources."""
import csv, random
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.comments import Comment

regles = list(csv.DictReader(open("alignment_rules.csv", encoding="utf-8"), delimiter=";"))
assert len(regles) == 43

# Descriptions neutres : ce qu'est la valeur dans sa plateforme, sans indiquer le concept retenu
DESC = {
 ("OULAD","homepage",""): "Page d'accueil du module dans l'environnement d'apprentissage",
 ("OULAD","subpage",""): "Sous-page de la structure du cours",
 ("OULAD","sharedsubpage",""): "Sous-page partagée entre plusieurs modules",
 ("OULAD","folder",""): "Dossier regroupant des éléments du cours",
 ("OULAD","oucontent",""): "Contenu de cours structuré de l'Open University (texte de cours en ligne)",
 ("OULAD","page",""): "Page web simple créée par l'équipe pédagogique",
 ("OULAD","htmlactivity",""): "Activité au format HTML ; nature exacte non documentée par OULAD",
 ("OULAD","dualpane",""): "Page affichée en double volet ; nature exacte non documentée par OULAD",
 ("OULAD","repeatactivity",""): "Activité répétée ; nature non documentée par OULAD",
 ("OULAD","resource",""): "Fichier ou document mis à disposition (PDF, etc.)",
 ("OULAD","url",""): "Lien vers une page web externe",
 ("OULAD","glossary",""): "Glossaire du module",
 ("OULAD","dataplus",""): "Base de données consultable ; usage non documenté par OULAD",
 ("OULAD","quiz",""): "Page d'un quiz ; seuls les clics sont enregistrés, ni les réponses ni le score",
 ("OULAD","externalquiz",""): "Quiz hébergé hors de la plateforme ; seuls les clics sont enregistrés",
 ("OULAD","questionnaire",""): "Questionnaire ; seuls les clics sont enregistrés",
 ("OULAD","forumng",""): "Forum de discussion",
 ("OULAD","ouwiki",""): "Wiki collaboratif",
 ("OULAD","oucollaborate",""): "Outil de session collaborative en direct",
 ("OULAD","ouelluminate",""): "Outil de classe virtuelle en direct",
 ("OULAD","completed",""): "Évaluation rendue par l'étudiant, avec son score sur 100",
 ("OULAD","registered",""): "Inscription de l'étudiant au module",
 ("OULAD","unregistered",""): "Désinscription de l'étudiant du module",
 ("JoWilder","navigate_click","undefined"): "Clic pour se déplacer dans le décor du jeu",
 ("JoWilder","map_click","basic"): "Clic sur une destination de la carte",
 ("JoWilder","map_click","undefined"): "Clic sur la carte ; précision non renseignée",
 ("JoWilder","person_click","basic"): "Clic sur un personnage, qui ouvre un dialogue",
 ("JoWilder","cutscene_click","basic"): "Clic pendant une scène cinématique du récit",
 ("JoWilder","object_click","basic"): "Clic sur un objet du décor",
 ("JoWilder","observation_click","basic"): "Clic sur un élément du décor à observer",
 ("JoWilder","notification_click","basic"): "Clic sur une notification affichée par le jeu",
 ("JoWilder","notebook_click","open"): "Ouverture du carnet de l'enquêteur",
 ("JoWilder","notebook_click","next"): "Passage à la page suivante du carnet",
 ("JoWilder","notebook_click","prev"): "Retour à la page précédente du carnet",
 ("JoWilder","notebook_click","basic"): "Clic dans le carnet",
 ("JoWilder","map_hover","basic"): "Pointeur de la souris sur la carte, sans clic",
 ("JoWilder","object_hover","basic"): "Pointeur de la souris sur un objet, sans clic",
 ("JoWilder","object_hover","undefined"): "Pointeur de la souris sur un objet, sans clic ; précision non renseignée",
 ("JoWilder","map_click","close"): "Fermeture de la carte",
 ("JoWilder","notebook_click","close"): "Fermeture du carnet",
 ("JoWilder","object_click","close"): "Fermeture de la fenêtre d'un objet",
 ("JoWilder","checkpoint","basic"): "Point de sauvegarde atteint dans le jeu",
 ("JoWilder","answered",""): "Réponse de l'élève à une question de compréhension, enregistrée comme juste ou fausse",
}
CONCEPTS = [
 ("NavigationEvent", "Déplacement dans l'environnement, ou entre les parties d'un cours ou d'un jeu"),
 ("ContentInteractionEvent", "Interaction avec un contenu pédagogique ou avec un élément du récit"),
 ("ResourceConsultationEvent", "Consultation d'une ressource de référence, que l'apprenant peut consulter à tout moment"),
 ("AssessmentEvent", "Tentative d'évaluation pour laquelle un résultat est enregistré (score, réponse juste ou fausse)"),
 ("SelfAssessmentInteractionEvent", "Interaction avec une activité d'évaluation pour laquelle aucun résultat n'est enregistré"),
 ("SocialInteractionEvent", "Interaction avec d'autres apprenants ou avec l'équipe pédagogique"),
 ("EnrollmentEvent", "Inscription à un cours, ou désinscription"),
 ("PassiveExplorationEvent", "Exploration de l'environnement sans action de l'apprenant"),
 ("InterfaceEvent", "Geste de manipulation de l'outil, sans contenu d'apprentissage"),
 ("ProgressionEvent", "Jalon de progression enregistré par la plateforme"),
]

def cle(r): return f"{r['source']}|{r['champ']}|{r['valeur']}|{r['name']}"
def affichage(r):
    v = r["valeur"] + (f" / {r['name']}" if r["name"] else "")
    return v + (" (verbe)" if r["champ"] == "verb" else "")

lignes = []
for r in regles:
    d = DESC[(r["source"], r["valeur"], r["name"])]
    lignes.append((cle(r), "Jo Wilder" if r["source"] == "JoWilder" else "OULAD", affichage(r), d))
random.Random(2026).shuffle(lignes)  # ordre aléatoire fixe : ni groupé par plateforme ni par concept

F = "Arial"
gras = Font(name=F, bold=True); normal = Font(name=F); petit = Font(name=F, size=9, color="666666")
jaune = PatternFill("solid", fgColor="FFFF00"); gris = PatternFill("solid", fgColor="EDEDED")
entete = PatternFill("solid", fgColor="DCE6F1")
fin = Side(style="thin", color="BFBFBF"); cadre = Border(left=fin, right=fin, top=fin, bottom=fin)
enr = Alignment(wrap_text=True, vertical="top")

wb = Workbook()
# --- Consignes ---------------------------------------------------------
c = wb.active; c.title = "Consignes"
txt = [
 ("Fiche d'annotation : rattachement de valeurs sources à des concepts communs", Font(name=F, bold=True, size=14)),
 ("", normal),
 ("Merci de votre aide. Cette fiche sert à vérifier qu'une autre personne, à partir des mêmes définitions, rattache les traces de deux plateformes d'apprentissage aux mêmes concepts que l'auteure du mémoire.", normal),
 ("", normal),
 ("Les deux plateformes :", gras),
 ("• OULAD : environnement d'apprentissage en ligne de l'Open University (Royaume-Uni). Une trace = les clics d'un étudiant sur une ressource, typée par son « type d'activité » ; plus les évaluations rendues et les inscriptions.", normal),
 ("• Jo Wilder : jeu sérieux d'enquête historique pour l'école primaire. Une trace = une action du joueur, décrite par un type d'événement et une précision (par exemple « notebook_click / open »).", normal),
 ("", normal),
 ("Ce qu'il faut faire :", gras),
 ("1. Lire les définitions des dix concepts dans l'onglet « Concepts ».", normal),
 ("2. Dans l'onglet « Annotation », choisir pour chacune des 43 lignes le concept qui convient le mieux, dans la liste déroulante de la colonne E (cellules jaunes).", normal),
 ("3. Facultatif : indiquer votre degré de certitude en colonne F (1 = hésitant, 2 = assez sûr, 3 = sûr) et un commentaire en colonne G.", normal),
 ("", normal),
 ("Règles :", gras),
 ("• Travaillez seul(e), sans consulter le mémoire ni l'auteure, et sans revenir sur vos réponses après coup.", normal),
 ("• Un seul concept par ligne, même en cas d'hésitation : choisissez le plus plausible et signalez l'hésitation en colonne F.", normal),
 ("• La ligne grisée en haut du tableau est un exemple fictif ; elle n'est pas comptée.", normal),
 ("• Durée indicative : 20 à 30 minutes.", normal),
 ("", normal),
 ("Légende : cellules jaunes = à remplir ; cellules grises = exemple, ne pas modifier.", petit),
]
for i, (t, f) in enumerate(txt, 1):
    c.cell(row=i, column=1, value=t).font = f
    c.cell(row=i, column=1).alignment = Alignment(wrap_text=True, vertical="top")
c.column_dimensions["A"].width = 120
c.cell(row=len(txt)+2, column=1, value="Nom de l'annotateur ou de l'annotatrice :").font = gras
c.cell(row=len(txt)+3, column=1).fill = jaune
c.cell(row=len(txt)+3, column=1).border = cadre
nom_cellule = f"A{len(txt)+3}"

# --- Concepts ----------------------------------------------------------
k = wb.create_sheet("Concepts")
for j, h in enumerate(["Concept", "Définition"], 1):
    x = k.cell(row=1, column=j, value=h); x.font = gras; x.fill = entete; x.border = cadre
for i, (n, d) in enumerate(CONCEPTS, 2):
    k.cell(row=i, column=1, value=n).font = Font(name="Courier New")
    k.cell(row=i, column=2, value=d).font = normal
    for j in (1, 2):
        k.cell(row=i, column=j).border = cadre; k.cell(row=i, column=j).alignment = enr
k.column_dimensions["A"].width = 37; k.column_dimensions["B"].width = 90
k.freeze_panes = "A2"

# --- Annotation --------------------------------------------------------
a = wb.create_sheet("Annotation")
a["A1"] = "Annotation à l'aveugle — choisissez un concept par ligne (colonne E)"; a["A1"].font = Font(name=F, bold=True, size=12)
a["A2"] = "Lignes renseignées :"; a["A2"].font = normal
a["D2"] = '=COUNTA(E6:E48)&" / 43"'; a["D2"].font = gras
hdr = ["N°", "Plateforme", "Valeur source", "Description", "Concept choisi", "Certitude (1-3)", "Commentaire", "Clé"]
for j, h in enumerate(hdr, 1):
    x = a.cell(row=4, column=j, value=h); x.font = gras; x.fill = entete; x.border = cadre; x.alignment = enr
ex = ["ex.", "Exemple fictif", "video_play", "Lecture d'une vidéo de cours", "ContentInteractionEvent", 3, "Ligne d'exemple, non comptée", ""]
for j, v in enumerate(ex, 1):
    x = a.cell(row=5, column=j, value=v); x.font = Font(name=F, italic=True, color="666666"); x.fill = gris; x.border = cadre; x.alignment = enr
for i, (key, plat, val, desc) in enumerate(lignes, 6):
    vals = [i - 5, plat, val, desc, None, None, None, key]
    for j, v in enumerate(vals, 1):
        x = a.cell(row=i, column=j, value=v); x.border = cadre; x.alignment = enr
        x.font = Font(name="Courier New") if j == 3 else normal
    for j in (5, 6, 7):
        a.cell(row=i, column=j).fill = jaune
    a.cell(row=i, column=8).alignment = Alignment(wrap_text=False, vertical="top")
    a.row_dimensions[i].height = 30 if len(desc) > 52 or len(val) > 30 else 16
dv = DataValidation(type="list", formula1="=Concepts!$A$2:$A$11", allow_blank=True,
                    showErrorMessage=True, errorTitle="Valeur non prévue",
                    error="Choisissez un concept dans la liste.")
dv.add("E6:E48"); a.add_data_validation(dv)
dv2 = DataValidation(type="list", formula1='"1,2,3"', allow_blank=True); dv2.add("F6:F48"); a.add_data_validation(dv2)
for col, w in zip("ABCDEFGH", [5, 11, 30, 52, 32, 11, 30, 10]):
    a.column_dimensions[col].width = w
a.column_dimensions["H"].hidden = True
a["H4"].comment = Comment("Identifiant technique utilisé pour comparer les réponses ; ne pas modifier.", "fiche")
a.freeze_panes = "A6"
a.row_dimensions[5].height = 16
for f in (a, c, k):
    f.page_setup.orientation = "landscape"
    f.page_setup.paperSize = f.PAPERSIZE_A4
    f.page_setup.fitToWidth = 1
    f.page_setup.fitToHeight = 0
    f.sheet_properties.pageSetUpPr.fitToPage = True
a.print_title_rows = "4:4"
a.print_area = "A1:G48"
wb.active = wb.index(a)
wb.save("fiche_annotation_alignement.xlsx")
print("ok", len(lignes))
