# Post hoc check F: results (run 2026-12-15, predictions in PREDICTIONS-F.md, SHA-256 in PREDICTIONS-F.sha256)

Sample: 182 added lines (noqa and type: ignore, H2a units), 66 repositories, 120 PR heads; all 182 fetched and queued.
Classes per line (counts in paper/expected/projcfg.json; per line in paper/expected/projcfg_rows.json):

| group | form | HIDES | HIDES_OTHER | NONE | ENV | FAIL |
|---|---|---|---|---|---|---|
| agent | type: ignore | 12 | 0 | 28 | 5 | 10 |
| human | type: ignore | 11 | 2 | 34 | 8 | 6 |
| agent | noqa | 15 | 3 | 18 | 0 | 0 |
| human | noqa | 15 | 0 | 15 | 0 | 0 |

Shares are HIDES among decidable lines (HIDES + HIDES_OTHER + NONE), as worded in the predictions; counting HIDES_OTHER as
hiding is reported as a sensitivity ("any_" keys).

- F1 (type: ignore HIDES share > 50% in both groups): FAILED. Agent 30.0% (12/40), human 23.4% (11/47). Without
  dependencies mypy reads unresolved imports as Any, so these are lower bounds (limit stated in advance).
- F2 (noqa share below type: ignore in both groups): FAILED. noqa agent 41.7% (15/36), human 50.0% (15/30).
- F3 (agent - human difference not clear): HELD. All forms -10.8 +- 12.5 pp (15 repositories); any diagnostic -15.1 +- 11.3 pp.
- Descriptive (not predicted): with project configuration ruff reports more added noqa comments unused (agent 47.2%,
  human 36.7%) than the isolated run; RUF100 counts codes of rules the project does not enable as unused ("non-enabled").
  The group difference (+41.8 +- 17.1 pp) rests on 5 repositories, below the 14-repository rule, and is not interpreted.

Implementation notes (no change to the predictions or classes):
- mypy 2.4.1 warns on project configs that set python_version 3.8 or 3.9 and then checks with its default; the warning is kept
  in kept_err and the line counts as decidable when mypy ran (exit 0 or 1).
- FAIL (16 lines): mypy exited 2, mostly because a configured plugin (pydantic.mypy) is not installed, once because the
  config sets install_types. These were not worked around.
- Snapshot writing was switched from one git show per file to one git cat-file --batch call (same bytes; checked on one
  snapshot) because the first version was too slow for large repositories.
- No repository code was executed: the configs that name local mypy plugins (pytorch, sentry, weave) either had only
  noqa targets (ruff), failed on an earlier missing plugin, or sit in a subfolder mypy does not read from the root.
