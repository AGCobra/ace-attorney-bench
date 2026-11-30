"""Continue an aabench run through OpenRouter's Batch API (about half price), with results identical in
form to a normal run.

aabench's own runner does everything - prompts, tools, settings, retries, cut-off handling, records,
summaries. The only thing replaced is the HTTP call to /chat/completions: each request the runner makes
is queued, sent together with the other pending requests as one batch (model '<id>:batch', same request
body minus the "model" key), and the runner gets back that request's response body unchanged, or the
same kind of HTTP error a direct call would have raised (which the runner retries exactly as usual).

Usage: python3 scripts/batch_driver.py <run dir> <batch dir> [--concurrency N] [--window S] [--poll S] [--max-mb MB]

Set the batch up first with `python3 -m aabench run --models <model>... --create-only` (the plain
model id, without ":batch"), then start one driver per run. Each run's config.json gets
"via": "<model>:batch". Resume a stopped driver by starting it again with the same arguments.

With --require-byok, every result must be billed to the account's own provider key (usage.is_byok);
the first batch that isn't halts the driver and writes STOP in the run and batch directories.

Multimodal runs: the Batch API takes images only as public http(s) URLs, not inline data. Publish
the model-size copies the runner sends (data/images/model/*.png, see runner.model_image) somewhere
public, and pass --image-base <URL of that folder>: each image is
then sent as <URL>/<file name> instead of inline, with exactly the same bytes.
"""
import argparse
import email.message
import io
import itertools
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request

from pathlib import Path  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from aabench import runner  # noqa: E402

API = "https://openrouter.ai/api/v1"
TERMINAL = ("completed", "failed", "expired", "cancelled")
_real_urlopen = urllib.request.urlopen


def log(text):
    print(f"[batch {time.strftime('%H:%M:%S', time.gmtime())}] {text}", file=sys.stderr, flush=True)


class _Slot:
    def __init__(self, body):
        self.body, self.event, self.result = body, threading.Event(), None  # result: (status, bytes)


_MODEL_KEY = re.compile(rb'^\{"model": "(?:[^"\\]|\\.)*", ')


def _without_model(body: bytes) -> bytes:
    """The request body (JSON bytes) minus its "model" key, without parsing it (it can be megabytes
    of images)."""
    out, n = _MODEL_KEY.subn(b"{", body, count=1)
    if n:
        return out
    data = json.loads(body)
    data.pop("model", None)
    return json.dumps(data).encode()


