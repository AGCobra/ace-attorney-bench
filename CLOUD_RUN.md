# Running the benchmark in the cloud

**The job:** run Nemotron Ultra, then Gemma 4 26B, both in text mode, one at a time, on free
models. You're done when `python3 -m aabench status` prints `ALL RUNS FINISHED` and the final
results are pushed to the `benchmark-run` branch.

## Ground rules

- **The key.** The OpenRouter key comes from the `OPENROUTER_API_KEY` environment variable.
  Never print, log, echo or commit it. Never commit a `.env` file.
- **Don't change the benchmark.** Leave `data/`, `aabench/env.py`, the system prompt, the tools
  and the run settings alone, so results stay comparable. If something looks broken, stop and
  tell the user. Don't patch it.
- **Free models only.** Use the IDs ending in `:free`. Never switch to paid model IDs.
- **Don't edit `results/` by hand.** The runner manages those files. Never delete or rewrite
  anything there.
- **One copy only.** Run one copy of the batch at a time. The daily free-request limit is shared
  by the whole key, so it also mustn't run anywhere else at the same time.

## Setup (every new session)

1. Check Python is 3.10 or newer, install the requirements, and confirm the key is there without
   printing it:

   ```bash
   python3 --version
   pip install -r requirements.txt
   python3 -c "from aabench.runner import load_api_key; load_api_key(); print('key found')"
   ```

2. Results are kept on the `benchmark-run` branch. Check it out, or create it the first time:

   ```bash
   git fetch origin
   git checkout benchmark-run 2>/dev/null || git checkout -b benchmark-run
   git pull --ff-only origin benchmark-run 2>/dev/null || true
   ```

If requests to openrouter.ai fail with network errors, the environment is probably blocking them.
Tell the user to allow `openrouter.ai` in the environment's network settings.

## Start (only once, when `results/batches/` doesn't exist yet)

```bash
nohup python3 -u -m aabench run \
  --models nvidia/nemotron-3-ultra-550b-a55b:free google/gemma-4-26b-a4b-it:free \
  --mode text --one-at-a-time --wait-for-quota > run.log 2>&1 &
```

This runs the main (decontaminated) benchmark, the default. Add `--variant og` to run the original
game text instead; a resumed batch keeps its variant.

The top of `run.log` shows a check table. Both models must have "tool call" under "Test request"
and `text` under "Mode". If either one says "not run", stop and tell the user why.

## Resume (every later session, or if the process died)

1. See where things stand. A run that is `interrupted`, `stopped` or `quota` needs resuming:

   ```bash
   python3 -m aabench status
   ```

2. Resume the batch:

   ```bash
   nohup python3 -u -m aabench run --resume results/batches/<batch id> > run.log 2>&1 &
   ```

The batch remembers its settings: one model at a time, and waiting for the daily limit.
Cross-examinations that were cut off continue exactly where they stopped. Nothing needs cleaning
up first.

## While it runs

- `python3 -m aabench status` shows each run's state, tasks finished and won, and today's free
  requests.
- **The daily limit is normal.** OpenRouter allows 1,000 free-model requests a day on this key,
  and the count resets at 00:00 UTC. A note like "Daily free-model request limit used up; waiting
  until it resets" is expected, and the run carries on by itself after the reset.
- **Rate limits and outages are retried automatically.** A run only gives up after 12 hours of
  continuous failures; its state then becomes `failing`. If that happens, report the error shown
  by `status`, then resume later.
- **Save progress to GitHub** at least hourly, whenever the daily limit is reached, and whenever a
  model finishes:

  ```bash
  git add results && git commit -m "results: $(date -u '+%F %H:%M') UTC" && git push origin benchmark-run
  ```

## If the session can't stay up until the next reset

1. Stop the run cleanly so the cross-examination in progress is saved. The run stops after its
   current model call, or at once if it's waiting for the limit:

   ```bash
   touch results/batches/<batch id>/STOP
   ```

2. Wait until `pgrep -f "aabench run"` shows nothing.
3. Commit and push:

   ```bash
   git add results && git commit -m "results: paused" && git push origin benchmark-run
   ```

The next session, or a daily scheduled run at about 00:10 UTC, then does Setup and Resume. If you
can create a scheduled routine, set one up to do that every day. If you can't, tell the user that
someone needs to start a session each day.

## When it's done

1. `python3 -m aabench status` prints `ALL RUNS FINISHED`.
2. Write the final summary and push it:

   ```bash
   python3 -m aabench summarize results/batches/<batch id>
   git add results && git commit -m "results: complete" && git push origin benchmark-run
   ```

3. Send the user the contents of `results/batches/<batch id>/summary.md`: each model's scores and
   the head-to-head table. Also send any notes or errors, and how many days the run took.

## What to expect

- Each model has 120 tasks at about 10–15 requests per task, so the pair needs roughly 3–4 days
  of free quota.
- Ultra runs first, and Gemma starts automatically when Ultra finishes.
- Google often rate-limits Gemma's free endpoint, so slow progress on Gemma is normal.
