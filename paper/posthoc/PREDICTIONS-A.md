# Post hoc analyses, round A (written 2026-12-14 before running them)

Status: POST HOC. None of these analyses is named in the frozen design (study-001/DESIGN.md). They do not change the
three confirmatory tests or their numbers. They use only the derived Phase 2 outputs already in this package.
No new data, no model calls. Same seed (20261118) and 10,000 repository resamples as the frozen bootstrap.
Decision rule for every contrast below: we call a difference "clear" only if |estimate| > 2 bootstrap SD;
otherwise "not established". No decision words of the frozen plan are used.

## P1. Breadth without the agent patch screen (symmetric H2a)
Question: the frozen H2a takes agent suppressions only from PRs flagged by the Phase 1 patch screen, but human
suppressions from all sampled human PRs. Does the breadth gap hold when agent suppressions come from the H1 agent
sample (PRs drawn by hash regardless of the screen), measured from the same git diffs as the human PRs?
Units: added suppressions (weighted as in H2a) of the stratum-H H1 agent PRs vs the H2a human units; matched repos.
Prediction: negative (agents less often broad), |estimate| >= 10 pp, larger SD than the frozen H2a (fewer repos).

## P2. Recall of the Phase 1 patch screen
Question: among H1 agent PRs that add a suppression in the git diff, what share did the AIDev-patch screen flag?
Prediction: between 70% and 95%. Descriptive; also report breadth of screened vs unscreened adders.

## P3. H1 on a common cohort
Question: does the H1 gap remain when both groups have the same eligibility (PR adds >= 1 Python line), the same
creation window (2025-01-01 to 2025-06-28, the human window) and a fixed repository support?
P3a: confirmatory H1 estimator on all PRs, restricted to the repositories matched in the Python-PR analysis
     (separates support change from eligibility change). Prediction: close to +6.2 pp.
P3b: PRs that add >= 1 Python line, both groups created in the human window. Prediction: below +3.5 pp, not clear.
P3c: stratified risk difference over repository x size quintile cells (Mantel-Haenszel weights
     n_a*n_h/(n_a+n_h)), PRs that add >= 1 Python line. Prediction: between -1 and +3 pp, not clear.
P3d: suppressions per 1,000 added Python lines in the P3b cohort. Prediction: not clear.
