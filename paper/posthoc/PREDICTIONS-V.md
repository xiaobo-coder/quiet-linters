# Post hoc round V (2026-12-22): validate the reconstructed diffs against GitHub's own PR diff. Written before any V fetch.
Reviewer request: check both base rules against what reviewers saw. Reference: the PR diff that github.com serves at
https://github.com/<owner>/<repo>/pull/<n>.diff (public web page, no API, no login, no code run; ~2 s between calls).
Sample (seed 20261222), stratum-H H1 PRs with status done: 60 agent and 60 human drawn at random, plus 20 agent and 20
human drawn at random among the PRs whose base changed in round N. Each GitHub diff is parsed and measured with the
Phase 2 code (parse_diff, measure: detector, net-key weights, Python files only).
Per PR and per base rule (frozen, rebase-robust): (a) same "adds >= 1 suppression" outcome as the GitHub diff;
(b) Python added lines within 10% of the GitHub diff. PRs whose page fails or whose diff is truncated are reported.
Predictions:
V1. Frozen base: outcome (a) agrees with GitHub for >= 90% of the random agent PRs and >= 90% of the random human PRs.
V2. The two groups' agreement on (a) differs by less than 5 pp (random samples, frozen base).
V3. Among changed-base PRs, the rebase-robust base agrees on (a) at least as often as the frozen base.
V4. Among changed-base PRs, the rebase-robust base is within 10% on (b) more often than the frozen base.
