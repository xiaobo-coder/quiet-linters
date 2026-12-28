# Round Q results: what the suppressed warnings say (predictions: PREDICTIONS-Q.md, hashed 2026-12-16T22:08:51Z)

Sample: 400 lines (200 human = all RQ2 human `type: ignore`/`noqa` lines; 200 agent, at most 8 per repository).
Sandbox of round F (no network, no project dependencies, project configuration), directive removed, checker rerun.

| | agent type: ignore | human type: ignore | agent noqa | human noqa |
|---|---|---|---|---|
| sampled | 129 | 134 | 71 | 66 |
| no diagnostic on the line | 78 | 90 | 33 | 29 |
| only missing-import diagnostics | 13 | 9 | - | - |
| line changed / not run | 18 | 8 | 0 | 0 |
| labeled | 20 | 27 | 38 | 37 |
| both coders: R (runtime risk) | 0 | 0 | 0 | 0 |
| both coders: S (style/hygiene) | 7 | 3 | 29 | 25 |
| both coders: F (false alarm) | 4 | 14 | 6 | 0 |
| coders disagree | 9 | 10 | 3 | 12 |

Coders: GPT-6.2-sol (Codex, effort high) and Claude Opus 5.5 (claude -p, no tools), blind to group.
Agreement 72%, Cohen's kappa 0.47. Codex alone labeled 16 items R (2 agent, 14 human); 11 of the 14 human ones are
ruff ASYNC230/ASYNC251 findings (blocking open/sleep in async tests) in one repository (marimo); Claude labeled them S.

- Q1 failed: no item is R by both coders, in either group (predicted >= 20% of labeled type: ignore items).
- Q2 held: most labeled noqa items are S in both groups (29/38 agent, 25/37 human).
- Q3 failed: kappa 0.47 < 0.6; the disagreements are mostly R vs S on test code and F vs S on type: ignore.
- Q4 held: 122 of 400 lines (31%) gave a labelable diagnostic.

Reading: without dependencies, most `type: ignore` lines show no diagnostic at all, so the type errors most likely to
matter (library types, None handling) are out of reach; the warnings this sandbox can reproduce behind suppressions are
mostly style or false alarms in both groups. This is descriptive and bounded by the sandbox; it neither shows that
agent suppressions hide real faults nor that they do not.

Note (2026-12-16, found during round R): the root mypy.ini of one PyTorch snapshot (pytorch__pytorch__8d6f51f3ac28)
names two plugin files from the repository (mypy_plugins/check_mypy_version.py, mypy_plugins/sympy_mypy_plugin.py).
mypy imported them inside the offline, non-root sandbox and then crashed (rc 2); the line was classified FAIL and not
labeled. No other sampled snapshot of rounds F, Q or R has a root configuration that names a repository-local plugin.
