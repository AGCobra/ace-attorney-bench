"""Reproduce the recorded scores and the photo-only audit without model calls.

Use a checkout of SOURCE for --benchmark. The default checks both CSV files.
Pass --write to regenerate them. All changes to tasks are in memory.
"""
import argparse
import copy
import csv
import io
import json
from pathlib import Path
import subprocess
import sys

SOURCE = "c55c52f6a40fa4a9ea5d14b54aef3481254543b8"
HERE = Path(__file__).resolve().parent
STAMP = "20261214-032738"
MODELS = ("openai/gpt-6.3-astra", "openai/gpt-6.2-sol", "openai/gpt-6.1-terra",
          "openai/gpt-6-luna", "anthropic/claude-fable-5.2")
FABLE = {"og": "20261110-171652", "main": "20261110-171657"}
PHOTO = {"pw1-03-01": [7, 8], "pw1-03-03": [2, 3, 4], "pw1-03-12": [8]}


def files(source, model, variant):
    slug = model.replace("/", "_")
    if model.startswith("openai/"):
        base = HERE / "runs" / slug / f"{STAMP}-{variant}"
        return [json.loads((base / name).read_bytes()) if name.endswith(".json")
                else [json.loads(line) for line in (base / name).read_bytes().splitlines()]
                for name in ("config.json", "summary.json", "episodes.jsonl", "partial.jsonl")]
    prefix = f"{SOURCE}:results/{slug}/{FABLE[variant]}/"

    def read(name):
        return subprocess.check_output(["git", "-C", source, "show", prefix + name])

    return (json.loads(read("config.json")), json.loads(read("summary.json")),
            [json.loads(line) for line in read("episodes.jsonl").splitlines()], [])


def check_continuation(log, variant, done):
    """Verify the switch to regular Chat Completions at the saved Luna turns."""
    path = HERE / "batch-checkpoints" / f"{variant}.jsonl"
    original = {e["id"]: e for e in map(json.loads, path.read_bytes().splitlines())}
    entries = [row for row in log["episodes"] if row["variant"] == variant]
    assert len(entries) == len(original) == {"og": 7, "main": 3}[variant]
    assert set(original) == {row["task"] for row in entries}
    final = {e["id"]: e for e in done}
    for row in entries:
        before, after = original[row["task"]], final[row["task"]]
        assert before["turns"] == before["usage"]["is_byok"] == row["batch_turns"]
        assert after["messages"][:len(before["messages"])] == before["messages"]
        assert after["turns"] - before["turns"] == len(row["usage"]) == row["regular_turns"]
        assert all(turn["is_byok"] is True for turn in row["usage"])
        for field in ("prompt_tokens", "completion_tokens", "total_tokens"):
            assert after["usage"][field] == before["usage"][field] + sum(
                turn[field] for turn in row["usage"])


def check_context(runner, task, messages):
    """Verify the omitted warning and every possible first press in The Last Testimony."""
    env = runner.CrossExamination(task)
    visible = [runner.system_prompt(task, 5), runner.initial_prompt(task, env)]
    assert visible == [m["content"] for m in messages[:2]]
    for item in env.record:
        inspect = {"name": "inspect", "arguments": {"item": item["slot"]}}
        visible.append(runner._apply_call(env, inspect, 40, False)[2])
    lead = " ".join(line.get("text", "") for line in task["lead_in"])
    assert "only get one chance" in lead and "only get one chance" not in " ".join(visible)
    action = "press" if task["variant"] == "og" else "probe"
    for statement in range(1, 12):
        fresh = runner.CrossExamination(task)
        fresh.act(action, {"statement": statement})
        assert fresh.result()["status"] == ("solved" if statement == 9 else "lost")


