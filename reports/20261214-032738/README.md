# OpenAI high-reasoning scores and grading audit

**Astra solved 353 of 360 episodes as recorded (98.06%).** Replaying the same actions
with one exhibit mapping corrected raises that to **359 of 360 (99.72%)**. All six
changed results are from *Turnabout Samurai*. The remaining loss involves a
one-chance rule missing from the prompt. It stays a loss in both score sets.

This snapshot covers **1,430 of 1,440 OpenAI episodes** as of 2026-12-20 00:59 UTC.
Luna still had seven original and three renamed episodes in progress. Both tables
use finished episodes as denominators. The [experiment branch][experiment] hosts
the runner and is the destination for the final batch export.

## Recorded scores

Each cell gives solves over finished episodes and the solve rate. A clean solve
requires zero penalties. The [score sheet](scores.csv) includes both counts and
rates for solves and clean solves. [Episode results](episodes.csv) list the
outcome, action count and penalties for every finished task in both score sets.

| Model, high reasoning | Original | Renamed | Counterfactual |
|---|---:|---:|---:|
| GPT-6.3 Astra | 117/120 (97.50%) | 116/120 (96.67%) | 120/120 (100%) |
| GPT-6.2 Sol | 115/120 (95.83%) | 113/120 (94.17%) | 120/120 (100%) |
| GPT-6.1 Terra | 113/120 (94.17%) | 110/120 (91.67%) | 120/120 (100%) |
| GPT-6 Luna | 96/113 (84.96%) | 92/117 (78.63%) | 120/120 (100%) |
| Claude Fable 5.2, prior runs | 115/120 (95.83%) | 110/120 (91.67%) | — |

Fable's [original][fable-og] and [renamed][fable-main] runs predate this matrix.
The 79.3% figure for Fable is its **clean solve rate on renamed Justice for All**
(23/29). It solved 28/29 on that subset with penalties allowed. There is no Fable
counterfactual run in this comparison.

All four OpenAI models solved all 120 [counterfactuals][cf]. Astra and Terra
did so without penalties, Sol had 116 clean solves and Luna had 113. These
synthetic tasks change the decisive fact or inference and generally have shorter
dialogue. The ceiling on this set limits comparisons of difficulty and memory.

## Offline replay with the photo key corrected

| Model, high reasoning | Original | Renamed | Counterfactual |
|---|---:|---:|---:|
| GPT-6.3 Astra | 120/120 (100%) | 119/120 (99.17%) | 120/120 (100%) |
| GPT-6.2 Sol | 118/120 (98.33%) | 116/120 (96.67%) | 120/120 (100%) |
| GPT-6.1 Terra | 116/120 (96.67%) | 113/120 (94.17%) | 120/120 (100%) |
| GPT-6 Luna | 98/113 (86.73%) | 94/117 (80.34%) | 120/120 (100%) |
| Claude Fable 5.2, prior runs | 118/120 (98.33%) | 113/120 (94.17%) | — |

The replay changes **28 losses into wins** across the five models. Astra, Sol,
Terra and Fable each gain six. Luna gains four. Its two attempts on `pw1-03-12`
remain losses. The benchmark and recorded exports retain their original grades.

### Why the photo was rejected

The [source dialogue][photo1] calls for `Powers's(?) Photo` (E6). The
[parser][parser] removes everything from the first opening parenthesis to discard
conditions such as “after pressing”. That leaves `Powers's`, which the item
matcher resolves to `Powers's Letter` (E2). The renamed data carries the same
error for Bolton. The [grader][grader] checks the stored item list, so it
penalizes presentation of the photo on the correct statement. An oracle that
follows that list can win with the letter and miss the defect.

The table shows the first action where Astra's feedback changes. Statement numbers
are the ones the player saw. In the last row, pressing statement 6 and pressing
harder reveals statement 7, stored internally as index 8.

| Task | Testimony | Statement | Original action | Renamed action |
|---|---|---:|---:|---:|
| [pw1-03-01][photo1] | Witness's Account | 8 | 2 | 3 |
| [pw1-03-03][photo2] | Witness's Account, cont. | 3 | 1 | 6 |
| [pw1-03-12][photo3] | After Finding the Body | 7 | 5 | 7 |

