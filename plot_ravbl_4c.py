#!/usr/bin/env python3
"""4 跨域场景 R_avbl 反馈 vs 实际发送速率对照图。
上：发送方实际收到的反馈 rAvbl（[DCIEXT_FB]，恒 ≈100G）vs 公平份额 25G（从未出现）。
下：四流 TXRATE 叠加 + 总和——脉冲轮转，总和均值仅 ~20G。
数据源：algo_cc16_multiDC_4c.log。
"""
import re
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

LOG = "/home/gj/ns3/simulator/ns-3.39/examples/CrossDC-Algos/results/dump/algo_cc16_multiDC_4c.log"
OUT = "/home/gj/ns3/simulator/ns-3.39/examples/CrossDC-Algos/results/evaluation/txrate/4CROSS-RAVBL.pdf"
FS = 36
CAP = 100.0
N = 4
COLORS = ["red", "blue", "green", "orange"]

text = open(LOG, errors="replace").read()

fb = re.compile(r"\[DCIEXT_FB\] (\d+) node=\d+ dip=0x[0-9a-f]+ rAvbl=([\d.]+)G R_snd=([\d.]+)G")
ft, fr, fsnd = [], [], []
for m in fb.finditer(text):
    ft.append(int(m.group(1)) / 1e6)
    fr.append(float(m.group(2)))
    fsnd.append(float(m.group(3)))

pat = re.compile(
    r"\[TX RATE\] Host \d+ sip (\d+) dip \d+ sport \d+ dport \d+ pg \d+ "
    r"txRate ([\d.]+)bps(?: rt [\d.]+bps)? t (\d+)ns")
SIPS = [(11 << 24) | (i + 1) for i in range(N)]  # host0-3: 11.0.0.1-4
series = {i: {"t": [], "r": []} for i in range(N)}
for m in pat.finditer(text):
    sip = int(m.group(1))
    if sip in SIPS:
        i = SIPS.index(sip)
        series[i]["t"].append(int(m.group(3)) / 1e6)
        series[i]["r"].append(float(m.group(2)) / 1e9)

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8), sharex=True,
                               gridspec_kw={"height_ratios": [1, 1.4]})
# 上：反馈 rAvbl
ax1.plot(ft, fr, color="tab:blue", lw=2.5, label="Feedback rAvbl (received by sender)")
ax1.axhline(y=CAP / N, color="red", ls="--", lw=2, alpha=0.8, label=f"Fair share {CAP / N:g}G (never sent)")
ax1.axhline(y=CAP, color="gray", ls="--", lw=1.5, alpha=0.6, label=f"Capacity {CAP:g}G")
ax1.set_ylim(0, 115)
ax1.set_ylabel("rAvbl (Gbps)", fontsize=FS)
ax1.legend(loc="center right", fontsize=FS * 0.55, framealpha=0.85)
ax1.grid(True, alpha=0.3, ls="--")
ax1.tick_params(labelsize=FS * 0.8)

# 下：四流 TXRATE + 总和
sum_t, sum_r = [], []
for i in range(N):
    d = series[i]
    ax2.plot(d["t"], d["r"], color=COLORS[i], lw=1.2, alpha=0.5,
             label=f"F{i} 0-{i + 1}-4" if False else None)
# 求和（按 100us 网格对齐）
import numpy as np
grid = np.arange(0, 480, 0.1)
tot = np.zeros_like(grid)
for i in range(N):
    tot += np.interp(grid, series[i]["t"], series[i]["r"], left=0, right=0)
ax2.plot(grid, tot, color="k", lw=1.8, label="Sum of 4 flows")
ax2.axhline(y=CAP, color="gray", ls="--", lw=1.5, alpha=0.6)
ax2.axhline(y=CAP / N, color="red", ls="--", lw=1.5, alpha=0.6)
ax2.set_ylim(0, 115)
ax2.set_xlim(0, 480)
ax2.set_xlabel("Time (ms)", fontsize=FS)
ax2.set_ylabel("TX Rate (Gbps)", fontsize=FS)
ax2.legend(loc="upper right", fontsize=FS * 0.55, framealpha=0.85)
ax2.grid(True, alpha=0.3, ls="--")
ax2.tick_params(labelsize=FS * 0.8)

fig.subplots_adjust(left=0.09, right=0.985, top=0.97, bottom=0.09, hspace=0.12)
fig.savefig(OUT, bbox_inches="tight")
plt.close(fig)
print(f"FB rAvbl: n={len(fr)} range=[{min(fr):.1f},{max(fr):.1f}]G mean={sum(fr)/len(fr):.2f}G")
print(f"sum TX mean={tot[tot > 0].mean():.1f}G -> {OUT}")
