"""Court Record images for the main benchmark: the original pictures with any text that names a
person, place or thing (or shows a clock time the case moved) repainted to match the rewritten text.

    python -m aabench.imagedit            # render every edited image listed in data/decontam/images.json
    python -m aabench.imagedit FILE...    # render just these (original file names, e.g. Parking_ticket-e976ead5.png)
    python -m aabench.imagedit --sheet    # also write before/after sheets to data/images/main/_sheets/
    python -m aabench.imagedit --verbose  # print where each "find" located the old text

data/decontam/images.json maps an original image file (in data/images/) to a list of edits, applied
in order. The result is written to data/images/main/<stem>-main.webp (a different stem, so tiles
and model-size copies never collide with the original's; the originals are WebP data too, whatever
their extension). Edits:

- {"op": "text", "at": [x, y], "text": "...", ...}: cover the old text and paint the new.
    "find": {"box": [x0, y0, x1, y1] | "poly": [...] | "at"+"size"(+"angle"), "color": "#rrggbb", "tol": 90,
             "pad": 3 or [x, y] (cover margin around the measured text)}
    measures the old
    text (its pixels near that colour) and sets "at", "angle", "cover" and a default "size" from it;
    the default size gives the old words ("was") the measured width; "size_k" scales it, "fit_k" sets
    the room for the new words (1.15 x the old width), "dx"/"dy" nudge them
    "cover": [w, h] (a rectangle centred on "at", or "cover_at", turned with the text) or "cover_poly": [[x, y], ...]
    "fill": "inpaint" (default), "auto" (median colour around the cover), "#rrggbb", or "none"
    "strokes": {"color", "tol", "grow"} or true (the "find" colour): inpaint only the old letters'
        pixels inside the cover, not the whole cover (for text on paper texture or photos)
    "font": a name from GOOGLE_FONTS or a system font file name (without .ttf), optionally ":Style"
    for variable fonts
    "size", "color", "angle" (degrees, counter-clockwise), "stroke": [width, colour],
    "align": "center" | "left" | "right", "anchor": "mm" (default), "lm", "rm" ...
    "fit": max width in pixels (squeezed down to "min_squeeze" (0.8), then shrunk), "squeeze": horizontal scale,
    "line_spacing", "tracking" (extra pixels between letters), "blur" (Gaussian radius, to match
    soft original lettering), "opacity",
    "shear": horizontal shear (x shift per pixel of height, for italic or perspective)
- {"op": "blur", "box": [x0, y0, x1, y1], "radius": r}: make small text unreadable
- {"op": "fill", "poly": [[x, y], ...], "fill": ...}: cover without new text
  (any cover also takes "keep": [{"color", "tol"}]: pixels near these colours are never painted)
- {"op": "copy", "from": [x0, y0, x1, y1], "to": [x, y]}: copy a patch of the original image
- {"op": "move", "poly": [[x, y], ...], "dx": dx, "dy": dy}: paste that polygon of the original
  image shifted by (dx, dy), e.g. to rearrange or duplicate cards in a photo
- {"op": "hand", "pivot": [x, y], "angle": a, "length": L, "width": w, "tail": t, "taper": k,
   "color": fill, "outline": c, "outline_width": n}: draw a clock hand (angle in degrees clockwise
   from straight up in the image), after covering the old hands with a "fill"
- {"op": "line", "from": [x, y], "to": [x, y], "width": w, "color": c}: redraw a ruled line

Every edit also records "was": the text it replaces, for reviewers and for the leak check.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMAGES = ROOT / "data" / "images"
OUT = IMAGES / "main"
SPEC = ROOT / "data" / "decontam" / "images.json"
MANIFEST = OUT / "manifest.json"   # which edits each rendered copy was made from
FONTS = ROOT / "data" / "decontam" / "fonts"   # downloaded fonts (not in git)

# Fonts the edits name: Google Fonts files (fetched on first use, pinned to one commit of
# github.com/google/fonts) and system fonts (packages fonts-liberation, fonts-dejavu-core,
# fonts-ipafont-gothic). All are open licensed.
GOOGLE_FONTS_BASE = "https://raw.githubusercontent.com/google/fonts/e7db6ca603fd4862010383ff17ffd6cc4ffac1c0/"
GOOGLE_FONTS = {
    "Anton-Regular": "ofl/anton/Anton-Regular.ttf",
    "Bangers-Regular": "ofl/bangers/Bangers-Regular.ttf",
    "Caveat": "ofl/caveat/Caveat%5Bwght%5D.ttf",
    "CaveatBrush-Regular": "ofl/caveatbrush/CaveatBrush-Regular.ttf",
    "DancingScript": "ofl/dancingscript/DancingScript%5Bwght%5D.ttf",
    "HomemadeApple-Regular": "apache/homemadeapple/HomemadeApple-Regular.ttf",
    "Kalam-Bold": "ofl/kalam/Kalam-Bold.ttf",
    "Kalam-Regular": "ofl/kalam/Kalam-Regular.ttf",
    "LuckiestGuy-Regular": "apache/luckiestguy/LuckiestGuy-Regular.ttf",
    "MPLUSRounded1c-ExtraBold": "ofl/mplusrounded1c/MPLUSRounded1c-ExtraBold.ttf",
    "MrDafoe-Regular": "ofl/mrdafoe/MrDafoe-Regular.ttf",
    "NotoSans": "ofl/notosans/NotoSans%5Bwdth,wght%5D.ttf",
    "Nunito": "ofl/nunito/Nunito%5Bwght%5D.ttf",
    "Oswald": "ofl/oswald/Oswald%5Bwght%5D.ttf",
    "PermanentMarker-Regular": "apache/permanentmarker/PermanentMarker-Regular.ttf",
    "RussoOne-Regular": "ofl/russoone/RussoOne-Regular.ttf",
    "Satisfy-Regular": "apache/satisfy/Satisfy-Regular.ttf",
    "ShadowsIntoLight": "ofl/shadowsintolight/ShadowsIntoLight.ttf",
}
SYSTEM_FONTS = {"IPAGothic": "ipag.ttf"}  # others go by their own file name, e.g. LiberationSans-Regular.ttf
SYSTEM_FONT_DIRS = [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), Path.home() / ".fonts"]


def load_spec() -> dict:
    return json.loads(SPEC.read_text()) if SPEC.exists() else {}


def out_path(file: str) -> Path:
    return OUT / f"{Path(file).stem}-main.webp"


def edited_path(path: str, spec: dict | None = None) -> str | None:
    """data/images/<file> -> its edited copy's repo path, if the spec lists that image."""
    spec = load_spec() if spec is None else spec
    name = Path(path).name
    return str(out_path(name).relative_to(ROOT)) if name in spec and not name.startswith("_") else None


