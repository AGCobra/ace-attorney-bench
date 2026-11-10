# Ace Attorney Bench — anthropic/claude-fable-5.2

Run `20261110-171657` · **main benchmark (renamed and reworded, no game or case titles)** · **text mode** (images described in text) · max penalties 5 · max actions 40 · environment v2

| Split | Episodes | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. |
|---|---|---|---|---|---|---|
| **Overall** | 120 | 110 | 91.7% | 68.3% | 0.708 | 58.1% |
| tt | 36 | 31 | 86.1% | 66.7% | 0.889 | 67.7% |
| pw1 | 32 | 29 | 90.6% | 75.0% | 0.625 | 60.0% |
| jfa | 29 | 28 | 96.5% | 79.3% | 0.345 | 72.2% |
| soj | 9 | 9 | 100.0% | 77.8% | 0.667 | 50.0% |
| dd | 9 | 8 | 88.9% | 33.3% | 1.444 | 0.0% |
| aj | 5 | 5 | 100.0% | 20.0% | 0.8 | 0.0% |
| solution: present | 67 | 61 | 91.0% | 71.6% | 0.776 | 71.6% |
| solution: present+press | 3 | 2 | 66.7% | 66.7% | 1.667 | 50.0% |
| solution: press | 26 | 23 | 88.5% | 53.8% | 0.769 | 9.1% |
| solution: press_until | 24 | 24 | 100.0% | 75.0% | 0.333 | 0.0% |
