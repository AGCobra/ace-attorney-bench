# Ace Attorney Bench — batch 20261025-024422

**main benchmark (renamed and reworded, no game or case titles).** 3 runs, at the same time, each on the same tasks in the same order (fixed shuffle, seed 0; tasks in both modes first, multimodal-only ones after). Max penalties 5, max actions 40. Only finished cross-examinations are scored; ones cut off by API failures or the daily free-request limit are continued when the batch is resumed.

## Every finished task

| Model | Mode | Finished | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. | State |
|---|---|---|---|---|---|---|---|---|
| anthropic/claude-opus-5.5 | multimodal | 173/173 | 155 | 89.6% | 54.9% | 1.145 | 47.3% | finished |
| anthropic/claude-sonnet-5.5 | multimodal | 173/173 | 141 | 81.5% | 52.0% | 1.509 | 46.0% | finished |
| anthropic/claude-haiku-5.5 | multimodal | 173/173 | 120 | 69.4% | 41.6% | 1.867 | 30.8% | finished |

## Head to head: the 173 task(s) every started run finished

| Model | Mode | Solved | Solve rate | Clean solve rate | Avg penalties |
|---|---|---|---|---|---|
| anthropic/claude-opus-5.5 | multimodal | 155/173 | 89.6% | 54.9% | 1.145 |
| anthropic/claude-sonnet-5.5 | multimodal | 141/173 | 81.5% | 52.0% | 1.509 |
| anthropic/claude-haiku-5.5 | multimodal | 120/173 | 69.4% | 41.6% | 1.867 |

Tasks: jfa-04-14, dd-02-06, aj-02-05, pw1-02-01, soj-02-02, jfa-04-16, tt-03-01, pw1-03-11, pw1-05-06, pw1-04-02, jfa-03-07, tt-02-05, pw1-03-12, tt-02-03, tt-03-03, pw1-03-05, tt-05-02, pw1-04-10, pw1-01-03, tt-03-04, pw1-02-06, dd-05-01, jfa-03-01, tt-04-05, aj-02-04, jfa-03-03, jfa-03-05, soj-04-01, tt-03-10, jfa-02-01, pw1-02-09, pw1-04-01, jfa-04-01, jfa-04-03, dd-03-01, tt-05-13, pw1-03-02, jfa-04-07, pw1-03-10, soj-02-06, tt-02-10, tt-05-10, jfa-01-04, pw1-03-08, pw1-02-04, dd-02-03, tt-05-15, pw1-03-09, soj-05-07, soj-03-06, pw1-04-09, jfa-01-03, jfa-04-10, tt-05-06, tt-05-14, pw1-03-04, pw1-03-03, dd-05-04, jfa-04-15, tt-04-01, pw1-02-02, tt-03-11, tt-03-12, jfa-02-08, pw1-05-16, tt-05-03, tt-01-06, pw1-01-01, dd-06-03, pw1-02-10, pw1-01-02, tt-05-11, pw1-02-05, soj-04-04, tt-02-02, jfa-04-13, soj-05-08, tt-02-06, pw1-04-06, tt-03-07, jfa-02-06, jfa-04-11, dd-03-06, tt-05-07, tt-02-08, jfa-04-17, jfa-02-10, tt-05-05, pw1-02-07, soj-04-07, jfa-02-05, pw1-03-07, tt-03-05, tt-05-09, tt-02-04, jfa-01-01, tt-03-09, pw1-03-01, tt-05-17, aj-02-09, jfa-01-05, pw1-03-06, tt-01-07, pw1-04-07, tt-03-02, jfa-03-04, tt-01-02, jfa-02-04, dd-04-01, aj-02-07, jfa-04-04, tt-01-04, tt-02-01, jfa-01-02, pw1-02-03, jfa-04-08, soj-03-02, aj-02-01, jfa-04-02, dd-05-03, tt-01-05, soj-05-06, jfa-02-09, dd-02-02, dd-01-02, tt-05-04, tt-03-13, dd-06-04, soj-05-09, jfa-04-06, soj-06-01, soj-05-12, dd-03-02, aj-04-08, jfa-03-06, jfa-02-03, soj-06-08, pw1-02-08, pw1-04-04, dd-04-02, tt-03-06, aj-01-03, dd-03-04, soj-05-10, pw1-04-08, tt-05-08, pw1-04-05, dd-04-03, tt-05-16, jfa-04-12, soj-06-03, jfa-03-09, tt-04-07, tt-01-01, soj-04-06, tt-02-09, pw1-04-03, tt-01-03, jfa-04-09, tt-04-02, soj-03-05, dd-05-02, soj-06-05, jfa-02-07, soj-03-01, tt-03-14, pw1-05-03, tt-04-06, soj-05-03, soj-03-07, soj-04-02, dd-01-04, aj-01-04

## Model checks

| Model | On OpenRouter | Tools | Images (OpenRouter) | Images (hand-set) | Test request | Mode |
|---|---|---|---|---|---|---|
| anthropic/claude-haiku-5.5 | yes | yes | yes | — | tool call, image read | multimodal |
| anthropic/claude-sonnet-5.5 | yes | yes | yes | — | tool call, image read | multimodal |
| anthropic/claude-opus-5.5 | yes | yes | yes | — | tool call, image read | multimodal |
