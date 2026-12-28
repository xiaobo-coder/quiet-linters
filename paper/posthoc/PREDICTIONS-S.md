# Post hoc round S (2026-12-22): repository-level view of H2a. Written before any S number was computed.
Data: the frozen H2a units of the 23 matched repositories (paper/expected/h2a_repos.csv was already published in round C;
its per-repository shares were seen before this file, so S1 and S2 are descriptive checks, not tests).
New computations: (a) the H2a difference with the SAME repository weights on both sides, weights = human unit weight
per repository ("human-standardized": sum_r w_h,r (a_r - h_r) / sum_r w_h,r) and weights = agent unit weight
("agent-standardized"); repository-clustered bootstrap, B = 10,000, seed 20261118, SD reported;
(b) the same two contrasts on the unscreened agent sample of round B (agent units from all agent PRs, not only
patch-screened ones), on the repositories matched in that sample.
Predictions (decision: "held" if true):
S1. Agent broad share is lower than the human one in at least 14 of the 22 untied repositories.
S2. Among repositories with >= 5 human weighted lines, agent is lower in at least 7 of 11.
S3. Human-standardized difference (screened sample) is negative and |est| > 2 SD.
S4. Agent-standardized difference (screened sample) is negative, but |est| < 2 SD (the agent-heavy repositories have
    small gaps).
S5. Both standardized differences on the unscreened agent sample have the same signs as in S3 and S4.
