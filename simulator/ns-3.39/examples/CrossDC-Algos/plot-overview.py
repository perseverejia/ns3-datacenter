import os
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.path import Path
from matplotlib.patches import FancyBboxPatch, Circle, Rectangle, Polygon, PathPatch

INK = "#21303A"
CONTROL = "#46516A"
CONTROL_TEXT = "#2E4059"
DATA = "#086B69"
DATA_TEXT = "#353535"
ACK = "#52606A"
BORDER = "#B7C1C8"

# 与拓扑图同宽。字号、线宽均为印刷点。
FIGURE_WIDTH_IN = 7.2
PNG_DPI = 435
LANE_SIZE = 10.0
BODY_SIZE = 9.0
NOTE_SIZE = 8.25


def label(ax, x, y, string, size=BODY_SIZE, *, color=INK, bold=False, align="center"):
    return ax.text(
        x, y, string, ha=align, va="center", fontsize=size,
        color=color, fontweight="bold" if bold else "normal", linespacing=1.1, zorder=8,
    )


def add_rbox(ax, x1, y1, x2, y2, fc, ec, lw=0.9, r=0.20, zorder=2):
    """绘制无额外外扩边距的圆角矩形 (坐标即边框中心位置)"""
    box = FancyBboxPatch(
        (x1, y1),
        x2 - x1,
        y2 - y1,
        boxstyle=f"round,pad=0,rounding_size={r}",
        facecolor=fc,
        edgecolor=ec,
        linewidth=lw,
        zorder=zorder,
    )
    ax.add_patch(box)
    return box


def add_badge(ax, cx, cy, num_str, color, radius=0.315, zorder=4):
    """绘制模块编号圆标。"""
    circ = Circle((cx, cy), radius=radius, facecolor=color, edgecolor="none", zorder=zorder)
    ax.add_patch(circ)
    ax.text(
        cx,
        cy,
        num_str,
        color="#ffffff",
        fontsize=NOTE_SIZE,
        fontweight="bold",
        ha="center",
        va="center",
        zorder=zorder + 1,
    )


def draw_arrow(ax, x1, y1, x2, y2, color, lw=1.25, dashed=False, head_len=0.25, head_wid=0.32, zorder=4):
    """绘制带实心三角箭头的直线（虚线模式下箭头保持实心不破碎）"""
    dx, dy = x2 - x1, y2 - y1
    length = np.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    px, py = -uy, ux

    # 箭杆终点退到箭头底边中心，防止线条刺穿矢量箭头尖端
    bx, by = x2 - ux * head_len, y2 - uy * head_len
    ls = (0, (3.7, 1.6)) if dashed else "-"
    ax.plot(
        [x1, bx],
        [y1, by],
        color=color,
        linewidth=lw,
        linestyle=ls,
        solid_capstyle="round",
        dash_capstyle="round",
        zorder=zorder,
    )

    head = Polygon(
        [
            (x2, y2),
            (bx + px * (head_wid / 2.0), by + py * (head_wid / 2.0)),
            (bx - px * (head_wid / 2.0), by - py * (head_wid / 2.0)),
        ],
        closed=True,
        facecolor=color,
        edgecolor=color,
        linewidth=lw,
        joinstyle="round",
        zorder=zorder + 1,
    )
    ax.add_patch(head)


def packet_train(ax, center_x, y, *, count, width, height, fill, edge="none"):
    """沿转发线居中绘制一组等间距的报文。"""
    pitch = width + 0.16
    left = center_x - ((count - 1) * pitch + width) / 2
    for i in range(count):
        ax.add_patch(Rectangle(
            (left + i * pitch, y - height / 2), width, height,
            facecolor=fill, edgecolor=edge, linewidth=0.65, zorder=6,
        ))


def core_module(ax, left, right, y, number, title):
    box = add_rbox(ax, left, y - 0.70, right, y + 0.70, "#ECF1F7", "#536883",
                   lw=0.95, r=0.13, zorder=3).get_bbox()
    add_badge(ax, left + 0.42, y, number, "#405774", radius=0.255)
    label(ax, left + 0.83, y, title, bold=True, align="left")
    return box


