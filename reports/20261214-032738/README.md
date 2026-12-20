# 0-shot scores and grading audit

**GPT-6.3 Astra leads the recorded 0-shot results** with 107/120 on renamed
testimony and 112/120 on the original. Correcting one exhibit mapping in an
offline replay raises those counts to 109 and 115.

## Recorded results

**0-shot** counts only wins with zero penalties. **Game Mode** counts all wins,
including recoveries from a penalty. Both scores come from the same interactive
runs. Each model used high reasoning on 120 matched text tasks per version.
Both tables rank models by the renamed 0-shot score.

| Model | Renamed · 0-shot | Original · 0-shot | Renamed · Game Mode | Original · Game Mode |
|---|---:|---:|---:|---:|
| GPT-6.3 Astra | **107/120 (89.17%)** | **112/120 (93.33%)** | 116/120 (96.67%) | 117/120 (97.50%) |
| GPT-6.2 Sol | **96/120 (80.00%)** | **98/120 (81.67%)** | 113/120 (94.17%) | 115/120 (95.83%) |
| GPT-6.1 Terra | **93/120 (77.50%)** | **89/120 (74.17%)** | 110/120 (91.67%) | 113/120 (94.17%) |
| Claude Fable 5.2 | **82/120 (68.33%)** | **80/120 (66.67%)** | 110/120 (91.67%) | 115/120 (95.83%) |
| GPT-6 Luna | **62/120 (51.67%)** | **62/120 (51.67%)** | 92/120 (76.67%) | 98/120 (81.67%) |

Fable's [original][fable-og] and [renamed][fable-main] runs predate the OpenAI
runs. On the renamed *Justice for All* subset, Fable scored 23/29 (79.3%) in
0-shot and 28/29 (96.6%) in Game Mode.

## Offline replay with the photo key corrected

| Model | Renamed · 0-shot | Original · 0-shot | Renamed · Game Mode | Original · Game Mode |
|---|---:|---:|---:|---:|
| GPT-6.3 Astra | **109/120 (90.83%)** | **115/120 (95.83%)** | 119/120 (99.17%) | 120/120 (100.00%) |
| GPT-6.2 Sol | **99/120 (82.50%)** | **101/120 (84.17%)** | 116/120 (96.67%) | 118/120 (98.33%) |
| GPT-6.1 Terra | **95/120 (79.17%)** | **91/120 (75.83%)** | 113/120 (94.17%) | 116/120 (96.67%) |
| Claude Fable 5.2 | **85/120 (70.83%)** | **83/120 (69.17%)** | 113/120 (94.17%) | 118/120 (98.33%) |
| GPT-6 Luna | **63/120 (52.50%)** | **64/120 (53.33%)** | 94/120 (78.33%) | 100/120 (83.33%) |

Across the five models, the replay adds **24 zero-penalty wins** and **28 Game
Mode wins**. Four of the newly successful episodes had already incurred a
penalty before the model presented the photo. For Astra, five of the six
recovered wins qualify for 0-shot. The replay leaves the recorded grades intact.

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

For each of the 1,200 episodes in this comparison, the audit first reproduced
the recorded tool replies, result, action count and penalties.
On copies of the three affected tasks in each of the original and renamed sets,
it replaced E2 with E6 only on correct branches explicitly labelled for the photo.
The audit stops at the first changed reply. Every changed reply immediately
solves the task. Later actions taken after the recorded penalty play no part in
the replay score. No additional model responses were generated.

### Why Astra still has a Game Mode loss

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

## Data and reproduction

The [score sheet](scores.csv) uses `clean` for 0-shot and `solved` for Game Mode.
The [episode results](episodes.csv) give the outcome, action count and penalties
before and after replay. The original version is labelled `og`, the renamed version
`main`. Each run allowed 40 actions, five penalties and 16,000 output tokens per turn.

See the [run notes](RUN_NOTES.md) for the [source revision][source], costs and
commands to reproduce the tables from saved tool calls without a model key.

[source]: https://github.com/AGCobra/ace-attorney-bench/tree/c55c52f6a40fa4a9ea5d14b54aef3481254543b8
[fable-og]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/results/anthropic_claude-fable-5.2/20261110-171652/summary.md
[fable-main]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/results/anthropic_claude-fable-5.2/20261110-171657/summary.md
[parser]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/aabench/parse.py#L335-L357
[grader]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/aabench/env.py#L185-L204
[photo1]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/data/raw/transcripts/Turnabout%20Samurai%20-%20Transcript%20-%20Part%202.wiki#L419-L468
[photo2]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/data/raw/transcripts/Turnabout%20Samurai%20-%20Transcript%20-%20Part%202.wiki#L1016-L1108
[photo3]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/data/raw/transcripts/Turnabout%20Samurai%20-%20Transcript%20-%20Part%206.wiki#L1943
[warning]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/data/raw/transcripts/The%20Stolen%20Turnabout%20-%20Transcript%20-%20Part%204.wiki#L4759-L4807
[prompt]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/aabench/runner.py#L155-L175
[resolution]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/data/raw/transcripts/The%20Stolen%20Turnabout%20-%20Transcript%20-%20Part%204.wiki#L5258-L5280
