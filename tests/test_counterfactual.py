"""Offline checks on the paired text benchmark."""
from collections import Counter
import unittest

from aabench import runner, oracle
from aabench.env import CrossExamination


def trace(task):
    """Convert an oracle path to externally visible actions by position."""
    env = CrossExamination(task)
    path, _ = oracle.solve(task)
    if not path:
        raise AssertionError(task["id"])
    out = []
    for name, args in path:
        args = dict(args)
        if "evidence" in args:
            args["evidence"] = env._item(args["evidence"])["slot"]
        if name == "choose":
            args["option"] = env._labels(env.pending["choices"]).index(args["option"]) + 1
        env.act(name, args)
        out.append((name, args))
    return out


def play(task, path):
    env = CrossExamination(task)
    for name, args in path:
        if task["variant"] != "og":
            name = {"present": "show", "press": "probe"}.get(name, name)
        env.act(name, args)
    return env


class CounterfactualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.og, cls.main, cls.cf = [runner.load_tasks(mode="text", variant=v)
                                    for v in ("og", "main", "counterfactual")]

    def test_matching(self):
        self.assertEqual(len(self.cf), 120)
        for group in self.og, self.main:
            self.assertEqual([t["id"] for t in self.cf], [t["id"] for t in group])
        self.assertEqual(Counter("+".join(t["solution_kinds"]) for t in self.cf),
                         {"present": 67, "press": 16, "present+press": 3, "press_until": 34})
        for m, c in zip(self.main, self.cf):
            with self.subTest(task=c["id"]):
                self.assertEqual(runner.tools_for(m), runner.tools_for(c))
                self.assertEqual(runner.system_prompt(m, 5), runner.system_prompt(c, 5))
                x, y = CrossExamination(m), CrossExamination(c)
                self.assertEqual(x.record_text(), y.record_text())
                self.assertNotEqual(x.testimony_text(), y.testimony_text())
                prompt = runner.initial_prompt(c, y)
                self.assertNotIn(c["resolution"][0]["text"], prompt)
                self.assertNotIn("counterfactual", prompt.lower())

    def test_paired_wins(self):
        for og, main, cf in zip(self.og, self.main, self.cf):
            with self.subTest(task=cf["id"]):
                old_path, new_path = trace(og), trace(cf)
                for base in og, main:
                    self.assertEqual(play(base, old_path).status, "solved")
                self.assertNotEqual(play(cf, old_path).status, "solved")
                self.assertLessEqual(len(new_path), 40)
                won = play(cf, new_path)
                self.assertEqual((won.status, won.penalties), ("solved", 0))
                old = [s for s in main["solutions"] if s.get("item")]
                for s in cf["solutions"]:
                    if s.get("item"):
                        self.assertNotIn(s["item"], [o["item"] for o in old])
                        self.assertNotIn(s["statement"], [o.get("statement") for o in old])
                        for evidence in won.record:
                            env = CrossExamination(cf)
                            if cf["has_hidden_statements"]:
                                env.act(*new_path[0])
                            env.act("show", {"statement": s["statement"], "evidence": evidence["slot"]})
                            correct = evidence["name"] == s["item"]
                            self.assertEqual(env.status == "solved", correct)
                            self.assertEqual(env.penalties, int(not correct))
                    elif s["action"] == "press":
                        probe = ("press", {"statement": s["statement"]})
                        outcomes = [play(cf, [probe, ("choose", {"option": n})]) for n in (1, 2, 3)]
                        self.assertEqual(sum(e.status == "solved" for e in outcomes), 1)
                        self.assertEqual(sum(e.penalties for e in outcomes), 2)
                    else:
                        for i in range(len(new_path)):
                            self.assertFalse(play(cf, new_path[:i]+new_path[i+1:]).done)


if __name__ == "__main__":
    unittest.main()
