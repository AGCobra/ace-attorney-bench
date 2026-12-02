# Ace Attorney Bench — anthropic/claude-opus-5.5

Run `20261202-150601` · **main benchmark (renamed and reworded, no game or case titles)** · **text mode** (images described in text) · max penalties 5 · max actions 40 · environment v2

| Split | Episodes | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. |
|---|---|---|---|---|---|---|
| **Overall** | 120 | 101 | 84.2% | 35.0% | 1.875 | 28.0% |
| jfa | 29 | 25 | 86.2% | 34.5% | 1.897 | 29.6% |
| pw1 | 32 | 28 | 87.5% | 62.5% | 1.312 | 50.0% |
| tt | 36 | 26 | 72.2% | 25.0% | 2.333 | 25.7% |
| dd | 9 | 8 | 88.9% | 22.2% | 2.0 | 12.5% |
| aj | 5 | 5 | 100.0% | 20.0% | 1.2 | 0.0% |
| soj | 9 | 9 | 100.0% | 0.0% | 2.222 | 0.0% |
| solution: present | 67 | 53 | 79.1% | 41.8% | 1.94 | 41.8% |
| solution: press | 26 | 23 | 88.5% | 30.8% | 1.769 | 5.6% |
| solution: present+press | 3 | 2 | 66.7% | 33.3% | 2.0 | 33.3% |
| solution: press_until | 24 | 23 | 95.8% | 20.8% | 1.792 | 0.0% |
