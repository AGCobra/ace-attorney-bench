"""Games covered by the benchmark and the wiki pages their Court Record data comes from."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Game:
    id: str
    title: str

    @property
    def evidence_list(self) -> str:
        return f"List of evidence in {self.title}"

    @property
    def profile_list(self) -> str:
        return f"List of profiles in {self.title}"


# The six mainline courtroom games.
GAMES = [
    Game("pw1", "Phoenix Wright: Ace Attorney"),
    Game("jfa", "Phoenix Wright: Ace Attorney - Justice for All"),
    Game("tt", "Phoenix Wright: Ace Attorney - Trials and Tribulations"),
    Game("aj", "Apollo Justice: Ace Attorney"),
    Game("dd", "Phoenix Wright: Ace Attorney - Dual Destinies"),
    Game("soj", "Phoenix Wright: Ace Attorney - Spirit of Justice"),
]

GAMES_BY_ID = {g.id: g for g in GAMES}
