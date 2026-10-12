"""Tokenizes a wiki transcript page into a flat, ordered stream of elements.

Transcript pages are mostly dialogue entries of the form

    Speaker:<br>
    Line of dialogue

interleaved with centered section headers ("Witness Testimony", "Cross Examination", ...),
horizontal-rule separators, and collapsible {{NavBox}} blocks holding branches such as "Press",
"Present <evidence>", or answer choices.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .wikitext import clean_inline, find_close, named_params, split_params, template_name

SPEAKER = re.compile(r"^\s*(?:'''|<b>)?([^:\n<>]{1,60}?)(?:'''|</b>)?\s*:\s*<br\s*/?>\s*(.*)$", re.I)
SEPARATOR = re.compile(r"^\s*-{4,}\s*$")
CENTER = re.compile(r"(?i)^\s*<center>")


@dataclass
class Element:
    kind: str                 # "line" | "box" | "header" | "sep" | "note"
    pos: int                  # character offset in the page (for ordering events)
    speaker: str = ""
    raw: str = ""             # raw wikitext of the line text / box content
    name: str = ""            # box name, or header label
    title: str = ""           # header subtitle, e.g. "-- Witness's Account --"
    children: list["Element"] = field(default_factory=list)  # parsed box content

    @property
    def text(self) -> str:
        return clean_inline(self.raw)


def _row_content(tpl: str) -> str:
    """Body of a '{{NavBox row|...|...|<content>}}' template."""
    params = split_params(tpl[2:-2])
    # Positional params: [name, blank, blank, content...]; content may itself contain '|'
    # only inside nested templates/links, which split_params already respects.
    body = [p for p in params[1:] if p.strip() != ""]
    return "|".join(body) if body else ""


def _header(lines: list[str]) -> tuple[str, str]:
    text = clean_inline("\n".join(lines))
    parts = [p.strip() for p in text.split("\n") if p.strip()]
    if not parts:
        return "", ""
    return parts[0], " ".join(parts[1:])


def _is_speaker(label: str) -> bool:
    """Rule out italic stage directions like ''Leads to'':<br> that look like speaker labels."""
    raw = label.strip()
    if raw.startswith("''") and not raw.startswith("'''"):
        return False
    name = clean_inline(raw).lower()
    if len(name.split()) > 4:  # a line of dialogue that happens to end in a colon
        return False
    return bool(name) and not name.startswith(("leads ", "adds ", "changes ", "removes ")) and '"' not in name


def header_kind(label: str) -> str | None:
    norm = re.sub(r"[^a-z ]", " ", label.lower())
    norm = re.sub(r"\s+", " ", norm).strip()
    if norm in ("cross examination", "rebuttal"):
        return "cross"
    if norm in ("witness testimony", "testimony", "argument"):
        return "testimony"
    return None


def tokenize(text: str, base: int = 0) -> list[Element]:
    out: list[Element] = []
    pending_box: tuple[str, int] | None = None
    i, n = 0, len(text)
    buf_start = 0

    def flush_text(end: int):
        if end > buf_start:
            out.extend(_tokenize_lines(text[buf_start:end], base + buf_start))

    while i < n:
        if text.startswith("{{", i):
            j = find_close(text, i)
            tpl = text[i:j]
            name = template_name(tpl)
            if name in ("navbox", "navbox row", "boxes end"):
                flush_text(i)
                if name == "navbox":
                    pending_box = (named_params(tpl).get("name", "").strip(), base + i)
                elif name == "navbox row":
                    content = _row_content(tpl)
                    offset = text.find(content, i) if content else i
                    box_name, box_pos = pending_box or ("", base + i)
                    el = Element("box", box_pos, name=clean_inline(box_name), raw=content)
                    el.children = tokenize(content, base + max(offset, i))
                    out.append(el)
                    pending_box = None
                buf_start = j
            i = j
        else:
            i += 1
    flush_text(n)
    return out


def _tokenize_lines(chunk: str, base: int) -> list[Element]:
    out: list[Element] = []
    lines = chunk.split("\n")
    offsets, acc = [], 0
    for line in lines:
        offsets.append(base + acc)
        acc += len(line) + 1
    cur: Element | None = None
    k = 0
    while k < len(lines):
        line, pos = lines[k], offsets[k]
        if SEPARATOR.match(line):
            cur = None
            out.append(Element("sep", pos))
        elif CENTER.match(line):
            cur = None
            block = [line]
            while "</center>" not in block[-1].lower() and k + 1 < len(lines) and len(block) < 4:
                k += 1
                block.append(lines[k])
            label, title = _header(block)
            kind = header_kind(label)
            if kind:
                # The subtitle is sometimes on its own centered line right below.
                nk = k + 1
                while nk < len(lines) and not lines[nk].strip() and nk - k < 3:
                    nk += 1
                if not title and nk < len(lines) and CENTER.match(lines[nk]):
                    nxt, _ = _header([lines[nk]])
                    if nxt.startswith("-"):
                        title = nxt
                        k = nk
                out.append(Element("header", pos, name=kind, title=title.strip("- ").strip()))
            else:
                out.append(Element("note", pos, raw="\n".join(block)))
        elif (m := SPEAKER.match(line)) and _is_speaker(m.group(1)):
            cur = Element("line", pos, speaker=clean_inline(m.group(1)), raw=m.group(2))
            out.append(cur)
        elif not line.strip():
            cur = None
        elif cur is not None:
            cur.raw = (cur.raw + "\n" + line) if cur.raw else line
        else:
            out.append(Element("note", pos, raw=line))
        k += 1
    return out
