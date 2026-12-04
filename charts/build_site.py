"""Build the project website: docs/index.html plus docs/images/.

    python3 charts/build_site.py

Every results table is computed from results/*/*/config.json + episodes.jsonl, so the page can't drift from the
run records. The charts are copied from benchmark_images/ (rebuild those first with charts/benchmark_images.py
if runs changed). The page text lives in charts/site_template.html.
"""
import html
import json
import shutil
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
TEMPLATE = Path(__file__).with_name("site_template.html")

# id -> (name, kind, lab, released (OpenRouter listing), parameters stated on the Hugging Face card or None)
MODELS = {
    "anthropic/claude-fable-5.2": ("Claude Fable 5.2", "claude", "Anthropic", date(2026, 11, 9), None),
    "anthropic/claude-opus-5.5": ("Claude Opus 5.5", "claude", "Anthropic", date(2026, 9, 22), None),
    "anthropic/claude-sonnet-5.5": ("Claude Sonnet 5.5", "claude", "Anthropic", date(2026, 9, 28), None),
    "anthropic/claude-haiku-5.5": ("Claude Haiku 5.5", "claude", "Anthropic", date(2026, 10, 7), None),
    "anthropic/claude-opus-5": ("Claude Opus 5", "claude", "Anthropic", date(2026, 7, 24), None),
    "anthropic/claude-opus-4.5": ("Claude Opus 4.5", "claude", "Anthropic", date(2025, 11, 24), None),
    "anthropic/claude-sonnet-4.5": ("Claude Sonnet 4.5", "claude", "Anthropic", date(2025, 9, 29), None),
    "deepseek/deepseek-v4.1-flash-1017": ("DeepSeek V4.1 Flash", "open", "DeepSeek", date(2026, 10, 17),
                                          "748B total, 16B active"),
    "minimax/minimax-m3.1-flash": ("MiniMax M3.1 Flash", "open", "MiniMax", date(2026, 10, 19),
                                   "428B total, 23B active"),
    "nvidia/nemotron-3-ultra-550b-a55b:free": ("Nemotron 3 Ultra", "open", "NVIDIA", date(2026, 6, 4),
                                               "550B total, 55B active"),
    "nvidia/nemotron-3.5-lightning:free": ("Nemotron 3.5 Lightning", "open", "NVIDIA", date(2026, 8, 11),
                                           "30B total, 3B active"),
    "z-ai/glm-5.3": ("GLM 5.3", "open", "Z.ai", date(2026, 8, 18), None),
}
GAMES = [("pw1", "Phoenix Wright: Ace Attorney"), ("jfa", "Justice for All"), ("tt", "Trials and Tribulations"),
         ("aj", "Apollo Justice"), ("dd", "Dual Destinies"), ("soj", "Spirit of Justice")]
EFFORT = {None: "default", "none": "off"}
EFFORT_ORDER = ["none", "minimal", "low", "medium", None, "high", "xhigh", "max"]
TAG = {"claude": "Claude", "open": "Open weight"}


def load_runs():
    runs = []
    for cfg in sorted(ROOT.glob("results/*/*/config.json")):
        c = json.loads(cfg.read_text())
        ep_file = cfg.parent / "episodes.jsonl"
        eps = [json.loads(line) for line in ep_file.read_text().splitlines() if line.strip()] if ep_file.exists() else []
        if not eps or c["model"] not in MODELS:
            continue
        res = [e["result"] for e in eps]
        shown = [r for r in res if r.get("presents")]
        runs.append({
            "model": c["model"], "variant": c.get("variant") or "og", "mode": c["mode"],
            "effort": c.get("reasoning_effort"), "finished": len(eps),
            "total": len(set(c.get("task_ids", [])) - set(c.get("skipped", []))),
            "solved": sum(r["solved"] for r in res),
            "clean": sum(1 for r in res if r["solved"] and r["penalties"] == 0),
            "penalties": sum(r["penalties"] for r in res) / len(res),
            "first": (sum(1 for r in shown if r.get("first_present_correct")) / len(shown)) if shown else None,
            "out_tokens": sum((e.get("usage") or {}).get("completion_tokens", 0) for e in eps),
        })
    return runs


