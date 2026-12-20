"""Run the 120 paired text episodes on all three variants via OpenRouter Batch.

Default is an offline plan. See COUNTERFACTUAL.md for the account-level BYOK
prerequisite. There is no synchronous model client in this driver.
"""
import argparse
import fcntl
import getpass
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aabench import runner

# USD per million input, output, cached input, cache write. Recheck before use.
RATES = {
    "openai/gpt-6-luna": (0.05, 0.25, 0.005, 0.0625),
    "openai/gpt-6.1-terra": (0.5, 2.5, 0.025, 0.625),
    "openai/gpt-6.2-sol": (1, 5, 0.05, 1.25),
    "openai/gpt-6.3-astra": (4, 20, 0.20, 5),
}
LONG_THRESHOLD = 272_000
PRICE_FIELDS = ("prompt", "completion", "input_cache_read", "input_cache_write")


def rates_for(model, tokens):
    a, b, c, d = RATES[model]
    if tokens >= LONG_THRESHOLD:
        return 2*a, 1.5*b, 2*c, 2*d
    return a, b, c, d


VARIANTS = ("og", "main", "counterfactual")
CAP = 200.0
MAX_TOKENS = 16000
STATE = runner.ROOT / ".openai-batch"
API = "https://openrouter.ai/api/v1"
TERMINAL = {"completed", "cancelled", "expired", "failed", "canceled"}
ROUTING = {"only": ["openai"], "allow_fallbacks": False}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def log(*parts):
    print(time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()), *parts, flush=True)


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class APIClient:
    def __init__(self, key):
        self.opener = urllib.request.build_opener(NoRedirect)
        self.key = key

    def call(self, path, payload=None):
        require(payload is None or path == "/batches", "Only Batch submissions permitted")
        req = urllib.request.Request(API + path, data=payload, headers={
            "Authorization": "Bearer " + self.key, "Content-Type": "application/json",
            "X-Title": "Ace Attorney Bench", "User-Agent": "AceAttorneyBench/1.0"})
        for attempt in range(8):
            try:
                with self.opener.open(req, timeout=240) as response:
                    return json.load(response)
            except urllib.error.HTTPError as e:
                detail = e.read().decode(errors="replace").replace(self.key, "[redacted]")[:500]
                if payload or e.code not in (408, 429, 500, 502, 503, 504):
                    raise RuntimeError(f"{path} HTTP {e.code}: {detail}") from None
                retry = e.headers.get("Retry-After", "")
            except (OSError, ValueError):
                if payload:
                    raise RuntimeError("Uncertain POST. Inspect batch history before retrying.") from None
                retry = ""
            time.sleep(max(int(retry) if retry.isdigit() else 0, min(300, 15 * 2**attempt)))
        raise RuntimeError(f"GET {path} unavailable. Restart with the same ledger.")

    def prices(self):
        models = {m["id"]: m for m in self.call("/models")["data"]}
        for model in RATES:
            meta = models[model + ":batch"]
            p = meta["pricing"]
            for tier in [p, *p.get("overrides", [])]:
                rates = rates_for(model, tier.get("min_prompt_tokens", 0))
                for name, rate in zip(PRICE_FIELDS, rates):
                    require(float(tier.get(name, p[name]))*1e6 <= rate + 1e-8,
                            f"Price changed: {model}/{name}")
            require({"tools", "reasoning", "tool_choice"} <= set(meta["supported_parameters"]),
                    f"{model} lacks tools or reasoning")
            efforts = (meta.get("reasoning") or {}).get("supported_efforts")
            require(not efforts or "high" in efforts, f"{model} lacks high reasoning")


def reserve(model, body):
    # Upper envelope: byte count + protocol framing, most expensive input
    # rate, full generation budget (reasoning included), possible 5% BYOK fee.
    n = len(encode(body)) + 2048 + 64 * len(body["messages"])
    # Opaque reasoning fields can be large. Crossing the threshold with
    # this byte bound only raises the reservation, never truncates a turn.
    _, output, _, write = rates_for(model, n)
    return (write * n + output * MAX_TOKENS) * 1.05 / 1e6


def charge(model, usage):
    require(usage.get("is_byok") is True, "Missing or false BYOK flag")
    a, b, c, d = RATES[model]
    i, o = usage["prompt_tokens"], usage["completion_tokens"]
    breakdown = usage.get("prompt_tokens_details") or {}
    cached = breakdown.get("cached_tokens") or 0
    written = breakdown.get("cache_write_tokens") or 0
    require(i > 0 and o >= 0 and 0 <= cached <= i and written >= 0, "Unexpected usage")
    estimate = ((i - cached)*a + o*b + cached*c + written*d) / 1e6
    # The API aggregates token totals over the entire batch. Only individual
    # requests at the threshold incur a premium. Old ledger rows have none.
    estimate += usage.get("matrix_long_context_premium_usd", 0)
    upstream = (usage.get("cost_details") or {}).get("upstream_inference_cost") or 0
    return max(estimate, upstream) + (usage.get("cost") or 0)


