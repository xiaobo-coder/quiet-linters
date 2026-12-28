# Post hoc round H: when in the PR does the suppression arrive? (written 2026-12-15, before any fetch)

Status: POST HOC; not in the frozen design; does not change the confirmatory tests. New public data: the commit
history of the suppression-adding PRs (git fetch of the recorded PR heads and bases, commit metadata and the diffs of
the touched files only; no code is run, no API is used).
Units: all PRs behind the H2a units (362 agent PRs, 57 human PRs). For each added suppression line at the head
(path, line), the introducing commit is the earliest non-merge commit in base..head whose diff adds a line equal (after
stripping whitespace) to the head line. Not found (e.g., only via a merge) -> "unresolved", reported, not imputed.
Per PR:
- FOLLOWUP: a suppression is introduced in a commit other than the PR's first non-merge commit.
- QUIET: an introducing commit (a) has a message that names a linter, type checker or CI (regex: lint, linter, mypy,
  ruff, flake8, pylint, pyright, pyre, type check, type error, typing, ci, pre-commit, noqa, type: ignore, checks), or
  (b) only adds or edits suppression comments (every changed Python line differs from a removed line only in its
  trailing comment, or is an own-line directive).
Outcomes: shares among PRs with resolved introducing commits; group difference with the repository bootstrap
(seed 20261118, 10,000 resamples); "clear" if |estimate| > 2 SD. Descriptive by agent.
Predictions:
K1. At least 20% of suppression-adding agent PRs are QUIET.
K2. The agent QUIET share is higher than the human share (positive estimate; clarity not predicted, 57 human PRs).
K3. Among agents with >= 30 PRs, OpenAI Codex has the lowest FOLLOWUP share (its PRs are mostly one commit).
