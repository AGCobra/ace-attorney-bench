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

    def test_encrypted_history_does_not_stop_queue(self):
        model = self.model
        cid = next(iter(self.tasks))
        raw, = self.db.execute("SELECT record FROM episodes WHERE model=? AND cid=?", (model, cid)).fetchone()
        record = json.loads(raw)
        blob = "x"*300_000
        record["messages"].append({"role": "assistant", "reasoning_details": [{"data": blob}]})
        self.db.execute("UPDATE episodes SET record=? WHERE model=? AND cid=?", (json.dumps(record), model, cid))
        requests, amount = m.select_requests(self.db, self.tasks, model, m.CAP)
        self.assertEqual(len(requests), 3)
        self.assertEqual(requests[0]["body"]["messages"][-1]["reasoning_details"][0]["data"], blob)
        self.assertGreater(amount, 0)
        for model in m.RATES:
            self.assertEqual(m.rates_for(model, m.LONG_THRESHOLD-1), m.RATES[model])
            _, b, _, d = m.RATES[model]
            body = requests[0]["body"]
            n = len(m.encode(body)) + 2048 + 64*len(body["messages"])
            self.assertAlmostEqual(m.reserve(model, body), (2*d*n + 1.5*b*m.MAX_TOKENS)*1.05/1e6)

    def test_long_pricing_per_request(self):
        model = self.model
        m.submit(self.db, self.tasks, self.api, model)
        batch = self.api.call("/batches/1")
        batch["usage"]["prompt_tokens"] = 274000
        batch["results"][0]["response"]["body"]["usage"]["prompt_tokens"] = 272000
        a, b, _, _ = m.RATES[model]
        self.assertAlmostEqual(m.charge(model, batch["usage"]), (274000*a + 300*b)/1e6)
        m.collect(self.db, self.tasks, model, "1", list(self.tasks), batch)
        paid, raw = self.db.execute("SELECT paid, usage FROM batches").fetchone()
        self.assertAlmostEqual(paid, (546000*a + 350*b)/1e6)
        self.assertAlmostEqual(m.charge(model, json.loads(raw)), paid)

    def test_partial_expiry_replays_only_unexecuted_turns(self):
        model = self.model
        m.submit(self.db, self.tasks, self.api, model)
        batch = self.api.call("/batches/1")
        item = batch["results"][0]
        cid = item["custom_id"]
        item.update(response=None, error={"type": "batch_expired"})
        batch.update(status="expired", request_counts={"total": 3, "completed": 2, "failed": 1})
        batch["usage"].update(prompt_tokens=2000, completion_tokens=200)
        def collect():
            m.collect(self.db, self.tasks, model, "1", list(self.tasks), batch)
        batch["usage"]["is_byok"] = False
        with self.assertRaisesRegex(RuntimeError, "BYOK"):
            collect()
        batch["usage"]["is_byok"] = True
        item["error"]["type"] = "unknown"
        with self.assertRaisesRegex(RuntimeError, "ambiguous"):
            collect()
        item["error"]["type"] = "batch_expired"
        collect()
        with self.assertRaisesRegex(RuntimeError, "no pending batch"):
            collect()
        paid, raw = self.db.execute("SELECT paid, usage FROM batches").fetchone()
        self.assertAlmostEqual(paid, m.charge(model, batch["usage"]))
        self.assertEqual(json.loads(raw)["matrix_expired_ids"], [cid])
        pending, _ = m.select_requests(self.db, self.tasks, model, m.CAP)
        self.assertEqual(len(pending), 3)
        before = {r["custom_id"]: r["body"] for r in self.api.posted[0]["requests"]}
        self.assertEqual([r["custom_id"] for r in pending if r["body"] == before[r["custom_id"]]], [cid])
