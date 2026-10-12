"""Checks that every piece of text the benchmark shows a model is exactly what the Ace Attorney
Wiki displays, by comparing against the wiki's own rendering of each page (MediaWiki's HTML
output, with hidden elements removed).

    python -m aabench.verify

This verifies the extraction, not the wiki: the wiki is a fan transcription of the games, and the
games' own script data isn't available to compare against.
"""

from __future__ import annotations

import html as htmlmod
import json
import re
import sys
from collections import Counter
from html.parser import HTMLParser

from . import wiki
from .wikitext import SHOUTS

RENDERED = wiki.RAW / "rendered"
VOID = {"br", "img", "hr", "input", "meta", "link", "wbr", "source", "col"}
BLOCK = {"p", "div", "td", "th", "tr", "li", "dd", "dt", "table", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre"}
SHOUT_WORDS = {w for _, w in SHOUTS}


class _Text(HTMLParser):
    """Visible text of a rendered page, with \x00 at block boundaries and \n at <br>."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.stack, self.skip, self.explain = [], [], 0, 0

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            if tag == "br":
                self.out.append("\n")
            return
        style = (dict(attrs).get("style") or "").replace(" ", "").lower()
        hidden = "display:none" in style
        explain = "explain" in (dict(attrs).get("class") or "").split()
        self.stack.append((tag, hidden, explain))
        self.skip += hidden
        self.explain += explain
        if tag in BLOCK:
            self.out.append("\x00")

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        while self.stack:
            t, hidden, explain = self.stack.pop()
            self.skip -= hidden
            self.explain -= explain
            if t == tag:
                break
        if tag in BLOCK:
            self.out.append("\x00")

    def handle_data(self, data):
        if self.explain and data.strip() in ("*", "!", "†", "‡", "?", "**"):
            return  # footnote marker of an editor's note (tooltip), not page text
        if not self.skip:
            self.out.append(data)


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", htmlmod.unescape(s)).strip()


def rendered_blocks(title: str) -> list[str]:
    """Visible text blocks (paragraphs, table cells, list items) of the wiki's rendering of
    `title`, each with its <br> line breaks kept as \n. Cached."""
    path = RENDERED / (re.sub(r"[^A-Za-z0-9._ -]+", "_", title).strip() + ".json")
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    data = wiki._api({"action": "parse", "page": title, "prop": "text", "redirects": 1, "disablelimitreport": 1})
    p = _Text()
    p.feed(data.get("parse", {}).get("text", ""))
    blocks = [b.strip() for b in "".join(p.out).split("\x00") if b.strip()]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(blocks, ensure_ascii=False), encoding="utf-8")
    return blocks


# Editorial additions the extraction deliberately leaves out, removed from the wiki's rendering
# before comparing: "[sic]" typo flags, the "↳" marking an updated description, and "Click here
# for details" pointers.
EDITORIAL = [re.compile(r"(?i) ?\[sic\]"), re.compile(r"^↳\s*", re.M),
             re.compile(r"(?i)\s*(?:click|touch|tap)\b[^.\n]*?\bhere\b[^.\n]*\.?")]


def _editorial(b: str) -> str:
    for rx in EDITORIAL:
        b = rx.sub("", b)
    return b


class Index:
    """Exact-match lookups over a set of rendered pages: whole blocks and whole lines."""

    def __init__(self, titles):
        self.blocks, self.lines, self.text = set(), set(), []
        for t in titles:
            for b in map(_editorial, rendered_blocks(t)):
                self.blocks.add(norm(b))
                self.text.append(norm(b))
                for ln in b.split("\n"):
                    if ln.strip():
                        self.lines.add(norm(ln))
        self.joined = " \x00 ".join(self.text)

    def exact(self, s: str) -> bool:
        n = norm(s)
        return n in self.blocks or n in self.lines

    def block_starting(self, s: str) -> bool:
        n = norm(s)
        return any(b.startswith(n) for b in self.blocks)

    def contains(self, s: str) -> bool:
        return norm(s) in self.joined


def _dialogue(es):
    for e in es:
        if "text" in e:
            yield ("line", e["speaker"], e["text"])
        elif "note" in e and "action" not in e:
            yield ("note", "", e["note"])
        elif "choices" in e:
            for c in e["choices"]:
                yield ("choice label", "", c["label"])
                yield from _dialogue(c["dialogue"])


def task_strings(t: dict):
    """(where, kind, text) for every transcript string a task can show."""
    for s in t["statements"]:
        yield (f"statement {s['index']}", "statement", s["text"])
        yield (f"statement {s['index']}", "speaker", s["speaker"])
        for n in s["press"] + s["present"]:
            for kind, spk, txt in _dialogue(n["dialogue"]):
                yield (f"statement {s['index']} / {n['label']}", kind, f"{spk}: {txt}" if spk else txt)
    for g in t.get("generic_wrong_present", []):
        for kind, spk, txt in _dialogue(g["dialogue"]):
            yield ("wrong-evidence response", kind, f"{spk}: {txt}" if spk else txt)
    for e in t.get("resolution", [])[:12]:
        if "text" in e:
            yield ("resolution", "line", f"{e['speaker']}: {e['text']}" if e["speaker"] else e["text"])


DETAIL_LINK_TEXT = re.compile(r"(?i)\s*(?:click|touch|tap|press|see)\b[^.]*?\bhere\b[^.]*\.?")


def main() -> int:
    manifest = json.loads((wiki.RAW / "manifest.json").read_text())
    pages = {c["title"]: c["transcripts"] for g in manifest.values() for c in g["cases"]}
    tasks = [json.loads(l) for l in (wiki.ROOT / "data" / "benchmark.jsonl").read_text().splitlines() if l.strip()]
    indexes: dict[str, Index] = {}
    checked, problems, shouts = Counter(), [], 0
    for t in tasks:
        if t["case"] not in indexes:
            indexes[t["case"]] = Index(pages[t["case"]])
        ix = indexes[t["case"]]
        for where, kind, s in task_strings(t):
            if kind == "note" and re.match(r"(?i)^(leads |adds? statements?|changes? |removes? statements?|after |before )", s):
                continue  # wiki stage directions: never shown to the model
            body = s.split(": ", 1)[1] if kind == "line" and ": " in s else s
            if body.strip() in SHOUT_WORDS:
                shouts += 1
                continue  # shout images ("Hold it!" etc.): pictures in the game, rendered as words here
            checked[kind] += 1
            if kind == "choice label":
                ok = ix.block_starting(re.sub(r"\s*\([^()]*\)\s*$", "", s))
            elif kind == "speaker":
                ok = ix.block_starting(s + ":")
            elif kind == "statement":
                ok = ix.exact(s) or any(b.endswith(": " + norm(s)) for b in ix.blocks)
            else:
                ok = ix.exact(s)
            if not ok:
                problems.append({"task": t["id"], "where": where, "kind": kind, "text": s,
                                 "found_as_part_of_longer_text": ix.contains(s)})
    # Court Record: names, descriptions and Check text against the list / evidence pages.
    from .games import GAMES
    lists = Index([g.evidence_list for g in GAMES] + [g.profile_list for g in GAMES])
    media = json.loads((wiki.ROOT / "data" / "media.json").read_text())
    evidence = Index(sorted({m["check_source"].split("#")[0] for m in media.values() if m.get("check_source")}))
    seen = set()
    for t in tasks:
        for e in t["court_record"]:
            name = e.get("display_name", e["name"])
            for kind, s, ix in [("record name", name, lists), ("record description", e["description"], lists)] + \
                    [("check text", c, evidence) for c in e.get("check", [])]:
                if not s or (kind, s) in seen:
                    continue
                seen.add((kind, s))
                checked[kind] += 1
                if kind == "check text":
                    bad = [ln for ln in s.split("\n") if ln.strip() and not ix.exact(ln)]
                    if bad:
                        problems.append({"task": t["id"], "where": name, "kind": kind, "text": " | ".join(bad)[:400]})
                elif not (ix.exact(s) or ix.contains(s) and kind == "record name"):
                    problems.append({"task": t["id"], "where": name, "kind": kind, "text": s,
                                     "found_as_part_of_longer_text": ix.contains(s)})
    out = wiki.ROOT / "data" / "verify_report.json"
    out.write_text(json.dumps({"checked": dict(checked), "shout_images": shouts, "problems": problems}, indent=1,
                              ensure_ascii=False))
    total = sum(checked.values())
    print(f"checked {total} strings ({dict(checked)}); {shouts} shout images skipped")
    print(f"{len(problems)} not matching a whole paragraph/line of the wiki's rendered pages "
          f"(details: {out.relative_to(wiki.ROOT)})")
    for p in problems[:40]:
        print(f"  [{p['task']}] {p['kind']} @ {p['where']}: {p['text'][:150]!r}"
              f"{'  (appears inside a longer line)' if p.get('found_as_part_of_longer_text') else ''}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
