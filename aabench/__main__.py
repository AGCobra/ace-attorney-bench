"""Ace Attorney Bench command line.

    python -m aabench fetch                 download/cache the wiki pages
    python -m aabench build                 build data/benchmark.jsonl and data/cases/
    python -m aabench list [filters]        list tasks
    python -m aabench show TASK_ID          print the prompt a model sees for a task
    python -m aabench play TASK_ID          play a cross-examination yourself in the terminal
    python -m aabench check --models M...   check models on OpenRouter: tools, image input, mode
    python -m aabench run [filters] [opts]  run a model (--model) or several at once (--models)
    python -m aabench run --resume DIR      continue a run or batch (e.g. after the daily free-request limit)
    python -m aabench summarize DIR         (re)compute a run's or batch's summary
    python -m aabench status [BATCH_DIR]    progress of a batch (default: the latest) and today's free requests
    python -m aabench oracle [TASK_ID...]   check tasks are winnable in the environment
    python -m aabench verify                check every shown string against the wiki's rendered pages
    python -m aabench decontam [CASES]      build data/benchmark_main.jsonl (the main benchmark) and check it

Three variants of the benchmark: "main" (the default) is the decontaminated one: every name and many
words are changed, the wording of statements and evidence is rewritten with the same meaning, and the
prompt doesn't name the game, case or cross-examination. "og" is the original game text.
"counterfactual" changes the testimony and winning actions on the 120 text tasks. Pick with
--variant on list, show, play, run and oracle; a resumed run keeps its own.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

from . import runner
from .env import CrossExamination


def _variant(p: argparse.ArgumentParser) -> None:
    p.add_argument("--variant", choices=sorted(runner.VARIANTS), default=runner.DEFAULT_VARIANT,
                   help="main: renamed and reworded, no game or case titles in the prompt (default); og: original text; counterfactual: alternate facts and solutions")


def _filters(p: argparse.ArgumentParser) -> None:
    _variant(p)
    p.add_argument("--ids", nargs="*", help="task ids (or prefixes like pw1-01)")
    p.add_argument("--games", nargs="*", help="pw1 jfa tt aj dd soj")
    p.add_argument("--cases", nargs="*", help="case titles, e.g. 'The First Turnabout'")
    p.add_argument("--kinds", nargs="*", help="solution kinds: present (contradiction) or press (won via a dialogue choice)")
    p.add_argument("--limit", type=int, help="run at most N tasks")
    p.add_argument("--in-mode", choices=["text", "multimodal"], help="only tasks in this mode")
    p.add_argument("--sample", type=int, help="random sample of N tasks")
    p.add_argument("--seed", type=int, default=0)


def _select(a) -> list[dict]:
    tasks = runner.load_tasks(a.ids, a.games, a.cases, a.kinds, getattr(a, "in_mode", None), variant=a.variant)
    if a.sample:
        tasks = random.Random(a.seed).sample(tasks, min(a.sample, len(tasks)))
    if a.limit:
        tasks = tasks[:a.limit]
    return tasks


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="aabench", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--refresh", action="store_true")
    sub.add_parser("build")
    _filters(sub.add_parser("list"))
    s = sub.add_parser("show")
    s.add_argument("task_id")
    _variant(s)
    s.add_argument("--max-penalties", type=int, default=5)
    pl = sub.add_parser("play")
    pl.add_argument("task_id")
    _variant(pl)
    pl.add_argument("--max-penalties", type=int, default=5)
    c = sub.add_parser("check")
    c.add_argument("--models", nargs="+", required=True)
    c.add_argument("--mode", choices=["auto", "text", "multimodal"], default="auto")
    c.add_argument("--probe", action="store_true", help="also send each model one test request "
                   "(a tool call, plus a test image for multimodal models)")
    r = sub.add_parser("run")
    _filters(r)
    r.add_argument("--model", default=runner.DEFAULT_MODEL)
    r.add_argument("--models", nargs="+", help="run several models at the same time (a batch)")
    r.add_argument("--concurrency", type=int, default=1, help="cross-examinations at a time, per model")
    r.add_argument("--max-penalties", type=int, default=5)
    r.add_argument("--max-actions", type=int, default=40, help="tool calls allowed per cross-examination")
    r.add_argument("--mode", choices=["auto", "text", "multimodal"], default="auto",
                   help="text: images described in text, image-answer tasks left out; multimodal: images "
                        "shown, all tasks; auto: multimodal if OpenRouter lists image input for the model")
    r.add_argument("--temperature", type=float)
    r.add_argument("--max-tokens", type=int, default=16000)
    r.add_argument("--reasoning-effort", choices=["none", "minimal", "low", "medium", "high", "xhigh", "max"],
                   help="OpenRouter reasoning effort; \"none\" turns reasoning off where the model allows it")
    r.add_argument("--resume", help="continue a run directory or a batch directory (results/batches/...)")
    r.add_argument("--order", choices=["natural", "shuffled"],
                   help="task order: natural (game order; default for one model) or shuffled (fixed by "
                        "--seed; default for --models, so partial runs cover every game)")
    r.add_argument("--no-probe", action="store_true", help="skip the test request to each model before running")
    r.add_argument("--one-at-a-time", action="store_const", const=True, dest="sequential",
                   help="with --models: run the models one after another, in the order given, instead of all at once")
    r.add_argument("--all-at-once", action="store_const", const=False, dest="sequential",
                   help="with --resume of a batch: run its models at the same time (undoes --one-at-a-time)")
    r.add_argument("--only", nargs="+", metavar="MODEL[@MODE]",
                   help="with --resume of a batch: run only these of its runs, in this order "
                        "(e.g. google/gemma-4-26b-a4b-it:free@text)")
    r.add_argument("--create-only", action="store_true",
                   help="with --models: check the models and set up the batch and its runs, but don't start "
                        "them (start with --resume, or run each with scripts/batch_driver.py)")
    r.add_argument("--wait-for-quota", action="store_true",
                   help="when OpenRouter's daily free-model request limit is used up, wait for it to reset and "
                        "carry on (instead of stopping; resume later with --resume)")
    stt = sub.add_parser("status")
    stt.add_argument("batch", nargs="?", help="a batch directory (default: the latest one)")
    sm = sub.add_parser("summarize")
    sm.add_argument("run_dir", help="a run directory or a batch directory")
    o = sub.add_parser("oracle")
    o.add_argument("ids", nargs="*")
    _variant(o)
    dc = sub.add_parser("decontam")
    dc.add_argument("cases", nargs="*", help="check only these cases (e.g. pw1-01); the whole file is always written")
    dc.add_argument("--worksheet", metavar="CASE", help="print a case's strings and keys for writing its table")
    dc.add_argument("--walks", type=int, default=60, help="random lockstep walks per task")
    sub.add_parser("verify")
    a = ap.parse_args(argv)

    if a.cmd == "fetch":
        from .fetch import fetch_all
        fetch_all(a.refresh)
    elif a.cmd == "build":
        from .build import build
        s = build()
        print(json.dumps({"totals": s["totals"], "per_game": s["per_game"]}, indent=1))
    elif a.cmd == "list":
        for t in _select(a):
            print(f"{t['id']:12} {t['game']:4} {t['case'][:32]:32} {t['title'][:40]:40} "
                  f"{len(t['statements']):2} stmts  {'+'.join(t['solution_kinds']):18} {'+'.join(t['modes'])}")
    elif a.cmd == "show":
        t = runner.load_tasks(ids=[a.task_id], variant=a.variant)[0]
        env = CrossExamination(t, a.max_penalties)
        print(runner.system_prompt(t, a.max_penalties))
        print("\n" + "=" * 80 + "\n")
        print(runner.initial_prompt(t, env))
    elif a.cmd == "play":
        return play(a)
    elif a.cmd == "check":
        from .models import check_many, check_table
        print(check_table(check_many(a.models, runner.load_api_key(), a.mode, a.probe)))
    elif a.cmd == "run":
        runner.QUOTA.wait = a.wait_for_quota
        settings = dict(concurrency=a.concurrency, max_penalties=a.max_penalties, max_actions=a.max_actions,
                        mode=a.mode, temperature=a.temperature, max_tokens=a.max_tokens,
                        reasoning_effort=a.reasoning_effort, probe=not a.no_probe)
        if a.resume:
            d = Path(a.resume)
            if (d / "batch.json").exists():
                out = runner.run_batch(resume=d, concurrency=a.concurrency, wait_for_quota=a.wait_for_quota or None,
                                       sequential=a.sequential, only=a.only)
                print(f"Batch results: {out}")
            else:
                out = runner.run(resume=d, concurrency=a.concurrency)
                print((out / "summary.md").read_text())
                print(f"Results: {out}")
            return 0
        tasks = _select(a)
        if not tasks:
            print("No tasks match.")
            return 1
        if a.models:
            out = runner.run_batch(a.models, tasks, order=a.order or "shuffled", seed=a.seed,
                                   wait_for_quota=a.wait_for_quota, sequential=bool(a.sequential),
                                   create_only=a.create_only, **settings)
            print(f"Batch results: {out}")
        else:
            tasks = runner.order_tasks(tasks, a.order or "natural", a.seed)
            out = runner.run(tasks, a.model, **settings)
            print((out / "summary.md").read_text())
            print(f"Results: {out}")
    elif a.cmd == "summarize":
        d = Path(a.run_dir)
        if (d / "batch.json").exists():
            runner.write_batch_summary(d)
        else:
            runner.write_summary(d)
        print((d / "summary.md").read_text())
    elif a.cmd == "status":
        return status(a)
    elif a.cmd == "oracle":
        from .oracle import main as oracle_main
        return oracle_main(a.ids, a.variant)
    elif a.cmd == "decontam":
        from .decontam import main as decontam_main
        if a.worksheet:
            return decontam_main(["--worksheet", a.worksheet])
        return decontam_main([f"--walks={a.walks}"] + a.cases)
    elif a.cmd == "verify":
        from .verify import main as verify_main
        return verify_main()
    return 0


def status(a) -> int:
    """Each run of a batch: state, tasks finished and won, cut-off ones; then today's free requests.
    Exit code 0 when every run is finished, 3 otherwise."""
    from .models import free_requests_left
    if a.batch:
        d = Path(a.batch)
    else:
        found = sorted((runner.RESULTS / "batches").glob("*/batch.json"))
        if not found:
            print("No batches yet.")
            return 3
        d = found[-1].parent
    batch = json.loads((d / "batch.json").read_text())
    s = batch["settings"]
    print(f"Batch {d.relative_to(runner.ROOT) if d.is_absolute() else d} ({runner.run_variant(s)}): "
          f"{'one model at a time' if s.get('sequential') else 'all at once'}"
          f"{', waits for the daily limit' if s.get('wait_for_quota') else ''}")
    done = True
    for r in batch["runs"]:
        st = runner.run_status(runner.ROOT / r["dir"])
        state = st.get("state") or "not started"
        done &= state == "finished"
        print(f"  {r['model']:44} {r['mode']:10} {state:12} {st.get('finished', 0):3}/{st.get('tasks', '?'):<3} "
              f"won {st.get('solved', 0):3}  cut off {st.get('cut_off', 0)}"
              f"{'  now ' + ' '.join(st['in_progress']) if st.get('in_progress') else ''}"
              f"{'  — ' + st['note'] if st.get('note') else ''}")
    try:
        free = free_requests_left(runner.load_api_key())
    except SystemExit:
        free = None
    if free:
        print(f"Free-model requests today: {free.get('used')} used of {free.get('limit')} "
              f"({free.get('remaining')} left; resets at 00:00 UTC)")
    print("ALL RUNS FINISHED" if done else "Not finished yet.")
    return 0 if done else 3


def play(a) -> int:
    t = runner.load_tasks(ids=[a.task_id], variant=a.variant)[0]
    env = CrossExamination(t, a.max_penalties)
    print(runner.initial_prompt(t, env))
    print("\nCommands: press N | present N ITEM | present ITEM | inspect ITEM | choose OPTION | testimony | record | quit\n")
    while not env.done:
        try:
            line = input("> ").strip()
        except EOFError:
            break
        if not line:
            continue
        cmd, _, rest = line.partition(" ")
        if cmd == "quit":
            break
        if cmd == "testimony":
            print(env.testimony_text())
        elif cmd == "record":
            print(env.record_text())
        elif cmd in ("press", "probe"):
            print(env.act("press", {"statement": rest}))
        elif cmd in ("present", "show"):
            num, _, item = rest.partition(" ")
            if not num.isdigit():
                num, item = None, rest
            print(env.act("present", {"statement": num, "evidence": item}))
        elif cmd == "inspect":
            print(env.act("inspect", {"item": rest}))
            for img in env.inspected:
                print(f"[image {img['path']}]\n[Image: {img['description']}]")
        elif cmd == "choose":
            print(env.act("choose", {"option": rest}))
        else:
            print("Unknown command.")
    print(json.dumps(env.result(), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
