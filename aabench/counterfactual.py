"""Compile paired, text-only alternate testimony into the normal environment.

Each blank-line-separated block in data/counterfactual.txt starts with an ID, a
win condition and a private explanation. Each following line gives a claim and
a reply to probing it. A number reuses one line from the corresponding main
task. No original control-flow nodes or old victory dialogue are inherited.
"""
from pathlib import Path
from .env import CrossExamination

SOURCE = Path(__file__).resolve().parents[1] / "data" / "counterfactual.txt"


def _solve():
    return [{"note": "End", "action": {"type": "solve"}}]


def _compile(base, block):
    header, *lines = block.splitlines()
    rule, reason = header.split(" | ", 1)
    source = {s["index"]: s for s in base["statements"]}
    task = {k: base[k] for k in ("id", "game", "game_title", "case_index", "case",
                                  "number", "title", "witnesses", "attorney")}
    task.update(variant="counterfactual", modes=["text"], in_benchmark=True,
                statements=[], solutions=[], gimmicks=[], has_hidden_statements=False,
                resolution=[{"speaker": "Judge", "text": reason}])
    # Freeze the starting record, excluding any later changes tied to the old story.
    task["court_record"] = [{k: v for k, v in e.items() if k != "later"}
                            for e in base["court_record"] if not e.get("added_during_cross_exam")]
    question = lines.pop()[1:].split("|") if lines[-1].startswith("?") else None
    statements = task["statements"]
    for i, line in enumerate(lines, 1):
        claim, reply = line.split(" ~ ")
        old = source[int(claim)] if claim.isdigit() else None
        speaker = old["speaker"] if old else base["witnesses"][0]
        statements.append(dict(index=i, speaker=speaker, text=old["text"] if old else claim.removeprefix("+"),
                               hidden=claim.startswith("+"), present=[], press=[
                                   {"label": "Probe", "dialogue": [{"speaker": speaker, "text": reply}]}]))

    def probe(index):
        if not 1 <= index <= len(statements) or statements[index-1]["hidden"]:
            raise ValueError(f"Bad initial statement {index}")
        return statements[index-1]["press"][0]["dialogue"]

    if "@" in rule:
        slot, dest = rule.split("@")
        index = int(dest)
        probe(index)
        if dest.startswith("+"):
            trigger = index
            index = len(statements)
            task["has_hidden_statements"] = True
            probe(trigger).append({"note": "Add statement", "action":
                                   {"type": "testimony_change", "reveal": [index]}})
        item = next(e["name"] for e in CrossExamination(task).record if e["slot"] == slot)
        statements[index-1]["present"].append(dict(label="Show", items=[item], correct=True, dialogue=_solve()))
        task["solutions"].append(dict(action="present", statement=index, item=item))
    elif rule.startswith("p"):
        reqs = [int(n) for n in rule[1:].split(",")]
        for n in reqs:
            probe(n)
        task["solutions"].append(dict(action="press_until", requirements=[
            {"any_of": [n], "choice": None} for n in reqs]))
        task["gimmicks"].append("no_contradiction")
    elif not question or rule != "c" + question[0]:
        raise ValueError(f"Invalid objective {rule}")
    if question:
        n, prompt, *options = question
        if len(options) != 3 or sum(o.startswith("*") for o in options) != 1:
            raise ValueError("Expected one correct choice in three")
        choices = []
        for option in options:
            correct = option.startswith("*")
            choices.append({"label": option.lstrip("*"), "penalty": not correct,
                            "dialogue": _solve() if correct else [{"note": "Return", "action": {"type": "back"}}]})
        probe(int(n)).extend([{"speaker": "Judge", "text": prompt}, {"choices": choices}])
        task["solutions"].append(dict(action="press", statement=int(n)))
        task["gimmicks"].append("dialogue_choice")
    if [s["index"] for s in statements if s["hidden"]] != ([len(lines)] if task["has_hidden_statements"] else []):
        raise ValueError("Invalid reveal")
    task["solution_kinds"] = sorted({s["action"] for s in task["solutions"]})
    return task


def compile_tasks(bases):
    blocks = {}
    for block in SOURCE.read_text(encoding="utf-8").strip().split("\n\n"):
        tid, body = block.split(" ", 1)
        if tid in blocks:
            raise ValueError(f"Duplicate task {tid}")
        blocks[tid] = body
    if list(blocks) != [b["id"] for b in bases]:
        raise ValueError("Counterfactual IDs and main text IDs have diverged")
    out = []
    for base in bases:
        try:
            out.append(_compile(base, blocks[base["id"]]))
        except Exception as e:
            raise ValueError(f"Bad counterfactual {base['id']}: {e}") from e
    return out
