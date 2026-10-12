"""Court Record media: each item's images and its in-game "Check" content.

    python -m aabench.media        # resolve Check content and download every image

For every evidence item this finds, from the wiki:
  - its icon (and profiles' portraits), from the evidence/profile list pages
  - detail images: files the list links as the item's details, plus the gallery in the
    "Contents" section of the item's own page
  - check text: the in-game text of the item's Check screen, i.e. the {{Quote||...}} blocks in the
    page's "Contents" section (or in the section the list links to). Wiki prose around them is not
    game text and is dropped.

Writes data/media.json and downloads images to data/images/.
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.request
from pathlib import Path

from . import records, wiki
from .games import GAMES
from .wikitext import clean_inline, find_close, split_params, template_name

ROOT = wiki.ROOT
IMAGES = ROOT / "data" / "images"
MEDIA = ROOT / "data" / "media.json"
SECTION = re.compile(r"^(={2,4})\s*(.*?)\s*\1\s*$", re.M)
# Gallery subsections for other releases' versions (e.g. "Japanese version"): not the English game.
OTHER_LANGUAGE = re.compile(r"(?i)japanese|\bjp\b|french|german|spanish|italian|korean|chinese|portuguese|russian")
VERSION_HEAD = re.compile(r"(?i)\b(original|updated?|version|before|after|initial|revised|first|second|third|final)\b")


def item_key(game: str, case: str, item: records.RecordItem) -> str:
    return f"{game}|{case}|{item.kind}|{item.name}"


def _section(text: str, name: str | None) -> str | None:
    """Body of the section called `name` (with its subsections); the whole page if name is None."""
    if name is None:
        return text
    heads = list(SECTION.finditer(text))
    for k, h in enumerate(heads):
        if clean_inline(h.group(2)).strip().lower() == name.strip().lower().replace("_", " "):
            level = len(h.group(1))
            end = next((x.start() for x in heads[k + 1:] if len(x.group(1)) <= level), len(text))
            return text[h.end():end]
    return None


def _quotes(body: str) -> list[str]:
    """Text of {{Quote||...}} blocks (no speaker = document text, not a character's line)."""
    out, i = [], 0
    while (i := body.find("{{", i)) != -1:
        j = find_close(body, i)
        tpl = body[i:j]
        if template_name(tpl) == "quote":
            params = split_params(tpl[2:-2])
            if len(params) >= 3 and not params[1].strip():
                # A "*" that begins a wikitext line is a list bullet (layout, not shown as text);
                # any other "*" is shown literally by the wiki and kept.
                txt = clean_inline(re.sub(r"(?<=\n)[ \t]*\*+[ \t]*", "", "|".join(params[2:])))
                txt = re.sub(r"\n{3,}", "\n\n", txt).strip()
                if txt:
                    out.append(txt)
        i = j
    return out


def _gallery(body: str) -> list[str]:
    files = []
    for g in re.findall(r"(?is)<gallery[^>]*>(.*?)</gallery>", body):
        for line in g.splitlines():
            line = line.strip()
            if not line:
                continue
            name = re.sub(r"(?i)^(file|image):", "", line.split("|", 1)[0]).strip()
            if name:
                files.append(name[0].upper() + name[1:])
    return files


def _check_content(body: str) -> tuple[list[dict], list[str]]:
    """Split a Contents section into check-text parts (with subsection labels) and images."""
    subs = list(SECTION.finditer(body))
    parts, gallery = [], []
    if subs:
        lead = body[:subs[0].start()]
        if (q := _quotes(lead)):
            parts.append({"label": "", "text": "\n\n".join(q)})
        gallery += _gallery(lead)
        for k, h in enumerate(subs):
            chunk = body[h.end():subs[k + 1].start() if k + 1 < len(subs) else len(body)]
            label = clean_inline(h.group(2))
            if OTHER_LANGUAGE.search(label):
                continue
            if (q := _quotes(chunk)):
                parts.append({"label": label, "text": "\n\n".join(q)})
            gallery += _gallery(chunk)
    else:
        if (q := _quotes(body)):
            parts.append({"label": "", "text": "\n\n".join(q)})
        gallery = _gallery(body)
    return parts, gallery


def _belongs(text: str, case: str, game_title: str) -> bool:
    if re.search(r"(?i)\{\{\s*disambig", text):
        return False
    return case in text or game_title in text


def resolve(refresh: bool = False) -> dict:
    """{item key: {...}} for every evidence item and profile in the six games."""
    entries, cands = {}, []
    for game in GAMES:
        seen = set()
        for case, rec in records.load(game).items():
            if id(rec) in seen:
                continue
            seen.add(id(rec))
            for it in rec.items:
                pages = []
                if it.kind == "evidence":
                    pages = [it.page] if it.page else []
                    pages += [f"{n} ({c})" for n in it.names for c in rec.cases] + list(it.names)
                    pages += [p.split("#")[0] for p in it.detail_pages]
                for c in rec.cases:
                    entries[item_key(game.id, c, it)] = (game, rec.cases, it, pages)
                cands += pages
    texts = wiki.pages(cands, "evidence_pages", refresh)
    out = {}
    for key, (game, cases, it, pages) in entries.items():
        check, detail_imgs, gallery, source = [], list(it.detail_images), [], None
        # Pages the list explicitly links as the details come first.
        for link in it.detail_pages:
            title, _, sec = link.partition("#")
            text = texts.get(title)
            body = text and _section(text, sec or None)
            if body:
                parts, gal = _check_content(_section(body, "Contents") or _section(body, "Summary") or body)
                if parts:
                    check, source = parts, link
                gallery += [g for g in gal if g not in gallery]
                break
        if it.kind == "evidence":
            for title in pages:
                text = texts.get(title)
                if not text or not (title == it.page or _belongs(text, cases[0], game.title)):
                    continue
                body = _section(text, "Contents") or _section(text, "Summary")
                if body is None:
                    continue
                parts, gal = _check_content(body)
                if parts and not check:
                    check, source = parts, f"{title}#Contents"
                gallery += [g for g in gal if g not in gallery]
                break
        out[key] = {"game": game.id, "case": key.split("|")[1], "kind": it.kind, "name": it.name,
                    "icons": it.images, "detail_images": detail_imgs, "gallery_images": gallery, "check": check,
                    "check_source": source}
    return out


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)


