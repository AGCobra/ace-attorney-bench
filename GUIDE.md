# Ace Attorney Bench guide

[Leaderboard](README.md) · [Grading audit](reports/20261214-032738/README.md) · [Cloud runs](CLOUD_RUN.md)

## Try a case

Use Python 3.10+ from the repository root. You can inspect the opening prompt
or play a cross-examination yourself without an API key.

```sh
python3 -m pip install -r requirements.txt
python3 -m aabench show pw1-01-01
python3 -m aabench play pw1-01-01
```

You start with the witness's testimony and a Court Record containing the
evidence and profiles available at that point in the trial.

| Action | What it does |
|---|---|
| `press(statement)` | Question the witness. This can reveal new statements or choices. |
| `inspect(item)` | Read a document or examine an image. |
| `present(evidence, statement)` | Challenge a statement with evidence. Omit the statement when asked for an item directly. |
| `choose(option)` | Select a dialogue option. |

A win means reaching the next part of the trial. Some witnesses have nothing
to contradict yet. Pressing the right statements can be enough to win.

## Results and scoring

**0-shot** is the share of scored episodes won with zero penalties.
**Game Mode** counts every win on those episodes. Both allow multiple
actions. A model that wins 9 of 10 episodes with penalties in 2 of its wins
scores 70% in 0-shot and 90% in Game Mode.

A wrong presentation costs a penalty. By default, the fifth penalty or 40 actions
without a win ends the episode. Some mistakes cause an immediate loss.
Interrupted episodes only count once finished.

The [leaderboard](README.md) ranks models by 0-shot on the renamed tasks.
Text runs keep all 120 episodes. Scoring skips `pw1-03-01`, `pw1-03-03`,
`pw1-03-12`, `tt-02-10` and `tt-04-01` in both versions, leaving 115.
The [question review](reports/20261214-032738/task_review.csv) explains each decision.

The runner on this branch uses the original text. The [evaluation revision][source]
also supports renamed tasks. These keep the same contradictions, omit game
and case titles, and rename `press` to `probe` and `present` to `show`.

## Run a model

Set `OPENROUTER_API_KEY` in your environment or a local `.env` file. Launch
`./start.sh` to watch live runs and replay episodes at `http://127.0.0.1:8765`,
or start a small run from the terminal.

```sh
python3 -m aabench run --mode text --ids pw1-01-01
python3 -m aabench run --help
```

The default model is `nvidia/nemotron-3-ultra-550b-a55b:free`. Use `--model`
for another OpenRouter ID or `--models` for a batch. The runner checks tool
support and sends a small test request before starting. Use `--games`, `--ids`
or `--sample 10 --seed 0` to select tasks.

| Input mode | Tasks | Images |
|---|---:|---|
| `--mode text` | 120 (115 scored) | Written descriptions. Omits 53 image-answer tasks. |
| `--mode multimodal` | 173 | Actual images, with full-resolution tiles for large ones. |

The default, `--mode auto`, selects multimodal for vision models. Use
`--mode text --reasoning-effort high` to match the leaderboard settings.

## Review or resume

Runs live in `results/<model>/<run-id>/`. Start with `summary.md` for scores
or `episodes.jsonl` for complete conversations. The JSON summaries use
`clean_solve_rate` for 0-shot and `solve_rate` for Game Mode. Batch summaries
also compare models on the tasks every started run has finished.

| Command | Purpose |
|---|---|
| `python3 -m aabench status` | Check the latest batch and remaining free requests. |
| `python3 -m aabench run --resume DIR` | Continue a saved run or batch from its checkpoints. |
| `python3 -m aabench summarize DIR` | Recompute scores from finished episodes. |

Replace `DIR` with the run directory or `results/batches/<batch-id>/`.
Use `--wait-for-quota` to wait for the daily free-request limit to reset.

## Data and checks

The [Ace Attorney Wiki](https://aceattorney.fandom.com) supplies the transcripts
and Court Records for the [six mainline Ace Attorney games](README.md).
The benchmark excludes interactions such as rotating 3D evidence or pointing
at a location on a map.

Run `python3 -m aabench oracle` to check for winning paths and
`python3 -m aabench verify` to compare displayed text with the wiki.
A winning path can still rely on an incorrect answer key. The [grading audit](reports/20261214-032738/README.md)
documents one such error and a missing trial instruction.

Compare both versions on 115 questions in the [0-shot](charts/zero_shot.svg)
and [Game Mode](charts/game_mode.svg) charts. The earlier release-date charts
for [0-shot](charts/release_main.png) and [Game Mode](charts/release_game_mode.png)
use all 120 renamed questions.

[source]: https://github.com/AGCobra/ace-attorney-bench/tree/c55c52f6a40fa4a9ea5d14b54aef3481254543b8
