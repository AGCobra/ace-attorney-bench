"""Runs models (via OpenRouter) through the cross-examination tasks and scores them.

A run is one model in one mode, in results/<model>/<run id>/:
  config.json     settings, the mode, the model check and the task order
  episodes.jsonl  one line per finished cross-examination; only these are scored
  partial.jsonl   cross-examinations cut off by an API failure, the daily free-request cap or a stop.
                  Resuming continues each from where it stopped, with the same conversation.
  status.json     progress, for the web UI
  events.jsonl    live events of the latest session, for the web UI
  summary.json, summary.md
A batch runs several models at the same time: one run per model, plus results/batches/<id>/
with batch.json (models, checks, task order, run directories) and a combined summary.
"""

from __future__ import annotations

import base64
import json
import os
import random
import re
import threading
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from .env import ENV_VERSION, CrossExamination

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "benchmark.jsonl"  # the original game text ("og")
DATA_MAIN = ROOT / "data" / "benchmark_main.jsonl"  # the same tasks reworded and renamed (aabench/decontam.py)
VARIANTS = {"main": DATA_MAIN, "og": DATA, "counterfactual": DATA_MAIN}
DEFAULT_VARIANT = "main"
RESULTS = ROOT / "results"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "nvidia/nemotron-3-ultra-550b-a55b:free"

SYSTEM_PROMPT = """\
You are the defense attorney in an Ace Attorney trial. A witness is testifying, and you are \
cross-examining them.

Tools:
- press(statement): press the witness on a statement.
- present(evidence, statement): present a Court Record item (evidence or profile) at a statement. \
When the dialogue asks you to present evidence, leave out the statement.
- inspect(item): look at a Court Record item in detail.
- choose(option): pick one of the options the dialogue offers.

A presentation that doesn't hold up costs a penalty. After {max_penalties} penalties you lose."""

# The main benchmark doesn't say what the game is: no series name, and the series' own words for
# the two main actions are swapped for plain synonyms (press -> probe, present -> show).
SYSTEM_PROMPT_MAIN = """\
You are the defense attorney in a trial. A witness is testifying, and you are cross-examining them.

Tools:
- probe(statement): probe the witness about a statement.
- show(evidence, statement): show the witness a Court Record item (evidence or profile) at a statement. \
When the dialogue asks you to show evidence, leave out the statement.
- inspect(item): look at a Court Record item in detail.
- choose(option): pick one of the options the dialogue offers.

Showing an item that doesn't hold up costs a penalty. After {max_penalties} penalties you lose."""


def _main_tools(tools: list[dict]) -> list[dict]:
    """TOOLS under the main benchmark's names; the environment maps them back."""
    out = json.loads(json.dumps(tools))
    for t in out:
        f = t["function"]
        if f["name"] == "press":
            f.update(name="probe", description="Probe the witness about a statement.")
        elif f["name"] == "present":
            f.update(name="show", description="Show the witness a Court Record item (evidence or profile).")
            f["parameters"]["properties"]["statement"]["description"] = (
                "Statement number. Leave out when the dialogue asks you to show evidence.")
    return out


def tools_for(task: dict) -> list[dict]:
    return TOOLS_MAIN if task.get("variant") in ("main", "counterfactual") else TOOLS


def system_prompt(task: dict, max_penalties: int) -> str:
    prompt = SYSTEM_PROMPT_MAIN if task.get("variant") in ("main", "counterfactual") else SYSTEM_PROMPT
    return prompt.format(max_penalties=max_penalties)

TOOLS = [
    {"type": "function", "function": {
        "name": "press",
        "description": "Press the witness on a statement.",
        "parameters": {"type": "object", "properties": {
            "statement": {"type": "integer", "description": "Statement number."}},
            "required": ["statement"]}}},
    {"type": "function", "function": {
        "name": "present",
        "description": "Present a Court Record item (evidence or profile).",
        "parameters": {"type": "object", "properties": {
            "evidence": {"type": "string", "description": "Name or slot (e.g. E3) of the Court Record item."},
            "statement": {"type": "integer", "description": "Statement number. Leave out when the dialogue "
                                                            "asks you to present evidence."}},
            "required": ["evidence"]}}},
    {"type": "function", "function": {
        "name": "inspect",
        "description": "Look at a Court Record item in detail.",
        "parameters": {"type": "object", "properties": {
            "item": {"type": "string", "description": "Name or slot (e.g. E3) of the Court Record item."}},
            "required": ["item"]}}},
    {"type": "function", "function": {
        "name": "choose",
        "description": "Pick one of the options the dialogue offers.",
        "parameters": {"type": "object", "properties": {
            "option": {"type": "string", "description": "The option's text or number."}},
            "required": ["option"]}}},
]


TOOLS_MAIN = _main_tools(TOOLS)


# ------------------------------------------------------------------------------------- tasks

def load_tasks(ids=None, games=None, cases=None, kinds=None, mode: str | None = None,
               variant: str = DEFAULT_VARIANT) -> list[dict]:
    """Benchmark tasks, optionally only those in `mode` ("text" or "multimodal"). `variant` picks the
    main benchmark (names and wording changed, see aabench/decontam.py) or "og" (the original game
    text). The counterfactual variant compiles new testimony on the main text cohort."""
    path = VARIANTS[variant]
    if not path.exists():
        raise SystemExit(f"{path.relative_to(ROOT)} not found — run `python -m aabench "
                         f"{'decontam' if variant != 'og' else 'build'}` first.")
    tasks = [dict(json.loads(l), variant=variant) for l in path.read_text().splitlines() if l.strip()]
    if variant == "counterfactual":
        from .counterfactual import compile_tasks
        tasks = compile_tasks([t for t in tasks if "text" in t["modes"]])
    if ids:
        want = set(ids)
        tasks = [t for t in tasks if t["id"] in want or any(t["id"].startswith(i + "-") for i in want)]
    if games:
        tasks = [t for t in tasks if t["game"] in set(games)]
    if cases:
        cs = {c.lower() for c in cases}
        tasks = [t for t in tasks if t["case"].lower() in cs]
    if kinds:
        tasks = [t for t in tasks if set(t["solution_kinds"]) & set(kinds)]
    if mode:
        tasks = [t for t in tasks if mode in t["modes"]]
    return tasks


def initial_prompt(task: dict, env: CrossExamination) -> str:
    """Game and case title, then the cross-examination's Court Record and testimony (game text).
    The main benchmark leaves out the game, case and cross-examination titles.

    The wiki's case infobox (defendant, victim, ...) is deliberately not used: it records how the
    case turns out, e.g. a victim's true identity. Who's who comes from the Court Record profiles,
    as they read at this point in the game."""
    if task.get("variant") in ("main", "counterfactual"):
        head = ["## Cross-examination"]
    else:
        head = [f"# {task['game_title']}", f"## Case: {task['case']}", "",
                f"## Cross-examination: {task['title']}" if task["title"] else "## Cross-examination"]
    lines = head + [f"Witness: {', '.join(task['witnesses'])}", "",
             "## Court Record", env.record_text(), "",
             "## Testimony", env.testimony_text(), "",
             env.status_line()]
    return "\n".join(lines)


# ------------------------------------------------------------------------------------- images

