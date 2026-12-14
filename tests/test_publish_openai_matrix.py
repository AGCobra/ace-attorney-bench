"""Verify byte-for-byte publication to a throwaway local Git remote, offline."""
import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from scripts import openai_matrix as m, publish_openai_matrix as p


class PublishTests(unittest.TestCase):
    def test_credentials(self):
        self.assertTrue(p.SECRET.search('{"key": "sk-or-v1-' + "a" * 64 + '"}'))
        self.assertFalse(p.SECRET.search("A"*100 + "sk-" + "a"*90))

    def test_local_publication(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()/"checkout"
            state = root/".openai-batch"
            state.mkdir(parents=True)
            remote = str(root.parent/"local.git")
            with patch.object(m, "STATE", state), patch.object(p, "REMOTE", remote), \
                    patch.object(m.runner, "ROOT", root), patch.object(m.runner, "RESULTS", root/"results"):
                subprocess.run(["git", "init", "-q", "--bare", remote], check=True)
                p.git("init", "-q", "-b", p.BRANCH)
                p.git("config", "user.name", "Test")
                p.git("config", "user.email", "test@example.org")
                p.git("commit", "--allow-empty", "-qm", "Start")
                base = p.git("rev-parse", "HEAD")
                p.git("remote", "add", "origin", remote)
                p.git("push", "origin", "HEAD")
                tasks = {f"{v}_{i}": dict(id=str(i), variant=v) for i in range(120) for v in m.VARIANTS}
                db = sqlite3.connect(":memory:")
                self.addCleanup(db.close)
                with patch.object(m, "advance", return_value={}), patch.object(m.runner, "ROOT", Path(__file__).resolve().parents[1]):
                    m.setup(db, tasks)
                now = int(time.time())
                stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime(now))
                for model in m.RATES:
                    u = dict(is_byok=True, prompt_tokens=360000, completion_tokens=36000)
                    db.execute("INSERT INTO batches VALUES (NULL,?,?,?,?,?,?,?)",
                               (model, json.dumps(list(tasks)), 10, model, m.charge(model, u), json.dumps(u), now))
                    for cid, task in tasks.items():
                        rec = dict(**task, model=model, game="example", solution_kinds=["press"],
                                   turns=1, usage=dict(is_byok=1, prompt_tokens=1000, completion_tokens=100),
                                   mode="text", env_version=m.runner.ENV_VERSION,
                                   messages=[dict(role="assistant", reasoning="test field", reasoning_details=[{"a": 1}])],
                                   result=dict(solved=True, penalties=0, actions=1, status="solved",
                                               first_present_correct=None))
                        db.execute("UPDATE episodes SET done=1, round=1, record=? WHERE model=? AND cid=?",
                                   (json.dumps(rec), model, cid))
                m.export(db, tasks)
                db.execute("UPDATE episodes SET done=0 WHERE rowid=1")
                with self.assertRaisesRegex(RuntimeError, "Unfinished"):
                    p.render(db, tasks, stamp)
                db.execute("UPDATE episodes SET done=1 WHERE rowid=1")
                files = p.render(db, tasks, stamp)
                self.assertEqual(len(files), 63)
                path = next(k for k in files if k.name == "episodes.jsonl")
                original = (root/path).read_bytes()
                self.assertIn(b"test field", original)
                (root/"unrelated").write_text("unrelated")
                p.git("add", "unrelated")
                p.publish(files, base, stamp)
                p.publish(files, base, stamp)
                self.assertEqual(p.git("diff", "--cached", "--name-only"), "unrelated")
                actual = subprocess.check_output(["git", "--git-dir", remote, "show", f"refs/heads/{p.BRANCH}:{path}"])
                self.assertEqual(original, actual)
                self.assertEqual(p.git("rev-parse", "HEAD"), (state/"published").read_text().strip())
