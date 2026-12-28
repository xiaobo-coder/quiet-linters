# Post hoc round T (2026-12-22): symmetric base handling for H1. Written before any T number was computed.
Problem: the frozen run gave 39 agent PRs a fallback base (parent of the first PR commit, from AIDev), but human PRs had
no commit list, so 40 human PRs (and 3 agent PRs) were dropped as base_unresolved.
Method: for the 43 base_unresolved PRs, take the head (refs/pr/N, AIDev last commit if reachable, as in Phase 2) in the
existing Phase 2 clones and apply the rebase-robust base rule of round N (rebase_base.corrected_base; no frozen base, so
step 3 fails -> still unresolved). Missing trees/blobs are fetched lazily from github.com (no code run). Detector,
net-key weights and size cap are those of Phase 2. Then recompute, in stratum H:
  T-a. frozen H1 with these PRs added;  T-b. frozen H1 without the 39 agent fallback-base PRs (equal rule: no fallback);
  T-c. the stratified Mantel-Haenszel H1 among Python PRs (Section 5.3 recipe) with the PRs of T-a.
Predictions:
T1. At least 30 of the 40 human PRs get a base.
T2. Fewer than 20% of the newly resolved human PRs add a suppression.
T3. T-a and T-b each stay within 1.0 pp of the frozen +6.2 pp.
T4. T-c stays within 1.0 pp of the Section 5.3 estimate (-0.1 pp).
