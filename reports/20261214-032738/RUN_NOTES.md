# OpenAI run notes

Four models each ran 120 text tasks in three versions, for **1,440 episodes**.
Each used high reasoning, up to 16,000 output tokens per turn and 40 actions
per episode. A fifth penalty ended the episode.

## Results

Arrows show recorded wins → [replay wins](README.md) across all three
versions. **0-shot** counts penalty-free wins. **Game Mode** counts
every win.

| Model | 0-shot / 360 | Game Mode / 360 | Counterfactual 0-shot / 120 |
|---|---:|---:|---:|
| GPT-6.3 Astra | 339 → 344 | 353 → 359 | 120 |
| GPT-6.2 Sol | 310 → 316 | 348 → 354 | 116 |
| GPT-6.1 Terra | 302 → 306 | 343 → 349 | 120 |
| GPT-6 Luna | 237 → 240 | 310 → 314 | 113 |

The [counterfactual tasks][cf] change the decisive fact or inference and
usually have shorter dialogue. Every model won all 120 in Game Mode, so these
scores alone tell us little about memorization. The photo correction had no
effect on this set.

## Cost and routing

All scored turns used OpenAI BYOK through OpenRouter. The [runs](runs/) include
8,945 turns from 146 settled batches and 67 regular API turns to finish Luna's
last ten episodes. See the [checkpoints](batch-checkpoints/) and
[continuation log](luna-continuation.json).

Upstream cost was **$15.6445** in total ($15.5862 batch and $0.0582 regular,
rounded separately). OpenRouter charged $0 extra. This excludes Fable and any
later charges for an unscored ten-request batch still pending on 2026-12-20
at 01:27 UTC.

## Verify the scores

From the repository root, use Python 3.10+ to check both CSVs against 1,680
saved episodes, including 240 from Fable. The replay needs no API key.

```sh
git fetch origin codex/counterfactual-openai
git worktree add --detach ../ace-audit-source c55c52f6a40fa4a9ea5d14b54aef3481254543b8
python3 reports/20261214-032738/replay.py --benchmark ../ace-audit-source
```

[cf]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/COUNTERFACTUAL.md
