# Post hoc round W: landing and fixed-horizon fate of added suppressions (written 2026-12-22, before any fetch)

Why: reviewers note that Supporting Information S2 (round J) measures exact-text presence at one tip snapshot,
does not verify that a line reached the default branch, and gives unequal follow-up.

Units: the same merged suppression-adding RQ2 PRs as round J (172 agent, 40 human units; 782 suppression lines),
plus up to five other added lines (no suppression, >= 20 characters) from the same PRs and files, drawn as in round J.
Data: each repository's default branch, history since 2025-01-01 (first-parent order), fetched from GitHub.

Definitions (fixed before the run):
- Landing: the earliest first-parent default-branch commit at or after PR creation whose version of the file contains
  the exact stripped line text, searched up to 60 days after creation. Landing date = that commit's committer date.
- Horizon H = 180 days after landing (sensitivity: 90 days). Eligible only if the default-branch history reaches H.
- Status at H (snapshot = last first-parent commit before landing + H):
  SURVIVES (exact text in the file); MODIFIED (no exact match, but a line in the file carries the same suppression
  form and difflib ratio >= 0.6 to the original); REMOVED (file present, neither); FILE_GONE (path absent).
  Ordinary lines use SURVIVES / REMOVED / FILE_GONE only (MODIFIED = difflib ratio >= 0.8 to some line).
- Removal share = REMOVED / (SURVIVES + MODIFIED + REMOVED), files present at H. FILE_GONE reported separately.
- Contrasts: repository-clustered bootstrap, B = 10,000, seed 20261222, weights as in round J (per PR then per repo);
  "clear" = |estimate| > 2 SD.

Predictions:
W1. At least 90% of agent and of human suppression lines land (found on the default branch within 60 days).
W2. Among landed, eligible lines in files present at 180 days, at least 60% of agent and of human suppression
    lines are SURVIVES or MODIFIED.
W3. Agent minus human removal share at 180 days (matched repositories) is not clear.
W4. In agent PRs, suppression lines are removed more often than ordinary lines from the same PRs at 180 days (clear).
W5. MODIFIED is under 10% of landed suppression lines in each group.
