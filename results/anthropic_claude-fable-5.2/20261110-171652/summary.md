# Ace Attorney Bench — anthropic/claude-fable-5.2

Run `20261110-171652` · **OG benchmark (original game text)** · **text mode** (images described in text) · max penalties 5 · max actions 40 · environment v2

| Split | Episodes | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. |
|---|---|---|---|---|---|---|
| **Overall** | 120 | 115 | 95.8% | 66.7% | 0.6 | 56.5% |
| pw1 | 32 | 29 | 90.6% | 81.2% | 0.562 | 66.7% |
| tt | 36 | 35 | 97.2% | 66.7% | 0.556 | 70.6% |
| jfa | 29 | 29 | 100.0% | 62.1% | 0.552 | 50.0% |
| soj | 9 | 9 | 100.0% | 77.8% | 0.444 | 50.0% |
| aj | 5 | 5 | 100.0% | 20.0% | 0.8 | 0.0% |
| dd | 9 | 8 | 88.9% | 44.4% | 1.111 | 0.0% |
| solution: present | 67 | 64 | 95.5% | 65.7% | 0.672 | 67.2% |
| solution: press | 26 | 24 | 92.3% | 61.5% | 0.615 | 20.0% |
| solution: present+press | 3 | 3 | 100.0% | 66.7% | 1.333 | 50.0% |
| solution: press_until | 24 | 24 | 100.0% | 75.0% | 0.292 | 0.0% |
