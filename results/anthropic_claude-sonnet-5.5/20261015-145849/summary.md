# Ace Attorney Bench — anthropic/claude-sonnet-5.5

Run `20261015-145849` · **main benchmark (renamed and reworded, no game or case titles)** · **text mode** (images described in text) · max penalties 5 · max actions 40 · environment v2

| Split | Episodes | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. |
|---|---|---|---|---|---|---|
| **Overall** | 120 | 96 | 80.0% | 48.3% | 1.692 | 36.2% |
| pw1 | 32 | 28 | 87.5% | 68.8% | 1.125 | 52.4% |
| tt | 36 | 26 | 72.2% | 33.3% | 2.25 | 35.3% |
| jfa | 29 | 23 | 79.3% | 44.8% | 1.621 | 33.3% |
| aj | 5 | 4 | 80.0% | 60.0% | 1.8 | 0.0% |
| dd | 9 | 8 | 88.9% | 33.3% | 1.889 | 25.0% |
| soj | 9 | 7 | 77.8% | 55.6% | 1.444 | 20.0% |
| solution: present | 67 | 49 | 73.1% | 44.8% | 2.06 | 46.3% |
| solution: press | 26 | 22 | 84.6% | 57.7% | 1.269 | 23.1% |
| solution: press_until | 24 | 23 | 95.8% | 50.0% | 1.0 | 0.0% |
| solution: present+press | 3 | 2 | 66.7% | 33.3% | 2.667 | 0.0% |
