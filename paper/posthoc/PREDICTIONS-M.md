# Post hoc round M: cohort change vs stratification in the size-adjusted H1 (written 2026-12-16, before computing)

Status: POST HOC (asked for by blind review E). Data: Phase 2 full1 outputs; no new data.
Cohort: stratum-H PRs that add >= 1 Python line and fall in a repository x size-quintile cell that has both groups
(the PRs that enter the Mantel-Haenszel estimate of Section 5.4; cut points as there).
M1. On exactly these PRs, the pooled agent - human share (matched repositories, repository bootstrap) is below the pooled
    Python-PR estimate (+4.9 pp in Table 7) and above the Mantel-Haenszel estimate (-0.1 pp): both the cohort change and
    the stratification account for part of the drop.
M2. The same ordering holds within the common creation window (2025-01-01 to 2025-06-28).
