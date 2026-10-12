"""Build the benchmark dataset from the cached wiki pages.

    python -m aabench.build

Writes:
    data/cases/<game>/<NN> <Case>.json   every cross-examination in the case, with the exact
                                         testimony, press and present dialogue, plus the full
                                         Court Record (all evidence and profiles)
    data/cases/<game>/<NN> <Case>.md     the same, as a readable script
    data/benchmark.jsonl                 one self-contained task per cross-examination
    data/build_report.json               counts and anything the parser could not resolve
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from . import parse, records, wiki
from .games import GAMES
from .media import VERSION_HEAD
from .wikitext import clean_inline, find_close, named_params, template_name

ROOT = wiki.ROOT
OUT = ROOT / "data"
CASE_FIELDS = ("date", "defense", "assistants", "prosecutor", "defendant", "victim", "charge")


def case_info(title: str) -> dict:
    text = wiki.page(title, "cases") or ""
    i = 0
    while (i := text.find("{{", i)) != -1:
        j = find_close(text, i)
        tpl = text[i:j]
        if template_name(tpl) == "casedata":
            p = named_params(tpl)
            out = {}
            for k in CASE_FIELDS:
                if k in p:
                    v = re.sub(r"(?i)<br\s*/?>|<hr\s*/?>", ", ", p[k])
                    v = re.sub(r"\{\{tt\|[*!?†]\|[^{}]*\}\}", "", v)
                    v = re.sub(r"\s*,\s*(,\s*)+", ", ", clean_inline(v)).strip(" ,")
                    if v:
                        out[k] = v
            return out
        i = j
    return {}


# Anything beyond pressing statements, presenting at statements, presenting when the dialogue asks
# for evidence, and answering dialogue choices.
MECHANIC = re.compile(r"(?i)\b(perceiv|examin|mood matrix|pinpoint|consult|s[ée]ance|insight|psyche)")
ALLOWED = {"dialogue_choice", "no_contradiction", "evidence_prompt"}

# Items whose in-game content can't be given to text-only models word for word (song lyrics).
# Every cross-examination with one of these in the Court Record is left out.
UNREPRODUCIBLE = {("aj", "Lyrics Sheet")}

# Evidence whose content is a picture. Text-only models only get a description of it, so it may
# appear as a red herring but never as the answer.
IMAGE_KINDS = {"photo", "map", "diagram", "drawing"}
IMAGE_TYPES = {"photographs", "photos", "maps", "photo", "map"}
IMAGE_NAME = re.compile(r"(?i)\b(photo|photos|photograph|picture|map|diagram|floor ?plans?|sketch|drawing|"
                        r"blueprint|video|footage|x-ray|layout|illustration|portrait|painting)\b")
# Cases whose Court Record shows physical evidence as rotatable 3D models.
def is_3d_case(game: str, case: str) -> bool:
    return game in ("aj", "dd", "soj") or (game == "pw1" and case == "Rise from the Ashes")

_MEDIA = _DESCRIPTIONS = _INDEX = None


def media_data():
    global _MEDIA, _DESCRIPTIONS, _INDEX
    if _MEDIA is None:
        p = OUT / "media.json"
        _MEDIA = json.loads(p.read_text()) if p.exists() else {}
        p = OUT / "images" / "descriptions.json"
        _DESCRIPTIONS = json.loads(p.read_text()) if p.exists() else {}
        p = OUT / "images" / "index.json"
        _INDEX = json.loads(p.read_text()) if p.exists() else {}
    return _MEDIA, _DESCRIPTIONS, _INDEX


def inspect_content(game: str, case: str, it: records.RecordItem) -> dict:
    """What inspect shows: the Check screen's text (one entry per version) and its images (the
    detail images, or else the item's icon / portrait)."""
    media, desc, index = media_data()
    m = media.get(f"{game}|{case}|{it.kind}|{it.name}")
    if not m:
        return {"check": [], "images": []}
    parts = m["check"]
    if len(parts) > 1 and all(VERSION_HEAD.search(p["label"] or "") for p in parts):
        check = [p["text"] for p in parts]
    elif parts:
        check = ["\n\n".join(p["text"] for p in parts)]
    else:
        check = []
    # One image per state of the item, in the order the wiki lists them (shown by Court Record
    # version). Galleries of more than three images aren't in a reliable order; use the icon.
    gallery = m.get("gallery_images", [])
    alts = m["detail_images"] or (gallery if len(gallery) <= 3 else [])
    if not alts and not check:
        alts = m["icons"][:1]
    images = []
    for f in alts:
        if f in desc and f in index and "path" in index[f]:
            images.append({"file": f, "name": it.name, "path": index[f]["path"], "kind": desc[f]["kind"],
                           "description": desc[f]["description"], "lyrics": bool(desc[f].get("lyrics"))})
    # What the item is, judged from every picture of it (icon included), for the image/3D rules.
    all_kinds = [desc[f]["kind"] for f in m["icons"][:1] + m["detail_images"] + gallery if f in desc]
    icon = next((index[f]["path"] for f in m["icons"] if "path" in index.get(f, {})), None)
    return {"check": check, "images": images, "has_detail_images": bool(m["detail_images"] or gallery), "icon": icon,
            "kinds": all_kinds, "detail_kinds": [desc[f]["kind"] for f in m["detail_images"] + gallery if f in desc]}