def download(files: list[str], refresh: bool = False) -> dict:
    """Download File: pages' originals into data/images/. Returns {file name: info}."""
    IMAGES.mkdir(parents=True, exist_ok=True)
    index_path = IMAGES / "index.json"
    index = json.loads(index_path.read_text()) if index_path.exists() else {}
    todo = [f for f in dict.fromkeys(files) if refresh or f not in index]
    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]
        data = wiki._api({"action": "query", "prop": "imageinfo", "iiprop": "url|size|mime",
                          "titles": "|".join("File:" + f for f in batch)})
        q = data.get("query", {})
        alias = {m["from"]: m["to"] for m in q.get("normalized", []) + q.get("redirects", [])}
        info = {p["title"]: p.get("imageinfo", [None])[0] for p in q.get("pages", [])}
        for f in batch:
            t = "File:" + f
            while t in alias:
                t = alias[t]
            ii = info.get(t)
            if not ii:
                index[f] = {"missing": True}
                continue
            ext = Path(ii["url"].split("?")[0]).suffix.lower() or ".png"
            # Unique on case-insensitive file systems ("Crime photo.png" vs "Crime Photo.png").
            digest = hashlib.sha1(f.encode()).hexdigest()[:8]
            local = IMAGES / f"{_safe(Path(f).stem)[:80]}-{digest}{ext}"
            if refresh or not local.exists():
                req = urllib.request.Request(ii["url"], headers={"User-Agent": wiki.USER_AGENT})
                with urllib.request.urlopen(req, timeout=60) as r:
                    local.write_bytes(r.read())
            index[f] = {"path": str(local.relative_to(ROOT)), "url": ii["url"], "mime": ii.get("mime"),
                        "width": ii.get("width"), "height": ii.get("height"), "bytes": local.stat().st_size}
        index_path.write_text(json.dumps(index, indent=1))
    return index


def main(refresh: bool = False) -> None:
    media = resolve(refresh)
    files = []
    for m in media.values():
        files += m["icons"] + m["detail_images"] + m["gallery_images"]
    index = download(files, refresh)
    for m in media.values():
        for k in ("icons", "detail_images", "gallery_images"):
            m[k] = [f for f in m[k] if not index.get(f, {}).get("missing")]
    MEDIA.write_text(json.dumps(media, indent=1, ensure_ascii=False))
    ev = [m for m in media.values() if m["kind"] == "evidence"]
    print(f"{len(media)} items ({len(ev)} evidence): {sum(bool(m['check']) for m in ev)} with check text, "
          f"{sum(bool(m['detail_images'] or m['gallery_images']) for m in ev)} with detail images")
    missing = [f for f, v in index.items() if v.get("missing")]
    print(f"{len(index) - len(missing)} images downloaded, {len(missing)} missing on the wiki")


if __name__ == "__main__":
    import sys
    main("--refresh" in sys.argv)
