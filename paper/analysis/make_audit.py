"""Build the blind 100-item human audit sheet (for the author to label later).

Population: the added suppressions of the confirmatory H2a set (stratum H, agent suppression-adding PRs and human
PRs). Strata: {agent, human} x {broad, targeted}, 25 items each; order inside a stratum by sha256(seed|pr|path|line);
at most 2 items per PR. Source text comes from the local, already-fetched clones (git show <head>:<path>) with lazy
fetching disabled, so no network is used and nothing in the clone is modified or executed.

Outputs (paper/audit/):
  audit_sheet_blind.csv  - what the labeler sees (no group, agent, PR number or automatic label)
  audit_key_DO_NOT_OPEN.csv - group, agent, PR, head sha and the automatic labels, joined on item_id
Run: python3 -I paper/analysis/make_audit.py <study_dir> <paper_dir>
"""
import csv
import hashlib
import os
import subprocess
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common as C  # noqa: E402

STUDY = os.path.abspath(sys.argv[1]); PAPER = os.path.abspath(sys.argv[2])
OUT = os.path.join(PAPER, "audit"); os.makedirs(OUT, exist_ok=True)
CLONES = os.path.join(STUDY, "data/repos/full1")
SEED = "20261204-audit"
PER_STRATUM, PER_PR = 25, 2
CTX = 4
ENV = dict(PATH="/usr/bin:/bin", HOME="/tmp", GIT_NO_LAZY_FETCH="1", GIT_CONFIG_NOSYSTEM="1",
           GIT_CONFIG_GLOBAL="/dev/null", GIT_TERMINAL_PROMPT="0", LC_ALL="C")
GIT = ["git", "--no-optional-locks", "-c", "core.hooksPath=/dev/null", "-c", "gc.auto=0",
       "-c", "maintenance.auto=false", "-c", "protocol.allow=never"]

repos, prs, sups, stratum = C.load_phase2(STUDY)
S = C.confirmatory_sets(prs, sups, stratum)
head = {(p["group"], p["pr_id"]): p for p in prs if p.get("status") == "done"}
pool = defaultdict(list)
for s in S["sa_a"] + S["sa_h"]:
    pool[(s["group"], "broad" if s["broad"] else "targeted")].append(s)
key = lambda s: hashlib.sha256(f"{SEED}|{s['pr_id']}|{s['path']}|{s['line']}".encode()).hexdigest()
blob_cache = {}


def source(repo, sha, path):
    k = (repo, sha, path)
    if k not in blob_cache:
        r = subprocess.run(GIT + ["show", f"{sha}:{path}"], cwd=os.path.join(CLONES, repo), env=ENV,
                           capture_output=True, timeout=60)
        blob_cache[k] = r.stdout.decode("utf-8", "replace").split("\n") if r.returncode == 0 else None
    return blob_cache[k]


items = []
for st in (("agent", "broad"), ("agent", "targeted"), ("human", "broad"), ("human", "targeted")):
    per_pr = Counter(); seen = set(); got = 0
    for s in sorted(pool[st], key=key):
        if got >= PER_STRATUM:
            break
        if per_pr[s["pr_id"]] >= PER_PR or (s["pr_id"], s["path"], s["line"]) in seen:
            continue
        p = head[(s["group"], s["pr_id"])]
        src = source(s["repo"], p["head"], s["path"])
        if not src or s["line"] > len(src):
            continue
        lo, hi = max(1, s["line"] - CTX), min(len(src), s["line"] + CTX)
        ctx = "\n".join(f"{'>>' if i == s['line'] else '  '} {i:>5} | {src[i - 1][:160]}" for i in range(lo, hi + 1))
        per_pr[s["pr_id"]] += 1; seen.add((s["pr_id"], s["path"], s["line"])); got += 1
        items.append(dict(s=s, p=p, target=src[s["line"] - 1][:300], ctx=ctx, stratum=f"{st[0]}_{st[1]}"))
    assert got == PER_STRATUM, (st, got)

items.sort(key=lambda it: hashlib.sha256(f"{SEED}|order|{key(it['s'])}".encode()).hexdigest())
LABEL_COLS = ["Q1_genuine_suppression", "Q1b_generated_or_vendored", "Q2_tool", "Q3_rule_code_given", "Q4_scope", "Q5_reason", "notes"]
with open(os.path.join(OUT, "audit_sheet_blind.csv"), "w", newline="") as fb, \
        open(os.path.join(OUT, "audit_key_DO_NOT_OPEN.csv"), "w", newline="") as fk:
    wb = csv.writer(fb); wk = csv.writer(fk)
    wb.writerow(["item_id", "repository", "file", "line", "target_line", "context"] + LABEL_COLS)
    wk.writerow(["item_id", "stratum", "group", "agent", "pr_id", "pr_number", "head_sha", "auto_kind", "auto_codes",
                 "auto_coded", "auto_scope", "auto_broad", "auto_checker_label", "weight"])
    for i, it in enumerate(items, 1):
        s, p = it["s"], it["p"]
        iid = f"A{i:03d}"
        wb.writerow([iid, s["repo"].replace("__", "/", 1), s["path"], s["line"], it["target"], it["ctx"]] + [""] * len(LABEL_COLS))
        wk.writerow([iid, it["stratum"], s["group"], s["agent"], s["pr_id"], p["number"], p["head"], s["kind"], s["codes"],
                     int(s["coded"]), s["scope"], int(s["broad"]), s["label"], s["weight"]])
print("items", len(items), Counter(it["stratum"] for it in items), "repos", len({it["s"]["repo"] for it in items}))
