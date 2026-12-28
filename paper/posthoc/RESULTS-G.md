# Post hoc round G: results (run 2026-12-15; predictions in PREDICTIONS-G.md, SHA-256 in PREDICTIONS-G.sha256)

- G1 (merged Python PRs, repository x size-quintile cells, Mantel-Haenszel): +0.1 +- 2.1 pp, 65 repositories,
  128 cells (352 agent, 241 human PRs in cells with both groups; 812 / 343 merged Python PRs in all). Not clear, and
  far below half of the pooled merged-PR estimate (+6.2 pp). HELD.
- G2 (held-out commits, agent side = 6,059 Claude Code commits; 6,018 human commits):
  G2a share adding: -2.7 +- 3.1 pp, 17 repositories, not clear. HELD.
  G2b per 1,000 added Python lines: -0.41 +- 0.38, 17 repositories, not clear. HELD.
  G2c breadth: -9.0 +- 3.1 pp, 11 repositories, negative (and clear). HELD.
Outputs: paper/expected/{numbers_posthoc4.tex, posthoc4.json} (make_posthoc4.py).
