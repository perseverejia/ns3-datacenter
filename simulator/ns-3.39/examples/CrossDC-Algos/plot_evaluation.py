#!/usr/bin/env python3
"""
DCIEXT evaluation figure generator.

内容与 run_single_workload_algo.py 的 workload 图一致，但按论文图规格裁剪：
  - 上图：query flow 接收吞吐量（图例 Intra-DC Flow / Inter-DC Flow），
          y 轴 0~50 Gbps，标注 20G / 40G 参考线
  - 下图：仅 SW14 Port1（接收侧 DCI 网关）队列长度（图例 Bottleneck），
          不画 qRef 参考线
  - 两图共用 x 轴，只截取前 40ms，无任何标题
  - 输出 PDF 到 results/evaluation/

用法：
    python3 plot_evaluation.py                  # 默认画 DCIEXT (cc16)
    python3 plot_evaluation.py --log algo_cc16_load0pct.log --out-name dciext
"""

import argparse
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

CROSSDC_ALGOS_DIR = os.path.dirname(os.path.abspath(__file__))
NS3_DIR = os.path.dirname(os.path.dirname(CROSSDC_ALGOS_DIR))
RESULTS_DIR = os.path.join(CROSSDC_ALGOS_DIR, "results")
DUMP_DIR = os.path.join(RESULTS_DIR, "dump")
FCT_DIR = os.path.join(RESULTS_DIR, "fct")
EVAL_DIR = os.path.join(RESULTS_DIR, "evaluation")
CONFIG_FILE = os.path.join(CROSSDC_ALGOS_DIR, "config/workload/config-workload.txt")

FLOW_TP_RE = re.compile(
    r"\[FLOW TP\] Src (\d+) Dst (\d+) pg (\d+) sport (\d+) dport (\d+) "
    r"throughput ([\d.e+\-]+) time ([\d.e+\-]+)")


def read_config_value(content, key, default=""):
    m = re.search(rf"^\s*{key}\s+(\S+)\s*$", content, re.M)
    return m.group(1) if m else default


def resolve_ns3_path(p):
    if not p:
        return p
    if os.path.isabs(p):
        return p
    return os.path.join(NS3_DIR, p)


def load_query_flow_keys(query_flow_file):
    """返回 {(src, dst, dport)}，与 run_single_workload_algo.py 口径一致。"""
    keys = set()
    path = resolve_ns3_path(query_flow_file)
    if not os.path.exists(path):
        print(f"Warning: query flow file not found: {path}")
        return keys
    first = True
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if first:
                first = False
                if len(parts) == 1:  # 首行流数字段
                    continue
            if len(parts) < 4:
                continue
            try:
                keys.add((int(parts[0]), int(parts[1]), int(parts[3])))
            except ValueError:
                continue
    return keys


def load_query_flow_order(query_flow_file):
    """按文件顺序返回 [(src, dst, dport), ...]，用于 perflow 图的 F0/F1/... 编号。"""
    order = []
    path = resolve_ns3_path(query_flow_file)
    if not os.path.exists(path):
        print(f"Warning: query flow file not found: {path}")
        return order
    first = True
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if first:
                first = False
                if len(parts) == 1:  # 首行流数字段
                    continue
            if len(parts) < 4:
                continue
            try:
                order.append((int(parts[0]), int(parts[1]), int(parts[3])))
            except ValueError:
                continue
    return order