class Batcher:
    """Collects the runner's requests and sends them as batches; one background thread does the HTTP."""

    def __init__(self, model, key, window, poll, max_bytes, require_byok=False, stop_files=()):
        self.model, self.key, self.window, self.poll = model + ":batch", key, window, poll
        self.max_bytes = max_bytes  # one POST /batches stays under this; more requests go in more batches
        self.pending, self.inflight, self.polled = [], {}, {}
        self.lock = threading.Lock()
        self.ids = itertools.count(1)
        # require_byok: every result must say it was billed to the account's own provider key. The
        # first one that doesn't halts the driver: nothing more is sent, and the STOP files make the
        # runner stop cleanly (cut-off cross-examinations are saved and resume as usual).
        self.require_byok, self.stop_files, self.halted = require_byok, list(stop_files), None
        threading.Thread(target=self._loop, daemon=True).start()

    def request(self, body: bytes):  # called from the runner's worker threads; blocks until the result is in
        if self.halted:
            return 402, json.dumps({"error": {"message": self.halted, "code": 402}}).encode()
        slot = _Slot(_without_model(body))
        with self.lock:
            self.pending.append((time.time(), slot))
        slot.event.wait()
        return slot.result

    def _halt(self, reason):
        if not self.halted:
            self.halted = reason
            log(f"HALTED: {reason}")
            for f in self.stop_files:
                Path(f).touch()
        with self.lock:
            pending, self.pending = [s for _, s in self.pending], []
        self._fail(pending, 402, reason)

    def _http(self, method, path, body=None):
        if body is not None and not isinstance(body, bytes):
            body = json.dumps(body).encode()
        req = urllib.request.Request(f"{API}{path}", method=method, data=body,
                                     headers={"Authorization": f"Bearer {self.key}",
                                              "Content-Type": "application/json", "X-Title": "Ace Attorney Bench"})
        try:
            with _real_urlopen(req, timeout=600) as r:
                return r.status, json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(errors="replace")[:2000]
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as e:
            return None, f"network error: {e}"

    @staticmethod
    def _fail(slots, status, message):
        data = json.dumps({"error": {"message": message, "code": status}}).encode()
        for s in slots:
            s.result = (status, data)
            s.event.set()

    def _loop(self):
        while True:
            time.sleep(2)
            try:
                self._tick()
            except Exception as e:  # never let the one HTTP thread die: every worker would hang
                log(f"error in batch loop (carrying on): {type(e).__name__}: {e}")

    def _tick(self):
        with self.lock:
            due = bool(self.pending) and time.time() - self.pending[0][0] >= self.window
            batch = [s for _, s in self.pending] if due else []
            if due:
                self.pending = []
        if batch:
            chunk, size = [], 0
            for s in batch:  # split by size: request bodies carry their images
                if chunk and size + len(s.body) > self.max_bytes:
                    self._submit(chunk)
                    chunk, size = [], 0
                chunk.append(s)
                size += len(s.body) + 64
            self._submit(chunk)
        for bid in list(self.inflight):
            if time.time() - self.polled.get(bid, 0) >= self.poll:
                self.polled[bid] = time.time()
                self._check(bid)

    def _submit(self, slots):
        if self.halted:
            self._fail(slots, 402, self.halted)
            return
        items = {f"r{next(self.ids)}": s for s in slots}
        head = json.dumps({"endpoint": "/v1/chat/completions", "model": self.model})[:-1].encode()
        payload = head + b', "requests": [' + b", ".join(  # "requests" must come last
            b'{"custom_id": "' + cid.encode() + b'", "body": ' + s.body + b"}" for cid, s in items.items()) + b"]}"
        status, resp = None, None
        for attempt in range(6):
            status, resp = self._http("POST", "/batches", payload)
            if status in (200, 201, 202) and isinstance(resp, dict) and resp.get("id"):
                self.inflight[resp["id"]] = items
                self.polled[resp["id"]] = time.time()
                for s in items.values():
                    s.body = None  # sent; don't keep megabytes of images around
                log(f"submitted {resp['id']} with {len(items)} request(s), {len(payload) / 1e6:.1f} MB")
                return
            if status == 413 and len(slots) > 1:  # too big for one batch: send it as two
                log(f"submit too large ({len(payload) / 1e6:.1f} MB, {len(slots)} requests); splitting")
                self._submit(slots[:len(slots) // 2])
                self._submit(slots[len(slots) // 2:])
                return
            log(f"submit failed ({status}): {str(resp)[:300]}")
            if status is not None and status not in (408, 409, 425, 429, 500, 502, 503, 504):
                break
            time.sleep(min(300, 10 * 2 ** attempt))
        # as a direct call would: a 4xx the runner treats as final, otherwise a retryable 502
        code = status if status is not None and 400 <= status < 500 and status != 429 else 502
        self._fail(items.values(), code, f"batch submit failed ({status}): {str(resp)[:500]}")

    def _check(self, bid):
        status, b = self._http("GET", f"/batches/{bid}")
        if status in (404, 410):
            self._fail(self.inflight.pop(bid).values(), 502, f"batch {bid} disappeared ({status})")
            return
        if status != 200 or not isinstance(b, dict) or b.get("status") not in TERMINAL:
            return
        items = self.inflight.pop(bid)
        self.polled.pop(bid, None)
        results = {r.get("custom_id"): r for r in b.get("results") or []}
        log(f"{bid} {b['status']}: {b.get('request_counts')}")
        batch_usage = b.get("usage") or {}
        not_byok = 0
        for cid, s in items.items():
            r = results.get(cid) or {}
            resp, err = r.get("response"), r.get("error")
            if resp and isinstance(resp.get("body"), dict) and isinstance(resp["body"].get("usage"), dict):
                # A direct call's usage carries "cost" and "is_byok"; batch items report them only per batch.
                # Copy them back so records match: is_byok is batch-wide, and a BYOK batch costs 0 on
                # OpenRouter, so each request's share of a 0 total is exactly 0 (otherwise left out).
                u = resp["body"]["usage"]
                if batch_usage.get("cost") == 0:
                    u.setdefault("cost", 0)
                if "is_byok" in batch_usage:
                    u.setdefault("is_byok", batch_usage["is_byok"])
                not_byok += not u.get("is_byok")
            elif resp and resp.get("body") is not None:
                not_byok += 1  # no usage to show how it was billed
            if resp and resp.get("body") is not None:
                s.result = (resp.get("status_code") or 200, json.dumps(resp["body"]).encode())
                s.event.set()
            elif err:
                code = err.get("code") if isinstance(err, dict) else None
                code = code if isinstance(code, int) and 400 <= code < 600 else 502
                self._fail([s], code, f"batch item error: {json.dumps(err)[:500]}")
            else:
                self._fail([s], 502, f"batch {bid} {b['status']}, no result: {json.dumps(b.get('error'))[:300]}")
        if self.require_byok and not_byok:
            self._halt(f"batch {bid}: {not_byok} result(s) not billed to the account's own provider key "
                       f"(batch usage: {json.dumps(batch_usage)[:300]}); stopping (--require-byok)")


class _Response:
    def __init__(self, status, data):
        self.status, self._data = status, data

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def use_image_urls(base: str):
    """Send images as links to the published model-size copies instead of inline data."""
    def image_url(path: str, max_side: int = 1568) -> str:
        return f"{base.rstrip('/')}/{runner.model_image(path, max_side).name}"
    runner.image_data_url = image_url


def install(batcher):
    def urlopen(req, *args, **kwargs):
        url = req.full_url if isinstance(req, urllib.request.Request) else req
        if url != runner.OPENROUTER_URL:
            return _real_urlopen(req, *args, **kwargs)
        status, data = batcher.request(req.data)
        if status == 200:
            return _Response(status, data)
        raise urllib.error.HTTPError(url, status, "batch request failed", email.message.Message(), io.BytesIO(data))
    urllib.request.urlopen = urlopen


def main():
    p = argparse.ArgumentParser()
    p.add_argument("run_dir")
    p.add_argument("batch_dir")
    p.add_argument("--concurrency", type=int, default=200, help="cross-examinations in flight at once")
    p.add_argument("--window", type=float, default=20, help="seconds to gather requests before sending a batch")
    p.add_argument("--poll", type=float, default=30, help="seconds between status checks of a batch")
    p.add_argument("--image-base", help="public URL of a copy of data/images/model/ (needed for images)")
    p.add_argument("--max-mb", type=float, default=50, help="largest POST /batches in MB (more requests go "
                                                           "in more batches; image runs need this)")
    p.add_argument("--require-byok", action="store_true",
                   help="stop as soon as a result is not billed to the account's own provider key (BYOK); "
                        "writes STOP in the run and batch directories (delete them to resume)")
    a = p.parse_args()
    run_dir = runner.ROOT / a.run_dir
    batch_dir = runner.ROOT / a.batch_dir
    config = json.loads((run_dir / "config.json").read_text())
    if config.get("via") != config["model"] + ":batch":  # record that this run goes through the batch API
        config["via"] = config["model"] + ":batch"
        (run_dir / "config.json").write_text(json.dumps(config, indent=1))
    settings = json.loads((batch_dir / "batch.json").read_text())["settings"]
    runner.QUOTA.wait = settings.get("wait_for_quota", False)  # as `run --resume <batch>` would set it
    if a.image_base:
        use_image_urls(a.image_base)
        config["image_base"] = a.image_base
        (run_dir / "config.json").write_text(json.dumps(config, indent=1))
    elif config.get("mode") == "multimodal":
        raise SystemExit("A multimodal run needs --image-base: the Batch API rejects inline images.")
    install(Batcher(config["model"], runner.load_api_key(), a.window, a.poll, int(a.max_mb * 1e6),
                    require_byok=a.require_byok, stop_files=(run_dir / "STOP", batch_dir / "STOP")))
    log(f"{config['model']} via {config['model']}:batch, up to {a.concurrency} cross-examinations at once"
        + (", BYOK required" if a.require_byok else ""))
    runner.run(resume=a.run_dir, concurrency=a.concurrency, label=config["model"].split("/")[-1] + " ",
               batch_dir=batch_dir)


if __name__ == "__main__":
    main()