def image_views(img: dict) -> list[tuple[str, str]]:
    """[(path, label)]: the whole image, then its full-resolution tiles when it is large, so small
    text stays readable after the model provider downsizes the image."""
    from .legibility import tile_paths
    views = [(img["path"], f"[{img['name']}]")]
    tiles = tile_paths(img["path"])
    for t in tiles:
        views.append((t["path"], f"[{img['name']}: part {t['row']}-{t['col']} of {t['rows']}x{t['cols']}]"))
    return views


def model_image(path: str, max_side: int = 1568) -> Path:
    """The PNG a model is sent for an image: downscaled so its longest side is at most `max_side`
    (made on first use, kept in data/images/model/)."""
    src = ROOT / path
    cache = ROOT / "data" / "images" / "model" / f"{src.parent.name}-{src.stem}-{max_side}.png"
    if not cache.exists():
        from PIL import Image
        cache.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(src) as im:
            im = im.convert("RGBA") if im.mode in ("P", "LA") else im
            im.thumbnail((max_side, max_side))
            im.save(cache, "PNG")
    return cache


def image_data_url(path: str, max_side: int = 1568) -> str:
    """PNG data URL for an image, downscaled so its longest side is at most `max_side`."""
    return "data:image/png;base64," + base64.b64encode(model_image(path, max_side).read_bytes()).decode()


def _strip_images(messages: list[dict], image_paths: dict[int, list[str]]) -> list[dict]:
    """Copy of the conversation with image data replaced by the images' file paths (for logs)."""
    out = []
    for k, m in enumerate(messages):
        if isinstance(m.get("content"), list):
            paths = iter(image_paths.get(k, []))
            parts = [{"type": "image_url", "image_url": {"url": next(paths, "image")}}
                     if p.get("type") == "image_url" else p for p in m["content"]]
            m = dict(m, content=parts)
        out.append(m)
    return out


# --------------------------------------------------------------------------------- OpenRouter

class APIError(RuntimeError):
    pass


class QuotaExhausted(APIError):
    """OpenRouter's daily free-model request limit is used up."""

    def __init__(self, message: str, reset_at: float | None):
        super().__init__(message)
        self.reset_at = reset_at


class Stopped(APIError):
    """The run was asked to stop while waiting to retry."""


def _when(ts: float | None) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M") if ts else "?"


class Quota:
    """OpenRouter's daily cap on free-model requests. It is per key and shared by every :free
    model, so once any run hits it, every run either stops starting requests or (with `wait`)
    sleeps until the cap resets."""

    def __init__(self):
        self.lock = threading.Lock()
        self.reset_at: float | None = None
        self.wait = False
        self.min_wait = 60  # seconds; guards against a reset time that is already past

    def hit(self, reset_at: float) -> None:
        with self.lock:
            self.reset_at = max(reset_at, self.reset_at or 0, time.time() + self.min_wait)

    def blocked(self) -> bool:
        with self.lock:
            if self.reset_at and time.time() >= self.reset_at:
                self.reset_at = None
            return self.reset_at is not None

    def gate(self, notify=None, cancelled=None) -> None:
        """Called before each request."""
        while self.blocked():
            if not self.wait:
                raise QuotaExhausted(f"OpenRouter's daily free-model request limit is used up "
                                     f"(resets {_when(self.reset_at)})", self.reset_at)
            if notify:
                notify(f"Daily free-model request limit used up; waiting until it resets ({_when(self.reset_at)})")
            for _ in range(300):
                if cancelled and cancelled():
                    raise Stopped("stopped")
                if not self.blocked():
                    break
                time.sleep(1)


QUOTA = Quota()

# After a cross-examination is cut off by API failures: wait FAIL_WAIT * n seconds and try again.
# After 3 in a row the run stops, unless it was started to wait out the daily limit (unattended):
# then it cools down FAIL_COOLDOWN seconds and keeps trying, and only stops after FAIL_GIVE_UP
# seconds of failing without a single finished cross-examination.
FAIL_WAIT, FAIL_COOLDOWN, FAIL_GIVE_UP = 60, 900, 12 * 3600


def _next_utc_midnight() -> float:
    now = datetime.now(timezone.utc)
    return datetime(now.year, now.month, now.day, tzinfo=timezone.utc).timestamp() + 86400


def _rate_limit(body: str, headers) -> tuple[str, float | None]:
    """Classify a 429: ("day", reset time) for the daily free-model cap, ("minute", reset time)
    for the per-minute one, ("other", None) for a provider that is busy."""
    try:
        err = json.loads(body).get("error") or {}
    except (ValueError, AttributeError):
        err = {}
    msg = str(err.get("message") or body) if isinstance(err, dict) else body
    hdrs = ((err.get("metadata") or {}).get("headers") or {}) if isinstance(err, dict) else {}
    raw = hdrs.get("X-RateLimit-Reset") or (headers.get("X-RateLimit-Reset") if headers else None)
    reset = None
    try:
        reset = float(raw) / (1000 if float(raw) > 1e11 else 1) if raw else None
    except (TypeError, ValueError):
        pass
    if re.search(r"(?i)per-day|per day|daily", msg):
        return "day", reset or _next_utc_midnight()
    if re.search(r"(?i)per-min|per min", msg):
        return "minute", reset
    return "other", None


def load_api_key() -> str:
    key = os.environ.get("OPENROUTER_API_KEY")
    env_file = ROOT / ".env"
    if not key and env_file.exists():
        for line in env_file.read_text().splitlines():
            m = re.match(r"\s*OPENROUTER_API_KEY\s*=\s*['\"]?([^'\"\s]+)", line)
            if m:
                key = m.group(1)
    if not key:
        raise SystemExit("Set OPENROUTER_API_KEY (environment or .env file).")
    return key


class OpenRouter:
    def __init__(self, model: str, api_key: str, temperature: float | None = None,
                 max_tokens: int | None = None, reasoning_effort: str | None = None,
                 timeout: int = 600, retries: int = 8):
        self.model, self.api_key = model, api_key
        self.temperature, self.max_tokens, self.reasoning_effort = temperature, max_tokens, reasoning_effort
        self.timeout, self.retries = timeout, retries
        self.notify = None     # optional callback for retry messages
        self.cancelled = None  # optional callback: stop waiting to retry

    def chat(self, messages: list[dict], tools: list[dict]) -> tuple[dict, dict]:
        body = {"model": self.model, "messages": messages, "tools": tools, "tool_choice": "auto"}
        if self.temperature is not None:
            body["temperature"] = self.temperature
        if self.max_tokens:
            body["max_tokens"] = self.max_tokens
        if self.reasoning_effort:
            body["reasoning"] = {"effort": self.reasoning_effort}
        payload = json.dumps(body).encode()
        last, attempt = "", 0
        while attempt < self.retries:
            QUOTA.gate(self.notify, self.cancelled)
            req = urllib.request.Request(OPENROUTER_URL, data=payload, headers={
                "Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json",
                "X-Title": "Ace Attorney Bench"})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.loads(resp.read().decode())
            except urllib.error.HTTPError as e:
                text = e.read().decode(errors="replace")
                last = f"HTTP {e.code}: {text[:800]}"
                if e.code == 429:
                    kind, reset = _rate_limit(text, e.headers)
                    if kind == "day":
                        QUOTA.hit(reset)
                        continue  # the gate raises, or waits for the reset
                    self._sleep(attempt, e.headers.get("Retry-After"), reset)
                    attempt += 1
                    continue
                if e.code in (408, 409, 425, 500, 502, 503, 504):
                    self._sleep(attempt, e.headers.get("Retry-After"))
                    attempt += 1
                    continue
                raise APIError(last)
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                last = f"network error: {e}"
                self._sleep(attempt)
                attempt += 1
                continue
            except ValueError as e:  # a reply that isn't JSON
                last = f"bad response: {e}"
                self._sleep(attempt)
                attempt += 1
                continue
            if "error" in data:
                last = f"API error: {json.dumps(data['error'])[:800]}"
                code = data["error"].get("code") if isinstance(data["error"], dict) else None
                if code == 429:
                    kind, reset = _rate_limit(json.dumps(data), None)
                    if kind == "day":
                        QUOTA.hit(reset)
                        continue
                if code in (408, 429, 500, 502, 503, 504) or code is None:
                    self._sleep(attempt)
                    attempt += 1
                    continue
                raise APIError(last)
            if not data.get("choices"):
                last = f"no choices in response: {json.dumps(data)[:500]}"
                self._sleep(attempt)
                attempt += 1
                continue
            return data["choices"][0], data.get("usage") or {}
        raise APIError(f"gave up after {self.retries} attempts; last error: {last}")

    def _sleep(self, attempt: int, retry_after: str | None = None, reset_at: float | None = None) -> None:
        try:
            wait = float(retry_after) if retry_after else 0
        except ValueError:
            wait = 0
        if reset_at:
            wait = max(wait, min(90, reset_at - time.time()))
        wait = max(wait, min(90, 3 * 2 ** attempt)) + random.random()
        if self.notify:
            self.notify(f"OpenRouter busy or rate-limited; retrying in {wait:.0f}s (attempt {attempt + 1}/{self.retries})")
        end = time.time() + wait
        while time.time() < end:
            if self.cancelled and self.cancelled():
                raise Stopped("stopped")
            time.sleep(min(1, max(0, end - time.time())))


