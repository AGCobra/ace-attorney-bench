# Ace Attorney Bench — batch 20261130-010423

**main benchmark (renamed and reworded, no game or case titles).** 2 runs, at the same time, each on the same tasks in the same order (fixed shuffle, seed 0; tasks in both modes first, multimodal-only ones after). Max penalties 5, max actions 40. Only finished cross-examinations are scored; ones cut off by API failures or the daily free-request limit are continued when the batch is resumed.

## Every finished task

| Model | Mode | Finished | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. | State |
|---|---|---|---|---|---|---|---|---|
| deepseek/deepseek-v4.1-flash-1017 | text | 5/120 (+6 cut off) | 5 | 100.0% | 100.0% | 0.0 | 100.0% | stopped |
| minimax/minimax-m3.1-flash | text | 2/120 (+5 cut off) | 2 | 100.0% | 100.0% | 0.0 | — | stopped |

## Head to head: the 1 task(s) every started run finished

| Model | Mode | Solved | Solve rate | Clean solve rate | Avg penalties |
|---|---|---|---|---|---|
| deepseek/deepseek-v4.1-flash-1017 | text | 1/1 | 100.0% | 100.0% | 0.0 |
| minimax/minimax-m3.1-flash | text | 1/1 | 100.0% | 100.0% | 0.0 |

Tasks: aj-02-05

## Model checks

| Model | On OpenRouter | Tools | Images (OpenRouter) | Images (hand-set) | Test request | Mode |
|---|---|---|---|---|---|---|
| deepseek/deepseek-v4.1-flash-1017 | yes | yes | yes | — | tool call | text |
| minimax/minimax-m3.1-flash | yes | yes | yes | — | tool call | text |
