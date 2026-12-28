"""Collect Codex outputs into labels-codex-100.csv (item order = sheet order). python3 -I collect.py <paper_dir>"""
import csv, json, os, sys
P = os.path.abspath(sys.argv[1]); O = os.path.join(P, "audit/codex2")
man = json.load(open(os.path.join(O, "manifest.json")))
F = ["item_id", "Q1_genuine_suppression", "Q1b_generated_or_vendored", "Q2_tool", "Q3_rule_code_given", "Q4_scope", "Q5_reason", "notes"]
out = []
for b, m in enumerate(man, 1):
    its = json.load(open(os.path.join(O, f"out_b{b}.json")))["items"]
    assert [x["item_id"] for x in its] == m["ids"], b
    out += its
with open(os.path.join(O, "labels-codex-100.csv"), "w", newline="") as f:
    w = csv.writer(f); w.writerow(F + ["labeler"])
    for x in out: w.writerow([x[k] for k in F] + ["GPT-6.1-sol (Codex CLI 0.174, effort high), blind AI coder"])
print(len(out))
