# Ace Attorney Bench — anthropic/claude-opus-5

Run `20261202-150555` · **main benchmark (renamed and reworded, no game or case titles)** · **text mode** (images described in text) · max penalties 5 · max actions 40 · environment v2

| Split | Episodes | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. |
|---|---|---|---|---|---|---|
| **Overall** | 120 | 97 | 80.8% | 65.8% | 1.183 | 50.6% |
| tt | 36 | 27 | 75.0% | 52.8% | 1.639 | 51.5% |
| pw1 | 32 | 29 | 90.6% | 84.4% | 0.531 | 72.2% |
| soj | 9 | 8 | 88.9% | 88.9% | 0.444 | 66.7% |
| aj | 5 | 5 | 100.0% | 60.0% | 1.0 | 0.0% |
| dd | 9 | 8 | 88.9% | 88.9% | 0.556 | 75.0% |
| jfa | 29 | 20 | 69.0% | 48.3% | 1.793 | 28.6% |
| solution: press | 26 | 21 | 80.8% | 57.7% | 1.231 | 16.7% |
| solution: press_until | 24 | 24 | 100.0% | 100.0% | 0.0 | — |
| solution: present | 67 | 50 | 74.6% | 56.7% | 1.567 | 56.7% |
| solution: present+press | 3 | 2 | 66.7% | 66.7% | 1.667 | 50.0% |