# ------------------------------------------------------------------------------------ episodes

def _apply_call(env: CrossExamination, fn: dict, max_actions: int, vision: bool):
    """Carry out one tool call. Returns (name, args, result text, images inspected)."""
    name = fn.get("name") or ""
    if env.done or env.stats["actions"] >= max_actions:
        return name, None, ("The cross-examination is over." if env.done else "Out of time: action limit reached."), []
    raw = fn.get("arguments")
    try:
        args = raw if isinstance(raw, dict) else json.loads(raw or "{}")
        if not isinstance(args, dict):
            raise ValueError
    except (ValueError, TypeError):
        env.stats["invalid"] += 1
        env.stats["actions"] += 1
        return name, raw, "Invalid action: the tool arguments were not valid JSON.", []
    result = env.act(name, args)
    shown = list(env.inspected)
    if not vision:  # text-only models get the image's description instead
        for img in shown:
            result += f"\n[Image: {img['description']}]"
    return name, args, result, shown


def _model_event(msg: dict) -> dict:
    return {"content": msg.get("content") or "", "reasoning": msg.get("reasoning") or "",
            "tool_calls": [{"name": (c.get("function") or {}).get("name"),
                            "arguments": (c.get("function") or {}).get("arguments")}
                           for c in msg.get("tool_calls") or []]}


def replay_messages(task: dict, logged: list[dict], max_penalties: int, max_actions: int, vision: bool,
                    attach_images: bool = False):
    """Re-create an episode from its logged conversation by replaying the model's tool calls in
    a fresh environment. Returns (env, messages, image_paths, start_state, events), or None when
    the replay doesn't reproduce the logged tool results. With `attach_images`, image file paths
    in the log are turned back into image data, so the conversation can be continued."""
    env = CrossExamination(task, max_penalties=max_penalties)
    env.vision = vision
    start = env.snapshot()
    messages, image_paths, events, queue = [], {}, [], []
    for k, m in enumerate(logged):
        role = m.get("role")
        if isinstance(m.get("content"), list):
            parts, paths = [], []
            for p in m["content"]:
                if p.get("type") == "image_url":
                    path = (p.get("image_url") or {}).get("url", "")
                    paths.append(path)
                    if attach_images:
                        try:
                            p = {"type": "image_url", "image_url": {"url": image_data_url(path)}}
                        except OSError:
                            return None
                parts.append(p)
            image_paths[k] = paths
            m = dict(m, content=parts)
        if role == "assistant":
            if queue:
                return None
            queue = list(m.get("tool_calls") or [])
            events.append(("model", _model_event(m)))
        elif role == "tool":
            if not queue:
                return None
            name, args, result, shown = _apply_call(env, queue.pop(0).get("function") or {}, max_actions, vision)
            if result != m.get("content"):
                return None
            events.append(("action", {"name": name, "args": args, "result": result,
                                      "images": [i["path"] for i in shown], "state": env.snapshot()}))
        messages.append(m)
    if queue or len(messages) < 2:
        return None
    return env, messages, image_paths, start, events


def run_episode(task: dict, client: OpenRouter, max_penalties: int = 5, max_actions: int = 40,
                vision: bool = False, max_nudges: int = 3, on_event=None, cancelled=None,
                resume_from: dict | None = None) -> dict:
    """Play one cross-examination and return its record.

    If it can't finish (API failure, daily request cap, stop), the record has "incomplete" set
    to the reason; passing it back as `resume_from` continues the same conversation from there.
    `on_event(dict)` receives live progress; `cancelled()` returning True stops after the current
    model call."""
    def emit(kind, **data):
        if on_event:
            on_event(dict(type=kind, ep=task["id"], **data))

    mode = "multimodal" if vision else "text"
    restored = None
    if resume_from:
        restored = replay_messages(task, resume_from.get("messages") or [], max_penalties, max_actions, vision,
                                   attach_images=True)
    if restored:
        env, messages, image_paths, start_state, history = restored
        usage = Counter({k: v for k, v in (resume_from.get("usage") or {}).items() if isinstance(v, (int, float))})
        turns, nudges = resume_from.get("turns", 0), resume_from.get("nudges", 0)
        spent, sessions = resume_from.get("seconds", 0.0), resume_from.get("sessions", 1) + 1
    else:
        env = CrossExamination(task, max_penalties=max_penalties)
        env.vision = vision
        messages = [{"role": "system", "content": system_prompt(task, max_penalties)},
                    {"role": "user", "content": initial_prompt(task, env)}]
        image_paths, start_state, history = {}, env.snapshot(), []
        usage, turns, nudges, spent, sessions = Counter(), 0, 0, 0.0, 1

    emit("episode_start", task={k: task[k] for k in ("id", "game", "game_title", "case", "title", "witnesses")},
         mode=mode, prompt=messages[1]["content"], state=start_state)
    for kind, data in history:
        emit(kind, history=True, **data)
    if resume_from:
        emit("log", text=f"Continuing this cross-examination after it was cut off ({resume_from.get('incomplete')})"
             if restored else "Couldn't continue the cut-off attempt exactly, so this cross-examination starts over")

    incomplete = error = None
    started = time.time()
    try:
        while not env.done and env.stats["actions"] < max_actions:
            if cancelled and cancelled():
                incomplete = "stopped"
                break
            emit("thinking")
            choice, u = client.chat(messages, tools_for(task))
            turns += 1
            for k, v in u.items():
                if isinstance(v, (int, float)):
                    usage[k] += v
            msg = choice.get("message") or {}
            calls = msg.get("tool_calls") or []
            out = {"role": "assistant", "content": msg.get("content") or ""}
            if calls:
                out["tool_calls"] = calls
            if msg.get("reasoning"):
                out["reasoning"] = msg["reasoning"]
            if msg.get("reasoning_details"):
                out["reasoning_details"] = msg["reasoning_details"]
            messages.append(out)
            emit("model", **_model_event(out))
            if not calls:
                nudges += 1
                if nudges > max_nudges:
                    break
                messages.append({"role": "user", "content": "[Use a tool.]"})
                continue
            nudges = 0
            images = []
            for call in calls:
                name, args, result, shown = _apply_call(env, call.get("function") or {}, max_actions, vision)
                messages.append({"role": "tool", "tool_call_id": call.get("id", ""), "content": result})
                if vision:
                    images.extend(shown)
                emit("action", name=name, args=args, result=result, images=[i["path"] for i in shown],
                     state=env.snapshot())
            if images:  # images can't go in tool results everywhere, so they follow as a user turn
                parts, paths = [], []
                for img in images:
                    for path, label in image_views(img):
                        parts.append({"type": "text", "text": label})
                        parts.append({"type": "image_url", "image_url": {"url": image_data_url(path)}})
                        paths.append(path)
                image_paths[len(messages)] = paths
                messages.append({"role": "user", "content": parts})
    except QuotaExhausted as e:
        incomplete, error = "quota", str(e)
    except Stopped:
        incomplete = "stopped"
    except APIError as e:
        incomplete, error = "api_error", str(e)
    spent += time.time() - started
    record = {
        "id": task["id"], "game": task["game"], "case": task["case"], "title": task["title"],
        "solution_kinds": task["solution_kinds"], "model": client.model, "mode": mode,
        "variant": task.get("variant", "og"),
        "image_answer": "image_answer" in task["gimmicks"], "turns": turns, "usage": dict(usage),
        "seconds": round(spent, 1), "sessions": sessions, "env_version": ENV_VERSION,
    }
    if incomplete:
        record.update(incomplete=incomplete, error=error, nudges=nudges, progress=env.result(),
                      messages=_strip_images(messages, image_paths))
        emit("episode_paused", reason=incomplete, error=error, state=env.snapshot())
        return record
    res = env.result()
    if res["status"] == "playing":
        res["status"] = "no_tool_calls" if nudges > max_nudges else "out_of_actions"
    record.update(result=res, error=None, messages=_strip_images(messages, image_paths))
    emit("episode_end", result=res, error=None, state=env.snapshot())
    return record


