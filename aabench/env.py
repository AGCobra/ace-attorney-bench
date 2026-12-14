"""The cross-examination game a model plays.

The environment replays the wiki's branch trees: pressing a statement plays its Press branch,
presenting an item plays the matching Present branch (an item with no branch of its own at that
statement just costs a penalty: the game's generic wrong-evidence dialogue is not shown), and
dialogue choices or requests for evidence pause until the player answers. The
cross-examination is won when a branch leads to the dialogue that follows it in the transcript,
or, for testimonies with nothing to contradict, once the required statements have been pressed.

Counterfactual tasks supply their own alternate dialogue. The only other text is short bracketed markers for game state:
choices on offer, penalties, testimony and Court Record changes, and the end of the
cross-examination.
"""

from __future__ import annotations

import re

# What the model is shown. Recorded with every run and episode so results from different versions
# aren't mixed. 1: a wrong presentation played the case's generic wrong-evidence dialogue.
# 2: it doesn't; only the [Penalty] marker.
ENV_VERSION = 2

# The main benchmark (see aabench/decontam.py) calls the two actions by plain synonyms; the original
# names keep working (the oracle and the checks use them).
MAIN_ACTIONS = {"probe": "press", "show": "present"}
from collections import Counter, defaultdict

from .parse import norm, text_matches

ORDINALS = {w: i for i, w in enumerate(
    "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth".split(), 1)}
# Stage directions from the wiki that aren't game text.
META_NOTE = re.compile(
    r"(?i)^(leads |adds? statements?|changes? .*statements?|removes? statements?|after |before |"
    r"if |when |during |while |upon |only |note|anime cutscene|rendered |subsequent|first time|otherwise|"
    r"same as|see |\(?optional)")
ADDED = re.compile(r"(?i)^(?:after\s+)?(.+?)\s+(?:is |was |has been |have been )?added to (?:the )?court record")
UPDATED = re.compile(r"(?i)^(?:after\s+)?(?:the details of\s+)?(.+?)\s+(?:is |was |has been |have been )?updated in (?:the )?court record")
RESOLUTION_LINES = 12


def base_label(label: str) -> str:
    return re.sub(r"\s*\([^()]*\)\s*$", "", label).strip()


def condition(label: str) -> str:
    m = re.search(r"\(([^()]*)\)\s*$", label)
    return m.group(1).lower() if m else ""