def font_file(name: str) -> Path:
    """A font's file: downloaded before, installed on the system, or downloaded now."""
    p = FONTS / f"{name}.ttf"
    if p.exists():
        return p
    sys_name = SYSTEM_FONTS.get(name, f"{name}.ttf")
    for d in SYSTEM_FONT_DIRS:
        hits = sorted(d.rglob(sys_name)) if d.exists() else []
        if hits:
            return hits[0]
    if name not in GOOGLE_FONTS:
        raise SystemExit(f"Font {name} not found: install it (see SYSTEM_FONTS in aabench/imagedit.py).")
    import urllib.request
    FONTS.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(GOOGLE_FONTS_BASE + GOOGLE_FONTS[name], timeout=60) as r:
        data = r.read()
    p.write_bytes(data)
    return p


_font_cache: dict = {}


def _font(name: str, size: int):
    from PIL import ImageFont
    key = (name, size)
    if key not in _font_cache:
        file, _, style = name.partition(":")
        f = ImageFont.truetype(str(font_file(file)), size)
        if style:
            f.set_variation_by_name(style)
        _font_cache[key] = f
    return _font_cache[key]


def _rgba(c, alpha: float = 1.0):
    from PIL import ImageColor
    r, g, b, *a = ImageColor.getrgb(c)
    return (r, g, b, int(round((a[0] if a else 255) * alpha)))


