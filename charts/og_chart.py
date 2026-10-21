import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyBboxPatch

import sys
from pathlib import Path

VARIANT = sys.argv[1] if len(sys.argv) > 1 else "og"     # "og" (V1) or "main" (renamed)
data = json.load(open(Path(__file__).with_name(f"{VARIANT}_results.json")))
rows = sorted(data.items(), key=lambda kv: -kv[1]["solved"])   # best on top
SURF, INK, INK2, MUTED, GRID, BASE = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"
CLEAN, PEN = "#256abf", "#86b6ef"     # ordinal blue ramp (validated --ordinal)
TOTAL = 120

W, H, DPI = 1400, 760, 200            # pixels at 1x (rendered at 2x below)
fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=SURF)
ax = fig.add_axes([0.205, 0.13, 0.70, 0.60], facecolor=SURF)
n = len(rows)
ax.set_xlim(0, TOTAL)
ax.set_ylim(n - 0.5, -0.5)

# pixel geometry: bar thickness 24px, 2px surface gap, 4px rounded data end
ax_w_px = ax.get_position().width * W
ax_h_px = ax.get_position().height * H
x_per_px = TOTAL / ax_w_px
y_per_px = n / ax_h_px
bar_h = 24 * y_per_px
gap = 2 * x_per_px
r_px = 4

for x in range(0, TOTAL + 1, 20):
    ax.axvline(x, color=GRID if x else BASE, lw=0.8 if x else 1.2, zorder=0)

for i, (name, d) in enumerate(rows):
    c, s = d["clean"], d["solved"]
    y0 = i - bar_h / 2
    ax.add_patch(Rectangle((0, y0), c, bar_h, color=CLEAN, lw=0, zorder=2))
    ax.text(c - 1.2, i, str(c), va="center", ha="right", fontsize=11, color="#ffffff", fontweight="semibold",
            zorder=3)
    seg_x, seg_w = c + gap, s - c - gap
    rnd = FancyBboxPatch((seg_x, y0), seg_w, bar_h, boxstyle=f"round,pad=0,rounding_size={r_px * x_per_px}",
                         mutation_aspect=y_per_px / x_per_px, color=PEN, lw=0, zorder=2)
    ax.add_patch(rnd)
    ax.add_patch(Rectangle((seg_x, y0), max(seg_w - r_px * x_per_px * 1.5, 0), bar_h, color=PEN, lw=0, zorder=2))
    ax.text(s + 1.5, i, f"{s}/{TOTAL}  ·  {s / TOTAL:.0%}", va="center", ha="left", fontsize=12.5, color=INK,
            fontweight="semibold", zorder=3)
    sub = "high reasoning" if d.get("effort") == "high" else "default reasoning"
    ax.text(-2.5, i - 0.12, name, va="center", ha="right", fontsize=12.5, color=INK, zorder=3)
    ax.text(-2.5, i + 0.2, sub, va="center", ha="right", fontsize=9.5, color=MUTED, zorder=3)

ax.set_yticks([])
ax.set_xticks(range(0, TOTAL + 1, 20))
ax.tick_params(axis="x", colors=MUTED, labelsize=10, length=0, pad=6)
for sp in ax.spines.values():
    sp.set_visible(False)
ax.set_xlabel("Cross-examinations solved (of 120, text mode)", color=INK2, fontsize=10.5, labelpad=8)

fig.text(0.04, 0.93, "Ace Attorney Bench" + (" V2" if VARIANT == "main" else ""), fontsize=17, color=INK,
         fontweight="bold")
fig.text(0.04, 0.885, "Cross-examinations solved per model; darker part = solved without a single penalty. "
         "Max 5 penalties, 40 actions.", fontsize=10.5, color=INK2)
if VARIANT == "main":
    fig.text(0.04, 0.85, "Renamed version: every character, place and item renamed; same testimonies and contradictions.",
             fontsize=10.5, color=INK2)
# legend (two swatches, text in ink)
lx, ly = 0.205, 0.785 if VARIANT == "main" else 0.80
for k, (col, lab) in enumerate([(CLEAN, "Solved with no penalties"), (PEN, "Solved after one or more penalties")]):
    x = lx + k * 0.25
    fig.patches.append(Rectangle((x, ly), 0.012, 0.022, transform=fig.transFigure, color=col, lw=0))
    fig.text(x + 0.018, ly + 0.011, lab, va="center", fontsize=10.5, color=INK2)
out = Path(__file__).with_name(f"{VARIANT}_results.png")
fig.savefig(out, dpi=DPI, facecolor=SURF)
print(out)