def classify(game: str, case: str, it: records.RecordItem, content: dict, examined: set) -> set:
    """'image' and/or '3d_object' for an evidence item."""
    tags = set()
    if it.kind != "evidence":
        return tags
    kinds = content.get("kinds", [])
    if content.get("has_detail_images") and (not content["check"] or set(content.get("detail_kinds", [])) & IMAGE_KINDS):
        tags.add("image")
    elif set(kinds) & IMAGE_KINDS and not content["check"]:
        tags.add("image")
    if it.type.lower() in IMAGE_TYPES or any(IMAGE_NAME.search(n) for n in it.names):
        tags.add("image")
    if is_3d_case(game, case) and ("object" in kinds or any(parse.norm(n) in examined for n in it.names)):
        tags.add("3d_object")
    return tags


def examined_items(pages) -> set:
    """Items the case lets you turn over and examine (the transcripts' "Examine evidence" boxes)."""
    out = set()
    for p, els in enumerate(pages):
        for _, el in parse.walk(els, p):
            if el.kind == "box" and re.match(r"(?i)^examine evidence", el.name):
                out |= {parse.norm(re.sub(r"\s*\(.*$", "", c.name)) for c in el.children if c.kind == "box"}
    return out


def gimmick_tags(stmts: list[dict], solutions: list[dict]) -> list[str]:
    tags = set()
    for s in stmts:
        for n in s["press"] + s["present"] + s["other"]:
            for g in iter_choice_groups(n["dialogue"]):
                tags.add("evidence_prompt" if g.get("present_prompt")
                         else "point_prompt" if g.get("point_prompt") else "dialogue_choice")
            if n.get("progress"):
                tags.add("multi_step_present")
            if (m := MECHANIC.search(n["label"])):
                tags.add(m.group(1).lower().replace("perceiv", "perceive").replace("examin", "examine"))
        for o in s["other"]:
            if not o["label"].lower().startswith(("before", "after")):
                tags.add(re.sub(r"\s.*", "", o["label"]).lower())
    wins = [x for x in solutions if x["action"] == "present" or (x["action"] == "press" and x["choices"])]
    if not wins:
        tags.add("no_contradiction" if solutions else "no_solution_found")
    return sorted(tags)


def iter_choice_groups(es: list[dict]):
    for e in es:
        if "choices" in e:
            yield e
            for c in e["choices"]:
                yield from iter_choice_groups(c["dialogue"])


def cross_examiner(stmts: list[dict]) -> str:
    """Speaker label of the attorney pressing in this cross-examination ("Phoenix", "Apollo")."""
    who = Counter()
    for s in stmts:
        for n in s["press"]:
            for e in n["dialogue"][:3]:
                if e.get("text", "").strip() == "Hold it!":
                    who[e["speaker"]] += 1
    return who.most_common(1)[0][0] if who else ""


