"""Post hoc round K miner (PREDICTIONS-K.md): suppressions in agent-PR patches of TypeScript, JavaScript, Go, Java
and Rust repositories. Mirrors study-001/code/phase1_mine.py (merge commits skipped; per-key net counting).
Needs the mining venv (duckdb, pyarrow) and the AIDev v5 snapshot.
Run: <venv>/bin/python -I paper/analysis/mine_ml.py <aidev_v5_dir> <out_dir>
Outputs: <out_dir>/pr_level_ml.csv, <out_dir>/supp_events_ml.csv, <out_dir>/meta_ml.json
"""
import csv
import json
import os
import re
import sys
import time
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import duckdb  # noqa: E402
from supp_detect_ml import detect_ml, key_of, lang_of  # noqa: E402

V5, OUT = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
os.makedirs(OUT, exist_ok=True)
REPO_LANG = {"TypeScript": "ts", "JavaScript": "js", "Go": "go", "Java": "java", "Rust": "rust"}
RE_MERGE_COMMIT = re.compile(r"^(Merge (branch|remote-tracking branch|pull request)|Merge .+ into .+)")
P = lambda t: f"'{V5}/{t}.parquet'"
t0 = time.time()
con = duckdb.connect()
con.execute("SET threads=4"); con.execute("SET memory_limit='8GB'")
prs = con.execute(f"""
  select p.id, p.agent, p.state, p.created_at, p.merged_at, r.full_name, r.language
  from {P('pull_request')} p join {P('repository')} r on p.repo_url = r.url
  where r.language in ({','.join("'" + k + "'" for k in REPO_LANG)})""").fetchall()
info = {r[0]: r for r in prs}
con.execute("create temp table elig(id bigint, lang varchar)")
con.executemany("insert into elig values (?, ?)", [(r[0], REPO_LANG[r[6]]) for r in prs])
print("eligible PRs", len(info), flush=True)
merge = set()
for pr_id, sha, msg in con.execute(f"select c.pr_id, c.sha, coalesce(c.message,'') from {P('pr_commits')} c join elig e on c.pr_id = e.id").fetchall():
    if RE_MERGE_COMMIT.match(msg):
        merge.add((pr_id, sha))
ext = [x for exts in (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs", ".go", ".java", ".rs") for x in [exts]]
cond = " or ".join(f"d.filename like '%{x}'" for x in ext)
agg = {}
rel = con.execute(f"select d.pr_id, d.sha, d.filename, d.patch, e.lang from {P('pr_commit_details')} d join elig e on d.pr_id = e.id where {cond}")
nrows = 0
for batch in rel.to_arrow_reader(50000):
    c = batch.to_pydict()
    for pr_id, sha, fn, patch, lang in zip(c["pr_id"], c["sha"], c["filename"], c["patch"], c["lang"]):
        nrows += 1
        if lang_of(fn) != lang or (pr_id, sha) in merge:
            continue
        s = agg.setdefault(pr_id, dict(keys=defaultdict(lambda: [0, 0]), meta={}, files=set(), added=0, incomplete=False))
        s["files"].add(fn)
        if patch is None:
            s["incomplete"] = True; continue
        for raw in patch.split("\n"):
            if raw.startswith("@@") or not raw[:1] in "+-":
                continue
            sign, text = raw[0], raw[1:]
            if sign == "+" and text.strip():
                s["added"] += 1
            for sp in detect_ml(text, lang):
                k = key_of(fn, sp)
                s["keys"][k][0 if sign == "+" else 1] += 1
                s["meta"][k] = sp
    if nrows % 1000000 < 50000:
        print(f"  rows {nrows} prs {len(agg)} {time.time() - t0:.0f}s", flush=True)
pw = csv.writer(open(os.path.join(OUT, "pr_level_ml.csv"), "w", newline=""))
ew = csv.writer(open(os.path.join(OUT, "supp_events_ml.csv"), "w", newline=""))
pw.writerow(["pr_id", "repo", "lang", "agent", "merged", "created_at", "n_files", "added_lines", "patch_incomplete",
             "added_sa", "removed_sa", "added_blanket", "added_wide", "added_strict"])
ew.writerow(["pr_id", "repo", "lang", "agent", "path", "kind", "tool", "scope", "codes", "coded", "broad", "strict", "direction", "count"])
for pr_id, s in sorted(agg.items()):
    r = info[pr_id]; lang = REPO_LANG[r[6]]
    add = rem = bl = wide = strict = 0
    for k, (a, d) in sorted(s["keys"].items()):
        sp = s["meta"][k]; net = a - d
        if net > 0:
            add += net; bl += net * (not sp["coded"]); wide += net * (sp["scope"] != "line"); strict += net * sp["strict"]
        elif net < 0:
            rem += -net
        if net:
            ew.writerow([pr_id, r[5], lang, r[1], k[0], sp["kind"], sp["tool"], sp["scope"], k[3], int(sp["coded"]),
                         int(sp["broad"]), int(sp["strict"]), "added" if net > 0 else "removed", abs(net)])
    pw.writerow([pr_id, r[5], lang, r[1], int(r[4] is not None), r[3], len(s["files"]), s["added"], int(s["incomplete"]),
                 add, rem, bl, wide, strict])
json.dump(dict(eligible=len(info), prs_with_rows=len(agg), patch_rows=nrows, merge_commits=len(merge),
               seconds=round(time.time() - t0)), open(os.path.join(OUT, "meta_ml.json"), "w"), indent=1)
print("done", len(agg), round(time.time() - t0), flush=True)
