# Ace Attorney Bench — batch 20261015-145849

**main benchmark (renamed and reworded, no game or case titles).** 3 runs, at the same time, each on the same tasks in the same order (fixed shuffle, seed 0; tasks in both modes first, multimodal-only ones after). Max penalties 5, max actions 40. Only finished cross-examinations are scored; ones cut off by API failures or the daily free-request limit are continued when the batch is resumed.

## Every finished task

| Model | Mode | Finished | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. | State |
|---|---|---|---|---|---|---|---|---|
| anthropic/claude-opus-5.5 | text | 104/120 | 94 | 90.4% | 57.7% | 1.038 | 44.2% | running |
| anthropic/claude-sonnet-5.5 | text | 120/120 | 96 | 80.0% | 48.3% | 1.692 | 36.2% | finished |
| anthropic/claude-haiku-5.5 | text | 103/120 | 80 | 77.7% | 51.5% | 1.553 | 32.9% | running |

## Head to head: the 93 task(s) every started run finished

| Model | Mode | Solved | Solve rate | Clean solve rate | Avg penalties |
|---|---|---|---|---|---|
| anthropic/claude-opus-5.5 | text | 86/93 | 92.5% | 59.1% | 0.946 |
| anthropic/claude-sonnet-5.5 | text | 81/93 | 87.1% | 54.8% | 1.323 |
| anthropic/claude-haiku-5.5 | text | 75/93 | 80.7% | 55.9% | 1.409 |

Tasks: jfa-04-14, dd-02-06, aj-02-05, pw1-02-01, soj-02-02, jfa-04-16, tt-03-01, pw1-03-11, pw1-05-06, jfa-03-07, tt-05-02, pw1-01-03, tt-03-04, pw1-02-06, dd-05-01, jfa-03-01, tt-04-05, jfa-03-03, soj-04-01, tt-03-10, jfa-02-01, pw1-02-09, pw1-04-01, jfa-04-01, jfa-04-03, dd-03-01, tt-05-13, pw1-03-02, jfa-04-07, pw1-03-10, soj-02-06, tt-02-10, tt-05-10, jfa-01-04, pw1-03-08, pw1-02-04, dd-02-03, pw1-03-09, soj-05-07, soj-03-06, pw1-04-09, jfa-01-03, jfa-04-10, tt-05-06, tt-05-14, pw1-03-04, pw1-03-03, jfa-04-15, pw1-02-02, tt-03-11, tt-03-12, jfa-02-08, tt-05-03, pw1-01-01, dd-06-03, pw1-02-10, pw1-01-02, tt-05-11, pw1-02-05, tt-02-02, soj-05-08, tt-02-06, pw1-04-06, jfa-04-11, tt-05-07, tt-02-08, jfa-02-10, pw1-02-07, soj-04-07, jfa-02-05, pw1-03-07, tt-03-05, tt-05-09, tt-02-04, jfa-01-01, tt-05-17, aj-02-09, jfa-01-05, tt-01-07, pw1-04-07, tt-03-02, jfa-03-04, tt-01-02, dd-04-01, tt-01-04, tt-02-01, jfa-01-02, pw1-02-03, jfa-04-08, soj-03-02, aj-02-01, jfa-04-02, dd-05-03

## Model checks

| Model | On OpenRouter | Tools | Images (OpenRouter) | Images (hand-set) | Test request | Mode |
|---|---|---|---|---|---|---|
| anthropic/claude-haiku-5.5 | yes | yes | yes | — | tool call | text |
| anthropic/claude-sonnet-5.5 | yes | yes | yes | — | tool call | text |
| anthropic/claude-opus-5.5 | yes | yes | yes | — | tool call | text |
