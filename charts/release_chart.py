"""Solve rate against model release date, one chart per variant (text mode, 120 cross-examinations).

    python3 charts/release_chart.py          # writes charts/release_main.png
    python3 charts/release_chart.py og main  # either or both variants
    python3 charts/release_chart.py --clean og main   # solved with 0 penalties: charts/release_clean_<variant>.png
    python3 charts/release_chart.py --pair            # both side by side, same y scale: charts/release_pair_main.png

Scores are read from results/ (same loader as all_results.py). Release date = the day OpenRouter first
listed the model (its models API `created` field, read 2026-12-01).
"""
import math
import sys
from datetime import date
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from all_results import load, rate, SURF, INK, INK2, MUTED, GRID  # noqa: E402

RELEASED = {  # OpenRouter `created`, UTC date
    "anthropic/claude-sonnet-4.5": date(2025, 9, 29),
    "anthropic/claude-opus-4.5": date(2025, 11, 24),
    "nvidia/nemotron-3-ultra-550b-a55b:free": date(2026, 6, 4),
    "nvidia/nemotron-3.5-lightning:free": date(2026, 8, 11),
    "anthropic/claude-opus-5.5": date(2026, 9, 22),
    "anthropic/claude-sonnet-5.5": date(2026, 9, 28),
    "anthropic/claude-haiku-5.5": date(2026, 10, 7),
    "deepseek/deepseek-v4.1-flash-1017": date(2026, 10, 17),
    "minimax/minimax-m3.1-flash": date(2026, 10, 19),
    "anthropic/claude-fable-5.2": date(2026, 11, 9),
}
SHORT = {
    "anthropic/claude-sonnet-4.5": "Claude Sonnet 4.5",
    "anthropic/claude-opus-4.5": "Claude Opus 4.5",
    "nvidia/nemotron-3-ultra-550b-a55b:free": "Nemotron 3 Ultra",
    "nvidia/nemotron-3.5-lightning:free": "Nemotron 3.5 Lightning",
    "anthropic/claude-opus-5.5": "Claude Opus 5.5",
    "anthropic/claude-sonnet-5.5": "Claude Sonnet 5.5",
    "anthropic/claude-haiku-5.5": "Claude Haiku 5.5",
    "deepseek/deepseek-v4.1-flash-1017": "DeepSeek V4.1 Flash",
    "minimax/minimax-m3.1-flash": "MiniMax M3.1 Flash",
    "anthropic/claude-fable-5.2": "Claude Fable 5.2",
}
CLAUDE, OTHER = "#257de0", "#d9541e"  # blue / deep orange: all-pairs normal-vision ΔE 33.4, CVD 27.2, both >= 3:1

# label position per (model, variant): (dx px, dy px, horizontal alignment); default: right of the dot
PLACE = {
    ("anthropic/claude-sonnet-4.5", "og"): (12, -12, "left"),
    ("anthropic/claude-sonnet-4.5", "main"): (12, -12, "left"),
    ("anthropic/claude-opus-4.5", "og"): (-12, 0, "right"),
    ("anthropic/claude-opus-4.5", "main"): (-12, 0, "right"),
    ("anthropic/claude-opus-5.5", "og"): (-12, 11, "right"),
    ("anthropic/claude-opus-5.5", "main"): (-12, 11, "right"),
    ("anthropic/claude-sonnet-5.5", "og"): (-12, -14, "right"),
    ("anthropic/claude-sonnet-5.5", "main"): (-12, 0, "right"),
    ("anthropic/claude-haiku-5.5", "og"): (-12, 0, "right"),
    ("anthropic/claude-haiku-5.5", "main"): (-12, 4, "right"),
    ("deepseek/deepseek-v4.1-flash-1017", "og"): (12, 10, "left"),
    ("deepseek/deepseek-v4.1-flash-1017", "main"): (12, 8, "left"),
    ("minimax/minimax-m3.1-flash", "og"): (12, -6, "left"),
    ("minimax/minimax-m3.1-flash", "main"): (12, -6, "left"),
    ("anthropic/claude-fable-5.2", "og"): (0, 15, "center"),
    ("anthropic/claude-fable-5.2", "main"): (0, 15, "center"),
}
# label positions for the 0-penalty charts (the dots sit elsewhere); default: right of the dot
PLACE_CLEAN = {
    ("anthropic/claude-sonnet-4.5", "og"): (0, 15, "center"),
    ("anthropic/claude-sonnet-4.5", "main"): (12, -12, "left"),
    ("anthropic/claude-opus-4.5", "main"): (-12, 0, "right"),
    ("anthropic/claude-sonnet-5.5", "og"): (-12, 10, "right"),
    ("anthropic/claude-opus-5.5", "main"): (-12, 10, "right"),
    ("nvidia/nemotron-3-ultra-550b-a55b:free", "main"): (12, -12, "left"),
    ("anthropic/claude-fable-5.2", "og"): (0, 15, "center"),
    ("anthropic/claude-fable-5.2", "main"): (0, 15, "center"),
}
CLEAN_NAMES = {"og": "OG version", "main": "Reworded version"}
TITLES = {
    "og": ("OG version", "the original game text"),
    "main": ("Main version", "every character, place and item renamed and reworded; same testimonies and contradictions"),
}


