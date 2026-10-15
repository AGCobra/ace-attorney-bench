# Ace Attorney Bench — batch 20261015-150027

**OG benchmark (original game text).** 1 runs, at the same time, each on the same tasks in the same order (fixed shuffle, seed 0; tasks in both modes first, multimodal-only ones after). Max penalties 5, max actions 40. Only finished cross-examinations are scored; ones cut off by API failures or the daily free-request limit are continued when the batch is resumed.

## Every finished task

| Model | Mode | Finished | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. | State |
|---|---|---|---|---|---|---|---|---|
| z-ai/glm-5.3 | text | 48/120 (+72 cut off) | 47 | 97.9% | 89.6% | 0.083 | 81.8% | failing |

## Head to head: the 48 task(s) every started run finished

| Model | Mode | Solved | Solve rate | Clean solve rate | Avg penalties |
|---|---|---|---|---|---|
| z-ai/glm-5.3 | text | 47/48 | 97.9% | 89.6% | 0.083 |

Tasks: jfa-04-14, dd-02-06, aj-02-05, pw1-02-01, soj-02-02, pw1-05-06, jfa-03-07, pw1-03-05, tt-05-02, soj-04-01, tt-03-10, jfa-02-01, pw1-02-09, jfa-04-01, dd-03-01, tt-05-13, pw1-03-10, soj-02-06, tt-02-10, tt-05-10, jfa-01-04, pw1-03-08, pw1-02-04, dd-02-03, pw1-03-09, soj-03-06, pw1-04-09, jfa-01-03, pw1-03-04, pw1-01-01, pw1-02-10, pw1-01-02, pw1-02-05, soj-05-08, pw1-04-06, jfa-02-10, soj-04-07, jfa-02-05, jfa-01-01, aj-02-09, tt-03-02, jfa-03-04, dd-04-01, tt-01-04, jfa-01-02, aj-02-01, jfa-04-02, dd-05-03

## Notes

- z-ai/glm-5.3: OpenRouter kept failing: HTTP 402: {"error": {"message": "batch submit failed (402): {\"error\":{\"message\":\"This batch is estimated to cost $3.88, which exceeds your available balance of $2.87. Add credits at https://openrouter.ai/settings/credits and resubmit.\",\"code\":402}}", "code": 402}}

## Model checks

| Model | On OpenRouter | Tools | Images (OpenRouter) | Images (hand-set) | Test request | Mode |
|---|---|---|---|---|---|---|
| z-ai/glm-5.3 | yes | yes | no | — | tool call | text |
