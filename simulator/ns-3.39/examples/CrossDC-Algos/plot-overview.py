from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Circle, FancyBboxPatch, Polygon, Rectangle


INK = "#231F20"
GRAPHITE = "#404040"
# Line palette based on HULL (NSDI '12, Fig. 1) and EyeQ (NSDI '13, Fig. 1).
STARTUP_CNP = "#B33277"
PACED_CNP = "#FF2600"
ALLOCATION = "#BC8000"   # Per-source bandwidth grant from the receiver DCI
INITIAL_ALPHA = "#516580"
CURRENT_RATE = "#7642A2"
ACK_RATE = "#78731C"
LOCAL_RTT = "#007C87"
ACK = "#008000"          # Returning ACK packets
DATA = "#0433FF"         # Forwarding path and RDMA data packets
BORDER = "#626262"
MODULE_EDGE = "#585858"
RULE = "#858585"
HEADER = "#F4F4F4"
CORE_HEADER = "#EAEAEA"
DATA_BAND = "#F1F1F1"
PAPER_WIDTH = 7.2       # inches
PNG_DPI = 435
BODY = 7.0
TITLE = 7.4
DATA_LINEWIDTH = 1.85
RULE_LINEWIDTH = 0.36
DASH = (0, (2.7, 1.9))


def label(ax, x, y, text, size=BODY, *, color=INK, bold=False, align="center"):
    return ax.text(x, y, text, ha=align, va="center", fontsize=size, color=color,
                   fontweight="bold" if bold else "normal", linespacing=1.10, zorder=8)


def box(ax, x, y, w, h, *, fill="none", edge=BORDER, radius=0, lw=0.45, z=2):
    patch = FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={radius}",
                           facecolor=fill, edgecolor=edge, lw=lw, zorder=z)
    ax.add_patch(patch)
    return patch


def line(ax, points, color, lw=0.8, *, dashed=False, z=4):
    xs, ys = zip(*points)
    ax.plot(xs, ys, color=color, lw=lw, linestyle=DASH if dashed else "-",
            solid_capstyle="butt", dash_capstyle="butt", solid_joinstyle="round", zorder=z)


def arrow(ax, points, color, *, lw=0.95, head=4.2, dashed=False, open_head=False):
    """Terminate a polyline with an outlined or filled arrowhead."""
    tip = np.array(points[-1])
    delta = tip - points[-2]
    direction = delta / np.linalg.norm(delta)
    base = tip - head * direction
    normal = head * 0.53 * np.array([-direction[1], direction[0]])
    line(ax, [*points[:-1], base], color, lw, dashed=dashed)
    ax.add_patch(Polygon([tip, base + normal, base - normal],
                         facecolor="white" if open_head else color,
                         edgecolor=color if open_head else "none",
                         linewidth=0.65, joinstyle="round", zorder=5))


def title_band(ax, frame, height, fill):
    bounds = frame.get_bbox()
    strip = Rectangle((bounds.x0, bounds.y0), bounds.width, height,
                      facecolor=fill, edgecolor="none", zorder=frame.get_zorder() - 0.1)
    strip.set_clip_path(frame)
    ax.add_patch(strip)
    line(ax, [(bounds.x0, bounds.y0 + height), (bounds.x1, bounds.y0 + height)],
         RULE, RULE_LINEWIDTH, z=frame.get_zorder())


def module(ax, x, y, w, h, title, number=None):
    # The strip sits below the outline but above the white card body.
    box(ax, x, y, w, h, fill="white", edge="none", z=2)
    frame = box(ax, x, y, w, h, edge=MODULE_EDGE if number else BORDER,
                lw=0.6 if number else 0.45, z=3)
    title_band(ax, frame, 14, CORE_HEADER if number else "white")
    if number:
        cx, cy = x + 7.4, y + 7
        ax.add_patch(Circle((cx, cy), 4.3, facecolor="none", edgecolor=INK, lw=0.72, zorder=5))
        label(ax, cx, cy, str(number), 6.8, bold=True)
        label(ax, x + 15, cy, title, TITLE, bold=True, align="left")
    else:
        label(ax, x + w / 2, y + 7, title, TITLE, bold=True)


def table(ax, x, y, widths, heights, rows):
    """Use horizontal rules to separate the column labels and values."""
    xs = x + np.r_[0, np.cumsum(widths)]
    ys = y + np.r_[0, np.cumsum(heights)]
    for yy in ys:
        line(ax, [(x, yy), (xs[-1], yy)], RULE, RULE_LINEWIDTH)
    for i, row in enumerate(rows):
        for j, text in enumerate(row):
            label(ax, (xs[j] + xs[j + 1]) / 2, (ys[i] + ys[i + 1]) / 2, text, 6.8)


