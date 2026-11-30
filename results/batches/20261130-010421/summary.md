# Ace Attorney Bench — batch 20261130-010421

**OG benchmark (original game text).** 2 runs, at the same time, each on the same tasks in the same order (fixed shuffle, seed 0; tasks in both modes first, multimodal-only ones after). Max penalties 5, max actions 40. Only finished cross-examinations are scored; ones cut off by API failures or the daily free-request limit are continued when the batch is resumed.

## Every finished task

| Model | Mode | Finished | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. | State |
|---|---|---|---|---|---|---|---|---|
| deepseek/deepseek-v4.1-flash-1017 | text | 120/120 | 98 | 81.7% | 53.3% | 1.35 | 37.9% | finished |
| minimax/minimax-m3.1-flash | text | 37/120 (+5 cut off) | 30 | 81.1% | 56.8% | 1.135 | 35.0% | stopped |

## Head to head: the 37 task(s) every started run finished

| Model | Mode | Solved | Solve rate | Clean solve rate | Avg penalties |
|---|---|---|---|---|---|
| deepseek/deepseek-v4.1-flash-1017 | text | 32/37 | 86.5% | 59.5% | 0.919 |
| minimax/minimax-m3.1-flash | text | 30/37 | 81.1% | 56.8% | 1.135 |

Tasks: jfa-04-14, dd-02-06, aj-02-05, pw1-02-01, soj-02-02, jfa-04-16, tt-03-01, pw1-03-11, pw1-05-06, pw1-04-02, jfa-03-07, tt-02-05, pw1-03-12, tt-02-03, tt-03-03, pw1-03-05, tt-05-02, pw1-04-10, pw1-01-03, tt-03-04, pw1-02-06, dd-05-01, jfa-03-01, tt-04-05, aj-02-04, jfa-03-03, jfa-03-05, soj-04-01, tt-03-10, jfa-02-01, pw1-02-09, pw1-04-01, jfa-04-01, dd-03-01, pw1-03-02, soj-02-06, tt-02-10

## Model checks

| Model | On OpenRouter | Tools | Images (OpenRouter) | Images (hand-set) | Test request | Mode |
|---|---|---|---|---|---|---|
| deepseek/deepseek-v4.1-flash-1017 | yes | yes | yes | — | tool call | text |
| minimax/minimax-m3.1-flash | yes | yes | yes | — | tool call | text |