def wan_link(ax, sender, receiver, data_y, ack_y):
    """两端分画 Data 和 ACK；DCI 外框之间以一个波形表示共享的 WAN 链路。"""
    middle_y = (data_y + ack_y) / 2
    for local_port, wan_port in [(sender.x0, sender.x1), (receiver.x1, receiver.x0)]:
        bend = 0.65 if wan_port > local_port else -0.65
        for y, color, lw in [(data_y, DATA, 1.25), (ack_y, ACK, 0.85)]:
            vertices = [(local_port, y), (wan_port - bend, y),
                        (wan_port - bend / 2, y), (wan_port - bend / 2, middle_y),
                        (wan_port, middle_y)]
            path = Path(vertices, [Path.MOVETO, Path.LINETO, Path.CURVE4, Path.CURVE4, Path.CURVE4])
            ax.add_patch(PathPatch(path, fill=False, edgecolor=color, lw=lw, capstyle="round", zorder=4))

    t = np.linspace(0, 1, 181)
    x = sender.x1 + (receiver.x0 - sender.x1) * t
    # 两端的水平切线与 DCI 端口平滑相接。
    y = middle_y + 0.22 * np.sin(6 * np.pi * t) * np.sin(np.pi * t)
    ax.plot(x, y, color="#42676B", lw=1.35, solid_capstyle="round", zorder=4)
    label(ax, (sender.x1 + receiver.x0) / 2, middle_y - 0.65, "WAN", color=DATA_TEXT)


def local_rtt_loop(ax, left, right, data_y, ack_y):
    """从 DCI 的 Data 出口画到 RNIC，再回到同一 DCI 的 ACK 入口。"""
    separation = ack_y - data_y
    outbound_y = data_y + 0.26 * separation
    return_y = ack_y - 0.24 * separation
    turn = right - 0.39
    # 三次 Bézier 曲线在中点恰与 RNIC 边界相接。
    control_x = turn + (right - turn) * 4 / 3
    vertices = [
        (left, data_y), (left + 0.24, outbound_y), (turn, outbound_y),
        (control_x, outbound_y), (control_x, return_y), (turn, return_y),
        (left + 0.24, return_y), (left, ack_y),
    ]
    codes = [Path.MOVETO, Path.LINETO, Path.LINETO, Path.CURVE4,
             Path.CURVE4, Path.CURVE4, Path.LINETO, Path.LINETO]
    ax.add_patch(PathPatch(Path(vertices, codes), fill=False, edgecolor=CONTROL,
                           lw=0.75, linestyle=(0, (3, 2)), zorder=5))


@plt.rc_context({"font.family": "sans-serif",
                 "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"],
                 "mathtext.fontset": "stix", "pdf.fonttype": 42, "ps.fonttype": 42})
