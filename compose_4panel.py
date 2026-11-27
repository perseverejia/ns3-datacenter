#!/usr/bin/env python3
"""四宫格拼接：DCIEXT/DCQCN × 1跨1内/2跨 的 TXRATE 图"""
from PIL import Image, ImageDraw, ImageFont

E = "/home/gj/ns3/simulator/ns-3.39/examples/CrossDC-Algos/results/evaluation"
panels = [
    (f"{E}/dciext_1c1i_p02.png",   "DCIEXT  1 Cross + 1 Intra  (FCT 65.1 / 58.9 ms)"),
    (f"{E}/dciext_2cross_p02.png", "DCIEXT  2 Cross              (FCT 66.1 / 65.9 ms)"),
    (f"{E}/dcqcn_1c1i_p02.png",    "DCQCN   1 Cross + 1 Intra  (FCT 71.9 / 118.8 ms)"),
    (f"{E}/dcqcn_2cross_p02.png",  "DCQCN   2 Cross              (FCT 103.6 / 107.6 ms)"),
]
imgs = [Image.open(p) for p, _ in panels]
w, h = imgs[0].size
BAR = 44
canvas = Image.new("RGB", (w * 2 + 12, (h + BAR) * 2 + 12), "white")
try:
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 26)
except OSError:
    font = ImageFont.load_default()
d = ImageDraw.Draw(canvas)
pos = [(0, 0), (w + 12, 0), (0, h + BAR + 12), (w + 12, h + BAR + 12)]
for img, (px, py), (_, label) in zip(imgs, pos, panels):
    d.rectangle([px, py, px + w, py + BAR - 4], fill=(235, 235, 235))
    d.text((px + 10, py + 6), label, fill="black", font=font)
    canvas.paste(img, (px, py + BAR))
OUT = f"{E}/fourpanel_dciext_dcqcn_300m.png"
canvas.save(OUT)
print("Saved:", OUT)
