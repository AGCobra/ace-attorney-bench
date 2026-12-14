# Alternate testimony

Each of the 120 text tasks is an independent counterfactual. The scene, witness and
starting Court Record come from the corresponding main task. A new account of the
incident changes the decisive fact or the inference the defense can draw. A change
in one episode does not carry forward to the next. These accounts and replies are
synthetic. The original and renamed datasets stay untouched.

In `pw1-01-01`, the witness now arrives at 5:20 PM, consistent with death between
4:15 and 5:15. He also says he switched on the ceiling light. The outage continued
until 6:15, so show E5 at statement 3. Showing E2 at statement 9 now costs a penalty.

## Offline use

```bash
python3 -m aabench list --variant counterfactual
python3 -m aabench show pw1-01-01 --variant counterfactual
python3 -m aabench play pw1-01-01 --variant counterfactual
python3 -m aabench oracle --variant counterfactual
python3 -m unittest discover -s tests
```

The compiler reads `data/counterfactual.txt` in main text task order. A block starts
with the paired ID, its objective and a private explanation shown only on success.
A line before the tilde supplies testimony, either new text or the source statement
index. The rest is the reply to a probe. The objective syntax is as follows.

* `E5@3` accepts exhibit E5 at statement 3. A P slot denotes a profile.
* `E4@+4` reveals the final line (marked with +) on probing statement 4. The player
  must show E4 against that newly revealed statement.
* `p1,3,4` requires probing all three statements in any order.
* `c2` opens a choice on probing statement 2. A final line beginning with
  `?2|` gives the question and three alternatives. The correct option is marked
  with an asterisk that the compiler removes. Such a line can also give a second
  solution to an evidence task.

The compiler discards the original branches, later record updates and original
resolution. The environment, action limits, scoring and outer prompt follow main.
The task mix is 67 evidence only, 34 probe only, 16 choice only and 3 allowing
evidence or a choice. There are 24 reveals. Tests check the original oracle path
on all three variants by slot and option number, require a clean new win, and
exercise alternative slots and choices. They cannot establish equal difficulty
or exclude every unintended semantic interpretation.

The new dialogue is generally shorter. The winning action type can change within
a pair. Compare solves and clean solves on shared IDs and examine attempts to use
the old solution. A change in solve rate alone cannot establish memorization.

## OpenAI batch comparison

`python3 scripts/openai_matrix.py` prepares or inspects an offline queue. The matrix
is GPT-6.3 Astra, GPT-6.2 Sol, GPT-6.1 Terra and GPT-6 Luna at high reasoning, with
the same seed-0 shuffle, 5 penalties, 40 actions, and 16,000 output tokens per turn.
Each model gets 120 tasks on each of og, main and counterfactual. This driver
only posts to OpenRouter's Batch API. The regular UI and CLI run commands use
other routing and should not be used for this comparison.

Before executing, verify that the OpenAI credential in the current OpenRouter
workspace covers these four models and blocks shared capacity. Keep that setting
in effect throughout the run. Provider pinning alone does not enforce BYOK.
After verifying the setting, run the following from the same checkout.

```bash
python3 scripts/openai_matrix.py --execute --confirmed-exclusive
```

Use a hidden terminal prompt or OPENROUTER_API_KEY. The runner pins OpenAI,
disables provider fallback, checks the batch billing flag and rejects conflicting
item flags. The first submission per model is one real task on each variant.
Subsequent batches continue the conversations using the standard episode runner.
It sleeps between polls. Each tool turn can require a separate asynchronous batch.

The local SQLite ledger in `.openai-batch/` controls the combined $200 limit.
It reserves the full output allowance plus a conservative input allowance and a
possible BYOK fee for outstanding requests. The byte estimate includes encrypted
reasoning fields. At 272,000 estimated input tokens the runner reserves the
long-context rate and continues with the complete request. On collection the
token estimate applies the premium only to individual prompts that actually
reach the threshold, even when the batch total exceeds it. The ledger uses the larger of
reported upstream cost and token-based cost, plus the OpenRouter charge. This is
a client-side spending guard and cannot cap unrelated account activity. The
driver stops when the next request cannot fit. Uncertain submissions keep their
reservation and require reconciliation with OpenRouter before any retry.

Place a STOP file in `.openai-batch/` to pause. Already submitted batches may
still complete and incur charges. Remove STOP and repeat the execution command
to resume with the same ledger. Preserve the ledger, including across checkout
changes. Starting with an empty ledger schedules a new paid evaluation.
`.openai-batch/progress.json` shows the counts and budget after each update.
Per-run configs, resumable records, episodes and summaries are under results/.
The SQLite file and API credential are never part of the tracked results.

### Publishing completed results

The publisher uses only the existing ledger and run files. It checks all 1,440
finished episodes against the original ledger, validates all batch costs and BYOK
flags, and checks the exported configs, task IDs and scores. It preserves all five
files in each run directory byte for byte, including provider response fields
retained by the runner. It also includes the final batch progress file, aggregate
billing and a Markdown comparison. The ledger itself stays local.

Use the UTC run timestamp from the results folder with
`python3 scripts/publish_openai_matrix.py --stamp YYYYMMDD-HHMMSS` for validation.
With `--push-from BASE` the publisher may make a single results commit on the
specified source commit of `codex/counterfactual-openai` and push it to the
original repository. It checks the committed bytes before pushing and verifies
the remote commit afterward. It never force pushes. Repeating the same invocation
after a network interruption verifies or retries the existing result commit.
