"""Checks that every benchmark task can actually be won inside the environment, by searching over
press / choose / present actions (presenting only items that some branch accepts).

    python -m aabench.oracle            # all tasks
    python -m aabench.oracle pw1-02-06  # one task, printing the winning action sequence
"""

from __future__ import annotations

import copy
import json
import sys
from collections import deque

from .env import CrossExamination
from .runner import load_tasks


def _candidate_actions(env: CrossExamination):
    if env.pending:
        if env.pending["kind"] == "evidence":
            names = {n for c in env.pending["choices"] for n in c.get("items", [])}
            for n in sorted(names & set(env.item_names())):
                yield ("present", {"evidence": n})
        else:
            for label in env._labels(env.pending["choices"]):
                yield ("choose", {"option": label})
        return
    for num, idx in enumerate(env.visible, 1):
        for node in env.st[idx]["present"]:
            if node.get("correct"):
                for n in node.get("items", []):
                    if n in env.item_names():
                        yield ("present", {"statement": num, "evidence": n})
    for num in range(1, len(env.visible) + 1):
        yield ("press", {"statement": num})


def _key(env: CrossExamination):
    pend = None
    if env.pending:
        pend = (env.pending["kind"], tuple(c["label"] for c in env.pending["choices"]), env.pending["statement"])
    return (tuple(env.visible), tuple(sorted((k, min(v, 2)) for k, v in env.press_count.items())),
            pend, env.penalties, tuple(sorted((k, tuple(sorted(v))) for k, v in env.chosen.items())),
            tuple(e["name"] for e in env.record))


def solve(task: dict, max_nodes: int = 4000, max_depth: int = 16):
    start = CrossExamination(task, max_penalties=99)
    queue = deque([(start, [])])
    seen = {_key(start)}
    nodes = 0
    while queue and nodes < max_nodes:
        env, path = queue.popleft()
        if len(path) >= max_depth:
            continue
        for name, args in _candidate_actions(env):
            nodes += 1
            nxt = copy.deepcopy(env)
            nxt.act(name, args)
            step = path + [(name, args)]
            if nxt.status == "solved":
                return step, nxt
            if nxt.status != "playing":
                continue
            k = _key(nxt)
            if k not in seen:
                seen.add(k)
                queue.append((nxt, step))
    return None, None


def main(argv: list[str], variant: str = "main") -> int:
    tasks = load_tasks(ids=argv or None, variant=variant)
    bad, ok = [], 0
    for t in tasks:
        path, env = solve(t)
        if path is None:
            bad.append(t["id"])
            print(f"UNSOLVED {t['id']}  {t['case']} / {t['title']}  solutions={t['solutions'][:2]}")
        else:
            ok += 1
            if argv:
                print(t["id"], "solved in", len(path), "actions:", json.dumps(path), "penalties:", env.penalties)
    print(f"\n{ok} solvable, {len(bad)} unsolved")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
