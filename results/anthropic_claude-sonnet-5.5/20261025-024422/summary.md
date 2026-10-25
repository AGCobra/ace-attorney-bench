# Ace Attorney Bench — anthropic/claude-sonnet-5.5

Run `20261025-024422` · **main benchmark (renamed and reworded, no game or case titles)** · **multimodal mode** (images shown) · max penalties 5 · max actions 40 · environment v2

| Split | Episodes | Solved | Solve rate | Clean solve rate | Avg penalties | First-present acc. |
|---|---|---|---|---|---|---|
| **Overall** | 173 | 141 | 81.5% | 52.0% | 1.509 | 46.0% |
| pw1 | 38 | 33 | 86.8% | 68.4% | 1.053 | 53.8% |
| tt | 49 | 39 | 79.6% | 38.8% | 1.939 | 39.6% |
| aj | 8 | 7 | 87.5% | 62.5% | 0.875 | 60.0% |
| soj | 23 | 17 | 73.9% | 56.5% | 1.565 | 50.0% |
| jfa | 37 | 30 | 81.1% | 46.0% | 1.568 | 42.9% |
| dd | 18 | 15 | 83.3% | 55.6% | 1.389 | 50.0% |
| solution: present | 117 | 94 | 80.3% | 52.1% | 1.615 | 52.1% |
| solution: press | 28 | 23 | 82.1% | 60.7% | 1.143 | 40.0% |
| solution: press_until | 24 | 21 | 87.5% | 41.7% | 1.292 | 0.0% |
| solution: present+press | 4 | 3 | 75.0% | 50.0% | 2.25 | 50.0% |
| text-mode task | 120 | 94 | 78.3% | 49.2% | 1.692 | 38.1% |
| image answer | 53 | 47 | 88.7% | 58.5% | 1.094 | 60.4% |
