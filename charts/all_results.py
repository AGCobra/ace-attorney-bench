"""Every run so far, in one picture: OG vs main text-mode solve rate per model (dumbbell), plus the
multimodal runs. Reads results/*/*/config.json + episodes.jsonl directly.

    python3 charts/all_results.py            # writes charts/all_results.png
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).with_name("all_results.png")

NAMES = {
    "anthropic/claude-fable-5.2": "Claude Fable 5.2",
    "anthropic/claude-opus-5.5": "Claude Opus 5.5",
    "anthropic/claude-sonnet-5.5": "Claude Sonnet 5.5",
    "anthropic/claude-haiku-5.5": "Claude Haiku 5.5",
    "anthropic/claude-opus-4.5": "Claude Opus 4.5",
    "anthropic/claude-sonnet-4.5": "Claude Sonnet 4.5",
    "deepseek/deepseek-v4.1-flash-1017": "DeepSeek V4.1 Flash",
    "minimax/minimax-m3.1-flash": "MiniMax M3.1 Flash",
    "nvidia/nemotron-3-ultra-550b-a55b:free": "Nemotron 3 Ultra",
    "nvidia/nemotron-3.5-lightning:free": "Nemotron 3.5 Lightning",
    "z-ai/glm-5.3": "GLM 5.3",
}

# palette (matches charts/og_chart.py); OG/main = one blue, two ordinal steps (validated --ordinal)
SURF, INK, INK2, MUTED, GRID, BASE = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"
OG_C, MAIN_C = "#84b9f3", "#1b64be"
plt.rcParams["font.family"] = ["Inter", "DejaVu Sans"]


def load():
    runs = {}
    for cfg in sorted(ROOT.glob("results/*/*/config.json")):
        c = json.loads(cfg.read_text())
        ep_file = cfg.parent / "episodes.jsonl"
        eps = [json.loads(line) for line in ep_file.read_text().splitlines() if line.strip()] if ep_file.exists() else []
        if not eps:
            continue  # set up but never run
        total = len(set(c.get("task_ids", [])) - set(c.get("skipped", [])))
        key = (c["model"], c.get("variant") or "og", c["mode"])  # runs from before the variants count as OG
        run = {"finished": len(eps), "total": total, "solved": sum(e["result"]["solved"] for e in eps),
               "clean": sum(1 for e in eps if e["result"]["solved"] and e["result"]["penalties"] == 0),
               "effort": c.get("reasoning_effort")}
        if key not in runs or run["finished"] > runs[key]["finished"]:
            runs[key] = run
    return runs


def rate(r):
    return 100 * r["solved"] / r["finished"]


def main():
    runs = load()
    models = sorted({m for m, _, mode in runs if mode == "text"})
    rows = []
    for m in models:
        og, mn = runs.get((m, "og", "text")), runs.get((m, "main", "text"))
        partial = any(r and r["finished"] < r["total"] - 1 for r in (og, mn))  # 1 left unscored still counts as done
        rows.append({"model": m, "og": og, "main": mn, "partial": partial,
                     "effort": (og or mn)["effort"]})
    done = sorted([r for r in rows if not r["partial"]], key=lambda r: -rate(r["main"] or r["og"]))
    partial = [r for r in rows if r["partial"]]
    mm = sorted([(m, r) for (m, v, mode), r in runs.items() if mode == "multimodal"], key=lambda x: -rate(x[1]))

    n_text = len(done) + len(partial)
    W = 1400
    row_px = 46
    H = 215 + 12 + row_px * (n_text + (0.9 if partial else 0)) + 70 + 12 + row_px * len(mm) + 125
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=SURF)
    left, width = 0.215, 0.66
    XMIN, XMAX = 40, 100

    def axes(top_px, n_rows):
        h_px = row_px * n_rows
        ax = fig.add_axes([left, 1 - (top_px + h_px) / H, width, h_px / H], facecolor=SURF)
        ax.set_xlim(XMIN, XMAX)
        ax.set_ylim(n_rows - 0.5, -0.5)
        for s in ax.spines.values():
            s.set_visible(False)
        ax.set_yticks([])
        ax.tick_params(axis="x", length=0, colors=MUTED, labelsize=10, pad=6)
        ax.set_xticks(range(XMIN, XMAX + 1, 10))
        ax.set_xticklabels([f"{x}%" for x in range(XMIN, XMAX + 1, 10)])
        for x in range(XMIN, XMAX + 1, 10):
            ax.axvline(x, color=GRID, lw=0.8, zorder=0)
        return ax

    def dot(ax, x, y, color, hollow=False):
        ax.scatter([x], [y], s=120, color=SURF if hollow else color, edgecolors=color if hollow else SURF,
                   linewidths=2.2 if hollow else 2, zorder=4)

    def label_row(ax, y, name, sub):
        ax.text(XMIN - 1.6, y - 0.13, name, va="center", ha="right", fontsize=12, color=INK)
        ax.text(XMIN - 1.6, y + 0.24, sub, va="center", ha="right", fontsize=9, color=MUTED)

    def effort(e):
        return f"{e} reasoning" if e else "default reasoning"

    # title
    fig.text(0.04, 1 - 40 / H, "Ace Attorney Bench: every run so far", fontsize=17, color=INK, fontweight="bold",
             va="top")
    fig.text(0.04, 1 - 82 / H, "Share of cross-examinations solved. Max 5 penalties, 40 actions per cross-examination.",
             fontsize=10.5, color=INK2, va="top")
    fig.text(0.04, 1 - 106 / H, "OG = the original game text.  Main = every character, place and item renamed and "
             "reworded; same testimonies and contradictions.", fontsize=10.5, color=INK2, va="top")
    handles = [Line2D([], [], ls="", marker="o", ms=10, mfc=OG_C, mec=SURF, mew=1.5, label="OG"),
               Line2D([], [], ls="", marker="o", ms=10, mfc=MAIN_C, mec=SURF, mew=1.5, label="Main"),
               Line2D([], [], ls="", marker="o", ms=9, mfc=SURF, mec=MUTED, mew=2, label="Run stopped early "
                      "(rate over the tasks it finished)")]
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(left, 1 - 132 / H), ncol=3, frameon=False,
               fontsize=10.5, labelcolor=INK2, handletextpad=0.4, columnspacing=2.2)

    # text-mode panel
    top = 215
    fig.text(0.04, 1 - top / H, "Text mode", fontsize=12.5, color=INK, fontweight="semibold", va="bottom")
    fig.text(0.04 + 0.075, 1 - top / H, "120 cross-examinations; pictures described in words",
             fontsize=10, color=MUTED, va="bottom")
    n_rows = n_text + (0.9 if partial else 0)
    ax = axes(top + 12, n_rows)
    ax.set_ylim(n_rows - 0.5, -0.5)
    y = 0
    for i, r in enumerate(done + partial):
        if partial and i == len(done):
            ax.axhline(y - 0.05, color=BASE, lw=0.8, zorder=1)
            y += 0.9
        og, mn = r["og"], r["main"]
        xs = [rate(x) for x in (og, mn) if x]
        if len(xs) == 2:
            ax.plot(xs, [y, y], color=BASE, lw=2, zorder=2, solid_capstyle="round")
        for run, color, tag in ((og, OG_C, "OG"), (mn, MAIN_C, "main")):
            if run:
                dot(ax, rate(run), y, color, hollow=r["partial"])
        # value labels: lower value to the left of its dot, higher to the right
        pairs = sorted([(rate(x), x, t) for x, t in ((og, "OG"), (mn, "main")) if x], key=lambda p: p[0])
        for k, (v, run, tag) in enumerate(pairs):
            txt = f"{v:.0f}%"
            if run["finished"] < run["total"]:
                txt += f"  ({run['finished']}/{run['total']} done)" if run["finished"] < run["total"] - 1 else ""
            right = k == len(pairs) - 1
            ax.text(v + (1.1 if right else -1.1), y, txt, va="center", ha="left" if right else "right",
                    fontsize=10, color=INK if tag == "main" else INK2,
                    fontweight="semibold" if tag == "main" else "normal", zorder=5)
        label_row(ax, y, NAMES.get(r["model"], r["model"]), effort(r["effort"]))
        y += 1

    # multimodal panel
    top2 = top + 12 + row_px * n_rows + 70
    fig.text(0.04, 1 - top2 / H, "Multimodal", fontsize=12.5, color=INK, fontweight="semibold", va="bottom")
    fig.text(0.04 + 0.077, 1 - top2 / H, "173 cross-examinations (the 120 above + 53 whose answer is a picture); "
             "pictures shown; main version", fontsize=10, color=MUTED, va="bottom")
    ax2 = axes(top2 + 12, len(mm))
    for i, (m, r) in enumerate(mm):
        dot(ax2, rate(r), i, MAIN_C)
        ax2.text(rate(r) + 1.1, i, f"{rate(r):.0f}%", va="center", ha="left", fontsize=10, color=INK,
                 fontweight="semibold", zorder=5)
        label_row(ax2, i, NAMES.get(m, m), effort(r["effort"]))

    fig.text(0.04, 28 / H, "Each run uses the same tasks in the same fixed order. Claude Fable 5.2's multimodal "
             "batches were set up but never run. MiniMax M3.1 Flash OG: 119 of 120 scored\n(the provider rejected one "
             "conversation after a malformed tool call). GLM 5.3's runs stopped after repeated API failures.",
             fontsize=9, color=MUTED, va="bottom", linespacing=1.5)
    fig.savefig(OUT, dpi=200, facecolor=SURF)
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
