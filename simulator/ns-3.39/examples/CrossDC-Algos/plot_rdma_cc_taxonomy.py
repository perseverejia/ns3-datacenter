"""Render rdma-cc-taxonomy.pdf and its 900 dpi PNG beside this script.

Requires Matplotlib, NumPy, and the Carlito font (falls back to Liberation Sans / DejaVu Sans).
"""

from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.transforms import Bbox


INK, BLUE, RED, SECONDARY = "#252527", "#2058A0", "#CE2434", "#3D3D40"
DIVIDER = "#D0D3D9"

# Optional subtle dashed line between the two independent trees
SHOW_DIVIDER = False
TREE_GAP = 18.0  # Compact horizontal text gap (pt) between Left Tree and Right Tree

# Scratchpad canvas (1 data unit = 1 pt); exact bounds are cropped via get_ink_bbox_inches
WIDTH = 660.0
HEIGHT = 180.0


def get_ink_bbox_inches(fig, pad_pt=0.6):
    """Return a tight Bbox (in figure inches) around actual non-white ink."""
    fig.canvas.draw()
    buf = np.asarray(fig.canvas.buffer_rgba())
    h_px, w_px, _ = buf.shape
    mask = (buf[:, :, :3] < 250).any(axis=2)
    ys, xs = np.nonzero(mask)

    w_in, h_in = fig.get_size_inches()
    x0_in = (xs.min() / w_px) * w_in
    x1_in = ((xs.max() + 1) / w_px) * w_in
    y0_in = ((h_px - (ys.max() + 1)) / h_px) * h_in
    y1_in = ((h_px - ys.min()) / h_px) * h_in

    pad_in = pad_pt / 72.0
    return Bbox.from_extents(
        x0_in - pad_in,
        y0_in - pad_in,
        x1_in + pad_in,
        y1_in + pad_in,
    )