def audit(runner, task, episode):
    from aabench.parse import present_targets
    from aabench.records import RecordItem

    saved, messages = episode["result"], episode["messages"]
    original = runner.replay_messages(task, messages, 5, 40, False)
    assert original is not None, (episode["model"], task["id"])
    result = original[0].result()
    if result["status"] == "playing" and result["actions"] >= 40:
        result["status"] = "out_of_actions"  # runner finalizes this outside the environment
    for key in ("solved", "status", "actions", "penalties"):
        assert saved[key] == result[key], (episode["model"], task["id"], key)
    if task["variant"] == "counterfactual" or task["id"] not in PHOTO:
        return saved, ("", "", "", "")

    corrected = copy.deepcopy(task)
    env = runner.CrossExamination(corrected)
    photo, letter = env._item("E6")["name"], env._item("E2")["name"]
    assert photo.endswith("(?) Photo") and letter.endswith("Letter")
    items = [RecordItem(q["kind"], q["name"], [q["name"]], [q["description"]]) for q in env.record]
    changed = []
    for statement in corrected["statements"]:
        for node in statement["present"]:
            if node["label"] == "Present " + photo:
                assert node["correct"] and node["items"] == [letter]
                assert [item.name for item in present_targets(node["label"], items)] == [letter]
                node["items"] = [photo]
                changed.append(statement["index"])
    assert changed == PHOTO[task["id"]]
    # A changed observation invalidates every subsequent model choice. Count a
    # change only when the first different response is an immediate photo win.
    replies = iter(m["content"] for m in messages if m["role"] == "tool")
    for call in (c for m in messages for c in m.get("tool_calls") or []):
        name, args, reply, _ = runner._apply_call(env, call["function"], 40, False)
        logged = next(replies)
        if reply != logged:
            assert name in ("present", "show") and args["evidence"] == "E6"
            assert "[Penalty]" in logged or "[Penalty. No penalties left:" in logged
            assert env.result()["solved"] and not saved["solved"]
            return env.result(), ("E2 " + letter, "E6 " + photo, env.result()["actions"], args["statement"])
    return saved, ("E2 " + letter, "E6 " + photo, "", "")


def output(name, rows, write):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    data = buf.getvalue().encode()
    if write:
        (HERE / name).write_bytes(data)
    elif (HERE / name).read_bytes() != data:
        raise SystemExit(f"{name} differs from replay")
    print(f"{name} verified ({len(rows)} rows)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", required=True, type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    source = args.benchmark.resolve()
    rev = subprocess.check_output(["git", "-C", source, "rev-parse", "HEAD"], text=True).strip()
    if rev != SOURCE or not __debug__:
        raise SystemExit(f"Use benchmark revision {SOURCE} and enable Python assertions")
    sys.path.insert(0, str(source))
    from aabench import runner

    variants = ("og", "main", "counterfactual")
    tasks = {v: {t["id"]: t for t in runner.load_tasks(mode="text", variant=v)} for v in variants}
    ids = set(tasks["og"])
    assert len(ids) == 120 and all(set(group) == ids for group in tasks.values())
    log = json.loads((HERE / "luna-continuation.json").read_bytes())
    assert log["model"] == "openai/gpt-6-luna" and log["provider"] == "OpenAI"
    assert log["reasoning_effort"] == "high" and log["allow_fallbacks"] is False
    assert sum(r["regular_turns"] for r in log["episodes"]) == log["regular_turns"] == 67
    scores, details = [], []
    for model in MODELS:
        for v in variants if model.startswith("openai/") else FABLE:
            cfg, summary, done, pending = files(source, model, v)
            assert cfg["variant"] == v and cfg["model"] == model and cfg["mode"] == "text"
            assert (cfg["reasoning_effort"], cfg["max_penalties"], cfg["max_actions"],
                    cfg["max_tokens"]) == ("high", 5, 40, 16000)
            assert len(done) == 120 and not pending
            assert {e["id"] for e in done + pending} == set(cfg["task_ids"]) == ids
            if model.startswith("openai/"):
                assert cfg["require_byok"] is True and cfg["via"] == model + ":batch"
                assert all(e["usage"]["is_byok"] == e["turns"] > 0 for e in done + pending)
                if model == log["model"] and v in ("og", "main"):
                    check_continuation(log, v, done)
            counts = dict(model=model, variant=v, finished=len(done), pending=len(pending),
                          recorded_solved=0, recorded_clean=0, replay_solved=0, replay_clean=0)
            for e in sorted(done, key=lambda e: e["id"]):
                assert e["model"] == model and e["variant"] == v and not e.get("error")
                task = tasks[v][e["id"]]
                if e["id"] == "tt-02-10" and model == MODELS[0] and v != "counterfactual":
                    check_context(runner, task, e["messages"])
                new, (key, photo, action, statement) = audit(runner, task, e)
                row = dict(model=model, variant=v, task=e["id"], game=e["game"])
                for label, result in (("recorded", e["result"]), ("replay", new)):
                    counts[label + "_solved"] += int(result["solved"])
                    counts[label + "_clean"] += int(result["solved"] and not result["penalties"])
                    for field in ("status", "penalties", "actions"):
                        row[label + "_" + field] = result[field]
                row.update(graded_item=key, source_item=photo, first_changed_action=action,
                           visible_statement=statement)
                details.append(row)
            assert summary["overall"]["episodes"] == len(done)
            assert summary["overall"]["solved"] == counts["recorded_solved"]
            for label in ("recorded", "replay"):
                for kind in ("solved", "clean"):
                    counts[f"{label}_{kind}_pct"] = f"{counts[f'{label}_{kind}'] / len(done):.2%}"
            scores.append(counts)
    output("scores.csv", scores, args.write)
    output("episodes.csv", details, args.write)


if __name__ == "__main__":
    main()
