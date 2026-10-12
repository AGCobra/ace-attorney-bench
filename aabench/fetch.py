"""Download (and cache) every wiki page the benchmark is built from.

    python -m aabench.fetch            # fetch everything that's not cached yet
    python -m aabench.fetch --refresh  # re-download everything
"""

from __future__ import annotations

import argparse
import json
import re

from . import wiki
from .games import GAMES, Game

HEADING = re.compile(r"^==(?!=)\s*(.*?)\s*(?<!=)==\s*$", re.M)
LINK = re.compile(r"\[\[([^\]|#]+)")
PART = re.compile(r" - Transcript - Part (\d+)$")


def case_titles(game: Game, refresh: bool = False) -> list[str]:
    """Cases in game order, taken from the section headings of the game's evidence list."""
    text = wiki.page(game.evidence_list, "lists", refresh) or ""
    cases = []
    for heading in HEADING.findall(text):
        # A heading can cover several cases that share one Court Record.
        for link in LINK.findall(heading):
            link = re.sub(r"\s+", " ", link.replace("\xa0", " ")).strip()
            if link not in cases and "(demo)" not in link:
                cases.append(link)
    return cases


def transcript_titles(case: str, titles: set[str]) -> list[str]:
    parts = sorted((int(PART.search(t).group(1)), t) for t in titles
                   if t.startswith(case + " - Transcript - Part ") and PART.search(t))
    if parts:
        return [t for _, t in parts]
    if case + " - Transcript" in titles:
        return [case + " - Transcript"]
    return []


def fetch_all(refresh: bool = False) -> dict:
    titles = set(wiki.all_titles(refresh))
    manifest = {}
    for game in GAMES:
        wiki.page(game.profile_list, "lists", refresh)
        cases = []
        for case in case_titles(game, refresh):
            wiki.page(case, "cases", refresh)
            parts = transcript_titles(case, titles)
            for t in parts:
                wiki.page(t, "transcripts", refresh)
            cases.append({"title": case, "transcripts": parts})
            print(f"[{game.id}] {case}: {len(parts)} transcript page(s)")
        manifest[game.id] = {"title": game.title, "cases": cases}
    (wiki.RAW / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--refresh", action="store_true")
    fetch_all(ap.parse_args().refresh)
