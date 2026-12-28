# Post hoc round N: Phase 2 with a rebase-robust base (written 2026-12-16, before computing)

Status: POST HOC, a measurement check found while validating round L. The frozen Phase 2 base is the merge base of the
PR head and the last first-parent default-branch commit before the PR was created. If a PR branch was later rebased
onto a newer default branch, that base is too old and the diff includes other authors' changes. Evidence before any
corrected number: for 3,054 Phase 2 agent PRs with complete AIDev patches, 21% of git diffs have more than twice the
added Python lines of the AIDev patches, and 191 H1 agent PRs add a suppression in the git diff but not in the patches
(18 the reverse).
Corrected base, the same rule for both groups: (1) merge base of the head and the current default-branch tip, if it is
not the head itself (unmerged, squash- or rebase-merged PRs); (2) otherwise the merge base of the head and the first
parent of the default-branch merge commit whose second parent is the head; (3) otherwise the frozen base.
Validation: agreement with the AIDev patches for agent PRs (adds >= 1 suppression; added Python lines within 10%).
Predictions:
N1. The corrected base agrees with the AIDev patches more often than the frozen base (adds-agreement and line ratio).
N2. The corrected H1 estimate (frozen estimator, stratum H, size cap) is smaller than the frozen +6.2 pp.
N3. The corrected H2a estimate stays negative and clear (|est| > 2 SD).
N4. The corrected per-1,000-line difference among Python PRs is not clear.
The confirmatory results remain those of the frozen plan; round N is a sensitivity analysis.
