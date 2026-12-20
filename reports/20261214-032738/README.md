# 0-shot scores and grading audit

The [leaderboard](../../README.md) scores **116 of 120 questions** in both versions.
We excluded the three photo questions and *The Last Testimony* for every model,
even when it answered correctly.

**0-shot** counts wins with zero penalties. **Game Mode** counts all wins.
All models used high reasoning.

| Model | Renamed · 0-shot | Original · 0-shot | Renamed · Game Mode | Original · Game Mode |
|---|---:|---:|---:|---:|
| GPT-6.3 Astra | 92.24% | 95.69% | 100.00% | 100.00% |
| GPT-6.2 Sol | 82.76% | 83.62% | 97.41% | 98.28% |
| GPT-6.1 Terra | 80.17% | 75.86% | 94.83% | 96.55% |
| Claude Fable 5.2 | 70.69% | 68.97% | 94.83% | 99.14% |
| GPT-6 Luna | 53.45% | 53.45% | 79.31% | 84.48% |

<details>
<summary>All 120 questions before exclusions, recorded → replay</summary>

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

## Why the grader rejected the photo

The [parser][parser] cut `Powers's(?) Photo` (E6) at the first parenthesis.
It matched the remaining name to `Powers's Letter` (E2), so the [grader][grader]
penalized the correct photo. The same error affected Bolton in the renamed set.

We reproduced all 1,200 recorded episodes, then changed only the answer key
for the photo in [pw1-03-01][photo1], [pw1-03-03][photo2] and [pw1-03-12][photo3]
in both versions. Each replay stopped at the first changed response, which
always awarded a win. We made no new model calls and kept the recorded grades.

The correction added **24 zero-penalty wins** and **28 Game Mode wins**.
In four of those episodes, the model had already taken a penalty.

## Why we excluded *The Last Testimony*

In `tt-02-10`, *The Last Testimony*, the player gets one chance to press a
statement. Only statement 9 about the costume wins. Astra chose it in the
original. In the renamed version it pressed statement 6 about the buzzer and
lost immediately, even with zero penalties.

The [prompt][prompt] omits the [one-chance warning][warning] and a
[key fact][resolution]. The costume came up that morning while the witness
was on trial next door. The replay preserves the loss because we cannot know
what Astra would have chosen with that context.

[Run notes and reproduction](RUN_NOTES.md)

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
