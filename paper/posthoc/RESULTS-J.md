# Post hoc round J: results (2026-12-15; predictions in PREDICTIONS-J.md, SHA-256 in PREDICTIONS-J.sha256)

Units: 172 agent and 40 human merged PRs behind RQ2 (all 212 resolved); default-branch tips fetched 2026-12-15 (tips.json).
Suppressions whose file still exists at the tip: agent 296 of 535 survive (55.3%), human 62 of 105 (59.0%).
Baseline lines (up to 5 other added lines per PR in the same files): agent 71.6%, human 61.2%.
- J1 (both groups > 70% survive): FAILED (55.3% and 59.0%).
- J2 (suppressions survive at least as often as baseline lines): agent -16.3 +- 5.8 pp (43 repositories, clear) FAILED;
  human +1.6 +- 9.8 pp (19 repositories) held. Without the repository with the most agent suppressions
  (567-labs/instructor) the agent difference is -12.0 pp.
- J3 (agent - human difference in survival not clear): -4.2 +- 15.4 pp, 14 repositories, not clear. HELD.
Human PRs are older (2025 H1), so they had more time to be edited; the within-group baseline contrast is time-matched.
Outputs: paper/expected/{numbers_survival.tex, survival.json} (run_survival.py analyze on paper/posthoc/survival/).
