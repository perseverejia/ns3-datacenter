#!/usr/bin/env python3
"""multiDC 场景 TXRATE 图：按流量文件定义逐流提取 dump 中的 [TX RATE]。
用法：python3 plot_txrate_multi.py <dump.log> <query-flow.txt> <OUT.pdf> [capacity_Gbps]
multiDC 拓扑编址：node → 11.(node//4).0.(node%4+1)（DC_A=11.0.x，DC_B=11.1.x，DC_C=11.2.x）。
样式：FS=36、图例 28.8、figsize 3:2；接入容量 + 公平份额虚线；跨域/域内图例标注。
"""
import re
import sys
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

log, flow_file, out_pdf = sys.argv[1], sys.argv[2], sys.argv[3]
cap = float(sys.argv[4]) if len(sys.argv) > 4 else 100.0
FS = 36
COLORS = ["red", "blue", "green", "orange", "purple", "cyan"]


def node_ip(node):
    dc, h = node // 4, node % 4 + 1
    return (11 << 24) | (dc << 16) | h


def is_cross(src, dst):
    return src // 4 != dst // 4


lines = open(flow_file).read().strip().split("\n")
n = int(lines[0].strip())
flows = []
for ln in lines[1:1 + n]:
    p = ln.split()
    flows.append((int(p[0]), int(p[1]), int(p[3]), int(p[4]), float(p[5])))

pat = re.compile(
    r"\[TX RATE\] Host (\d+) sip (\d+) dip (\d+) sport (\d+) dport (\d+) "
    r"pg (\d+) txRate ([\d.]+)bps(?: rt [\d.]+bps)? t (\d+)ns")

sip_map = {node_ip(f[0]): i for i, f in enumerate(flows)}  # 每源一条流
data = {i: {"t": [], "r": []} for i in range(n)}
text = open(log, errors="replace").read()
for m in pat.finditer(text):
    idx = sip_map.get(int(m.group(2)))
    if idx is None:
        continue
    data[idx]["t"].append(int(m.group(8)) / 1e6)
    data[idx]["r"].append(float(m.group(7)) / 1e9)

fig, ax = plt.subplots(figsize=(12, 8))  # 3:2
t_end = max(max(d["t"]) for d in data.values()) + 3.0
for i, (src, dst, dport, size, start) in enumerate(flows):
    d = data[i]
    kind = "Cross-DC" if is_cross(src, dst) else "Intra"
    lbl = f"F{i} {kind} {src}-{dst} ({size / 1e6:.0f}MB)"
    ax.plot(d["t"], d["r"], color=COLORS[i % len(COLORS)], lw=2, label=lbl, alpha=0.85)
    print(f"{lbl}: n={len(d['r'])} t=[{d['t'][0]:.2f},{d['t'][-1]:.2f}]ms "
          f"avg={sum(d['r'])/len(d['r']):.1f}G max={max(d['r']):.1f}G")

ax.axhline(y=cap, color="gray", ls="--", lw=2, alpha=0.6, label=f"Access capacity {cap:g}G")
ax.axhline(y=cap / n, color="navy", ls="--", lw=2, alpha=0.7,
           label=f"Fair share {cap / n:g}G ({n} flows)")

ax.set_xlim(0, t_end)
ax.set_ylim(0, cap * 1.15)
ax.set_xlabel("Time (ms)", fontsize=FS)
ax.set_ylabel("TX Rate (Gbps)", fontsize=FS)
ax.tick_params(labelsize=FS)
ax.grid(True, alpha=0.3, ls="--")
ax.legend(loc="center right", fontsize=FS * 0.8, framealpha=0.85)
fig.tight_layout()

os.makedirs(os.path.dirname(out_pdf), exist_ok=True)
fig.savefig(out_pdf, bbox_inches="tight")
plt.close(fig)
print(f"-> {out_pdf}")
