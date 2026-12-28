"""Post hoc detector check found by the label audit: the frozen regexes accept a code list only directly after
`ignore` (`# type: ignore[arg-type]`), so `# type: ignore [arg-type]` and `# pyright: ignore [rule]` are recorded as
blanket. This script re-reads the source line of every added uncoded type_ignore / pyright_ignore suppression in the
confirmatory H2a sets from the local clones (git show <head>:<path>, lazy fetching off, nothing executed) and writes
one flag per suppression: does a bracketed code list follow `ignore` after whitespace?

Output: paper/audit/space_bracket.csv (identifiers and a 0/1 flag only, no source text).
Run once where the clones exist: python3 -I paper/analysis/space_bracket.py <study_dir> <paper_dir>
"""
import csv
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common as C  # noqa: E402

STUDY = os.path.abspath(sys.argv[1]); PAPER = os.path.abspath(sys.argv[2])
CLONES = os.path.join(STUDY, "data/repos/full1")
ENV = dict(PATH="/usr/bin:/bin", HOME="/tmp", GIT_NO_LAZY_FETCH="1", GIT_CONFIG_NOSYSTEM="1",
           GIT_CONFIG_GLOBAL="/dev/null", GIT_TERMINAL_PROMPT="0", LC_ALL="C")
GIT = ["git", "--no-optional-locks", "-c", "core.hooksPath=/dev/null", "-c", "gc.auto=0",
       "-c", "maintenance.auto=false", "-c", "protocol.allow=never"]
RE = {"type_ignore": re.compile(r"#\s*type\s*:\s*ignore\s+\[(?P<codes>[^\]]*)\]"),
      "pyright_ignore": re.compile(r"#\s*pyright\s*:\s*ignore\s+\[(?P<codes>[^\]]*)\]")}

repos, prs, sups, stratum = C.load_phase2(STUDY)
S = C.confirmatory_sets(prs, sups, stratum)
head = {(p["group"], p["pr_id"]): p["head"] for p in prs if p.get("status") == "done"}
cache = {}


def source(repo, sha, path):
    k = (repo, sha, path)
    if k not in cache:
        r = subprocess.run(GIT + ["show", f"{sha}:{path}"], cwd=os.path.join(CLONES, repo), env=ENV,
                           capture_output=True, timeout=60)
        cache[k] = r.stdout.decode("utf-8", "replace").split("\n") if r.returncode == 0 else None
    return cache[k]


out, missing = [], 0
for s in S["sa_a"] + S["sa_h"]:
    if s["kind"] not in RE or s["coded"]:
        continue
    src = source(s["repo"], head[(s["group"], s["pr_id"])], s["path"])
    if not src or s["line"] > len(src):
        missing += 1; flag = ""
    else:
        m = RE[s["kind"]].search(src[s["line"] - 1])
        flag = int(bool(m and m.group("codes").strip() and m.group("codes").strip().lower() != "all"))
    out.append([s["repo"], s["group"], s["pr_id"], s["path"], s["line"], s["kind"], flag])
with open(os.path.join(PAPER, "audit/space_bracket.csv"), "w", newline="") as f:
    w = csv.writer(f); w.writerow(["repo", "group", "pr_id", "path", "line", "kind", "space_bracket_codes"]); w.writerows(out)
print("rows", len(out), "flagged", sum(1 for r in out if r[-1] == 1), "missing", missing)
