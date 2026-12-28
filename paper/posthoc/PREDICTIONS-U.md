# Post hoc round U (2026-12-22): one model per outcome. Written before any U number was computed.
Reviewers asked for a single model per outcome instead of many post hoc rows.
U-freq: suppressions added per added Python line. Poisson model with repository fixed effects, log(added Python
  lines) offset and a group indicator; the repository effects are conditioned out (conditional Poisson = binomial
  split of each repository's count by line exposure), so the group rate ratio solves one score equation.
  Units: H1 PRs of stratum H that add >= 1 Python line (the Section 5.3 Python-PR set). Count = added_sa.
U-prob: PR adds >= 1 suppression. Mantel-Haenszel odds ratio over repository x size-quintile cells (Section 5.3 cells).
U-broad: added suppression is broad. Mantel-Haenszel odds ratio over repositories (H2a units, net-key weights).
Uncertainty: repository-clustered bootstrap, B = 10,000, seed 20261118; SD of the log ratio; "clear" if |log| > 2 SD.
The same three models are also fitted on the PRs removed by the size cap (round N rows, rebase-robust base; capped
stratum, descriptive).
Predictions:
U1. Rate ratio (agent / human) per line is between 0.8 and 1.25 and not clear.
U2. MH odds ratio of adding >= 1 suppression is between 0.8 and 1.25 and not clear.
U3. MH odds ratio of a broad suppression is below 0.5 and clear.
U4. In the capped stratum the breadth odds ratio is between 0.5 and 2 (no clear gap).
