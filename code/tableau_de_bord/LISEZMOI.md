# Tableau de bord des profils apprenants unifiés

Interface de consultation du graphe unifié (couche d'accès de l'architecture, chapitre 6 du mémoire).

## Installation

```
pip install -r requirements.txt
```

## Lancement

```
streamlit run app.py
```

Le navigateur s'ouvre sur http://localhost:8501.

## Deux façons de lire les données

**Serveur Fuseki.** Démarrez le conteneur Fuseki qui contient l'ontologie enrichie et le graphe unifié. Dans le panneau de gauche, gardez « Serveur Fuseki ». L'adresse par défaut est `http://localhost:3030/unified_profiles/sparql`. Si votre jeu de données porte un autre nom, remplacez `unified_profiles` par ce nom.

**Fichiers Turtle.** Choisissez « Fichiers Turtle », puis déposez ou indiquez par leur chemin :
- le graphe unifié (`unified_profiles.ttl`) ;
- l'ontologie enrichie, qui contient les 43 règles d'alignement.

Sans l'ontologie, les règles sont lues dans `donnees/alignment_rules.csv`.

## Onglets

| Onglet | Scénario | Contenu |
|---|---|---|
| Vue d'ensemble | S1 | Événements, apprenants et activités par plateforme ; répartition par concept commun (barres et anneaux) |
| Traçabilité | S3 | Pour un concept : vocabulaire d'origine regroupé, règles d'alignement et leur justification, inspection d'un événement |
| Profil apprenant | — | Événements d'un apprenant par concept ; valeurs numériques observées et leur répartition |
| Règles d'alignement | S3 | Les 43 règles, filtrables par source et par type |
| Résultats prédictifs | S2 | Courbes d'AUC des six profils et gains avec intervalles de confiance |
| Requête SPARQL | S1 | Requête libre en lecture, pré-remplie avec la requête de la figure 6.1 |

## À savoir

- Les noms des propriétés des règles d'alignement ne sont pas supposés connus : l'application reconnaît chaque colonne d'après ses valeurs (concept, type, source, justification).
- Les résultats prédictifs viennent de `donnees/resultats_auc.csv` et `donnees/gains_auc.csv`. Ce sont les valeurs du chapitre 7, et ils ne sont pas recalculés par l'application.
- Seules les requêtes de lecture sont exécutées.
