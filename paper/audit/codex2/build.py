"""Blind Codex second-coder prompts for the QUIETLINT 100-item audit (2026-12-07).
Input: paper/audit/audit_sheet_blind.csv (sheet only; the key is never read here) and the codebook section of
paper/audit/AUDIT-INSTRUCTIONS.md ("## Columns to fill", verbatim, incl. the "Broad" sentence).
python3 -I build.py <paper_dir>"""
import csv, json, os, sys
P = os.path.abspath(sys.argv[1]); OUT = os.path.join(P, "audit/codex2"); os.makedirs(OUT, exist_ok=True)
md = open(os.path.join(P, "audit/AUDIT-INSTRUCTIONS.md")).read()
code = md[md.index("## Columns to fill"):md.index("## Time")].rstrip() + "\n"
HEAD = """You are labeling static-analysis suppression comments in Python source for a research audit.
Each item shows one marked line (`>>`) with up to four lines of context before and after, taken from the file at the
pull request head. Please label from the sheet alone.

Codebook (verbatim):

""" + code + """
Output format for this run (replaces the CSV columns only): do not use any tools; everything you need is in this
prompt. Return a JSON object {"items": [...]} with one entry per item, in the order shown, with the fields item_id,
Q1_genuine_suppression, Q1b_generated_or_vendored, Q2_tool, Q3_rule_code_given, Q4_scope, Q5_reason, notes (same
meanings and allowed values as the columns above; for Q2_tool list several values separated by `;`; notes may be
empty). Answer every question for every item, also when Q1 is N or ?.
"""
FORBID = ["stratum", "agent", "human", "auto_", "pr_number", "head_sha", "DO_NOT_OPEN"]
rows = list(csv.DictReader(open(os.path.join(P, "audit/audit_sheet_blind.csv"), encoding="utf-8")))
assert len(rows) == 100 and all(not r["Q1_genuine_suppression"] for r in rows)
props = {"item_id": {"type": "string"},
         "Q1_genuine_suppression": {"type": "string", "enum": ["Y", "N", "?"]},
         "Q1b_generated_or_vendored": {"type": "string", "enum": ["Y", "N", "?"]},
         "Q2_tool": {"type": "string"},
         "Q3_rule_code_given": {"type": "string", "enum": ["Y", "N"]},
         "Q4_scope": {"type": "string", "enum": ["line", "block", "file"]},
         "Q5_reason": {"type": "string", "enum": ["A", "B", "C", "D"]},
         "notes": {"type": "string"}}
schema = {"type": "object", "additionalProperties": False, "required": ["items"], "properties": {"items": {"type": "array",
          "items": {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}}}}
json.dump(schema, open(os.path.join(OUT, "schema.json"), "w"), indent=1)
man = []
for b in range(4):
    chunk = rows[25 * b:25 * b + 25]
    body = "".join(f"### {r['item_id']}\nrepository: {r['repository']}\nfile: {r['file']}\nline: {r['line']}\n"
                   f"marked line:\n```\n{r['target_line']}\n```\ncontext:\n```\n{r['context']}\n```\n\n" for r in chunk)
    p = HEAD + f"\nItems in this call (ids, in order): {', '.join(r['item_id'] for r in chunk)}\n\n" + body
    low = HEAD.lower()
    for f in FORBID:
        assert f.lower() not in low, f
    pf = os.path.join(OUT, f"prompt_b{b + 1}.txt"); open(pf, "w").write(p)
    man.append(dict(prompt=pf, n=len(chunk), chars=len(p), ids=[r["item_id"] for r in chunk]))
json.dump(man, open(os.path.join(OUT, "manifest.json"), "w"), indent=1)
for m in man: print(m["prompt"], m["n"], m["chars"])