def probe_panel(ax, x, y, w):
    module(ax, x, y, w, 66, "Bounded probe & warm-up", 1)
    left, right = x + 19.5, x + 74
    top, bottom = y + 31, y + 54
    label(ax, left - 4, y + 22, r"$\alpha$", 8.5)
    label(ax, (left + right) / 2, y + 22, "Warm-up", 6.3)
    for value, yy in [("1", top), ("0", bottom)]:
        label(ax, left - 3, yy, value, 6.2, color=GRAPHITE, align="right")
        line(ax, [(left - 1.5, yy), (left, yy)], GRAPHITE, 0.55)
    line(ax, [(left, top - 2), (left, bottom), (right, bottom)], GRAPHITE, 0.55)
    # New QP with no incidental CNPs. During silence, UpdateAlphaMlx multiplies
    # alpha by (1 - g) on each tick. Parameters below are from config-workload.txt.
    gain, tick_us, silent_us = 1 / 256, 1, 400
    ticks = np.arange(silent_us // tick_us + 1)
    alpha = (1 - gain) ** ticks
    tick_x = left + (right - left) * ticks * tick_us / silent_us
    tick_y = bottom - (bottom - top) * alpha
    ax.step(tick_x, tick_y, where="post", color=GRAPHITE, lw=1.0, zorder=5)
    ax.plot(right, tick_y[-1], "o", color=GRAPHITE, markersize=2.4, zorder=6)
    label(ax, left, bottom + 5, "0", 6.2)
    label(ax, right + 3, bottom + 5, f"{silent_us} µs", 6.2, align="right")
    label(ax, x + 79, y + 33, "Cap probe bytes", align="left")
    label(ax, x + 79, y + 49, "No new CNPs\n" + rf"$\alpha \approx {alpha[-1]:.1f}$ at end", align="left")


def synthesis_panel(ax, x, y, w):
    module(ax, x, y, w, 77, "Rate-ratio-indexed CNP synthesis", 3)
    table_x = x + 4
    widths = [28, 36]
    label(ax, table_x + sum(widths) / 2, y + 28, "DCQCN\nlookup table", bold=True)
    table(ax, table_x, y + 39, widths, [13, 13], [
        [r"$P_{s,d}/R_{s,d}$", "CNP count"],
        [r"$\cdots$", r"$\cdots$"],
    ])
    divider = table_x + sum(widths) + 3
    line(ax, [(divider, y + 21), (divider, y + 70)], RULE, RULE_LINEWIDTH)
    for offset, action in [(27, "Query by target/\ncurrent rate ratio"),
                           (46, "Emit paced CNPs\nat fixed intervals"),
                           (65, "Filter redundant\nremote CNPs")]:
        label(ax, divider + 4, y + offset, action, align="left")


def allocation_panel(ax, x, y, w):
    module(ax, x, y, w, 109, "Per-DIP bandwidth allocation", 2)
    # Cycle order and labels follow the reference.
    nodes = [(x + 35, y + 27, 44, "CONGESTED"), (x + 54, y + 49, 24, "HOLD"),
             (x + 35, y + 70, 29, "PROBE"), (x + 18, y + 49, 31, "STEADY")]
    for cx, cy, width, caption in nodes:
        box(ax, cx - width / 2, cy - 5.3, width, 10.6, fill="white",
            edge=MODULE_EDGE, radius=5.3, lw=0.5, z=4)
        label(ax, cx, cy, caption, 5.9, bold=True)
    for (sx, sy, _, _), (ex, ey, _, _) in zip(nodes, nodes[1:] + nodes[:1]):
        # Join the flat top/bottom edges, keeping all four labels clear.
        sign = np.sign(ey - sy)
        arrow(ax, [(sx + (ex - sx) * 0.25, sy + sign * 5.3),
                   (ex - (ex - sx) * 0.25, ey - sign * 5.3)], GRAPHITE, head=2.6, lw=0.66)
    line(ax, [(x + 68, y + 20), (x + 68, y + 76)], RULE, RULE_LINEWIDTH)
    notes_x = x + 73
    label(ax, notes_x, y + 25, "Track intra-DC RTT", 6.6, align="left")
    label(ax, notes_x, y + 39, "Track congestion\nhistory", 6.6, align="left")
    label(ax, notes_x, y + 56, "Estimate available\nBW " + r"$R_{\mathrm{avbl},d}$", 6.6, align="left")
    label(ax, notes_x, y + 72, "Share by source DC", 6.6, align="left")
    remaining = (w - 10 - 38) / 4
    table(ax, x + 5, y + 82, [38] + [remaining] * 4, [11, 12], [
        ["Source DC", "1", "2", r"$\cdots$", r"$N$"],
        ["Bandwidth", r"$P_{1,d}$", r"$P_{2,d}$", r"$\cdots$", r"$P_{N,d}$"],
    ])


def packet_train(ax, center_x, y, count, width, height, fill, edge):
    pitch = width + 2.0
    start = center_x - ((count - 1) * pitch + width) / 2
    for i in range(count):
        ax.add_patch(Rectangle((start + i * pitch, y - height / 2), width, height,
                               facecolor=fill, edgecolor=edge, lw=0.65, zorder=6))


def wan_link(ax, left, right, ack_y, data_y):
    t = np.linspace(0, 1, 81)
    smooth = t * t * (3 - 2 * t)
    for port, inside in [(left, left - 9), (right, right + 9)]:
        ax.plot(inside + (port - inside) * t, ack_y + (data_y - ack_y) * smooth,
                color=ACK, lw=0.9, zorder=4)
    ax.plot(left + (right - left) * t, data_y + 1.7 * np.sin(4 * np.pi * t) * np.sin(np.pi * t),
            color=DATA, lw=DATA_LINEWIDTH, zorder=4)
    label(ax, (left + right) / 2, data_y - 6.8, "WAN", bold=True)


@plt.rc_context({"font.family": "sans-serif",
                 "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"],
                 "mathtext.fontset": "stix", "pdf.fonttype": 42, "ps.fonttype": 42})