def court_entry(e: dict, ce) -> dict:
    it = e["item"]
    out = {"kind": it.kind, "name": e["name"], "display_name": e["display"], "description": e["description"]}
    for k in ("type", "age", "gender"):
        if getattr(it, k):
            out[k] = getattr(it, k)
    if e["later"]:
        out["later"] = e["later"]  # applied by the environment if an update happens mid-cross-exam
    content = e["content"]
    out["version"] = e["update_index"]  # which Check text / image applies; advances with updates
    if content["check"]:
        out["check"] = content["check"]
    if content["images"]:
        out["images"] = content["images"]
    if content.get("icon"):
        out["icon"] = content["icon"]  # for display in the web UI; never sent to the model
    if e["tags"]:
        out["tags"] = sorted(e["tags"])
    # Only presentable because the cross-examination hands it over partway through.
    if not e["natural"] and e["added_at"] and ce.key < e["added_at"] < ce.end_key:
        out["added_during_cross_exam"] = True
    return out


def _choice_path(es: list[dict]) -> list[str] | None:
    """Labels of the choices to pick to reach a 'solve' inside a branch tree."""
    for e in es:
        a = e.get("action", {})
        if a.get("type") == "solve":
            return []
        if a.get("type") in ("back", "goto", "game_over"):
            return None
        if "choices" in e:
            for c in e["choices"]:
                sub = _choice_path(c["dialogue"])
                if sub is not None:
                    return [c["label"]] + sub
    return None


ORDINALS = {w: i for i, w in enumerate(
    "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth".split(), 1)}


def press_requirements(resolution: list[dict], stmts: list[dict]) -> list[dict] | None:
    """Parse a resolution header like 'After pressing third, fourth, and fifth statements:'
    (or 'After selecting "Press further" upon pressing second ... statements:') into
    [{"any_of": [statement indices], "choice": label | None}, ...]."""
    head = next((e for e in resolution[:2] if "note" in e), None)
    if not head or not re.match(r"(?i)^after\b.*\bpress", head["note"]):
        return None
    note = head["note"].rstrip(":")
    initial = [s["index"] for s in stmts if not s.get("hidden")]
    reqs = []
    for part in re.split(r"(?i),?\s+(?:and\s+)?then\s+|\s+and\s+(?=pressing|selecting)", note):
        choice = None
        if (m := re.search(r'(?i)selecting\s+"([^"]+)"', part)):
            choice = m.group(1)
        if re.search(r"(?i)\ball (other )?statements\b", part):
            reqs += [{"any_of": [i], "choice": choice} for i in initial]
            continue
        words = re.findall(r"(?i)\b(" + "|".join(ORDINALS) + r")\b", part)
        idx = [initial[ORDINALS[w.lower()] - 1] for w in words if ORDINALS[w.lower()] <= len(initial)]
        if not idx:
            continue
        if re.search(r"(?i)\bor\b", part):
            reqs.append({"any_of": idx, "choice": choice})
        else:
            reqs += [{"any_of": [i], "choice": choice} for i in idx]
    return reqs or None


