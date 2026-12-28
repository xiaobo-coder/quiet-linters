# Post hoc round XP: PR units in the round X data (written 2026-12-22, after round X results, before this analysis)

Why: a referee asks for a contemporaneous PR cohort with symmetric eligibility. In the round X clones, a PR merged
by squash appears on the default branch as one non-merge commit whose subject ends with "(#N)". Restricting round X
to these commits gives merged PRs from the same 141 repositories, 2026-04 to 2026-11, with one eligibility rule for
both groups (the squash diff adds >= 1 Python line) and the PR's own attribution signals (squash message, author).

Rule (fixed before computing): unit = round X commit (status done) whose subject matches \(#[0-9]+\)\s*$ .
Everything else as round X (same records, detector, size cap, estimators, seed, "clear" rule). No new fetch.
Known limits: PRs merged with a merge commit or by rebase are not included; squash messages can drop agent
trailers, which moves agent PRs into the human group and pulls the groups together.
These predictions are written after seeing round X, so they are not independent of it.

XP1 per 1,000 added Python lines, agent - human: not clear.
XP2 share of PRs that add >= 1 suppression, agent - human: positive.
XP3 XP2 within repository x size quintile: not clear.
XP4 broad share, agent - human: not clear.
If fewer than 8 repositories have both groups, too small to read.
