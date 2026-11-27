#!/usr/bin/env python3
"""incast5 场景：五算法队列长度单图 PDF（evaluation/queue/ 下，全大写命名）
样式：无标题；图例仅前 3 大队列（竖排，位于左上）、线下半透明填充、
字号：刻度/轴标题 36，图例 36×0.8=28.8；figsize 3:2、窗口 0-15ms；坐标轴刻度精简。
纵轴统一断轴：下段 0-5000KB 占轴高 2/3，折线省略符，上段 10000-40000KB。
拓扑角色映射（topology-multiDC）：SW12-17=Tor 0-5，SW18-20=Core 0-2，SW21-23=DCI 0-2。
"""
import os
import re
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DUMP_DIR = "/home/gj/ns3/simulator/ns-3.39/examples/CrossDC-Algos/results/dump"
OUT_DIR = "/home/gj/ns3/simulator/ns-3.39/examples/CrossDC-Algos/results/evaluation/queue"
ALGOS = [("DCQCN", "algo_cc1_incast5.log"),
         ("HPCC", "algo_cc3_incast5.log"),
         ("ATC", "algo_cc15_incast5.log"),
         ("GRC", "algo_cc18_incast5.log"),
         ("DCIEXT", "algo_cc16_incast5.log")]
WINDOW_MS = 15.0
FS = 36  # 字号基准 16 × 1.5 × 1.5

# 节点角色映射：按类内节点 ID 升序编号（multiDC 拓扑）
def node_role(node):
    if 12 <= node <= 17:
        return f"Tor {node - 12}"
    if 18 <= node <= 20:
        return f"Core {node - 18}"
    if 21 <= node <= 23:
        return f"DCI {node - 21}"
    return f"SW{node}"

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
    active = [(key, ts, q) for key, (ts, q) in series.items() if max(q) > 0.2]
    active.sort(key=lambda x: -sum(x[2]) / len(x[2]))
    return active

os.makedirs(OUT_DIR, exist_ok=True)
cmap = plt.get_cmap("tab10")

# 统一断轴：下段 0-5000KB 占轴高 2/3，折线省略符，上段 10000-40000KB 占 1/3
LOW_MAX, HIGH_MIN, HIGH_MAX = 5000, 10000, 40000
d = 0.5
break_kw = dict(marker=[(-1, -d), (1, d)], markersize=18, linestyle="none",
                color="k", mec="k", mew=1.5, clip_on=False)

for name, log in ALGOS:
    active = parse(f"{DUMP_DIR}/{log}")
    fig, (ax_hi, ax_lo) = plt.subplots(
        2, 1, figsize=(12, 8), sharex=True,
        gridspec_kw={"height_ratios": [1, 2]})  # 3:2，上段 1/3、下段 2/3
    for i, (key, ts, q) in enumerate(active):
        c = cmap(i % 10)
        # 图例只展示前 3 个最大的队列（active 已按 avg 降序）
        lbl = f"{node_role(key[0])} p{key[1]} (avg {sum(q)/len(q):.1f}K)" if i < 3 else None
        for ax in (ax_hi, ax_lo):
            ax.plot(ts, q, color=c, lw=1.6, label=lbl)
            ax.fill_between(ts, 0, q, color=c, alpha=0.25)
    ax_hi.set_ylim(HIGH_MIN, HIGH_MAX)
    ax_hi.set_yticks([10000, 25000, 40000])
    ax_lo.set_ylim(0, LOW_MAX)
    ax_lo.set_yticks([0, 2500, 5000])
    ax_lo.set_xticks([0, 5, 10, 15])
    ax_hi.spines["bottom"].set_visible(False)
    ax_lo.spines["top"].set_visible(False)
    ax_hi.tick_params(labelbottom=False)
    ax_lo.set_xlim(0, WINDOW_MS)
    ax_lo.set_xlabel("Time (ms)", fontsize=FS)
    for ax in (ax_hi, ax_lo):
        ax.tick_params(labelsize=FS)
        ax.grid(True, alpha=0.3, ls="--")
    # 轴断折线标记（左右两端各一对）
    ax_hi.plot([0, 1], [0, 0], transform=ax_hi.transAxes, **break_kw)
    ax_lo.plot([0, 1], [1, 1], transform=ax_lo.transAxes, **break_kw)
    if active:
        ax_hi.legend(loc="upper left", fontsize=FS * 0.8, ncol=1, framealpha=0.85)
    fig.text(0.005, 0.5, "Queue (KB)", va="center", rotation="vertical", fontsize=FS)
    fig.subplots_adjust(left=0.19, right=0.985, top=0.96, bottom=0.12, hspace=0.16)
    out = f"{OUT_DIR}/{name}.pdf"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    tops = ", ".join(f"{node_role(k[0])}p{k[1]}:{sum(q)/len(q):.0f}K" for k, _, q in active[:4])
    print(f"{name}: {len(active)} queues -> {out}\n   top: {tops}")
