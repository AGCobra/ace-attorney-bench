"""Open-weight models: main-version solve rate against parameter count (text mode, 120 cross-examinations).

    python3 charts/params_chart.py           # writes charts/params_main.png

Scores are read from results/ (same loader as all_results.py). Parameter counts are the ones each model's
Hugging Face card states (read 2026-12-01).
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FixedLocator, NullLocator  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from all_results import load, rate, SURF, INK, INK2, MUTED, GRID  # noqa: E402

# total / active parameters, in billions, as stated on the Hugging Face model cards
PARAMS = {
    "nvidia/nemotron-3.5-lightning:free": ("Nemotron 3.5 Lightning", 30, 3),     # 30B total / 3B active
    "minimax/minimax-m3.1-flash": ("MiniMax M3.1 Flash", 428, 23),               # ~428B total; 23B activated
    "nvidia/nemotron-3-ultra-550b-a55b:free": ("Nemotron 3 Ultra", 550, 55),     # 550B total / 55B active
    # DeepSeek-V4.1-Flash card (the -1017 card is a minor update of it): 552B backbone parameters plus 196B
    # Engram conditional memory (sparsely accessed via token lookup) = 748B; 16B active in decode (8B in prefill)
    "deepseek/deepseek-v4.1-flash-1017": ("DeepSeek V4.1 Flash", 748, 16),
}
SUB = {}  # second label line, where the plain "total · active" needs more detail
COLOR = "#d9541e"  # the open-weight orange of release_chart.py
# label block per model: (dx, dy of the block's middle, in points; horizontal alignment). Labels in the 400-750B
# cluster fan out in the dots' own left-to-right order (left / above / right), so no label reaches past a
# neighbour and suggests a different parameter count.
PLACE = {
    "minimax/minimax-m3.1-flash": (-12, -1, "right"),
    "nvidia/nemotron-3-ultra-550b-a55b:free": (0, 24, "center"),
}
# 0-penalty chart: MiniMax drops well below Nemotron 3 Ultra, so Nemotron's label can sit on its left
PLACE_CLEAN = {
    "minimax/minimax-m3.1-flash": (-12, -1, "right"),
    "nvidia/nemotron-3-ultra-550b-a55b:free": (-12, -1, "right"),
}


def main(variant="main", out=None, clean=False):
    runs = load()
    value_of = (lambda r: 100 * r["clean"] / r["finished"]) if clean else rate
    pts = [(m, PARAMS[m], value_of(r)) for (m, v, mode), r in runs.items()
           if mode == "text" and v == variant and m in PARAMS]
    lo, hi = (20, 80) if clean else (40, 80)
    W, H = 1400, 820
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=SURF)
    ax = fig.add_axes([0.075, 0.13, 0.88, 0.66], facecolor=SURF)
    ax.set_xscale("log")
    ax.set_xlim(15, 2000)
    ax.set_ylim(lo, hi)
    for s in ax.spines.values():
        s.set_visible(False)
    ticks = [20, 50, 100, 200, 500, 1000]
    ax.xaxis.set_major_locator(FixedLocator(ticks))
    ax.xaxis.set_minor_locator(NullLocator())
    ax.set_xticklabels([f"{t // 1000}T" if t >= 1000 else f"{t}B" for t in ticks])
    ax.set_yticks(range(lo, hi + 1, 10))
    ax.set_yticklabels([f"{y}%" for y in range(lo, hi + 1, 10)])
    ax.tick_params(length=0, colors=MUTED, labelsize=10, pad=6)
    ax.grid(True, color=GRID, lw=0.8, zorder=0)
    ax.set_axisbelow(True)
    ax.set_ylabel("Solved with 0 penalties" if clean else "Cross-examinations solved", color=INK2, fontsize=10.5, labelpad=10)
    ax.set_xlabel("Total parameters (log scale)", color=INK2, fontsize=10.5, labelpad=8)

    for m, (name, total, active), y in pts:
        ax.scatter([total], [y], s=150, color=COLOR, edgecolors=SURF, linewidths=2, zorder=4)
        dx, dy, ha = (PLACE_CLEAN if clean else PLACE).get(m, (12, -1, "left"))
        ax.annotate(f"{name}  {y:.0f}%", (total, y), xytext=(dx, dy + 7), textcoords="offset points",
                    ha=ha, va="center", fontsize=11, color=INK, zorder=5)
        ax.annotate(SUB.get(m, f"{total}B total · {active}B active"), (total, y), xytext=(dx, dy - 7),
                    textcoords="offset points",
                    ha=ha, va="center", fontsize=9, color=MUTED, zorder=5)

    fig.text(0.04, 1 - 40 / H, "Ace Attorney Bench", fontsize=17, color=INK, fontweight="bold", va="top")
    line1 = ("Open-weight models: share of the 120 text-mode cross-examinations solved with 0 penalties (no wrong "
             "presentation); every character, place and item renamed and reworded." if clean else
             "Open-weight models: share of the 120 text-mode cross-examinations solved; every character, place and "
             "item renamed and reworded.")
    fig.text(0.04, 1 - 82 / H, line1, fontsize=10.5, color=INK2, va="top")
    fig.text(0.04, 1 - 106 / H, "Max 5 penalties, 40 actions per cross-examination; default reasoning effort. "
             "Parameter counts as stated on each model's Hugging Face card.", fontsize=10.5, color=INK2, va="top")
    out = out or Path(__file__).with_name(f"params_{'clean_' if clean else ''}{variant}.png")
    fig.savefig(out, dpi=200, facecolor=SURF)
    print(f"wrote {out.relative_to(Path(__file__).resolve().parent.parent)}")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(*(args[:1] or ["main"]), clean="--clean" in sys.argv)
