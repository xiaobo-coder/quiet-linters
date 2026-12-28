# Human audit of 100 added suppressions (blind)

Purpose: check the automatic labels used in the paper. The detector, the breadth labels and the checker labels were
produced by scripts that an LLM coding assistant wrote and spot-checked. No human has checked them yet. The paper
says so until this audit is done.

## Files
- `audit_sheet_blind.csv`: the 100 items. Label this file only.
- `audit_key_DO_NOT_OPEN.csv`: who wrote each item (agent or human), the PR and the automatic labels.
  Do not open it until every row of the sheet is labeled.
- `../analysis/score_audit.py`: scores your labels against the key (run after labeling).

## Sample
25 items in each of four strata: {agent PR, human PR} x {broad, targeted} added suppressions from the confirmatory
H2a set (stratum H). At most 2 items per PR. Rows are shuffled. The sheet has no PR number, author or agent name.
Please label from the sheet alone. Do not open the PR on GitHub while labeling; that would reveal the author.

## Columns to fill
| column | values | question |
|---|---|---|
| `Q1_genuine_suppression` | Y / N / ? | Is the marked line (`>>`) a real static-analysis suppression comment in source code? N if the marker is inside a string, docstring, test fixture text or example output. |
| `Q1b_generated_or_vendored` | Y / N / ? | Does the file look generated (e.g. an SDK client from a generator, protobuf stubs) or vendored third-party code? |
| `Q2_tool` | noqa / type_ignore / pyright / pylint / nosec / file_level / other | Which suppression is on the line? If several, list them with `;`. |
| `Q3_rule_code_given` | Y / N | Does the suppression name at least one specific rule code (e.g. `# noqa: F401`, `# type: ignore[attr-defined]`)? `all` counts as N. |
| `Q4_scope` | line / block / file | What does it cover? Own-line `# pylint: disable=...` covers the rest of the block; `# ruff: noqa`, `# mypy: ignore-errors`, `# pylint: skip-file` cover the file. |
| `Q5_reason` | A / B / C / D | Best guess of why it is there. A = the checker cannot see something (false positive, missing stubs, dynamic code). B = convenience or style (long line, unused argument kept for an interface, import order). C = it may hide a real defect (e.g. a type error that looks real, a broad `except` that swallows errors). D = cannot tell from the context. |
| `notes` | free text | Anything odd. |

"Broad" in the paper = no rule code (Q3 = N) or block/file scope (Q4 = block or file).

## Time
About 1 to 2 minutes per item; 2 to 3 hours in total. Q1 to Q4 are the validation questions. Q5 is exploratory and
will be reported as such.

## After labeling
```
python3 -I paper/analysis/score_audit.py paper/audit/audit_sheet_blind.csv paper/audit/audit_key_DO_NOT_OPEN.csv
```
It prints detector precision (Q1), agreement for tool, code and scope, and the breadth label agreement, overall and
per stratum, plus the Q5 distribution by group. Then replace the "LLM-made, pending audit" sentences in the paper
(Section "Validity of the automatic labels" and the Threats section) with these numbers.
