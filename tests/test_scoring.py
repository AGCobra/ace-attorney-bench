"""Offline tests for the two scores, including archived runs and partial batches."""
import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

from aabench import runner
from aabench.webui import __main__ as web


def episode(task_id, penalties=0, solved=True):
    return {
        "id": task_id, "game": "pw1", "solution_kinds": ["press"],
        "result": {"status": "solved" if solved else "lost", "solved": solved,
                   "penalties": penalties, "actions": 4, "first_present_correct": None},
    }


class ScoringTests(unittest.TestCase):
    def test_exclusions_apply_only_to_the_reviewed_versions_and_preserve_usage(self):
        for variant in ("og", "main"):
            eps = [dict(episode(i), mode="text", variant=variant, usage={"tokens": 2})
                   for i in runner.UNSCORED_TEXT_IDS]
            self.assertFalse(runner.summarize(eps)["overall"])
            result = runner.summarize(eps + [episode("aj-02-07", 1), episode("a", solved=False)])
            self.assertEqual(set(result["excluded"]), runner.UNSCORED_TEXT_IDS)
            self.assertEqual(result["usage"]["tokens"], 10)
            for block in (result["overall"], result["by_game"]["pw1"],
                          result["by_solution_kind"]["press"], result["by_task_type"]["text-mode task"]):
                self.assertEqual((block["episodes"], block["clean"], block["solved"]), (2, 0, 1))
        others = [dict(episode("tt-04-01"), mode="multimodal"),
                  dict(episode("tt-02-10"), variant="counterfactual")]
        self.assertEqual(runner.summarize(others)["overall"]["episodes"], 2)

    def test_review_matches_the_published_scores(self):
        report = runner.ROOT / "reports" / "20261214-032738"
        with (report / "task_review.csv").open(encoding="utf-8") as f:
            review = {row["task"]: row["decision"] for row in csv.DictReader(f)}
        self.assertEqual(len(review), 120)
        self.assertEqual({k for k, v in review.items() if v == "exclude"}, runner.UNSCORED_TEXT_IDS)
        with (report / "episodes.csv").open() as f:
            rows = list(csv.DictReader(f))
        with (report / "leaderboard.csv").open() as f:
            high = {(r["model"], r["variant"]): r for r in csv.DictReader(f) if r["reasoning_effort"] == "high"}
        for model in {r["model"] for r in rows}:
            for variant in ("main", "og"):
                run = [r for r in rows if r["model"] == model and r["variant"] == variant]
                self.assertEqual(len(run), len(review))
                self.assertEqual({r["task"] for r in run}, set(review))
                eps = [episode(r["task"], int(r["recorded_penalties"]), r["recorded_status"] == "solved")
                       for r in run]
                scores = runner.summarize(eps, variant=variant)["overall"]
                entry = high[model, variant]
                self.assertEqual((scores["episodes"], scores["clean"], scores["solved"]),
                                 (115, int(entry["clean"]), int(entry["solved"])))

    def test_leaderboards_match_paired_high_reasoning_runs(self):
        report = runner.ROOT / "reports" / "20261214-032738"
        with (report / "leaderboard.csv").open() as f:
            rows = list(csv.DictReader(f))
        board = (runner.ROOT / "README.md").read_text().replace("**", "")
        audit = (report / "README.md").read_text().split("<details>")[0]
        names = {"openai/gpt-6.3-astra": "GPT-6.3 Astra", "openai/gpt-6.2-sol": "GPT-6.2 Sol",
                 "openai/gpt-6.1-terra": "GPT-6.1 Terra", "openai/gpt-6-luna": "GPT-6 Luna"}
        paired = {}
        self.assertEqual(len(rows), 16)
        for r in rows:
            name = names.get(r["model"]) or r["model"].split("/")[1].replace("-", " ").title()
            self.assertEqual(r["scored"], "115")
            for key in ("clean", "solved"):
                self.assertEqual(r[key + "_pct"], f"{int(r[key]) / 115:.2%}")
            clean = f"{r['clean_pct']} ({r['clean']}/115)"
            self.assertEqual(r["reasoning_effort"], "high")
            paired.setdefault(name, {})[r["variant"]] = (clean, r["clean_pct"], r["solved_pct"])
        self.assertEqual(len(paired), 8)
        for page in (board, audit):
            models = [line.split("|")[1].strip() for line in page.splitlines()
                      if line.startswith("| ") and not line.startswith("| Model |")]
            self.assertCountEqual(models, paired.keys())
        for name, runs in paired.items():
            self.assertEqual(set(runs), {"main", "og"})
            main, og = runs["main"], runs["og"]
            self.assertIn(f"| {name} | {main[0]} | {og[0]} |", board)
            self.assertIn(f"| {name} | {main[1]} | {og[1]} | {main[2]} | {og[2]} |", audit)
        for chart, field in (("zero_shot.svg", 1), ("game_mode.svg", 2)):
            svg = ElementTree.parse(runner.ROOT / "charts" / chart)
            labels = [node.text for node in svg.findall(".//{*}text")]
            self.assertEqual(sum(label.endswith("%") for label in labels), len(rows))
            for name, runs in paired.items():
                start = labels.index(name) + 1
                self.assertEqual(labels[start:start + 2], [runs["main"][field], runs["og"][field]])

    def test_finished_progress_includes_unscored_tasks(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(runner, "ROOT", Path(tmp)), \
                patch.object(web, "ROOT", Path(tmp)):
            d = Path(tmp) / "example"
            d.mkdir()
            cfg = dict(model="test", mode="text", task_ids=["tt-04-01", "aj-02-07"], run_id="test",
                       max_penalties=5, max_actions=40)
            (d / "config.json").write_text(json.dumps(cfg))
            raw = "".join(json.dumps(e) + "\n" for e in [episode("tt-04-01"), episode("aj-02-07", 1)])
            (d / "episodes.jsonl").write_text(raw)
            (d / "status.json").write_text('{"finished":2,"clean":1,"solved":2}')
            self.assertEqual(web._run_row(d)["clean"], 0)
            summary = runner.write_summary(d)
            self.assertEqual(summary["progress"], dict(tasks=2, finished=2, scored=1, cut_off=0, not_started=0))
            self.assertEqual(web._run_row(d)["scored"], 1)
            runner.Recorder(d, cfg).write_status()
            for row in (runner.run_status(d), web._run_row(d)):
                self.assertEqual((row["finished"], row["scored"], row["clean"], row["solved"]), (2, 1, 0, 1))
            self.assertEqual((d / "episodes.jsonl").read_text(), raw)

    def test_zero_penalties_requires_a_win(self):
        scores = runner.summarize([episode("a"), episode("b", 2), episode("c", solved=False)])
        self.assertEqual(scores["primary_metric"], "clean_solve_rate")
        for s in (scores["overall"], scores["by_game"]["pw1"], scores["by_solution_kind"]["press"],
                  scores["by_task_type"]["text-mode task"]):
            self.assertEqual((s["clean"], s["clean_solve_rate"]), (1, 0.3333))
            self.assertEqual((s["solved"], s["solve_rate"]), (2, 0.6667))
            self.assertIsNone(s["first_present_accuracy"])

    def test_archived_summary_without_status(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(web, "ROOT", Path(temp)):
            d = Path(temp) / "old"
            d.mkdir()
            (d / "config.json").write_text("{}")
            (d / "summary.json").write_text(json.dumps({
                "overall": {"episodes": 120, "solved": 116, "clean_solve_rate": 0.8917}}))
            row = web._run_row(d)
            self.assertEqual((row["clean"], row["solved"]), (107, 116))
            (d / "status.json").write_text('{"finished": 3, "solved": 2, "clean": 0}')
            self.assertEqual(web._run_row(d)["clean"], 0)
            (d / "status.json").write_text('{"finished": 3}')
            self.assertIsNone(web._run_row(d)["clean"])

    def test_batch_ranks_by_zero_shot_on_each_task_set(self):
        # The clean leader over all tasks differs from both the Game Mode leader
        # and the clean leader on the common tasks.
        with tempfile.TemporaryDirectory() as tmp, patch.object(runner, "ROOT", Path(tmp)):
            ids = ["a", "b", "c", "d", "e", "f", "g"]
            batch = {"batch_id": "example", "settings": {"max_penalties": 5, "max_actions": 40},
                     "order": "natural", "task_ids": ids, "runs": [], "checks": []}
            inputs = {
                "retries": [episode(i, 1) for i in ids],
                "overall": [episode(i, solved=i not in ("b", "c")) for i in ids],
                "common": [episode("a"), episode("b"), episode("c", solved=False)],
                "waiting": [],
            }
            for name, completed in inputs.items():
                d = Path(tmp) / name
                d.mkdir()
                run = {"model": name, "mode": "text", "dir": name}
                batch["runs"].append(run)
                config = dict(run, **batch["settings"], task_ids=ids, run_id="example")
                (d / "config.json").write_text(json.dumps(config))
                (d / "episodes.jsonl").write_text("".join(json.dumps(e) + "\n" for e in completed))
            (Path(tmp) / "common/partial.jsonl").write_text('{"id":"d"}\n')
            (Path(tmp) / "batch.json").write_text(json.dumps(batch))
            s = runner.write_batch_summary(Path(tmp))
            self.assertEqual([r["name"] for r in s["runs"]], ["overall", "common", "retries", "waiting"])
            self.assertEqual(s["common_tasks"], ["a", "b", "c"])
            self.assertEqual(list(s["head_to_head"]), ["common", "overall", "retries"])
            self.assertEqual(s["runs"][1]["progress"]["cut_off"], 1)
            self.assertEqual(s["runs"][1]["overall"]["episodes"], 3)
            report = (Path(tmp) / "summary.md").read_text()
            self.assertEqual(report.count("| 0-shot | Game Mode |"), 2)
            self.assertIn("**0 (0.0%)** | 7 (100.0%)", report)
            self.assertIn("waiting | text | 0/7 | 0 | — | —", report)
            single = (Path(tmp) / "common/summary.md").read_text()
            self.assertIn("| 0-shot | Game Mode |", single)
            self.assertIn("**2 (66.7%)** | 2 (66.7%)", single)
            for name in inputs:
                with (Path(tmp) / name / "episodes.jsonl").open("a") as f:
                    f.write(json.dumps(episode("tt-04-01")) + "\n")
            after = runner.write_batch_summary(Path(tmp))
            self.assertEqual(after["common_tasks"], s["common_tasks"])
            self.assertEqual(after["head_to_head"], s["head_to_head"])


if __name__ == "__main__":
    unittest.main()