For each of the 1,670 finished episodes, including 240 from Fable, the audit
first reproduced the recorded tool replies, result, action count and penalties.
On copies of the three affected tasks in each of the original and renamed sets,
it replaced E2 with E6 only on correct branches explicitly labelled for the photo.
The audit stops at the first changed reply. Every changed reply immediately
solves the task. Later actions taken after the recorded penalty play no part in
the replay score. No additional model responses were generated.

### Why the last Astra loss still counts

In `tt-02-10`, *The Last Testimony*, Astra pressed statement 9 about the costume
in the original and won. In the renamed version it inspected four items, then
probed statement 6 about the buzzer and immediately lost with zero penalties.
Testing each of the 11 possible first presses in a fresh environment confirmed
that only statement 9 succeeds in either version.

The [lead-in][warning] explains how the witness knew about the buzzer, directs
the player to press and warns that there is only one chance. The [initial
prompt][prompt] omits this exchange. Inspecting every item also fails to surface
the warning. The [resolution][resolution] relies on a further fact about who could
know about the disguise. It came up in court that morning while the witness was
on trial next door. These omissions make the question harder to judge from the
supplied text. They do not establish which action Astra would have taken with
the missing context.

### Recommended changes

1. Match full exhibit labels before removing trailing conditions. Rebuild both
   datasets and test that the photo succeeds and the letter fails on each affected
   branch, including the revealed statement.
2. Supply the one-chance rule and relevant prior facts without identifying the
   winning line. Version that prompt change separately and evaluate it in fresh
   runs. Replaying old choices cannot measure the effect of new information.

## Run details and reproduction

The [unmodified OpenAI exports](runs/) contain each configuration, both transcript
files and both summaries. The same 120 text task IDs were used for original
(`og`), renamed (`main`) and counterfactual. All runs used high reasoning,
a 40-action limit, five penalties and up to 16,000 output tokens per turn.

OpenAI ran through OpenRouter Batch. All 146 settled batches reported BYOK, as
did every exported OpenAI turn. At this snapshot the reported upstream cost was
$15.5862, the OpenRouter charge was $0 and the runner's conservative budget
estimate was $25.7587. These interim totals exclude the outstanding batch and
the earlier Fable runs.

To check the CSVs, run these commands from the repository root. The separate
checkout supplies the [exact benchmark revision][source] and saved Fable records.
After that checkout, the [replay](replay.py) runs locally without a model key.
Use Python 3.10 or later with assertions enabled.

```sh
git fetch origin codex/counterfactual-openai
git worktree add --detach ../ace-audit-source c55c52f6a40fa4a9ea5d14b54aef3481254543b8
python3 reports/20261214-032738/replay.py --benchmark ../ace-audit-source
```

[experiment]: https://github.com/AGCobra/ace-attorney-bench/tree/codex/counterfactual-openai
[source]: https://github.com/AGCobra/ace-attorney-bench/tree/c55c52f6a40fa4a9ea5d14b54aef3481254543b8
[fable-og]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/results/anthropic_claude-fable-5.2/20261110-171652/summary.md
[fable-main]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/results/anthropic_claude-fable-5.2/20261110-171657/summary.md
[cf]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/COUNTERFACTUAL.md
[parser]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/aabench/parse.py#L335-L357
[grader]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/aabench/env.py#L185-L204
[photo1]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/data/raw/transcripts/Turnabout%20Samurai%20-%20Transcript%20-%20Part%202.wiki#L419-L468
[photo2]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/data/raw/transcripts/Turnabout%20Samurai%20-%20Transcript%20-%20Part%202.wiki#L1016-L1108
[photo3]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/data/raw/transcripts/Turnabout%20Samurai%20-%20Transcript%20-%20Part%206.wiki#L1943
[warning]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/data/raw/transcripts/The%20Stolen%20Turnabout%20-%20Transcript%20-%20Part%204.wiki#L4759-L4807
[prompt]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/aabench/runner.py#L155-L175
[resolution]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/data/raw/transcripts/The%20Stolen%20Turnabout%20-%20Transcript%20-%20Part%204.wiki#L5258-L5280
