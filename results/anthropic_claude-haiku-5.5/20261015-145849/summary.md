# Ace Attorney Bench — anthropic/claude-haiku-5.5

Run `20261015-145849` · **main benchmark (renamed and reworded, no game or case titles)** · **text mode** (images described in text) · max penalties 5 · max actions 40 · environment v2

| Split | Episodes | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. |
|---|---|---|---|---|---|---|
| **Overall** | 120 | 85 | 70.8% | 44.2% | 1.875 | 26.4% |
| pw1 | 32 | 27 | 84.4% | 56.2% | 1.156 | 33.3% |
| jfa | 29 | 21 | 72.4% | 37.9% | 2.103 | 21.7% |
| soj | 9 | 7 | 77.8% | 66.7% | 1.333 | 0.0% |
| tt | 36 | 18 | 50.0% | 19.4% | 2.833 | 23.5% |
| aj | 5 | 4 | 80.0% | 60.0% | 1.6 | 0.0% |
| dd | 9 | 8 | 88.9% | 88.9% | 0.556 | 75.0% |
| solution: press | 26 | 18 | 69.2% | 46.2% | 1.962 | 7.1% |
| solution: press_until | 24 | 24 | 100.0% | 83.3% | 0.292 | 0.0% |
| solution: present | 67 | 42 | 62.7% | 29.8% | 2.343 | 32.8% |
| solution: present+press | 3 | 1 | 33.3% | 33.3% | 3.333 | 0.0% |
