"""Extracts cross-examinations from a case's transcript pages.

Each cross-examination becomes a set of statements; each statement carries the wiki's branch
trees for pressing it and for presenting Court Record items at it. Branch trees are lists of
dialogue entries:

    {"speaker": "Phoenix", "text": "Hold it!"}
    {"note": "Leads to: \"...\"", "action": {...}}       # stage direction, maybe with an effect
    {"choices": [{"label": "Go for it", "dialogue": [...]}, ...]}

A branch "solves" the cross-examination when it leads to the dialogue that follows the
cross-examination in the transcript.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

from .records import CaseRecord, RecordItem
from .transcript import Element, tokenize

GREEN = re.compile(r"^\s*(\{\{\s*tt\s*\|\s*)?\{\{\s*color\s*\|\s*green\s*\|", re.I)
WRONG_PRESENT = re.compile(
    r"(?i)^present(ing)?\s+(anything|anywhere|anyone|anybody|any\b|other|wrong|incorrect|nothing|"
    r"something else|evidence other|a different|everything else|all other)")
LEADS_TO = re.compile(r"(?i)^leads to:?\s*(.*)$", re.S)
LEADS_BACK = re.compile(r"(?i)^leads back to:?\s*(.*)$", re.S)
BACK_TARGET = re.compile(r"(?i)^(the\s+)?(cross[- ]examination|rebuttal|testimony|examination|argument)\b")
ADDS = re.compile(r'(?i)\badds? statements?:?\s+"(.+?)"(?:\s+and\s+"(.+?)")?')
CHANGES = re.compile(r'(?i)changes? statement from\s+"(.+?)"\s+(?:or\s+"(.+?)"\s+)?to\s+"(.+?)"')
REMOVES = re.compile(r'(?i)\bremoves? statements?\s+"(.+?)"')
PENALTY_NOTE = re.compile(r"(?i)infinite penalty|game over|too many penalties|guilty verdict")
PENALTY_LINE = re.compile(r"(?i)\bpenal(ty|ize|ise|ized|ised|ties)\b|\boverruled\b")
ADDED_EVENT = re.compile(r"(?i)^(?:after\s+)?(.+?)\s+(?:is |was |has been |have been )?added to (?:the )?court record")
UPDATED_EVENT = re.compile(r"(?i)^(?:after\s+)?(.+?)\s+(?:is |was |has been |have been )?updated in (?:the )?court record")
HONORIFIC = r"(?:Mr|Ms|Mrs|Miss|Dr|Detective|Det|Prosecutor|Officer|Lady|Lord|Inspector|Agent|Sir|Madame|Mister)\.?"
MAX_CONTEXT_ENTRIES = 60


def norm(s: str) -> str:
    s = s.lower().replace("’", "'").replace("“", '"').replace("”", '"').replace("…", "...")
    s = re.sub(r"[\"'`.,!?:;()\[\]~*-]", " ", s)
    s = re.sub(r"\b(the|a|an)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------------------------------------
# Branch trees


def entries(elements: list[Element]) -> list[dict]:
    """Serialize elements into dialogue entries, grouping consecutive boxes into one choice."""
    out: list[dict] = []
    group = None
    i = 0
    while i < len(elements):
        el = elements[i]
        if el.kind == "box":
            if group is None:
                group = {"choices": []}
                out.append(group)
            group["choices"].append({"label": el.name, "dialogue": entries(el.children)})
            i += 1
            continue
        group = None
        if el.kind == "line":
            out.append({"speaker": el.speaker, "text": el.text})
        elif el.kind == "note" and el.text:
            text = el.text
            # ''Leads to:''<br> "target" spans two notes; join them.
            if re.match(r"(?i)^leads (back )?to:?$", text) and i + 1 < len(elements) \
                    and elements[i + 1].kind in ("note", "line"):
                nxt = elements[i + 1]
                text = f"{text} {nxt.text if nxt.kind == 'note' else nxt.speaker + ': ' + nxt.text}"
                i += 1
            out.append({"note": text})
        i += 1
    return out


def flat_texts(es: list[dict], notes: bool = True) -> list[str]:
    out = []
    for e in es:
        if "text" in e:
            out.append(e["text"])
        elif "note" in e and notes:
            out.append(e["note"])
        elif "choices" in e:
            for c in e["choices"]:
                out.extend(flat_texts(c["dialogue"], notes))
    return out


def _target(raw: str) -> str:
    t = raw.strip().strip('"“”').strip()
    t = re.sub(r'^[^:"]{1,40}:\s+', "", t) if not t.startswith('"') else t
    return t.strip().strip('"“”').strip()


def text_matches(target: str, texts: list[str]) -> bool:
    nt = norm(target)
    if len(nt) < 2:
        return False
    for t in texts:
        nx = norm(t)
        if nt == nx or (len(nt) >= 6 and nt in nx) or (len(nx) >= 12 and nx in nt):
            return True
    return False


def head_matches(target: str, texts: list[str]) -> bool:
    """Does `target` (often truncated, e.g. "Acro...") start one of the first lines in `texts`?"""
    raw = target.strip().rstrip(".…").strip()
    nt = norm(target)
    for t in texts[:3]:
        if nt and norm(t).startswith(nt):
            return True
        if len(nt) > 25 and difflib.SequenceMatcher(None, nt, norm(t)).ratio() > 0.9:
            return True  # small typos between the branch note and the line it points to
        if not nt and raw == "" and t.strip().startswith(target.strip()[:3]):
            return True
    return False


class Annotator:
    """Attaches machine-readable actions to stage-direction notes inside branch trees."""

    def __init__(self, statements: list["Statement"], exit_texts: list[str],
                 after_texts: list[str] = (), body_texts: list[str] = ()):
        self.statements = statements
        self.exit_texts = exit_texts
        self.after_texts = list(after_texts)
        self.body_texts = list(body_texts)

    def exits(self, target: str) -> bool:
        if head_matches(target, self.exit_texts) or text_matches(target, self.exit_texts):
            return True
        # Further down (e.g. after a short interjection), as long as it isn't a line inside the
        # cross-examination itself.
        return text_matches(target, self.after_texts) and not text_matches(target, self.body_texts)

    def _find(self, text: str) -> "Statement | None":
        n = norm(text)
        return next((s for s in self.statements if norm(s.text) == n), None) or \
            next((s for s in self.statements if n and (n in norm(s.text) or norm(s.text) in n)), None)

    def note_action(self, note: str, owner: "Statement") -> dict | None:
        if (m := LEADS_BACK.match(note)):
            rest = m.group(1).strip()
            if not rest or BACK_TARGET.match(rest):
                return {"type": "back"}
            target = _target(rest)
            if self.exits(target):
                return {"type": "solve", "target": target}
            return {"type": "goto", "target": target}
        if (m := LEADS_TO.match(note)):
            target = _target(m.group(1))
            if PENALTY_NOTE.search(target):
                return {"type": "game_over"}
            if self.exits(target):
                return {"type": "solve", "target": target}
            return {"type": "goto", "target": target}
        if PENALTY_NOTE.search(note) and len(note) < 80:
            return {"type": "game_over"}
        act: dict = {}
        added = []
        for m in ADDS.finditer(note):
            for txt in filter(None, m.groups()):
                if (s := self._find(txt)) and s is not owner:
                    added.append(s.index)
        changes = []
        for m in CHANGES.finditer(note):
            frm_texts, to = [t for t in m.groups()[:2] if t], m.group(3)
            dst = self._find(to)
            src = next((s for t in frm_texts if (s := self._find(t))), None)
            if dst and src and dst is not src:
                changes.append({"from": src.index, "to": dst.index})
        removed = [s.index for m in REMOVES.finditer(note) if (s := self._find(m.group(1)))]
        if added:
            act["reveal"] = added
        if changes:
            act["replace"] = changes
        if removed:
            act["remove"] = removed
        if act:
            act["type"] = "testimony_change"
            return act
        return None

    def annotate(self, es: list[dict], owner: "Statement") -> None:
        for e in es:
            if "note" in e:
                if (a := self.note_action(e["note"], owner)):
                    e["action"] = a
            elif "choices" in e:
                for c in e["choices"]:
                    self.annotate(c["dialogue"], owner)
                    c["penalty"] = branch_penalized(c["dialogue"])


def branch_penalized(es: list[dict]) -> bool:
    for e in es:
        if "text" in e and PENALTY_LINE.search(e["text"]):
            return True
        if e.get("action", {}).get("type") == "game_over":
            return True
    return False


def can_solve(es: list[dict]) -> bool:
    for e in es:
        a = e.get("action", {})
        if a.get("type") == "solve":
            return True
        if a.get("type") in ("back", "goto", "game_over"):
            return False
        if "choices" in e:
            if any(can_solve(c["dialogue"]) for c in e["choices"]):
                return True
            # a branch may "goto" a line after the choice group, so keep scanning
    return False


def collect_changes(es: list[dict]):
    for e in es:
        a = e.get("action")
        if a and a.get("type") == "testimony_change":
            yield a
        if "choices" in e:
            for c in e["choices"]:
                yield from collect_changes(c["dialogue"])


# ---------------------------------------------------------------------------------------------
# Cross-examinations


@dataclass
class Statement:
    index: int
    speaker: str
    text: str
    boxes: list[Element] = field(default_factory=list)
    hidden: bool = False


@dataclass
class CrossExam:
    page: int
    key: tuple[int, int]
    title: str
    statements: list[Statement]
    tail: list[Element]            # non-statement elements after the last statement
    testimony: list[dict]
    lead_in: list[dict]            # between the testimony and the cross-examination
    pre_testimony: list[dict]      # the scene leading up to the testimony
    resolution: list[dict]         # what follows the cross-examination once it is broken
    after_texts: list[str]         # every line from the end of the cross-examination to the next one
    body_texts: list[str]          # every line inside the cross-examination
    end_key: tuple[int, int] = (0, 0)


def _segment(elements: list[Element], start: int) -> tuple[list[Element], int]:
    out, j = [], start
    while j < len(elements) and elements[j].kind not in ("sep", "header"):
        out.append(elements[j])
        j += 1
    return out, j


def extract_cross_exams(pages: list[list[Element]]) -> list[CrossExam]:
    out = []
    for p, elements in enumerate(pages):
        for i, el in enumerate(elements):
            if el.kind != "header" or el.name != "cross":
                continue
            body, j = _segment(elements, i + 1)
            statements: list[Statement] = []
            tail: list[Element] = []
            for b in body:
                if b.kind == "line" and GREEN.match(b.raw):
                    statements.append(Statement(len(statements) + 1, b.speaker, b.text.replace("\n", " ").strip()))
                    tail = []
                elif b.kind == "box" and statements and not tail:
                    statements[-1].boxes.append(b)
                elif b.kind in ("line", "note", "box"):
                    tail.append(b)
            if not statements:
                continue

            # Testimony block, lead-in and preceding scene.
            testimony, lead_in, pre = [], [], []
            k = i - 1
            while k >= 0 and elements[k].kind != "header":
                k -= 1
            if k >= 0 and elements[k].name == "testimony":
                seg, m = _segment(elements, k + 1)
                for e in seg:
                    if e.kind == "line":
                        testimony += [{"speaker": e.speaker, "text": t.strip()} for t in e.text.split("\n") if t.strip()]
                lead_in = entries([e for e in elements[m:i] if e.kind != "sep"])
                q = k - 1
                while q >= 0 and elements[q].kind == "sep":
                    q -= 1
                s0 = q
                while s0 >= 0 and elements[s0].kind not in ("sep", "header"):
                    s0 -= 1
                pre = entries(elements[s0 + 1:q + 1])[-MAX_CONTEXT_ENTRIES:]
            else:
                lead_in = entries([e for e in elements[k + 1:i] if e.kind != "sep"])[-MAX_CONTEXT_ENTRIES:]

            # Resolution: the segment after the cross-examination (possibly on the next page).
            r = j + 1 if j < len(elements) and elements[j].kind == "sep" else j
            seg, _ = _segment(elements, r)
            rest = elements[r:] + (pages[p + 1] if p + 1 < len(pages) else [])
            if not seg and r >= len(elements) and p + 1 < len(pages):
                seg, _ = _segment(pages[p + 1], 0)
            # Everything up to the next testimony / cross-examination: branch targets that land
            # here leave the cross-examination.
            after = []
            for e in rest:
                if e.kind == "header" or len(after) > 200:
                    break
                if e.kind != "sep":
                    after.append(e)
            out.append(CrossExam(p, (p, el.pos), el.title, statements, tail, testimony,
                                 lead_in, pre, entries(seg), flat_texts(entries(after)),
                                 flat_texts(entries(body), notes=False),
                                 (p, elements[j].pos if j < len(elements) else 10 ** 12)))
    return out


def present_targets(box_name: str, items: list[RecordItem], strict: bool = False) -> list[RecordItem]:
    """Court Record items a "Present X" / "Present X or Y" branch is for. `strict` skips the
    partial matching used for labels like "Present <detail> in <evidence>"."""
    m = re.match(r"(?i)^present(?:ing)?\s+(.*)$", box_name.strip())
    if not m or WRONG_PRESENT.match(box_name.strip()):
        return []
    body = re.sub(r"\s*\(.*$", "", m.group(1)).strip()            # "(after ...)" conditions
    whole = present_target(body, items, strict)
    parts = [p for p in re.split(r"\s*,\s*(?:or\s+)?|\s+or\s+", body) if p.strip()]
    if len(parts) > 1:
        found = [present_target(p, items, strict) for p in parts]
        if all(found):
            return list({id(x): x for x in found}.values())
    return [whole] if whole else []


def present_target(target: str, items: list[RecordItem], strict: bool = False) -> RecordItem | None:
    target = re.sub(r"(?i)\s+(profile|evidence)$", "", target.strip()).strip()
    if strict:
        n = norm(target)
        return next((it for it in items if any(norm(x) == n for x in it.names)), None)
    if (it := match_item(target, items)):
        return it
    # "Present <part> in <evidence>", "Present <evidence>'s <detail>", "... with <evidence>"
    for sep in (" in ", " on ", " of ", " from ", " with ", " at ", "'s "):
        if sep in target:
            for piece in (target.rsplit(sep, 1)[-1], target.split(sep, 1)[0]):
                if (it := match_item(piece, items)):
                    return it
    return None


def match_item(name: str, items: list[RecordItem], kind: str | None = None) -> RecordItem | None:
    """Best Court Record item for a name mentioned in the transcript."""
    n = norm(name)
    if not n:
        return None
    pool = [it for it in items if kind is None or it.kind == kind]
    for it in pool:
        if any(norm(x) == n for x in it.names):
            return it
    best, best_len = None, 0
    for it in pool:
        for x in it.names:
            nx = norm(x)
            if nx and (re.search(rf"\b{re.escape(nx)}\b", n) or re.search(rf"\b{re.escape(n)}\b", nx)):
                if len(nx) > best_len:
                    best, best_len = it, len(nx)
    if best:
        return best
    toks = set(n.split())
    for it in pool:
        for x in it.names:
            tx = set(norm(x).split())
            if tx and len(toks & tx) / len(toks | tx) >= 0.5:
                return it
    return None


# ---------------------------------------------------------------------------------------------
# Court Record state over time


def walk(elements: list[Element], page: int):
    for el in elements:
        yield (page, el.pos), el
        if el.kind == "box":
            yield from walk(el.children, page)


def record_events(pages: list[list[Element]], items: list[RecordItem]):
    """[(position, item, 'added'|'updated')] for every Court Record change in the transcript."""
    events = []
    for p, elements in enumerate(pages):
        for key, el in walk(elements, p):
            if el.kind not in ("line", "note"):
                continue
            for line in el.text.split("\n"):
                line = line.strip().strip("()'\"")
                for kind, rx in (("added", ADDED_EVENT), ("updated", UPDATED_EVENT)):
                    if (m := rx.match(line)):
                        name = re.sub(r"(?i)^(the\s+)?(details of\s+)?", "", m.group(1)).strip(" '\"")
                        name = re.sub(r"(?i)'s profile$|\s+profile$", "", name)
                        if (it := match_item(name, items)):
                            events.append((key, it, kind))
    events.sort(key=lambda e: e[0])
    return events


def first_mentions(pages: list[list[Element]], items: list[RecordItem]) -> dict[int, tuple[int, int]]:
    """Earliest position each item (by id()) is named in dialogue (or speaks, for profiles)."""
    patterns = {}
    for it in items:
        pats, speakers = [], set()
        for name in it.names:
            name = re.sub(r"\s*\(.*?\)", "", name).strip()
            if not name or set(name) <= set("?"):
                continue
            pats.append(re.escape(name))
            if it.kind == "profile":
                toks = [t for t in name.split() if len(t) >= 3]
                if len(toks) > 1:
                    pats.append(rf"{HONORIFIC}\s+{re.escape(toks[-1])}")
                speakers |= {t.lower() for t in toks} | {name.lower()}
        if pats:
            patterns[id(it)] = (re.compile(r"\b(?:" + "|".join(pats) + r")\b", re.I if it.kind == "evidence" else 0), speakers)
    seen: dict[int, tuple[int, int]] = {}
    for p, elements in enumerate(pages):
        for key, el in walk(elements, p):
            if el.kind not in ("line", "note"):
                continue
            text = el.text
            for iid, (rx, speakers) in patterns.items():
                if iid not in seen and ((el.kind == "line" and el.speaker.lower() in speakers) or rx.search(text)):
                    seen[iid] = key
    return seen


def court_record_at(key: tuple[int, int], record: CaseRecord, events, mentions,
                    forced: set[int], attorney: str = "") -> list[dict]:
    """The Court Record as it stood at `key`: [{item, name, description, later, natural}], where
    `later` holds descriptions from future updates and `natural` is False for items included only
    because a branch of this cross-examination presents them."""
    added_at: dict[int, tuple[int, int]] = {}
    for pos, it, kind in events:
        if kind == "added":
            added_at.setdefault(id(it), pos)
    updates: dict[int, int] = {}
    for pos, it, kind in events:
        if kind == "updated" and pos < key and (id(it) not in added_at or added_at[id(it)] < pos):
            updates[id(it)] = updates.get(id(it), 0) + 1
    from .records import is_attorney_label, same_attorney
    out = []
    for it in record.items:
        # Court Records split by attorney: keep only the cross-examining attorney's section.
        if it.attorney and attorney and is_attorney_label(it.attorney) and not same_attorney(it.attorney, attorney):
            continue
        if it.kind == "evidence":
            if id(it) in added_at:
                natural = added_at[id(it)] < key
            else:  # never announced: a starting item, or mentioned before this point
                natural = id(it) not in mentions or mentions[id(it)] < key
        else:
            natural = id(it) in mentions and mentions[id(it)] < key
        if natural or id(it) in forced:
            u = updates.get(id(it), 0)
            # Descriptions written for one attorney ("when playing as Edgeworth"): use the ones
            # for this cross-examination's attorney.
            descs = it.descriptions
            who = it.description_attorneys or [""] * len(descs)
            if attorney and any(who):
                descs = [d for d, w in zip(descs, who) if not w or same_attorney(w, attorney)] or descs
            out.append({"item": it, "name": it.names[min(u, len(it.names) - 1)],
                        "description": descs[min(u, len(descs) - 1)] if descs else "",
                        "later": [{"name": it.names[min(k, len(it.names) - 1)], "description": d}
                                  for k, d in enumerate(descs) if k > u],
                        "natural": natural, "added_at": added_at.get(id(it)), "update_index": u})
    return out


def load_pages(texts: list[str]) -> list[list[Element]]:
    return [tokenize(t) for t in texts]
