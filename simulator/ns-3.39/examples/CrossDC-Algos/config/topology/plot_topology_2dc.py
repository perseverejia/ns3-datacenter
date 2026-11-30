"""Draw topology-2DC.txt using the layout of topology-2dc.pdf.

Run with --original-labels to reproduce the reference label positions.
Connectivity, server counts, link rates and delays come from the topology file.
"""

import argparse
import re
from collections import defaultdict
from pathlib import Path

from matplotlib import rc_context
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle


HERE = Path(__file__).resolve().parent
PAGE_WIDTH, PAGE_HEIGHT = 518.4, 215  # PDF points, measured from the lower left
NODE_HEIGHT = 7.62
LABEL_RIGHT = 44.5
ROW = {"DCI": 163, "Core": 131, "Agg": 80, "ToR": 52, "Server": 28}
WIDTH = {"DCI": 11.49, "Core": 11.49, "Agg": 13.5, "ToR": 15.54, "Server": 15.54}
# Fill and outline. The row label uses the outline color.
COLORS = {
    "DCI": ("#edbdbd", "#964548"),
    "Core": ("#d7c9e8", "#675087"),
    "Agg": ("#f4deb1", "#906222"),
    "ToR": ("#addbc9", "#236e5d"),
    "Server": ("#bed9f1", "#345e88"),
}
ACCESS = dict(color="#557a9e", linewidth=1)
FABRIC = dict(color="#57887c", linewidth=0.78, linestyle=(0, (3.2, 1.6)))
WAN = dict(color="#84565a", linewidth=1, linestyle=(0, (6.4, 1.6, 1, 1.6)))


def format_link(rate, delay):
    try:
        rate = f"{float(rate) / 1e9:g} Gbps"  # Unitless ns-3 rates are in bit/s.
    except ValueError:
        rate = re.sub(r"(?<=\d)(?=[A-Za-z])", " ", rate)
    delay = re.sub(r"(?<=\d)(?=[a-zµ])", " ", delay.replace("us", "µs"))
    return rate, delay


def read_topology(path):
    """Read the ns-3 switch list, WAN link index, local links and link settings."""
    header, switch_row, wan_row, *links = path.read_text().splitlines()
    node_count, switch_count, tor_count, link_count, wan_count = map(int, header.split())
    switches = list(map(int, switch_row.split()))
    wan_indices = list(map(int, wan_row.split()))
    if len(switches) != switch_count or len(links) != link_count:
        raise ValueError("Switch or link count differs from the topology header")
    if wan_count != 1 or len(wan_indices) != 1 or not 0 <= wan_indices[0] < link_count:
        raise ValueError("The two-DC diagram requires one WAN link")

    neighbors = {node: set() for node in range(node_count)}
    servers = set(neighbors).difference(switches)
    link_settings = {}
    for index, line in enumerate(links):
        a, b, rate, delay, _error_rate = line.split()
        source, target = int(a), int(b)
        if index == wan_indices[0]:
            dci_pair = sorted((source, target))
            kind = "wan"
        else:
            neighbors[source].add(target)
            neighbors[target].add(source)
            kind = "access" if source in servers or target in servers else "fabric"
        settings = format_link(rate, delay)
        if kind in link_settings and link_settings[kind] != settings:
            raise ValueError(f"The shared {kind} legend requires one rate and delay for these links")
        link_settings[kind] = settings
    return neighbors, dci_pair, set(switches[:tor_count]), servers, link_settings


def draw_node(ax, layer, x):
    w = WIDTH[layer]
    fill, edge = COLORS[layer]
    ax.add_patch(Rectangle(
        (x - w / 2, ROW[layer] + NODE_HEIGHT / 2), w, -NODE_HEIGHT,
        facecolor=fill, edgecolor=edge, linewidth=0.85, zorder=3,
    ))


def downlink(ax, upper, lower, top_x, bottom_x, style):
    ax.plot([top_x, bottom_x],
            [ROW[upper] - NODE_HEIGHT / 2, ROW[lower] + NODE_HEIGHT / 2],
            zorder=2, **style)


def ports(x, layer, peers):
    """Evenly space the link endpoints across the middle 68% of a box."""
    peers = sorted(peers)
    if len(peers) == 1:
        return {peers[0]: x}
    span = WIDTH[layer] * 0.68
    return {peer: x + span * (i / (len(peers) - 1) - 0.5) for i, peer in enumerate(peers)}


