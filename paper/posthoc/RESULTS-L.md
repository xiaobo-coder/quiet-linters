# Post hoc round L: results (2026-12-16; predictions in PREDICTIONS-L.md, SHA-256 in PREDICTIONS-L.sha256; deviation in PREDICTIONS-L.note)

Sample: 7,150 PRs in 295 repositories (TypeScript 3,612 agent / 1,244 human; Go 918 / 255; Rust 845 / 276).
Main estimates use the rebase-robust base of round N (deviation, PREDICTIONS-L.note); git diffs agree with the AIDev
patches on whether an agent PR adds a suppression for 97.4% of 3,652 agent PRs (planned base 89.3%).
Units: PRs that add >= 1 line of the language (TypeScript 2,428 agent / 789 human in 179 repositories).
- L1 (TypeScript pooled share positive): 5.4% vs 6.1%, -0.7 +- 1.0 pp (142 repositories). FAILED.
- L2 (within repository x size cells not clear): -1.4 +- 1.1 pp. HELD.
- L3 (per 1,000 lines not clear): 0.81 vs 0.85, -0.04 +- 0.30. HELD.
- L4 (agent blanket share lower): 29.8% vs 22.4%, +7.4 +- 13.3 pp (20 repositories). FAILED.
- L5 (agents use @ts-expect-error more): too few @ts-ignore / @ts-expect-error lines in matched repositories. NOT TESTABLE.
- L6 (Go + Rust per-line difference not clear): -0.15 +- 0.58. HELD.
Go + Rust share: 7.6% vs 10.6%, -3.0 +- 2.4 pp (75 repositories), not clear.
Planned base (sensitivity): TypeScript share -0.9 +- 1.2 pp; same decisions except L4 and L5 (L4 negative under the
planned base, L5 on 9 lines). Interim planned-base output: langdiff/langdiff_planned_base_interim.json.
Interrupted shards were rerun; 9 PRs got different records in the two runs (8: the rerun fell back to the planned
base); the first complete record is kept (see RESULTS-N.md).
Outputs: paper/expected/{numbers_langdiff.tex, langdiff.json}.
