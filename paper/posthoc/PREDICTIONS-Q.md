# Post hoc round Q: what the suppressed warnings say (exploratory; written and hashed before any computation)

Question (co-author review, 2026-12-16): are the warnings behind added suppressions real problems or false alarms?
Sample: all 200 human `type: ignore` and `noqa` lines of the RQ2 sets and 200 agent lines drawn at random
(seed 20261216, at most 8 per repository). At each PR head, in the round F sandbox (no network, no project
dependencies, the project's own configuration), the directive is removed and mypy or ruff is rerun; the diagnostics
on that line are kept with their messages. Lines without a diagnostic and diagnostics that only report missing
imports are reported as such and not labeled.
Labeling: each remaining item (diagnostic text plus 10 lines of code around it, group and agent names hidden) is
labeled by two blind model coders (GPT-6.2-sol through Codex, Claude Opus 5.5) into R real problem with a possible
runtime fault, S real but style or hygiene only, F false alarm of the checker, U cannot tell from the excerpt.
Descriptive only; no group test. Cohen's kappa between coders; the main reading uses items where both agree.

Predictions:
- Q1: in each group, at least 20% of the labeled type: ignore items are R (both coders agree).
- Q2: in each group, most labeled noqa items are S.
- Q3: kappa between the two coders is at least 0.6.
- Q4: fewer than half of the sampled lines yield a labelable diagnostic (no dependencies installed).