def build_case(game, case_index: int, case: dict, record: records.CaseRecord, report: Counter,
               problems: list) -> dict | None:
    texts = [t for t in (wiki.page(p, "transcripts") for p in case["transcripts"]) if t]
    if not texts:
        return None
    pages = parse.load_pages(texts)
    items = record.items
    events = parse.record_events(pages, items)
    mentions = parse.first_mentions(pages, items)
    examined = examined_items(pages)
    info = case_info(case["title"])

    # Generic responses for presenting the wrong thing (used when no statement-specific branch).
    generic_wrong = []
    for p, els in enumerate(pages):
        for _, el in parse.walk(els, p):
            if el.kind == "box" and re.match(r"(?i)^presenting (wrong|incorrect)", el.name):
                generic_wrong.append({"label": el.name, "dialogue": parse.entries(el.children)})

    cross_exams = []
    for n, ce in enumerate(parse.extract_cross_exams(pages), 1):
        ann = parse.Annotator(ce.statements, parse.flat_texts(ce.resolution), ce.after_texts, ce.body_texts)
        forced, stmts = set(), []
        item_of: dict[int, records.RecordItem] = {}
        for st in ce.statements:
            press, present, other = [], [], []
            for b in st.boxes:
                node = {"label": b.name, "dialogue": parse.entries(b.children)}
                ann.annotate(node["dialogue"], st)
                low = b.name.lower()
                if low.startswith("press"):
                    path = _choice_path(node["dialogue"])
                    node["solves"] = path is not None
                    if path is not None:
                        node["solution_path"] = path
                    press.append(node)
                elif low.startswith("present"):
                    its = parse.present_targets(b.name, items)
                    node["correct"] = parse.can_solve(node["dialogue"])
                    # Not the answer, but moves the testimony along (e.g. makes the witness revise it).
                    node["progress"] = not node["correct"] and (
                        any(parse.collect_changes(node["dialogue"])) or any(iter_choice_groups(node["dialogue"]))
                        # one of several contradictions that must be shown in order
                        or ("correctly presenting" in b.name.lower() and not parse.branch_penalized(node["dialogue"])))
                    if its:
                        forced.update(id(it) for it in its)
                        item_of[id(node)] = its
                    elif parse.WRONG_PRESENT.match(b.name):
                        node["fallback"] = True
                    else:
                        problems.append({"case": case["title"], "cross_exam": n, "unmatched_present": b.name})
                    present.append(node)
                else:
                    other.append(node)
            stmts.append({"index": st.index, "speaker": st.speaker, "text": st.text,
                          "press": press, "present": present, "other": other})

        # Hidden / replacement statements, from the testimony changes the branches perform.
        for s in stmts:
            for node in s["press"] + s["present"] + s["other"]:
                for a in parse.collect_changes(node["dialogue"]):
                    for idx in a.get("reveal", []):
                        stmts[idx - 1]["hidden"] = True
                    for ch in a.get("replace", []):
                        stmts[ch["to"] - 1]["hidden"] = True
                        stmts[ch["to"] - 1]["replaces"] = ch["from"]

        # Choice groups that ask for evidence (e.g. press -> "There's a problem" -> present).
        group_items: dict[int, list] = {}
        for s in stmts:
            for node in s["press"] + s["present"] + s["other"]:
                for group in iter_choice_groups(node["dialogue"]):
                    found = {id(c): parse.present_targets(c["label"], items, strict=True) for c in group["choices"]}
                    if any(found.values()):
                        group["present_prompt"] = True
                        for c in group["choices"]:
                            if found[id(c)]:
                                group_items[id(c)] = found[id(c)]
                                forced.update(id(it) for it in found[id(c)])
                            elif parse.WRONG_PRESENT.match(c["label"]):
                                c["fallback"] = True
                    elif any(c["label"].lower().startswith("present ") for c in group["choices"]):
                        # Pointing at a spot (in a photo, a map...): offered as options, minus the
                        # catch-all "anywhere else" branch.
                        group["point_prompt"] = True
                        for c in group["choices"]:
                            if parse.WRONG_PRESENT.match(c["label"]):
                                c["fallback"] = True

        attorney = cross_examiner(stmts)
        crt = parse.court_record_at(ce.key, record, events, mentions, forced, attorney)
        for e in crt:
            e["content"] = inspect_content(game.id, case["title"], e["item"])
            e["tags"] = classify(game.id, case["title"], e["item"], e["content"], examined)
        seen_names: Counter = Counter()
        for e in crt:  # two items can share a name ("Photograph", "???"): the official name is
            e["display"] = e["name"]  # what's shown; the internal key gets a suffix
            seen_names[e["name"]] += 1
            if seen_names[e["name"]] > 1:
                e["name"] = f"{e['name']} ({seen_names[e['name']]})"
        names = {id(e["item"]): e["name"] for e in crt}
        for s in stmts:
            for node in s["present"]:
                if id(node) in item_of:
                    node["items"] = [names[id(it)] for it in item_of[id(node)]]
                for group in iter_choice_groups(node["dialogue"]):
                    for c in group["choices"]:
                        if id(c) in group_items:
                            c["items"] = [names[id(it)] for it in group_items[id(c)]]
            for node in s["press"] + s["other"]:
                for group in iter_choice_groups(node["dialogue"]):
                    for c in group["choices"]:
                        if id(c) in group_items:
                            c["items"] = [names[id(it)] for it in group_items[id(c)]]

        solutions = []
        for s in stmts:
            for node in s["present"]:
                if node.get("correct"):
                    for item in node.get("items", []):
                        solutions.append({"action": "present", "statement": s["index"], "item": item})
            for node in s["press"]:
                if node.get("solves"):
                    solutions.append({"action": "press", "statement": s["index"],
                                      "choices": node["solution_path"]})
        # Cross-examinations with nothing to contradict end once certain statements are pressed.
        if not solutions and (req := press_requirements(ce.resolution, stmts)):
            solutions.append({"action": "press_until", "requirements": req})
        kinds = {sol["action"] for sol in solutions}
        gimmicks = set(gimmick_tags(stmts, solutions))
        # What the answer is made of: items presented by winning branches.
        answers = {x["item"] for x in solutions if x["action"] == "present"}
        for s in stmts:
            for node in s["press"] + s["present"]:
                for group in iter_choice_groups(node["dialogue"]):
                    if group.get("present_prompt"):
                        answers |= {n for c in group["choices"] if not c.get("fallback") and not c.get("penalty")
                                    for n in c.get("items", [])}
        tags_by_name = {e["name"]: e["tags"] for e in crt}
        if any("image" in tags_by_name.get(a, ()) for a in answers):
            gimmicks.add("image_answer")
        if any("3d_object" in tags_by_name.get(a, ()) for a in answers):
            gimmicks.add("3d_object_answer")
        if any((game.id, e["item"].name) in UNREPRODUCIBLE or any(img.get("lyrics") for img in e["content"]["images"])
               for e in crt):
            gimmicks.add("unreproducible_item_in_record")
        gimmicks = sorted(gimmicks)
        # An image answer only rules a task out of text mode: multimodal models see the image.
        playable = not (set(gimmicks) - ALLOWED - {"image_answer"})
        modes = (["multimodal"] if "image_answer" in gimmicks else ["text", "multimodal"]) if playable else []
        witnesses = list(dict.fromkeys(s["speaker"] for s in stmts))
        cid = f"{game.id}-{case_index:02d}-{n:02d}"
        cross_exams.append({
            "id": cid,
            "number": n,
            "title": ce.title,
            "witnesses": witnesses,
            "in_benchmark": playable,
            "modes": modes,
            "gimmicks": gimmicks,
            "solution_kinds": sorted(kinds),
            "solutions": solutions,
            "has_hidden_statements": any(s.get("hidden") for s in stmts),
            "attorney": attorney,
            "court_record": [court_entry(e, ce) for e in crt],
            "testimony": ce.testimony,
            "statements": stmts,
            "lead_in": ce.lead_in,
            "pre_testimony": ce.pre_testimony,
            "resolution": ce.resolution,
        })
        report["cross_exams"] += 1
        report["statements"] += len(stmts)
        report["press_branches"] += sum(len(s["press"]) for s in stmts)
        for g in gimmicks:
            report[f"gimmick:{g}"] += 1

    return {
        "game": game.id,
        "game_title": game.title,
        "case_index": case_index,
        "case": case["title"],
        "transcript_pages": case["transcripts"],
        "case_info": info,
        "court_record": [it.to_json() for it in items],
        "generic_wrong_present": generic_wrong,
        "cross_exams": cross_exams,
    }


