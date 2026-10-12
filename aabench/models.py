"""Which models take images, and checks that a model can be run on the benchmark.

MULTIMODAL is set by hand and decides the mode in `--mode auto`: multimodal (images shown) for
models marked True, text (images described) otherwise. `check()` compares it with OpenRouter's model
list, and its probe sends the model one request with a tool, plus a small test image for models
marked multimodal, to confirm tool calling and image input work before any task is run.

    python -m aabench check --models MODEL [MODEL ...] [--probe]
"""

from __future__ import annotations

import base64
import io
import json
import random
import threading
import time
import urllib.request

# model id -> takes image input. Unlisted models fall back to OpenRouter's input_modalities.
MULTIMODAL: dict[str, bool] = {
    "nvidia/nemotron-3-ultra-550b-a55b:free": False,
    "nvidia/nemotron-3.5-lightning:free": False,
    "nvidia/nemotron-3-super-120b-a12b:free": False,
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free": True,
    "thinkingmachines/inkling-small:free": True,
    "thinkingmachines/inkling:free": True,
    "poolside/laguna-xs-2.1:free": False,
    "google/gemma-4-31b-it:free": True,
    "google/gemma-4-26b-a4b-it:free": True,
    "dots-studio/dots-3-note-preview:free": True,
}

_LISTING: dict[str, dict] = {}
_LISTING_LOCK = threading.Lock()


def openrouter_models() -> dict[str, dict]:
    """OpenRouter's public model list, by id (fetched once per process)."""
    with _LISTING_LOCK:
        if not _LISTING:
            req = urllib.request.Request("https://openrouter.ai/api/v1/models", headers={"User-Agent": "aabench"})
            with urllib.request.urlopen(req, timeout=60) as r:
                for m in json.load(r)["data"]:
                    _LISTING[m["id"]] = m
    return _LISTING


def api_images(model: str) -> bool | None:
    """Whether OpenRouter lists image input for the model (None: model not listed)."""
    m = openrouter_models().get(model)
    if m is None:
        return None
    return "image" in ((m.get("architecture") or {}).get("input_modalities") or [])


def takes_images(model: str) -> bool:
    """The hand-set value when there is one, else OpenRouter's listing."""
    if model in MULTIMODAL:
        return MULTIMODAL[model]
    return bool(api_images(model))


def key_info(api_key: str) -> dict:
    """The key's limits, including today's free-model request allowance."""
    req = urllib.request.Request("https://openrouter.ai/api/v1/key",
                                 headers={"Authorization": f"Bearer {api_key}", "User-Agent": "aabench"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r).get("data") or {}


def free_requests_left(api_key: str) -> dict | None:
    """{"used", "limit", "remaining"} of today's free-model requests, if OpenRouter reports it."""
    try:
        return key_info(api_key).get("free_model_daily_requests")
    except Exception:
        return None


# ------------------------------------------------------------------------------------- probe

PROBE_TOOL = {"type": "function", "function": {
    "name": "answer", "description": "Give your answer.",
    "parameters": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}}}


def _probe_image(code: str) -> str:
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (480, 200), "white")
    ImageDraw.Draw(im).text((240, 100), code, fill="black", anchor="mm", font=ImageFont.load_default(size=110))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def probe(model: str, api_key: str, image: bool) -> dict:
    """One request with a tool (and a test image showing a 4-digit number, if `image`).
    Not part of the benchmark: it only checks the model is reachable and works this way."""
    from .runner import APIError, OpenRouter, QuotaExhausted
    code = str(random.randint(1000, 9999))
    if image:
        content = [{"type": "text", "text": "What number is written in this image? Answer with the answer tool."},
                   {"type": "image_url", "image_url": {"url": _probe_image(code)}}]
    else:
        content = f"Call the answer tool with the text {code}."
    client = OpenRouter(model, api_key, max_tokens=16000, retries=4)
    try:
        choice, _ = client.chat([{"role": "user", "content": content}], [PROBE_TOOL])
    except QuotaExhausted:
        raise
    except APIError as e:
        # "gave up after N attempts" = only retryable failures (rate limits, outages), not a refusal
        return {"responded": False, "transient": str(e).startswith("gave up after"), "error": str(e)[:400]}
    msg = choice.get("message") or {}
    calls = msg.get("tool_calls") or []
    said = " ".join(str((c.get("function") or {}).get("arguments") or "") for c in calls) or (msg.get("content") or "")
    return {"responded": True, "tool_call": bool(calls), "correct": code in said, "answer": said.strip()[:120]}


