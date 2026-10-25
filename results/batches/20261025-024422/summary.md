# Ace Attorney Bench — batch 20261025-024422

**main benchmark (renamed and reworded, no game or case titles).** 3 runs, at the same time, each on the same tasks in the same order (fixed shuffle, seed 0; tasks in both modes first, multimodal-only ones after). Max penalties 5, max actions 40. Only finished cross-examinations are scored; ones cut off by API failures or the daily free-request limit are continued when the batch is resumed.

## Every finished task

| Model | Mode | Finished | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. | State |
|---|---|---|---|---|---|---|---|---|
| anthropic/claude-sonnet-5.5 | multimodal | 58/173 | 57 | 98.3% | 96.5% | 0.017 | 97.4% | running |
| anthropic/claude-opus-5.5 | multimodal | 173/173 | 155 | 89.6% | 54.9% | 1.145 | 47.3% | finished |
| anthropic/claude-haiku-5.5 | multimodal | 138/173 | 115 | 83.3% | 52.2% | 1.377 | 40.7% | running |

## Head to head: the 56 task(s) every started run finished

| Model | Mode | Solved | Solve rate | Clean solve rate | Avg penalties |
|---|---|---|---|---|---|
| anthropic/claude-sonnet-5.5 | multimodal | 55/56 | 98.2% | 96.4% | 0.018 |
| anthropic/claude-haiku-5.5 | multimodal | 54/56 | 96.4% | 75.0% | 0.464 |
| anthropic/claude-opus-5.5 | multimodal | 54/56 | 96.4% | 76.8% | 0.393 |

Tasks: dd-02-06, aj-02-05, pw1-02-01, soj-02-02, pw1-03-11, tt-05-02, pw1-01-03, pw1-02-06, dd-05-01, soj-04-01, tt-03-10, pw1-02-09, pw1-04-01, dd-03-01, jfa-04-07, soj-02-06, tt-02-10, tt-05-10, jfa-01-04, pw1-03-08, dd-02-03, pw1-03-09, soj-03-06, pw1-04-09, jfa-01-03, pw1-03-04, pw1-02-02, tt-03-12, pw1-01-01, pw1-02-10, pw1-01-02, pw1-02-05, jfa-02-05, pw1-03-07, jfa-01-01, aj-02-09, pw1-04-07, tt-01-04, tt-02-01, pw1-02-03, aj-02-01, jfa-04-02, dd-02-02, jfa-04-06, soj-05-12, jfa-03-06, dd-04-02, tt-03-06, tt-05-08, dd-04-03, soj-04-06, pw1-04-03, jfa-04-09, soj-06-05, soj-04-02, aj-01-04

## Model checks

| Model | On OpenRouter | Tools | Images (OpenRouter) | Images (hand-set) | Test request | Mode |
|---|---|---|---|---|---|---|
| anthropic/claude-haiku-5.5 | yes | yes | yes | — | tool call, image read | multimodal |
| anthropic/claude-sonnet-5.5 | yes | yes | yes | — | tool call, image read | multimodal |
| anthropic/claude-opus-5.5 | yes | yes | yes | — | tool call, image read | multimodal |
