"""Score the human audit against the automatic labels (run only after the blind sheet is fully labeled).

Run: python3 -I paper/analysis/score_audit.py <audit_sheet_blind.csv> <audit_key_DO_NOT_OPEN.csv>
"""
import csv
import sys
from collections import Counter, defaultdict

sheet = {r["item_id"]: r for r in csv.DictReader(open(sys.argv[1], encoding="utf-8"))}
key = {r["item_id"]: r for r in csv.DictReader(open(sys.argv[2], encoding="utf-8"))}
assert set(sheet) == set(key), "item ids differ"
missing = [i for i, r in sheet.items() if not r["Q1_genuine_suppression"].strip()]
if missing:
    sys.exit(f"{len(missing)} items have no Q1 label yet, e.g. {missing[:5]}")
KIND = {"noqa": "noqa", "type_ignore": "type_ignore", "pyright_ignore": "pyright", "pylint": "pylint", "nosec": "nosec",
        "ruff_file_noqa": "file_level", "mypy_file_ignore": "file_level"}
stats = defaultdict(Counter)
q5 = defaultdict(Counter)
for i, r in sheet.items():
    k = key[i]
    for grp in ("all", k["stratum"], k["group"]):
        st = stats[grp]
        q1 = r["Q1_genuine_suppression"].strip().upper()
        st["n"] += 1; st["q1_yes"] += q1 == "Y"; st["q1_unsure"] += q1 == "?"
        st["generated"] += r["Q1b_generated_or_vendored"].strip().upper() == "Y"
        if q1 != "Y":
            continue
        st["genuine"] += 1
        tools = {t.strip().lower() for t in r["Q2_tool"].split(";") if t.strip()}
        st["tool_ok"] += KIND[k["auto_kind"]] in tools
        code = r["Q3_rule_code_given"].strip().upper() == "Y"
        st["code_ok"] += code == (k["auto_coded"] == "1")
        scope = r["Q4_scope"].strip().lower()
        st["scope_ok"] += scope == k["auto_scope"]
        human_broad = (not code) or scope in ("block", "file")
        st["broad_ok"] += human_broad == (k["auto_broad"] == "1")
    q5[k["group"]][r["Q5_reason"].strip().upper() or "blank"] += 1
for grp in ["all", "agent", "human", "agent_broad", "agent_targeted", "human_broad", "human_targeted"]:
    st = stats[grp]
    g = max(1, st["genuine"])
    print(f"{grp:15s} n={st['n']:3d} precision(Q1=Y)={st['q1_yes'] / st['n']:.3f} unsure={st['q1_unsure']} "
          f"generated/vendored={st['generated']} | among genuine: tool={st['tool_ok'] / g:.3f} code={st['code_ok'] / g:.3f} "
          f"scope={st['scope_ok'] / g:.3f} broad={st['broad_ok'] / g:.3f}")
print("Q5 (exploratory):", {g: dict(c) for g, c in q5.items()})