def _rect_poly(at, size, angle):
    import math
    (cx, cy), (w, h) = at, size
    t = math.radians(-angle)  # image y points down
    pts = []
    for dx, dy in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        pts.append((cx + dx * math.cos(t) - dy * math.sin(t), cy + dx * math.sin(t) + dy * math.cos(t)))
    return pts


def _find(im, f):
    """Locate the old text: pixels near `color` inside `box` (or `poly`) -> (centre, (w, h), angle)."""
    import math
    import cv2
    import numpy as np
    from PIL import Image, ImageDraw
    arr = np.array(im).astype(int)
    region = Image.new("L", im.size, 0)
    if "poly" in f or "at" in f:
        poly = f["poly"] if "poly" in f else _rect_poly(f["at"], f["size"], f.get("angle", 0))
        ImageDraw.Draw(region).polygon([tuple(p) for p in poly], fill=255)
    else:
        ImageDraw.Draw(region).rectangle(f["box"], fill=255)
    target = np.array(_rgba(f["color"])[:3])
    near = (np.abs(arr[:, :, :3] - target).sum(axis=2) <= f.get("tol", 90)) & (arr[:, :, 3] > 40)
    ys, xs = np.nonzero(near & (np.array(region) > 0))
    if len(xs) < 5:
        raise ValueError(f"find: no pixels near {f['color']} in {f.get('box') or f.get('poly')}")
    pts = np.stack([xs, ys], axis=1).astype(np.float32)
    (cx, cy), _, _ = cv2.minAreaRect(pts)
    corners = cv2.boxPoints(cv2.minAreaRect(pts))
    edges = [(corners[i], corners[(i + 1) % 4]) for i in range(4)]
    a, b = max(edges, key=lambda e: np.hypot(*(e[1] - e[0])))
    ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
    ang = (ang + 90) % 180 - 90
    if f.get("angle") is not None:  # trust a given angle; measure the extent along it
        ang = -f["angle"]
    t = math.radians(ang)
    u = (xs - cx) * math.cos(t) + (ys - cy) * math.sin(t)
    v = -(xs - cx) * math.sin(t) + (ys - cy) * math.cos(t)
    du, dv = (u.max() + u.min()) / 2, (v.max() + v.min()) / 2
    cx, cy = cx + du * math.cos(t) - dv * math.sin(t), cy + du * math.sin(t) + dv * math.cos(t)
    return (cx, cy), (u.max() - u.min() + 1, v.max() - v.min() + 1), -ang