def long_context_premium(model, usage):
    i = usage.get("prompt_tokens", 0)
    if i < LONG_THRESHOLD:
        return 0.0
    o = usage["completion_tokens"]
    written = (usage.get("prompt_tokens_details") or {}).get("cache_write_tokens") or 0
    a, b, _, d = RATES[model]
    # Conservatively price cached long inputs as uncached for the surcharge.
    return (a*i + 0.5*b*o + d*written) / 1e6


class OneTurn:
    """Deliver one batch result to the normal runner. Pause at the next model call."""
    def __init__(self, model, result):
        self.model, self.result = model, result

    def chat(self, messages, tools):
        if self.result is None:
            raise runner.Stopped()
        r, self.result = self.result, None
        usage = dict(r["usage"], is_byok=True)
        return r["choices"][0], usage


def advance(task, model, previous=None, reply=None):
    if previous:
        require(runner.replay_messages(task, previous["messages"], 5, 40, False) is not None,
                "Saved conversation no longer replays")
    client = OneTurn(model, reply)
    record = runner.run_episode(task, client, resume_from=previous)
    require(client.result is None, "Reply was not consumed")
    if "result" not in record:
        require(record["incomplete"] == "stopped", "Unexpected runner error")
        record["incomplete"] = "awaiting_batch"
    return record


def task_map():
    groups = [runner.order_tasks(runner.load_tasks(mode="text", variant=v), "shuffled", 0)
              for v in VARIANTS]
    ids = [t["id"] for t in groups[0]]
    require(len(set(ids)) == len(ids) == 120 and all([t["id"] for t in g] == ids for g in groups),
            "Expected matching 120-task cohorts")
    return {t["variant"]+"_"+t["id"]: t for triple in zip(*groups) for t in triple}


def body_for(task, record):
    return {"messages": record["messages"], "tools": runner.tools_for(task),
            "tool_choice": "auto", "reasoning": {"effort": "high"}, "max_tokens": MAX_TOKENS}


def payload_for(model, requests):
    return encode({"endpoint": "/v1/chat/completions", "model": model + ":batch",
                   "provider": ROUTING, "requests": requests})