def _md_dialogue(es: list[dict], depth: int = 0) -> list[str]:
    pad = "  " * depth
    out = []
    for e in es:
        if "text" in e:
            out.append(f"{pad}- **{e['speaker']}:** {e['text']}".replace("\n", " "))
        elif "note" in e:
            out.append(f"{pad}- *{e['note']}*")
        elif "choices" in e:
            for c in e["choices"]:
                out.append(f"{pad}- ▸ **[{c['label']}]**")
                out.extend(_md_dialogue(c["dialogue"], depth + 1))
    return out


def describe_solution(x: dict) -> str:
    if x["action"] == "present":
        return f"present {x['item']} at statement {x['statement']}"
    if x["action"] == "press":
        return f"press statement {x['statement']}" + (f" → {' → '.join(x['choices'])}" if x["choices"] else "")
    return "press " + ", ".join("/".join(map(str, r["any_of"])) + (f" (choose \"{r['choice']}\")" if r["choice"] else "")
                                for r in x["requirements"])


def to_markdown(case: dict) -> str:
    lines = [f"# {case['case']}", f"*{case['game_title']}*", ""]
    if case["case_info"]:
        lines += [f"- **{k.title()}:** {v}" for k, v in case["case_info"].items()] + [""]
    lines += ["## Court Record (all items in the case)", ""]
    for it in case["court_record"]:
        meta = ", ".join(x for x in (it.get("type"), it.get("age") and f"age {it['age']}", it.get("gender")) if x)
        lines.append(f"- **{' / '.join(it['names'])}** ({it['kind']}{', ' + meta if meta else ''})")
        for d in it["descriptions"]:
            lines.append(f"  - {d}")
    for ce in case["cross_exams"]:
        lines += ["", f"## Cross-examination {ce['number']}: {ce['title']}  `{ce['id']}`",
                  f"Witness: {', '.join(ce['witnesses'])}  ",
                  (f"In the benchmark ({' + '.join(ce['modes'])} mode)" if ce["in_benchmark"] else "Not in the benchmark")
                  + (f" · gimmicks: {', '.join(ce['gimmicks'])}" if ce["gimmicks"] else ""), ""]
        if ce["testimony"]:
            lines += ["### Testimony", ""] + [f"> **{t['speaker']}:** {t['text']}" for t in ce["testimony"]] + [""]
        for s in ce["statements"]:
            tag = " *(hidden until pressed)*" if s.get("hidden") else ""
            lines += [f"### Statement {s['index']}{tag}", f"> **{s['speaker']}:** {s['text']}", ""]
            for node in s["press"] + s["present"]:
                mark = " ✅" if node.get("correct") or node.get("solves") else ""
                lines.append(f"- **[{node['label']}]**{mark}")
                lines.extend(_md_dialogue(node["dialogue"], 1))
            lines.append("")
        if ce["solutions"]:
            lines.append("**Solutions:** " + "; ".join(describe_solution(x) for x in ce["solutions"]))
    return "\n".join(lines) + "\n"


