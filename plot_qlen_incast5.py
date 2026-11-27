#!/usr/bin/env python3
"""5 条跨域流分级启动（0/5/10ms）incast 场景：四算法队列图
解析 dump 的 [DCQCN_QLEN] ts node port qBytes，按 avg 队列排序取 top 端口，
2x2 四宫格（DCQCN/ATC/GRC/DCIEXT），时间窗 0-15ms。
"""
import re
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DUMP_DIR = "/home/gj/ns3/simulator/ns-3.39/examples/CrossDC-Algos/results/dump"
ALGOS = [("DCQCN", "algo_cc1_incast5.log"),
         ("ATC", "algo_cc15_incast5.log"),
         ("GRC", "algo_cc18_incast5.log"),
         ("DCIEXT", "algo_cc16_incast5.log")]
T_MAX_MS = 15.0
TOP_N = 10
WINDOW_MS = 15.0  # 只统计 0-15ms 窗口内的样本

pat = re.compile(r"\[DCQCN_QLEN\] (\d+) (\d+) (\d+) (\d+)")

def parse(log):
    series = {}
    with open(log, errors="replace") as f:
        for line in f:
            m = pat.search(line)
            if not m:
                continue
            ts = int(m.group(1)) / 1e6
            if ts > WINDOW_MS:
                continue
            key = (int(m.group(2)), int(m.group(3)))
            q = int(m.group(4)) / 1024.0
            series.setdefault(key, ([], []))
            series[key][0].append(ts)
            series[key][1].append(q)
    # 过滤：窗口内曾有数据（max>0.2KB）的端口，按 avg 降序取 TOP_N
    stats = []
    for key, (ts, q) in series.items():
        avg = sum(q) / len(q)
        mx = max(q)
        if mx > 0.2:
            stats.append((avg, mx, len(q), key, ts, q))
    stats.sort(reverse=True)
    return stats[:TOP_N], len([s for s in stats if s[0] > 0.2])

fig, axes = plt.subplots(2, 2, figsize=(17, 11))
for ax, (name, log) in zip(axes.flat, ALGOS):
    try:
        top, n_active = parse(f"{DUMP_DIR}/{log}")
    except FileNotFoundError:
        ax.set_title(f"{name}: dump missing", fontsize=14)
        continue
    cmap = plt.get_cmap("tab10")
    for i, (avg, mx, n, key, ts, q) in enumerate(top):
        lbl = f"SW{key[0]}p{key[1]} (avg {avg:.1f}K)"
        ax.plot(ts, q, color=cmap(i % 10), lw=1.1, label=lbl)
    ax.set_title(f"{name}  (top {len(top)} of {n_active} active queues, 0-15ms)",
                 fontsize=14)
    ax.set_xlim(0, T_MAX_MS)
    ax.set_xlabel("Time (ms)", fontsize=12)
    ax.set_ylabel("Queue (KB)", fontsize=12)
    ax.legend(loc="upper right", fontsize=8, ncol=2)
    ax.grid(True, alpha=0.3, ls="--")
fig.tight_layout()
OUT = "/home/gj/ns3/simulator/ns-3.39/examples/CrossDC-Algos/results/evaluation/qlen_incast5_4algo.png"
fig.savefig(OUT, dpi=110, bbox_inches="tight")
print("Saved:", OUT)

# 终端汇总表
print("\n=== 各算法活跃队列 TOP5（0-15ms 窗口）===")
for name, log in ALGOS:
    try:
        top, n_active = parse(f"{DUMP_DIR}/{log}")
        print(f"\n[{name}] active={n_active}")
        for avg, mx, n, key, ts, q in top[:5]:
            print(f"  SW{key[0]}p{key[1]}: avg={avg:8.1f}KB max={mx:8.1f}KB samples={n}")
    except FileNotFoundError:
        print(f"\n[{name}] missing")
