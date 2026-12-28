# Post hoc round K: results (2026-12-15; predictions in PREDICTIONS-K.md, SHA-256 in PREDICTIONS-K.sha256)

Mining: 191,801 eligible agent PRs, 134,774 with patch rows (mine_ml.py, 165 s). Units: PRs adding >= 1 line of the language.
Precision: 155 detected added lines (about 30 per language, precision_sample.txt) read by the coding assistant: all genuine
suppressions; no detector change.

| Language | PRs | Repos | Adds (%) | Per KLOC | Blanket (%) |
|---|---|---|---|---|---|
| Python (Phase 1) | 43,026 | 4,137 | 13.0 +- 0.8 | 1.80 +- 0.15 | 16.4 +- 2.8 |
| TypeScript | 75,939 | 4,203 | 6.7 +- 0.4 | 0.49 +- 0.04 | 32.3 +- 3.0 |
| JavaScript | 7,095 | 1,149 | 3.9 +- 0.5 | 0.41 +- 0.11 | 39.1 +- 12.8 |
| Go | 25,478 | 1,859 | 5.4 +- 1.1 | 0.56 +- 0.09 | 1.4 +- 0.5 |
| Java | 6,393 | 694 | 8.0 +- 0.7 | 0.95 +- 0.33 | 35.4 +- 22.2 |
| Rust | 18,221 | 1,360 | 12.6 +- 0.9 | 0.95 +- 0.13 | 0.4 +- 0.2 |

- K1 (every share in 2-15%): HELD.
- K2 (TypeScript highest; Go and Java lowest): FAILED (order JS < Go < TS < Java < Rust).
- K3 (@ts-ignore outnumbers @ts-expect-error in TypeScript): FAILED (expect-error 70.1% of 5,687 added type escapes).
- K4 (blanket highest in TS and JS, lowest in Java and Rust): FAILED (Rust < Go < TS < Java < JS). One repository
  (codenameone/CodenameOne) adds 983 of 991 Java blanket lines (NOPMD); without it the Java blanket share is 0.5%.
- K5 (every language 0.5-5 per 1,000 lines): FAILED narrowly (TypeScript 0.49, JavaScript 0.41).
Scope ("wide") is in posthoc6.json but not comparable across languages (Rust attributes and Java annotations are item-scoped).
Among agents with >= 200 PRs in a language, Claude Code has the highest share in every language except JavaScript (Cursor).
Outputs: paper/expected/{numbers_posthoc6.tex, posthoc6.json} (make_posthoc6.py on paper/posthoc/multilang/).
