# Round P results: comment-aware detection (predictions: PREDICTIONS-P.md, hashed 2026-12-16T18:42:33Z)

All 4,070 Phase 2 PRs of round N were rebuilt with the frozen base and with the rebase-robust base
(10 records have an error for one base, as in round N). Detection raw and comment-aware.

| | H1 (pp) | H2a (pp) | agent units | human units |
|---|---|---|---|---|
| frozen base, raw | +6.2 ± 1.5 | -37.4 ± 11.2 | 1,300 | 234 |
| frozen base, comment-aware | +6.2 ± 1.5 | -37.6 ± 11.1 | 1,295 | 233 |
| rebase-robust base, raw | +6.3 ± 1.2 | -40.4 ± 13.1 | 1,478 | 179 |
| rebase-robust base, comment-aware | +6.3 ± 1.2 | -40.8 ± 12.9 | 1,471 | 178 |

- P1 held: the raw pipeline reproduces the frozen H1 (+6.18 pp) and H2a (-37.4 pp).
- P2 held: comment-aware detection drops 0.4% of agent and 0.4% of human added units (frozen base).
- P3 held: H1 unchanged with both bases (2 agent PRs outside the H1 set change outcome; no PR in the H1 sets does).
- P4 held: H2a stays negative and clear.
- P5 held: 2 file reads did not tokenize (raw detection kept).

Data: paper/posthoc/comments/rows.jsonl.gz (per PR and base: raw and comment-aware measures), stats-*.json.