class CrossExamination:
    def __init__(self, task: dict, max_penalties: int = 5):
        self.task = task
        self.main = task.get("variant") in ("main", "counterfactual")
        self.max_penalties = max_penalties
        self.st = {s["index"]: s for s in task["statements"]}
        self.order = [s["index"] for s in task["statements"]]
        self.visible = [i for i in self.order if not self.st[i].get("hidden")]
        self.initial = list(self.visible)
        self.record = [dict(e) for e in task["court_record"] if not e.get("added_during_cross_exam")]
        self.incoming = [dict(e) for e in task["court_record"] if e.get("added_during_cross_exam")]
        self.slots = {"evidence": 0, "profile": 0}
        for e in self.record + self.incoming:
            e["later"] = list(e.get("later", []))
            e.setdefault("version", 0)
            e.setdefault("display_name", e["name"])
        for e in self.record:
            self._assign_slot(e)
        self.press_count: Counter = Counter()
        self.chosen: dict[int, set] = defaultdict(set)
        self.penalties = 0
        self.status = "playing"           # playing | solved | lost
        self.solved_by: str | None = None
        self.pending: dict | None = None  # a dialogue choice or a request for evidence
        self.any_reveal = self.any_replace = False
        self.stats = Counter()
        self.first_present_correct: bool | None = None
        self.inspected: list[dict] = []   # images the last inspect produced, for the runner
        self.vision = False  # set by the runner for multimodal runs: "text_only" pictures aren't shown

    # ------------------------------------------------------------------ views

    @property
    def done(self) -> bool:
        return self.status != "playing"

    def number_of(self, idx: int) -> int:
        return self.visible.index(idx) + 1

    def testimony_text(self) -> str:
        return "\n".join(f"{n}. {self.st[i]['speaker']}: \"{self.st[i]['text']}\""
                         for n, i in enumerate(self.visible, 1))

    def record_text(self) -> str:
        out = []
        for kind, title in (("evidence", "Evidence"), ("profile", "Profiles")):
            items = [e for e in self.record if e["kind"] == kind]
            if not items:
                continue
            out.append(f"### {title}")
            for e in items:
                meta = ", ".join(x for x in (e.get("type"), e.get("age") and f"age {e['age']}", e.get("gender")) if x)
                out.append(f"- [{e['slot']}] **{e['display_name']}**{f' ({meta})' if meta else ''}: {e['description']}")
            out.append("")
        return "\n".join(out).strip()

    def _assign_slot(self, e: dict) -> None:
        """Court Record position, e.g. E3 / P2: tells apart items that share an official name."""
        self.slots[e["kind"]] += 1
        e["slot"] = ("E" if e["kind"] == "evidence" else "P") + str(self.slots[e["kind"]])

    def item_names(self) -> list[str]:
        return [e["name"] for e in self.record]

    def item_labels(self) -> list[str]:
        return [f"{e['slot']} {e['display_name']}" for e in self.record]

    def status_line(self) -> str:
        return f"[Penalties: {self.penalties}/{self.max_penalties}]"

    # ------------------------------------------------------------------ actions

    def act(self, name: str, args: dict) -> str:
        if self.main:  # the main benchmark's tool names
            name = MAIN_ACTIONS.get(name, name)
        if self.done:
            return "[The cross-examination is over.]"
        self.stats["actions"] += 1
        self.inspected = []
        try:
            if name == "press":
                return self.press(args.get("statement"))
            if name == "present":
                return self.present(args.get("statement"), args.get("evidence") or args.get("item"))
            if name == "inspect":
                return self.inspect(args.get("item") or args.get("evidence"))
            if name == "choose":
                return self.choose(args.get("option"))
            self.stats["invalid"] += 1
            return f"[Unknown action '{name}'.]"
        except _Invalid as e:
            self.stats["invalid"] += 1
            return f"[{e}]\n{self.status_line()}"

    def _statement(self, number) -> int:
        try:
            n = int(number)
        except (TypeError, ValueError):
            raise _Invalid(f"'statement' must be a statement number from 1 to {len(self.visible)}.")
        if not 1 <= n <= len(self.visible):
            raise _Invalid(f"There is no statement {n}; the testimony has {len(self.visible)} statements.")
        return self.visible[n - 1]

    def _item(self, name) -> dict:
        if not isinstance(name, str) or not name.strip():
            raise _Invalid("Name a Court Record item.")
        key = name.strip().strip("[]").upper()
        for e in self.record:
            if e["slot"] == key or e["name"] == name:  # slot, or the internal key (used by the oracle)
                return e
        n = norm(name)
        same = [e for e in self.record if norm(e["display_name"]) == n]
        if len(same) == 1:
            return same[0]
        if len(same) > 1:
            raise _Invalid(f"Several items are named '{name}': {', '.join(e['slot'] for e in same)}. Use one of those.")
        cands = [e for e in self.record if n and (n in norm(e["display_name"]) or norm(e["display_name"]) in n)]
        if len(cands) == 1:
            return cands[0]
        raise _Invalid(f"'{name}' is not in the Court Record. Items: {', '.join(self.item_labels())}")

    def press(self, number) -> str:
        if self.pending:
            raise _Invalid(self._pending_reminder())
        idx = self._statement(number)
        self.stats["presses"] += 1
        head = [f"[Statement {self.number_of(idx)}: \"{self.st[idx]['text']}\"]"]
        count = self.press_count[idx]
        self.press_count[idx] += 1
        node = self._select(self.st[idx]["press"], count, idx)
        lines = self._run([[node["dialogue"], 0]], "press", idx)
        return self._finish(head + lines, "press")

    def present(self, number, item_name) -> str:
        if self.pending and self.pending["kind"] == "choice":
            raise _Invalid(self._pending_reminder())
        item = self._item(item_name)
        self.stats["presents"] += 1
        if self.pending:  # the dialogue asked for evidence
            return self._answer_request(item)
        idx = self._statement(number)
        head = [f"[{item['display_name']} → statement {self.number_of(idx)}: \"{self.st[idx]['text']}\"]"]
        nodes = [n for n in self.st[idx]["present"] if item["name"] in n.get("items", [])]
        if nodes:
            key = f"present:{idx}:{item['name']}"
            node = self._select(nodes, self.stats[key], idx)
            self.stats[key] += 1
            correct = bool(node.get("correct"))
            self._note_first_present(correct)
            lines = self._run([[node["dialogue"], 0]], "present", idx)
            return self._finish(head + lines + ([] if correct else self._penalize()), "present")
        self._note_first_present(False)
        return self._finish(head + self._penalize(), "present")

    def inspect(self, item_name) -> str:
        item = self._item(item_name)
        self.stats["inspects"] += 1
        out = [f"[{item['display_name']}]"]
        v = item.get("version", 0)
        versions = item.get("check") or []
        if versions:
            out.append(versions[min(v, len(versions) - 1)])
        images = [i for i in item.get("images") or [] if not (self.vision and i.get("text_only"))]
        self.inspected = [images[min(v, len(images) - 1)]] if images else []
        if not versions and not self.inspected:
            out.append(item["description"])
        out.append(self._pending_reminder_short() if self.pending else self.status_line())
        return "\n".join(out)

    def choose(self, option) -> str:
        if not self.pending:
            raise _Invalid("There is no choice to make right now.")
        if self.pending["kind"] == "evidence":
            raise _Invalid(self._pending_reminder())
        choices = self.pending["choices"]
        labels = self._labels(choices)
        pick = None
        if isinstance(option, (int, float)) or (isinstance(option, str) and option.strip().isdigit()):
            k = int(option)
            if 1 <= k <= len(labels):
                pick = labels[k - 1]
        elif isinstance(option, str):
            o = norm(option)
            pick = next((l for l in labels if norm(l) == o), None) or \
                next((l for l in labels if o and (o in norm(l) or norm(l) in o)), None)
        if pick is None:
            raise _Invalid(f"'{option}' is not one of the options: {self._options_text(labels)}")
        variants = [c for c in choices if base_label(c["label"]) == pick]
        idx, origin, frames = self.pending["statement"], self.pending["origin"], self.pending["frames"]
        count = self.stats[f"choice:{pick}"]
        self.stats[f"choice:{pick}"] += 1
        c = self._select(variants, count, idx)
        self.pending = None
        self.chosen[idx].add(norm(pick))
        frames.append([c["dialogue"], 0])
        lines = self._run(frames, origin, idx)
        return self._finish(self._with_penalty(lines, bool(c.get("penalty"))), origin)

    # ------------------------------------------------------------------ internals

    def _answer_request(self, item: dict) -> str:
        p = self.pending
        match = next((c for c in p["choices"] if item["name"] in c.get("items", [])), None)
        fallback = next((c for c in p["choices"] if c.get("fallback")), None)
        self.pending = None
        c = match or fallback
        wrong = c is None or c is fallback or bool(c.get("penalty"))
        self._note_first_present(not wrong)
        head = [f"[{item['display_name']}]"]
        if c is None:  # the transcript has no response for anything else: penalty, back to testimony
            return self._finish(head + self._penalize(), p["origin"])
        frames = p["frames"] + [[c["dialogue"], 0]]
        lines = self._run(frames, p["origin"], p["statement"])
        return self._finish(head + self._with_penalty(lines, wrong), p["origin"])

    def _with_penalty(self, lines: list[str], penalized: bool) -> list[str]:
        if not penalized:
            return lines
        pen = self._penalize()
        if self.pending:  # keep the next prompt last
            return lines[:-1] + pen + lines[-1:]
        return lines + pen

    def _note_first_present(self, correct: bool) -> None:
        if self.first_present_correct is None:
            self.first_present_correct = correct
        if not correct:
            self.stats["wrong_presents"] += 1

    def _penalize(self) -> list[str]:
        self.penalties += 1
        if self.penalties >= self.max_penalties:
            self.status = "lost"
            self.pending = None
            return ["[Penalty. No penalties left: the defense has lost.]"]
        return ["[Penalty]"]

    def _finish(self, lines: list[str], origin: str) -> str:
        if self.status == "playing" and not self.pending and origin == "press" and self._press_goal_met():
            self._solve("press_until", lines)
        if self.status == "playing":
            lines.append(self.status_line())
        return "\n".join(l for l in lines if l is not None)

    def _solve(self, how: str, lines: list[str]) -> None:
        self.status = "solved"
        self.solved_by = how
        self.pending = None
        res = []
        for e in self.task.get("resolution", []):
            if "text" in e:
                res.append(f"{e['speaker']}: {e['text']}" if e["speaker"] else e["text"])
            if len(res) >= RESOLUTION_LINES:
                break
        lines += res + ["[The cross-examination is over.]"]

    def _press_goal_met(self) -> bool:
        """For testimonies with nothing to contradict: have the required statements been pressed
        (with the required dialogue choice, where the transcript names one)?"""
        for sol in self.task.get("solutions", []):
            if sol["action"] != "press_until":
                continue
            ok = True
            for req in sol["requirements"]:
                hit = False
                for i in req["any_of"]:
                    for j in [i] + [j for j, s in self.st.items() if s.get("replaces") == i]:
                        if self.press_count[j] and (not req.get("choice") or norm(req["choice"]) in self.chosen[j]):
                            hit = True
                ok &= hit
            if ok:
                return True
        return False

    def _select(self, nodes: list[dict], count: int, idx: int) -> dict:
        def score(node):
            c = condition(node["label"])
            checks = []
            if re.search(r"subsequent|second time|after the first|again|onwards?|repeat", c):
                checks.append(count >= 1)
            if re.search(r"first time|initially", c):
                checks.append(count == 0)
            if re.search(r"after (pressing|hearing) all( other)? statements", c):
                checks.append(all(self.press_count[i] for i in self.visible if i != idx))
            if re.search(r"before (pressing|hearing) all", c):
                checks.append(not all(self.press_count[i] for i in self.visible if i != idx))
            for when, quoted in re.findall(r'(after|before) adding statements? "([^"]+)"', node["label"], re.I):
                shown = any(norm(self.st[i]["text"]) == norm(quoted) for i in self.visible)
                checks.append(shown if when.lower() == "after" else not shown)
            if not re.search(r'adding statements? "', node["label"], re.I):
                if "after adding" in c:
                    checks.append(self.any_reveal)
                if "before adding" in c:
                    checks.append(not self.any_reveal)
            if re.search(r"after (changing|modifying)", c):
                checks.append(self.any_replace)
            if re.search(r"before (changing|modifying)", c):
                checks.append(not self.any_replace)
            # "after pressing third and fourth statements", 'after selecting "X" upon pressing fifth
            # statement and pressing sixth statement', "before pressing the second statement", ...
            ords = "|".join(ORDINALS)
            for m in re.finditer(r'(?:selecting "([^"]+)" upon )?pressing ((?:(?:the|and|or|,|\s)*(?:'
                                 + ords + r"))+) statements?", c):
                prior = re.findall(r"\b(after|before)\b", c[:m.start()])
                when = prior[-1] if prior else "after"
                ks = [ORDINALS[w] for w in re.findall(ords, m.group(2))]
                idxs = [self.initial[k - 1] for k in ks if k <= len(self.initial)]
                if m.group(1):
                    hits = [norm(m.group(1)) in self.chosen[i] for i in idxs]
                else:
                    hits = [self.press_count[i] > 0 for i in idxs]
                ok = (any(hits) if " or " in m.group(2) else all(hits)) and bool(hits)
                checks.append(ok if when == "after" else not ok)
            for when, label in re.findall(r'(after|before) (?:correctly )?selecting "([^"]+)"(?! upon pressing)', c):
                picked = any(norm(label) in v for v in self.chosen.values())
                checks.append(picked if when == "after" else not picked)
            return (sum(not x for x in checks), -sum(checks))
        return min(enumerate(nodes), key=lambda p: (score(p[1]), p[0]))[1]

    @staticmethod
    def _labels(choices: list[dict]) -> list[str]:
        return list(dict.fromkeys(base_label(c["label"]) for c in choices))

    def _options_text(self, labels: list[str]) -> str:
        return " | ".join(f"{k}) {l}" for k, l in enumerate(labels, 1))

    def _pending_reminder(self) -> str:
        if self.pending["kind"] == "evidence":
            return ("Show" if self.main else "Present") + " a Court Record item first."
        return f"Choose first: {self._options_text(self._labels(self.pending['choices']))}"

    def _pending_reminder_short(self) -> str:
        if self.pending["kind"] == "evidence":
            return "[Show evidence]" if self.main else "[Present evidence]"
        return f"[Choose: {self._options_text(self._labels(self.pending['choices']))}]"

    def _run(self, frames: list, origin: str, idx: int) -> list[str]:
        """Play dialogue entries until the branch ends, pauses for an answer, or solves."""
        lines: list[str] = []
        while frames:
            es, i = frames[-1]
            if i >= len(es):
                frames.pop()
                continue
            e = es[i]
            frames[-1][1] = i + 1
            if "text" in e:
                lines.append(f"{e['speaker']}: {e['text']}" if e["speaker"] else e["text"])
            elif "note" in e:
                a = e.get("action")
                if a is None:
                    self._record_note(e["note"], lines)
                    continue
                t = a["type"]
                if t == "solve":
                    self._solve(origin, lines)
                    return lines
                if t == "back":
                    return lines
                if t == "game_over":
                    self.status = "lost"
                    lines.append("[The defense has lost.]")
                    return lines
                if t == "goto":
                    if not self._goto(frames, a["target"]):
                        return lines
                    continue
                if t == "testimony_change":
                    self._change_testimony(a, lines)
            elif "choices" in e:
                kind = "evidence" if e.get("present_prompt") else "choice"
                self.pending = {"kind": kind, "choices": e["choices"], "frames": frames,
                                "origin": origin, "statement": idx}
                lines.append(self._pending_reminder_short())
                return lines
        return lines

    def _goto(self, frames: list, target: str) -> bool:
        """Jump to the line a branch 'leads to', searching the current and enclosing branches."""
        for f in range(len(frames) - 1, -1, -1):
            es, i = frames[f]
            for k in range(i, len(es)):
                if _line_matches(target, es[k].get("text") or ""):
                    del frames[f + 1:]
                    frames[f][1] = k
                    return True
        return False

    def _record_note(self, note: str, lines: list[str]) -> None:
        if (m := ADDED.match(note.strip("()'\" "))):
            lines.append(note)
            n = norm(m.group(1))
            for e in list(self.incoming):
                d = norm(e["display_name"])
                if n and (d == n or n in d or d in n):
                    self.incoming.remove(e)
                    self._assign_slot(e)
                    self.record.append(e)
                    lines.append(f"[{e['slot']} {e['display_name']}: {e['description']}]")
                    return
            return
        if (m := UPDATED.match(note.strip("()'\" "))):
            lines.append(note)
            n = norm(m.group(1))
            for e in self.record:
                d = norm(e["display_name"])
                if n and (d == n or n in d or d in n) and e["later"]:
                    nxt = e["later"].pop(0)
                    e["display_name"], e["description"] = nxt["name"], nxt["description"]
                    e["version"] = e.get("version", 0) + 1
                    lines.append(f"[{e['slot']} {e['display_name']}: {e['description']}]")
                    return
            return
        if not META_NOTE.match(note):
            lines.append(note)

    def _change_testimony(self, a: dict, lines: list[str]) -> None:
        changed = False
        for i in a.get("reveal", []):
            if i not in self.visible:
                self._insert(i)
                self.any_reveal = changed = True
        for ch in a.get("replace", []):
            frm, to = ch["from"], ch["to"]
            if to in self.visible:
                continue
            if frm in self.visible:
                self.visible[self.visible.index(frm)] = to
            else:
                self._insert(to)
            self.any_replace = changed = True
        for i in a.get("remove", []):
            if i in self.visible:
                self.visible.remove(i)
                changed = True
        if changed:
            lines.append("[Testimony updated]")
            lines.append(self.testimony_text())

    def _insert(self, idx: int) -> None:
        pos = self.order.index(idx)
        for k, v in enumerate(self.visible):
            if self.order.index(v) > pos:
                self.visible.insert(k, idx)
                return
        self.visible.append(idx)

    def snapshot(self) -> dict:
        """Game state for display (the web UI)."""
        pending = None
        if self.pending:
            pending = {"kind": self.pending["kind"],
                       "options": self._labels(self.pending["choices"]) if self.pending["kind"] == "choice" else []}
        return {
            "testimony": [{"n": n, "idx": i, "speaker": self.st[i]["speaker"], "text": self.st[i]["text"],
                           "pressed": self.press_count[i], "revealed": bool(self.st[i].get("hidden"))}
                          for n, i in enumerate(self.visible, 1)],
            "penalties": self.penalties, "max_penalties": self.max_penalties, "status": self.status,
            "pending": pending,
            "record": [{"name": e["display_name"], "slot": e["slot"], "kind": e["kind"], "description": e["description"],
                        "meta": ", ".join(x for x in (e.get("type"), e.get("age") and f"age {e['age']}", e.get("gender")) if x),
                        "icon": e.get("icon"), "images": [i["path"] for i in e.get("images", [])]}
                       for e in self.record],
        }

    def result(self) -> dict:
        return {
            "status": self.status,
            "solved": self.status == "solved",
            "solved_by": self.solved_by,
            "penalties": self.penalties,
            "actions": self.stats["actions"],
            "presses": self.stats["presses"],
            "presents": self.stats["presents"],
            "inspects": self.stats["inspects"],
            "wrong_presents": self.stats["wrong_presents"],
            "invalid_actions": self.stats["invalid"],
            "first_present_correct": self.first_present_correct,
        }


class _Invalid(Exception):
    pass


def _line_matches(target: str, txt: str) -> bool:
    if not txt:
        return False
    nt = norm(target)
    if nt and norm(txt).startswith(nt):
        return True
    if not nt and txt.strip().startswith(target.strip()[:3]):
        return True
    return bool(nt) and text_matches(target, [txt])
