# Ace Attorney Bench

**4/120 questions** were [removed from scoring](reports/20261214-032738/README.md) in both versions because three had grading errors and one lacked key context.

Language models cross-examine witnesses across six Ace Attorney games.
**0-shot** measures wins with zero penalties. **Game Mode** counts all wins.

## 0-shot leaderboard

Scores cover 116 matched text questions per version at high reasoning effort.
The renamed version changes the wording but keeps the same contradictions.

| Model | Renamed | Original |
|---|---:|---:|
| GPT-6.3 Astra | **92.24%** (107/116) | 95.69% (111/116) |
| GPT-6.2 Sol | **82.76%** (96/116) | 83.62% (97/116) |
| GPT-6.1 Terra | **80.17%** (93/116) | 75.86% (88/116) |
| Claude Fable 5.2 | **70.69%** (82/116) | 68.97% (80/116) |
| GPT-6 Luna | **53.45%** (62/116) | 53.45% (62/116) |

[Game Mode scores and grading audit](reports/20261214-032738/README.md) · [Benchmark guide](GUIDE.md)

## Quick start

Use Python 3.10+ and set `OPENROUTER_API_KEY` to run models.

```sh
python3 -m pip install -r requirements.txt
./start.sh
```
