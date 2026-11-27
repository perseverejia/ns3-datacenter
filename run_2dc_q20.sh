#!/bin/bash
# 2DC (topology-2DC) query-flow-20 场景 × 五算法对比实验
# 每组跑完立即备份 fct/query-fct/pfc/dump/analysis 到 results/big-simulator/2dc_q20_{ALGO}/
set -u
cd /home/gj/ns3/simulator/ns-3.39
R=examples/CrossDC-Algos/results
run_one() {
  CC=$1; ALGO=$2
  echo "=== [2DC-q20] $ALGO START $(date +%H:%M:%S) ==="
  python3 examples/CrossDC-Algos/scripts/run_single_workload_algo.py $CC $ALGO --light --timeout 2400
  RC=$?
  D=$R/big-simulator/2dc_q20_${ALGO}
  mkdir -p $D
  cp $R/fct/fct_${ALGO,,}_alistorage_load0.30.txt $D/ 2>/dev/null
  cp $R/fct/query-flow-${ALGO,,}_alistorage_load0.30.txt $D/ 2>/dev/null
  cp $R/pfc/pfc_${ALGO,,}_alistorage_load0.30.txt $D/ 2>/dev/null
  cp $R/dump/algo_cc${CC}_load30pct.log $D/ 2>/dev/null
  cp $R/big-simulator/analysis_${ALGO,,}_cc${CC}_load30pct.txt $D/ 2>/dev/null
  if [ "$ALGO" = "GRC" ]; then
    mkdir -p $D/grc
    cp $R/grc/controller.csv $R/grc/rates.csv $R/grc/events.csv $R/grc/resolved-config.txt $D/grc/ 2>/dev/null
  fi
  echo "=== [2DC-q20] $ALGO DONE rc=$RC $(date +%H:%M:%S) ==="
}
run_one 1 DCQCN
run_one 15 ATC
run_one 19 THEMIS
run_one 18 GRC
run_one 16 DCIEXT
echo ALL-DONE $(date +%H:%M:%S)
