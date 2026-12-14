"""No network, credentials or paid calls. Exercise live routing, accounting and resume paths."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import openai_matrix as m


class MemoryBatch:
    def __init__(self):
        self.posted = []

    def prices(self):
        pass

    def call(self, path, payload=None):
        if payload:
            assert path == "/batches"
            data = json.loads(payload)
            assert data["provider"] == {"only": ["openai"], "allow_fallbacks": False}
            assert data["model"].endswith(":batch")
            for r in data["requests"]:
                assert r["body"]["reasoning"] == {"effort": "high"}
            self.posted.append(data)
            return {"id": str(len(self.posted))}
        data = self.posted[int(path.split("/")[-1])-1]
        results = []
        for req in data["requests"]:
            cid = req["custom_id"]
            calls = [{"id": "c1", "type": "function", "function": {
                "name": "present" if cid.startswith("og_") else "show",
                "arguments": json.dumps({"statement": 3 if cid.startswith("counterfactual_") else 9,
                                         "evidence": "E5" if cid.startswith("counterfactual_") else "E2"})}}]
            if len(req["body"]["messages"]) == 2:
                calls[0]["function"] = {"name": "inspect", "arguments": '{"item":"E1"}'}
            body = {"choices": [{"message": {"tool_calls": calls}}],
                    "usage": {"prompt_tokens": 1000, "completion_tokens": 100}}
            results.append({"custom_id": cid, "response": {"body": body}})
        return {"status": "completed", "provider": "OpenAI", "model": data["model"],
                "usage": {"is_byok": True, "prompt_tokens": 3000, "completion_tokens": 300},
                "results": results[::-1]}


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.tasks = {cid: t for cid, t in m.task_map().items() if t["id"] == "pw1-01-01"}
        m.setup(self.db, self.tasks)
        self.model = next(iter(m.RATES))
        self.api = MemoryBatch()
        self.addCleanup(self.db.close)

    def test_resume(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with patch.object(m, "STATE", root), patch.object(m.runner, "ROOT", root), \
                    patch.object(m.runner, "RESULTS", root/"results"), patch.object(m.time, "sleep"):
                m.submit(self.db, self.tasks, self.api, self.model)
                m.export(self.db, self.tasks)
                m.drive(self.db, self.tasks, self.api, 30)
                progress = json.loads((root/"progress.json").read_text())
                self.assertEqual(len(self.api.posted), 8)
                self.assertEqual(progress["reserved_usd"], 0)
                self.assertGreater(progress["accounted_usd"], 0)
                self.assertEqual(sum(row["solved"] for row in progress["runs"]), 12)
                m.drive(self.db, self.tasks, self.api, 30)
                self.assertEqual(len(self.api.posted), 8)

    def test_routing_and_cap(self):
        self.assertEqual(m.select_requests(self.db, self.tasks, self.model, 0.000001), ([], 0))
        for value in (False, None, "true"):
            with self.assertRaises(RuntimeError):
                m.charge(self.model, {"is_byok": value})
        with self.assertRaises(RuntimeError):
            m.APIClient("dummy").call("/chat/completions", b"{}")
        with patch.object(m, "CAP", 0.50):
            for model in m.RATES:
                m.submit(self.db, self.tasks, self.api, model)
            self.assertLessEqual(sum(m.totals(self.db)), m.CAP)
        batch = self.api.call("/batches/1")
        batch["usage"]["is_byok"] = False
        with self.assertRaises(RuntimeError):
            m.collect(self.db, self.tasks, self.model, "1", list(self.tasks), batch)
        self.assertEqual(m.totals(self.db)[0], 0)
        self.assertGreater(m.totals(self.db)[1], 0)
