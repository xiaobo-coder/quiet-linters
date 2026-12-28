# Post hoc held-out replication E (written 2026-12-14 before any clone or count)

Status: POST HOC. Not in the frozen design. Does not change the confirmatory tests. No model calls.

Question. Do the two post hoc readings of the paper hold outside the Phase 2 sample and after the AIDev period:
(i) per added Python line, agent-signed and unsigned changes add suppressions at similar rates;
(ii) agent suppressions are less often broad than human ones?

Repositories (fixed rule, applied before cloning): the 20 Python repositories of AIDev v5 (language Python, not
forked) with the most merged agent PRs, excluding the 250 Phase 2 repositories. Ranking uses AIDev metadata only.
Period: commits with author date 2026-04-01 to 2026-11-30 (after the last AIDev v5 PR, 2026-03-31).
Data: public git only (shallow bare clones over HTTPS, history since 2026-03-01; no checkout; no repository code run;
no API tokens). Stop if the clones exceed 2 GB in total.

Units. Non-merge commits that add >= 1 non-blank line to a .py/.pyi file, diffed against their parent
(git diff -M --unified=0). Commits whose parent is outside the shallow history are dropped. Same size cap as the
paper (more than 50 changed Python files or more than 5,000 added Python lines: excluded).
Attribution (from the commit message and author/committer identity, case-insensitive):
  agent  = signature of one of the six AIDev agents: Claude Code ("Generated with [Claude Code]",
           "Co-Authored-By: Claude", noreply@anthropic.com), Copilot (copilot-swe-agent, "Co-authored-by: Copilot"),
           Codex (chatgpt-codex-connector, "Co-authored-by: Codex"), Cursor (cursoragent@cursor.com, cursor[bot],
           "Co-authored-by: Cursor"), Devin (devin-ai-integration), Jules (google-labs-jules);
  other AI = signatures of other assistants (aider, gemini, openhands, windsurf, amp, "Co-authored-by: ... AI"):
           dropped from both groups;
  bot    = author or committer name ending in [bot] or containing dependabot / renovate / pre-commit-ci /
           github-actions, when no agent signature: dropped;
  human  = everything else ("unsigned"; may include undisclosed agent use, which pulls the groups together).
Counting: the frozen detector (study-001/code/supp_detect.py) and the paper's net-key rule per commit.
Estimators: the frozen pooled difference over repositories with both groups, repository-clustered bootstrap
(seed 20261118, 10,000 resamples), reported as estimate +/- bootstrap SD. A repository enters a contrast if it has
>= 1 unit in each group.

Predictions and decision rule ("clear" = |estimate| > 2 bootstrap SD; otherwise "not established"):
E1 suppressions per 1,000 added Python lines, agent - human: not established; both rates between 0.5 and 5.
E2 share of commits that add >= 1 suppression, agent - human: positive (agent commits are larger).
E3 E2 stratified by repository x size quintile (Mantel-Haenszel weights): not established.
E4 share of added suppressions that are broad, agent - human: negative. We do not predict that it is clear.
If fewer than 8 repositories have both groups for a contrast, we report it as too small to read.
We report every result, including nulls and reversals.
