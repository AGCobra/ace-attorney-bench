"""Fetches raw wikitext from the Ace Attorney Wiki (aceattorney.fandom.com) and caches it on disk.

The /wiki/ HTML routes sit behind a Cloudflare challenge, but api.php does not, so everything
goes through the MediaWiki API.
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://aceattorney.fandom.com/api.php"
USER_AGENT = "AceAttorneyBench/0.1 (private research benchmark)"
ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"

_last_request = 0.0


def _api(params: dict) -> dict:
    global _last_request
    wait = 0.35 - (time.time() - _last_request)
    if wait > 0:
        time.sleep(wait)
    params = dict(params, format="json", formatversion="2")
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                _last_request = time.time()
                return json.load(resp)
        except Exception:
            if attempt == 4:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError("unreachable")


def _cache_path(kind: str, title: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9._ -]+", "_", title).strip()
    return RAW / kind / f"{safe}.wiki"


def page(title: str, kind: str = "pages", refresh: bool = False) -> str | None:
    """Return the wikitext of `title` (following redirects), or None if it doesn't exist."""
    path = _cache_path(kind, title)
    if path.exists() and not refresh:
        text = path.read_text(encoding="utf-8")
        return None if text == "\0MISSING" else text
    data = _api({"action": "query", "prop": "revisions", "rvprop": "content",
                 "rvslots": "main", "titles": title, "redirects": 1})
    pages = data["query"]["pages"]
    text = None
    if pages and "revisions" in pages[0]:
        text = pages[0]["revisions"][0]["slots"]["main"]["content"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if text is not None else "\0MISSING", encoding="utf-8")
    return text


def all_titles(refresh: bool = False) -> list[str]:
    path = RAW / "allpages.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text())
    titles, cont = [], {}
    while True:
        data = _api(dict({"action": "query", "list": "allpages", "aplimit": 500,
                          "apfilterredir": "nonredirects"}, **cont))
        titles += [p["title"] for p in data["query"]["allpages"]]
        if "continue" not in data:
            break
        cont = data["continue"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(titles, indent=0))
    return titles


def pages(titles: list[str], kind: str = "pages", refresh: bool = False) -> dict[str, str | None]:
    """Batch version of page(): {requested title: wikitext or None}, following redirects."""
    out, todo = {}, []
    for t in dict.fromkeys(titles):
        path = _cache_path(kind, t)
        if path.exists() and not refresh:
            text = path.read_text(encoding="utf-8")
            out[t] = None if text == "\0MISSING" else text
        else:
            todo.append(t)
    for i in range(0, len(todo), 40):
        batch = todo[i:i + 40]
        data = _api({"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main",
                     "titles": "|".join(batch), "redirects": 1})
        q = data.get("query", {})
        alias = {}
        for m in q.get("normalized", []) + q.get("redirects", []):
            alias[m["from"]] = m["to"]
        found = {p["title"]: p["revisions"][0]["slots"]["main"]["content"]
                 for p in q.get("pages", []) if "revisions" in p}
        for t in batch:
            final = t
            while final in alias:
                final = alias[final]
            text = found.get(final)
            if text is None and final not in found and any(p.get("title") == final for p in q.get("pages", [])
                                                           if "missing" not in p and "revisions" not in p):
                text = page(t, kind, refresh)  # content omitted from a large batch: fetch alone
            path = _cache_path(kind, t)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text if text is not None else "\0MISSING", encoding="utf-8")
            out[t] = text
    return out
