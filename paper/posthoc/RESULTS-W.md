# Post hoc round W: results (2026-12-22)

Predictions: PREDICTIONS-W.md, SHA-256 fc9a39c17f4c6aef01811e302f6a7b8d20d13266b02b6bff707dd5a655f53a17, written before any fetch.
Run: run_landing.py run over 58 repositories, 212 merged PRs (172 agent, 40 human), all done; no fetch errors.
Rows: posthoc/landing/rows.jsonl. Numbers: generated/landing.json, numbers_landing.tex.

W1 FAILED. Agent suppression lines landed 96.0% (602 of 627); human 85.8% (133 of 155). Of the 22 human lines that did
   not land within 60 days, 15 come from one Kiln-AI PR. Median landing 0.6 (agent) and 0.8 (human) days after creation.
W2 HELD. At 180 days, files present: agent 81.1% kept (SURVIVES or MODIFIED, 530 lines), human 93.4% (106 lines).
W3 HELD (borderline). Agent minus human removal share at 180 days +9.0 +- 5.0 pp (17 repositories), not clear
   (|est| < 2 SD). 90 days: +7.1 +- 4.4 pp.
W4 HELD. Agent suppression minus ordinary-line removal at 180 days +9.1 +- 4.3 pp (43 repositories), clear;
   +5.5 pp pooled without TracecatHQ/tracecat (29 of 100 removed agent suppressions). 90 days: +6.1 +- 3.2 pp (not clear).
   Humans: +0.8 +- 3.3 pp.
W5 HELD. MODIFIED 6.5% (agent) and 5.3% (human) of landed suppression lines.
FILE_GONE at 180 days: 51 agent and 12 human lines (path absent; renames not followed).
Reading: almost all agent suppressions reach the default branch; at a common 180-day horizon about one in five
agent suppressions in surviving files has been removed, more than ordinary lines from the same PRs; the human
group shows no such gap, but the agent-human difference itself is not clear.
