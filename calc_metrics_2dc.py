#!/usr/bin/env python3
"""2DC (topology-2DC) query-flow-20 × 五算法指标汇总
指标：跨域avg/P99 域内avg/P99 域内完成数 混合avg(前800域内+全部跨域)
     瓶颈队列avg/max(KB) PFC触发次数(type=2 发送PAUSE)
数据源：results/big-simulator/2dc_q20_{ALGO}/
fct 全量 9 列: sip(hex) dip(hex) pg sport dport size start fct(ns) is_cross
"""
import os
import re
import numpy as np

BASE = "/home/gj/ns3/simulator/ns-3.39/examples/CrossDC-Algos/results/big-simulator"
ALGOS = ["DCQCN", "ATC", "THEMIS", "GRC", "DCIEXT"]


def parse_fct(path):
    cross, intra = [], []
    with open(path, errors="replace") as f:
        for line in f:
            p = line.split()
            if len(p) < 9:
                continue
            try:
                fct = int(p[6])  # $7 = fct(ns)，与 query-flow 明细文件口径一致
                is_cross = int(p[8])
            except ValueError:
                continue
            (cross if is_cross == 1 else intra).append(fct)
    return cross, intra


def parse_qlen(dump_path):
    # [DCQCN_QLEN] ts node port qBytes mmu_eg=x
    agg = {}
    with open(dump_path, errors="replace") as f:
        for line in f:
            if "[DCQCN_QLEN]" not in line:
                continue
            p = line.split()
            try:
                node, port, q = int(p[2]), int(p[3]), int(p[4])
            except (ValueError, IndexError):
                continue
            agg.setdefault((node, port), []).append(q)
    ranks = sorted(((np.mean(v), np.max(v), k) for k, v in agg.items()), reverse=True)
    return ranks


def parse_pfc(path):
    n = 0
    with open(path, errors="replace") as f:
        for line in f:
            p = line.split()
            if len(p) >= 5 and p[4] == "2":  # 2 = 发送 PAUSE
                n += 1
    return n


def ms(x):
    arr = np.array(x) / 1e6
    return f"{arr.mean():.2f}", f"{np.percentile(arr, 99):.2f}"


rows = []
for algo in ALGOS:
    d = os.path.join(BASE, f"2dc_q20_{algo}")
    cross, intra = parse_fct(os.path.join(d, f"fct_{algo.lower()}_alistorage_load0.30.txt"))
    ca, c99 = ms(cross)
    ia, i99 = ms(intra)
    intra_sorted = sorted(intra)  # fct 文件行序即完成序，sorted 兜底
    hybrid = intra_sorted[:800] + cross
    h_avg = np.mean(hybrid) / 1e6
    dump_name = [f for f in os.listdir(d) if f.startswith("algo_cc")][0]
    ranks = parse_qlen(os.path.join(d, dump_name))
    q_avg, q_max, (node, port) = ranks[0][0] / 1024, ranks[0][1] / 1024, ranks[0][2]
    pfc = parse_pfc(os.path.join(d, f"pfc_{algo.lower()}_alistorage_load0.30.txt"))
    rows.append((algo, ca, c99, ia, i99, len(intra), h_avg,
                 f"SW{node}p{port}", q_avg, q_max, pfc))

hdr = f"{'算法':<8}{'跨域avg':>9}{'跨域P99':>9}{'域内avg':>9}{'域内P99':>9}{'域内数':>8}{'混合avg':>9}  {'瓶颈队列(avg最大端口)':<22}{'avgKB':>9}{'maxKB':>9}{'PFC':>6}"
print(hdr)
for r in rows:
    print(f"{r[0]:<8}{r[1]:>9}{r[2]:>9}{r[3]:>9}{r[4]:>9}{r[5]:>8}{r[6]:>9.2f}  {r[7]:<22}{r[8]:>9.1f}{r[9]:>9.1f}{r[10]:>6}")
print("\n注: FCT 单位 ms；跨域=query-flow-20 的 20 条(is_cross=1)；域内=is_cross=0；"
      "\n    混合avg=前800条域内(按完成序)+全部跨域；瓶颈队列=42台监控交换机中 avg 最大端口；PFC=发送 PAUSE 次数")
