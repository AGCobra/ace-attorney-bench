"""Making Court Record images legible.

Two things make an image unreadable: the reader shrinking a large image (fixed by cutting it into
full-resolution tiles) and the wiki only having a low-resolution copy (fixed, where possible, by
finding a sharper copy of the same image on the wiki).

    python -m aabench.legibility candidates   # find + download higher-resolution copies to review
    python -m aabench.legibility tiles        # cut large images into full-resolution tiles
    python -m aabench.legibility apply        # merge the reviewed descriptions and replacements

Reviewed results live in data/images/descriptions_v3/batch_*.json (written by the description
pass; see PROMPT.md there). `apply` swaps in any sharper copy a reviewer confirmed shows exactly
the same thing, and writes data/images/descriptions.json.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sys
import urllib.request
from pathlib import Path

from . import wiki

ROOT = wiki.ROOT
IMAGES = ROOT / "data" / "images"
CANDIDATES = IMAGES / "candidates"
TILES = IMAGES / "tiles"
TILE = 1000        # max tile side in pixels; readers see each tile at full resolution
OVERLAP = 80
SKIP = re.compile(r"(?i)portrait|mugshot|sprite sheet|\(AVP|card\b|TGAA|AAI|Investigations|Layton|PLvsPW|"
                  r"anime|manga|artwork|concept|logo|icon\b|banner")


def tile_paths(path: str) -> list[dict]:
    """Full-resolution tiles of an image whose long side exceeds TILE (else [])."""
    from PIL import Image
    src = ROOT / path
    with Image.open(src) as im:
        w, h = im.size
        if max(w, h) <= TILE * 1.2:
            return []
        cols, rows = math.ceil(w / TILE), math.ceil(h / TILE)
        out_dir = TILES / src.stem
        out_dir.mkdir(parents=True, exist_ok=True)
        tw, th = math.ceil(w / cols), math.ceil(h / rows)
        tiles = []
        for r in range(rows):
            for c in range(cols):
                box = (max(0, c * tw - OVERLAP), max(0, r * th - OVERLAP),
                       min(w, (c + 1) * tw + OVERLAP), min(h, (r + 1) * th + OVERLAP))
                p = out_dir / f"r{r + 1}c{c + 1}.png"
                if not p.exists():
                    im.crop(box).save(p)
                tiles.append({"path": str(p.relative_to(ROOT)), "row": r + 1, "col": c + 1,
                              "rows": rows, "cols": cols})
        return tiles


def _search_files(query: str) -> list[str]:
    d = wiki._api({"action": "query", "list": "search", "srsearch": query, "srnamespace": 6, "srlimit": 25})
    return [x["title"][5:] for x in d.get("query", {}).get("search", [])]


def candidates(targets: dict[str, dict]) -> dict[str, list[dict]]:
    """targets: {file: {"names": [item names], "width", "height"}} -> higher-res candidates."""
    CANDIDATES.mkdir(parents=True, exist_ok=True)
    out = {}
    for f, t in targets.items():
        stem = re.sub(r"(?i)\.(png|jpe?g|gif)$", "", f)
        found = []
        for q in dict.fromkeys(t["names"] + [stem]):
            found += [x for x in _search_files(q) if x != f and x not in found and not SKIP.search(x)]
        if not found:
            out[f] = []
            continue
        info = wiki._api({"action": "query", "prop": "imageinfo", "iiprop": "size|url|mime",
                          "titles": "|".join("File:" + x for x in found[:40])})
        cands = []
        for p in info.get("query", {}).get("pages", []):
            ii = (p.get("imageinfo") or [None])[0]
            if not ii or not str(ii.get("mime", "")).startswith("image/"):
                continue
            if ii["width"] * ii["height"] <= t["width"] * t["height"] * 1.3:
                continue  # not sharper than what we have
            name = p["title"][5:]
            ext = Path(ii["url"].split("?")[0]).suffix.lower() or ".png"
            local = CANDIDATES / f"{re.sub(r'[^A-Za-z0-9._-]+', '_', Path(name).stem)[:80]}-" \
                                 f"{hashlib.sha1(name.encode()).hexdigest()[:8]}{ext}"
            if not local.exists():
                req = urllib.request.Request(ii["url"], headers={"User-Agent": wiki.USER_AGENT})
                with urllib.request.urlopen(req, timeout=60) as r:
                    local.write_bytes(r.read())
            cands.append({"file": name, "path": str(local.relative_to(ROOT)), "url": ii["url"],
                          "width": ii["width"], "height": ii["height"]})
        out[f] = sorted(cands, key=lambda c: -c["width"] * c["height"])[:8]
    return out


def apply() -> None:
    import glob
    index = json.loads((IMAGES / "index.json").read_text())
    media_path = ROOT / "data" / "media.json"
    media = json.loads(media_path.read_text())
    v1 = {}
    for f in sorted(glob.glob(str(IMAGES / "descriptions" / "batch_*.json"))):
        if not f.endswith(".input.json"):
            v1.update(json.loads(Path(f).read_text()))
    v3, cands = {}, {}
    for f in sorted(glob.glob(str(IMAGES / "descriptions_v3" / "batch_*.input.json"))):
        out = Path(f.replace(".input.json", ".json"))
        if not out.exists():
            raise SystemExit(f"missing reviewed output {out.name}")
        res = json.loads(out.read_text())
        for e in json.loads(Path(f).read_text()):
            v3[e["file"]] = res[e["file"]]
            cands[e["file"]] = {c["file"]: c for c in e["candidates"]}
    final, replaced = {}, {}
    for f, d in v1.items():
        final[f] = {"kind": d["kind"], "description": d["description"]}
    for f, d in v3.items():
        use = d["use"]
        if use != f:  # a confirmed sharper copy of the same image
            c = cands[f][use]
            index[use] = {"path": c["path"], "url": c["url"], "width": c["width"], "height": c["height"],
                          "replaces": f}
            replaced[f] = use
        final[use] = {"kind": d["kind"], "description": d["description"], "legibility": d.get("legibility"),
                      "unreadable": d.get("unreadable", ""), "lyrics": bool(d.get("lyrics"))}
    # The Lyrics Sheet's images can't be described word for word; leave them undescribed.
    for f in ("Guitar's Serenade lyrics.png", "Lyrics.png"):
        final.pop(f, None)
    for m in media.values():
        for k in ("icons", "detail_images", "gallery_images"):
            m[k] = [replaced.get(f, f) for f in m.get(k, [])]
    (IMAGES / "index.json").write_text(json.dumps(index, indent=1))
    media_path.write_text(json.dumps(media, indent=1, ensure_ascii=False))
    (IMAGES / "descriptions.json").write_text(json.dumps(dict(sorted(final.items())), indent=1, ensure_ascii=False))
    (IMAGES / "replacements.json").write_text(json.dumps(replaced, indent=1))
    print(f"{len(final)} descriptions ({len(v3)} reviewed at full resolution); {len(replaced)} images replaced "
          f"by sharper copies; {sum(d.get('lyrics', False) for d in final.values())} flagged as lyrics")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    index = json.loads((IMAGES / "index.json").read_text())
    media = json.loads((ROOT / "data" / "media.json").read_text())
    if cmd == "candidates":
        desc = json.loads((IMAGES / "descriptions.json").read_text())
        flagged = re.compile(r"(?i)\[illegible\]|unreadable|too small|blurr|cannot be read|cut off|partially")
        targets = {}
        for m in media.values():
            for f in m["icons"] + m["detail_images"]:
                if f in desc and flagged.search(desc[f]["description"]) and f in index:
                    t = targets.setdefault(f, {"names": [], "width": index[f]["width"], "height": index[f]["height"]})
                    if m["name"] not in t["names"]:
                        t["names"].append(m["name"])
        res = candidates(targets)
        (IMAGES / "candidates.json").write_text(json.dumps(res, indent=1))
        print(f"{len(targets)} flagged images; {sum(bool(v) for v in res.values())} have higher-resolution candidates")
    elif cmd == "apply":
        apply()
    elif cmd == "tiles":
        n = 0
        for f, v in index.items():
            if "path" in v and tile_paths(v["path"]):
                n += 1
        print(f"tiled {n} images")
