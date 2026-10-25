# Ace Attorney Bench — anthropic/claude-opus-5.5

Run `20261025-024422` · **main benchmark (renamed and reworded, no game or case titles)** · **multimodal mode** (images shown) · max penalties 5 · max actions 40 · environment v2

| Split | Episodes | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. |
|---|---|---|---|---|---|---|
| **Overall** | 173 | 155 | 89.6% | 54.9% | 1.145 | 47.3% |
| jfa | 37 | 31 | 83.8% | 46.0% | 1.432 | 39.4% |
| pw1 | 38 | 34 | 89.5% | 63.2% | 1.053 | 51.7% |
| tt | 49 | 44 | 89.8% | 51.0% | 1.245 | 51.1% |
| aj | 8 | 8 | 100.0% | 50.0% | 1.0 | 20.0% |
| dd | 18 | 16 | 88.9% | 55.6% | 1.0 | 42.9% |
| soj | 23 | 22 | 95.7% | 65.2% | 0.783 | 55.6% |
| solution: present | 117 | 105 | 89.7% | 54.7% | 1.128 | 54.7% |
| solution: present+press | 4 | 3 | 75.0% | 75.0% | 1.25 | 66.7% |
| solution: press | 28 | 23 | 82.1% | 46.4% | 1.607 | 17.6% |
| solution: press_until | 24 | 24 | 100.0% | 62.5% | 0.667 | 0.0% |
| text-mode task | 120 | 104 | 86.7% | 53.3% | 1.3 | 40.9% |
| image answer | 53 | 51 | 96.2% | 58.5% | 0.792 | 58.5% |
