# Ace Attorney Bench — batch 20261015-145849

**main benchmark (renamed and reworded, no game or case titles).** 3 runs, at the same time, each on the same tasks in the same order (fixed shuffle, seed 0; tasks in both modes first, multimodal-only ones after). Max penalties 5, max actions 40. Only finished cross-examinations are scored; ones cut off by API failures or the daily free-request limit are continued when the batch is resumed.

## Every finished task

| Model | Mode | Finished | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. | State |
|---|---|---|---|---|---|---|---|---|
| anthropic/claude-opus-5.5 | text | 120/120 | 103 | 85.8% | 50.0% | 1.425 | 36.6% | finished |
| anthropic/claude-sonnet-5.5 | text | 120/120 | 96 | 80.0% | 48.3% | 1.692 | 36.2% | finished |
| anthropic/claude-haiku-5.5 | text | 120/120 | 85 | 70.8% | 44.2% | 1.875 | 26.4% | finished |

## Head to head: the 120 task(s) every started run finished

| Model | Mode | Solved | Solve rate | Clean solve rate | Avg penalties |
|---|---|---|---|---|---|
| anthropic/claude-opus-5.5 | text | 103/120 | 85.8% | 50.0% | 1.425 |
| anthropic/claude-sonnet-5.5 | text | 96/120 | 80.0% | 48.3% | 1.692 |
| anthropic/claude-haiku-5.5 | text | 85/120 | 70.8% | 44.2% | 1.875 |

Tasks: jfa-04-14, dd-02-06, aj-02-05, pw1-02-01, soj-02-02, jfa-04-16, tt-03-01, pw1-03-11, pw1-05-06, pw1-04-02, jfa-03-07, tt-02-05, pw1-03-12, tt-02-03, tt-03-03, pw1-03-05, tt-05-02, pw1-04-10, pw1-01-03, tt-03-04, pw1-02-06, dd-05-01, jfa-03-01, tt-04-05, aj-02-04, jfa-03-03, jfa-03-05, soj-04-01, tt-03-10, jfa-02-01, pw1-02-09, pw1-04-01, jfa-04-01, jfa-04-03, dd-03-01, tt-05-13, pw1-03-02, jfa-04-07, pw1-03-10, soj-02-06, tt-02-10, tt-05-10, jfa-01-04, pw1-03-08, pw1-02-04, dd-02-03, tt-05-15, pw1-03-09, soj-05-07, soj-03-06, pw1-04-09, jfa-01-03, jfa-04-10, tt-05-06, tt-05-14, pw1-03-04, pw1-03-03, dd-05-04, jfa-04-15, tt-04-01, pw1-02-02, tt-03-11, tt-03-12, jfa-02-08, pw1-05-16, tt-05-03, tt-01-06, pw1-01-01, dd-06-03, pw1-02-10, pw1-01-02, tt-05-11, pw1-02-05, soj-04-04, tt-02-02, jfa-04-13, soj-05-08, tt-02-06, pw1-04-06, tt-03-07, jfa-02-06, jfa-04-11, dd-03-06, tt-05-07, tt-02-08, jfa-04-17, jfa-02-10, tt-05-05, pw1-02-07, soj-04-07, jfa-02-05, pw1-03-07, tt-03-05, tt-05-09, tt-02-04, jfa-01-01, tt-03-09, pw1-03-01, tt-05-17, aj-02-09, jfa-01-05, pw1-03-06, tt-01-07, pw1-04-07, tt-03-02, jfa-03-04, tt-01-02, jfa-02-04, dd-04-01, aj-02-07, jfa-04-04, tt-01-04, tt-02-01, jfa-01-02, pw1-02-03, jfa-04-08, soj-03-02, aj-02-01, jfa-04-02, dd-05-03

## Model checks

| Model | On OpenRouter | Tools | Images (OpenRouter) | Images (hand-set) | Test request | Mode |
|---|---|---|---|---|---|---|
| anthropic/claude-haiku-5.5 | yes | yes | yes | — | tool call | text |
| anthropic/claude-sonnet-5.5 | yes | yes | yes | — | tool call | text |
| anthropic/claude-opus-5.5 | yes | yes | yes | — | tool call | text |
