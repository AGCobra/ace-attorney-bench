# Ace Attorney Bench — batch 20261013-001208

2 runs, one at a time, in this order, each on the same tasks in the same order (fixed shuffle, seed 0; tasks in both modes first, multimodal-only ones after). Max penalties 5, max actions 40. Only finished cross-examinations are scored; ones cut off by API failures or the daily free-request limit are continued when the batch is resumed.

## Every finished task

| Model | Mode | Finished | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. | State |
|---|---|---|---|---|---|---|---|---|
| google/gemma-4-26b-a4b-it:free | text | 1/120 (+1 cut off) | 1 | 100.0% | 0.0% | 1.0 | 0.0% | queued |
| nvidia/nemotron-3-ultra-550b-a55b:free | text | 120/120 | 79 | 65.8% | 44.2% | 2.133 | 27.0% | finished |

## Head to head: the 1 task(s) every started run finished

| Model | Mode | Solved | Solve rate | Clean solve rate | Avg penalties |
|---|---|---|---|---|---|
| nvidia/nemotron-3-ultra-550b-a55b:free | text | 1/1 | 100.0% | 100.0% | 0.0 |
| google/gemma-4-26b-a4b-it:free | text | 1/1 | 100.0% | 0.0% | 1.0 |

Tasks: jfa-04-14

## Notes

- google/gemma-4-26b-a4b-it:free: one model at a time: waits for nvidia/nemotron-3-ultra-550b-a55b:free and any before it

## Model checks

| Model | On OpenRouter | Tools | Images (OpenRouter) | Images (hand-set) | Test request | Mode |
|---|---|---|---|---|---|---|
| nvidia/nemotron-3-ultra-550b-a55b:free | yes | yes | no | no | tool call | text |
| google/gemma-4-26b-a4b-it:free | yes | yes | yes | yes | rate-limited, couldn't test | text |

- google/gemma-4-26b-a4b-it:free: couldn't be tested: OpenRouter kept rate-limiting it; running it anyway in the text mode from the hand-set table
