#!/usr/bin/env python3
"""2DC (topology-2DC) query-flow-10 x DCIEXT (Dt,sigma) 15 组扫描指标汇总
指标：跨域avg/P99 域内avg/P99 域内完成数 混合avg(前800域内+全部跨域)
     瓶颈队列avg/max(KB) PFC触发次数(type=2 发送PAUSE)
数据源：results/big-simulator/2dc_dciext_sweep/Dt{d}_sg{s}/
fct 全量 9 列: sip(hex) dip(hex) pg sport dport size start fct(ns) is_cross
"""
import os
import glob
import numpy as np

BASE = "/home/gj/ns3/simulator/ns-3.39/examples/CrossDC-Algos/results/big-simulator/2dc_dciext_sweep"


def parse_fct(path):
    cross, intra = [], []
    with open(path, errors="replace") as f:
        for line in f:
            p = line.split()
            if len(p) < 9:
                continue
            try:
                fct = int(p[6])  # $7 = fct(ns)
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
    return sorted(((np.mean(v), np.max(v), k) for k, v in agg.items()), reverse=True)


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


hdr = (f"{'Dt':>4}{'sigma':>6}{'跨域avg':>10}{'跨域P99':>10}{'域内avg':>10}{'域内P99':>10}"
       f"{'域内数':>8}{'混合avg':>10}  {'瓶颈队列':<10}{'avgKB':>9}{'maxKB':>9}{'PFC':>6}")
print(hdr)
for d in sorted(glob.glob(os.path.join(BASE, "Dt*_sg*")),
                key=lambda p: tuple(int(x) for x in os.path.basename(p)[2:].split("_sg"))):
    name = os.path.basename(d)
    dt, sg = name[2:].split("_sg")
    fct_f = glob.glob(os.path.join(d, "fct_*.txt"))
    dump_f = glob.glob(os.path.join(d, "algo_cc*.log"))
    pfc_f = glob.glob(os.path.join(d, "pfc_*.txt"))
    if not (fct_f and dump_f):
        print(f"{dt:>4}{sg:>6}  [数据不全，跳过]")
        continue
    cross, intra = parse_fct(fct_f[0])
    ca, c99 = ms(cross)
    ia, i99 = ms(intra)
    hybrid = sorted(intra)[:800] + cross
    h_avg = np.mean(hybrid) / 1e6
    ranks = parse_qlen(dump_f[0])
    q_avg, q_max, (node, port) = ranks[0][0] / 1024, ranks[0][1] / 1024, ranks[0][2]
    pfc = parse_pfc(pfc_f[0]) if pfc_f else 0
    print(f"{dt:>4}{sg:>6}{ca:>10}{c99:>10}{ia:>10}{i99:>10}{len(intra):>8}{h_avg:>10.2f}  "
          f"SW{node}p{port:<4}{q_avg:>9.1f}{q_max:>9.1f}{pfc:>6}")
print("\n注: FCT 单位 ms；跨域=query-flow-10 的 10 条(is_cross=1)；域内=is_cross=0；"
      "\n    混合avg=前800条域内(按完成序)+全部跨域；瓶颈队列=42台监控交换机中 avg 最大端口；PFC=发送 PAUSE 次数\n"
      "    QUERY_AUTO_STOP=1：10 条 query 流全部完成即停仿真，域内完成数随停止时刻浮动")
