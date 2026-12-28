# Post hoc round X: results (2026-12-22)

Predictions: PREDICTIONS-X.md, SHA-256 a6967f87818e0e4027d56a6c8cf8549e28cc14c3cbed0b014265f9978359c76d, written before any clone.
Clones: 141 listed; 128 cloned (10.7 GB); 13 had no commits since 2026-03-01 (git refuses the shallow clone); none over 2 GB.
Units: 24,054 agent and 66,301 human commits from 121 repositories (68% of agent commits Claude Code; median 86 vs 54
added Python lines); dropped: 20,247 bot, 1,591 other-AI, 37 boundary commits; capped 501 agent, 705 human.

X1 HELD. Per 1,000 added Python lines 2.05 (agent) vs 2.09 (human); -0.04 +- 0.25, 101 repositories, not clear.
X2 HELD. Share adding >= 1 suppression 13.1% vs 10.0%; +3.1 +- 1.3 pp, clear, positive.
X3 HELD. Within repository x size quintile +0.8 +- 0.5 pp, not clear.
X4 FAILED. Broad share 13.5% vs 14.8%; -1.4 +- 5.4 pp, 69 repositories, not clear (predicted clear negative).
X5 HELD (direction). Without BerriAI/litellm, Azure/azure-sdk-for-python, pytorch/pytorch, OpenAdaptAI/OpenAdapt
   (39% of human suppressions): -4.5 +- 4.6 pp, 65 repositories, negative, not clear.
Reading: the size-aware frequency result replicates in a fresh, symmetric, contemporaneous cohort of the same
repositories; the Phase 2 breadth gap (-37.4 pp) does not, so it is a property of the sampled PRs and period.