def build_overview(png_path="overview.png", pdf_path="overview.pdf"):
    width, height = 31.32, 10.68
    fig = plt.figure(figsize=(FIGURE_WIDTH_IN, FIGURE_WIDTH_IN * height / width),
                     dpi=PNG_DPI, facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, width), ylim=(height, 0), aspect="equal")
    ax.axis("off")

    # 一套物理边界贯穿两个泳道，RNIC 和 DCI 都只标一次。
    header_bottom = 1.44
    add_rbox(ax, 0.10, 6.88, 31.22, 10.49, "#EFEFEF", "none", lw=0, zorder=0)
    label(ax, 0.13, 3.91, "Control\npath", LANE_SIZE, bold=True, color=CONTROL_TEXT, align="left")
    label(ax, 0.13, 8.68, "Data\npath", LANE_SIZE, bold=True, color=DATA_TEXT, align="left")

    devices = []
    for left, right, title in [
        (2.36, 5.19, "Sender\nRNIC"),
        (8.40, 14.65, "Sender-side DCI"),
        (17.72, 25.92, "Receiver-side DCI"),
        (28.42, 31.18, "Receiver\nRNIC"),
    ]:
        frame = add_rbox(ax, left, 0.12, right, 10.49, "none", BORDER,
                         lw=0.65, r=0.13, zorder=1)
        box = frame.get_bbox()
        header = Rectangle((left, box.y0), box.width, header_bottom - box.y0,
                           facecolor="#DDECF7", edgecolor="none", zorder=0.5)
        header.set_clip_path(frame)
        ax.add_patch(header)
        ax.plot([left, right], [header_bottom, header_bottom], color=BORDER, lw=0.55, zorder=1)
        label(ax, (left + right) / 2, 0.81, title, bold=True)
        devices.append(box)
    tx, sender, receiver, rx = devices

    # 核心设计采用同一实线强调色；普通监测功能使用细灰框。
    probe_y, synth_y = 2.52, 4.93
    probe = core_module(ax, sender.x0 + 0.22, sender.x1 - 0.99, probe_y,
                        "1", "Bounded probe\n& warm-up")
    synth = core_module(ax, probe.x0, probe.x1, synth_y, "3", "Table-driven\nCNP synthesis")
    allocate = core_module(ax, receiver.x0 + 0.20, receiver.x0 + 4.25, synth_y,
                           "2", "Per-DIP BW\nallocation")
    monitor = add_rbox(ax, receiver.x1 - 3.40, probe.y0, receiver.x1 - 0.20, probe.y1,
                       "white", BORDER, lw=0.60, r=0.13, zorder=3).get_bbox()
    monitor_x = (monitor.x0 + monitor.x1) / 2
    label(ax, monitor_x, probe_y, "ACK & RTT\nmonitor")

    tx_x = (tx.x0 + tx.x1) / 2
    rx_x = (rx.x0 + rx.x1) / 2
    label(ax, tx_x, 2.80, "Unmodified\nDCQCN", NOTE_SIZE)
    label(ax, tx_x, 4.91, "Per-QP\nrate control", NOTE_SIZE)
    label(ax, rx_x, 3.82, "Unmodified", NOTE_SIZE)
    for origin, y, caption in [(probe, probe_y, "Startup CNPs"), (synth, synth_y, "Paced CNPs")]:
        draw_arrow(ax, origin.x0, y, tx.x1 + 0.02, y, CONTROL, lw=0.90, head_len=0.19, head_wid=0.23)
        label(ax, (tx.x1 + sender.x0) / 2, y - 0.42, caption, NOTE_SIZE, color=CONTROL_TEXT)
    draw_arrow(ax, probe.x0 + 0.63, probe.y1, synth.x0 + 0.63, synth.y0 - 0.02,
               CONTROL, lw=0.75, head_len=0.15, head_wid=0.19)

    # 带宽份额只输入模块 3。监测结果来自模块 2 右侧的本机监测器。
    feedback_x = (sender.x1 + receiver.x0) / 2
    draw_arrow(ax, allocate.x0, synth_y, synth.x1 + 0.02, synth_y, CONTROL,
               lw=1.0, head_len=0.22, head_wid=0.25)
    label(ax, feedback_x, synth_y - 0.72, "Bandwidth\nshare", NOTE_SIZE, color=CONTROL_TEXT)
    label(ax, feedback_x, synth_y + 0.43, r"$P_{s,d}$", color=CONTROL_TEXT)
    ax.plot([monitor_x, monitor_x], [monitor.y1, synth_y], color=CONTROL, lw=0.85, zorder=4)
    draw_arrow(ax, monitor_x, synth_y, allocate.x1 + 0.02, synth_y, CONTROL,
               lw=0.85, head_len=0.17, head_wid=0.21)
    measure_x = (monitor_x + allocate.x1) / 2
    label(ax, measure_x, synth_y - 0.42, r"$R_{\mathrm{ack}}$", color=CONTROL_TEXT)
    label(ax, measure_x, synth_y + 0.42, r"$\mathrm{RTT}_{\mathrm{in}}$", color=CONTROL_TEXT)

    # 本地链路标出报文和方向；跨域段只画共享的物理链路。
    ack_y, data_y = 8.36, 9.51
    wan_link(ax, sender, receiver, data_y, ack_y)
    ax.plot([tx_x, tx.x1], [data_y, data_y], color=DATA, lw=1.25, zorder=4)
    draw_arrow(ax, tx_x, 5.66, tx_x, data_y - 0.03, CONTROL,
               lw=0.80, head_len=0.18, head_wid=0.21)
    for left, right in [(tx.x1, sender.x0), (receiver.x1, rx.x0)]:
        draw_arrow(ax, left, data_y, right - 0.02, data_y, DATA, lw=1.25, head_len=0.20, head_wid=0.25)
        draw_arrow(ax, right, ack_y, left + 0.02, ack_y, ACK, lw=0.85, head_len=0.18, head_wid=0.22)
        center = (left + right) / 2
        packet_train(ax, center, data_y, count=3, width=0.40, height=0.32, fill="#CCE6E2", edge="#578D88")
        packet_train(ax, center, ack_y, count=2, width=0.29, height=0.20, fill="white", edge=ACK)

    local_tx_x = (tx.x1 + sender.x0) / 2
    label(ax, local_tx_x, ack_y - 0.50, "ACK packets", NOTE_SIZE, color=DATA_TEXT)
    label(ax, local_tx_x, data_y + 0.50, "Data packets", NOTE_SIZE, color=DATA_TEXT)

    # RTT 是从 DCI 发出 Data 至对应 ACK 回到同一 DCI 的区间。
    local_rtt_loop(ax, receiver.x1, rx.x0, data_y, ack_y)
    label(ax, (receiver.x1 + rx.x0) / 2, ack_y - 0.79, "Intra-DC\nRTT (µs)", NOTE_SIZE, color=DATA_TEXT)

    # 发送侧只采样 Data；跨过 ACK 和带宽反馈线时留白，避免误读为采样点。
    send_tap_x = sender.x1 - 0.75
    bytes_y, rate_y = 3.95, 6.40
    sample_style = dict(color=CONTROL, lw=0.65, linestyle=(0, (3.6, 2.4)), zorder=4)
    for start, end in [(data_y, ack_y + 0.14), (ack_y - 0.14, synth_y + 0.14),
                       (synth_y - 0.14, bytes_y)]:
        ax.plot([send_tap_x, send_tap_x], [start, end], **sample_style)
    for branch_y, port_x, box, caption, size in [
        (bytes_y, probe.x0 + 2.50, probe, "Sent bytes", NOTE_SIZE),
        (rate_y, synth.x0 + 0.38, synth, r"Aggregate rate $R_{s,d}$", BODY_SIZE),
    ]:
        ax.plot([port_x, send_tap_x], [branch_y, branch_y], **sample_style)
        draw_arrow(ax, port_x, branch_y, port_x, box.y1 + 0.02, CONTROL, lw=0.65,
                   dashed=True, head_len=0.13, head_wid=0.16)
        label(ax, (port_x + send_tap_x) / 2, (branch_y + box.y1) / 2 + 0.05,
              caption, size, color=CONTROL_TEXT)

    # 接收侧仅在 DCI 本地取 Data 出队与 ACK 到达的样本。
    recv_tap_x = monitor.x1 - 0.37
    draw_arrow(ax, recv_tap_x, data_y, recv_tap_x, monitor.y1 + 0.02, CONTROL,
               lw=0.65, dashed=True, head_len=0.14, head_wid=0.17)
    label(ax, recv_tap_x - 0.20, rate_y - 0.29, "Data / ACK samples", NOTE_SIZE, color=CONTROL_TEXT, align="right")
    for x, y in [(send_tap_x, data_y), (send_tap_x, rate_y), (recv_tap_x, data_y), (recv_tap_x, ack_y)]:
        ax.add_patch(Circle((x, y), 0.07, fc="white", ec=CONTROL, lw=0.75, zorder=7))

    for out_path in (png_path, pdf_path):
        out_dir = os.path.dirname(out_path)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)

    fig.savefig(png_path, dpi=PNG_DPI)
    fig.savefig(pdf_path, format="pdf")
    plt.close(fig)
    print(f"Saved: {png_path} and {pdf_path}")


if __name__ == "__main__":
    # 默认输出到当前目录；若直接放入论文工程，也可改为 "figure/overview.pdf"
    build_overview(png_path="overview.png", pdf_path="overview.pdf")
