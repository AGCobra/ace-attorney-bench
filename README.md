# Ace Attorney Bench

We [excluded **5/120 questions**](reports/20261214-032738/README.md) from both versions’ scores because three had incorrect answer keys and two lacked essential clues.

Language models cross-examine witnesses across six Ace Attorney games.
**0-shot** measures wins with zero penalties. **Game Mode** counts all wins.

## 0-shot leaderboard

Scores cover the same 115 text questions per version at high reasoning effort.
The renamed version changes the wording but keeps the same contradictions.

| Model | Renamed | Original |
|---|---:|---:|
| GPT-6.3 Astra | **92.17%** (106/115) | 95.65% (110/115) |
| GPT-6.2 Sol | **82.61%** (95/115) | 83.48% (96/115) |
| GPT-6.1 Terra | **80.00%** (92/115) | 76.52% (88/115) |
| Claude Fable 5.2 | **70.43%** (81/115) | 68.70% (79/115) |
| GPT-6 Luna | **53.91%** (62/115) | 53.91% (62/115) |
| Claude Opus 5.5 | **52.17%** (60/115) | 34.78% (40/115) |
| Claude Sonnet 5.5 | **50.43%** (58/115) | 53.91% (62/115) |
| Claude Haiku 5.5 | **46.09%** (53/115) | 38.26% (44/115) |
| Claude Opus 4.5 | **40.00%** (46/115) | 40.87% (47/115) |
| Claude Sonnet 4.5 | **26.09%** (30/115) | 45.22% (52/115) |

[Claude Opus 5](reports/20261214-032738/README.md#other-claude-runs) scored **68.70%** (79/115) in its only text run, on the renamed version with reasoning off.

[Game Mode scores and grading audit](reports/20261214-032738/README.md) · [Benchmark guide](GUIDE.md)

## Quick start

Use Python 3.10+ and set `OPENROUTER_API_KEY` to run models.

```sh
python3 -m pip install -r requirements.txt
./start.sh
```
