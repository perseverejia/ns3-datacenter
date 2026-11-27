#!/usr/bin/env python3
"""解析 dump 日志中接收方 DCI（node=22）的 [DCIEXT_STATS] 序列，绘制 4 面板图：
  1) R_avbl 演化（含 dipBw 上限线）
  2) RTT：avg/max/min + base + rttT 目标线 + [rttT-sigma, rttT+sigma] 目标区间带
  3) ackRate 与 txRate
  4) 状态机分支色带
并在终端输出状态转换序列。
用法: python3 plot_dciext_stats.py [dump_log] [node_id]
"""
import re
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

LOG = sys.argv[1] if len(sys.argv) > 1 else \
    "/home/gj/ns3/simulator/ns-3.39/examples/CrossDC-Algos/results/dump/algo_cc16_load30pct.log"
NODE = int(sys.argv[2]) if len(sys.argv) > 2 else 22
OUT = "/home/gj/ns3/dciext_stats_node%d.png" % NODE

DT_US = 10.0     # DCIEXT_DT_US（config）
SIGMA_US = 6.0   # DCIEXT_SIGMA_US
DIP_BW_G = 100.0 # DCIEXT_DIP_BW_G

pat = re.compile(
    r"\[DCIEXT_STATS\] (\d+) node=%d dip=\S+ N=\d+ txRate=([\d.e++-]+)G ackRate=([\d.e++-]+)G "
    r"rtt=([\d.e+-]+)us min=([\d.e+-]+)us max=([\d.e+-]+)us base=([\d.e+-]+)us "
    r"rttT=([\d.e+-]+)us samples=(\d+) branch=([A-Z_]+) R_avbl=([\d.e+-]+)G" % NODE)

rows = []
with open(LOG, errors="replace") as f:
    for line in f:
        m = pat.search(line)
        if not m:
            continue
        ts = int(m.group(1)) / 1e6  # ns -> ms
        tx, ack = float(m.group(2)), float(m.group(3))
        rtt, rmin, rmax = float(m.group(4)), float(m.group(5)), float(m.group(6))
        base, rttT = float(m.group(7)), float(m.group(8))
        branch, ravbl = m.group(10), float(m.group(11))
        rows.append((ts, tx, ack, rtt, rmin, rmax, base, rttT, samples := int(m.group(9)), branch, ravbl))

rows.sort(key=lambda r: r[0])
t = [r[0] for r in rows]
ravbl = [r[10] for r in rows]
ack = [r[2] for r in rows]
tx = [r[1] for r in rows]
rtt = [max(r[3], 0.0) for r in rows]
rmin = [max(r[4], 0.0) for r in rows]
rmax = [r[5] for r in rows]
base = [r[6] for r in rows]
rttT = [r[7] for r in rows]
br = [r[9] for r in rows]

# ---------- 状态转换序列（合并连续相同分支） ----------
BR_ORDER = ["FIRST_ACK", "WAIT", "NO_SAMPLE", "PROBE", "PROBE_SKIP", "STEADY",
            "STEADY_ACK0", "STEADY_HOLD", "CONGESTED", "HOLD", "STALL_HOLD"]
seg = []
for ts, b in zip(t, br):
    if seg and seg[-1][1] == b:
        seg[-1][2] = ts
    else:
        seg.append([ts, b, ts])
print("=== 接收方 node=%d 状态转换序列（合并连续段，T=400us/周期，共 %d 个统计周期）===" % (NODE, len(rows)))
for st, b, en in seg:
    print(f"  {st:8.2f} - {en:8.2f} ms  {b}")
print("\n=== 分支计数 ===")
from collections import Counter
for b, c in Counter(br).most_common():
    print(f"  {b:<12} {c}")

# ---------- 4 面板绘图 ----------
fig, axes = plt.subplots(4, 1, figsize=(12, 13), sharex=True,
                         gridspec_kw={"height_ratios": [1.2, 1.2, 1.2, 0.5]})
ax1, ax2, ax3, ax4 = axes
fs = 13

# P1: R_avbl
ax1.plot(t, ravbl, "-o", color="tab:red", ms=3.5, lw=1.6, label="R_avbl")
ax1.axhline(DIP_BW_G, color="gray", ls="--", lw=1.2, alpha=0.8)
ax1.text(t[0], DIP_BW_G + 2, f"dipBw {DIP_BW_G:g}G", color="gray", fontsize=fs)
ax1.set_ylabel("R_avbl (Gbps)", fontsize=fs)
ax1.set_ylim(0, DIP_BW_G * 1.15)
ax1.legend(loc="lower right", fontsize=fs)
ax1.grid(True, alpha=0.3, ls="--")
ax1.set_title("Receiver DCI (SW%d) state evolution, T=400us, Dt=%.0fus, sigma=%.0fus" % (NODE, DT_US, SIGMA_US), fontsize=fs)

# P2: RTT
lo = [max(x - SIGMA_US, 0) for x in rttT]
hi = [x + SIGMA_US for x in rttT]
ax2.fill_between(t, lo, hi, step="mid", color="tab:green", alpha=0.15, label="target [rttT-σ, rttT+σ]")
ax2.plot(t, rmax, color="tab:orange", lw=1.0, alpha=0.7, label="rtt max")
ax2.plot(t, rmin, color="tab:blue", lw=1.0, alpha=0.7, label="rtt min")
ax2.plot(t, rtt, "-o", color="tab:purple", ms=3.5, lw=1.6, label="rtt avg")
ax2.plot(t, base, "-s", color="tab:cyan", ms=3, lw=1.2, alpha=0.8, label="rtt base")
ax2.plot(t, rttT, "--", color="tab:green", lw=1.4, alpha=0.9, label="rttT = base + Dt")
ax2.set_ylabel("RTT (us)", fontsize=fs)
ax2.legend(loc="upper right", fontsize=10, ncol=3)
ax2.grid(True, alpha=0.3, ls="--")

# P3: rates
ax3.plot(t, tx, "-o", color="tab:blue", ms=3.5, lw=1.6, label="txRate")
ax3.plot(t, ack, "-o", color="tab:orange", ms=3.5, lw=1.6, label="ackRate")
ax3.set_ylabel("Rate (Gbps)", fontsize=fs)
ax3.legend(loc="upper right", fontsize=fs)
ax3.grid(True, alpha=0.3, ls="--")

# P4: branch 色带
cmap = plt.get_cmap("tab10")
br_idx = {b: i for i, b in enumerate(BR_ORDER)}
y = [br_idx.get(b, len(BR_ORDER)) for b in br]
for b, i in br_idx.items():
    mask = [1 if yy == i else 0 for yy in y]
    if any(mask):
        ax4.fill_between(t, i - 0.42, i + 0.42, where=mask, step="mid",
                         color=cmap(i % 10), alpha=0.85)
ax4.set_yticks(range(len(BR_ORDER)))
ax4.set_yticklabels(BR_ORDER, fontsize=9)
ax4.set_ylim(-0.6, len(BR_ORDER) - 0.4)
ax4.set_xlabel("Time (ms)", fontsize=fs)
ax4.set_ylabel("branch", fontsize=fs)
ax4.grid(True, alpha=0.3, ls="--")

axes[-1].set_xlim(0, max(t) + 1)
fig.tight_layout()
fig.savefig(OUT, dpi=110, bbox_inches="tight")
print("\nSaved: %s" % OUT)
