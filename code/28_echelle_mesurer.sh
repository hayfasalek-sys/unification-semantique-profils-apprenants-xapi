#!/bin/bash
# 28_echelle_mesurer.sh (option B, item 7) : chargement TDB2 et temps de requête pour des graphes de taille croissante.
# Usage : 28_echelle_mesurer.sh <dossier des .nt> <ontologie.owl> <fuseki-server.jar>
set -e
D=$1; ONTO=$2; JAR=$3; J="java -Xmx8g -cp $JAR"; RES=$D/resultats_echelle.csv
echo "evenements;triplets;chargement_s;disque_Mo;requete;temps_median_ms;resultats" > $RES
P='PREFIX : <http://memoire-hayfa.org/learner-ontology#> PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>'
declare -A Q
Q[S1_repartition]="$P SELECT ?concept (COUNT(?e) AS ?nb) WHERE { ?e :hasPlatform/:platformName ?pf ; a ?concept . ?concept rdfs:subClassOf :LearningEvent } GROUP BY ?concept"
Q[S4_profil_un_etudiant]="$P SELECT ?concept (COUNT(?e) AS ?nb) (SUM(?c) AS ?clics) WHERE { ?e :hasLearner :Student_11391 ; a ?concept ; :sumClicks ?c . ?concept rdfs:subClassOf :LearningEvent } GROUP BY ?concept"
Q[S3_tracabilite]="$P SELECT ?e ?v ?n ?regle ?type ?just WHERE { ?e :sourceVerb ?v ; :sourceName ?n . ?regle a :AlignmentRule ; :ruleValue ?n ; :alignmentType ?type ; :justification ?just } LIMIT 100"
Q[S2_actifs_par_concept]="$P SELECT ?concept (COUNT(DISTINCT ?l) AS ?apprenants) WHERE { ?e a ?concept ; :hasLearner ?l . ?concept rdfs:subClassOf :LearningEvent } GROUP BY ?concept"
for NT in $(ls $D/echelle_*.nt | sort -t_ -k2 -n); do
  N=$(basename $NT .nt | cut -d_ -f2); DB=$D/tdb_$N; rm -rf $DB
  T0=$(date +%s.%N); $J tdb2.tdbloader --loc $DB $ONTO $NT 2>/dev/null; T1=$(date +%s.%N)
  TR=$($J tdb2.tdbquery --loc $DB "SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }" 2>/dev/null | grep -o '[0-9]\+' | head -1)
  SZ=$(du -sm $DB | cut -f1); LOAD=$(echo "$T1 - $T0" | bc)
  java -Xmx8g -jar $JAR --loc $DB --port 3399 /ds > $D/fuseki_$N.log 2>&1 & SRV=$!
  until curl -s -o /dev/null http://localhost:3399/\$/ping; do sleep 1; done
  for q in "${!Q[@]}"; do
    curl -s -o /dev/null --data-urlencode "query=${Q[$q]}" http://localhost:3399/ds/sparql   # préchauffage
    TIMES=(); for k in 1 2 3; do
      R=$(curl -s -w "\n%{time_total}" -H "Accept: text/csv" --data-urlencode "query=${Q[$q]}" http://localhost:3399/ds/sparql)
      NB=$(echo "$R" | head -n -1 | tail -n +2 | wc -l); TIMES+=($(echo "$R" | tail -1 | awk '{printf "%d", $1*1000}')); done
    MED=$(printf "%s\n" "${TIMES[@]}" | sort -n | sed -n 2p)
    echo "$N;$TR;$LOAD;$SZ;$q;$MED;$NB" | tee -a $RES
  done
  kill $SRV; wait $SRV 2>/dev/null || true
  rm -rf $DB
done
