"""Parses the wiki's "List of evidence in ..." / "List of profiles in ..." pages into per-case
Court Record entries."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import wiki
from .games import Game
from .wikitext import clean_inline, find_close, named_params, template_name

HEADING = re.compile(r"^(={2,3})(?!=)\s*(.*?)\s*(?<!=)\1\s*$", re.M)
LINK = re.compile(r"\[\[([^\]|#]+)")



@dataclass
class RecordItem:
    kind: str                       # "evidence" | "profile"
    name: str
    names: list[str]                # name, name2, ... (items can be renamed when updated)
    descriptions: list[str]         # description, description2, ... in update order
    type: str = ""                  # evidence category
    obtained: str = ""
    age: str = ""
    gender: str = ""
    order: int = 0                  # position in the case's Court Record
    images: list[str] = field(default_factory=list)          # icon / mugshot file names
    detail_images: list[str] = field(default_factory=list)   # files linked as the item's details
    detail_pages: list[str] = field(default_factory=list)    # "Page#Section" linked as details
    page: str = ""                  # the item's own wiki page, when the list links it
    attorney: str = ""              # list subsection the item is in, when split by attorney
    description_attorneys: list[str] = field(default_factory=list)  # "when playing as X" per description

    def to_json(self) -> dict:
        d = {"kind": self.kind, "name": self.name, "names": self.names,
             "descriptions": self.descriptions}
        for k in ("type", "obtained", "age", "gender", "images", "detail_images", "detail_pages", "page"):
            if getattr(self, k):
                d[k] = getattr(self, k)
        return d


@dataclass
class CaseRecord:
    cases: list[str]
    items: list[RecordItem] = field(default_factory=list)


def norm_title(title: str) -> str:
    return re.sub(r"\s+", " ", title.replace("\xa0", " ")).strip()


def _clean_field(value: str) -> str:
    return clean_inline(value).strip()


def _numbered(params: dict, key: str, raw: bool = False) -> list[str]:
    out, n = [], 1
    while True:
        k = key if n == 1 else f"{key}{n}"
        if k not in params:
            if n > 1:
                break
        elif params[k].strip():
            out.append(params[k] if raw else _clean_field(params[k]))
        n += 1
        if n > 12:
            break
    return out


def _file_name(value: str) -> str:
    name = re.split(r"\{\{!\}\}|\|", value)[0].strip()
    return name[0].upper() + name[1:] if name else ""


def _description(raw: str) -> tuple[str, list[str], list[str]]:
    """Clean description, plus the detail images / pages it links to with "Click [[...|here]]"."""
    files, pages = [], []
    for target in re.findall(r"\[\[([^\]|]+)\|\s*here\s*\]\]", raw, re.I):
        m = re.match(r"(?i):?(?:media|file|image):(.+)", target.strip())
        if m:
            files.append(_file_name(m.group(1)))
        else:
            pages.append(target.strip())
    # Drop the wiki's "Click here for details." sentence (also for external video links).
    raw = re.sub(r"(?i)\s*(?:click|touch|tap|press|see)\b[^\n]*?\bhere\s*\]\]?[^.\n]*\.?", "", raw)
    return _clean_field(raw), files, pages


def _sections(text: str) -> list[tuple[list[str], str]]:
    """[(case titles, section body)] for each level-2 heading, minus demo subsections."""
    heads = list(HEADING.finditer(text))
    out = []
    for idx, h in enumerate(heads):
        if h.group(1) != "==":
            continue
        end = next((x.start() for x in heads[idx + 1:] if x.group(1) == "=="), len(text))
        cases = [norm_title(c) for c in LINK.findall(h.group(2)) if "(demo)" not in c]
        if not cases:
            continue
        body = text[h.end():end]
        # Some cases split the Court Record into subsections by attorney; "(demo)" subsections
        # duplicate the case with different evidence and are skipped.
        subs = list(HEADING.finditer(body))
        chunks = [("", body[:subs[0].start()] if subs else body)]
        for sidx, sub in enumerate(subs):
            nxt = subs[sidx + 1].start() if sidx + 1 < len(subs) else len(body)
            if "(demo)" in sub.group(2) or "demo version" in sub.group(2):
                continue
            chunks.append((clean_inline(sub.group(2)), body[sub.end():nxt]))
        out.append((cases, chunks))
    return out


def _items(body: str, kind: str) -> list[RecordItem]:
    tname = "evidence" if kind == "evidence" else "profile"
    items, i = [], 0
    while (i := body.find("{{", i)) != -1:
        j = find_close(body, i)
        tpl = body[i:j]
        if template_name(tpl).startswith(tname):  # Evidence, EvidenceDD, ProfileAAI, ...
            p = named_params(tpl)
            names = _numbered(p, "name")
            if names:
                descs, files, pages, who = [], [], [], []
                for raw in _numbered(p, "description", raw=True):
                    m = re.search(r"(?i)\{\{\s*tt\s*\|\s*\*\s*\|\s*when playing as ([^}|]+)\}\}", raw)
                    d, f, pg = _description(raw)
                    if d:
                        descs.append(d)
                        who.append(m.group(1).strip() if m else "")
                    files += [x for x in f if x not in files]
                    pages += [x for x in pg if x not in pages]
                own = LINK.search(p.get("name", ""))
                items.append(RecordItem(
                    kind=kind, name=names[0], names=names,
                    descriptions=descs,
                    images=[f for f in (_file_name(v) for v in _numbered(p, "image", raw=True)) if f],
                    detail_images=files, detail_pages=pages, description_attorneys=who,
                    page=own.group(1).strip() if own else "",
                    type=_clean_field(p.get("type", "")),
                    obtained=_clean_field(p.get("obtained", "")),
                    age=_clean_field(p.get("age", "")),
                    gender=_clean_field(p.get("gender", "")),
                    order=len(items)))
            i = j
        else:
            i += 2
    return items


def load(game: Game) -> dict[str, CaseRecord]:
    """case title -> CaseRecord (cases that share a Court Record share the object)."""
    records: dict[str, CaseRecord] = {}
    for kind, title in (("evidence", game.evidence_list), ("profile", game.profile_list)):
        text = wiki.page(title, "lists") or ""
        for cases, chunks in _sections(text):
            key = cases[0]
            rec = records.get(key) or CaseRecord(cases)
            for label, body in chunks:
                for it in _items(body, kind):
                    it.attorney = label
                    it.order = len(rec.items)
                    rec.items.append(it)
            for c in cases:
                records[c] = rec
    return records


ATTORNEY_NAMES = {"phoenix": {"phoenix", "wright"}, "apollo": {"apollo", "justice"},
                  "athena": {"athena", "cykes"}, "edgeworth": {"edgeworth", "miles"}, "mia": {"mia"}}


def is_attorney_label(label: str) -> bool:
    words = set(re.findall(r"[a-z]+", label.lower()))
    return any(words & names for names in ATTORNEY_NAMES.values())


def same_attorney(label: str, speaker: str) -> bool:
    """Does a wiki label ("Phoenix Wright", "Wright", "Apollo Justice") name the attorney whose
    speaker label in the transcript is `speaker` ("Phoenix", "Apollo")?"""
    words = set(re.findall(r"[a-z]+", label.lower()))
    return bool(words & ATTORNEY_NAMES.get(speaker.lower(), {speaker.lower()}))
