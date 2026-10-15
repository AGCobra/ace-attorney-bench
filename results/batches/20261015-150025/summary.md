# Ace Attorney Bench — batch 20261015-150025

**main benchmark (renamed and reworded, no game or case titles).** 1 runs, at the same time, each on the same tasks in the same order (fixed shuffle, seed 0; tasks in both modes first, multimodal-only ones after). Max penalties 5, max actions 40. Only finished cross-examinations are scored; ones cut off by API failures or the daily free-request limit are continued when the batch is resumed.

## Every finished task

| Model | Mode | Finished | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. | State |
|---|---|---|---|---|---|---|---|---|
| z-ai/glm-5.3 | text | 96/120 (+24 cut off) | 87 | 90.6% | 76.0% | 0.365 | 67.9% | failing |

## Head to head: the 96 task(s) every started run finished

| Model | Mode | Solved | Solve rate | Clean solve rate | Avg penalties |
|---|---|---|---|---|---|
| z-ai/glm-5.3 | text | 87/96 | 90.6% | 76.0% | 0.365 |

Tasks: jfa-04-14, dd-02-06, aj-02-05, pw1-02-01, soj-02-02, jfa-04-16, tt-03-01, pw1-03-11, pw1-05-06, pw1-04-02, jfa-03-07, tt-02-03, tt-03-03, tt-05-02, pw1-01-03, tt-03-04, pw1-02-06, dd-05-01, aj-02-04, jfa-03-03, soj-04-01, tt-03-10, jfa-02-01, pw1-02-09, pw1-04-01, jfa-04-01, jfa-04-03, dd-03-01, tt-05-13, pw1-03-02, jfa-04-07, pw1-03-10, soj-02-06, tt-02-10, tt-05-10, jfa-01-04, pw1-03-08, dd-02-03, pw1-03-09, soj-05-07, soj-03-06, pw1-04-09, jfa-01-03, jfa-04-10, tt-05-06, tt-05-14, pw1-03-04, tt-04-01, pw1-02-02, tt-03-11, tt-03-12, jfa-02-08, pw1-05-16, tt-01-06, pw1-01-01, dd-06-03, pw1-02-10, pw1-01-02, tt-05-11, pw1-02-05, jfa-04-13, soj-05-08, tt-02-06, pw1-04-06, tt-03-07, jfa-04-11, dd-03-06, tt-05-07, tt-02-08, jfa-02-10, tt-05-05, pw1-02-07, soj-04-07, jfa-02-05, pw1-03-07, tt-02-04, jfa-01-01, tt-03-09, pw1-03-01, tt-05-17, aj-02-09, jfa-01-05, tt-01-07, pw1-04-07, tt-03-02, tt-01-02, jfa-02-04, dd-04-01, aj-02-07, tt-01-04, tt-02-01, jfa-01-02, soj-03-02, aj-02-01, jfa-04-02, dd-05-03

## Notes

- z-ai/glm-5.3: OpenRouter kept failing: HTTP 402: {"error": {"message": "batch submit failed (402): {\"error\":{\"message\":\"This batch is estimated to cost $1.65, which exceeds your available balance of $1.37. Add credits at https://openrouter.ai/settings/credits and resubmit.\",\"code\":402}}", "code": 402}}

## Model checks

| Model | On OpenRouter | Tools | Images (OpenRouter) | Images (hand-set) | Test request | Mode |
|---|---|---|---|---|---|---|
| z-ai/glm-5.3 | yes | yes | no | — | tool call | text |
