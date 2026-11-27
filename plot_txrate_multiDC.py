#!/usr/bin/env python3
"""multiDC 1跨1内场景（DCIEXT）：两条 query 流的 TXRATE 随时间变化。
流量：跨域 0→4 (300MB, sip=11.0.0.1) + 域内 6→4 (300MB, sip=11.1.0.3)，同时 0ms 启动。
multiDC 拓扑按 DC 分段编址：DC_A=11.0.x.x，DC_B=11.1.x.x（node4→11.1.0.1，node6→11.1.0.3）。
数据源：dump 日志 [TX RATE]（发送端周期速率打点）。
样式：FS=36、图例 28.8、figsize 3:2；含接入容量水平虚线 + 公平份额虚线（2 流共享 dst=4）。
"""
import re
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

LOG = "/home/gj/ns3/simulator/ns-3.39/examples/CrossDC-Algos/results/dump/algo_cc16_multiDC.log"
OUT_DIR = "/home/gj/ns3/simulator/ns-3.39/examples/CrossDC-Algos/results/evaluation/txrate"
SIP_CROSS = (11 << 24) | 1              # Host 0 = 11.0.0.1 (DC_A)
SIP_INTRA = (11 << 24) | (1 << 16) | 3  # Host 6 = 11.1.0.3 (DC_B)
CAP_G = 100.0
FS = 36

pat = re.compile(
    r"\[TX RATE\] Host (\d+) sip (\d+) dip (\d+) sport (\d+) dport (\d+) "
    r"pg (\d+) txRate ([\d.]+)bps(?: rt [\d.]+bps)? t (\d+)ns")

data = {}
with open(LOG, errors="replace") as f:
    text = f.read()
for m in pat.finditer(text):
        sip = int(m.group(2))
        if sip == SIP_CROSS:
            key = "cross"
        elif sip == SIP_INTRA:
            key = "intra"
        else:
            continue
        data.setdefault(key, {"t": [], "r": []})
        data[key]["t"].append(int(m.group(8)) / 1e6)
        data[key]["r"].append(float(m.group(7)) / 1e9)

assert "cross" in data and "intra" in data, f"missing flows: {list(data)}"

t_end = max(max(d["t"]) for d in data.values()) + 3.0
fig, ax = plt.subplots(figsize=(12, 8))  # 3:2
series = [("cross", "red", "F0 Cross-DC 0-4 (300MB)"),
          ("intra", "blue", "F1 Intra 6-4 (300MB)")]
for key, color, lbl in series:
    d = data[key]
    ax.plot(d["t"], d["r"], color=color, lw=2, label=lbl, alpha=0.85)

ax.axhline(y=CAP_G, color="gray", ls="--", lw=2, alpha=0.6, label="Access capacity 100G")
ax.axhline(y=CAP_G / 2, color="navy", ls="--", lw=2, alpha=0.7, label="Fair share 50G (2 flows)")

ax.set_xlim(0, t_end)
ax.set_ylim(0, 115)
ax.set_xlabel("Time (ms)", fontsize=FS)
ax.set_ylabel("TX Rate (Gbps)", fontsize=FS)
ax.tick_params(labelsize=FS)
ax.grid(True, alpha=0.3, ls="--")
ax.legend(loc="center right", fontsize=FS * 0.8, framealpha=0.85)
fig.tight_layout()

os.makedirs(OUT_DIR, exist_ok=True)
out = f"{OUT_DIR}/DCIEXT.pdf"
fig.savefig(out, bbox_inches="tight")
plt.close(fig)
for key, color, lbl in series:
    d = data[key]
    r = d["r"]
    print(f"{lbl}: {len(r)} samples, t=[{d['t'][0]:.2f},{d['t'][-1]:.2f}]ms, "
          f"avg={sum(r)/len(r):.1f}Gbps, max={max(r):.1f}Gbps")
print(f"-> {out}")
