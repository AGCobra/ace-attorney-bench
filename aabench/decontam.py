"""The main ("decontaminated") benchmark: the same cross-examinations with the words changed, so a
model can't lean on remembering the games.

    python -m aabench decontam          # build data/benchmark_main.jsonl and check it

Every task keeps its structure exactly: the same statements, branches, Court Record slots, choices
and solutions. Only the text a model reads changes, following the rewrite tables in data/decontam/:

- "replace": names, places, items and the like, swapped wherever they appear (whole words,
  longest first, also in capitals). common.json applies everywhere, <game>.json to that game, and
  a case's own table to that case.
- "strings": whole strings rewritten by hand (testimony, Court Record entries, ...), written with
  the original names (the name tables are applied to them too), keyed by the
  original string or by "#" + the first 10 hex digits of its SHA-1 (`python -m aabench.decontam
  --worksheet CASE` lists them). A label or a "leads to" target that quotes a rewritten string is
  updated to match.

- "shift_minutes": moves every clock time in a case (e.g. 2:30 PM, 9:00, 4PM) by the same amount,
  after everything else, so times keep their order and their gaps. Words like "noon" are left
  alone, and a case only uses it when none of its times sits near noon or midnight.

The tables are written so that every contradiction stays exactly the same contradiction: renamed
people, close substitutes for objects (a pistol might become a revolver, never a rocket launcher),
and numbers such as times moved only in ways that keep every comparison the same.

Task metadata (id, game, case, title, ...) is left as it was so results stay comparable; in this
variant none of it is shown to the model.

Pictures (multimodal runs): a Court Record picture whose text names a person, place or thing, or
shows a clock time the case moved, is swapped for an edited copy (data/decontam/images.json, made
by aabench/imagedit.py; render them with `python -m aabench.imagedit`). Character portraits are
marked "text_only": a multimodal run doesn't show them (a face is the easiest way to recognise the
game), unless a solution needs that picture. Text runs are unaffected by either.

The checks, all of which must pass:
- structure: everything but shown text is identical to the original task;
- leaks: no original name or game term is left in any shown text;
- references: quoted statements, choices and "leads to" targets resolve as in the original;
- lockstep play: the original and the rewritten task, played side by side on the same random
  actions (and on the oracle's winning line), stay in the same state after every action.
"""

from __future__ import annotations

import copy
import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from .env import CrossExamination, _line_matches, base_label
from .parse import norm

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "benchmark.jsonl"
OUT = ROOT / "data" / "benchmark_main.jsonl"
TABLES = ROOT / "data" / "decontam"
REPORT = ROOT / "data" / "decontam_report.json"

# Not shown to the model in this variant (or not text at all): left exactly as they are.
KEEP_KEYS = {"id", "game", "game_title", "case_index", "case", "number", "title", "in_benchmark", "modes",
             "gimmicks", "solution_kinds", "has_hidden_statements", "oracle_actions", "file", "path", "icon",
             "kind", "type", "gender", "age", "version", "index", "lyrics", "label_kind"}
ACTION_KEEP = {"type"}


# ------------------------------------------------------------------------------------- tables

def load_tables() -> dict:
    tables = {"common": {}, "games": {}}
    for p in sorted(TABLES.glob("*.json")):
        data = json.loads(p.read_text())
        if p.stem == "common":
            tables["common"] = data
        elif p.stem in ("allowed", "images"):  # not rewrite tables
            continue
        else:
            tables["games"][p.stem] = data
    return tables


def key(s: str) -> str:
    return "#" + hashlib.sha1(s.encode()).hexdigest()[:10]


