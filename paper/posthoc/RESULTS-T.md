# Round T results (2026-12-22; run_symbase.py; PREDICTIONS-T.md ed2e8fe3...)
43 base_unresolved PRs (40 human, 3 agent) in 10 repositories; copies of the Phase 2 clones; lazy fetch from github.com.
- Resolved with the round N rule: 1 human PR (merge-commit parent; it adds no suppression).
- 34 human PRs: the head shares no history with the fetched default branch (e.g. rewritten history; in two
  repositories the oldest default-branch commit is newer than the PR).
- 5 human and 3 agent PRs: the head is already on the default branch and no merge commit names it, so git alone
  cannot recover the PR's first commit.
T1 FAILED (1 of 40, predicted >= 30). T2, T3 (T-a) and T4 not evaluable (no new PRs to add).
T-b (equal rule, no fallback base for either group): only 5 of the 39 agent fallback-base PRs are in the stratum-H H1
set; without them H1 is +6.2 +- 1.5 pp (131 repositories), frozen +6.2 -> the T-b part of T3 held.
Reading: the 40 human PRs cannot be measured from git; the bounds of round I (worst +0.9, best +6.9) stay the reference.
Diagnosis per PR: T-diagnosis.txt; rows: rows.jsonl.
