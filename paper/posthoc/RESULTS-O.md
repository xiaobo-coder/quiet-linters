# Post hoc round O: results (2026-12-16; predictions in PREDICTIONS-O.md, SHA-256 in PREDICTIONS-O.sha256)

Candidates (undetected added comment lines in stratum-H H1 PRs, round N base): agent 810 keyword / 25,185 plain;
human 267 / 6,470. Sample: 100 keyword + 50 plain per group (seed 20261216, <= 3 per PR), shuffled, group hidden.
Blind coder: GPT-6.2-sol via Codex (read-only, effort high), one call, 300 of 300 labeled (prompt.txt, labels_codex.txt).
- O1 (<= 3 suppressions per group): agent 3, human 2. HELD.
  agent: three "# ty: ignore[...]" comments (Astral's ty type checker, not among the studied tools);
  human: "# pragma: allowlist secret" (detect-secrets) and a file-level "# mypy: disable-error-code=..." (studied tool,
  form not covered by the detector).
- O2 (counts differ by <= 3): 3 vs 2. HELD.
- O3 (gross vs net changes H1 outcome for <= 2% per group): agent 36 of 1,839 (2.0%), human 10 of 693 (1.4%). HELD.
Outputs: paper/expected/{numbers_recall.tex, recall.json} (run_recall.py analyze on paper/posthoc/recall/).
