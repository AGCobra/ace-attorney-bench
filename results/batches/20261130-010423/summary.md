# Ace Attorney Bench — batch 20261130-010423

**main benchmark (renamed and reworded, no game or case titles).** 2 runs, at the same time, each on the same tasks in the same order (fixed shuffle, seed 0; tasks in both modes first, multimodal-only ones after). Max penalties 5, max actions 40. Only finished cross-examinations are scored; ones cut off by API failures or the daily free-request limit are continued when the batch is resumed.

## Every finished task

| Model | Mode | Finished | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. | State |
|---|---|---|---|---|---|---|---|---|
| deepseek/deepseek-v4.1-flash-1017 | text | 120/120 | 86 | 71.7% | 53.3% | 1.05 | 39.7% | finished |
| minimax/minimax-m3.1-flash | text | 46/120 (+6 cut off) | 32 | 69.6% | 39.1% | 1.435 | 16.7% | stopped |

## Head to head: the 46 task(s) every started run finished

| Model | Mode | Solved | Solve rate | Clean solve rate | Avg penalties |
|---|---|---|---|---|---|
| deepseek/deepseek-v4.1-flash-1017 | text | 34/46 | 73.9% | 60.9% | 0.804 |
| minimax/minimax-m3.1-flash | text | 32/46 | 69.6% | 39.1% | 1.435 |

Tasks: jfa-04-14, dd-02-06, aj-02-05, pw1-02-01, soj-02-02, jfa-04-16, tt-03-01, pw1-03-11, pw1-05-06, pw1-04-02, jfa-03-07, tt-02-05, pw1-03-12, tt-02-03, tt-03-03, pw1-03-05, tt-05-02, pw1-04-10, pw1-01-03, tt-03-04, pw1-02-06, dd-05-01, jfa-03-01, tt-04-05, aj-02-04, jfa-03-03, jfa-03-05, soj-04-01, tt-03-10, jfa-02-01, pw1-02-09, pw1-04-01, jfa-04-01, jfa-04-03, dd-03-01, tt-05-13, pw1-03-02, jfa-04-07, soj-02-06, tt-02-10, tt-05-10, jfa-01-04, pw1-03-08, pw1-03-09, soj-03-06, pw1-04-09

## Model checks

| Model | On OpenRouter | Tools | Images (OpenRouter) | Images (hand-set) | Test request | Mode |
|---|---|---|---|---|---|---|
| deepseek/deepseek-v4.1-flash-1017 | yes | yes | yes | — | tool call | text |
| minimax/minimax-m3.1-flash | yes | yes | yes | — | tool call | text |
