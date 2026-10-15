# Ace Attorney Bench — anthropic/claude-opus-5.5

Run `20261015-145849` · **main benchmark (renamed and reworded, no game or case titles)** · **text mode** (images described in text) · max penalties 5 · max actions 40 · environment v2

| Split | Episodes | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. |
|---|---|---|---|---|---|---|
| **Overall** | 120 | 103 | 85.8% | 50.0% | 1.425 | 36.6% |
| tt | 36 | 29 | 80.6% | 38.9% | 1.833 | 38.2% |
| pw1 | 32 | 27 | 84.4% | 65.6% | 1.188 | 50.0% |
| jfa | 29 | 25 | 86.2% | 48.3% | 1.414 | 37.5% |
| aj | 5 | 5 | 100.0% | 80.0% | 0.6 | 0.0% |
| soj | 9 | 9 | 100.0% | 44.4% | 1.0 | 0.0% |
| dd | 9 | 8 | 88.9% | 33.3% | 1.556 | 14.3% |
| solution: present | 67 | 56 | 83.6% | 46.3% | 1.657 | 46.3% |
| solution: present+press | 3 | 2 | 66.7% | 66.7% | 1.667 | 50.0% |
| solution: press | 26 | 21 | 80.8% | 53.8% | 1.269 | 15.4% |
| solution: press_until | 24 | 24 | 100.0% | 54.2% | 0.917 | 0.0% |
