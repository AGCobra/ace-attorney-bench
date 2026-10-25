# Ace Attorney Bench — anthropic/claude-haiku-5.5

Run `20261025-024422` · **main benchmark (renamed and reworded, no game or case titles)** · **multimodal mode** (images shown) · max penalties 5 · max actions 40 · environment v2

| Split | Episodes | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. |
|---|---|---|---|---|---|---|
| **Overall** | 173 | 120 | 69.4% | 41.6% | 1.867 | 30.8% |
| pw1 | 38 | 31 | 81.6% | 57.9% | 1.184 | 38.5% |
| jfa | 37 | 26 | 70.3% | 43.2% | 1.892 | 36.4% |
| soj | 23 | 17 | 73.9% | 52.2% | 1.522 | 35.3% |
| tt | 49 | 24 | 49.0% | 16.3% | 2.857 | 18.8% |
| dd | 18 | 16 | 88.9% | 55.6% | 1.167 | 42.9% |
| aj | 8 | 6 | 75.0% | 50.0% | 1.5 | 20.0% |
| solution: press | 28 | 21 | 75.0% | 46.4% | 1.643 | 12.5% |
| solution: present | 117 | 72 | 61.5% | 33.3% | 2.188 | 34.2% |
| solution: press_until | 24 | 24 | 100.0% | 75.0% | 0.667 | 0.0% |
| solution: present+press | 4 | 3 | 75.0% | 50.0% | 1.25 | 50.0% |
| text-mode task | 120 | 85 | 70.8% | 44.2% | 1.833 | 26.7% |
| image answer | 53 | 35 | 66.0% | 35.9% | 1.943 | 37.7% |
