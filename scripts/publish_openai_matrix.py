"""Validate a finished paired run and publish only its results. No inference here."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import openai_matrix as matrix
from scripts.openai_matrix import runner, require, log

BRANCH = "codex/counterfactual-openai"
REMOTE = "https://github.com/AGCobra/ace-attorney-bench.git"
SECRET = re.compile(r"(?<![a-zA-Z0-9_-])(?:sk-(?:or-v1-|proj-)?[a-zA-Z0-9_-]{24,}|gh[pousr]_[a-zA-Z0-9]{24,}|github_pat_[\w]{30,}|Bearer [\w.-]{20,})")


def render(db, tasks, stamp):
    """Prepare only complete, matched, BYOK-verified results, directly from the ledger."""
    batches = db.execute("SELECT model,bid,paid,usage,ids,submitted FROM batches ORDER BY id").fetchall()
    require(batches and time.strftime("%Y%m%d-%H%M%S", time.gmtime(batches[0][5])) == stamp,
            "Wrong batch cohort")
    total, reserved = matrix.totals(db)
    require(0 < total <= matrix.CAP and reserved == 0, "Unsettled or invalid charges")
    bills = {m: dict(batches=0, requests=0, prompt_tokens=0, completion_tokens=0,
                     accounted_usd=0.0, upstream_usd=0.0, router_usd=0.0) for m in matrix.RATES}
    for model, bid, paid, raw, ids, _ in batches:
        require(bid and raw and paid is not None, "Pending batch")
        usage = json.loads(raw)
        require(abs(matrix.charge(model, usage) - paid) < 1e-8, "Charge mismatch")
        row = bills[model]
        row["batches"] += 1
        row["requests"] += len(json.loads(ids))
        row["accounted_usd"] += paid
        row["upstream_usd"] += (usage.get("cost_details") or {}).get("upstream_inference_cost") or 0
        row["router_usd"] += usage.get("cost") or 0
        for k in ("prompt_tokens", "completion_tokens"):
            row[k] += usage[k]

    ids = [t["id"] for t in tasks.values() if t["variant"] == matrix.VARIANTS[0]]
    require(len(ids) == len(set(ids)) == 120, "Unexpected cohort")
    files = {}
    report = ["# OpenAI high reasoning comparison", "",
              "Each cell reports solves and penalty-free solves out of 120 matched text tasks.",
              "All 1,440 episodes ran via OpenRouter Batch with exclusive OpenAI routing.",
              "Every completed batch reported BYOK. Each turn allowed 16,000 output tokens.",
              "Each episode allowed 40 actions and five penalties.", "",
              "| Model | Original | Renamed | Counterfactual | Accounted cost |",
              "|---|---:|---:|---:|---:|"]
    pairs = ["| Model | Original only vs renamed | Renamed only vs original | Renamed only vs counterfactual | Counterfactual only vs renamed |",
             "|---|---:|---:|---:|---:|"]
    for model in reversed(matrix.RATES):
        records = db.execute("SELECT cid,record,done,round,errors FROM episodes WHERE model=? ORDER BY rowid",
                             (model,)).fetchall()
        require(len(records) == len(tasks) == 360, "Wrong number of episodes")
        runs = {v: [] for v in matrix.VARIANTS}
        for cid, raw, done, turns, errors in records:
            r = json.loads(raw)
            require(done and not errors and "result" in r and not r.get("error"), "Unfinished task")
            require(r["model"] == model and r["mode"] == "text" and
                    cid == r["variant"] + "_" + r["id"] and cid in tasks, "Wrong task")
            require(r["usage"].get("is_byok") == turns == r["turns"] > 0, "Unverified turn")
            runs[r["variant"]].append(r)
        row, wins = [model.split("/")[-1]], []
        for variant, eps in runs.items():
            require([e["id"] for e in eps] == ids, "Mismatched task order")
            dest = Path("results") / runner._slug(model) / f"{stamp}-{variant}"
            cfg = json.loads((runner.ROOT / dest / "config.json").read_text())
            require(cfg["task_ids"] == ids and cfg["variant"] == variant and cfg["model"] == model
                    and cfg["reasoning_effort"] == "high" and cfg["require_byok"] is True
                    and cfg["mode"] == "text" and cfg["via"] == model + ":batch"
                    and (cfg["max_actions"], cfg["max_penalties"], cfg["max_tokens"]) == (40, 5, 16000),
                    "Config mismatch")
            s = runner.summarize(eps)
            s["progress"] = dict(tasks=120, finished=120, cut_off=0, not_started=0)
            s["env_versions"] = {str(runner.ENV_VERSION): 120}
            for name in ("config.json", "episodes.jsonl", "partial.jsonl", "summary.json", "summary.md"):
                path = runner.ROOT / dest / name
                require(path.resolve() == path, "Unexpected link")
                files[dest/name] = path.read_bytes()
            require(not files[dest/"partial.jsonl"], "Unfinished export")
            require([json.loads(line) for line in files[dest/"episodes.jsonl"].splitlines()] == eps,
                    "Transcript differs from ledger")
            require(json.loads(files[dest/"summary.json"]) == s, "Summary mismatch")
            require(files[dest/"summary.md"] == runner.summary_markdown(s, cfg).encode(), "Report mismatch")
            solved = {r["id"] for r in eps if r["result"]["solved"]}
            clean = sum(r["id"] in solved and r["result"]["penalties"] == 0 for r in eps)
            wins.append(solved)
            row.append(f"[{len(solved)} / {clean}]({dest.parent.name}/{dest.name}/summary.md)")
        row.append(f"${bills[model]['accounted_usd']:.4f}")
        report.append("| " + " | ".join(row) + " |")
        a, b, c = wins
        pairs.append(f"| {row[0]} | {len(a-b)} | {len(b-a)} | {len(b-c)} | {len(c-b)} |")
    report += ["", f"Total accounted cost was **${total:.4f}** against the $200 cap. "
               "The ledger uses the larger of upstream cost and the token estimate for each batch, "
               "plus any OpenRouter charge.", "", "## Matched wins", "",
               "Each count shows how many task IDs the model solved on only the indicated side of a pair.",
               "", *pairs, "", "The [counterfactuals](../COUNTERFACTUAL.md) change the decisive facts, "
               "often shorten dialogue and can change the type of action required. A difference in scores "
               "alone cannot establish memorization.", "",
               "Run files are preserved in full. Episode seconds measure local processing "
               "and exclude time spent in the provider queue.", "",
               f"[Aggregate usage and costs](openai-{stamp}-billing.json)", ""]
    files[Path("results")/f"openai-{stamp}.md"] = "\n".join(report).encode()
    files[Path("results")/f"openai-{stamp}-billing.json"] = (json.dumps(
        dict(exclusive_openai=True, all_batches_byok=True, cap_usd=matrix.CAP,
             accounted_usd=round(total, 8), models=bills), indent=2) + "\n").encode()
    progress = (matrix.STATE/"progress.json").read_bytes()
    meta = json.loads(progress)
    require(len(meta["runs"]) == 12 and all(r["finished"] == 120 for r in meta["runs"])
            and meta["reserved_usd"] == 0 and abs(meta["accounted_usd"] - total) < 1e-8
            and [b["id"] for b in meta["batches"]] == [b[1] for b in batches], "Progress mismatch")
    files[Path("results")/f"openai-{stamp}-progress.json"] = progress
    require(all(not SECRET.search(content.decode()) for content in files.values()), "Possible secret in export")
    return files


def git(*args):
    proc = subprocess.run(["git", *args], cwd=runner.ROOT, capture_output=True, text=True,
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}, timeout=240)
    if proc.returncode:
        raise RuntimeError("git " + args[0] + " failed: " + SECRET.sub("[redacted]", proc.stderr[-500:]))
    return proc.stdout.strip()


def publish(files, base, stamp):
    """Commit exactly the allowlist. Refuse unrelated or non-fast-forward pushes."""
    require(git("remote", "get-url", "--push", "origin") == REMOTE, "Unexpected remote")
    require(git("branch", "--show-current") == BRANCH, "Unexpected checkout")
    ref = "refs/heads/" + BRANCH
    head = git("rev-parse", "HEAD")
    paths = sorted(map(str, files))
    require(re.fullmatch(r"[a-f0-9]{40}", base), "Invalid base")
    if head == base:
        require(not git("ls-files", "--", *paths), "Existing result paths")
        for rel, value in files.items():
            target = runner.ROOT / rel
            require(target.resolve() == target, "Unexpected link")
            if rel.parent == Path("results"):
                runner._write(target, value.decode())
            require(target.read_bytes() == value, "Source changed before commit")
        git("add", "--sparse", "--", *paths)
        git("commit", "--only", "-m", f"Publish 1,440 paired OpenAI Batch episodes ({stamp})", "--", *paths)
        head = git("rev-parse", "HEAD")
    require(git("rev-parse", head + "^") == base, "Branch changed")
    require(set(git("diff", "--name-only", base, head).splitlines()) == set(paths), "Unexpected files")
    for rel, value in files.items():
        blob = subprocess.check_output(["git", "show", f"{head}:{rel}"], cwd=runner.ROOT)
        require(blob == value, "Commit differs from the original file")
    for attempts in range(12):
        try:
            current = git("ls-remote", "--exit-code", "origin", ref).split()[0]
            if current == base:
                git("push", "origin", head + ":" + ref)
                current = git("ls-remote", "--exit-code", "origin", ref).split()[0]
            if current == head:
                runner._write(matrix.STATE / "published", head + "\n")
                log("Confirmed GitHub commit", head)
                return
            raise ValueError("Remote has changed, refusing to overwrite")
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            if attempts == 11:
                raise
            log("Retrying GitHub verification", type(exc).__name__)
            time.sleep(min(900, 30 * 2**attempts))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stamp", required=True)
    p.add_argument("--push-from", metavar="BASE", help="Allow one results commit on this exact source revision")
    args = p.parse_args()
    os.umask(0o077)
    with (matrix.STATE/"lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        db = sqlite3.connect(f"file:{matrix.STATE}/ledger.sqlite?mode=ro", uri=True)
        tasks = matrix.task_map()
        matrix.setup(db, tasks)
        files = render(db, tasks, args.stamp)
        log("Verified", len(files), "files")
        if args.push_from:
            publish(files, args.push_from, args.stamp)


if __name__ == "__main__":
    main()
