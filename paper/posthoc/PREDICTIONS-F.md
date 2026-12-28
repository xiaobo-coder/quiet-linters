# Post hoc check F: checkers under each project's own configuration (written 2026-12-14, before any snapshot is fetched)

Status: POST HOC; not in the frozen design; does not change the confirmatory tests. New public data: PR-head snapshots
(shallow fetch of the PR head commits already recorded in Phase 2), read with git plumbing; checkers run in the pinned
Phase 2 image (ruff 0.17.5, mypy 2.4.1) with --network none, read-only snapshot, no dependencies installed.

Sample: added noqa and type: ignore suppressions from the H2a units (stratum H), at most 4 per repository and group,
seed 20261214; all human lines that fit the cap and an equal number of agent lines, split by form as available.
Per suppression, at the PR head, with the project's own configuration files (no --isolated, no --config-file=):
- kept:    is the directive reported unused (ruff RUF100 added via --extend-select; mypy --warn-unused-ignores)?
- removed: with only this directive deleted from the line, does the checker report a diagnostic on that line?
  Classes: HIDES (a diagnostic appears; for coded directives, one of the listed codes), ENV (only import/stub errors,
  explained by the missing dependencies), NONE (nothing on the line), FAIL (checker did not run).
Outcomes: share HIDES among decidable (HIDES + NONE) lines, by group and form; group difference with the repository
bootstrap (seed 20261118, 10,000 resamples), "clear" if |estimate| > 2 bootstrap SD.
Predictions:
F1. For both groups, most decidable type: ignore lines HIDE a mypy diagnostic (share > 50%).
F2. For noqa, the HIDES share is lower than for type: ignore in both groups (projects often enable fewer ruff rules
    than the noqa codes name, and flake8 plugin codes are unknown to ruff).
F3. The agent-human difference in the HIDES share is not clear (|estimate| <= 2 SD).
Limits stated in advance: no dependencies, so mypy sees unresolved imports as Any and under-reports; flake8-only
configurations are read by ruff only where ruff supports them.
