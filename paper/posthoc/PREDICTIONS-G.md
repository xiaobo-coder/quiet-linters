# Post hoc round G (written 2026-12-15, before running; prompted by blind review D)

Status: POST HOC; not in the frozen design; does not change the confirmatory tests. Existing derived data only.
Estimators, seed (20261118) and resample count (10,000) as in the frozen bootstrap; "clear" = |estimate| > 2 bootstrap SD.

G1. H1 among merged PRs that add >= 1 Python line, within repository x size-quintile cells (cut points on these PRs),
    Mantel-Haenszel weights n_a n_h / (n_a + n_h), repository bootstrap.
    Prediction: not clear, and at most half of the pooled merged-PR estimate (+6.2 pp in Table 7).
G2. Held-out commits, agent side restricted to commits signed by Claude Code (human side unchanged).
    G2a share of commits that add >= 1 suppression: not clear (as E2).
    G2b suppressions per 1,000 added Python lines: not clear (as E1).
    G2c share of added suppressions that are broad: estimate negative (agent less often broad), as E4.
