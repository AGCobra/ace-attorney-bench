"""Continue an aabench run with direct OpenRouter calls pinned to one provider, billed to the account's own
key for that provider (BYOK), with results identical in form to a normal run.

aabench's own runner does everything - prompts, tools, settings, retries, cut-off handling, records,
summaries. The only thing changed is the HTTP call to /chat/completions: each request gets
"provider": {"only": [<provider>], "allow_fallbacks": false}, so OpenRouter can't route it anywhere else,
and each reply is checked: it must come from that provider and say usage.is_byok. The first reply that
doesn't halts the run: nothing more is sent, and STOP is written in the run and batch directories
(the runner stops cleanly; cut-off cross-examinations are saved and resume as usual once STOP is
deleted).

Usage: python3 scripts/byok_driver.py <run dir> <batch dir> --provider together [--concurrency N]

Set the batch up first with `python3 -m aabench run --models <model>... --create-only`, then start one
driver per run. Each run's config.json gets "provider_routing". Resume a stopped driver by starting it
again with the same arguments.
"""
import argparse
import email.message
import io
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from aabench import runner  # noqa: E402

_real_urlopen = urllib.request.urlopen


def log(text):
    print(f"[byok {time.strftime('%H:%M:%S', time.gmtime())}] {text}", file=sys.stderr, flush=True)


class _Response:
    def __init__(self, status, data):
        self.status, self._data = status, data

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class Guard:
    def __init__(self, provider: str, display: str, stop_files):
        self.routing = {"only": [provider], "allow_fallbacks": False}
        self.display = display.lower()  # the provider name replies carry, e.g. "Together"
        self.stop_files, self.halted, self.lock = list(stop_files), None, threading.Lock()
        self.checked = 0

    def _error(self, url, message):
        data = json.dumps({"error": {"message": message, "code": 402}}).encode()
        return urllib.error.HTTPError(url, 402, message, email.message.Message(), io.BytesIO(data))

    def halt(self, reason):
        with self.lock:
            if self.halted:
                return
            self.halted = reason
        log(f"HALTED: {reason}")
        for f in self.stop_files:
            Path(f).touch()

    def urlopen(self, req, *args, **kwargs):
        url = req.full_url if isinstance(req, urllib.request.Request) else req
        if url != runner.OPENROUTER_URL:
            return _real_urlopen(req, *args, **kwargs)
        if self.halted:
            raise self._error(url, self.halted)
        body = json.loads(req.data)
        body["provider"] = self.routing
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=dict(req.header_items()),
                                     method=req.get_method())
        with _real_urlopen(req, *args, **kwargs) as resp:  # HTTP errors pass through to the runner as usual
            status, data = resp.status, resp.read()
        try:
            reply = json.loads(data.decode())
        except ValueError:
            return _Response(status, data)  # the runner retries a reply that isn't JSON
        if isinstance(reply, dict) and reply.get("choices"):
            usage = reply.get("usage") or {}
            prov = str(reply.get("provider") or "")
            if not usage.get("is_byok") or prov.lower() != self.display:
                self.halt(f"a reply was not billed to the account's own {self.display} key "
                          f"(provider {prov!r}, is_byok {usage.get('is_byok')!r}, cost {usage.get('cost')!r}, "
                          f"generation {reply.get('id')!r})")
            else:
                with self.lock:
                    self.checked += 1
                    if self.checked in (1, 10, 100) or self.checked % 1000 == 0:
                        log(f"{self.checked} replies checked: all from {prov}, BYOK")
        return _Response(status, data)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("run_dir")
    p.add_argument("batch_dir")
    p.add_argument("--provider", required=True, help="OpenRouter provider slug, e.g. together")
    p.add_argument("--provider-name", help="the provider name replies carry (default: the slug, any case)")
    p.add_argument("--concurrency", type=int, default=6, help="cross-examinations in flight at once")
    p.add_argument("--keep-going", action="store_true",
                   help="a cross-examination that keeps failing (e.g. the provider rejects its conversation) "
                        "cools down and retries instead of stopping the whole run (the runner's unattended "
                        "mode); stop the run with STOP once everything else has finished")
    a = p.parse_args()
    run_dir = runner.ROOT / a.run_dir
    batch_dir = runner.ROOT / a.batch_dir
    config = json.loads((run_dir / "config.json").read_text())
    guard = Guard(a.provider, a.provider_name or a.provider, (run_dir / "STOP", batch_dir / "STOP"))
    config["provider_routing"] = dict(guard.routing, byok_required=True)
    (run_dir / "config.json").write_text(json.dumps(config, indent=1))
    settings = json.loads((batch_dir / "batch.json").read_text())["settings"]
    runner.QUOTA.wait = settings.get("wait_for_quota", False) or a.keep_going  # as `run --resume <batch>` would
    urllib.request.urlopen = guard.urlopen
    log(f"{config['model']} pinned to {a.provider}, BYOK required, up to {a.concurrency} cross-examinations at once")
    runner.run(resume=a.run_dir, concurrency=a.concurrency, label=config["model"].split("/")[-1] + " ",
               batch_dir=batch_dir)


if __name__ == "__main__":
    main()
