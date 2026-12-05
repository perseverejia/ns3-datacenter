"""Redraw the topology-2DC motivation figures from their window and flow CSVs."""
import argparse
import csv
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.path import Path as MplPath
from matplotlib.ticker import FixedLocator, MultipleLocator, NullLocator, StrMethodFormatter
import numpy as np

MS = 1_000_000
WINDOW = 400_000
GREEN = "#00804d"
NEW, OLD, NATIVE, FIRST = "#245a80", "#a55538", "#293e49", "#892364"
BAND, BAND_EDGE = "#deeaf5", "#4c7fa8"
SHARE, SHARE_EDGE = "#fae9b5", "#a47b25"
plt.rcParams.update({"font.size": 10, "legend.fontsize": 9, "pdf.fonttype": 42,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#909b9f", "axes.linewidth": .65, "axes.labelpad": 6})


def read(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def number(row, field):
    value = row[field]
    return float(value) if value != "" else np.nan


def mark_rows(rows, rate_field, rtt_field):
    """One inclusive test for both markers, independent of the control branch."""
    for row in rows:
        rate, mean, low, high = (number(row, k) for k in
                                 (rate_field, rtt_field, "rtt_lower_us", "rtt_upper_us"))
        sampled = int(row["rtt_samples"] or 0) > 0
        match = sampled and low <= mean <= high
        if match and not np.isfinite(rate):
            raise ValueError(f"Missing ACK rate for a sampled in-band window: {row}")
        row["green_point"] = int(match)
        row["green_ack_rate_Gbps"] = row[rate_field] if match else ""
        row["green_rtt_us"] = row[rtt_field] if match else ""


def load_windows(path, rate, mean):
    rows = read(path)
    mark_rows(rows, rate, mean)
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return rows


def line(color, name, style="-"):
    return Line2D([], [], color=color, lw=1.3, ls=style, label=name)


def point(color, name, symbol="o"):
    return Line2D([], [], ls="none", color=color, marker=symbol, ms=4.4, label=name)


def shaded(face, edge, name):
    return Patch(facecolor=face, edgecolor=edge, lw=.7, ls="--", label=name)


def legend(ax, entries):
    return ax.legend(handles=entries, loc="lower left", bbox_to_anchor=(0, 1.018), ncol=min(3, len(entries)),
                     frameon=False, borderaxespad=0, handlelength=1.6, columnspacing=1.2)


def band(ax, x, low, high, face, edge):
    area = ax.fill_between(x, low, high, color=face, lw=0, zorder=.3)
    for boundary in (low, high):
        ax.plot(x, boundary, color=edge, ls="--", lw=.7, zorder=1)
    return area


def fair_share(ax, flows, origin, left, right):
    if not flows:
        band(ax, [left, right], [18, 18], [22, 22], SHARE, SHARE_EDGE)
        return
    events = sorted((int(flow[field]), change) for flow in flows
                    for field, change in (("bottleneck_first_data_ns", 1), ("bottleneck_last_data_end_ns", -1)))
    active, previous = 0, 0
    for stamp, change in events:
        if active:
            x = np.array([previous - origin, stamp - origin]) / MS
            target = 40 / active
            band(ax, x, [target * .9] * 2, [target * 1.1] * 2, SHARE, SHARE_EDGE)
            ax.plot(x, [target] * 2, color=SHARE_EDGE, ls=":", lw=.65, zorder=1)
        previous, active = stamp, active + change


def draw_series(rate_ax, rtt_ax, rows, rate_key, rtt_key, color, style, origin, left, right, finish_ns=None):
    # Split gaps where the native receiver had no flow table entry.
    for _, group in groupby(enumerate(rows), key=lambda p: int(p[1]["window_end_ns"]) - p[0] * WINDOW):
        chunk = [row for _, row in group]
        starts = np.array([int(r["window_start_ns"]) for r in chunk])
        ends = np.array([int(r["window_end_ns"]) for r in chunk])
        if np.any(ends - starts != WINDOW):
            raise ValueError("Expected complete 400 µs windows")
        edges = (np.r_[starts[0], ends] - origin) / MS
        if finish_ns is not None and starts[-1] < finish_ns < ends[-1]:
            edges[-1] = (finish_ns - origin) / MS
        if edges[-1] <= left or edges[0] >= right:
            continue
        x = np.column_stack((edges[:-1], edges[1:])).ravel()
        lower = np.repeat([number(r, "rtt_lower_us") for r in chunk], 2)
        upper = np.repeat([number(r, "rtt_upper_us") for r in chunk], 2)
        area = band(rtt_ax, x, lower, upper, BAND, BAND_EDGE)
        mid = ((starts + ends) / 2 - origin) / MS
        selected = np.array([bool(r["green_point"]) for r in chunk]) & (mid >= left) & (mid <= right)
        for ax, field, green_field in ((rate_ax, rate_key, "green_ack_rate_Gbps"),
                                       (rtt_ax, rtt_key, "green_rtt_us")):
            values = np.array([number(r, field) for r in chunk])
            ax.stairs(values, edges, baseline=None, color=color, ls=style, lw=.91, zorder=3)
            green_values = np.array([number(r, green_field) for r in chunk])[selected]
            np.testing.assert_array_equal(green_values, values[selected])
            dots, = ax.plot(mid[selected], green_values, ls="none", marker="o", ms=3.15,
                            mew=0, color=GREEN, zorder=6)
            if ax is rtt_ax and selected.any():
                # The data-space band clips the glyph at an edge without moving its center.
                clip = MplPath.make_compound_path(*area.get_paths())
                dots.set_clip_path(clip, ax.transData)
                dots.set_clip_box(ax.bbox)


def receiver_rate_axis(ax, values):
    top = max(values)
    ax.set_ylabel("BRIDGE total ACK rate (Gbps)")
    if top <= 45:
        ax.set_ylim(-1, 46)
        ax.yaxis.set_major_locator(MultipleLocator(10))
        return
    ax.set_yscale("symlog", linthresh=40, linscale=2.2)
    ax.set_ylim(-1, top * 1.36)
    ticks = [v for v in (0, 10, 20, 30, 40, 400, 2000, 16000) if v <= top * 1.25]
    ax.yaxis.set_major_locator(FixedLocator(ticks))
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:g}"))
    ax.yaxis.set_minor_locator(NullLocator())
    ax.set_ylabel("BRIDGE total ACK rate (Gbps)\nlog scale above 40")


@dataclass
class Scenario:
    folder: str
    stem: str
    joining: int
    legacy: bool = False


def scenarios(algorithm):
    prefix = algorithm + "-"
    for folder, suffix in (("2flow-simultaneous", ""), ("2flow-intra-5ms", "-intra-5ms")):
        yield Scenario(folder, prefix + "ack-rate-rtt-900MB" + suffix, 0, True)
    yield Scenario("2intra-then-inter", prefix + "2intra-then-inter-900MB", 0)
    yield Scenario("intra-inter-then-inter", prefix + "intra-inter-then-inter-900MB", 32)
    if algorithm == "BRIDGE":
        yield Scenario("intra-inter-then-inter/363ms-reference", prefix + "intra-inter-then-inter-363ms-900MB", 32)


def render(path, series, control, flows, joining, view):
    first = series[joining][0]
    first_time = int(first["flow_first_ack_ns"])
    origin = first_time if view == "relative" else 0
    horizon = max([int(f["sender_finish_ns"]) for f in flows] or
                  [int(q[-1]["window_end_ns"]) for q in series.values()]) / MS
    if view == "relative":
        limits = [(max(-10., -origin / MS), 100.)]
    else:
        limits = [(0., horizon)]
        if view == "full-and-startup":
            limits.append((4., 20.))
    lifetime = view == "full" and len(flows) == 3
    heights = [2.15] + ([2.35] if control else []) + [2.15] + ([.8] if lifetime else [])
    cols = len(limits)
    fig, axes = plt.subplots(len(heights), cols, sharex="col", squeeze=False,
                             figsize=(12.4 if cols == 1 else 17.5, 2.28 * sum(heights) / 2 + 1.25),
                             gridspec_kw={"height_ratios": heights, "width_ratios": [1] if cols == 1 else [1.6, 1]})
    fig.subplots_adjust(left=.091 if cols == 1 else .066, right=.986, top=.875 if len(heights)==2 else .91,
                        bottom=.11 if len(heights)==2 else .08, hspace=.64, wspace=.14)
    for column, (left, right) in enumerate(limits):
        panels = list(axes[:, column])
        a = panels[0]
        native_ax = panels[1] if control else None
        b = panels[2] if control else panels[1]
        for ax in panels:
            ax.set_xlim(left, right)
            ax.tick_params(length=3, width=.7)
            ax.set_axisbelow(True)
            if ax is a or ax is b or ax is native_ax:
                ax.grid(axis="y", color="#e2e8eb", lw=.5)
                ax.axvline((first_time-origin)/MS, ls=(0,(3,3)), lw=.7, color="#839198", zorder=1)
        fair_share(a, flows, origin, left, right)
        rate_keys, rtt_keys = [], []
        for s, rows in sorted(series.items()):
            co, style = (NEW, "-") if s == joining else (OLD, (0, (3, 1.5)))
            rate_keys.append(line(co, f"Inter-DC flow {s} → 277", style))
            rtt_keys.append(line(co, f"Receiver mean · flow {s} windows", style))
            finish_ns = next((int(f["sender_finish_ns"]) for f in flows if int(f["src"]) == s), None)
            draw_series(a, b, rows, "flow_ack_rate_Gbps", "mean_local_rtt_us", co, style,
                        origin, left, right, finish_ns)
        if control:
            draw_series(native_ax, b, control, "destination_ack_rate_Gbps", "mean_receiver_rtt_us",
                        NATIVE, "-", origin, left, right)
            receiver_rate_axis(native_ax, [number(r, "destination_ack_rate_Gbps") for r in control
                                           if int(r["window_end_ns"]) / MS >= left and int(r["window_start_ns"]) / MS <= right
                                           and r["destination_ack_rate_Gbps"] != ""])
            rtt_keys.append(line(NATIVE, "BRIDGE control windows"))
            init = next(r for r in control if r["native_branch"] == "FIRST_ACK")
            ti = int(init["window_end_ns"]) / MS
            native_ax.plot(ti, number(init,"destination_estimate_Gbps"), marker="s", ls="none", ms=4.2,
                           color="#975a20", zorder=5)
            if column == 0:
                legend(native_ax, [line(NATIVE, "Total inter-DC ACK rate"), point(GREEN, "ACK rate · RTT in band"),
                                   point("#975a20", "First feedback (active interval)", "s")])
        xt = (int(first["window_end_ns"]) - origin) / MS
        fr, fm = number(first,"flow_ack_rate_Gbps"), number(first,"flow_mean_local_rtt_us")
        for ax,y in ((a,fr),(b,fm)):
            ax.plot(xt, y, ls="none", marker="D", ms=5.7, mfc=FIRST, mec="white", mew=.55, zorder=5)
        reference = "Per-flow fair share ±10%" if flows else "Two-flow reference (20 Gbps ±10%)"
        rate_keys.extend([shaded(SHARE, SHARE_EDGE, reference),
                          point(GREEN, "ACK rate · RTT in band"), point(FIRST,f"First 400 µs · {fr:.2f} Gbps","D")])
        rtt_keys.extend([shaded(BAND, BAND_EDGE,"RTT target ±8 µs"),
                         point(GREEN, "Mean RTT in band"), point(FIRST,f"First 400 µs · {fm:.2f} µs","D")])
        if column == 0:
            legend(a, rate_keys)
            legend(b, rtt_keys)
        a.set_ylabel("Flow ACK rate (Gbps)")
        a.set_ylim(-1,46)
        a.yaxis.set_major_locator(MultipleLocator(10))
        peak_rows = [number(r, "mean_local_rtt_us") for q in series.values() for r in q
                     if left <= (int(r["window_end_ns"])-origin)/MS <= right]
        if control:
            peak_rows.extend(number(r,"mean_receiver_rtt_us") for r in control
                             if left <= (int(r["window_end_ns"])-origin)/MS <= right)
        peak = np.nanmax(peak_rows + [fm])
        tick = 50 if peak <= 350 else 100
        b.set_ylim(0, tick * np.ceil(peak/tick))
        b.yaxis.set_major_locator(MultipleLocator(tick))
        b.set_ylabel("Receiver mean RTT (µs)")
        if lifetime:
            c=panels[-1]
            ordered = sorted(flows,key=lambda f:(int(f["src"])==joining,int(f["src"])))
            for i, f in enumerate(ordered):
                s=int(f["src"])
                co=NEW if s==joining else OLD if int(f["cross_dc"]) else "#637582"
                start=int(f["sender_start_ns"])/MS
                finish=int(f["sender_finish_ns"])/MS
                c.plot([start,finish],[i,i],color=co,lw=1.6,solid_capstyle="butt")
                c.plot(finish,i,marker="x",ms=6,mew=1.6,color=co,clip_on=False)
            c.set_yticks(range(len(ordered)),[f"{f['src']} → 277" for f in ordered])
            c.set_ylim(len(ordered)-.58,-.48)
            c.spines["left"].set_visible(False)
            c.tick_params(axis="y",length=0)
            legend(c,[line("#637582","Flow lifetime"),point("#637582","Sender completion","x")])
        bottom=panels[-1]
        bottom.set_xlabel("Time from first ACK of joining inter-DC flow (ms)" if view=="relative" else "Simulation time (ms)")
        bottom.xaxis.set_major_locator(MultipleLocator(2 if right-left<30 else 10 if right-left<120 else 50))
    fig.canvas.draw()
    for column in range(cols):
        for i, ax in enumerate(axes[:,column]):
            leg=ax.get_legend()
            if leg is not None:
                rect=leg.get_window_extent().transformed(fig.transFigure.inverted())
                if rect.x1>.999 or rect.y1>=1 or (i and rect.y1>=axes[i-1,column].get_position().y0):
                    raise ValueError(f"Legend outside allocated space: {path}, panel {i} {rect}")
    for ext in ("png","pdf"):
        fig.savefig(path.with_suffix("."+ext), dpi=235, facecolor="white")
    plt.close(fig)


def render_band_check(folder, stem, control):
    left, right = 103.2, 108.0
    selected = [r for r in control if left < int(r["window_end_ns"]) / MS <= right]
    limits = {(number(r, "rtt_lower_us"), number(r, "rtt_upper_us")) for r in selected}
    if len(limits) != 1:
        raise ValueError("Expected a constant target band in the verification interval")
    low, high = limits.pop()
    fig, (a, b) = plt.subplots(2, sharex=True, figsize=(9.0, 5.0))
    fig.subplots_adjust(left=.11, right=.98, bottom=.125, top=.91, hspace=.42)
    for ax in (a, b):
        ax.set_xlim(left, right)
        ax.set_axisbelow(True)
        ax.grid(axis="y", lw=.55, color="#e2e8eb")
    draw_series(a, b, selected, "destination_ack_rate_Gbps", "mean_receiver_rtt_us",
                NATIVE, "-", 0, left, right)
    a.set_ylabel("Total ACK rate (Gbps)")
    b.set_ylabel("Mean RTT (µs)")
    a.set_ylim(20, 32)
    b.set_ylim(22, 76)
    b.set_yticks([low, high, 60, 75], [f"{low:g}", f"{high:g}", "60", "75"])
    b.set_xticks(np.arange(103.2, 108.01, .8))
    b.set_xlabel("Simulation time (ms)")
    legend(a, [line(NATIVE, "BRIDGE control windows"), point(GREEN, "ACK rate · RTT in band")])
    legend(b, [shaded(BAND, BAND_EDGE, f"Target {low:g}–{high:g} µs"), point(GREEN, "Mean RTT in band")])
    for ext in ("png", "pdf"):
        fig.savefig(folder / (stem + "-103-108ms-band-check." + ext), dpi=235, facecolor="white")
    plt.close(fig)


def main(root):
    for alg in ("DCQCN","BRIDGE"):
        timings=read(root/alg/(alg+"-900MB-flow-times.csv"))
        for spec in scenarios(alg):
            folder=root/alg/spec.folder
            stem=spec.stem
            flows=[r for r in timings if r["scenario"]==spec.folder]
            if alg=="BRIDGE" and spec.legacy:
                files=[("", "full"),("-ack-adoption","full-and-startup")]
                flow_path=folder/(stem+"-flow-windows.csv")
            elif alg=="DCQCN" and spec.legacy:
                files=[("-ack-adoption","relative")]
                flow_path=folder/(stem+"-ack-adoption.csv")
            else:
                files=[("-full","full")]
                if alg == "DCQCN":
                    files.append(("", "relative"))
                flow_path=folder/(stem+".csv")
            rows=load_windows(flow_path, "flow_ack_rate_Gbps", "mean_local_rtt_us")
            groups={}
            for r in rows:
                groups.setdefault(int(r["flow_src"]), []).append(r)
            for suffix,view in files:
                ctl=[]
                if alg=="BRIDGE":
                    control_path=folder/(stem+(suffix if spec.legacy else "-control")+".csv")
                    ctl=load_windows(control_path,"destination_ack_rate_Gbps","mean_receiver_rtt_us")
                target=folder/(stem+suffix)
                render(target,groups,ctl,flows,spec.joining,view)
                print(target.relative_to(root), flush=True)
                if alg == "BRIDGE" and spec.folder == "intra-inter-then-inter":
                    render_band_check(folder, stem, ctl)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1]/"motivation"/"2DC")
    main(parser.parse_args().root)
