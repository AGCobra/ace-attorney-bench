# Ace Attorney Bench — anthropic/claude-sonnet-4.5

Run `20261130-010152` · **main benchmark (renamed and reworded, no game or case titles)** · **text mode** (images described in text) · max penalties 5 · max actions 40 · environment v2

| Split | Episodes | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. |
|---|---|---|---|---|---|---|
| **Overall** | 120 | 67 | 55.8% | 25.8% | 2.808 | 19.8% |
| pw1 | 32 | 22 | 68.8% | 43.8% | 2.062 | 30.8% |
| tt | 36 | 17 | 47.2% | 19.4% | 3.083 | 19.4% |
| jfa | 29 | 16 | 55.2% | 27.6% | 2.724 | 25.0% |
| soj | 9 | 6 | 66.7% | 11.1% | 3.111 | 0.0% |
| dd | 9 | 4 | 44.4% | 0.0% | 4.111 | 0.0% |
| aj | 5 | 2 | 40.0% | 20.0% | 3.2 | 0.0% |
| solution: present | 67 | 35 | 52.2% | 31.3% | 2.821 | 31.3% |
| solution: press | 26 | 13 | 50.0% | 23.1% | 2.846 | 0.0% |
| solution: present+press | 3 | 2 | 66.7% | 33.3% | 2.0 | 33.3% |
| solution: press_until | 24 | 17 | 70.8% | 12.5% | 2.833 | 0.0% |
