# 0-shot scores and grading audit

The [leaderboard](../../README.md) scores **115 of 120 questions** in both versions.
We checked what a player could see before answering, including testimony,
follow-up dialogue and item inspections. We kept a question whenever those
clues supported a winning move, even if the full explanation came later.

The [question review](task_review.csv) lists all 120 decisions and spoilers.
We replayed each retained example without penalties in both versions.
In the renamed version, read `press` as `probe` and `present` as `show`.

**0-shot** counts wins with zero penalties. **Game Mode** counts all wins.
The [score sheet](leaderboard.csv) gives the win counts and run IDs for both tables.

## High reasoning on both versions

| Model | Renamed · 0-shot | Original · 0-shot | Renamed · Game Mode | Original · Game Mode |
|---|---:|---:|---:|---:|
| GPT-6.3 Astra | 92.17% | 95.65% | 100.00% | 100.00% |
| GPT-6.2 Sol | 82.61% | 83.48% | 97.39% | 98.26% |
| GPT-6.1 Terra | 80.00% | 76.52% | 94.78% | 96.52% |
| Claude Fable 5.2 | 70.43% | 68.70% | 94.78% | 99.13% |
| GPT-6 Luna | 53.91% | 53.91% | 80.00% | 84.35% |
| Claude Opus 5.5 | 52.17% | 34.78% | 88.70% | 86.96% |
| Claude Sonnet 5.5 | 50.43% | 53.91% | 82.61% | 83.48% |
| Claude Haiku 5.5 | 46.09% | 38.26% | 73.91% | 76.52% |
| Claude Opus 4.5 | 40.00% | 40.87% | 69.57% | 78.26% |
| Claude Sonnet 4.5 | 26.09% | 45.22% | 57.39% | 67.83% |

## Other Claude runs

These runs cover the same 115 renamed questions. No original runs were available at these settings.

| Model | Reasoning | 0-shot | Game Mode |
|---|---|---:|---:|
| Claude Opus 5 | Off | 68.70% (79/115) | 84.35% (97/115) |
| Claude Opus 4.5 | Off | 39.13% (45/115) | 74.78% (86/115) |
| Claude Opus 5.5 | Low | 36.52% (42/115) | 86.96% (100/115) |

## Grading audit

<details>
<summary>Original five-model audit on all 120 questions, recorded → replay</summary>

The replay corrected only the photo answer key. The [saved scores](scores.csv)
and [episode results](episodes.csv) retain all 120 questions per version.

| Model | Renamed · 0-shot | Original · 0-shot | Renamed · Game Mode | Original · Game Mode |
|---|---:|---:|---:|---:|
| GPT-6.3 Astra | 89.17% → 90.83% | 93.33% → 95.83% | 96.67% → 99.17% | 97.50% → 100.00% |
| GPT-6.2 Sol | 80.00% → 82.50% | 81.67% → 84.17% | 94.17% → 96.67% | 95.83% → 98.33% |
| GPT-6.1 Terra | 77.50% → 79.17% | 74.17% → 75.83% | 91.67% → 94.17% | 94.17% → 96.67% |
| Claude Fable 5.2 | 68.33% → 70.83% | 66.67% → 69.17% | 91.67% → 94.17% | 95.83% → 98.33% |
| GPT-6 Luna | 51.67% → 52.50% | 51.67% → 53.33% | 76.67% → 78.33% | 81.67% → 83.33% |

Fable's [renamed][fable-main] and [original][fable-og] runs predate the OpenAI
runs. Its 79.3% 0-shot score covers only the renamed *Justice for All* subset
(23 of 29 tasks).

</details>

## Three questions with the wrong answer key

The [parser][parser] cut `Powers's(?) Photo` (E6) at the first parenthesis.
It matched the remaining name to `Powers's Letter` (E2), so the [grader][grader]
penalized the correct photo. The same error affected Bolton in the renamed set.

For the five models above, we reproduced all 1,200 episodes, then changed only the answer key
for the photo in [pw1-03-01][photo1], [pw1-03-03][photo2] and [pw1-03-12][photo3]
in both versions. Each replay stopped at the first changed response, which
always awarded a win. We made no new model calls and kept the recorded grades.

In the full 120-question replay, the correction added **24 zero-penalty wins** and **28 Game Mode wins**.
In four of those episodes, the model had already taken a penalty.

## Two questions with missing clues

In `tt-02-10`, *The Last Testimony*, the player gets one chance to press a
statement. Only statement 9 about the costume wins. Astra chose it in the
original. In the renamed version it pressed statement 6 about the buzzer and
lost immediately, even with zero penalties.

The [prompt][prompt] omits the [one-chance warning][warning] and a
[key fact][resolution]. The costume came up that morning while the witness
was on trial next door.

In `tt-04-01`, *Summary of the Incident*, the victim's note specifies a white
scarf. The [detective announces a trunk photo][trunk], but neither version
adds it to the Court Record. The [solution][scarf] depends on seeing that
the scarf is missing. No available dialogue gives that observation.

## Why we kept *Wocky's Plan*

In `aj-02-07`, three profiles say `???` and share a portrait. The descriptions
still distinguish the woman in the park from the detective and the man.
The witness's access to the gun points to the woman, and selecting `P6` works
in both versions even though typing her name fails.

[Run notes and reproduction](RUN_NOTES.md)

[trunk]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/data/raw/transcripts/Turnabout%20Beginnings%20-%20Transcript.wiki#L611-L637
[scarf]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/data/raw/transcripts/Turnabout%20Beginnings%20-%20Transcript.wiki#L846-L855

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
