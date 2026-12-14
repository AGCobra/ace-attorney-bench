# Ace Attorney Bench

A private benchmark that puts an LLM in the defense attorney's seat for cross-examinations from the
six mainline Ace Attorney games. The model gets the Court Record (evidence and profiles with their
in-game descriptions) and the witness's testimony (plus the game and case title in the OG variant,
see below), and plays through tool calls:

- `press(statement)`: plays the game's press dialogue for that statement.
- `present(evidence, statement)`: presents a Court Record item at a statement. When the dialogue
  asks for evidence, the statement is left out.
- `inspect(item)`: shows the item's in-game Check screen. That's the full text where the game has
  one (an autopsy report's details, a letter, a recorded phone call), and otherwise the item's
  picture: the image itself in multimodal mode, a written description in text mode.
- `choose(option)`: picks an option when the dialogue offers a choice.

A cross-examination is won when the model reaches the dialogue that follows it in the game. Usually
that means presenting the right item at the right statement. Some are won by picking the right
dialogue choice. Some testimonies have nothing to contradict yet and end once the right statements
have been pressed; presenting anything there just costs penalties. A presentation that doesn't hold
up costs a penalty, and 5 penalties (configurable) lose the case.

The model is told only this. The system prompt doesn't hint at strategy, and nothing says whether
the testimony has a contradiction. In OG the model sees game text, except the system
prompt, the game and case title (OG variant only), short bracketed markers for game state (`[Penalties: 1/5]`,
`[Choose: 1) … | 2) …]`, `[Present evidence]`, `[Testimony updated]`) and image descriptions for
text-only models.

Models run through [OpenRouter](https://openrouter.ai), one at a time or several at once (a batch).
The default model is `nvidia/nemotron-3-ultra-550b-a55b:free`.

## Website

[`docs/index.html`](docs/index.html) is a one-page summary of the project: how the benchmark works, the
results with charts, and the methodology. Open it in a browser, or serve the `docs/` folder with GitHub
Pages. Its tables are computed from `results/`, so rebuild it after new runs:

```bash
python3 charts/benchmark_images.py   # the charts, into benchmark_images/
python3 charts/build_site.py         # docs/index.html and docs/images/
```

## Three variants

The [counterfactual benchmark](COUNTERFACTUAL.md) pairs all 120 text tasks with alternate
testimony, new probe replies and different solutions. It uses the main version's initial
Court Record, prompt and tools. Run `python3 -m aabench oracle --variant counterfactual`
to check the full set offline.

### Main and OG

Models have very likely read these games' scripts, so the default benchmark is a **decontaminated
copy** of every task (`data/benchmark_main.jsonl`, built by `aabench/decontam.py` from the tables in
`data/decontam/`). The original is kept as the **OG** variant (`data/benchmark.jsonl`).

In the main variant:

- **Every name is changed**, consistently: people, nicknames, places, companies, shows, and the
  series' own terms (Phoenix Wright is Marcus Hale, the Steel Samurai is the Iron Ronin, Khura'in is
  Lhantar, "Hold it!" is "Hold on!"). The same character has the same new name in every game. New
  names never reuse an original name.
- **Items get close substitutes**, never different kinds of thing: a pistol is a handgun, a
  clipping a cutting, an urn a vessel, "The Thinker" "The Discus Thrower".
- **Every statement and Court Record description is reworded by hand** so the words differ but the
  meaning, and so the contradiction, is exactly the same. Dialogue gets the renames, and some
  cases a few more word changes.
- **Times move together** where nothing depends on the exact hour: in many cases every clock time is
  15 minutes later (a lie at 1:00 PM against a death at 4–5 PM becomes 1:15 PM against
  4:15–5:15 PM). Words like "noon" stay as they are, and cases that tie times to "o'clock",
  sunset, midnight or bare numbers ("around 11") keep their times. Dates move by a few days.
- **Puzzles keep working**: misspellings, anagrams and pun-based clues are rebuilt with the new
  names (for example, a dying message that rearranges one name into another still does).
- **The prompt doesn't say what it is**: the system prompt leaves out "Ace Attorney", and the first
  message has no game, case or cross-examination title (the task's metadata keeps them, for results).
- **The tools have plain names**: `probe(statement)` instead of `press`, and `show(evidence,
  statement)` instead of `present` (and the game-state marker is `[Show evidence]`). `inspect` and
  `choose` are unchanged. The dialogue itself still uses "press" and "present" where the characters
  say them, as ordinary courtroom English.

Every task in the main variant has the same structure, the same branches, the same solutions and
the same oracle line as its OG task. `python3 -m aabench decontam` rebuilds the file and checks it:
structure, references between labels and statements, random play compared step by step against the
OG task, the oracle's winning line, original names left anywhere in shown text (in capitals too),
new names that clash with original ones, and table entries that match nothing.

OG and main run in either mode. Counterfactual supports text only. For multimodal runs the main variant shows edited copies of the
69 pictures whose text named someone or something (a sign, a letter, a map label, a name written in
blood...) or showed a clock time the case moved (a timestamp, the hands of a watch). The edits are
listed in `data/decontam/images.json`, each with the text it replaces, and
`python3 -m aabench.imagedit` renders them into `data/images/main/` (add `--sheet` for before/after
sheets to review). The main variant also leaves out character portraits in multimodal runs, since a
face is the easiest way to recognise the game; the profile's text is still in the Court Record. The
one portrait a solution needs (comparing it with a photo) stays. Other drawings of characters
inside evidence (photos, posters) stay too, as the evidence depends on them.

Pick the variant with `--variant main|og|counterfactual` (default `main`) on `list`, `show`, `play`, `run` and
`oracle`. A run records its variant and a resumed run keeps it; runs from before the variants
existed count as OG.

## Two modes

| Mode | Images | Tasks |
|---|---|---|
| **multimodal** | shown to the model (whole, plus full-resolution tiles of large images) | **173**: everything, including the 53 whose answer is an image |
| **text** | replaced by written descriptions | **120**: those 53 are left out, so images only ever appear as red herrings |

`--mode auto` (the default) picks multimodal for models that take images and text otherwise.
Whether a model takes images is set by hand in `MULTIMODAL` in `aabench/models.py`; models not in
that table fall back to OpenRouter's listed input modalities. `--mode multimodal` refuses a
text-only model. A vision model can also run `--mode text`, for comparison with text-only models
on the same tasks.

### Model checks

Before a run starts, each model is checked (`python3 -m aabench check --models ... --probe` runs
the same check on its own):

1. It is on OpenRouter's model list and lists tool calling (the benchmark needs tools).
2. The hand-set multimodal value is compared with OpenRouter's listed input modalities, and any
   disagreement is noted. The hand-set value wins.
3. One test request, not part of the benchmark, goes to the model: it must answer by calling a
   tool, and multimodal models get a small test image showing a 4-digit number to read back.
   - If the model refuses the image but answers without it, it runs in text mode.
   - Rate limits and outages are retried, not read as a refusal. If they persist, the model runs
     in the hand-set mode, and that is noted.
   - A model that refuses even the plain request is not run. The Inkling models do this
     ("only available on agentic harnesses").

The check results are saved with each run (`config.json`) and batch (`checks.md`).

## Web UI

```bash
./start.sh                 # opens http://127.0.0.1:8765
PORT=9000 ./start.sh       # another port
./start.sh --no-open       # don't open a browser window
```

- **Live run.** Add one or more models, pick a mode and tasks (by game, case, IDs or a random sample)
  and start. Several models run at the same time. The **Runs** list shows every run going now,
  including ones started from the command line, plus the latest batch. For each run it shows
  progress, wins and state ("daily limit", "stopped", "interrupted", and so on). Click a run to
  watch it. You see:
  - the testimony, with pressed, presented and newly added statements highlighted
  - the game dialogue as it plays
  - the model's reasoning and tool calls
  - the penalty marks
  - the Court Record with icons, including what the model inspects and presents. Click any item to
    see its images.

  Stop ends a run after the current model call. Resume continues a stopped or cut-off run or batch.
- **Past runs.** Every run in `results/`, with its scores. Pick an episode and replay it step by
  step, or show it all at once.

The server listens on 127.0.0.1 only, and the OpenRouter key never leaves it.

## Quick start

```bash
pip install -r requirements.txt
python3 -m aabench run --ids pw1-01-01 tt-05-17     # a few tasks
python3 -m aabench run --games pw1                  # all of Phoenix Wright: Ace Attorney
python3 -m aabench run                              # everything: the main variant, text mode (120 tasks)
python3 -m aabench run --variant og                 # the original text, in the model's mode (text: 120, multimodal: 173)
python3 -m aabench run --variant og --mode text --model <vision model>   # a vision model on the text-mode tasks
python3 -m aabench run --models <model> <model> ...  # several models at the same time (a batch)
python3 -m aabench run --resume results/batches/<id> # continue a batch, e.g. the next day
```

Your OpenRouter key is read from `.env` (`OPENROUTER_API_KEY=...`) or the environment. Requires
Python 3.10+ and Pillow (for image resizing and tiling).

| Command | What it does |
|---|---|
| `python3 -m aabench list --games tt` | list tasks (filters: `--ids`, `--games`, `--cases`, `--kinds present\|press\|press_until`, `--in-mode text\|multimodal`, `--limit`, `--sample N --seed S`) |
| `python3 -m aabench show pw1-01-01` | print the exact system prompt and opening message the model sees |
| `python3 -m aabench play pw1-01-01` | play a cross-examination yourself in the terminal |
| `python3 -m aabench check --models M1 M2 --probe` | check models: on OpenRouter, tool calling, image input, which mode |
| `python3 -m aabench run --resume DIR` | continue a run (`results/<model>/<run>`) or batch (`results/batches/<id>`) |
| `python3 -m aabench summarize DIR` | recompute a run's or batch's summary |
| `python3 -m aabench status [BATCH_DIR]` | progress of a batch (default: the latest) and today's free requests |
| `python3 -m aabench oracle` | check that every task can be won inside the environment |

Run options:

- `--model` (one model) or `--models` (several at once)
- `--mode auto|text|multimodal`
- `--concurrency`: cross-examinations at a time, per model
- `--max-penalties 5`
- `--max-actions 40`: tool calls per cross-examination
- `--temperature`, `--max-tokens`, `--reasoning-effort`
- `--order natural|shuffled`
- `--no-probe`
- `--wait-for-quota`

### Batches, the daily request limit, and resuming

OpenRouter allows a fixed number of free-model requests per key per day: 1,000 on this key, shared
by every `:free` model. A full batch needs far more than that. Ten models on 120–173 tasks each, at
roughly 10–20 requests per task, comes to tens of thousands of requests. So batches are built to
run across days:

- **Same order for every model.** A batch uses one fixed shuffled order (seed 0), so a partial
  batch is a fair sample across all six games. The 120 tasks of both modes come first and the 53
  multimodal-only ones after, so text and multimodal models work through the same tasks in the
  same order.
- **Clean stop at the limit.** When the daily limit runs out, every run stops sending requests at
  once (state "daily limit"). Each cross-examination that was in progress is saved to
  `partial.jsonl`.
- **Exact continuation.** `--resume` continues each saved cross-examination from where it stopped.
  The model's own tool calls are replayed into a fresh environment, checked against the logged
  results, and the same conversation goes back to the model, so it never notices the break. No
  request is wasted and nothing is replayed differently.
- **Waiting instead of stopping.** With `--wait-for-quota`, a batch waits for the limit to reset
  and carries on by itself.
- **Errors are never scored.** An API failure is retried: up to 8 attempts with backoff, then 3
  more rounds of those. Only then does that model's run stop (state "API failing"), with the
  cut-off cross-examination saved. A cross-examination counts only once it really ends: won, lost,
  out of actions, or the model stopped calling tools.

### Running in the cloud

[`CLOUD_RUN.md`](CLOUD_RUN.md) covers running a batch to completion on a cloud machine:
- setup, with the key in the `OPENROUTER_API_KEY` environment variable
- starting and resuming the batch
- pushing results to the `benchmark-run` branch as it goes
- carrying on across days of the free-request limit

Results are tracked in git, except live-only files. Image tiles and resized copies are rebuilt on
demand, so they aren't in the repo.

## Results and scoring

Each run writes to `results/<model>/<timestamp>/`:

- `config.json`: the settings, mode, model check and task order.
- `episodes.jsonl`: one line per finished task, with the outcome and the full conversation,
  including tool calls, tool results and the model's reasoning when the provider returns it. Image
  data is replaced by the image's file path. Only these are scored.
- `partial.jsonl`: cross-examinations that were cut off, saved so they can be continued.
- `status.json` and `events.jsonl`: progress and live events, for the web UI.
- `summary.json` and `summary.md`: metrics overall, per game and per solution type, and for
  multimodal runs, split into image-answer tasks and text-mode tasks. A partial run says how many
  tasks are finished.

A batch also writes `results/batches/<id>/`:

- `batch.json`: the models, their checks, the task order and the run directories.
- `checks.md`: the check table.
- `summary.md` and `summary.json`: each model's scores on everything it has finished, plus a
  **head-to-head** table on just the tasks every model in the batch has finished.

| End state | Meaning |
|---|---|
| solved | won the cross-examination |
| lost | reached the penalty limit |
| out of actions | used all 40 tool calls without winning |
| stopped using tools | 4 replies in a row without a tool call (each non-call gets a `[Use a tool.]` nudge) |

| Metric | Meaning |
|---|---|
| solve rate | share of cross-examinations won (the headline number) |
| clean solve rate | share won with zero penalties |
| avg penalties | mean penalties per task |
| first-present accuracy | among tasks where the model presented anything, how often its first presentation was right |

## The benchmark

| Game | Text mode | Multimodal mode |
|---|---|---|
| Phoenix Wright: Ace Attorney | 32 | 38 |
| Justice for All | 29 | 37 |
| Trials and Tribulations | 36 | 49 |
| Apollo Justice | 5 | 8 |
| Dual Destinies | 9 | 18 |
| Spirit of Justice | 9 | 23 |
| **Total** | **120** | **173** |

| How it's won | Text mode | Multimodal mode |
|---|---|---|
| Presenting a contradiction | 67 | 117 |
| Presenting a contradiction or making a dialogue choice | 3 | 4 |
| A dialogue choice | 16 | 18 |
| Pressing the right statements (nothing to contradict) | 34 | 34 |

All 56 image answers in the multimodal-only tasks have a real picture of the item (photo, map,
drawing, document), never a generic placeholder icon.

### What was left out

The data covers all 272 cross-examinations in the six games, including DLC. A cross-examination is
left out of both modes if any of the following apply. Each one is tagged in its case file under
`gimmicks`, and the counts overlap. (An image answer, tagged `image_answer`, only keeps a task out
of text mode.)

| Reason | Cross-examinations |
|---|---|
| The answer is a physical object in a case where evidence is a rotatable 3D model (Rise from the Ashes, Apollo Justice, Dual Destinies, Spirit of Justice) | 70 |
| Pointing at a spot in a photo or map | 17 |
| Multi-step contradiction (one present revises the testimony, then another wins) | 14 |
| An item in the Court Record is song lyrics that can't be given to text-only models word for word: Lyrics Sheet (all of *Turnabout Serenade*) and Song of Ceremony (all of *The Foreign Turnabout*) | 16 |
| Perceive (Apollo Justice) / Examine | 6 / 2 |
| No press/present path to the end found in the transcript, or not winnable in the environment | 6 |

## The data

All text comes from the English transcripts, Court Record lists and evidence pages on the
[Ace Attorney Wiki](https://aceattorney.fandom.com). Where the wiki records a localization change
made in the trilogy re-releases, the current-release line is used.

```
data/
  raw/                        cached wikitext (transcripts, case pages, evidence/profile lists, evidence pages)
  cases/<game>/NN Case.json   per case: the full Court Record and every cross-examination
                              (testimony, statements, every press and present branch, verbatim),
                              including the ones left out of the benchmark, tagged with their gimmicks
  cases/<game>/NN Case.md     the same, as a readable script; ✅ marks the winning branches
  benchmark.jsonl             the 173 tasks, each listing its modes (the OG variant)
  benchmark_main.jsonl        the same tasks, renamed and reworded (the main variant, built by decontam.py)
  decontam/                   the rename and rewording tables: common.json, then one file per game;
                              and images.json (the edits that make the main variant's pictures)
  decontam_report.json        the last decontam check: problems and leaked words (both should be empty)
  media.json                  each item's icon, detail images and Check text
  images/                     every evidence icon, detail image and character portrait (834 files)
  images/descriptions.json    a text description of every image (for text-only models)
  images/tiles/               full-resolution tiles of large images
  images/main/                the main variant's edited pictures (rendered by aabench/imagedit.py)
  build_report.json           counts, plus anything the parser couldn't resolve
```

### How a task is built

- **Statements and branches.** In the transcripts, statements are the green lines of a
  cross-examination, and every Press/Present branch is a collapsible box under its statement. Those
  boxes become branch trees that hold the exact dialogue, nested choices, and markers such as
  *Leads to*, *Adds statement* and *Changes statement*. The environment replays these trees.
- **Correct answers.** A branch counts as winning when its *Leads to* target is the dialogue that
  follows the cross-examination. For testimonies with nothing to contradict, the condition comes
  from the wiki's own note, such as "After pressing fourth and fifth statements". Every task was
  checked by a search over actions inside the environment (`python3 -m aabench oracle`).
- **Wrong presentations** play the game's own response for that statement or the case's generic
  wrong-evidence dialogue. The environment never writes dialogue.
- **No case summary.** The wiki's case infobox (defendant, victim, prosecutor) isn't shown,
  because it records how the case turns out: in *Bridge to the Turnabout* it gives the victim's
  true identity. Who's who comes from the Court Record profiles, as they read at that point.
- **Court Record at each cross-examination.** The model sees only what the defense has at that
  point in the case. Evidence is added at its "X added to the Court Record" line. Descriptions,
  Check text and images advance with each "X updated in the Court Record". Profiles appear once the
  character has been named or has spoken.
- **Check content.** Taken from the in-game text the wiki quotes in each evidence page's "Contents"
  section (72 items) and from the detail images it links (128 items). Wiki prose around them isn't
  game text and is dropped. When an item's images show it at different points in the case, only the
  image for its current state is shown. Galleries of other-language releases aren't used.

### Image descriptions

Every image was described by Claude Opus subagents (low reasoning effort), told to describe only
what is visible, to transcribe all text exactly, and not to interpret clues. Many wiki images are
large, and image readers shrink large images, which made small print unreadable on the first pass.
So the 245 detail images and text-bearing icons were done again from full-resolution tiles. Each
subagent had to return a per-tile transcription and a verdict for every candidate sharper copy, and
the results were checked mechanically. No sharper copy of the same image existed on the wiki for any
of them.

Text that's still unreadable is marked `[illegible]` with the reason. It's unreadable in the game's
own art too: newspaper and magazine body text that's deliberately blurred, Spirit of Justice's
invented Khura'inese script, and small print on 312×312 Court Record icons.

### How exact is the text?

**What's verified.** `python3 -m aabench verify` checks every string a model can be shown against
the wiki's own rendering of each page, as MediaWiki's HTML output with hidden elements removed.
That covers statements, speaker names, press and present dialogue, choice labels, narration,
wrong-evidence responses, post-testimony dialogue, Court Record names and descriptions, and Check
text. Each one must equal a whole paragraph or line of the rendered page; appearing somewhere inside
a longer line doesn't count. The latest run checked 18,025 strings with **0 mismatches**.

**What's deliberately left out**, because it's wiki editing rather than game text:

- "[sic]" typo flags. The game's own typos are kept.
- Editors' footnotes (`<ref>`), and footnote markers like "*".
- "Click here for details" pointers.
- The "↳" before an updated description.
- List bullets.
- Stage directions such as "Leads to…" and "Adds statement…".

**What's kept as the wiki shows it:**

- "[...]" where the game's own image cuts text off (23 places).
- Where a line changed between releases, the newest release's line. The wiki's "Changed from […]
  in the original release" notes are dropped.

**What isn't game text:**

- "Hold it!", "Objection!" and "Take that!" are shout graphics in the game, written here as words.
- Speaker names are the wiki's labels, normally the game's nameplates.
- Text-mode image descriptions were written by the description subagents.
- The bracketed state markers and Court Record slot IDs (E1, P1…) are added by the environment.
  Slot IDs tell apart items that share an official name, like several "???" profiles.

**What can't be verified.** The wiki is a fan transcription of the games. Matching it exactly
doesn't prove it matches the games, and the games' own script data isn't available to compare
against.

**Attorney-specific Court Records.** Some items have different descriptions depending on who
you're playing as ("when playing as Edgeworth"), and *Turnabout Revolution*'s profiles are split
by attorney. Each cross-examination uses the version for the attorney actually doing the pressing.

### Known limitations

- The Court Record timeline is reconstructed from transcript cues. Profiles in particular can
  appear slightly early or late compared with the game.
- Branch conditions such as "(after pressing all other statements)" are interpreted with
  heuristics. Unrecognized conditions fall back to the first matching branch.
- 36 document items have no Check content on the wiki, so `inspect` shows only their icon.
- The 3D-object rule is a judgment call: physical objects in the cases listed above are treated as
  rotatable.
- OpenRouter limits how many requests free models get per minute and per day, and providers
  sometimes rate-limit free models upstream. A full batch takes many days of free quota (see
  "Batches" above). Slower or rate-limited models get through fewer tasks per day than fast ones;
  the head-to-head table only compares tasks every model has finished.

## Rebuilding

```bash
python3 -m aabench fetch                   # wiki pages
python3 -m aabench.media                   # Check text + download images
python3 -m aabench.legibility apply        # merge the stored image descriptions
python3 -m aabench build                   # data/cases, data/benchmark.jsonl
python3 -m aabench oracle                  # verify every task (both modes) is winnable
python3 -m aabench.verify                  # verify every shown string against the wiki's rendered pages
python3 -m aabench.imagedit                # data/images/main/ (the main variant's edited pictures)
python3 -m aabench decontam                # data/benchmark_main.jsonl (the main variant) + its checks
```

To change the main variant, edit `data/decontam/*.json` and rebuild. `python3 -m aabench decontam
--worksheet pw1-01` prints a case's statements, Court Record and dialogue with the keys the tables use.

The image descriptions in `data/images/descriptions/` and `data/images/descriptions_v3/` came from
the subagent passes described above. New images would need a new description pass (instructions in
`data/images/descriptions_v3/PROMPT.md`).

## Code

```
aabench/
  wiki.py        MediaWiki API fetching + on-disk cache
  fetch.py       which pages to download (games -> cases -> transcript parts)
  wikitext.py    minimal wikitext → plain text
  transcript.py  transcript page → stream of dialogue lines / headers / branch boxes
  records.py     evidence & profile list pages → per-case Court Records
  media.py       item images and Check content; image download
  legibility.py  full-resolution tiles, sharper-copy search, merging reviewed descriptions
  parse.py       cross-examination extraction, branch annotation, Court Record timeline
  build.py       writes data/; image / 3D / gimmick rules
  env.py         the cross-examination game (press / present / inspect / choose, penalties)
  oracle.py      solvability check
  decontam.py    builds and checks the main (decontaminated) variant from data/decontam/
  imagedit.py    renders the main variant's edited pictures from data/decontam/images.json
  verify.py      text check against the wiki's rendered pages
  webui/         the web UI (server + static page); ./start.sh runs it
  models.py      hand-set multimodal table, model checks and test requests, daily quota lookup
  runner.py      OpenRouter client, agent loop, images for vision models, resuming, batches, scoring
  __main__.py    CLI
```
