# Ace Attorney Bench — batch 20261014-231646

1 runs, one at a time, in this order, each on the same tasks in the same order (fixed shuffle, seed 0; tasks in both modes first, multimodal-only ones after). Max penalties 5, max actions 40. Only finished cross-examinations are scored; ones cut off by API failures or the daily free-request limit are continued when the batch is resumed.

## Every finished task

| Model | Mode | Finished | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. | State |
|---|---|---|---|---|---|---|---|---|
| anthropic/claude-haiku-5.5 | text | 58/120 (+1 cut off) | 47 | 81.0% | 43.1% | 1.655 | 26.2% | stopped |

## Head to head: the 58 task(s) every started run finished

| Model | Mode | Solved | Solve rate | Clean solve rate | Avg penalties |
|---|---|---|---|---|---|
| anthropic/claude-haiku-5.5 | text | 47/58 | 81.0% | 43.1% | 1.655 |

Tasks: jfa-04-14, dd-02-06, aj-02-05, pw1-02-01, soj-02-02, jfa-04-16, tt-03-01, pw1-03-11, pw1-05-06, pw1-04-02, jfa-03-07, tt-02-05, pw1-03-12, tt-02-03, tt-03-03, pw1-03-05, tt-05-02, pw1-04-10, pw1-01-03, tt-03-04, pw1-02-06, dd-05-01, jfa-03-01, tt-04-05, aj-02-04, jfa-03-03, jfa-03-05, soj-04-01, tt-03-10, jfa-02-01, pw1-02-09, pw1-04-01, jfa-04-01, jfa-04-03, dd-03-01, tt-05-13, pw1-03-02, jfa-04-07, pw1-03-10, soj-02-06, tt-02-10, tt-05-10, jfa-01-04, pw1-03-08, pw1-02-04, dd-02-03, tt-05-15, pw1-03-09, soj-05-07, soj-03-06, pw1-04-09, jfa-01-03, jfa-04-10, tt-05-06, tt-05-14, pw1-03-04, pw1-03-03, dd-05-04

## Model checks

| Model | On OpenRouter | Tools | Images (OpenRouter) | Images (hand-set) | Test request | Mode |
|---|---|---|---|---|---|---|
| anthropic/claude-haiku-5.5 | yes | yes | yes | — | tool call | text |
