# Post hoc round O: detector recall and net counting in the Phase 2 diffs (written 2026-12-16, before sampling)

Status: POST HOC (asked for by blind reviews D and E). Data: stratum-H Phase 2 PRs (done, under the size cap), diffs
rebuilt with the rebase-robust base of round N on the copied clones; no new download.
Recall sample: added Python comment lines (text after '#', or lines starting with '#') that the detector does not flag.
Per group (agent, human) 100 lines that mention a tool or a suppression word (noqa, ignore, disable, enable, pylint,
mypy, pyright, pyre, type:, nosec, bandit, flake8, ruff, skip, suppress, lint, pragma) and 50 random comment lines,
at most 3 per PR, drawn with seed 20261216. The 300 lines are shuffled, group labels removed, and labeled blind by
GPT-6.2-sol (Codex, read-only, no tools needed): is the line a static-analysis suppression directive (Y/N), which tool.
Net counting: per PR, gross added suppression lines (any added line the detector flags) vs the net-key count.
Predictions:
O1. The coder finds at most 3 suppressions among the 150 lines of each group.
O2. The miss counts of the two groups differ by at most 3.
O3. Counting gross instead of net added suppressions changes the H1 outcome (adds >= 1) for at most 2% of H1 PRs in
    each group.
