# Ace Attorney Bench

The [audit](reports/20261214-032738/README.md) found that the grader rejected the correct photo in three tasks and that *The Last Testimony* omitted key clues and the warning that players could press only once.

Language models cross-examine witnesses across six Ace Attorney games.
**0-shot** measures wins with zero penalties. **Game Mode** counts all wins.

## 0-shot leaderboard

Recorded scores on 120 text tasks per version at high reasoning effort.
The renamed version changes the wording but keeps the same contradictions.

| Model | Renamed | Original |
|---|---:|---:|
| GPT-6.3 Astra | **89.17%** | 93.33% |
| GPT-6.2 Sol | **80.00%** | 81.67% |
| GPT-6.1 Terra | **77.50%** | 74.17% |
| Claude Fable 5.2 | **68.33%** | 66.67% |
| GPT-6 Luna | **51.67%** | 51.67% |

[Game Mode scores and grading audit](reports/20261214-032738/README.md) · [Benchmark guide](GUIDE.md)

## Quick start

Use Python 3.10+ and set `OPENROUTER_API_KEY` to run models.

```sh
python3 -m pip install -r requirements.txt
./start.sh
```
