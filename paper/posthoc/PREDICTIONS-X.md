# Post hoc round X: same repositories, fresh period (written 2026-12-22 before any clone or count)

Status: POST HOC. Not in the frozen design. Does not change the confirmatory tests. No model calls.

Why: reviewers ask for a fresh, contemporaneous cohort with symmetric eligibility in which agent and human changes
are measured by one rule, with enough human suppressions to estimate breadth beyond a few projects.

Repositories (fixed before cloning): all 141 stratum-H repositories of Phase 2 (the repositories of the confirmatory
tests), ordered by name. Period: author date 2026-04-01 to 2026-11-30, after the last AIDev v5 PR (2026-03-31), so no
unit overlaps the Phase 2 sample.
Data: public git only (bare clones of the default branch over HTTPS, history since 2026-03-01; no checkout; no
repository code run; no API tokens). A repository whose clone exceeds 2 GB is dropped and reported; stop at 30 GB total.

Units, attribution, counting, size cap, estimators and the "clear" rule: exactly as held-out round E
(PREDICTIONS-E.md, extract_heldout.py and analyze_heldout.py unchanged except input and output names): non-merge
commits that add >= 1 non-blank Python line, diffed against their parent; agent = signature of one of the six AIDev
agents; other AI and bots dropped; human = everything else; frozen detector and net-key rule; pooled difference over
repositories with both groups, repository-clustered bootstrap (seed 20261118, 10,000 resamples); clear = |est| > 2 SD.
Both groups face the same eligibility rule (the same diff of the same kind of unit).

Predictions:
X1 suppressions per 1,000 added Python lines, agent - human: not clear; both rates between 0.5 and 5.
X2 share of commits that add >= 1 suppression, agent - human: positive.
X3 X2 stratified by repository x size quintile (Mantel-Haenszel): not clear.
X4 share of added suppressions that are broad, agent - human: negative and clear (these are the repositories where
   Phase 2 found -37.4 pp), with at least 15 repositories contributing to both groups.
X5 X4 without the four repositories with the most human suppressions: still negative (clear or not).
If fewer than 8 repositories have both groups for a contrast, we report it as too small to read.
We report every result, including nulls and reversals.
