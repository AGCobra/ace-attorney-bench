# Running the benchmark in the cloud

This example runs Nemotron Ultra, then Gemma 4 26B, on 120 text tasks each.
Use only the listed free models and run one copy at a time. Keep the benchmark,
prompts and settings fixed so scores stay comparable.

## Set up

Use Python 3.10+ and set `OPENROUTER_API_KEY` in the environment. Keep the key
out of logs and Git. Run these commands from the repository root. If the branch
is new, replace the switch and pull commands with `git switch -c benchmark-run`.

```sh
git fetch origin
git switch benchmark-run
git pull --ff-only origin benchmark-run
python3 -m pip install -r requirements.txt
python3 -m aabench status
```

## Start or resume

If a batch already exists, resume it below. For a new batch, run this once
and check `run.log` for a successful tool test in text mode for both models.

```sh
nohup python3 -u -m aabench run \
  --models nvidia/nemotron-3-ultra-550b-a55b:free google/gemma-4-26b-a4b-it:free \
  --mode text --one-at-a-time --wait-for-quota > run.log 2>&1 &
```

Use `python3 -m aabench status` to check progress. A live process waits through
the daily quota reset. If the process stopped, resume its saved conversations
with the batch directory name in place of `BATCH_ID`.

```sh
nohup python3 -u -m aabench run --resume results/batches/BATCH_ID >> run.log 2>&1 &
```

To pause, run `touch results/batches/BATCH_ID/STOP` and wait for the runner to
save the current turn before shutting down. Leave the files in `results/` intact.

## Save and finish

Push progress hourly, at the daily limit and when each model finishes.
Review the staged files before committing.

```sh
git add results
git diff --cached --stat
git commit -m "Save benchmark progress"
git push origin benchmark-run
```

When status shows `ALL RUNS FINISHED`, run
`python3 -m aabench summarize results/batches/BATCH_ID` and push the final results.
Share the batch's `summary.md` with [0-shot first](GUIDE.md#results-and-scoring),
Game Mode second, the head-to-head comparison and any errors.