def _cover(im, poly, fill, strokes=None, keep=None):
    """Paint over `poly` in place: inpaint from the surroundings, the median colour around it, or a
    colour. With `strokes` ({"color", "tol", "grow"}), only the old lettering's own pixels inside
    `poly` are inpainted, which keeps paper texture and photos intact around them."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
    if fill == "none":
        return im
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).polygon([tuple(p) for p in poly], fill=255)
    if strokes:
        arr = np.array(im).astype(int)
        target = np.array(_rgba(strokes["color"])[:3])
        near = (np.abs(arr[:, :, :3] - target).sum(axis=2) <= strokes.get("tol", 150)).astype(np.uint8) * 255
        m = Image.fromarray(near & np.array(mask))
        grow = strokes.get("grow", 2)
        mask = m.filter(ImageFilter.MaxFilter(2 * grow + 1)) if grow else m
        fill = "inpaint"
    if keep:  # never paint over pixels near these colours (a border, the background)
        arr = np.array(im).astype(int)
        protect = np.zeros(arr.shape[:2], bool)
        for k in keep:
            protect |= np.abs(arr[:, :, :3] - np.array(_rgba(k["color"])[:3])).sum(axis=2) <= k.get("tol", 30)
        mask = Image.fromarray(np.array(mask) & ~(protect.astype(np.uint8) * 255))
    if fill == "auto" or (isinstance(fill, str) and fill.startswith("#")):
        if fill == "auto":
            ring = np.array(mask.filter(ImageFilter.MaxFilter(9))) & ~np.array(mask)
            px = np.array(im)[ring > 0]
            px = px[px[:, 3] > 0] if len(px) else px
            colour = tuple(int(v) for v in np.median(px, axis=0)) if len(px) else (255, 255, 255, 255)
        else:
            colour = _rgba(fill)
        layer = Image.new("RGBA", im.size, colour)
        im.paste(layer, (0, 0), mask)
        return im
    import cv2
    arr = np.array(im)
    rgb = cv2.cvtColor(arr[:, :, :3], cv2.COLOR_RGB2BGR)
    m = np.array(mask.filter(ImageFilter.MaxFilter(3)))
    out = cv2.inpaint(rgb, m, 5, cv2.INPAINT_TELEA)
    arr[:, :, :3] = cv2.cvtColor(out, cv2.COLOR_BGR2RGB)
    return Image.fromarray(arr)


def _text_width(font: str, size: int, text: str, stroke=None) -> float:
    from PIL import Image, ImageDraw
    box = ImageDraw.Draw(Image.new("RGBA", (1, 1))).multiline_textbbox(
        (0, 0), text, font=_font(font, size), stroke_width=(stroke or [0])[0])
    return box[2] - box[0]


def _text_layer(e):
    """The new text, drawn on its own transparent layer (unrotated)."""
    from PIL import Image, ImageDraw
    size = e.get("size", 16)
    text = e["text"]
    stroke_w, stroke_c = (e.get("stroke") or [0, "#000000"])
    while True:
        font = _font(e.get("font", "NotoSans"), size)
        probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        box = probe.multiline_textbbox((0, 0), text, font=font, align=e.get("align", "center"),
                                       spacing=e.get("line_spacing", 4), stroke_width=stroke_w)
        width = (box[2] - box[0] + e.get("tracking", 0) * (len(text) - 1)) * e.get("squeeze", 1.0)
        if not e.get("fit") or width <= e["fit"] or size <= 6:
            break
        if e.get("squeeze", 1.0) * e["fit"] / width >= e.get("min_squeeze", 0.8):
            e = {**e, "squeeze": e.get("squeeze", 1.0) * e["fit"] / width}
            break
        size -= 1
    pad = 4 + stroke_w
    track = e.get("tracking", 0)  # extra pixels between letters (single-line text)
    extra = round(track * (len(text) - 1)) if track else 0
    w, h = int(box[2] - box[0] + 2 * pad + extra), int(box[3] - box[1] + 2 * pad)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    style = dict(font=font, fill=_rgba(e.get("color", "#000000"), e.get("opacity", 1.0)),
                 stroke_width=stroke_w, stroke_fill=_rgba(stroke_c, e.get("opacity", 1.0)))
    if track:
        x = pad - box[0]
        for ch in text:
            draw.text((x, pad - box[1]), ch, **style)
            x += font.getlength(ch) + track
    else:
        draw.multiline_text((pad - box[0], pad - box[1]), text, align=e.get("align", "center"),
                            spacing=e.get("line_spacing", 4), **style)
    if e.get("squeeze", 1.0) != 1.0:
        layer = layer.resize((max(1, round(w * e["squeeze"])), h), Image.LANCZOS)
    if e.get("shear"):
        k = e["shear"]
        extra = int(abs(k) * layer.height) + 1
        wide = Image.new("RGBA", (layer.width + extra, layer.height), (0, 0, 0, 0))
        wide.paste(layer, (extra if k > 0 else 0, 0))
        layer = wide.transform(wide.size, Image.AFFINE, (1, k, -k * layer.height if k > 0 else 0, 0, 1, 0),
                               Image.BICUBIC)
    return layer


def _paint_text(im, e):
    from PIL import Image, ImageFilter
    layer = _text_layer(e)
    if e.get("blur"):
        big = Image.new("RGBA", (layer.width + 8, layer.height + 8), (0, 0, 0, 0))
        big.paste(layer, (4, 4))
        layer = big.filter(ImageFilter.GaussianBlur(e["blur"]))
    if e.get("angle"):
        layer = layer.rotate(e["angle"], resample=Image.BICUBIC, expand=True)
    x, y = e["at"]
    anchor = e.get("anchor", "mm")
    ox = {"l": 0, "m": layer.width / 2, "r": layer.width}[anchor[0]]
    oy = {"t": 0, "m": layer.height / 2, "b": layer.height}[anchor[1]]
    im.alpha_composite(layer, (round(x - ox), round(y - oy)))
    return im


def apply_edits(src: Path, edits: list[dict], verbose: bool = False):
    from PIL import Image, ImageDraw, ImageFilter
    with Image.open(src) as im0:
        orig = im0.convert("RGBA")
    im = orig.copy()
    for e in edits:
        op = e.get("op", "text")
        if op == "blur":
            box = tuple(e["box"])
            region = im.crop(box).filter(ImageFilter.GaussianBlur(e.get("radius", 3)))
            im.paste(region, box[:2])
        elif op == "copy":
            box = tuple(e["from"])
            im.paste(orig.crop(box), tuple(e["to"]))
        elif op == "move":  # paste a polygon of the original image somewhere else
            mask = Image.new("L", im.size, 0)
            ImageDraw.Draw(mask).polygon([tuple(q) for q in e["poly"]], fill=255)
            dx, dy = e.get("dx", 0), e.get("dy", 0)
            im.paste(orig, (dx, dy), mask)
        elif op == "hand":  # a clock hand: a bar from the pivot (with a short tail), pointing at "angle"
            import math
            t = math.radians(e["angle"])  # degrees clockwise from straight up, in the image
            ux, uy = math.sin(t), -math.cos(t)
            (px, py), L, w, tail = e["pivot"], e["length"], e.get("width", 6) / 2, e.get("tail", 0)
            a, b = (px - ux * tail, py - uy * tail), (px + ux * L, py + uy * L)
            poly = [(a[0] - uy * w, a[1] + ux * w), (b[0] - uy * w * e.get("taper", 1.0), b[1] + ux * w * e.get("taper", 1.0)),
                    (b[0] + uy * w * e.get("taper", 1.0), b[1] - ux * w * e.get("taper", 1.0)), (a[0] + uy * w, a[1] - ux * w)]
            layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
            ImageDraw.Draw(layer).polygon(poly, fill=_rgba(e.get("color", "#1a1a1a")),
                                          outline=_rgba(e["outline"]) if e.get("outline") else None,
                                          width=e.get("outline_width", 1))
            im.alpha_composite(layer)
        elif op == "line":
            ImageDraw.Draw(im).line([tuple(e["from"]), tuple(e["to"])], fill=_rgba(e.get("color", "#000000")),
                                    width=e.get("width", 1))
        elif op == "fill":
            im = _cover(im, e["poly"], e.get("fill", "inpaint"), e.get("strokes"), e.get("keep"))
        elif op == "text":
            if "find" in e:  # measure the old text, then place the new text where it was
                (cx, cy), (w, h), ang = _find(orig, e["find"])
                pad = e["find"].get("pad", 3)
                px, py = pad if isinstance(pad, list) else (pad, pad)
                e = {"at": [cx + e.get("dx", 0), cy + e.get("dy", 0)], "angle": ang, "cover_at": [cx, cy],
                     "cover": [w + 2 * px, h + 2 * py], **{k: v for k, v in e.items() if k not in ("dx", "dy")}}
                if "size" not in e and e.get("was"):  # the size at which the old words had the measured width
                    w100 = _text_width(e.get("font", "NotoSans"), 100, e["was"], e.get("stroke"))
                    e["size"] = max(6, round(100 * w / w100 * e.get("size_k", 1.0)))
                e.setdefault("size", max(6, round(h * e.get("size_k", 1.25))))
                e.setdefault("fit", w * e.get("fit_k", 1.15))
                if verbose:
                    print(f"  find {e.get('was')!r}: at=({cx:.0f},{cy:.0f}) w={w:.0f} h={h:.0f} "
                          f"angle={ang:.1f} size={e['size']}")
            if "cover_poly" in e:
                poly = e["cover_poly"]
            elif "cover" in e:
                poly = _rect_poly(e.get("cover_at", e["at"]), e["cover"], e.get("angle", 0))
            else:
                poly = None
            if poly:
                strokes = e.get("strokes")
                if strokes is True:  # the colour the old text was found by
                    strokes = {"color": e["find"]["color"], "tol": e["find"].get("tol", 90)}
                im = _cover(im, poly, e.get("fill", "inpaint"), strokes, e.get("keep"))
            im = _paint_text(im, e)
        else:
            raise ValueError(f"unknown edit op {op!r}")
    return im


def edits_hash(edits: list[dict]) -> str:
    import hashlib
    return hashlib.sha1(json.dumps(edits, sort_keys=True).encode()).hexdigest()[:12]


def stale(spec: dict | None = None) -> list[str]:
    """Spec entries whose edited copy is missing or was rendered from different edits."""
    spec = load_spec() if spec is None else spec
    made = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    return [f for f, edits in spec.items() if not f.startswith("_")
            and (not out_path(f).exists() or made.get(f) != edits_hash(edits))]


def render(files: list[str] | None = None, sheet: bool = False, verbose: bool = False) -> list[Path]:
    from PIL import Image
    spec = load_spec()
    OUT.mkdir(parents=True, exist_ok=True)
    made = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    done = []
    for file, edits in spec.items():
        if file.startswith("_") or (files and file not in files):
            continue
        if verbose:
            print(file)
        im = apply_edits(IMAGES / file, edits, verbose)
        with Image.open(IMAGES / file) as src:
            mode = src.mode if src.mode in ("RGB", "RGBA") else "RGBA"
        p = out_path(file)
        im.convert(mode).save(p, "WEBP", quality=92, method=6)
        made[file] = edits_hash(edits)
        done.append(p)
        if sheet:
            _sheet(IMAGES / file, p)
    MANIFEST.write_text(json.dumps({f: made[f] for f in sorted(made) if f in spec}, indent=1) + "\n")
    return done


def _sheet(a: Path, b: Path) -> None:
    from PIL import Image
    d = OUT / "_sheets"
    d.mkdir(parents=True, exist_ok=True)
    ia, ib = Image.open(a).convert("RGBA"), Image.open(b).convert("RGBA")
    s = Image.new("RGBA", (ia.width * 2 + 10, ia.height), (128, 128, 128, 255))
    for k, x in enumerate((ia, ib)):
        bg = Image.new("RGBA", x.size, (255, 255, 255, 255))
        bg.alpha_composite(x)
        s.paste(bg, (k * (ia.width + 10), 0))
    s.convert("RGB").save(d / b.name)


def main(argv: list[str]) -> int:
    sheet = "--sheet" in argv
    files = [a for a in argv if not a.startswith("--")]
    done = render(files or None, sheet=sheet, verbose="--verbose" in argv)
    print(f"Wrote {len(done)} edited image(s) to {OUT.relative_to(ROOT)}/")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