class Rewriter:
    """Rewrites the strings of one case."""

    def __init__(self, layers: list[dict]):
        self.replace: dict[str, str] = {}
        self.strings: dict[str, str] = {}
        self.hashed: dict[str, str] = {}
        self.shift = 0
        for layer in layers:
            self.shift = layer.get("shift_minutes", self.shift)
            self.replace.update(layer.get("replace", {}))
            for k, v in layer.get("strings", {}).items():
                (self.hashed if k.startswith("#") else self.strings)[k] = v
        for k, v in list(self.replace.items()):
            if k.upper() != k and k.upper() not in self.replace:
                self.replace[k.upper()] = v.upper()
        alts = []
        for k in sorted(self.replace, key=len, reverse=True):
            pat = re.escape(k)
            if re.match(r"\w", k):
                pat = r"(?<![\w])" + pat
            if re.search(r"\w$", k):
                pat = pat + r"(?![\w])"
            alts.append(pat)
        self.rx = re.compile("|".join(alts)) if alts else None
        self.used: Counter = Counter()

    def words(self, s: str) -> str:
        if not self.rx or not s:
            return s
        def sub(m):
            k, v = m.group(0), self.replace[m.group(0)]
            self.used[k] += 1
            # "Andrews' prints" -> "Price's prints", not "Price' prints"
            if k[-1] in "sxzSXZ" and not v.endswith(("s", "S")) and re.match(r"'(?!\w)", m.string[m.end():]):
                return v + "\x01"
            return v
        return self.rx.sub(sub, s).replace("\x01'", "'s")

    def override(self, s: str) -> str | None:
        if s in self.strings:
            self.used[s] += 1
            return self.strings[s]
        if self.hashed:
            k = key(s)
            if k in self.hashed:
                self.used[k] += 1
                return self.hashed[k]
        return None

    def text(self, s: str) -> str:
        """Hand-written rewrites are written with the original names, so they go through the
        same name table as everything else (one place decides every name)."""
        o = self.override(s)
        return self.times(self.words(s if o is None else o))

    def times(self, s: str) -> str:
        return shift_times(s, self.shift) if self.shift else s

    def label(self, s: str) -> str:
        """Branch labels quote statements and choices: rewrite each quote as that string."""
        quotes = []
        def stash(m):
            quotes.append(self.text(m.group(1)))
            return f"\x00{len(quotes) - 1}\x00"
        body = self.times(self.words(re.sub(r'"([^"]+)"', stash, s)))
        return re.sub(r"\x00(\d+)\x00", lambda m: '"' + quotes[int(m.group(1))] + '"', body)


TIME = re.compile(r"(?<![\d:/.$#])(1[0-2]|0?[1-9])(?::([0-5]\d))?(\s?)([AaPp]\.?[Mm]\.?)?(?![\d:])")


