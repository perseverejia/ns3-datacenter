#!/usr/bin/env python3
"""2DC (topology-2DC) query-flow-10 x DCIEXT (Dt,sigma) 15 组扫描吞吐量汇总
口径：
- 跨域吞吐 = 10 条 query 流总字节*8 / 跨域窗口(首启动->末完成) = WAN 链路平均速率
- 流速率avg = 各跨域流 size*8/fct 的均值
- 域内吞吐 = 全部完成域内流总字节*8 / 域内窗口(首启动->末完成)
- 统一吞吐(等比放大口径): 域内总字节等比放大至与跨域总字节相同
  (k=C/I，速率不变、域内窗口同步扩大 k 倍)，总有效吞吐 = 2C*8 / max(W_cross, W_intra*k)
fct 全量 9 列(0-based): sip dip sport dport size start fct(ns) standalone(ns) is_cross
"""
import os
import glob
import numpy as np

BASE = "/home/gj/ns3/simulator/ns-3.39/examples/CrossDC-Algos/results/big-simulator/2dc_dciext_sweep"
WAN_BPS = 100e9


def load(fct_path):
    cross, intra = [], []
    with open(fct_path, errors="replace") as f:
        for line in f:
            p = line.split()
            if len(p) < 9:
                continue
            try:
                size, start, fct, ic = int(p[4]), int(p[5]), int(p[6]), int(p[8])
            except ValueError:
                continue
            (cross if ic == 1 else intra).append((size, start, fct))
    return cross, intra


def window(flows):
    st = min(s for _, s, _ in flows)
    en = max(s + f for _, s, f in flows)
    return en - st


hdr = (f"{'Dt':>4}{'sigma':>6}{'跨域吞吐':>10}{'WAN%':>8}{'流速率avg':>10}{'流速率min':>10}"
       f"{'域内吞吐':>10}{'域内窗口':>10}{'统一吞吐':>10}")
print(hdr)
for d in sorted(glob.glob(os.path.join(BASE, "Dt*_sg*")),
                key=lambda p: tuple(int(x) for x in os.path.basename(p)[2:].split("_sg"))):
    name = os.path.basename(d)
    dt, sg = name[2:].split("_sg")
    fct_f = glob.glob(os.path.join(d, "fct_*.txt"))
    if not fct_f:
        print(f"{dt:>4}{sg:>6}  [数据不全，跳过]")
        continue
    cross, intra = load(fct_f[0])
    if not cross:
        print(f"{dt:>4}{sg:>6}  [无跨域流，跳过]")
        continue
    C = sum(sz for sz, _, _ in cross)
    Wc = window(cross)
    thr_cross = C * 8 / Wc  # bit/ns = Gbps
    per_flow = np.array([sz * 8 / fct for sz, _, fct in cross])
    I = sum(sz for sz, _, _ in intra)
    Wi = window(intra)
    thr_intra = I * 8 / Wi
    k = C / I
    W_uni = max(Wc, Wi * k)
    thr_uni = 2 * C * 8 / W_uni
    print(f"{dt:>4}{sg:>6}{thr_cross:>9.2f}G{thr_cross * 100 / (WAN_BPS / 1e9):>7.1f}%"
          f"{per_flow.mean():>9.2f}G{per_flow.min():>9.2f}G"
          f"{thr_intra:>9.2f}G{Wi / 1e6:>9.2f}ms{thr_uni:>9.2f}G")
print("\n口径说明: 跨域吞吐=10条query流(20MBx10)总字节/窗口(首启动->末完成)=WAN链路平均速率;"
      "\n          域内吞吐=全部完成域内流总字节/窗口; 统一吞吐按等比放大口径"
      "(域内字节放大到与跨域相同200MB,窗口同比扩大,速率不变)计算对称负载总有效吞吐;"
      "\n          WAN=100Gbps; QUERY_AUTO_STOP下域内完成数随停止时刻浮动,域内吞吐仅参考")