def points(runs, variant, clean):
    value_of = (lambda r: 100 * r["clean"] / r["finished"]) if clean else rate
    return [(model, RELEASED[model], value_of(r), r) for (model, v, mode), r in runs.items()
            if mode == "text" and v == variant and model in RELEASED]


def draw(ax, pts, variant, clean, lo, hi, ylabel=True):
    """Dots, labels and the Anthropic frontier on one axes."""
    ax.set_xlim(date(2025, 8, 1), date(2026, 12, 31))
    ax.set_ylim(lo, hi)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_yticks(range(lo, hi + 1, 10))
    ax.set_yticklabels([f"{y}%" for y in range(lo, hi + 1, 10)])
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(1, 4, 7, 10)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.tick_params(length=0, colors=MUTED, labelsize=10, pad=6)
    ax.grid(True, color=GRID, lw=0.8, zorder=0)
    ax.set_axisbelow(True)
    if ylabel:
        ax.set_ylabel("Solved with 0 penalties" if clean else "Cross-examinations solved", color=INK2, fontsize=10.5,
                      labelpad=10)
    ax.set_xlabel("Model release date", color=INK2, fontsize=10.5, labelpad=8)

    # Anthropic frontier: the best Claude model available at each release date (each new high score)
    frontier, best = [], -1
    for model, d, y, r in sorted((p for p in pts if p[0].startswith("anthropic/")), key=lambda p: p[1]):
        if y > best:
            frontier.append((d, y))
            best = y
    if len(frontier) > 1:
        ax.plot([d for d, _ in frontier], [y for _, y in frontier], color=CLAUDE, lw=2, zorder=3,
                solid_capstyle="round", solid_joinstyle="round")
        disp = [ax.transData.transform((mdates.date2num(d), y)) for d, y in frontier]
        k = max(range(len(disp) - 1), key=lambda i: math.dist(disp[i], disp[i + 1]))  # longest segment
        (x0, y0), (x1, y1) = disp[k], disp[k + 1]
        angle = math.degrees(math.atan2(y1 - y0, x1 - x0))
        (d0, v0), (d1, v1) = frontier[k], frontier[k + 1]
        mid = (mdates.num2date((mdates.date2num(d0) + mdates.date2num(d1)) / 2), (v0 + v1) / 2)
        ax.annotate("Anthropic frontier", mid, xytext=(-7 * math.sin(math.radians(angle)), 7 * math.cos(math.radians(angle))),
                    textcoords="offset points", rotation=angle, rotation_mode="anchor", ha="center", va="bottom",
                    fontsize=11, color=INK2, fontweight="semibold", zorder=5)

    for model, d, y, r in pts:
        color = CLAUDE if model.startswith("anthropic/") else OTHER
        partial = r["finished"] < r["total"] - 1  # one task left unscored still counts as a full run
        ax.scatter([d], [y], s=150, color=SURF if partial else color, edgecolors=color if partial else SURF,
                   linewidths=2.4 if partial else 2, zorder=4)
        dx, dy, ha = (PLACE_CLEAN if clean else PLACE).get((model, variant), (12, 0, "left"))
        name = SHORT[model]
        value = f"{y:.0f}%" + (f"  (stopped at {r['finished']}/{r['total']})" if partial else "")
        ax.annotate(f"{name}  {value}", (d, y), xytext=(dx, dy), textcoords="offset points",
                    ha=ha, va="center", fontsize=11, color=INK, zorder=5)


def legend(fig, pts, x, y):
    handles = [Line2D([], [], ls="", marker="o", ms=10, mfc=CLAUDE, mec=SURF, mew=1.5, label="Claude"),
               Line2D([], [], ls="", marker="o", ms=10, mfc=OTHER, mec=SURF, mew=1.5, label="Open weight"),
               Line2D([], [], color=CLAUDE, lw=2, label="Anthropic frontier")]
    if any(r["finished"] < r["total"] - 1 for _, _, _, r in pts):
        handles.append(Line2D([], [], ls="", marker="o", ms=9, mfc=SURF, mec=MUTED, mew=2,
                              label="Run stopped early (rate over the tasks it finished)"))
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(x, y), ncol=len(handles), frameon=False,
               fontsize=10.5, labelcolor=INK2, handletextpad=0.4, columnspacing=2.2)