def shift_times(s: str, minutes: int) -> str:
    """Move clock times by `minutes`: "2:30 PM" -> "2:45 PM", "4PM" -> "4:15PM", "9:00" -> "9:15".
    A bare number only counts as a time with a colon or AM/PM."""
    def sub(m):
        h, mm, sp, ap = int(m.group(1)), m.group(2), m.group(3), m.group(4)
        if mm is None and not ap:
            return m.group(0)
        total = (h % 12) * 60 + int(mm or 0) + minutes
        pm = bool(ap and ap[0] in "Pp")
        if ap:
            total += 12 * 60 if pm else 0
            total %= 24 * 60
            pm = total >= 12 * 60
            ap = ("P" if pm else "A") + ap[1:] if ap[0].isupper() else ("p" if pm else "a") + ap[1:]
        else:
            total %= 12 * 60
        hh = (total // 60) % 12 or 12
        return f"{hh}:{total % 60:02d}{sp}{ap or ''}"
    return TIME.sub(sub, s)


def _layers(tables: dict, task: dict) -> list[dict]:
    game = tables["games"].get(task["game"], {})
    case = game.get("cases", {}).get(task["case"], {})
    return [tables["common"], game, case]


def swap_images(task: dict, spec: dict) -> dict:
    """The task's Court Record pictures as the main benchmark shows them (changed in place): edited
    copies where the image spec lists the original, and portraits marked text_only unless a
    solution of a task that needs the pictures presents that profile."""
    from .imagedit import edited_path
    needed = {s.get("item") for s in task["solutions"]} if "image_answer" in task["gimmicks"] else set()
    for e in task["court_record"]:
        if e.get("icon"):
            e["icon"] = edited_path(e["icon"], spec) or e["icon"]
        for img in e.get("images") or []:
            img["path"] = edited_path(img["path"], spec) or img["path"]
            if e["kind"] == "profile" and e["name"] not in needed:
                img["text_only"] = True
    return task


def rewrite_task(task: dict, rw: Rewriter) -> dict:
    lines = _all_lines(task)

    def walk(o, key=None, parent=None):
        if isinstance(o, dict):
            out = {}
            for k, v in o.items():
                if k in KEEP_KEYS or (parent == "action" and k in ACTION_KEEP) or (k == "action" and isinstance(v, str)):
                    out[k] = copy.deepcopy(v)
                elif k == "action" and isinstance(v, dict):
                    out[k] = walk(v, k, k)
                else:
                    out[k] = walk(v, k, parent)
            return out
        if isinstance(o, list):
            return [walk(v, key, parent) for v in o]
        if isinstance(o, str):
            if key == "label":
                return rw.label(o)
            if key == "target":
                return _rewrite_target(o, lines, rw)
            return rw.text(o)
        return copy.deepcopy(o)

    return walk(task)


def _rewrite_target(target: str, lines: list[str], rw: Rewriter) -> str:
    """A "leads to" target quotes the start of a dialogue line. If that line was rewritten by
    hand, point at the rewritten line; otherwise rewrite the quote's words like the line's."""
    hits = [l for l in lines if _line_matches(target, l)]
    for l in hits:
        if rw.override(l) is not None:
            return rw.text(l)
    return rw.times(rw.words(target))


def _all_lines(task: dict) -> list[str]:
    out = []
    def dialog(es):
        for e in es or []:
            if "text" in e:
                out.append(e["text"])
            for c in e.get("choices", []):
                dialog(c.get("dialogue"))
    for s in task["statements"]:
        for n in s.get("press", []) + s.get("present", []):
            dialog(n["dialogue"])
    dialog(task.get("resolution"))
    return out


# ------------------------------------------------------------------------------------- checks

def shown_strings(task: dict):
    """(where, text) for every string a model can be shown in this variant."""
    def dialog(es, where):
        for e in es or []:
            if "text" in e:
                yield where, e["text"]
                if e.get("speaker"):
                    yield where + ".speaker", e["speaker"]
            if "note" in e and not e.get("action"):
                yield where + ".note", e["note"]
            for c in e.get("choices", []):
                yield where + ".choice", base_label(c["label"])
                yield from dialog(c.get("dialogue"), where)
    yield "witnesses", ", ".join(task["witnesses"])
    for s in task["statements"]:
        yield f"statement {s['index']}", s["text"]
        yield f"statement {s['index']}.speaker", s["speaker"]
        for n in s.get("press", []):
            yield from dialog(n["dialogue"], f"press {s['index']}")
        for n in s.get("present", []):
            yield from dialog(n["dialogue"], f"present {s['index']}")
    for e in task["court_record"]:
        for v in [e] + e.get("later", []):
            yield "record name", v.get("display_name") or v["name"]
            yield "record name (internal)", v["name"]
            yield "record", v["description"]
        for c in e.get("check") or []:
            yield "record check", c
        for i in e.get("images") or []:
            yield "image description", i.get("description") or ""
    for k, e in enumerate(task.get("resolution") or []):
        if "text" in e and k < 40:
            yield "resolution", e["text"]
            if e.get("speaker"):
                yield "resolution.speaker", e["speaker"]


def structure_diff(a, b, path="") -> list[str]:
    """Differences other than rewritten text (and the fields kept as they were must be equal)."""
    if isinstance(a, dict) and isinstance(b, dict):
        if list(a) != list(b):
            return [f"{path}: keys {list(a)} != {list(b)}"]
        out = []
        for k in a:
            if k in KEEP_KEYS and a[k] != b[k]:
                out.append(f"{path}.{k}: kept field changed")
            else:
                out += structure_diff(a[k], b[k], f"{path}.{k}")
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: length {len(a)} != {len(b)}"]
        out = []
        for i, (x, y) in enumerate(zip(a, b)):
            out += structure_diff(x, y, f"{path}[{i}]")
        return out
    if isinstance(a, str) and isinstance(b, str):
        return []
    return [] if a == b else [f"{path}: {a!r} != {b!r}"]


def reference_problems(og: dict, new: dict) -> list[str]:
    out = []
    stmts = {norm(s["text"]) for s in new["statements"]}
    labels = set()
    def choices(es):
        for e in es or []:
            for c in e.get("choices", []):
                labels.add(norm(base_label(c["label"])))
                choices(c.get("dialogue"))
    for s in new["statements"]:
        for n in s.get("press", []) + s.get("present", []):
            choices(n["dialogue"])
    for s in new["statements"]:
        for n in s.get("press", []) + s.get("present", []):
            for q in re.findall(r'adding statements? "([^"]+)"', n["label"], re.I):
                if norm(q) not in stmts:
                    out.append(f"label quotes a statement that isn't there: {q!r}")
            for q in re.findall(r'selecting "([^"]+)"', n["label"]):
                if norm(q) not in labels:
                    out.append(f"label quotes a choice that isn't there: {q!r}")
    for sol in new["solutions"]:
        for r in sol.get("requirements", []):
            if r.get("choice") and norm(r["choice"]) not in labels:
                out.append(f"press_until needs a choice that isn't there: {r['choice']!r}")
    # "leads to" targets must hit the same lines as before
    for (t0, l0), (t1, l1) in zip(_targets(og), _targets(new)):
        h0 = [i for i, l in enumerate(l0) if _line_matches(t0, l)]
        h1 = [i for i, l in enumerate(l1) if _line_matches(t1, l)]
        if h0 != h1:
            out.append(f"'leads to' {t1!r} matches lines {h1}, the original matched {h0}")
    return out


def _targets(task: dict):
    """Each goto target with the dialogue lines of the branch it can jump within."""
    def dialog(es, lines):
        for e in es or []:
            if "text" in e:
                lines.append(e["text"])
            for c in e.get("choices", []):
                dialog(c.get("dialogue"), lines)
    def gotos(es, lines):
        for e in es or []:
            a = e.get("action") if "note" in e else None
            if a and a.get("type") == "goto":
                yield a["target"], lines
            for c in e.get("choices", []):
                yield from gotos(c.get("dialogue"), lines)
    for s in task["statements"]:
        for n in s.get("press", []) + s.get("present", []):
            lines: list[str] = []
            dialog(n["dialogue"], lines)
            yield from gotos(n["dialogue"], lines)


def _state(env: CrossExamination, out: str) -> tuple:
    pend = None
    if env.pending:
        pend = (env.pending["kind"], len(env._labels(env.pending["choices"])), env.pending["statement"])
    return (env.status, env.penalties, tuple(env.visible), pend, tuple(e["slot"] for e in env.record),
            tuple(sorted(env.press_count.items())), out.count("\n"), env.solved_by)


def _actions(env: CrossExamination, rnd: random.Random):
    """A random action, by number or slot so it means the same in both variants."""
    if env.pending:
        if env.pending["kind"] == "choice":
            n = len(env._labels(env.pending["choices"]))
            return "choose", {"option": rnd.randint(1, n)}
        return "present", {"evidence": rnd.choice(env.record)["slot"]}
    r = rnd.random()
    n = rnd.randint(1, len(env.visible))
    if r < 0.55:
        return "press", {"statement": n}
    if r < 0.6:
        return "inspect", {"item": rnd.choice(env.record)["slot"]}
    good = [(num, e["slot"]) for num, idx in enumerate(env.visible, 1) for node in env.st[idx]["present"]
            for e in env.record if e["name"] in node.get("items", [])]
    if good and r < 0.85:
        num, slot = rnd.choice(good)
        return "present", {"statement": num, "evidence": slot}
    return "present", {"statement": n, "evidence": rnd.choice(env.record)["slot"]}


def lockstep(og: dict, new: dict, walks: int = 60, steps: int = 30, seed: int = 0) -> list[str]:
    from .oracle import solve
    problems = []
    rnd = random.Random(seed)
    for w in range(walks):
        a, b = CrossExamination(og, max_penalties=5), CrossExamination(new, max_penalties=5)
        for step in range(steps):
            if a.done:
                break
            name, args = _actions(a, rnd)
            oa, ob = a.act(name, dict(args)), b.act(name, dict(args))
            if _state(a, oa) != _state(b, ob):
                problems.append(f"walk {w} step {step} {name} {args}: states differ\n  og:  {_state(a, oa)}\n  new: {_state(b, ob)}")
                return problems
    path, _ = solve(og)
    if path:
        a, b = CrossExamination(og, max_penalties=99), CrossExamination(new, max_penalties=99)
        for name, args in path:
            args = dict(args)
            if "evidence" in args:  # the oracle names items by internal name: use the slot
                args["evidence"] = next(e["slot"] for e in a.record if e["name"] == args["evidence"])
            if name == "choose":
                args["option"] = a._labels(a.pending["choices"]).index(args["option"]) + 1
            oa, ob = a.act(name, dict(args)), b.act(name, dict(args))
            if _state(a, oa) != _state(b, ob):
                problems.append(f"oracle line {name} {args}: states differ")
                break
        if not b.status == "solved":
            problems.append("the oracle's winning line doesn't win the rewritten task")
    return problems


def leak_terms(og_tasks: list[dict], tables: dict) -> re.Pattern | None:
    """Words that must not appear in shown text: original names and game terms."""
    stop = set(json.loads((TABLES / "allowed.json").read_text())) if (TABLES / "allowed.json").exists() else set()
    terms = set(tables["common"].get("leak_terms", []))
    for t in og_tasks:
        for e in t["court_record"]:
            if e["kind"] == "profile":
                for v in [e] + e.get("later", []):
                    for w in re.findall(r"[A-Za-z][A-Za-z'\-]+", v.get("display_name") or v["name"]):
                        terms.add(w)
        for s in t["statements"]:
            for w in re.findall(r"[A-Za-z][A-Za-z'\-]+", s["speaker"]):
                terms.add(w)
    keys = set(tables["common"].get("replace", {}))
    for g in tables["games"].values():  # a case's own renames are checked within that case only
        keys |= set(g.get("replace", {}))
    terms |= {k for k in keys if re.search(r"[A-Za-z]{3}", k)}
    terms = {w for w in terms if len(w) >= 3 and w not in stop and w.lower() not in stop}
    terms |= {w.upper() for w in terms}  # shouted lines are written in capitals
    if not terms:
        return None
    alts = "|".join(re.escape(w) for w in sorted(terms, key=len, reverse=True))
    return re.compile(r"(?<![\w])(?:" + alts + r")(?![\w])")


def build(check: bool = True, only: list[str] | None = None, walks: int = 60) -> dict:
    tables = load_tables()
    og_tasks = [json.loads(l) for l in SRC.read_text().splitlines() if l.strip()]
    new_tasks, report = [], {"tasks": len(og_tasks), "problems": defaultdict(list), "leaks": Counter()}
    leak_rx = leak_terms(og_tasks, tables) if check else None
    leak_examples = defaultdict(list)
    used_by_layer: dict[int, set] = defaultdict(set)
    layer_of: dict[int, tuple[str, dict]] = {}
    from .imagedit import load_spec
    spec = load_spec()
    for t in og_tasks:
        layers = _layers(tables, t)
        rw = Rewriter(layers)
        n = swap_images(rewrite_task(t, rw), spec)
        new_tasks.append(n)
        for name, layer in zip(("common", t["game"], f"{t['game']} / {t['case']}"), layers):
            layer_of[id(layer)] = (name, layer)
            used_by_layer[id(layer)] |= set(rw.used)
        if not check or (only and not any(t["id"] == o or t["id"].startswith(o + "-") for o in only)):
            continue
        probs = structure_diff(swap_images(copy.deepcopy(t), spec), n) + reference_problems(t, n)
        case_keys = [k for k in _layers(tables, t)[2].get("replace", {}) if re.search(r"[A-Za-z]{3}", k)]
        case_rx = re.compile(r"(?<![\w])(?:" + "|".join(re.escape(k) for k in sorted(case_keys, key=len, reverse=True))
                             + r")(?![\w])") if case_keys else None
        for where, s in (shown_strings(n) if leak_rx else ()):
            for w in set(leak_rx.findall(s)) | (set(case_rx.findall(s)) if case_rx else set()):
                report["leaks"][w] += 1
                if len(leak_examples[w]) < 3:
                    leak_examples[w].append(f"{t['id']} {where}: {s[:160]}")
        probs += lockstep(t, n, walks=walks)
        if probs:
            report["problems"][t["id"]] = probs
    with open(OUT, "w") as f:
        for n in new_tasks:
            f.write(json.dumps(n, ensure_ascii=False) + "\n")
    # a new name must not be an original name (it would read as a leak, or as another character)
    names = set()
    for t in og_tasks:
        for e in t["court_record"]:
            if e["kind"] == "profile":
                for v in [e] + e.get("later", []):
                    names |= set(re.findall(r"[A-Za-z][A-Za-z'\-]+", v.get("display_name") or v["name"]))
        for st in t["statements"]:
            names |= set(re.findall(r"[A-Za-z][A-Za-z'\-]+", st["speaker"]))
    stop = set(json.loads((TABLES / "allowed.json").read_text())) if (TABLES / "allowed.json").exists() else set()
    layers = [("common", tables["common"])] + [(g, d) for g, d in tables["games"].items()] + \
        [(f"{g} / {c}", d) for g, gd in tables["games"].items() for c, d in gd.get("cases", {}).items()]
    for name, layer in layers:
        bad = sorted({w for v in layer.get("replace", {}).values() for w in re.findall(r"[A-Za-z][A-Za-z'\-]+", v)
                      if w in names and w not in stop and len(w) >= 3}
                     - {w for k in layer.get("replace", {}) for w in re.findall(r"[A-Za-z][A-Za-z'\-]+", k)})
        if bad and check:
            report["problems"].setdefault(f"tables: {name}", []).append(f"new names that are original names: {bad}")
    unused = {}
    for lid, (name, layer) in layer_of.items():
        missing = [k for k in layer.get("strings", {}) if k not in used_by_layer[lid]]
        if missing:
            unused[name] = missing
    if check and not only:
        for name, ks in unused.items():
            report["problems"].setdefault(f"tables: {name}", []).append(
                f"{len(ks)} hand-written string(s) match nothing (wrong key?): {ks[:8]}")
    if check and not only:  # every edited picture is used, and rendered from its current edits
        from .imagedit import stale
        used = {Path(i["path"]).name for t in og_tasks for e in t["court_record"] for i in e.get("images") or []}
        for f in [f for f in spec if not f.startswith("_") and f not in used]:
            report["problems"].setdefault("images", []).append(f"{f}: no task shows this picture")
        for f in stale(spec):
            report["problems"].setdefault("images", []).append(
                f"{f}: edited copy missing or out of date (run `python -m aabench.imagedit`)")
    report["leak_examples"] = dict(leak_examples)
    report["problems"] = dict(report["problems"])
    report["leaks"] = dict(report["leaks"].most_common())
    if check and not only:
        REPORT.write_text(json.dumps({"tasks": report["tasks"], "problems": report["problems"],
                                      "leaks": report["leaks"]}, indent=1, ensure_ascii=False) + "\n")
    return report


def worksheet(prefix: str) -> None:
    """Everything to rewrite in one case (e.g. pw1-01): the cast, Court Record, testimony, times
    and choices, with the keys for "strings" and what the tables currently turn each into."""
    tables = load_tables()
    tasks = [json.loads(l) for l in SRC.read_text().splitlines() if l.strip()]
    tasks = [t for t in tasks if t["id"].startswith(prefix + "-")]
    if not tasks:
        raise SystemExit(f"No case {prefix}")
    rw = Rewriter(_layers(tables, tasks[0]))
    t0 = tasks[0]
    print(f"##### {prefix}: {t0['game_title']} / {t0['case']}  tasks: {', '.join(t['id'] for t in tasks)}")
    seen = set()
    def once(s):
        if s in seen:
            return False
        seen.add(s)
        return True
    print("\n== Court Record (key | name -> now | description -> now)")
    for t in tasks:
        for e in t["court_record"]:
            for v in [e] + e.get("later", []):
                nm = v.get("display_name") or v["name"]
                if not once("rec:" + nm + v["description"]):
                    continue
                print(f"{e['kind'][0].upper()} {key(nm)} {nm}  ->  {rw.text(nm)}")
                d = v["description"]
                print(f"   {key(d)} {d}")
                if rw.override(d) is not None:
                    print(f"   NOW: {rw.text(d)}")
            for c in e.get("check") or []:
                if once("chk:" + c):
                    print(f"   CHECK {key(c)} {c}")
    print("\n== Testimony (key | speaker | text; * = a solution statement)")
    for t in tasks:
        sol = {x.get("statement") for x in t["solutions"]}
        items = ", ".join(x.get("item") or x["action"] for x in t["solutions"])
        print(f"-- {t['id']} {t['title']}  witness {t['witnesses']}  solutions: {items} @ {sorted(i for i in sol if i)}")
        for st in t["statements"]:
            if not once("st:" + st["text"]):
                print(f"   (same as before) {st['index']}")
                continue
            mark = "*" if st["index"] in sol else " "
            print(f"{mark}{st['index']:2} {key(st['text'])} {st['speaker']}: {st['text']}")
            if rw.override(st["text"]) is not None:
                print(f"       NOW: {rw.text(st['text'])}")
    times = Counter()
    rx = re.compile(r"(?i)\b(?:\d{1,2}(?::\d{2})?\s?(?:a\.?m\.?|p\.?m\.?)|\d{1,2}:\d{2}|"
                    r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)(?: o'clock|-thirty)|"
                    r"noon|midnight|\d{1,2}/\d{1,2}(?:/\d{2,4})?|(?:19|20)\d\d)\b")
    labels, notes, words = Counter(), Counter(), Counter()
    def dialog(es):
        for e in es or []:
            for x in (e.get("text"), e.get("note")):
                if x:
                    times.update(m.lower() for m in rx.findall(x))
                    words.update(re.findall(r"\b[A-Z][a-z'\-]+(?:\s+[A-Z][a-z'\-]+)*", rw.words(x)))
            if e.get("note") and not e.get("action"):
                notes[e["note"]] += 1
            for c in e.get("choices", []):
                labels[base_label(c["label"])] += 1
                dialog(c.get("dialogue"))
    for t in tasks:
        for st in t["statements"]:
            times.update(m.lower() for m in rx.findall(st["text"]))
            for n in st.get("press", []) + st.get("present", []):
                dialog(n["dialogue"])
        for e in t["court_record"]:
            for v in [e] + e.get("later", []):
                times.update(m.lower() for m in rx.findall(v["description"]))
        dialog(t.get("resolution"))
    print("\n== Times, dates and years:", ", ".join(f"{k}({v})" for k, v in times.most_common()))
    print("\n== Choices:", " | ".join(f"{rw.words(k)}" for k in labels))
    print("\n== Notes:", " | ".join(rw.words(k)[:90] for k in list(notes)[:60]))
    print("\n== Capitalized words still in dialogue (after the tables):")
    print(", ".join(f"{k}({v})" for k, v in words.most_common() if v >= 1)[:5000])


def main(argv: list[str]) -> int:
    if argv[:1] == ["--worksheet"]:
        for p in argv[1:]:
            worksheet(p)
        return 0
    only = [a for a in argv if not a.startswith("-")] or None
    rep = build(only=only, walks=int(next((a.split("=")[1] for a in argv if a.startswith("--walks=")), 60)))
    for tid, probs in rep["problems"].items():
        print(f"PROBLEM {tid}:")
        for p in probs[:6]:
            print("   ", p)
    if rep["leaks"]:
        print(f"\n{sum(rep['leaks'].values())} leaked word(s):")
        for w, n in list(rep["leaks"].items())[:80]:
            print(f"  {w} x{n}: {rep['leak_examples'][w][0]}")
    print(f"\n{rep['tasks']} tasks; {len(rep['problems'])} with problems; {len(rep['leaks'])} leaked word(s)")
    return 1 if rep["problems"] or rep["leaks"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
