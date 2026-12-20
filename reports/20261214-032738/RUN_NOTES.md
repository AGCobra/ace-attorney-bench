# Full run notes

The [grading audit](README.md) compares the renamed and original tasks.
The tables below cover the full OpenAI experiment. **0-shot** counts wins
with zero penalties. **Game Mode** counts every win.

## Additional text set

The [counterfactual tasks][cf] change the decisive fact or inference and generally
have shorter dialogue. All four models won all 120 in Game Mode. The ceiling
limits comparisons of difficulty and memory. Fable was evaluated only on the
original and renamed tasks. The photo correction has no effect on this set.

| Model | 0-shot | Game Mode |
|---|---:|---:|
| GPT-6.3 Astra | 120/120 (100.00%) | 120/120 (100.00%) |
| GPT-6.2 Sol | 116/120 (96.67%) | 120/120 (100.00%) |
| GPT-6.1 Terra | 120/120 (100.00%) | 120/120 (100.00%) |
| GPT-6 Luna | 113/120 (94.17%) | 120/120 (100.00%) |

## All 1,440 OpenAI episodes

Each score below covers 360 tasks per model. The replay changes only the
exhibit mapping described in the grading audit.

| Model | Recorded 0-shot | Replay 0-shot | Recorded Game Mode | Replay Game Mode |
|---|---:|---:|---:|---:|
| GPT-6.3 Astra | 339/360 (94.17%) | 344/360 (95.56%) | 353/360 (98.06%) | 359/360 (99.72%) |
| GPT-6.2 Sol | 310/360 (86.11%) | 316/360 (87.78%) | 348/360 (96.67%) | 354/360 (98.33%) |
| GPT-6.1 Terra | 302/360 (83.89%) | 306/360 (85.00%) | 343/360 (95.28%) | 349/360 (96.94%) |
| GPT-6 Luna | 237/360 (65.83%) | 240/360 (66.67%) | 310/360 (86.11%) | 314/360 (87.22%) |

Luna finished its last seven original and three renamed episodes through the
regular API using the saved conversations. It solved two of those ten, both in
the original set, with penalties.

## Run details and reproduction

The [OpenAI exports](runs/) contain each initial configuration, the full
transcripts and both summaries. The same 120 text task IDs were used for original
(`og`), renamed (`main`) and counterfactual. All runs used high reasoning,
a 40-action limit, five penalties and up to 16,000 output tokens per turn.

The [experiment runner][experiment] supplied 8,945 turns from 146 settled
OpenRouter batches. The final 67 turns used regular OpenRouter Chat Completions
with GPT-6 Luna, OpenAI as the only provider and fallback disabled. Every scored
turn reported BYOK. The initial configurations identify the original batch route.
The [continuation log](luna-continuation.json) lists the route change, turn
counts and usage per request. The [checkpoints](batch-checkpoints/) preserve the
exact conversations at the switch. Each completed transcript retains its entire
earlier conversation, including penalties and actions already taken.

Reported upstream costs were $15.5862 for the settled batches and $0.0582 for
the regular API, **$15.6445** combined before rounding. OpenRouter reported $0
in additional charges. The earlier Fable runs are separate. One ten-request
batch submitted before the switch was still in progress at 2026-12-20 01:27 UTC
with zero completed requests. OpenRouter declined cancellation for this
organization. Any later charges are outside these totals. Its responses are
excluded from scoring so that each task counts once.

The audit replays 1,680 finished episodes, including 240 from Fable. To check
the CSVs, run these commands from the repository root. The separate
checkout supplies the [exact benchmark revision][source] and saved Fable records.
After that checkout, the [replay](replay.py) runs locally without a model key.
Use Python 3.10 or later with assertions enabled.

```sh
git fetch origin codex/counterfactual-openai
git worktree add --detach ../ace-audit-source c55c52f6a40fa4a9ea5d14b54aef3481254543b8
python3 reports/20261214-032738/replay.py --benchmark ../ace-audit-source
```

[experiment]: https://github.com/AGCobra/ace-attorney-bench/tree/codex/counterfactual-openai
[source]: https://github.com/AGCobra/ace-attorney-bench/tree/c55c52f6a40fa4a9ea5d14b54aef3481254543b8
[cf]: https://github.com/AGCobra/ace-attorney-bench/blob/c55c52f6a40fa4a9ea5d14b54aef3481254543b8/COUNTERFACTUAL.md