def setup(db, tasks):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS meta (fingerprint TEXT);
    CREATE TABLE IF NOT EXISTS episodes (
        model TEXT, cid TEXT, round INTEGER, record TEXT, done INTEGER, errors INTEGER,
        PRIMARY KEY(model, cid));
    CREATE TABLE IF NOT EXISTS batches (
        id INTEGER PRIMARY KEY, model TEXT, ids TEXT, reserved REAL, bid TEXT UNIQUE,
        paid REAL, usage TEXT, submitted INTEGER);
    """)
    h = hashlib.sha256(encode([tasks, RATES, CAP, MAX_TOKENS, ROUTING]))
    for name in ("runner.py", "env.py", "parse.py"):
        h.update((runner.ROOT / "aabench" / name).read_bytes())
    fingerprint = h.hexdigest()
    row = db.execute("SELECT fingerprint FROM meta").fetchone()
    if row:
        if row[0] == fingerprint:
            return
        require(not db.execute("SELECT 1 FROM batches").fetchone(), "Dataset, pricing or runner changed. Refusing to mix runs.")
        with db:
            db.execute("DELETE FROM meta")
            db.execute("DELETE FROM episodes")
    with db:
        db.execute("INSERT INTO meta VALUES (?)", (fingerprint,))
        for model in RATES:
            for cid, task in tasks.items():
                record = advance(task, model)
                db.execute("INSERT INTO episodes VALUES (?,?,0,?,0,0)", (model, cid, json.dumps(record)))


def totals(db):
    return db.execute("SELECT coalesce(sum(paid),0),coalesce(sum(CASE WHEN paid IS NULL THEN reserved END),0) FROM batches").fetchone()


def select_requests(db, tasks, model, available):
    # Keep the variants interleaved in identical shuffled order. First batch
    # per model is one real task across all three variants, no extra probes.
    first = not db.execute("SELECT 1 FROM batches WHERE model=?", (model,)).fetchone()
    requests, amount, size = [], 0, 0
    for cid, raw in db.execute("SELECT cid,record FROM episodes WHERE model=? AND done=0 ORDER BY round,rowid",
                               (model,)):
        body = body_for(tasks[cid], json.loads(raw))
        extra = reserve(model, body)
        # Split at the packing target. A single larger turn goes on its own.
        encoded_size = len(encode(body))
        if amount + extra > available or (requests and size + encoded_size > 16_000_000):
            break
        requests.append({"custom_id": cid, "body": body})
        size += encoded_size
        amount += extra
        if first and len(requests) == 3:
            break
    return requests, amount


def submit(db, tasks, api, model):
    paid, reserved = totals(db)
    requests, amount = select_requests(db, tasks, model, CAP - paid - reserved)
    if not requests:
        return False
    payload = payload_for(model, requests)
    ids = json.dumps([r["custom_id"] for r in requests])
    # Commit the reservation BEFORE the POST. Uncertain submissions must never
    # be retried automatically, even after a crash.
    with db:
        n = db.execute("INSERT INTO batches(model,ids,reserved,submitted) VALUES(?,?,?,?)",
                       (model, ids, amount, int(time.time()))).lastrowid
    reply = api.call("/batches", payload)
    bid = reply["id"]
    require(isinstance(bid, str) and bid, "No batch ID")
    with db:
        db.execute("UPDATE batches SET bid=? WHERE id=?", (bid, n))
    log("Submitted", model, bid, len(requests), f"reserved ${amount:.3f}")
    return True


def collect(db, tasks, model, bid, ids, batch):
    usage = batch.get("usage") or {}
    status = batch.get("status")
    require(status in ("completed", "expired"), f"{bid}: {status} {str(batch.get('error'))[:500]}")
    require(str(batch.get("provider")).lower() == "openai", f"{bid}: provider not verified")
    require(usage.get("is_byok") is True, "Missing or false BYOK flag")
    rows = {r["custom_id"]: r for r in batch.get("results") or []}
    require(set(rows) == set(ids) and len(rows) == len(ids) == len(batch["results"]),
            f"{bid}: incomplete batch results")
    require(db.execute("SELECT 1 FROM batches WHERE bid=? AND model=? AND paid IS NULL", (bid, model)).fetchone(),
            f"{bid}: no pending batch")
    expired = []
    if status == "expired":
        # OpenRouter can return charged, usable completions alongside requests
        # that never ran. Only explicit expiration errors can repeat a turn.
        counts = batch.get("request_counts") or {}
        expired = [cid for cid, row in rows.items() if not row.get("response")
                   and (row.get("error") or {}).get("type") == "batch_expired"]
        require(counts.get("total") == len(ids) and counts.get("failed") == len(expired)
                and counts.get("completed") == len(ids) - len(expired),
                f"{bid}: ambiguous expired batch")
        usage = dict(usage, matrix_expired_ids=expired)
    failures = []
    premium = 0.0
    with db:
        for cid in ids:
            if cid in expired:
                continue
            item = rows[cid]
            resp = item.get("response") or {}
            result = resp.get("body") or {}
            u = result.get("usage") or {}
            premium += long_context_premium(model, u)
            if resp.get("status_code", 200) != 200 or not result.get("choices") or item.get("error"):
                require(status != "expired", f"{bid}: missing completion for {cid}")
                failures.append(str(item.get("error") or result.get("error"))[:300])
                db.execute("UPDATE episodes SET errors=errors+1 WHERE model=? AND cid=?", (model, cid))
                continue
            require(u.get("is_byok", True) is True and "prompt_tokens" in u, f"{bid}: invalid item usage")
            require(str(result.get("provider") or "OpenAI").lower() == "openai", "Unexpected provider")
            raw, done = db.execute("SELECT record,done FROM episodes WHERE model=? AND cid=?", (model, cid)).fetchone()
            require(not done, "Already scored")
            rec = advance(tasks[cid], model, json.loads(raw), result)
            db.execute("UPDATE episodes SET round=round+1,record=?,done=?,errors=0 WHERE model=? AND cid=?",
                       (json.dumps(rec), int("result" in rec), model, cid))
        if premium:
            usage = dict(usage, matrix_long_context_premium_usd=premium)
        paid = charge(model, usage)
        db.execute("UPDATE batches SET paid=?,usage=? WHERE bid=? AND paid IS NULL", (paid, json.dumps(usage), bid))
    log("Collected", model, bid, len(ids), "BYOK", f"${paid:.5f}", "errors", len(failures))
    if expired:
        log("Expired before execution", len(expired), "retained for retry")
    if failures:
        log("First item failure", failures[0])
    require(len(failures) < len(ids), "All items failed. Stop for review.")


def export(db, tasks):
    paid, reserved = totals(db)
    summary = {"cap": CAP, "accounted_usd": round(paid, 8), "reserved_usd": round(reserved, 8), "runs": []}
    stamp = db.execute("SELECT min(submitted) FROM batches").fetchone()[0]
    if not stamp:
        return
    for model in RATES:
        records = [json.loads(row[0]) for row in db.execute("SELECT record FROM episodes WHERE model=? ORDER BY rowid", (model,))]
        for variant in VARIANTS:
            run = [r for r in records if r["variant"] == variant]
            dest = runner.RESULTS / runner._slug(model) / f"{time.strftime('%Y%m%d-%H%M%S', time.gmtime(stamp))}-{variant}"
            dest.mkdir(parents=True, exist_ok=True)
            cfg = dict(model=model, variant=variant, mode="text", max_penalties=5, max_actions=40, max_tokens=MAX_TOKENS,
                       temperature=None, reasoning_effort="high", via=model+":batch", require_byok=True, driver="openai_matrix",
                       order="shuffled", seed=0, run_id=dest.name, env_version=runner.ENV_VERSION,
                       created=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(stamp)), skipped=[],
                       task_ids=[r["id"] for r in run], batch=None)
            runner._write(dest / "config.json", json.dumps(cfg, indent=1))
            for done, file in ((True, "episodes.jsonl"), (False, "partial.jsonl")):
                runner._write(dest / file, "".join(json.dumps(r, ensure_ascii=False)+"\n" for r in run
                                                  if ("result" in r) == done and (done or r["turns"])))
            s = runner.write_summary(dest)
            summary["runs"].append({"model": model, "variant": variant, "dir": str(dest.relative_to(runner.ROOT)),
                                    **s["progress"], **s["overall"]})
    summary["batches"] = [dict(model=m, id=b, requests=len(json.loads(ids)), usd=p, usage=json.loads(u) if u else None)
                          for m,b,ids,p,u in db.execute("SELECT model,bid,ids,paid,usage FROM batches ORDER BY id")]
    runner._write(STATE / "progress.json", json.dumps(summary, indent=2))
    log("Finished", sum(x["finished"] for x in summary["runs"]), "/ 1440",
        f"accounted ${paid:.3f}, pending reserve ${reserved:.3f}")


def drive(db, tasks, api, poll):
    last_check = 0
    while True:
        require(not db.execute("SELECT 1 FROM batches WHERE bid IS NULL").fetchone(), "Uncertain prior submission")
        pending = db.execute("SELECT model,bid,ids FROM batches WHERE paid IS NULL").fetchall()
        changed = False
        for model, bid, ids in pending:
            batch = api.call("/batches/" + bid)
            if batch["status"] in TERMINAL:
                collect(db, tasks, model, bid, json.loads(ids), batch)
                changed = True
        active = {r[0] for r in db.execute("SELECT model FROM batches WHERE paid IS NULL")}
        todo = {r[0] for r in db.execute("SELECT DISTINCT model FROM episodes WHERE done=0")}
        require(not db.execute("SELECT 1 FROM episodes WHERE errors>=3").fetchone(), "Repeated item errors")
        if not todo or (STATE / "STOP").exists():
            export(db, tasks)
            log("Paused" if todo else "Complete")
            return
        if time.time() - last_check > 3600:
            api.prices()
            last_check = time.time()
        for model in RATES:
            if model in todo - active and submit(db, tasks, api, model):
                active.add(model)
                changed = True
        if changed:
            export(db, tasks)
        if not active:
            log("Budget limit. No further batch fits.")
            return
        time.sleep(poll)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--execute", action="store_true")
    cli.add_argument("--confirmed-exclusive", action="store_true",
                     help="Operator verified that the OpenAI BYOK account blocks shared capacity on every model")
    cli.add_argument("--poll", type=int, default=75)
    args = cli.parse_args()
    os.umask(0o077)
    STATE.mkdir(exist_ok=True)
    with (STATE/"lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        tasks = task_map()
        db = sqlite3.connect(STATE/"ledger.sqlite")
        setup(db, tasks)
        if not args.execute:
            for model in RATES:
                pending = select_requests(db, tasks, model, CAP)[0]
                print(model, "pending sample", len(pending), "batch bytes", len(payload_for(model, pending)))
            print("Accounted and reserved USD:", totals(db))
            export(db, tasks)
            return
        require(args.confirmed_exclusive, "Verify exclusive OpenAI BYOK coverage in the workspace first")
        require(args.poll >= 15, "Minimum polling interval 15 seconds")
        key = os.environ.get("OPENROUTER_API_KEY") or getpass.getpass("OpenRouter authentication: ")
        require(bool(key.strip()), "No key")
        drive(db, tasks, APIClient(key.strip()), args.poll)


if __name__ == "__main__":
    main()