def build_overview(png_path="overview.png", pdf_path="overview.pdf"):
    # Layout coordinates are printer's points at the final paper width.
    header_y, bottom = 1.5, 244
    ack_y, data_y = 208.5, 232
    # ACK is end-to-end transport feedback. Both lanes use the same WAN link.
    lane_y = (ack_y + data_y) / 2
    width, height = PAPER_WIDTH * 72, bottom + header_y
    fig = plt.figure(figsize=(PAPER_WIDTH, height / 72), dpi=PNG_DPI, facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, width), ylim=(height, 0), aspect="equal")
    ax.axis("off")

    tx = (33, 77)
    sender = (119, 264)
    receiver = (298, 448)
    rx = (479, width - 1)
    box(ax, 0.5, lane_y, width - 1, bottom - lane_y, fill=DATA_BAND, edge="none", z=0)
    label(ax, 1.0, 101, "Control\npath", 8.5, bold=True, align="left")
    label(ax, 1.0, data_y, "Data\npath", 8.5, bold=True, align="left")
    for (left, right), caption in [(tx, "Sender\nRNIC"), (sender, "Sender-side DCI"),
                                   (receiver, "Receiver-side DCI"), (rx, "Receiver\nRNIC")]:
        frame = box(ax, left, header_y, right - left, bottom - header_y, z=1)
        title_band(ax, frame, 19, HEADER)
        label(ax, (left + right) / 2, header_y + 9.5, caption, 8.2, bold=True)

    tx_x, rx_x = np.mean(tx), np.mean(rx)
    label(ax, tx_x, 58, "Unmodified\nDCQCN", 7.8)
    line(ax, [(tx[0] + 7, 98), (tx[1] - 7, 98)], RULE, RULE_LINEWIDTH)
    label(ax, tx_x, 146, "Per-QP\nrate control", 7.8)
    label(ax, rx_x, 102, "Unmodified", 7.0)

    sx = sender[0] + 3
    sw = sender[1] - 3 - sx
    probe_y, synth_y = 24, 106
    probe_panel(ax, sx, probe_y, sw)
    synthesis_panel(ax, sx, synth_y, sw)
    for y, caption, color in [(64, "Startup CNPs\n(warm-up)", STARTUP_CNP),
                              (152, "Paced CNPs\n(rate control)", PACED_CNP)]:
        arrow(ax, [(sx, y), (tx[1], y)], color, lw=1.08)
        label(ax, (sender[0] + tx[1]) / 2, y - 10.5, caption, 6.6)
    join_x = sx + 21
    arrow(ax, [(join_x, probe_y + 66), (join_x, synth_y)], INITIAL_ALPHA, head=3.6, open_head=True)
    label(ax, join_x + 6, 98, r"$\alpha_0=0.2$", align="left")

    alloc_x, alloc_y = receiver[0] + 3, 78
    alloc_w = receiver[1] - 9 - alloc_x
    mx, my, mw, mh = receiver[0] + 24, 24, 111, 37
    module(ax, mx, my, mw, mh, "ACK & RTT monitor")
    label(ax, mx + 6, my + 20, r"ACK delivery rate ($R_{\mathrm{ack}}$)", align="left")
    label(ax, mx + 6, my + 30, r"Intra-DC RTT ($\mathrm{RTT}_{\mathrm{in}}$)", align="left")
    allocation_panel(ax, alloc_x, alloc_y, alloc_w)
    for outlet, symbol, color in [(mx + 16, r"$R_{\mathrm{ack}}$", ACK_RATE),
                                  (mx + 61, r"$\mathrm{RTT}_{\mathrm{in}}$", LOCAL_RTT)]:
        arrow(ax, [(outlet, my + mh), (outlet, alloc_y)], color, head=3.5, open_head=True)
        label(ax, outlet + 5, (my + mh + alloc_y) / 2, symbol, align="left")

    feedback_x = (sx + sw + alloc_x) / 2
    arrow(ax, [(alloc_x, 152), (sx + sw, 152)], ALLOCATION, lw=1.08)
    label(ax, feedback_x, 141, "Bandwidth\nallocation", 6.8)
    label(ax, feedback_x, 159, r"$P_{s,d}$", 8.0)

    wan_link(ax, sender[1], receiver[0], ack_y, data_y)
    line(ax, [(sender[0], ack_y), (sender[1] - 9, ack_y)], ACK, 0.9)
    line(ax, [(receiver[0] + 9, ack_y), (receiver[1], ack_y)], ACK, 0.9)
    for left, right in [(tx[1], sender[0]), (receiver[1], rx[0])]:
        arrow(ax, [(right, ack_y), (left, ack_y)], ACK, lw=0.9, open_head=True)
        local_center = (left + right) / 2
        packet_train(ax, local_center, ack_y, 2, 3.0, 2.7, "white", ACK)
        packet_train(ax, local_center, data_y, 3, 4.4, 4.0, "white", DATA)
    arrow(ax, [(tx_x, 158), (tx_x, data_y)], GRAPHITE, head=3.8)
    arrow(ax, [(tx_x, data_y), (sender[0], data_y)], DATA, lw=DATA_LINEWIDTH, head=5.4)
    line(ax, [(sender[0], data_y), (sender[1], data_y)], DATA, DATA_LINEWIDTH)
    arrow(ax, [(receiver[0], data_y), (rx[0], data_y)], DATA, lw=DATA_LINEWIDTH, head=5.4)
    label(ax, np.mean([tx[1], sender[0]]), ack_y - 6.4, "ACK packets", 6.7)
    label(ax, np.mean([tx[1], sender[0]]), data_y + 6.4, "Data packets", 6.7)

    # Sample the sender's outgoing data. The gap at the ACK crossing is intentional.
    tap, branch_y = sender[1] - 11, 194
    line(ax, [(tap, data_y), (tap, ack_y + 1.6)], CURRENT_RATE, 0.65, dashed=True)
    arrow(ax, [(tap, ack_y - 1.6), (tap, branch_y), (sx + 15, branch_y), (sx + 15, synth_y + 77)],
          CURRENT_RATE, lw=0.65, dashed=True, head=3.0, open_head=True)
    label(ax, (sx + 15 + tap) / 2, branch_y - 4.5, r"Aggregate rate $R_{s,d}$")

    # ACK arrival updates delivered bytes and completes the RTT sample for the matching data.
    ack_tap = receiver[1] - 4.5
    monitor_input_y = my + 25
    arrow(ax, [(ack_tap, ack_y), (ack_tap, monitor_input_y), (mx + mw, monitor_input_y)],
          LOCAL_RTT, lw=0.65, dashed=True, head=3.0, open_head=True)
    for x, y, color in [(tap, data_y, CURRENT_RATE), (ack_tap, ack_y, LOCAL_RTT)]:
        ax.add_patch(Circle((x, y), 1.12, facecolor="white", edgecolor=color, lw=0.65, zorder=6))

    # The local RTT runs from outgoing data at the DCI to the matching returning ACK.
    start, turn = receiver[1], rx[0] - 4.0
    mid_y = (data_y + ack_y) / 2
    radius_y = (data_y - ack_y) / 4
    theta = np.linspace(np.pi / 2, -np.pi / 2, 51)
    arc = list(zip(turn + (rx[0] - turn) * np.cos(theta), mid_y + radius_y * np.sin(theta)))
    line(ax, [(start, data_y), (start + 4, mid_y + radius_y), *arc,
              (start + 4, mid_y - radius_y), (start, ack_y)], LOCAL_RTT, lw=0.58, dashed=True)
    label(ax, np.mean([receiver[1], rx[0]]), ack_y - 9, "Intra-DC\nRTT", 6.7)

    for path in (png_path, pdf_path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(png_path, dpi=PNG_DPI)
    fig.savefig(pdf_path, format="pdf")
    plt.close(fig)
    print(f"Saved: {png_path} and {pdf_path}")


if __name__ == "__main__":
    build_overview()