def draw_dc(ax, name, center, dci, neighbors, tors, servers):
    cores = sorted(neighbors[dci])
    aggs = {agg for core in cores for agg in neighbors[core]} - {dci}
    local_tors = {tor for agg in aggs for tor in neighbors[agg] & tors}
    # The two ToRs of a pod share the same pair of aggregation switches.
    pods = defaultdict(list)
    for tor in sorted(local_tors):
        pods[tuple(sorted(neighbors[tor] & aggs))].append(tor)
    if len(cores) != 4 or len(pods) != 4 or any(
        len(pair) != 2 or len(racks) != 2 for pair, racks in pods.items()
    ):
        raise ValueError("The reference layout expects four cores and four two-rack pods per DC")

    x = {core: center + 42 * (i - 1.5) for i, core in enumerate(cores)}
    counts = set()
    for i, (pair, racks) in enumerate(pods.items()):
        pod_x = center + 55 * (i - 1.5)
        ax.add_patch(Rectangle((pod_x - 22, 89), 44, -70, linewidth=0.65,
                               facecolor="#f7f9f9", edgecolor="#d3dcdb", zorder=1))
        ax.text(pod_x, 10, f"Pod {i + 1}", fontsize=10.5, color="#515b60",
                ha="center", va="center")
        for rack_x, tor, agg in zip((pod_x - 10, pod_x + 10), racks, pair):
            x[tor] = x[agg] = rack_x
            counts.add(len(neighbors[tor] & servers))
            draw_node(ax, "Server", rack_x)
            draw_node(ax, "ToR", rack_x)
            draw_node(ax, "Agg", rack_x)
            downlink(ax, "ToR", "Server", rack_x, rack_x, ACCESS)
        for tor in racks:
            for agg in sorted(neighbors[tor] & aggs):
                downlink(ax, "Agg", "ToR", x[agg], x[tor], FABRIC)

    core_ports = {core: ports(x[core], "Core", neighbors[core] & aggs) for core in cores}
    for agg in sorted(aggs):
        for core, agg_x in ports(x[agg], "Agg", neighbors[agg].intersection(cores)).items():
            downlink(ax, "Core", "Agg", core_ports[core][agg], agg_x, FABRIC)
    for core, dci_x in ports(center, "DCI", cores).items():
        draw_node(ax, "Core", x[core])
        downlink(ax, "DCI", "Core", dci_x, x[core], FABRIC)
    draw_node(ax, "DCI", center)
    ax.text(center, 183, name, color="#444444", fontsize=16, ha="center", va="center")
    return counts


def draw_legend(ax, servers_per_box, link_settings):
    handles = [Patch(facecolor=COLORS["Server"][0], edgecolor=COLORS["Server"][1],
                     linewidth=0.85)]
    handles.extend(Line2D([], [], **style) for style in (ACCESS, FABRIC, WAN))
    access_rate, access_delay = link_settings["access"]
    labels = [f"{servers_per_box} servers per box", f"{access_rate} per server / {access_delay}",
              " / ".join(link_settings["fabric"]), "WAN " + " / ".join(link_settings["wan"])]
    margin = 4.5552
    ax.legend(handles, labels, ncol=4, loc="lower left", mode="expand",
              bbox_to_anchor=(margin, 199.485625, PAGE_WIDTH - 2 * margin, 0),
              bbox_transform=ax.transData, frameon=False, fontsize=12,
              borderaxespad=0, borderpad=0, handlelength=1.15, handletextpad=0.32)


@rc_context({"font.family": "STIXGeneral", "pdf.fonttype": 42})
def draw(topology, output, original_labels=False):
    neighbors, dci_pair, tors, servers, link_settings = read_topology(topology)
    fig = Figure(figsize=(PAGE_WIDTH / 72, PAGE_HEIGHT / 72))
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, PAGE_WIDTH), ylim=(0, PAGE_HEIGHT))
    ax.set_axis_off()
    centers = (153.5, 406.5)
    counts = set()
    for name, center, dci in zip(("DC A", "DC B"), centers, dci_pair):
        counts.update(draw_dc(ax, name, center, dci, neighbors, tors, servers))
    if len(counts) != 1:
        raise ValueError("The shared legend requires equal server counts per ToR")

    ax.plot([centers[0] + WIDTH["DCI"] / 2, centers[1] - WIDTH["DCI"] / 2],
            [ROW["DCI"]] * 2, zorder=2, **WAN)
    ax.text(sum(centers) / 2, ROW["DCI"], link_settings["wan"][0], ha="center", va="center",
            fontsize=11.8, color=COLORS["DCI"][1],
            bbox=dict(boxstyle="square,pad=0.17", facecolor="white", edgecolor="none"))
    reference_right = {"DCI": 141.255, "Core": 78.255}
    for layer, y in ROW.items():
        right = reference_right.get(layer, LABEL_RIGHT) if original_labels else LABEL_RIGHT
        ax.text(right, y, layer, ha="right", va="center", fontsize=15.5, color=COLORS[layer][1])
    draw_legend(ax, counts.pop(), link_settings)
    stem = Path(output)
    if stem.suffix.lower() in {".pdf", ".png"}:
        stem = stem.with_suffix("")
    fig.savefig(f"{stem}.pdf", metadata={"CreationDate": None})
    fig.savefig(f"{stem}.png", dpi=600)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--topology", type=Path, default=HERE / "topology-2DC.txt")
    parser.add_argument("--original-labels", action="store_true", help="use the reference label positions")
    parser.add_argument("-o", "--output", type=Path, default=HERE / "topology-2dc",
                        help="output basename for both PDF and PNG (default: topology-2dc)")
    args = parser.parse_args()
    draw(args.topology, args.output, args.original_labels)