# ------------------------------------------------------------------------------------- check

def check(model: str, api_key: str, mode: str = "auto", do_probe: bool = True) -> dict:
    """Is the model usable, and in which mode? Returns a row for the check table:
    ok, mode, listed, tools, api_images, handcoded, agree, probe, problem, notes."""
    m = openrouter_models().get(model)
    row = {"model": model, "listed": m is not None, "handcoded": MULTIMODAL.get(model), "notes": []}
    if m is None:
        return dict(row, ok=False, mode=None, problem="not on OpenRouter's model list")
    row["tools"] = "tools" in (m.get("supported_parameters") or [])
    row["api_images"] = api_images(model)
    row["agree"] = row["handcoded"] is None or row["handcoded"] == row["api_images"]
    if not row["tools"]:
        return dict(row, ok=False, mode=None, problem="OpenRouter doesn't list tool calling for it")
    if not row["agree"]:
        row["notes"].append(f"hand-set multimodal={row['handcoded']} but OpenRouter lists "
                            f"image input={row['api_images']}; using the hand-set value")
    images = takes_images(model)
    if mode == "text":
        images = False
    elif mode == "multimodal" and not images:
        return dict(row, ok=False, mode=None, problem="multimodal mode asked for, but the model doesn't take images")
    if do_probe:
        p = probe(model, api_key, images)
        for wait in (30, 90):  # rate-limited or down for now: try again before judging
            if p["responded"] or not p.get("transient"):
                break
            time.sleep(wait)
            p = probe(model, api_key, images)
        row["probe"] = p
        if not p["responded"] and images and not p.get("transient"):
            # refused: try once without the image, to tell an image the model can't take from a refusal
            p2 = probe(model, api_key, False)
            if p2["responded"]:
                row["probe_text"] = p2
                if mode == "multimodal":
                    return dict(row, ok=False, mode=None, problem="the model rejected the test image")
                row["notes"].append(f"the model rejected the test image ({p['error'][:160]}), so it runs in text mode")
                images, p = False, p2
        if not p["responded"] and p.get("transient"):
            row["notes"].append("couldn't be tested: OpenRouter kept rate-limiting it; running it anyway in the "
                                f"{'multimodal' if images else 'text'} mode from the hand-set table")
            return dict(row, ok=True, mode="multimodal" if images else "text", problem=None)
        if not p["responded"]:
            return dict(row, ok=False, mode=None, problem=f"test request failed: {p.get('error', '')[:200]}")
        if not p["tool_call"]:
            row["notes"].append("answered the test request without calling the tool")
        if images and p["tool_call"] and not p["correct"]:
            row["notes"].append(f"took the test image but misread it ({p['answer']!r})")
    return dict(row, ok=True, mode="multimodal" if images else "text", problem=None)


def check_many(models: list[str], api_key: str, mode: str = "auto", do_probe: bool = True) -> list[dict]:
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=max(1, len(models))) as pool:
        return list(pool.map(lambda mid: check(mid, api_key, mode, do_probe), models))


def check_table(rows: list[dict]) -> str:
    def yn(v):
        return "—" if v is None else "yes" if v else "no"
    out = ["| Model | On OpenRouter | Tools | Images (OpenRouter) | Images (hand-set) | Test request | Mode |",
           "|---|---|---|---|---|---|---|"]
    for r in rows:
        p = r.get("probe")
        if p is None:
            test = "not run"
        elif not p["responded"]:
            test = "rate-limited, couldn't test" if p.get("transient") else "refused"
        else:
            test = ("tool call" if p["tool_call"] else "no tool call") + (
                (", image read" if p["correct"] else ", image misread") if r.get("mode") == "multimodal" and p["tool_call"] else "")
        out.append(f"| {r['model']} | {yn(r['listed'])} | {yn(r.get('tools'))} | {yn(r.get('api_images'))} | "
                   f"{yn(r['handcoded'])} | {test} | {r['mode'] or 'not run: ' + r['problem']} |")
    notes = [f"- {r['model']}: {n}" for r in rows for n in r["notes"]]
    return "\n".join(out + ([""] + notes if notes else []))
