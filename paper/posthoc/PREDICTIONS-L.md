# Post hoc round L: agent vs human suppressions in TypeScript, Go and Rust from git diffs (written 2026-12-15, before any fetch)

Status: POST HOC. Extends Section 5.9 (agents only) with a human comparison, measured like Phase 2.
Frame: repositories whose AIDev primary language is TypeScript, Go or Rust that have >= 1 eligible human PR in AIDev v3
(same human filters as phase2_select.py: no bot authors, no agent signature, not an AIDev agent PR) and >= 1 agent PR in
AIDev v5. Per repository up to 30 human and 30 agent PRs, chosen by SHA-256 of the PR id (all agent PRs, whether or not
they add a suppression).
Diffs: as Phase 2, for both groups alike: refs/pull/N/head and the default branch over HTTPS (partial fetch, no API, no
credentials, no code run); base = merge base of the head and the last first-parent default-branch commit before the PR
was created; no fallback base (unresolved PRs dropped in both groups). git diff -M --unified=0 base head on files of the
repository's language; detector paper/analysis/supp_detect_ml.py (unchanged since round K); per-key net counting.
Size cap as A1 (> 50 changed files or > 5,000 added lines of the language: excluded).
Units: PRs that add >= 1 line of the language (same eligibility for both groups, unlike frozen H1).
Estimators: pooled difference over matched repositories, repository bootstrap (seed 20261118, 10,000), "clear" if
|estimate| > 2 SD; Mantel-Haenszel over repository x size-quintile cells as in Section 5.4.
Predictions (TypeScript is the main language; Go and Rust are reported but tested only in L6):
L1. TypeScript: agent minus human share of PRs adding >= 1 suppression is positive (pooled, matched repositories).
L2. TypeScript: within repository x size-quintile cells, the difference is not clear.
L3. TypeScript: agent minus human suppressions per 1,000 added lines is not clear.
L4. TypeScript: agent added suppressions are less often blanket (no rule named) than human ones (negative estimate).
L5. TypeScript: among added @ts-ignore / @ts-expect-error lines, agents use @ts-expect-error more often than humans.
L6. Go and Rust (pooled over both languages): the per-1,000-line difference is not clear.
Secondary: same contrasts restricted to PRs created 2025-01-01 to 2025-06-28 in both groups; merged PRs only.
