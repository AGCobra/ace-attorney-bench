# Ace Attorney Bench — batch 20261014-234931

2 runs, at the same time, each on the same tasks in the same order (fixed shuffle, seed 0; tasks in both modes first, multimodal-only ones after). Max penalties 5, max actions 40. Only finished cross-examinations are scored; ones cut off by API failures or the daily free-request limit are continued when the batch is resumed.

## Every finished task

| Model | Mode | Finished | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. | State |
|---|---|---|---|---|---|---|---|---|
| anthropic/claude-sonnet-5.5 | text | 23/120 (+1 cut off) | 18 | 78.3% | 47.8% | 1.565 | 35.3% | stopped |
| anthropic/claude-opus-5.5 | text | 13/120 (+1 cut off) | 9 | 69.2% | 38.5% | 2.154 | 20.0% | stopped |

## Head to head: the 13 task(s) every started run finished

| Model | Mode | Solved | Solve rate | Clean solve rate | Avg penalties |
|---|---|---|---|---|---|
| anthropic/claude-sonnet-5.5 | text | 10/13 | 76.9% | 53.8% | 1.538 |
| anthropic/claude-opus-5.5 | text | 9/13 | 69.2% | 38.5% | 2.154 |

Tasks: jfa-04-14, dd-02-06, aj-02-05, pw1-02-01, soj-02-02, jfa-04-16, tt-03-01, pw1-03-11, pw1-05-06, pw1-04-02, jfa-03-07, tt-02-05, pw1-03-12

## Model checks

| Model | On OpenRouter | Tools | Images (OpenRouter) | Images (hand-set) | Test request | Mode |
|---|---|---|---|---|---|---|
| anthropic/claude-sonnet-5.5 | yes | yes | yes | — | tool call | text |
| anthropic/claude-opus-5.5 | yes | yes | yes | — | tool call | text |
