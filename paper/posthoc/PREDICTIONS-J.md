# Post hoc round J: do added suppressions survive? (written 2026-12-15, before any fetch)

Status: POST HOC; does not change the confirmatory tests. New public data: the current default-branch tip of each
repository (shallow, partial git fetch from github.com; no API; no code run); the PR histories fetched in round H.
Units: merged PRs behind the H2a units (agent suppression-adding PRs and human H1 PRs that add a suppression).
Per added suppression line at the PR head (path, line text): SURVIVES if a line with the same text (whitespace
stripped) is in the same path at the tip; FILE_GONE if the path is absent at the tip; otherwise REMOVED.
Baseline: up to 5 other added non-blank lines of >= 20 characters from the same files of the same PR (seed 20261215),
classified the same way.
Outcomes: survival share among suppressions whose file still exists; same for baseline lines; agent - human
difference; suppression - baseline difference within group; repository bootstrap (seed 20261118, 10,000); "clear" if
|estimate| > 2 SD. Tip date recorded; PR age (months from merge to tip) reported by group.
Predictions:
J1. In both groups, more than 70% of the added suppressions whose file still exists survive at the tip.
J2. Within each group, suppressions survive at least as often as the baseline lines (estimate >= 0).
J3. The agent - human difference in suppression survival is not clear.
