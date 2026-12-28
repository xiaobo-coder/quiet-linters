# Post hoc round H: results (2026-12-15; predictions in PREDICTIONS-H.md, SHA-256 in PREDICTIONS-H.sha256)

Units: 362 agent and 57 human suppression-adding PRs; 360 / 57 resolved (2 agent heads missing); 560 introducing commits.
- FOLLOWUP: agent 52.5% (189/360), human 77.2% (44/57); multi-commit PRs 73.1% vs 96.5%.
- QUIET (planned rule): agent 26.1% (94/360), human 19.3% (11/57); +13.9 +- 7.3 pp, 23 repositories, not clear.
- Suppression-only commits: agent 16 PRs (4.4%), human 0; +5.3 +- 2.4 pp, clear. All 16 checked by hand: genuine
  (e.g. Copilot "fix type", "fix mypy", "Fix pyright errors ... by adding ignore comments").
- Validation added after seeing matches (disclosed as post hoc to this round): a blind second coder (GPT-6.2-sol via Codex
  0.177, read-only; agent names and trailer lines removed; prompt in commitorder/label_prompt.txt) labeled all 560
  introducing-commit messages S / T / N. Planned message regex vs coder S: precision 0.51, recall 0.85.
  QUIET with coder labels (S or suppression-only): agent 14.7% (53/360), human 10.5% (6/57); +6.0 +- 5.8 pp, not clear.
Predictions:
- K1 (>= 20% of agent PRs QUIET): HELD under the planned rule (26.1%), FAILS with the coder labels (14.7%).
- K2 (agent QUIET share > human): HELD in sign under both (not clear).
- K3 (OpenAI Codex lowest FOLLOWUP among agents with >= 30 PRs): FAILED (Cursor 29% < Codex 40%). Copilot's 100% is
  an artifact of its empty first "Initial plan" commit.
