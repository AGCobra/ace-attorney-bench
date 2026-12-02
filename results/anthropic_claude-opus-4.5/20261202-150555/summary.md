# Ace Attorney Bench — anthropic/claude-opus-4.5

Run `20261202-150555` · **main benchmark (renamed and reworded, no game or case titles)** · **text mode** (images described in text) · max penalties 5 · max actions 40 · environment v2

| Split | Episodes | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. |
|---|---|---|---|---|---|---|
| **Overall** | 120 | 87 | 72.5% | 37.5% | 1.925 | 30.2% |
| pw1 | 32 | 27 | 84.4% | 50.0% | 1.375 | 36.0% |
| jfa | 29 | 20 | 69.0% | 41.4% | 1.897 | 37.0% |
| aj | 5 | 3 | 60.0% | 40.0% | 2.6 | 0.0% |
| tt | 36 | 25 | 69.4% | 33.3% | 2.083 | 32.4% |
| dd | 9 | 5 | 55.6% | 11.1% | 2.778 | 11.1% |
| soj | 9 | 7 | 77.8% | 22.2% | 2.111 | 12.5% |
| solution: press | 26 | 14 | 53.8% | 26.9% | 2.615 | 5.3% |
| solution: present | 67 | 48 | 71.6% | 46.3% | 1.866 | 46.3% |
| solution: press_until | 24 | 23 | 95.8% | 29.2% | 1.208 | 0.0% |
| solution: present+press | 3 | 2 | 66.7% | 0.0% | 3.0 | 0.0% |
