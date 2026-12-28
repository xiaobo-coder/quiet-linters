"""Draw a random sample of added suppression lines (agent PRs) for manual precision checking. Descriptive QA only."""
import csv, hashlib, os, random, sys, json
STUDY = os.path.abspath(sys.argv[1]); sys.path.insert(0, os.path.join(STUDY, "code"))
import duckdb
from supp_detect import detect, iter_patch_lines, is_python_path, SA_KINDS
V5 = os.path.join(STUDY, "data/aidev/b37f9fd1613cfec55886105bb76721918d015dc7")
prs = [r["pr_id"] for r in csv.DictReader(open(os.path.join(STUDY, "outputs/phase1/pr_level.csv"))) if int(r["added_sa"]) > 0]
rng = random.Random(20261118); pick = set(int(x) for x in rng.sample(prs, 150))
con = duckdb.connect(); con.execute("SET threads=3")
con.execute("create temp table pk(id bigint)"); con.executemany("insert into pk values (?)", [(i,) for i in pick])
lines = []
for pr_id, fn, patch in con.sql(f"select d.pr_id, d.filename, d.patch from '{V5}/pr_commit_details.parquet' d join pk on d.pr_id=pk.id where d.filename like '%.py' or d.filename like '%.pyi'").fetchall():
    for sign, text, _, _ in iter_patch_lines(patch or ""):
        if sign == "+" and any(s["kind"] in SA_KINDS for s in detect(text)):
            lines.append((pr_id, fn, text.strip()[:200]))
rng.shuffle(lines)
out = os.path.join(STUDY, "outputs/phase1_precision_sample.csv")
with open(out, "x", newline="") as f:
    w = csv.writer(f); w.writerow(["pr_id", "file", "line", "kinds"])
    seen = set()
    for pr_id, fn, t in lines:
        if pr_id in seen: continue
        seen.add(pr_id); w.writerow([pr_id, fn, t, ";".join(s["kind"] for s in detect(t))])
        if len(seen) >= 100: break
print(len(lines), len(seen))