# --------------------------------------------------------------------------------------- runs

def summarize(episodes: list[dict]) -> dict:
    def block(eps):
        n = len(eps)
        if not n:
            return {}
        solved = [e for e in eps if e["result"]["solved"]]
        presenting = [e for e in eps if e["result"]["first_present_correct"] is not None]
        return {
            "episodes": n,
            "solved": len(solved),
            "solve_rate": round(len(solved) / n, 4),
            "clean_solve_rate": round(sum(e["result"]["penalties"] == 0 for e in solved) / n, 4),
            "avg_penalties": round(sum(e["result"]["penalties"] for e in eps) / n, 3),
            "avg_actions": round(sum(e["result"]["actions"] for e in eps) / n, 2),
            "first_present_accuracy": round(sum(e["result"]["first_present_correct"] for e in presenting)
                                            / len(presenting), 4) if presenting else None,
            "statuses": dict(Counter(e["result"]["status"] for e in eps)),
        }
    by_game, by_kind, by_answer = defaultdict(list), defaultdict(list), defaultdict(list)
    for e in episodes:
        by_game[e["game"]].append(e)
        by_kind["+".join(e["solution_kinds"])].append(e)
        by_answer["image answer" if e.get("image_answer") else "text-mode task"].append(e)
    tokens = Counter()
    for e in episodes:
        for k, v in e.get("usage", {}).items():
            if isinstance(v, (int, float)):
                tokens[k] += v
    return {"overall": block(episodes), "by_game": {g: block(v) for g, v in by_game.items()},
            "by_solution_kind": {k: block(v) for k, v in by_kind.items()},
            "by_task_type": {k: block(v) for k, v in by_answer.items()}, "usage": dict(tokens)}


def run_variant(config: dict) -> str:
    """The benchmark variant of a run or batch; runs from before there were two are "og"."""
    return config.get("variant", "og")


def variant_label(config: dict) -> str:
    if run_variant(config) == "counterfactual":
        return "counterfactual benchmark (alternate testimony and solutions)"
    return ("main benchmark (renamed and reworded, no game or case titles)" if run_variant(config) == "main"
            else "OG benchmark (original game text)")





def summary_markdown(summary: dict, config: dict) -> str:
    o = summary["overall"]
    p = summary.get("progress") or {}
    lines = [f"# Ace Attorney Bench — {config['model']}", "",
             f"Run `{config['run_id']}` · **{variant_label(config)}**"
             f" · **{config['mode']} mode**"
             f" ({'images shown' if config['mode'] == 'multimodal' else 'images described in text'})"
             f" · max penalties {config['max_penalties']}"
             f" · max actions {config['max_actions']}"
             f" · environment v{config.get('env_version', 1)}", ""]
    if len(summary.get("env_versions") or {}) > 1:
        lines += [f"**Mixed environment versions** among finished episodes: {summary['env_versions']}.", ""]
    if p and p["finished"] < p["tasks"]:
        lines += [f"**Partial run: {p['finished']} of {p['tasks']} tasks finished.** "
                  f"{p['cut_off']} cut off and {p['not_started']} not started yet; resume the run to continue "
                  f"(cut-off cross-examinations continue from where they stopped). Only finished tasks are scored.", ""]
    lines += ["| Split | Episodes | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. |",
              "|---|---|---|---|---|---|---|"]

    def row(name, b):
        if not b:
            return
        fpa = "—" if b["first_present_accuracy"] is None else f"{b['first_present_accuracy']:.1%}"
        lines.append(f"| {name} | {b['episodes']} | {b['solved']} | {b['solve_rate']:.1%} | "
                     f"{b['clean_solve_rate']:.1%} | {b['avg_penalties']} | {fpa} |")
    if not o:
        return "\n".join(lines[:-2] + ["No scored episodes yet.", ""])
    row("**Overall**", o)
    for g, b in summary["by_game"].items():
        row(g, b)
    for k, b in summary["by_solution_kind"].items():
        row(f"solution: {k}", b)
    if len(summary.get("by_task_type", {})) > 1:
        for k, b in summary["by_task_type"].items():
            row(k, b)
    return "\n".join(lines) + "\n"


def resolve_mode(model: str, mode: str) -> str:
    """'auto' -> multimodal if the model takes images (hand-set table, else OpenRouter's listing)."""
    from .models import takes_images
    if mode == "auto":
        return "multimodal" if takes_images(model) else "text"
    if mode == "multimodal" and not takes_images(model):
        raise SystemExit(f"{model} doesn't take image input; use --mode text.")
    return mode


