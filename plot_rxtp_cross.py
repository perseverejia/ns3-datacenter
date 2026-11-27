#!/usr/bin/env python3
"""1c4i 场景（DCQCN）：跨域流（0->4, 300MB）接收吞吐量随时间变化。
数据源：dump 日志 [FLOW TP]（即 results/plots Receive Throughput 图的数据源）。
样式：FS=36、图例 28.8、figsize 3:2；含接入容量水平虚线 + 公平份额阶梯虚线 +
域内流启动时刻竖虚线（10ms 2 条 / 20ms 2 条）。
"""
import re
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

LOG = "/home/gj/ns3/simulator/ns-3.39/examples/CrossDC-Algos/results/dump/algo_cc1_1c4i.log"
OUT_DIR = "/home/gj/ns3/simulator/ns-3.39/examples/CrossDC-Algos/results/evaluation/txrate"
CROSS = (0, 4, 20031)  # (src, dst, dport)
CAP_G = 100.0
FS = 36

pat = re.compile(
    r"\[FLOW TP\] Src (\d+) Dst (\d+) pg (\d+) sport (\d+) dport (\d+) "
    r"throughput ([\d.e+\-]+) time ([\d.e+\-]+)")

times, rates = [], []
with open(LOG, errors="replace") as f:
    for line in f:
        m = pat.search(line)
        if not m:
            continue
        if (int(m.group(1)), int(m.group(2)), int(m.group(5))) != CROSS:
            continue
        times.append(float(m.group(7)) * 1000)
        rates.append(float(m.group(6)) / 1e9)

assert times, "no [FLOW TP] samples for cross flow"
t_end = max(times) + 3.0

fig, ax = plt.subplots(figsize=(12, 8))  # 3:2
ax.plot(times, rates, color="red", lw=2, label="F0 Cross-DC 0-4 (300MB)", alpha=0.9)

# 接入总容量 + 公平份额阶梯（dst=4 接入链路 100G，活跃流 1/3/5）
ax.axhline(y=CAP_G, color="gray", ls="--", lw=2, alpha=0.6, label="Access capacity 100G")
seg_t = [0, 10, 20, t_end]
seg_v = [CAP_G / 1, CAP_G / 3, CAP_G / 5]
ax.plot([seg_t[0], seg_t[1]], [seg_v[0]] * 2, color="blue", ls="--", lw=2, alpha=0.7)
ax.plot([seg_t[1], seg_t[2]], [seg_v[1]] * 2, color="blue", ls="--", lw=2, alpha=0.7)
ax.plot([seg_t[2], seg_t[3]], [seg_v[2]] * 2, color="blue", ls="--", lw=2, alpha=0.7,
        label="Fair share (1/3/5 flows)")

# 域内流启动竖虚线
for t0, lbl in [(10, "2 intra start @10ms"), (20, "2 intra start @20ms")]:
    ax.axvline(x=t0, color="green", ls=":", lw=1.5, alpha=0.6)
ax.text(10, 104, "@10ms", color="green", fontsize=FS * 0.8, ha="center", va="bottom")
ax.text(20, 104, "@20ms", color="green", fontsize=FS * 0.8, ha="center", va="bottom")

ax.set_xlim(0, t_end)
ax.set_ylim(0, 115)
ax.set_xlabel("Time (ms)", fontsize=FS)
ax.set_ylabel("Receive Throughput (Gbps)", fontsize=FS)
ax.tick_params(labelsize=FS)
ax.grid(True, alpha=0.3, ls="--")
ax.legend(loc="center right", fontsize=FS * 0.8, framealpha=0.85)
fig.tight_layout()

import os
os.makedirs(OUT_DIR, exist_ok=True)
out = f"{OUT_DIR}/DCQCN.pdf"
fig.savefig(out, bbox_inches="tight")
plt.close(fig)
avg = sum(rates) / len(rates)
print(f"cross flow: {len(times)} samples, t=[{times[0]:.2f},{times[-1]:.2f}]ms, "
      f"avg={avg:.1f}Gbps, max={max(rates):.1f}Gbps, min={min(rates):.1f}Gbps -> {out}")
