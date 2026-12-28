"""Post hoc held-out replication E (2026-12-14): derive per-commit suppression counts from shallow bare clones.

POST HOC; predictions and rules in paper/posthoc/PREDICTIONS-E.md (written before cloning). Reads the clones with git
plumbing only (log, diff); no checkout, no repository code is run. Writes derived records only (commit hash, group,
agent label, counts, suppression form/codes/scope); no source lines, no author names or e-mail addresses.

Run: python3 -I paper/analysis/extract_heldout.py <clones_dir> <repo_list_csv> <detector_dir> <out_dir>
"""
import csv
import json
import os
import sys
from collections import defaultdict

CLONES, LIST, DET, OUT = (os.path.abspath(a) for a in sys.argv[1:5])
sys.path.insert(0, DET)
from supp_detect import detect, iter_patch_lines, is_python_path, key_of, SA_KINDS  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from heldout_git import classify, git, parse_diff

D0, D1 = "2026-04-01", "2026-11-30T23:59:59"
SIZE_CAP_FILES, SIZE_CAP_ADDED = 50, 5000
os.makedirs(OUT, exist_ok=True)
fc = open(os.path.join(OUT, "commits.jsonl"), "w")
fs = open(os.path.join(OUT, "supps.jsonl"), "w")
meta = []
for row in csv.DictReader(open(LIST)):
    name = row["full_name"]; d = os.path.join(CLONES, name.replace("/", "_") + ".git")
    if not os.path.isdir(d):
        meta.append(dict(repo=name, status="no_clone")); continue
    shallow = set()
    if os.path.exists(os.path.join(d, "shallow")):
        shallow = set(open(os.path.join(d, "shallow")).read().split())
    SEP = "\x1e"
    log = git(d, "log", "HEAD", "--no-merges", "--format=" + SEP + "%H%x00%P%x00%aI%x00%an%x00%ae%x00%cn%x00%ce%x00%B")
    counts = defaultdict(int)
    for rec in log.split(SEP)[1:]:
        parts = rec.split("\x00", 7)
        if len(parts) < 8:
            continue
        sha, parents, adate, an, ae, cn, ce, msg = parts
        if not (D0 <= adate[:19] <= D1):
            continue
        counts["in_window"] += 1
        if sha in shallow or not parents.strip():
            counts["boundary"] += 1; continue
        group, agent = classify(an, ae, cn, ce, msg)
        counts[group] += 1
        if group not in ("agent", "human"):
            continue
        diff = git(d, "diff", "-M", "--unified=0", "--no-color", "--no-ext-diff", "--no-textconv",
                   parents.split()[0], sha, "--", "*.py", "*.pyi")
        files = parse_diff(diff)
        py_added = sum(1 for f in files.values() for _, t in f["added"] if t.strip())
        if py_added == 0:
            counts["no_py_line_" + group] += 1; continue
        keys = defaultdict(lambda: [[], []]); km = {}
        for path, f in files.items():
            for ln, t in f["added"]:
                for sp in detect(t):
                    k = key_of(path, sp); keys[k][0].append(ln); km[k] = sp
            for ln, t in f["removed"]:
                for sp in detect(t):
                    k = key_of(f["old"] or path, sp); keys[k][1].append(ln); km[k] = sp
        sa = []
        for k, (al, rl) in keys.items():
            net = len(al) - len(rl)
            if net > 0 and km[k]["kind"] in SA_KINDS:
                sa += [(k, net / len(al)) for _ in al]
        capped = len(files) > SIZE_CAP_FILES or py_added > SIZE_CAP_ADDED
        c = dict(repo=name, sha=sha, date=adate[:10], group=group, agent=agent, n_py_files=len(files),
                 py_added_lines=py_added, added_sa=round(sum(w for _, w in sa), 4),
                 added_broad=round(sum(w for k, w in sa if km[k]["broad"]), 4),
                 status="excluded_size" if capped else "done")
        fc.write(json.dumps(c, sort_keys=True) + "\n")
        if not capped:
            for k, w in sa:
                sp = km[k]
                fs.write(json.dumps(dict(repo=name, sha=sha, group=group, agent=agent, kind=sp["kind"],
                                         scope=sp["scope"], codes=k[3], coded=sp["coded"], broad=sp["broad"],
                                         weight=round(w, 4)), sort_keys=True) + "\n")
    meta.append(dict(repo=name, status="done", head=git(d, "rev-parse", "HEAD").strip(), **counts))
    print(name, dict(counts), flush=True)
json.dump(dict(window=[D0, D1[:10]], repos=meta), open(os.path.join(OUT, "meta.json"), "w"), indent=1, sort_keys=True)
