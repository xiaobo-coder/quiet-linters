# Post hoc round N: results (2026-12-16; predictions in PREDICTIONS-N.md, SHA-256 in PREDICTIONS-N.sha256)

Recomputed: 4,070 Phase 2 PR records with a base and head (run_rebase.py on a copy of the Phase 2 clones; the copy's
.git/shallow markers from the depth-1 tree fetch were set aside so that history can be walked). Methods: merge base
with the tip 3,541, merge-commit parent 465, frozen fallback 64. Base changed for 880 agent and 170 human PRs.
Interrupted shards were rerun; 5 Phase 2 PRs (and 9 round L PRs) got different records in the two runs, and the
first complete record is kept. In all 5 here (and 8 of the 9 in round L) the rerun fell back to the frozen base.
- N1 (better agreement with the AIDev patches): adds-agreement 96.3% vs 93.1%, lines within 10% 64.4% vs 55.8%
  (3,045 agent PRs with complete patches). HELD.
- N2 (H1 smaller than the frozen +6.2): +6.3 +- 1.2 pp (11.8% vs 5.5%, 132 repositories). FAILED (about the same).
- N3 (H2a negative and clear): -40.3 +- 13.1 pp (18 repositories). HELD.
- N4 (per-line difference not clear): +0.29 +- 0.64 per 1,000 Python lines (111 repositories). HELD.
Added after N1-N4 were evaluated (not predicted): Mantel-Haenszel over repository x size cells +1.2 +- 1.4 pp
(208 cells), Python-PR pooled +4.5 +- 1.7 pp.
Outputs: paper/expected/{numbers_rebase.tex, rebase.json}.
