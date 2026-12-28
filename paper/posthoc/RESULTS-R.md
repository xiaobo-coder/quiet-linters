# Round R results: mypy with project dependencies (pilot; PREDICTIONS-R.md hashed 2026-12-16T23:09:50Z; deviation note)

Sample: 50 `type: ignore` lines from the round Q sample (25 agent, 25 human; 40 PR head snapshots).
Install: 27 snapshots declare dependencies; all of them installed as wheels in 16; 13 declare none that can be read without running code (e.g., setup.py only).
Median time per snapshot 17 s (first pass under shared load; reruns one at a time).

| | agent | human |
|---|---|---|
| mypy failed (out of memory 6, pydantic mypy plugin not importable 6, other 1) | 7 | 6 |
| mypy ran | 18 | 19 |
| no diagnostic once the comment is removed (mypy reports the ignore unused) | 10 | 10 (8 reported unused) |
| only missing-import diagnostics | 0 | 1 |
| labelable | 8 | 8 |
| both coders: R / S / F; disagree | 0 / 3 / 2; 3 | 0 / 3 / 0; 5 |

Coder agreement 8 of 16 (kappa 0.20). Only one item got R from one coder (Codex; a union-attr on a possibly None
model class, human PR); Claude labeled it U.

- R1 held: 16 of 27 snapshots with declared dependencies installed fully.
- R2 failed: 16 labelable lines with dependencies vs 15 without (same 50 lines).
- R3 failed: no item is R by both coders.
- R4 held: median 17 s.

Reading: with dependencies, the main change is not new warnings but that many `type: ignore` lines suppress nothing at
the head (with the pinned mypy 2.4.1, not the version the project used at the time). The pilot does not support
extending the audit to a full study under this design: memory and plugin failures hit a quarter of the lines, and model
agreement on the few labelable items is low.