def plot_txrate_perflow(flow_tp, flow_order, t_max, out_pdf, fs=24, access_gbps=100.0):
    """每条流独立颜色的 TX-rate 图：图例 F0/F1/...，接入容量与公平份额两条虚线。"""
    plt.rcParams["font.family"] = "DejaVu Sans"
    plt.rcParams["axes.unicode_minus"] = False
    fig, ax = plt.subplots(figsize=(8, 6))
    colors = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    n = len(flow_order)
    fair = access_gbps / n if n else 0.0  # 全部流共享接收端接入容量：max-min 公平份额
    for idx, key in enumerate(flow_order):
        d = flow_tp.get(key)
        if not d:
            print(f"Warning: flow {key} (F{idx}) has no TX-rate samples, skipped")
            continue
        ax.plot(d["times"], d["rates"], color=colors[idx % len(colors)],
                lw=1.8, label=f"F{idx}", alpha=0.9)
    # 参考线：接入总容量 + 公平份额（接入容量/流数）
    ax.axhline(y=access_gbps, color="gray", ls="--", lw=1.2, alpha=0.8)
    ax.text(0.5, access_gbps + 0.8, f"{access_gbps:g}G", color="gray", fontsize=fs, ha="left", va="bottom")
    if fair > 0:
        ax.axhline(y=fair, color="tab:orange", ls="--", lw=1.2, alpha=0.8)
        ax.text(0.5, fair + 0.8, f"Fair {fair:.1f}G", color="tab:orange",
                fontsize=fs, ha="left", va="bottom")
    ax.set_ylabel("TX Rate (Gbps)", fontsize=fs)
    ax.set_xlabel("Time (ms)", fontsize=fs)
    ax.set_xlim(0, t_max)
    ax.legend(loc="upper right", fontsize=fs, framealpha=0.9)
    ax.grid(True, alpha=0.3, linestyle="--")
    ax.tick_params(labelsize=fs)
    fig.tight_layout()
    fig.savefig(out_pdf, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved: {out_pdf} (fair share = {fair:.2f} Gbps over {n} flows)")


def load_cross_dc_map():
    """从 results/fct/query-flow-*.txt 提取 {(src,dst,dport): is_cross_dc}。"""
    cmap = {}
    if not os.path.isdir(FCT_DIR):
        return cmap
    for name in sorted(os.listdir(FCT_DIR)):
        if not name.startswith("query-flow-"):
            continue
        try:
            with open(os.path.join(FCT_DIR, name), "r", encoding="utf-8",
                      errors="replace") as f:
                for line in f:
                    if line.startswith("#"):
                        continue
                    parts = line.split()
                    if len(parts) >= 8:
                        cmap[(int(parts[0]), int(parts[1]), int(parts[3]))] = \
                            int(parts[7])
        except (ValueError, OSError):
            continue
    return cmap


def classify_cross_dc_by_topology(topology_file):
    """
    兜底分类：解析拓扑，去掉 WAN 链路（delay >= 1ms）后做连通分量，
    主机属于不同分量即跨域流。返回 {host: component_id}。
    """
    path = resolve_ns3_path(topology_file)
    if not os.path.exists(path):
        return {}
    parent = {}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        lines = [ln.strip() for ln in f if ln.strip()]
    if len(lines) < 2:
        return {}
    switches = set(int(x) for x in lines[1].split())
    for node in switches:
        parent.setdefault(node, node)
    for line in lines[2:]:
        parts = line.split()
        if len(parts) < 5:
            continue
        try:
            a, b = int(parts[0]), int(parts[1])
            delay = parts[3]
        except ValueError:
            continue
        parent.setdefault(a, a)
        parent.setdefault(b, b)
        # WAN 链路 delay 为 ms 级（如 5ms），DC 内部为 us 级（如 1.5us）
        if delay.endswith("ms") and not delay.endswith("us"):
            val = float(delay[:-2])
            if val >= 1.0:
                continue  # 跨 WAN，不并入同一 DC
        union(a, b)
    host_comp = {}
    for node in parent:
        if node not in switches:
            host_comp[node] = find(node)
    return host_comp


def parse_log(log_file, query_keys):
    """流式解析日志，返回 ({flow_key: {times,rates}}, {(sw,port): {times,queues}})。"""
    flow_tp = {}
    queue = {"times": [], "queues": []}
    if not os.path.exists(log_file):
        print(f"Error: log not found: {log_file}")
        sys.exit(1)
    with open(log_file, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            m = FLOW_TP_RE.search(line)
            if m:
                src, dst, dport = int(m.group(1)), int(m.group(2)), int(m.group(5))
                if query_keys and (src, dst, dport) not in query_keys:
                    continue
                key = (src, dst, dport)
                d = flow_tp.setdefault(key, {"times": [], "rates": []})
                d["times"].append(float(m.group(7)) * 1000)   # s -> ms
                d["rates"].append(float(m.group(6)) / 1e9)    # bps -> Gbps
                continue
            if "[DCQCN_QLEN]" in line:
                parts = line.split()
                # 防御 stdio 缓冲竞态导致的行拼接
                if len(parts) >= 5 and parts[2].isdigit() and parts[3].isdigit():
                    if int(parts[2]) == ARGS.sw and int(parts[3]) == ARGS.port:
                        queue["times"].append(float(parts[1]) / 1e9 * 1000)  # ns -> ms
                        queue["queues"].append(float(parts[4]) / 1024.0)     # B -> KB
    return flow_tp, queue


ARGS = None  # 由 main 填充（parse_log 中使用 sw/port 过滤）


def main():
    global ARGS
    parser = argparse.ArgumentParser(description="DCIEXT evaluation figure (PDF)")
    parser.add_argument("--log", default="algo_cc16_load0pct.log",
                        help="log file name under results/dump/ (default: DCIEXT cc16)")
    parser.add_argument("--time-ms", type=float, default=None,
                        help="time window in ms (default: auto to flow end in perflow "
                             "mode, 80 otherwise)")
    parser.add_argument("--sw", type=int, default=14, help="queue switch id (default: 14)")
    parser.add_argument("--port", type=int, default=1, help="queue port id (default: 1)")
    parser.add_argument("--out-name", default="dciext",
                        help="output pdf base name (default: dciext)")
    parser.add_argument("--query-flow", default=None,
                        help="override QUERY_FLOW_FILE from config; "
                             "'none' disables flow filtering (all [FLOW TP] streams kept)")
    parser.add_argument("--qymax", type=float, default=None,
                        help="queue y-axis max in KB (default: matplotlib auto, per-log)")
    parser.add_argument("--mode", choices=["full", "txrate", "perflow"], default="full",
                        help="full = throughput + queue panels; txrate = single panel, "
                             "all flow TX-rate curves on one axis; perflow = per-flow "
                             "colors with F0/F1/... legend and fair-share line")
    parser.add_argument("--ymax", type=float, default=50.0,
                        help="throughput y-axis max in Gbps (default: 50)")
    parser.add_argument("--access-gbps", type=float, default=100.0,
                        help="receiver access capacity in Gbps for perflow fair-share "
                             "lines (default: 100, testbed all-100G)")
    ARGS = parser.parse_args()

    with open(CONFIG_FILE, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()
    query_flow_file = read_config_value(content, "QUERY_FLOW_FILE", "")
    topology_file = read_config_value(content, "TOPOLOGY_FILE", "")
    if ARGS.query_flow == "none":
        query_keys = set()  # keep every [FLOW TP] stream found in the log
    else:
        if ARGS.query_flow:
            query_flow_file = ARGS.query_flow
        query_keys = load_query_flow_keys(query_flow_file)
    cross_dc_map = load_cross_dc_map()
    host_comp = classify_cross_dc_by_topology(topology_file)

    def is_cross_dc(key):
        if key in cross_dc_map:
            return cross_dc_map[key] == 1
        src, dst, _ = key
        if src in host_comp and dst in host_comp:
            return host_comp[src] != host_comp[dst]
        return None  # 无法分类

    log_file = os.path.join(DUMP_DIR, ARGS.log)
    flow_tp, queue = parse_log(log_file, query_keys)

    intra_flows, inter_flows = [], []
    for key in sorted(flow_tp):
        flag = is_cross_dc(key)
        if flag is True:
            inter_flows.append(key)
        elif flag is False:
            intra_flows.append(key)
        else:
            print(f"Warning: cannot classify flow {key}, skipped")
    print(f"Flows: {len(inter_flows)} inter-DC, {len(intra_flows)} intra-DC; "
          f"queue samples SW{ARGS.sw}p{ARGS.port}: {len(queue['times'])}")

    # 时间轴：显式 --time-ms 优先；perflow 默认画到全部流结束（最后采样 + 余量）
    if ARGS.time_ms is not None:
        t_max = ARGS.time_ms
    elif ARGS.mode == "perflow":
        last = 0.0
        for d in flow_tp.values():
            if d["times"]:
                last = max(last, d["times"][-1])
        t_max = last * 1.03 + 1.0
    else:
        t_max = 80.0

    plt.rcParams["font.family"] = "DejaVu Sans"
    plt.rcParams["axes.unicode_minus"] = False

    FS = 24  # 统一字号：刻度/轴标题/图例/参考线标注（16 × 1.5）

    if ARGS.mode == "perflow":
        flow_order = load_query_flow_order(query_flow_file)
        out_pdf = os.path.join(EVAL_DIR, f"{ARGS.out_name}.pdf")
        plot_txrate_perflow(flow_tp, flow_order, t_max, out_pdf, fs=FS,
                            access_gbps=ARGS.access_gbps)
        return

    # txrate: 单图所有流同轴；full: 吞吐 + 队列竖版双图
    if ARGS.mode == "txrate":
        fig, ax_tp = plt.subplots(figsize=(8, 6))
        ax_q = None
    else:
        fig, (ax_tp, ax_q) = plt.subplots(2, 1, figsize=(8, 12), sharex=True)

    # ---- 上图：吞吐量 ----（红色 = Inter-DC，蓝色 = Intra-DC）
    group_style = [
        ("Inter-DC Flow", inter_flows, "tab:red"),
        ("Intra-DC Flow", intra_flows, "tab:blue"),
    ]
    for label, keys, color in group_style:
        for i, key in enumerate(keys):
            d = flow_tp[key]
            ax_tp.plot(d["times"], d["rates"], color=color, lw=1.8,
                       label=label if i == 0 else None, alpha=0.9)
    ax_tp.set_ylabel("Throughput (Gbps)", fontsize=FS)
    ax_tp.set_ylim(0, ARGS.ymax)
    # 20G / 40G 参考线（带标注，不进图例；标注放左侧避开右上图例）
    for yval, txt in ((20, "20G"), (40, "40G")):
        if yval < ARGS.ymax:
            ax_tp.axhline(y=yval, color="gray", ls="--", lw=1.2, alpha=0.8)
            ax_tp.text(0.5, yval + 0.8, txt, color="gray", fontsize=FS,
                       ha="left", va="bottom")
    ax_tp.set_xlim(0, t_max)
    ax_tp.legend(loc="upper right", fontsize=FS, framealpha=0.9)
    ax_tp.grid(True, alpha=0.3, linestyle="--")
    ax_tp.tick_params(labelsize=FS)
    if ARGS.mode == "txrate":
        ax_tp.set_xlabel("Time (ms)", fontsize=FS)

    # ---- 下图：SW14 Port1 队列长度（曲线下方带阴影，无参考线）；txrate 模式跳过 ----
    if ARGS.mode == "full":
        if queue["times"]:
            ax_q.fill_between(queue["times"], 0, queue["queues"], color="tab:purple",
                              alpha=0.25)
            ax_q.plot(queue["times"], queue["queues"], color="tab:purple",
                      lw=1.5, label="Bottleneck", alpha=0.9)
        ax_q.set_ylabel("Queue Length (KB)", fontsize=FS)
        if ARGS.qymax:
            ax_q.set_ylim(0, ARGS.qymax)  # align the axis with the reference PDF
        ax_q.set_xlabel("Time (ms)", fontsize=FS)
        ax_q.set_xlim(0, t_max)
        ax_q.legend(loc="upper right", fontsize=FS, framealpha=0.9)
        ax_q.grid(True, alpha=0.3, linestyle="--")
        ax_q.tick_params(labelsize=FS)

    fig.tight_layout()
    os.makedirs(EVAL_DIR, exist_ok=True)
    out_pdf = os.path.join(EVAL_DIR, f"{ARGS.out_name}.pdf")
    fig.savefig(out_pdf, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved: {out_pdf}")


if __name__ == "__main__":
    main()