def chart(variant, runs, out, clean=False, ylim=None):
    pts = points(runs, variant, clean)
    W, H = 1400, 820
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=SURF)
    ax = fig.add_axes([0.075, 0.13, 0.88, 0.61], facecolor=SURF)
    lo, hi = ylim or ((10, 80) if clean else (40, 100))
    draw(ax, pts, variant, clean, lo, hi)

    title, sub = TITLES[variant]
    fig.text(0.04, 1 - 40 / H, "Ace Attorney Bench", fontsize=17, color=INK,
             fontweight="bold", va="top")
    if clean:
        line1 = (f"{CLEAN_NAMES[variant]}: share of the 120 text-mode cross-examinations solved with 0 penalties, "
                 "i.e. without a single wrong presentation.")
        line2 = (f"{sub[0].upper() + sub[1:]}. Max 5 penalties, 40 actions; Claude models at high reasoning effort, "
                 "others at their default.")
    else:
        line1 = f"Share of the 120 text-mode cross-examinations solved; {sub}."
        line2 = ("Max 5 penalties, 40 actions per cross-examination; Claude models at high reasoning effort, "
                 "others at their default.")
    fig.text(0.04, 1 - 82 / H, line1, fontsize=10.5, color=INK2, va="top")
    fig.text(0.04, 1 - 106 / H, line2, fontsize=10.5, color=INK2, va="top")
    legend(fig, pts, 0.075, 1 - 132 / H)
    fig.savefig(out, dpi=200, facecolor=SURF)
    print(f"wrote {out.relative_to(Path(__file__).resolve().parent.parent)}")


def pair(variant, runs, out, lo=20, hi=100):
    """Penalties allowed and 0 penalties side by side, on the same y scale."""
    W, H = 2700, 900
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=SURF)
    panels = [(False, "Penalties allowed", "every win counts, even after wrong presentations"),
              (True, "0 penalties", "only wins without a single wrong presentation")]
    left, width, gap, bottom, height = 0.045, 0.43, 0.07, 0.11, 0.6
    allpts = []
    for i, (clean, head, note) in enumerate(panels):
        x0 = left + i * (width + gap)
        ax = fig.add_axes([x0, bottom, width, height], facecolor=SURF)
        pts = points(runs, variant, clean)
        allpts += pts
        draw(ax, pts, variant, clean, lo, hi, ylabel=False)
        if i == 0:
            ax.set_ylabel("Cross-examinations solved", color=INK2, fontsize=10.5, labelpad=10)
        top = bottom + height
        t = fig.text(x0, top + 22 / H, head, fontsize=13, color=INK, fontweight="semibold", va="bottom")
        right = t.get_window_extent(renderer=fig.canvas.get_renderer()).x1  # measured, so the note never overlaps
        fig.text((right + 12) / fig.bbox.width, top + 23 / H, note, fontsize=10.5, color=MUTED, va="bottom")
    title, sub = TITLES[variant]
    fig.text(0.025, 1 - 40 / H, "Ace Attorney Bench", fontsize=17, color=INK, fontweight="bold", va="top")
    fig.text(0.025, 1 - 82 / H, f"{CLEAN_NAMES[variant]}: share of the 120 text-mode cross-examinations solved; "
             f"{sub}.", fontsize=10.5, color=INK2, va="top")
    fig.text(0.025, 1 - 106 / H, "Max 5 penalties, 40 actions per cross-examination; Claude models at high reasoning "
             "effort, others at their default.", fontsize=10.5, color=INK2, va="top")
    legend(fig, allpts, left, 1 - 130 / H)
    fig.savefig(out, dpi=200, facecolor=SURF)
    print(f"wrote {out.relative_to(Path(__file__).resolve().parent.parent)}")


if __name__ == "__main__":
    runs = load()
    here = Path(__file__).resolve().parent
    clean = "--clean" in sys.argv
    for v in [a for a in sys.argv[1:] if not a.startswith("--")] or ["main"]:
        if "--pair" in sys.argv:
            pair(v, runs, here / f"release_pair_{v}.png")
        else:
            chart(v, runs, here / (f"release_clean_{v}.png" if clean else f"release_{v}.png"), clean=clean)