def complete(r):
    return r["finished"] >= r["total"] - 1  # one task left unscored still counts as a full run


def pct(r, key="solved"):
    return 100 * r[key] / r["finished"]


def is_default(r):
    """The setting the charts use: Claude at high reasoning effort, other models at their provider default."""
    return r["effort"] == ("high" if r["model"].startswith("anthropic/") else None)


def name(model, tag=True):
    n, kind = MODELS[model][0], MODELS[model][1]
    return html.escape(n) + (f'<span class="tag {kind}">{TAG[kind]}</span>' if tag else "")


def bar(value, kind):
    return (f'<div class="bar"><span class="track"><span class="fill {kind}" style="width:{value:.1f}%"></span></span>'
            f'<span class="val">{value:.1f}%</span></div>')


def join(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def build():
    runs = load_runs()
    main_text = sorted([r for r in runs if r["variant"] == "main" and r["mode"] == "text" and complete(r)],
                       key=lambda r: (-pct(r), -pct(r, "clean")))
    partial = [r for r in runs if r["variant"] == "main" and r["mode"] == "text" and not complete(r)]
    tasks = [json.loads(line) for line in (ROOT / "data" / "benchmark_main.jsonl").read_text().splitlines() if line.strip()]
    n_text = sum("text" in t["modes"] for t in tasks)
    n_mm = sum("multimodal" in t["modes"] for t in tasks)
    verify = json.loads((ROOT / "data" / "verify_report.json").read_text())

    def find(model, variant, mode, effort="default"):
        for r in runs:
            if (r["model"], r["variant"], r["mode"]) == (model, variant, mode) and complete(r) and \
                    (is_default(r) if effort == "default" else r["effort"] == effort):
                return r
        return None

    # leaderboard
    rows = []
    for i, r in enumerate(main_text, 1):
        kind = MODELS[r["model"]][1]
        first = f'{100 * r["first"]:.0f}%' if r["first"] is not None else "&ndash;"
        rows.append(f'      <tr><td class="rank">{i}</td><td>{name(r["model"])}</td><td>{EFFORT.get(r["effort"], r["effort"])}</td>'
                    f'<td>{bar(pct(r), kind)}</td><td>{bar(pct(r, "clean"), kind)}</td>'
                    f'<td class="num">{r["penalties"]:.2f}</td><td class="num">{first}</td></tr>')
    note = "Reasoning is each run's effort setting: \"default\" leaves it to the provider, \"off\" disables it."
    for r in partial:
        note += (f' {MODELS[r["model"]][0]} is not ranked: its run stopped early with {r["finished"]} of '
                 f'{r["total"]} tasks finished ({r["solved"]} solved).')

    # reasoning effort
    reasoning = []
    for m in ("anthropic/claude-opus-4.5", "anthropic/claude-opus-5", "anthropic/claude-opus-5.5"):
        for r in sorted([r for r in main_text if r["model"] == m], key=lambda r: EFFORT_ORDER.index(r["effort"])):
            reasoning.append(f'      <tr><td>{name(m, tag=False)}</td><td>{EFFORT.get(r["effort"], r["effort"])}</td>'
                             f'<td class="num">{pct(r):.1f}%</td><td class="num">{pct(r, "clean"):.1f}%</td>'
                             f'<td class="num">{r["penalties"]:.2f}</td><td class="num">{r["out_tokens"] / 1e6:.2f}M</td></tr>')

    # original vs reworded
    pairs = []
    for m in MODELS:
        og, mn = find(m, "og", "text"), find(m, "main", "text")
        if og and mn:
            pairs.append((m, pct(og), pct(mn), pct(mn) - pct(og)))
    pairs.sort(key=lambda p: -p[2])
    og_main = []
    for m, a, b, d in pairs:
        cls = "up" if d > 0.05 else "down" if d < -0.05 else ""
        change = f"{d:+.1f}".replace("-", "\u2212")  # a real minus sign
        og_main.append(f'      <tr><td>{name(m)}</td><td class="num">{a:.1f}%</td><td class="num">{b:.1f}%</td>'
                       f'<td class="num {cls}">{change}</td></tr>')

    # multimodal
    mm = sorted([r for r in runs if r["mode"] == "multimodal" and complete(r)], key=lambda r: -pct(r))
    multimodal = [f'      <tr><td>{name(r["model"])}</td><td class="num">{pct(r):.1f}%</td>'
                  f'<td class="num">{pct(r, "clean"):.1f}%</td><td class="num">{r["penalties"]:.2f}</td></tr>' for r in mm]

    # tasks by game
    counts = Counter((t["game"], mode) for t in tasks for mode in t["modes"])
    by_game = [f'          <tr><td>{html.escape(title)}</td><td class="num">{counts[(g, "text")]}</td>'
               f'<td class="num">{counts[(g, "multimodal")]}</td></tr>' for g, title in GAMES]
    by_game.append(f'          <tr><td><b>Total</b></td><td class="num"><b>{n_text}</b></td><td class="num"><b>{n_mm}</b></td></tr>')

    # models
    ranked = {r["model"] for r in main_text}
    models = []
    for m in sorted(ranked, key=lambda m: MODELS[m][3]):
        _, _, lab, rel, params = MODELS[m]
        models.append(f'      <tr><td>{name(m)}</td><td>{rel.strftime("%b %-d, %Y")}</td>'
                      f'<td class="num">{params or "not published"}</td></tr>')

    # findings (numbers pulled from the runs)
    top, second = main_text[0], main_text[1]
    big = [(MODELS[m][0], d) for m, a, b, d in pairs if d <= -6]   # clear drops; one standard error is ~4 points
    small = [MODELS[m][0] for m, a, b, d in pairs if abs(d) <= 4.5]
    assert len(big) + len(small) == len(pairs), "a model fits neither group: reword this finding"
    by_clean = sorted(main_text, key=lambda r: -pct(r, "clean"))
    lab = lambda r: MODELS[r["model"]][0] + ("" if is_default(r) else f' ({EFFORT.get(r["effort"], r["effort"])} reasoning)'.replace("off reasoning", "reasoning off"))
    o55_hi, o55_lo = find("anthropic/claude-opus-5.5", "main", "text"), find("anthropic/claude-opus-5.5", "main", "text", "low")
    o5 = find("anthropic/claude-opus-5", "main", "text", "none")
    ds, nu, mx, nl = (find(m, "main", "text") for m in ("deepseek/deepseek-v4.1-flash-1017", "nvidia/nemotron-3-ultra-550b-a55b:free",
                                                        "minimax/minimax-m3.1-flash", "nvidia/nemotron-3.5-lightning:free"))
    mm_top = mm[0] if mm else None
    cards = [
        (f"{MODELS[top['model']][0]} leads at {pct(top):.0f}%",
         f"It solves {top['solved']} of the {top['finished']} reworded cross-examinations, and {pct(top, 'clean'):.0f}% "
         f"without a single wrong presentation. {lab(second)} is next at {pct(second):.0f}%."),
        (f"{len(big)} models lose ground on reworded text",
         f"{join([n for n, _ in big])} score {min(-d for _, d in big):.0f} to {max(-d for _, d in big):.0f} points "
         "lower on the reworded text than on the original, which is consistent with leaning on a memorized script. "
         f"The other {len(small)} models move by about 4 points or less."),
        ("Winning without a mistake is much harder",
         f"Every model scores far lower when wrong presentations aren't allowed: {MODELS[top['model']][0]} goes from "
         f"{pct(top):.0f}% to {pct(top, 'clean'):.0f}%. The order changes too: " +
         ", ".join(f"{lab(r)} {pct(r, 'clean'):.0f}%" for r in by_clean[:4]) + "."),
        ("Less reasoning costs first-try accuracy more than wins",
         f"At low reasoning Opus 5.5 solves {pct(o55_lo):.0f}% against {pct(o55_hi):.0f}% at high, but its wins with no "
         f"wrong presentation fall from {pct(o55_hi, 'clean'):.0f}% to {pct(o55_lo, 'clean'):.0f}%. Opus 5 is the "
         f"exception: with reasoning off it still solves {pct(o5, 'clean'):.0f}% without a mistake."),
        ("Among open-weight models, size isn't everything",
         f"DeepSeek V4.1 Flash leads at {pct(ds):.0f}%. Nemotron 3 Ultra ({pct(nu):.0f}%) and MiniMax M3.1 Flash "
         f"({pct(mx):.0f}%) are level despite different sizes, and DeepSeek uses the fewest active parameters of the "
         f"three. The 30B Nemotron 3.5 Lightning is far behind at {pct(nl):.0f}%."),
    ]
    if mm_top:
        txt = find(mm_top["model"], "main", "text")
        cards.append(("Pictures don't hold the strongest models back",
                      f"{MODELS[mm_top['model']][0]} solves {pct(mm_top):.0f}% of the {mm_top['finished']} tasks with "
                      f"pictures, against {pct(txt):.0f}% of the {txt['finished']} text tasks. The two sets differ, so "
                      "this isn't a like-for-like comparison."))
    findings = [f'    <div class="card"><b class="h">{html.escape(h)}</b><p>{html.escape(p)}</p></div>' for h, p in cards]

    # caveats that depend on the runs
    caveats = []
    glm = [r for r in runs if r["model"] == "z-ai/glm-5.3"]
    if glm:
        caveats.append("<li><b>GLM 5.3 is not ranked.</b> Its runs stopped early after repeated API failures (" +
                       " and ".join(f'{r["finished"]} of {r["total"]} tasks on the '
                                    f'{"reworded" if r["variant"] == "main" else "original"} text' for r in glm) + ").</li>")
    mxo = find("minimax/minimax-m3.1-flash", "og", "text")
    if mxo and mxo["finished"] < mxo["total"]:
        caveats.append(f"<li><b>MiniMax M3.1 Flash's original-text score covers {mxo['finished']} of {mxo['total']} tasks.</b> "
                       "One conversation could not continue after the provider rejected a malformed tool call.</li>")
    o45_hi, o45_off = find("anthropic/claude-opus-4.5", "main", "text"), find("anthropic/claude-opus-4.5", "main", "text", "none")
    if o45_hi and o45_off:
        caveats.append(f"<li><b>Opus 4.5 scored higher with reasoning off</b> ({pct(o45_off):.1f}%) than at high "
                       f"({pct(o45_hi):.1f}%). That gap is about one standard error, so it may be chance.</li>")
    caveats.append("<li><b>DeepSeek V4.1 Flash's parameter count</b> includes its 196B conditional-memory table, "
                   "which the model card lists apart from the 552B backbone.</li>")

    labs = {MODELS[m][2] for m in ranked}
    fill = {
        "n_text": n_text, "n_mm": n_mm, "n_mm_only": n_mm - n_text, "n_models": len(ranked), "n_labs": len(labs),
        "top_score": f"{pct(top):.0f}%", "top_model": MODELS[top["model"]][0],
        "leaderboard": "\n".join(rows), "leaderboard_note": html.escape(note), "reasoning": "\n".join(reasoning),
        "og_main": "\n".join(og_main), "multimodal": "\n".join(multimodal), "by_game": "\n".join(by_game),
        "models": "\n".join(models), "findings": "\n".join(findings),
        "caveat_items": "\n".join("      " + c for c in caveats),
        "n_checked": f"{sum(verify['checked'].values()):,}", "built": date.today().strftime("%B %-d, %Y"),
    }
    page = TEMPLATE.read_text()
    for k, v in fill.items():
        page = page.replace("{{" + k + "}}", str(v))
    left = [w for w in page.split("{{")[1:]]
    assert not left, f"unfilled placeholders: {[w.split('}}')[0] for w in left]}"

    (DOCS / "images").mkdir(parents=True, exist_ok=True)
    for img in sorted((ROOT / "benchmark_images").glob("*.png")):
        shutil.copy2(img, DOCS / "images" / img.name)
    (DOCS / "index.html").write_text(page)
    (DOCS / ".nojekyll").write_text("")  # GitHub Pages: serve the folder as plain files
    print(f"wrote docs/index.html ({len(page) / 1000:.0f} kB) and {len(list((DOCS / 'images').glob('*.png')))} images")


if __name__ == "__main__":
    build()
