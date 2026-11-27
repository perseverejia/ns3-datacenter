#!/bin/bash
# 2DC (topology-2DC) query-flow-20 x DCIEXT (Dt, sigma) 15 组参数扫描
# 组合: Dt in {4,6,8,10,12}, sigma in {2,4,6,8,10}, sigma < Dt
# 每组跑完立即备份 fct/query-fct/pfc/dump 到 results/big-simulator/2dc_dciext_sweep/Dt{d}_sg{s}/
set -u
cd /home/gj/ns3/simulator/ns-3.39
CFG=examples/CrossDC-Algos/config/workload/config-workload.txt
R=examples/CrossDC-Algos/results

ORIG_DT=$(grep -E "^DCIEXT_DT_US " $CFG | awk '{print $2}')
ORIG_SG=$(grep -E "^DCIEXT_SIGMA_US " $CFG | awk '{print $2}')
echo "原配置: DT_US=$ORIG_DT SIGMA_US=$ORIG_SG"

for DT in 4 6 8 10 12; do
  for SG in 2 4 6 8 10; do
    if [ "$SG" -ge "$DT" ]; then continue; fi
    echo "=== [sweep] Dt=$DT sigma=$SG START $(date +%H:%M:%S) ==="
    sed -i "s/^DCIEXT_DT_US .*/DCIEXT_DT_US $DT/" $CFG
    sed -i "s/^DCIEXT_SIGMA_US .*/DCIEXT_SIGMA_US $SG/" $CFG
    python3 examples/CrossDC-Algos/scripts/run_single_workload_algo.py 16 DCIEXT --light --timeout 2400
    RC=$?
    D=$R/big-simulator/2dc_dciext_sweep/Dt${DT}_sg${SG}
    mkdir -p $D
    cp $R/fct/fct_dciext_alistorage_load0.30.txt $D/ 2>/dev/null
    cp $R/fct/query-flow-dciext_alistorage_load0.30.txt $D/ 2>/dev/null
    cp $R/pfc/pfc_dciext_alistorage_load0.30.txt $D/ 2>/dev/null
    cp $R/dump/algo_cc16_load30pct.log $D/ 2>/dev/null
    echo "=== [sweep] Dt=$DT sigma=$SG DONE rc=$RC $(date +%H:%M:%S) ==="
  done
done

sed -i "s/^DCIEXT_DT_US .*/DCIEXT_DT_US $ORIG_DT/" $CFG
sed -i "s/^DCIEXT_SIGMA_US .*/DCIEXT_SIGMA_US $ORIG_SG/" $CFG
echo "配置已恢复: DT_US=$ORIG_DT SIGMA_US=$ORIG_SG"
echo ALL-DONE $(date +%H:%M:%S)
