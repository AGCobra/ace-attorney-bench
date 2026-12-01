"""Solve rate against model release date, one chart per variant (text mode, 120 cross-examinations).

    python3 charts/release_chart.py          # writes charts/release_og.png and charts/release_main.png

Scores are read from results/ (same loader as all_results.py). Release date = the day OpenRouter first
listed the model (its models API `created` field, read 2026-12-01).
"""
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
CLAUDE, OTHER = "#d4a373", "#d9541e"  # beige / deep orange: all-pairs normal-vision ΔE 17.3, CVD 13.4 (beige is
# below the chroma floor by nature; every dot is direct-labeled, so identity never rests on color alone)

# label position per (model, variant): (dx px, dy px, horizontal alignment); default: right of the dot
PLACE = {
    ("anthropic/claude-opus-5.5", "og"): (-12, 0, "right"),
    ("anthropic/claude-opus-5.5", "main"): (-12, 0, "right"),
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
TITLES = {
    "og": ("OG version", "the original game text"),
    "main": ("Main version", "every character, place and item renamed and reworded; same testimonies and contradictions"),
}


def chart(variant, runs, out):
    pts = []
    for (model, v, mode), r in runs.items():
        if mode == "text" and v == variant and model in RELEASED:
            pts.append((model, RELEASED[model], rate(r), r))
    W, H = 1400, 820
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=SURF)
    ax = fig.add_axes([0.075, 0.13, 0.88, 0.61], facecolor=SURF)
    ax.set_xlim(date(2025, 8, 1), date(2026, 12, 31))
    ax.set_ylim(40, 100)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_yticks(range(40, 101, 10))
    ax.set_yticklabels([f"{y}%" for y in range(40, 101, 10)])
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(1, 4, 7, 10)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.tick_params(length=0, colors=MUTED, labelsize=10, pad=6)
    ax.grid(True, color=GRID, lw=0.8, zorder=0)
    ax.set_axisbelow(True)
    ax.set_ylabel("Cross-examinations solved", color=INK2, fontsize=10.5, labelpad=10)
    ax.set_xlabel("Model release date", color=INK2, fontsize=10.5, labelpad=8)

    for model, d, y, r in pts:
        color = CLAUDE if model.startswith("anthropic/") else OTHER
        partial = r["finished"] < r["total"] - 1  # one task left unscored still counts as a full run
        ax.scatter([d], [y], s=150, color=SURF if partial else color, edgecolors=color if partial else SURF,
                   linewidths=2.4 if partial else 2, zorder=4)
        dx, dy, ha = PLACE.get((model, variant), (12, 0, "left"))
        name = SHORT[model]
        value = f"{y:.0f}%" + (f"  (stopped at {r['finished']}/{r['total']})" if partial else "")
        ax.annotate(f"{name}  {value}", (d, y), xytext=(dx, dy), textcoords="offset points",
                    ha=ha, va="center", fontsize=11, color=INK, zorder=5)

    title, sub = TITLES[variant]
    fig.text(0.04, 1 - 40 / H, f"Ace Attorney Bench, {title}: score by release date", fontsize=17, color=INK,
             fontweight="bold", va="top")
    fig.text(0.04, 1 - 82 / H, f"Share of the 120 text-mode cross-examinations solved; {sub}.",
             fontsize=10.5, color=INK2, va="top")
    fig.text(0.04, 1 - 106 / H, "Max 5 penalties, 40 actions per cross-examination; Claude models at high reasoning "
             "effort, others at their default.", fontsize=10.5, color=INK2, va="top")
    handles = [Line2D([], [], ls="", marker="o", ms=10, mfc=CLAUDE, mec=SURF, mew=1.5, label="Claude"),
               Line2D([], [], ls="", marker="o", ms=10, mfc=OTHER, mec=SURF, mew=1.5, label="Open weight")]
    if any(r["finished"] < r["total"] - 1 for _, _, _, r in pts):
        handles.append(Line2D([], [], ls="", marker="o", ms=9, mfc=SURF, mec=MUTED, mew=2,
                              label="Run stopped early (rate over the tasks it finished)"))
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.075, 1 - 132 / H), ncol=len(handles), frameon=False,
               fontsize=10.5, labelcolor=INK2, handletextpad=0.4, columnspacing=2.2)
    fig.savefig(out, dpi=200, facecolor=SURF)
    print(f"wrote {out.relative_to(Path(__file__).resolve().parent.parent)}")


if __name__ == "__main__":
    runs = load()
    here = Path(__file__).resolve().parent
    for v in ("og", "main"):
        chart(v, runs, here / f"release_{v}.png")
