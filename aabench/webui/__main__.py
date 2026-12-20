"""Local web UI for Ace Attorney Bench: start runs (one model or several at once), watch any of
them live, or replay past runs.

    python -m aabench.webui [--port 8765] [--open]

Serves on 127.0.0.1 only. The OpenRouter key stays on the server (read from .env). Live views
read each run's own files (status.json, events.jsonl), so runs started from the command line
show up too, and runs keep their results if this server stops.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import threading
import time
import urllib.parse
import webbrowser
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .. import runner
from ..games import GAMES

ROOT = runner.ROOT
STATIC = Path(__file__).resolve().parent / "static"
MEDIA_ROOT = (ROOT / "data" / "images").resolve()


class Jobs:
    """Runs started from this page. Each runs in a thread here and writes its own files."""

    def __init__(self):
        self.lock = threading.Lock()
        self.threads: list[threading.Thread] = []

    def _spawn(self, fn, **kw) -> None:
        def work():
            try:
                fn(**kw)
            except BaseException as e:  # shown in the server log; the run's status.json has the details
                print(f"Run failed: {type(e).__name__}: {e}", flush=True)
        th = threading.Thread(target=work, daemon=True)
        with self.lock:
            self.threads = [t for t in self.threads if t.is_alive()] + [th]
        th.start()

    def start(self, p: dict) -> tuple[str | None, dict]:
        from ..models import check_many
        models = [m.strip() for m in (p.get("models") or []) if m and m.strip()]
        if not models and (p.get("model") or "").strip():
            models = [p["model"].strip()]
        if not models:
            return "Add at least one model.", {}
        models = list(dict.fromkeys(models))
        tasks = select_tasks(p)
        if not tasks:
            return "No tasks match that selection.", {}
        mode = p.get("mode") or "auto"
        try:
            key = runner.load_api_key()
        except SystemExit as e:
            return str(e), {}
        rows = check_many(models, key, mode, do_probe=False)  # quick: OpenRouter's listing only
        bad = [r for r in rows if not r["ok"]]
        if bad:
            return "; ".join(f"{r['model']}: {r['problem']}" for r in bad), {}
        order = p.get("order") or ("shuffled" if len(models) > 1 else "natural")
        self._spawn(runner.run_batch, models=models, tasks=tasks, mode=mode,
                    concurrency=int(p.get("concurrency") or 1), max_penalties=int(p.get("max_penalties") or 5),
                    max_actions=int(p.get("max_actions") or 40), temperature=_float(p.get("temperature")),
                    max_tokens=int(p.get("max_tokens") or 16000), reasoning_effort=p.get("reasoning_effort") or None,
                    probe=True, wait_for_quota=bool(p.get("wait_for_quota")), sequential=bool(p.get("sequential")), order=order,
                    seed=int(p.get("seed") or 0), quiet=True)
        return None, {"models": [{"model": r["model"], "mode": r["mode"]} for r in rows], "tasks": len(tasks)}

    def resume(self, rel: str) -> str | None:
        d = _results_dir(rel)
        if (d / "batch.json").exists():
            batch = json.loads((d / "batch.json").read_text())
            busy = [r["model"] for r in batch["runs"] if runner.run_status(ROOT / r["dir"]).get("state") in ("running", "queued")]
            if busy:
                return f"Still running: {', '.join(busy)}"
            self._spawn(runner.run_batch, resume=d, quiet=True,
                        concurrency=batch["settings"].get("concurrency", 1))
            return None
        if runner.run_status(d).get("state") == "running":
            return "That run is still going."
        self._spawn(runner.run, resume=d, quiet=True)
        return None


JOBS = Jobs()


def _float(v):
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def select_tasks(p: dict) -> list[dict]:
    ids = [x.strip() for x in str(p.get("ids") or "").replace(",", " ").split() if x.strip()]
    games = [p["game"]] if p.get("game") else None
    cases = [p["case"]] if p.get("case") else None
    tasks = runner.load_tasks(ids or None, games, cases)
    if p.get("sample"):
        import random
        tasks = random.Random(int(p.get("seed") or 0)).sample(tasks, min(int(p["sample"]), len(tasks)))
    if p.get("limit"):
        tasks = tasks[:int(p["limit"])]
    return tasks


def meta() -> dict:
    tasks = runner.load_tasks()
    cases = {}
    for t in tasks:
        c = cases.setdefault((t["game"], t["case"]), {"game": t["game"], "case": t["case"], "index": t["case_index"],
                                                      "text": 0, "multimodal": 0})
        for m in t["modes"]:
            c[m] += 1
    return {"games": [{"id": g.id, "title": g.title} for g in GAMES],
            "cases": sorted(cases.values(), key=lambda c: ([g.id for g in GAMES].index(c["game"]), c["index"])),
            "tasks": [{"id": t["id"], "game": t["game"], "case": t["case"], "title": t["title"], "modes": t["modes"]}
                      for t in tasks],
            "default_model": runner.DEFAULT_MODEL, "has_key": _has_key()}


def _has_key() -> bool:
    try:
        runner.load_api_key()
        return True
    except SystemExit:
        return False


def models() -> list:
    """OpenRouter models with tool calling; `vision` is the mode the benchmark picks in auto mode
    (the hand-set table in aabench/models.py, else OpenRouter's listing)."""
    from ..models import MULTIMODAL, openrouter_models, takes_images
    out = []
    for m in openrouter_models().values():
        if "tools" not in (m.get("supported_parameters") or []):
            continue  # the benchmark needs tool calling
        out.append({"id": m["id"], "name": m.get("name", m["id"]), "vision": takes_images(m["id"]),
                    "handset": m["id"] in MULTIMODAL, "free": m["id"].endswith(":free")})
    return sorted(out, key=lambda m: m["id"])


def _run_dirs() -> list[Path]:
    return [p.parent for p in runner.RESULTS.glob("*/*/config.json") if p.parent.parent.name != "batches"]


def _run_row(d: Path) -> dict:
    cfg = json.loads((d / "config.json").read_text())
    st = runner.display_status(d, cfg)
    summ = {}
    if (d / "summary.json").exists():
        try:
            summ = json.loads((d / "summary.json").read_text())
        except ValueError:
            pass
    overall = st.get("overall", summ.get("overall")) or {}
    progress = summ.get("progress") or {}
    finished = st.get("finished", progress.get("finished", overall.get("episodes", 0)))
    mode = cfg.get("mode") or ("multimodal" if cfg.get("vision") else "text")
    # A running batch can have a summary from an earlier checkpoint.
    current = overall if "overall" in st or finished == progress.get("finished", overall.get("episodes")) else {}
    scored = st.get("scored", progress.get("scored", finished))
    return {"dir": str(d.relative_to(ROOT)), "model": cfg.get("model"), "run_id": cfg.get("run_id"),
            "mode": mode, "batch": cfg.get("batch"), "scored": scored,
            "tasks": st.get("tasks", len(cfg.get("task_ids", []))), "finished": finished,
            "clean": st.get("clean", runner.clean_count(current)), "solved": st.get("solved", current.get("solved")),
            "penalties": st.get("penalties"), "avg_penalties": current.get("avg_penalties"),
            "cut_off": st.get("cut_off", 0),
            "state": st.get("state") or ("finished" if summ else "—"), "note": st.get("note"),
            "in_progress": st.get("in_progress", []), "updated": st.get("updated") or cfg.get("created") or "",
            "overall": overall}


def runs() -> list:
    rows = [_run_row(d) for d in _run_dirs()]
    return sorted(rows, key=lambda r: r["updated"], reverse=True)


def live_runs() -> dict:
    """Runs going now, plus those of the latest batch and any updated in the last 12 hours."""
    rows = runs()
    batches = sorted((p.parent for p in (runner.RESULTS / "batches").glob("*/batch.json")), reverse=True)
    latest = batches[0].name if batches else None
    since = (datetime.now() - timedelta(hours=12)).isoformat(timespec="seconds")
    keep = [r for r in rows if r["state"] in ("running", "queued") or (latest and r["batch"] == latest) or r["updated"] >= since]
    keep.sort(key=lambda r: ({"running": 0, "queued": 1}.get(r["state"], 2), r["batch"] != latest, r["model"] or ""))
    return {"runs": keep, "latest_batch": f"results/batches/{latest}" if latest else None}


def _results_dir(rel: str) -> Path:
    d = (ROOT / rel).resolve()
    if runner.RESULTS.resolve() not in d.parents:
        raise ValueError("bad run directory")
    return d


def episodes(rel: str) -> list:
    d = _results_dir(rel)
    return [{"id": e["id"], "game": e["game"], "case": e["case"], "title": e["title"], "result": e["result"],
             "seconds": e.get("seconds")} for e in runner.finished_episodes(d).values()]


def replay(rel: str, task_id: str) -> list:
    """Re-create a finished episode's events by replaying its tool calls in a fresh environment."""
    d = _results_dir(rel)
    cfg = json.loads((d / "config.json").read_text())
    ep = runner.finished_episodes(d).get(task_id)
    if ep is None:
        raise ValueError("episode not found")
    task = runner.load_tasks(ids=[task_id])[0]
    vision = ep.get("mode") == "multimodal" or bool(ep.get("vision"))
    got = runner.replay_messages(task, ep["messages"], cfg.get("max_penalties", 5), cfg.get("max_actions", 40), vision)
    if got is None:
        raise ValueError("this episode's tool calls don't replay to the logged results")
    env, _, _, start, events = got
    evs = [{"type": "episode_start", "ep": task_id,
            "task": {k: task[k] for k in ("id", "game", "game_title", "case", "title", "witnesses")},
            "mode": "multimodal" if vision else "text", "prompt": ep["messages"][1]["content"], "state": start}]
    evs += [dict(type=kind, ep=task_id, **data) for kind, data in events]
    evs.append({"type": "episode_end", "ep": task_id, "result": ep["result"], "error": None, "state": env.snapshot()})
    return evs


def stop(body: dict) -> int:
    """Ask runs to stop (they finish their current model call; cut-off episodes can be resumed)."""
    n = 0
    targets = []
    if body.get("all"):
        targets = [ROOT / r["dir"] for r in runs() if r["state"] == "running"]
    elif body.get("dir"):
        targets = [_results_dir(body["dir"])]
    for d in targets:
        (d / "STOP").touch()
        n += 1
    return n


class Handler(BaseHTTPRequestHandler):
    server_version = "AABench/1.0"

    def log_message(self, fmt, *args):  # keep the terminal quiet
        pass

    def _json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: Path):
        if not path.is_file():
            self.send_error(404)
            return
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
        try:
            if url.path in ("/", "/index.html"):
                return self._file(STATIC / "index.html")
            if url.path.startswith("/static/"):
                p = (STATIC / url.path[len("/static/"):]).resolve()
                if STATIC.resolve() not in p.parents:
                    return self.send_error(403)
                return self._file(p)
            if url.path.startswith("/media/"):
                p = (ROOT / urllib.parse.unquote(url.path[len("/media/"):])).resolve()
                if MEDIA_ROOT not in p.parents:
                    return self.send_error(403)
                return self._file(p)
            if url.path == "/api/meta":
                return self._json(meta())
            if url.path == "/api/models":
                return self._json(models())
            if url.path == "/api/runs":
                return self._json(runs())
            if url.path == "/api/live":
                return self._json(live_runs())
            if url.path == "/api/episodes":
                return self._json(episodes(q["dir"]))
            if url.path == "/api/replay":
                return self._json(replay(q["dir"], q["id"]))
            if url.path == "/api/events":
                return self._events(q["dir"], q.get("session") or "", int(q.get("since") or 0))
            return self.send_error(404)
        except (KeyError, ValueError, IndexError, OSError) as e:
            return self._json({"error": str(e)}, 400)

    def do_POST(self):
        url = urllib.parse.urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
            if url.path == "/api/run":
                err, info = JOBS.start(body)
                return self._json({"error": err} if err else dict(ok=True, **info), 409 if err else 200)
            if url.path == "/api/stop":
                return self._json({"ok": True, "stopping": stop(body)})
            if url.path == "/api/resume":
                err = JOBS.resume(body["dir"])
                return self._json({"error": err} if err else {"ok": True}, 409 if err else 200)
        except (KeyError, ValueError, OSError) as e:
            return self._json({"error": str(e)}, 400)
        return self.send_error(404)

    def _events(self, rel: str, session: str, since: int):
        """Server-sent events: a run's live events (its events.jsonl), from `since` if the page
        already has the start of this session, then new ones as they are written."""
        path = _results_dir(rel) / "events.jsonl"
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        pos, buf, skip_below, first = 0, b"", 0, True
        last_beat = time.time()
        try:
            if not path.exists():
                self._send({"type": "hello", "session": None, "dir": rel})
            while True:
                try:
                    size = path.stat().st_size
                except FileNotFoundError:
                    size = 0
                if size < pos:  # the file was started over: a new session of the run
                    pos, buf = 0, b""
                if size > pos:
                    with open(path, "rb") as f:
                        f.seek(pos)
                        chunk = f.read(size - pos)
                    pos += len(chunk)
                    *lines, buf = (buf + chunk).split(b"\n")
                    for line in lines:
                        try:
                            ev = json.loads(line)
                        except ValueError:
                            continue
                        if ev.get("type") == "session":
                            skip_below = since if ev["session"] == session else 0
                            self._send({"type": "hello", "session": ev["session"], "dir": rel})
                            continue
                        if ev.get("seq", 0) >= skip_below:
                            self._send(ev)
                if first:
                    self._send({"type": "caught_up"})
                    first = False
                if time.time() - last_beat > 15:
                    self.wfile.write(b": keep-alive\n\n")
                    self.wfile.flush()
                    last_beat = time.time()
                time.sleep(0.25)
        except (BrokenPipeError, ConnectionResetError):
            return

    def _send(self, ev: dict):
        self.wfile.write(b"data: " + json.dumps(ev, ensure_ascii=False).encode() + b"\n\n")
        self.wfile.flush()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--open", action="store_true", help="open the page in your browser")
    a = ap.parse_args()
    try:
        server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    except OSError:
        raise SystemExit(f"Port {a.port} is already in use. Is the web UI already running? "
                         f"Open http://127.0.0.1:{a.port}/ or start on another port: PORT=9000 ./start.sh")
    server.daemon_threads = True
    url = f"http://127.0.0.1:{a.port}/"
    print(f"Ace Attorney Bench web UI: {url}  (Ctrl+C to stop)", flush=True)
    if a.open:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