def gate(ce: dict, case: dict, report: Counter) -> None:
    """Keep a cross-examination in the benchmark only if a search through the environment can win it."""
    from .oracle import solve
    if not ce["in_benchmark"]:
        return
    path, _ = solve({**ce, "generic_wrong_present": case["generic_wrong_present"][:3]})
    if path is None:
        ce["in_benchmark"] = False
        ce["modes"] = []
        ce["gimmicks"] = sorted(set(ce["gimmicks"]) | {"not_winnable_in_environment"})
        report["gimmick:not_winnable_in_environment"] += 1
    else:
        ce["oracle_actions"] = len(path)


def slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9 ,.'&()-]+", "", s).strip()


def build() -> dict:
    manifest = json.loads((wiki.RAW / "manifest.json").read_text())
    report: Counter = Counter()
    problems: list = []
    tasks = []
    per_game = {}
    for game in GAMES:
        recs = records.load(game)
        idx = 0
        for case in manifest[game.id]["cases"]:
            if not case["transcripts"]:
                continue
            idx += 1
            record = recs.get(records.norm_title(case["title"])) or records.CaseRecord([case["title"]])
            data = build_case(game, idx, case, record, report, problems)
            if not data:
                continue
            for ce in data["cross_exams"]:
                gate(ce, data, report)
            d = OUT / "cases" / game.id
            d.mkdir(parents=True, exist_ok=True)
            base = f"{idx:02d} {slug(case['title'])}"
            (d / f"{base}.json").write_text(json.dumps(data, indent=1, ensure_ascii=False))
            (d / f"{base}.md").write_text(to_markdown(data))
            g = per_game.setdefault(game.id, Counter())
            g["cases"] += 1
            for ce in data["cross_exams"]:
                g["cross_exams"] += 1
                for mode in ce["modes"]:
                    g[f"{mode}_mode"] += 1
                    report[f"{mode}_mode"] += 1
                if not ce["in_benchmark"]:
                    continue
                tasks.append({
                    "id": ce["id"], "game": game.id, "game_title": game.title,
                    "case_index": idx, "case": case["title"], "case_info": data["case_info"],
                    "generic_wrong_present": data["generic_wrong_present"][:3],
                    **ce,
                })
    with open(OUT / "benchmark.jsonl", "w") as f:
        for t in tasks:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    summary = {"totals": dict(report), "per_game": {k: dict(v) for k, v in per_game.items()},
               "problems": problems}
    (OUT / "build_report.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))
    return summary


if __name__ == "__main__":
    s = build()
    print(json.dumps({"totals": s["totals"], "per_game": s["per_game"]}, indent=1))
    print(f"{len(s['problems'])} unresolved present targets (see data/build_report.json)")