def _slug(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", model)


def _new_dir(parent: Path, name: str) -> Path:
    """A new directory parent/name, or parent/name-2, -3, ... if that is taken."""
    parent.mkdir(parents=True, exist_ok=True)
    d, n = parent / name, 2
    while True:
        try:
            d.mkdir()
            return d
        except FileExistsError:
            d, n = parent / f"{name}-{n}", n + 1


def order_tasks(tasks: list[dict], order: str = "natural", seed: int = 0) -> list[dict]:
    """'natural': game order. 'shuffled': a fixed random order (by seed), with the tasks of both
    modes first and the multimodal-only ones after, so models in either mode work through the same
    tasks in the same order and partial runs stay comparable."""
    if order == "natural":
        return list(tasks)
    rng = random.Random(seed)
    both = [t for t in tasks if "text" in t["modes"]]
    rest = [t for t in tasks if "text" not in t["modes"]]
    rng.shuffle(both)
    rng.shuffle(rest)
    return both + rest


def new_run(tasks: list[dict], model: str, mode: str, *, run_id: str | None = None, max_penalties: int = 5,
            max_actions: int = 40, temperature: float | None = None, max_tokens: int | None = 16000,
            reasoning_effort: str | None = None, check: dict | None = None, batch: str | None = None,
            order: str = "natural", seed: int = 0, variant: str = DEFAULT_VARIANT) -> Path:
    """Create a run directory and its config.json; the run itself starts with run(resume=dir)."""
    run_id = run_id or datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = _new_dir(RESULTS / _slug(model), run_id)
    config = {"run_id": out_dir.name, "model": model, "variant": variant, "mode": mode, "max_penalties": max_penalties,
              "max_actions": max_actions, "temperature": temperature, "max_tokens": max_tokens,
              "reasoning_effort": reasoning_effort, "batch": batch, "order": order, "seed": seed,
              "created": datetime.now().isoformat(timespec="seconds"), "check": check, "env_version": ENV_VERSION,
              "task_ids": [t["id"] for t in tasks if mode in t["modes"]],
              "skipped": [t["id"] for t in tasks if mode not in t["modes"]]}
    (out_dir / "config.json").write_text(json.dumps(config, indent=1))
    return out_dir


def _write(path: Path, text: str) -> None:
    """Write a file atomically (several runs can finish and write a batch summary at once)."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text)
    tmp.replace(path)


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass  # a line cut short by a crash
    return out


def finished_episodes(out_dir: Path) -> dict[str, dict]:
    """The scored episodes of a run, by task id."""
    return {e["id"]: e for e in _read_jsonl(out_dir / "episodes.jsonl")
            if "result" in e and not e.get("error") and not e.get("incomplete")}


def migrate_env(out_dir: Path, quiet: bool = False) -> dict:
    """Bring a run recorded under an older environment version up to the current one. Each
    finished episode is replayed in the current environment: if every tool result comes out the
    same, the model saw exactly what it would see now and the episode stays (tagged with the
    current version); otherwise it moves to superseded.jsonl and the task is run again."""
    config = json.loads((out_dir / "config.json").read_text())
    if config.get("env_version", 1) == ENV_VERSION:
        return {}
    by_id = {t["id"]: t for t in load_tasks(ids=config["task_ids"], variant=run_variant(config))}
    keep, moved = [], []
    for e in _read_jsonl(out_dir / "episodes.jsonl"):
        ok = e.get("env_version") == ENV_VERSION
        if not ok and "result" in e and e["id"] in by_id:
            ok = replay_messages(by_id[e["id"]], e["messages"], config["max_penalties"], config["max_actions"],
                                 e.get("mode") == "multimodal") is not None
        if ok:
            keep.append(dict(e, env_version=ENV_VERSION))
        else:
            moved.append(dict(e, superseded=f"recorded under environment version {e.get('env_version', 1)}; "
                                            f"replaying it in version {ENV_VERSION} shows the model different text"))
    if moved:
        with open(out_dir / "superseded.jsonl", "a") as f:
            for e in moved:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
    _write(out_dir / "episodes.jsonl", "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in keep))
    config.setdefault("env_history", []).append({"from": config.get("env_version", 1), "to": ENV_VERSION,
                                                 "when": datetime.now().isoformat(timespec="seconds"),
                                                 "kept": len(keep), "superseded": [e["id"] for e in moved]})
    config["env_version"] = ENV_VERSION
    _write(out_dir / "config.json", json.dumps(config, indent=1))
    if not quiet:
        print(f"{out_dir.relative_to(ROOT)}: environment v{config['env_history'][-1]['from']} → v{ENV_VERSION}: "
              f"{len(keep)} finished episode(s) unchanged, {len(moved)} to run again", flush=True)
    return config["env_history"][-1]


def _host_id() -> str:
    """This machine (and boot), so a status file written on another machine, or before a
    restart, never looks like a live process here (process ids repeat across cloud machines)."""
    import socket
    boot = ""
    try:
        boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        pass
    return f"{socket.gethostname()}:{boot}"


def _alive(pid, host: str | None = None) -> bool:
    if host is not None and host != _host_id():
        return False
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, TypeError, ValueError):
        return False


def run_status(out_dir: Path) -> dict:
    """status.json, with 'interrupted' for a run whose process is gone."""
    try:
        st = json.loads((out_dir / "status.json").read_text())
    except (OSError, ValueError):
        return {}
    if st.get("state") in ("running", "queued") and not _alive(st.get("pid"), st.get("host")):
        st["state"] = "interrupted"
    return st


def _mark_queued(out_dir: Path, note: str) -> None:
    st = run_status(out_dir)
    if not st or st.get("state") == "finished":
        return
    st.update(state="queued", note=note, pid=os.getpid(), host=_host_id(), in_progress=[],
              updated=datetime.now().isoformat(timespec="seconds"))
    _write(out_dir / "status.json", json.dumps(st, indent=1))


_ACTIVE: set[str] = set()
_ACTIVE_LOCK = threading.Lock()


class Recorder:
    """Writes a run's files: episodes, cut-off episodes, live events and status. Thread-safe."""

    def __init__(self, out_dir: Path, config: dict, on_event=None):
        self.dir, self.config, self.forward = out_dir, config, on_event
        self.lock = threading.Lock()
        self.task_ids = config["task_ids"]
        self.done = {i: e["result"] for i, e in finished_episodes(out_dir).items()}
        self.partials: dict[str, dict] = {}
        for e in _read_jsonl(out_dir / "partial.jsonl"):
            self.partials[e["id"]] = e
        self.in_progress: set[str] = set()
        self.state, self.note, self.quota_reset = "running", None, None
        self.session = datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{random.randrange(16 ** 4):04x}"
        self.started = datetime.now().isoformat(timespec="seconds")
        self._records: dict[str, str] = {}
        self.seq = 0
        with open(out_dir / "events.jsonl", "w") as f:  # live events: this session only
            f.write(json.dumps({"type": "session", "session": self.session, "seq": 0, "t": time.time()}) + "\n")
        self.seq = 1

    def event(self, ev: dict) -> None:
        with self.lock:
            ev = dict(ev, seq=self.seq, t=time.time())
            self.seq += 1
            st = ev.get("state")
            if isinstance(st, dict) and "record" in st:  # keep the file small: the Court Record rarely changes
                rec = json.dumps(st["record"], sort_keys=True)
                if self._records.get(ev.get("ep")) == rec:
                    ev["state"] = {k: v for k, v in st.items() if k != "record"}
                self._records[ev.get("ep")] = rec
            with open(self.dir / "events.jsonl", "a") as f:
                f.write(json.dumps(ev, ensure_ascii=False) + "\n")
        if self.forward:
            self.forward(ev)

    def remaining_partial(self) -> list[str]:
        return [i for i in self.partials if i not in self.done]

    def start(self, tid: str) -> None:
        with self.lock:
            self.in_progress.add(tid)
        self.write_status()

    def finish(self, ep: dict) -> None:
        with self.lock:
            with open(self.dir / "episodes.jsonl", "a") as f:
                f.write(json.dumps(ep, ensure_ascii=False) + "\n")
            self.done[ep["id"]] = ep["result"]
            self.in_progress.discard(ep["id"])
            if self.note and self.note.startswith(("Daily free-model request limit", "OpenRouter kept failing")):
                self.note = None
        self.write_status()

    def pause(self, ep: dict) -> None:
        with self.lock:
            with open(self.dir / "partial.jsonl", "a") as f:
                f.write(json.dumps(ep, ensure_ascii=False) + "\n")
            self.partials[ep["id"]] = ep
            self.in_progress.discard(ep["id"])
        self.write_status()

    def write_status(self) -> None:
        with self.lock:
            res = list(self.done.values())
            st = {"model": self.config["model"], "variant": run_variant(self.config), "mode": self.config["mode"],
                  "batch": self.config.get("batch"),
                  "dir": str(self.dir.relative_to(ROOT)), "pid": os.getpid(), "host": _host_id(),
                  "session": self.session,
                  "state": self.state, "note": self.note, "quota_reset": self.quota_reset,
                  "started": self.started, "updated": datetime.now().isoformat(timespec="seconds"),
                  "tasks": len(self.task_ids), "finished": len(res), "solved": sum(r["solved"] for r in res),
                  "clean": sum(r["solved"] and r["penalties"] == 0 for r in res),
                  "penalties": sum(r["penalties"] for r in res),
                  "cut_off": len([i for i in self.partials if i not in self.done and i not in self.in_progress]),
                  "in_progress": sorted(self.in_progress)}
            _write(self.dir / "status.json", json.dumps(st, indent=1))


def run(tasks: list[dict] | None = None, model: str = DEFAULT_MODEL, *, concurrency: int = 1,
        max_penalties: int = 5, max_actions: int = 40, mode: str = "auto", temperature: float | None = None,
        max_tokens: int | None = 16000, reasoning_effort: str | None = None, resume: str | Path | None = None,
        probe: bool = True, quiet: bool = False, label: str = "", on_event=None, cancelled=None,
        batch_dir: Path | None = None) -> Path:
    """Run one model through tasks and write results; or, with `resume`, continue a run directory
    (its own settings and task list are used). The tasks' variant (main or og, from load_tasks)
    is the run's. Returns the run directory."""
    api_key = load_api_key()
    if resume:
        out_dir = Path(resume)
        if not out_dir.is_absolute():
            out_dir = ROOT / out_dir
    else:
        from .models import check, check_table
        variant = _tasks_variant(tasks)
        if variant == "counterfactual":
            if mode == "multimodal":
                raise SystemExit("The counterfactual variant is text-only.")
            mode = "text"
        row = check(model, api_key, mode, probe)
        if not quiet:
            print(check_table([row]), flush=True)
        if not row["ok"]:
            raise SystemExit(f"Can't run {model}: {row['problem']}")
        out_dir = new_run(tasks, model, row["mode"], max_penalties=max_penalties, max_actions=max_actions,
                          temperature=temperature, max_tokens=max_tokens, reasoning_effort=reasoning_effort,
                          check=row, variant=variant)
    config = json.loads((out_dir / "config.json").read_text())
    if config.get("driver") == "openai_matrix":
        raise SystemExit("Use scripts/openai_matrix.py with the existing budget ledger to resume this run.")
    key = str(out_dir.resolve())
    with _ACTIVE_LOCK:
        st = run_status(out_dir)
        if key in _ACTIVE or (st.get("state") == "running" and not (st.get("pid") == os.getpid()
                                                                    and st.get("host") == _host_id())):
            raise SystemExit(f"{out_dir.relative_to(ROOT)} is already running (process {st.get('pid')}).")
        _ACTIVE.add(key)
    try:
        return _run(out_dir, config, concurrency, quiet, label, on_event, cancelled, batch_dir, api_key)
    finally:
        with _ACTIVE_LOCK:
            _ACTIVE.discard(key)


def _tasks_variant(tasks: list[dict]) -> str:
    variants = {t.get("variant", "og") for t in tasks}
    if len(variants) > 1:
        raise SystemExit("These tasks mix the main and OG benchmarks; a run uses one of them.")
    return variants.pop() if variants else DEFAULT_VARIANT


def _run(out_dir, config, concurrency, quiet, label, on_event, cancelled, batch_dir, api_key) -> Path:
    if config.get("env_version", 1) != ENV_VERSION:
        migrate_env(out_dir, quiet)
        config = json.loads((out_dir / "config.json").read_text())
    model = config["model"]
    by_id = {t["id"]: t for t in load_tasks(ids=config["task_ids"], variant=run_variant(config))}
    tasks = [by_id[i] for i in config["task_ids"] if i in by_id]
    (out_dir / "STOP").unlink(missing_ok=True)
    rec = Recorder(out_dir, config, on_event)
    client = OpenRouter(model, api_key, config.get("temperature"), config.get("max_tokens"),
                        config.get("reasoning_effort"))

    def is_cancelled():
        return bool((cancelled and cancelled()) or (out_dir / "STOP").exists()
                    or (batch_dir and (Path(batch_dir) / "STOP").exists()))
    client.cancelled = is_cancelled

    def notify(text):
        rec.event({"type": "log", "text": text})
        if text.startswith("Daily free-model request limit"):
            rec.note = text
            rec.write_status()
    client.notify = notify
    todo = [t for t in tasks if t["id"] not in rec.done]
    stop = threading.Event()  # stop starting episodes: daily cap or an API that keeps failing
    lock = threading.Lock()
    fails = {"n": 0, "error": None, "since": None}
    say = (lambda *a: None) if quiet else (lambda text: print(f"{label}{text}", flush=True))

    def one(t):
        resume_from = rec.partials.get(t["id"])
        while True:
            if stop.is_set() or is_cancelled():
                return
            if QUOTA.blocked() and not QUOTA.wait:
                stop.set()
                rec.quota_reset = QUOTA.reset_at
                return
            rec.start(t["id"])
            ep = run_episode(t, client, config["max_penalties"], config["max_actions"],
                             config["mode"] == "multimodal", on_event=rec.event, cancelled=is_cancelled,
                             resume_from=resume_from)
            if not ep.get("incomplete"):
                rec.finish(ep)
                with lock:
                    fails["n"], fails["since"] = 0, None
                r = ep["result"]
                say(f"[{t['id']}] {'SOLVED' if r['solved'] else r['status'].upper():14} penalties={r['penalties']} "
                    f"actions={r['actions']} ({ep['seconds']}s)")
                return
            rec.pause(ep)
            resume_from = ep
            say(f"[{t['id']}] CUT OFF ({ep['incomplete']}) after {ep['progress']['actions']} actions"
                f"{': ' + ep['error'][:160] if ep.get('error') else ''}")
            if ep["incomplete"] == "quota":
                stop.set()
                rec.quota_reset = QUOTA.reset_at
                return
            if ep["incomplete"] == "stopped":
                return
            with lock:  # api_error: wait and try again; stop this model if it keeps failing
                fails["n"] += 1
                fails["error"] = ep["error"]
                fails["since"] = fails["since"] or time.time()
                n = fails["n"]
            if n >= 3:
                if not QUOTA.wait or time.time() - fails["since"] > FAIL_GIVE_UP:
                    stop.set()
                    return
                pause = FAIL_COOLDOWN
                rec.note = f"OpenRouter kept failing; trying again at {_when(time.time() + pause)}"
                rec.write_status()
            else:
                pause = FAIL_WAIT * n
            rec.event({"type": "log", "level": "error", "text": f"API failure; retrying in {pause}s: {ep['error'][:300]}"})
            end = time.time() + pause
            while time.time() < end and not is_cancelled() and not stop.is_set():
                time.sleep(1)

    say(f"Running {len(todo)} task(s) with {model} ({config['mode']} mode) → {out_dir.relative_to(ROOT)}"
        + (f"  [{len(rec.remaining_partial())} cut-off one(s) continue where they stopped]" if rec.remaining_partial() else ""))
    rec.write_status()
    rec.event({"type": "run_start", "config": {k: v for k, v in config.items() if k not in ("task_ids", "check")},
               "dir": str(out_dir.relative_to(ROOT)), "skipped": config.get("skipped", []),
               "tasks": [{k: t[k] for k in ("id", "game", "case", "title")} for t in tasks],
               "finished": {i: r for i, r in rec.done.items()}})
    try:
        with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
            for fut in as_completed([pool.submit(one, t) for t in todo]):
                fut.result()
    except BaseException as e:
        rec.state, rec.note = "crashed", f"{type(e).__name__}: {e}"
        rec.write_status()
        raise
    if rec.note and rec.note.startswith(("Daily free-model request limit", "OpenRouter kept failing")):
        rec.note = None
    if len(rec.done) >= len(tasks):
        rec.state = "finished"
    elif rec.quota_reset or (QUOTA.blocked() and not QUOTA.wait):
        rec.state, rec.quota_reset = "quota", rec.quota_reset or QUOTA.reset_at
        rec.note = f"daily free-model request limit used up (resets {_when(rec.quota_reset)})"
    elif is_cancelled():
        rec.state = "stopped"
    elif fails["n"] >= 3:
        rec.state, rec.note = "failing", f"OpenRouter kept failing: {fails['error'][:300]}"
    else:
        rec.state = "incomplete"
    rec.write_status()
    summary = write_summary(out_dir)
    if config.get("batch") and (RESULTS / "batches" / config["batch"] / "batch.json").exists():
        try:  # keep the batch's combined summary current, also when one run is resumed on its own
            write_batch_summary(RESULTS / "batches" / config["batch"])
        except (OSError, ValueError, KeyError) as e:
            say(f"couldn't update the batch summary: {e}")
    rec.event({"type": "run_end", "dir": str(out_dir.relative_to(ROOT)), "summary": summary, "state": rec.state,
               "note": rec.note, "stopped": rec.state != "finished"})
    say(f"{rec.state.upper()}: {len(rec.done)}/{len(tasks)} finished" + (f" — {rec.note}" if rec.note else ""))
    return out_dir


def write_summary(out_dir: Path) -> dict:
    config = json.loads((out_dir / "config.json").read_text())
    eps = finished_episodes(out_dir)
    summary = summarize(list(eps.values()))
    cut = {e["id"] for e in _read_jsonl(out_dir / "partial.jsonl")} - set(eps)
    total = len(config["task_ids"])
    summary["progress"] = {"tasks": total, "finished": len(eps), "cut_off": len(cut),
                           "not_started": total - len(eps) - len(cut)}
    summary["env_versions"] = dict(Counter(str(e.get("env_version", 1)) for e in eps.values()))
    _write(out_dir / "summary.json", json.dumps(summary, indent=1))
    _write(out_dir / "summary.md", summary_markdown(summary, config))
    return summary


# ------------------------------------------------------------------------------------ batches

def run_batch(models: list[str] | None = None, tasks: list[dict] | None = None, *, mode: str = "auto",
              concurrency: int = 1, max_penalties: int = 5, max_actions: int = 40,
              temperature: float | None = None, max_tokens: int | None = 16000,
              reasoning_effort: str | None = None, probe: bool = True, wait_for_quota: bool | None = None,
              sequential: bool | None = None, order: str = "shuffled", seed: int = 0, quiet: bool = False,
              resume: str | Path | None = None, only: list[str] | None = None, cancelled=None,
              on_created=None, create_only: bool = False) -> Path:
    """Run several models, each in its own mode (from the model check), on the same tasks in the
    same order: all at the same time, or with `sequential` one after another in the order given.
    With `resume`, continue a batch directory; `wait_for_quota` and `sequential` left as None keep
    the batch's earlier choice. `only` picks runs, in that order: a model id (all its runs) or
    "model@mode" (e.g. "google/gemma-4-26b-a4b-it:free@text"). Returns the batch dir."""
    from .models import check_many, check_table, free_requests_left
    api_key = load_api_key()
    free = free_requests_left(api_key)
    if resume:
        batch_dir = Path(resume) if Path(resume).is_absolute() else ROOT / resume
        batch = json.loads((batch_dir / "batch.json").read_text())
    else:
        batch_id = datetime.now().strftime("%Y%m%d-%H%M%S")
        batch_dir = _new_dir(RESULTS / "batches", batch_id)
        batch_id = batch_dir.name
        if not quiet:
            print(f"Checking {len(models)} model(s)" + (" (one test request each)" if probe else "") + " …", flush=True)
        variant = _tasks_variant(tasks)
        if variant == "counterfactual":
            if mode == "multimodal":
                raise SystemExit("The counterfactual variant is text-only.")
            mode = "text"
        rows = check_many(models, api_key, mode, probe)
        table = check_table(rows)
        if not quiet:
            print(table, flush=True)
        ordered = order_tasks(tasks, order, seed)
        settings = {"max_penalties": max_penalties, "max_actions": max_actions, "temperature": temperature,
                    "max_tokens": max_tokens, "reasoning_effort": reasoning_effort, "concurrency": concurrency,
                    "requested_mode": mode, "sequential": bool(sequential), "wait_for_quota": bool(wait_for_quota),
                    "variant": variant}
        runs = []
        for row in rows:
            if row["ok"]:
                d = new_run(ordered, row["model"], row["mode"], run_id=batch_id, batch=batch_id, check=row,
                            order=order, seed=seed, variant=variant, **{k: settings[k] for k in
                                                       ("max_penalties", "max_actions", "temperature",
                                                        "max_tokens", "reasoning_effort")})
                runs.append({"model": row["model"], "variant": variant, "mode": row["mode"],
                             "dir": str(d.relative_to(ROOT))})
        batch = {"batch_id": batch_id, "created": datetime.now().isoformat(timespec="seconds"),
                 "models": models, "settings": settings, "order": order, "seed": seed,
                 "task_ids": [t["id"] for t in ordered], "checks": rows, "runs": runs, "sessions": []}
        (batch_dir / "checks.md").write_text(table + "\n")
        if create_only:  # set up the batch and its runs; start them later with --resume
            (batch_dir / "batch.json").write_text(json.dumps(batch, indent=1))
            return batch_dir
    settings = batch["settings"]
    if sequential is not None:
        settings["sequential"] = sequential
    if wait_for_quota is not None:
        settings["wait_for_quota"] = wait_for_quota
    sequential, QUOTA.wait = settings.get("sequential", False), settings.get("wait_for_quota", False)
    batch.setdefault("sessions", []).append({"started": datetime.now().isoformat(timespec="seconds"),
                                             "pid": os.getpid(), "free_requests": free,
                                             "sequential": sequential, "wait_for_quota": QUOTA.wait})
    (batch_dir / "batch.json").write_text(json.dumps(batch, indent=1))
    (batch_dir / "STOP").unlink(missing_ok=True)
    if on_created:
        on_created(batch_dir)
    runs = batch["runs"]
    if only:
        picked = []
        for sel in only:
            model, _, mode = sel.partition("@")
            hits = [r for r in runs if r["model"] == model and (not mode or r["mode"] == mode) and r not in picked]
            if not hits:
                raise SystemExit(f"No run for {sel!r} in this batch. Runs: "
                                 + ", ".join(f"{r['model']}@{r['mode']}" for r in runs))
            picked += hits
        runs = picked
        batch["sessions"][-1]["only"] = [f"{r['model']}@{r['mode']}" for r in runs]
        (batch_dir / "batch.json").write_text(json.dumps(batch, indent=1))
    if not quiet and free:
        print(f"Free-model requests left today on this key: {free.get('remaining')} of {free.get('limit')}", flush=True)
    labels = {r["dir"]: r["model"].split("/")[-1] + (f" ({r['mode']})" if sum(x["model"] == r["model"] for x in batch["runs"]) > 1 else "")
              for r in batch["runs"]}
    width = max((len(v) for v in labels.values()), default=0)

    def go(r):
        try:
            run(resume=r["dir"], concurrency=batch["settings"].get("concurrency", concurrency), quiet=quiet,
                label=f"{labels[r['dir']]:{width}} ", cancelled=cancelled, batch_dir=batch_dir)
        except BaseException as e:  # one model failing doesn't stop the others
            if not quiet:
                print(f"{r['model']}: run failed: {type(e).__name__}: {e}", flush=True)

    if sequential:
        for k, r in enumerate(runs):
            for later in runs[k + 1:]:
                _mark_queued(ROOT / later["dir"], f"one model at a time: waits for {r['model']} and any before it")
            go(r)
            st = run_status(ROOT / r["dir"]).get("state")
            if (cancelled and cancelled()) or (batch_dir / "STOP").exists() or st in ("stopped", "quota"):
                for later in runs[k + 1:]:  # not going on: don't leave them looking queued
                    d = ROOT / later["dir"]
                    if run_status(d).get("state") == "queued":
                        st2 = run_status(d)
                        st2.update(state="stopped", note=None)
                        _write(d / "status.json", json.dumps(st2, indent=1))
                break
            # "failing" (OpenRouter kept failing for this model): move on; resume the batch later to retry it
    else:
        threads = [threading.Thread(target=go, args=(r,), daemon=True) for r in runs]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
    write_batch_summary(batch_dir)
    if not quiet:
        print((batch_dir / "summary.md").read_text(), flush=True)
    return batch_dir


def write_batch_summary(batch_dir: Path) -> dict:
    batch = json.loads((batch_dir / "batch.json").read_text())
    rows, finished = [], {}
    for r in batch["runs"]:
        d = ROOT / r["dir"]
        eps = finished_episodes(d)
        s = write_summary(d)
        st = run_status(d)
        twin = sum(x["model"] == r["model"] for x in batch["runs"]) > 1
        name = r["model"] + (f" ({r['mode']})" if twin else "")
        finished[r["dir"]] = eps
        rows.append({"model": r["model"], "name": name, "mode": r["mode"], "dir": r["dir"], "state": st.get("state"),
                     "note": st.get("note"), "progress": s["progress"], "overall": s["overall"],
                     "by_game": s["by_game"]})
    started = [r for r in rows if finished[r["dir"]]]
    common = set.intersection(*(set(finished[r["dir"]]) for r in started)) if started else set()
    order = {t: i for i, t in enumerate(batch["task_ids"])}
    common_ids = sorted(common, key=lambda t: order.get(t, 1e9))
    head = {r["dir"]: summarize([finished[r["dir"]][t] for t in common_ids])["overall"] for r in started}
    summary = {"batch_id": batch["batch_id"], "runs": rows, "common_tasks": common_ids,
               "head_to_head": {r["name"]: head[r["dir"]] for r in started}}
    _write(batch_dir / "summary.json", json.dumps(summary, indent=1))

    def pct(b, k):
        return f"{b[k]:.1%}" if b and b.get(k) is not None else "—"
    how = "one at a time, in this order" if batch["settings"].get("sequential") else "at the same time"
    lines = [f"# Ace Attorney Bench — batch {batch['batch_id']}", "",
             f"**{variant_label(batch['settings'])}.** "
             f"{len(batch['runs'])} runs, {how}, each on the same tasks in the same order "
             f"({'game order' if batch['order'] == 'natural' else 'fixed shuffle, seed ' + str(batch['seed'])}"
             f"{'; tasks in both modes first, multimodal-only ones after' if batch['order'] != 'natural' else ''}). "
             f"Max penalties {batch['settings']['max_penalties']}, max actions {batch['settings']['max_actions']}. "
             "Only finished cross-examinations are scored; ones cut off by API failures or the daily "
             "free-request limit are continued when the batch is resumed.", "",
             "## Every finished task", "",
             "| Model | Mode | Finished | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. | State |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: -(r["overall"] or {}).get("solve_rate", -1)):
        o, p = r["overall"] or {}, r["progress"]
        cut = f" (+{p['cut_off']} cut off)" if p["cut_off"] else ""
        lines.append(f"| {r['name']} | {r['mode']} | {p['finished']}/{p['tasks']}{cut} | {o.get('solved', 0)} | "
                     f"{pct(o, 'solve_rate')} | {pct(o, 'clean_solve_rate')} | {o.get('avg_penalties', '—')} | "
                     f"{pct(o, 'first_present_accuracy')} | {r['state'] or '—'} |")
    waiting = [r["name"] for r in rows if not finished[r["dir"]]]
    lines += ["", f"## Head to head: the {len(common_ids)} task(s) every started run finished", ""]
    if waiting:
        lines += [f"Runs with nothing finished yet are left out: {', '.join(waiting)}.", ""]
    if common_ids:
        lines += ["| Model | Mode | Solved | Solve rate | Clean solve rate | Avg penalties |", "|---|---|---|---|---|---|"]
        for r in sorted(started, key=lambda r: -head[r["dir"]].get("solve_rate", -1)):
            h = head[r["dir"]]
            lines.append(f"| {r['name']} | {r['mode']} | {h['solved']}/{h['episodes']} | {pct(h, 'solve_rate')} | "
                         f"{pct(h, 'clean_solve_rate')} | {h['avg_penalties']} |")
        lines += ["", "Tasks: " + ", ".join(common_ids)]
    else:
        lines.append("None yet.")
    notes = [f"- {r['model']}: {r['note']}" for r in rows if r.get("note")]
    if notes:
        lines += ["", "## Notes", ""] + notes
    skipped = [c for c in batch["checks"] if not c["ok"]]
    lines += ["", "## Model checks", "", (batch_dir / "checks.md").read_text().strip()
              if (batch_dir / "checks.md").exists() else ""]
    if skipped:
        lines += ["", "Not run: " + "; ".join(f"{c['model']} ({c['problem']})" for c in skipped)]
    _write(batch_dir / "summary.md", "\n".join(lines) + "\n")
    return summary
