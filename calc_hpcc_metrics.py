#!/usr/bin/env python3
"""2DC HPCC 指标计算：跨域/域内 FCT avg/P99、域内完成数、混合 avg（前800域内+全部跨域）、
瓶颈队列 avg/max（analysis rank1）、PFC 触发次数（pfc type==2）。
用法：python3 calc_hpcc_metrics.py <fct全量> <pfc> <analysis> <场景名>
"""
import re
import sys

fct_path, pfc_path, ana_path, name = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]

rows = []
for line in open(fct_path, errors="replace"):
    p = line.split()
    if len(p) < 9:
        continue
    rows.append((int(p[5]), int(p[6]), int(p[8])))  # start_ns, fct_ns, is_cross

cross = [f for s, f, c in rows if c == 1]
intra = [f for s, f, c in rows if c == 0]
# 混合 avg：按完成序（start+fct）排序取前 800 条域内 + 全部跨域
intra_cmp = sorted(((s + f, f) for s, f, c in rows if c == 0))
mix_intra = [f for _, f in intra_cmp[:800]]
mix = mix_intra + cross


def avg(v):
    return sum(v) / len(v) / 1e6


def p99(v):
    v = sorted(v)
    k = 0.99 * (len(v) - 1)
    lo, hi = int(k), min(int(k) + 1, len(v) - 1)
    return (v[lo] + (v[hi] - v[lo]) * (k - lo)) / 1e6


n_pfc = sum(1 for line in open(pfc_path, errors="replace")
            if len(line.split()) >= 5 and line.split()[4] == "2")

# 瓶颈队列 rank1（analysis 文件 Congestion Point Detection 表第一行）
bneck = ""
for line in open(ana_path, errors="replace"):
    m = re.match(r"\s*1\s+SW(\d+)\s+(\d+)\s+([\d.]+)\s+KB\s+([\d.]+)\s+KB", line)
    if m:
        bneck = f"SW{m.group(1)}p{m.group(2)} avg={m.group(3)}KB max={m.group(4)}KB"
        break

print(f"===== {name} =====")
print(f"跨域完成数: {len(cross)}  跨域 avg: {avg(cross):.3f} ms  跨域 P99: {p99(cross):.3f} ms")
print(f"域内完成数: {len(intra)}  域内 avg: {avg(intra):.4f} ms  域内 P99: {p99(intra):.4f} ms")
print(f"混合 avg (前{min(800, len(mix_intra))}域内+全部跨域, n={len(mix)}): {avg(mix):.4f} ms")
print(f"瓶颈队列: {bneck}")
print(f"PFC 触发次数 (type==2 发送 PAUSE): {n_pfc}")
