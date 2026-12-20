"""Offline tests for the two scores, including archived runs and partial batches."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aabench import runner
from aabench.webui import __main__ as web


def episode(task_id, penalties=0, solved=True):
    return {
        "id": task_id, "game": "pw1", "solution_kinds": ["press"],
        "result": {"status": "solved" if solved else "lost", "solved": solved,
                   "penalties": penalties, "actions": 4, "first_present_correct": None},
    }


class ScoringTests(unittest.TestCase):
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
            self.assertIn("waiting | text | 0/7 | — | —", report)
            single = (Path(tmp) / "common/summary.md").read_text()
            self.assertIn("| 0-shot | Game Mode |", single)
            self.assertIn("**2 (66.7%)** | 2 (66.7%)", single)


if __name__ == "__main__":
    unittest.main()
