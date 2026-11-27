#!/usr/bin/env python3
"""发送方-接收方闭环对齐图：验证 40G 稳态极限环。
面板：发送方 R_snd（FB 结算）、发送方收到的 rAvbl、接收方当前 R_avbl、压制事件竖线。
"""
import re
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

LOG = "/home/gj/ns3/simulator/ns-3.39/examples/CrossDC-Algos/results/dump/algo_cc16_load30pct.log"

fb = []   # (ts_ms, R_snd, rAvbl)
cnp = []  # ts_ms
rcv = []  # (ts_ms, R_avbl)

fbp = re.compile(r"\[DCIEXT_FB\] (\d+) node=21 dip=\S+ rAvbl=([\d.]+)G R_snd=([\d.]+)G")
for line in open(LOG, errors="replace"):
    if "node=21" in line:
        m = fbp.search(line)
        if m:
            fb.append((int(m.group(1)) / 1e6, float(m.group(3)), float(m.group(2))))
        elif "type=OVERLOAD" in line:
            m2 = re.search(r"\[DCIEXT_CNP\] (\d+) node=21", line)
            if m2:
                cnp.append(int(m2.group(1)) / 1e6)
    elif "node=22" in line and "DCIEXT_STATS" in line:
        m3 = re.search(r"\[DCIEXT_STATS\] (\d+) node=22.*R_avbl=([\d.]+)G", line)
        if m3:
            rcv.append((int(m3.group(1)) / 1e6, float(m3.group(2))))

fb.sort()
rcv.sort()
tf = [x[0] for x in fb]
rsnd = [x[1] for x in fb]
srav = [x[2] for x in fb]
tr = [x[0] for x in rcv]
rrav = [x[1] for x in rcv]

fig, ax = plt.subplots(figsize=(13, 6))
ax.plot(tr, rrav, "-", color="tab:green", lw=1.2, alpha=0.6, label="receiver R_avbl (current)")
ax.plot(tf, srav, "-o", color="tab:orange", ms=3.5, lw=1.4, label="sender-received rAvbl (=receiver value 5ms ago)")
ax.plot(tf, [0.9 * x for x in srav], "--", color="tab:red", lw=1.0, alpha=0.8, label="0.9 x received rAvbl (压制线)")
ax.plot(tf, rsnd, "-o", color="tab:blue", ms=3.5, lw=1.8, label="R_snd (sender actual rate)")
for tc in cnp:
    ax.axvline(tc, color="tab:red", lw=0.6, alpha=0.35)
ax.plot([], [], "|", color="tab:red", label="OVERLOAD CNP (29 events)")
ax.set_xlabel("Time (ms)")
ax.set_ylabel("Rate (Gbps)")
ax.set_xlim(5, 50)
ax.set_ylim(0, 105)
ax.legend(loc="upper right", fontsize=10)
ax.grid(True, alpha=0.3, ls="--")
ax.set_title("DCIEXT sender-receiver feedback loop: 40G limit cycle")
fig.tight_layout()
OUT = "/home/gj/ns3/dciext_limit_cycle.png"
fig.savefig(OUT, dpi=110, bbox_inches="tight")
print("Saved:", OUT)

# 压制事件时刻
print("OVERLOAD ts(ms):", ["%.1f" % t for t in sorted(cnp)])
