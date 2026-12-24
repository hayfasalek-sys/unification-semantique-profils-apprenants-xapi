#!/usr/bin/env bash
# Lance la chaîne dans l'ordre et garde un journal de chaque étape dans <données>/journaux/.
#   bash tout_lancer.sh               étapes rapides (quelques minutes)
#   bash tout_lancer.sh --complet     ajoute les analyses sur OULAD complet (1 à 3 heures)
#   bash tout_lancer.sh --depuis-lrs  reconstruit d'abord unified_profiles.ttl à partir du LRS (script 11)
# Les options se combinent. S'arrête à la première erreur.
# Les envois au LRS (02b, 07, 09) ne sont jamais relancés ici : ils se font une fois, à la main.
set -euo pipefail
COMPLET=0; DEPUIS_LRS=0
for opt in "$@"; do
  case "$opt" in
    --complet)    COMPLET=1 ;;
    --depuis-lrs) DEPUIS_LRS=1 ;;
    *) echo "Option inconnue : $opt" >&2; exit 2 ;;
  esac
done
cd "$(dirname "$0")"
BASE="${MEMOIRE_BASE:-/data}"
JOURNAUX="$BASE/journaux/$(date +%Y-%m-%d_%H%M)"
mkdir -p "$JOURNAUX"

etape () {
  local nom="$1"; shift
  echo ""
  echo "=== $nom ==="
  "$@" 2>&1 | tee "$JOURNAUX/$nom.log"
}

if [[ $DEPUIS_LRS == 1 ]]; then
  etape 11_graphe_unifie_v4   python 11_build_unified_graph.py
fi

# 10b et 11b partent de l'ontologie v4.1 et du graphe v4, absents du dépôt public :
# l'ontologie et le graphe v5 sont fournis. Ils ne tournent que si ces entrées existent.
if [[ -f "$BASE/learner_ontology_v4_crossplatform_corrige.owl" && -f "$BASE/unified_profiles.ttl" ]]; then
  etape 10b_ontologie_v5        python 10b_ontologie_v5.py
  etape 11b_migrer_graphe_v5    python 11b_migrer_graphe_v5.py
fi
etape 17_source_mobile        python 17_generer_source_mobile.py
etape 18_xapi_mobile          python 18_mobile_vers_xapi.py
etape 19_graphe_mobile        python 19_graphe_mobile.py
etape 21_controle_alignement  python 21_alignement_automatique.py
etape 21_propositions         python 21_alignement_automatique.py --proposer
etape chargement_fuseki       python charger_fuseki.py --remplacer

if [[ $COMPLET == 1 ]]; then
  etape 12_qr3_prediction     python 12_qr3_prediction.py
  etape 13_qr3_controles      python 13_qr3_controles.py
  etape 15_transfert_modules  python 15_transfert_modules.py
  etape 16_jowilder_profils   python 16_jowilder_profils.py
fi

echo ""
echo "Terminé. Journaux : $JOURNAUX"