def main():
    matplotlib.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Carlito", "Liberation Sans", "DejaVu Sans"],
        "pdf.fonttype": 42,
        "pdf.compression": 9,
    })

    fig = plt.figure(
        figsize=(WIDTH / 72, HEIGHT / 72),
        dpi=288,
        facecolor="white",
    )
    ax = fig.add_axes(
        [0, 0, 1, 1],
        xlim=(0, WIDTH),
        ylim=(HEIGHT, 0),
        frameon=False,
    )
    ax.set_axis_off()

    def label(
        x, y, text, size, *,
        bold=False, color=INK, italic=False, va="center", linespacing=1.08,
    ):
        return ax.text(
            x, y, text, ha="center", va=va, color=color,
            fontsize=size, fontweight="bold" if bold else "normal",
            fontstyle="italic" if italic else "normal", linespacing=linespacing,
            clip_on=False,
        )

    def draw_line(xs, ys, color, *, lw=1.1, zorder=1):
        ax.plot(
            xs, ys, color=color, linewidth=lw,
            solid_capstyle="butt", solid_joinstyle="miter",
            zorder=zorder, clip_on=False,
        )

    def branch(parent, children, top, junction, bottom, *, highlight=None):
        """Draw an orthogonal N-way branch with equal cantilevers and a clean junction."""
        children = sorted(children)
        if highlight is None:
            draw_line([parent, parent], [top, junction], INK, zorder=1)
            draw_line(
                [children[0], children[0], children[-1], children[-1]],
                [bottom, junction, junction, bottom],
                INK, zorder=1,
            )
            for c in children[1:-1]:
                draw_line([c, c], [junction, bottom], INK, zorder=1)
            return

        red_l, red_r = min(parent, highlight), max(parent, highlight)
        handled = {highlight}

        if children[0] < red_l:
            draw_line(
                [children[0], children[0], red_l],
                [bottom, junction, junction],
                INK, zorder=1,
            )
            handled.add(children[0])

        if children[-1] > red_r:
            draw_line(
                [red_r, children[-1], children[-1]],
                [junction, junction, bottom],
                INK, zorder=1,
            )
            handled.add(children[-1])

        for c in children:
            if c not in handled:
                draw_line([c, c], [junction, bottom], INK, zorder=1)

        draw_line(
            [parent, parent, highlight, highlight],
            [top, junction, junction, bottom],
            RED, zorder=3,
        )
        ax.plot(
            [parent], [junction], marker="o", markersize=2.8,
            color=RED, markeredgewidth=0, zorder=4, clip_on=False,
        )

    def leaf(
        x, y_top, title, papers, note, *,
        paper_color=BLUE, paper_size=9.1,
    ):
        t1 = label(x, y_top, title, 9.8, bold=True, va="top")
        t2 = label(
            x, y_top + 20.5, papers, paper_size,
            bold=True, color=paper_color, italic=True, va="center", linespacing=1.08,
        )
        t3 = label(
            x, y_top + 33.5, note, 8.7,
            color=SECONDARY, italic=True, va="top", linespacing=1.06,
        )
        return [t1, t2, t3]

    # Symmetric cantilever arm lengths (left arm == right arm at every fork)
    arm_intra = 54.0   # Tree 1 Level-0 half-span
    arm_cross = 96.0   # Tree 2 Level-0 half-span
    arm_eht = 72.0     # End-host transparent to Port-level and Flow-level
    arm_flow = 52.0    # Flow-level to its two mechanisms

    # ---- Tree 1 (Left, independent root): Intra-DC RDMA mechanisms (Naive) ----
    x_ehc = 54.0
    root_intra = x_ehc + arm_intra       # 108.0 (exact midpoint of x_ehc and x_nac)
    x_nac = root_intra + arm_intra       # 162.0

    label(root_intra, 10.5, "Intra-DC RDMA mechanisms (Naive)", 11.4, bold=True)
    branch(root_intra, [x_ehc, x_nac], top=19.5, junction=27.5, bottom=35.5)

    leaf(
        x_ehc, 38.2,
        "End-host control",
        "DCQCN / TIMELY",
        "ECN or RTT\nat end hosts",
    )
    g_nac = leaf(
        x_nac, 38.2,
        "Network-assisted control",
        "HPCC / RoCC",
        "INT or switch\nfeedback",
    )

    # Measure rendered text bounds so the inter-tree gap stays tight on any font
    probe = label(300.0, 38.2, "End-host modified", 9.8, bold=True, va="top")
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    inv = ax.transData.inverted()

    nac_right = max(t.get_window_extent(renderer).transformed(inv).x1 for t in g_nac)
    ehm_half_w = 0.5 * probe.get_window_extent(renderer).transformed(inv).width
    probe.remove()

    # ---- Tree 2 (Right, independent root): Cross-DC RDMA transmission control ----
    x_ehm = nac_right + TREE_GAP + ehm_half_w
    root_cross = x_ehm + arm_cross       # Exact midpoint of x_ehm and x_eht
    x_eht = root_cross + arm_cross

    x_port = x_eht - arm_eht
    x_flow = x_eht + arm_eht
    x_tr = x_flow - arm_flow
    x_css = x_flow + arm_flow

    label(root_cross, 10.5, "Cross-DC RDMA transmission control", 11.4, bold=True)
    branch(
        root_cross, [x_ehm, x_eht],
        top=19.5, junction=27.5, bottom=35.5,
        highlight=x_eht,
    )

    leaf(
        x_ehm, 38.2,
        "End-host modified",
        "LRCC / CSCC",
        "Switch-host\nsub-RTT feedback",
    )

    label(x_eht, 43.0, "End-host transparent", 10.8, bold=True)
    label(x_eht, 53.0, "Zero host modification", 9.2, color=SECONDARY, italic=True)

    branch(
        x_eht, [x_port, x_flow],
        top=60.5, junction=68.5, bottom=76.5,
        highlight=x_flow,
    )

    leaf(
        x_port, 79.5,
        "Port-level",
        "Bifrost / Swing / LSCC",
        "DCI egress port\nrate and queue",
    )
    label(x_flow, 79.5, "Flow-level", 9.8, bold=True, va="top")
    branch(
        x_flow, [x_tr, x_css],
        top=92.0, junction=100.0, bottom=108.0,
        highlight=x_css,
    )

    leaf(
        x_tr, 111.0,
        "Traffic regulation",
        "BiCC / ATC / Themis",
        "Rate limiting or\nqueue control",
    )
    leaf(
        x_css, 111.0,
        "Control signal shaping",
        "BRIDGE",
        "Table-driven\nCNP synthesis",
        paper_size=10.2,
        paper_color=RED,
    )

    if SHOW_DIVIDER:
        x_sep = nac_right + 0.5 * TREE_GAP
        ax.plot(
            [x_sep, x_sep], [5.0, 125.0],
            color=DIVIDER, linewidth=0.85, linestyle=(0, (3.0, 2.2)),
            solid_capstyle="butt", zorder=0, clip_on=False,
        )

    # Crop tightly around actual rendered ink
    tight_bbox = get_ink_bbox_inches(fig, pad_pt=0.6)
    output = Path(__file__).resolve().with_name("rdma-cc-taxonomy")
    save_kwargs = {"bbox_inches": tight_bbox, "pad_inches": 0.0}
    fig.savefig(
        output.with_suffix(".pdf"),
        metadata={
            "Title": "Intra-DC and Cross-DC RDMA Transmission Control Taxonomy",
            "Subject": "Taxonomy of intra-datacenter and cross-datacenter RDMA congestion control",
        },
        **save_kwargs,
    )
    fig.savefig(output.with_suffix(".png"), dpi=900, **save_kwargs)
    plt.close(fig)


if __name__ == "__main__":
    main()
