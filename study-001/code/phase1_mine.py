"""Phase 1: regex mining of Python suppressions in AIDev v5 agent-PR patches (agent PRs only; descriptive).

Run: nice -n 10 <venv>/bin/python -I code/phase1_mine.py <study_dir>
Outputs (create-only) in <study_dir>/outputs/phase1/: pr_level.csv, supp_events.csv, review_level.csv, meta.json
"""
import csv, json, os, re, sys, time, hashlib
from collections import defaultdict

STUDY = os.path.abspath(sys.argv[1])
sys.path.insert(0, os.path.join(STUDY, "code"))
import duckdb  # noqa: E402
from supp_detect import detect, iter_patch_lines, is_python_path, key_of, SA_KINDS  # noqa: E402

V5 = os.path.join(STUDY, "data/aidev/b37f9fd1613cfec55886105bb76721918d015dc7")
OUT = os.path.join(STUDY, "outputs/phase1")
os.makedirs(OUT, exist_ok=False)  # create-only

CONFIG_FILES = {"pyproject.toml", "setup.cfg", "tox.ini", ".flake8", "ruff.toml", ".ruff.toml", ".pylintrc",
                "pylintrc", "mypy.ini", ".pre-commit-config.yaml"}
RE_CONFIG_WEAK = re.compile(r"ignore|extend-ignore|per-file-ignores|disable|ignore_errors|ignore_missing_imports|exclude")
RE_MERGE_COMMIT = re.compile(r"^(Merge (branch|remote-tracking branch|pull request)|Merge .+ into .+)")
RE_MENTION = re.compile(
    r"noqa|type:\s*ignore|type-ignore|pylint:\s*disable|pylint disable|nosec|pragma: no cover|"
    r"suppress(ed|ing|ion)?\b.*(warning|lint|error|type)|"
    r"(lint|type|mypy|ruff|flake8|pylint)\s+(warning|error)s?\s+(ignored|silenced)", re.IGNORECASE)
BOT_LOGINS = {"dependabot", "renovate", "pre-commit-ci", "github-actions", "copilot", "devin-ai-integration",
              "google-labs-jules", "codecov", "coderabbitai", "sonarcloud", "netlify", "vercel"}


def is_bot(login, utype):
    if utype == "Bot":
        return True
    if not login:
        return False
    l = login.lower()
    return l.endswith("[bot]") or l in BOT_LOGINS


t0 = time.time()
con = duckdb.connect()
con.execute("SET threads=4"); con.execute("SET memory_limit='8GB'")
P = lambda t: f"'{V5}/{t}.parquet'"

# 1. eligible PRs: Python-language repos
prs = con.execute(f"""
  select p.id, p.number, p.agent, p.state, p.created_at, p.merged_at, p.repo_url, r.full_name, r.stars
  from {P('pull_request')} p join {P('repository')} r on p.repo_url = r.url
  where r.language = 'Python'""").fetchall()
pr_info = {r[0]: r for r in prs}
con.execute("create temp table elig(id bigint)")
con.executemany("insert into elig values (?)", [(i,) for i in pr_info])
print(f"eligible-repo PRs: {len(pr_info)}", flush=True)

# 2. commit order per PR (order of appearance in pr_commits) and merge-commit flags
corder = {}
merge_shas = set()
for pr_id, sha, msg in con.execute(f"""
    select pr_id, sha, coalesce(message,'') from {P('pr_commits')}""").fetchall():  # file order (insertion order preserved)
    if pr_id not in pr_info:
        continue
    corder.setdefault(pr_id, {})
    if sha not in corder[pr_id]:
        corder[pr_id][sha] = len(corder[pr_id])
    if RE_MERGE_COMMIT.match(msg):
        merge_shas.add((pr_id, sha))
print(f"commit orders: {len(corder)} PRs; merge commits: {len(merge_shas)}", flush=True)

# 3. stream per-file patches
agg = {}  # pr_id -> state
def st(pr_id):
    s = agg.get(pr_id)
    if s is None:
        s = agg[pr_id] = dict(keys=defaultdict(lambda: [0, 0, [], []]), py_files=set(), py_added=0, py_deleted=0,
                              incomplete=False, commits=set(), merge_skipped=set(), cfg_weak=0, pragma_add=0,
                              pragma_rem=0, del_keys=set(), new_keys=set(), meta={})
    return s

rel = con.execute(f"""
  select d.pr_id, d.sha, d.filename, d.status, d.patch
  from {P('pr_commit_details')} d join elig e on d.pr_id = e.id
  where d.filename like '%.py' or d.filename like '%.pyi'
     or regexp_extract(d.filename, '[^/]+$') in ({','.join("'" + c + "'" for c in CONFIG_FILES)})""")
reader = rel.to_arrow_reader(50000)
nrows = 0
for batch in reader:
    cols = batch.to_pydict()
    for pr_id, sha, fn, status, patch in zip(cols["pr_id"], cols["sha"], cols["filename"], cols["status"], cols["patch"]):
        nrows += 1
        s = st(pr_id)
        if (pr_id, sha) in merge_shas:
            s["merge_skipped"].add(sha); continue
        s["commits"].add(sha)
        ci = corder.get(pr_id, {}).get(sha, 10 ** 6)
        if not is_python_path(fn):
            if patch:
                for sign, text, _, _ in iter_patch_lines(patch):
                    if sign == "+" and RE_CONFIG_WEAK.search(text):
                        s["cfg_weak"] += 1
            continue
        s["py_files"].add(fn)
        if patch is None:
            s["incomplete"] = True; continue
        for sign, text, _, _ in iter_patch_lines(patch):
            if sign == "+" and text.strip():
                s["py_added"] += 1
            elif sign == "-" and text.strip():
                s["py_deleted"] += 1
            for sp in detect(text):
                if sp["kind"] == "pragma_no_cover":
                    if sign == "+": s["pragma_add"] += 1
                    else: s["pragma_rem"] += 1
                    continue
                k = key_of(fn, sp)
                e = s["keys"][k]
                if sign == "+":
                    e[0] += 1; e[2].append(ci)
                    if status == "added": s["new_keys"].add(k)
                else:
                    e[1] += 1; e[3].append(ci)
                    if status == "removed": s["del_keys"].add(k)
                s["meta"][k] = sp
    if nrows % 500000 < 50000:
        print(f"  rows {nrows}  prs {len(agg)}  {time.time()-t0:.0f}s", flush=True)
print(f"patch rows read: {nrows}", flush=True)

# 4. reviews / comments
rev = defaultdict(lambda: dict(n_reviews=0, n_changes_requested=0, n_approved=0, n_human_review_bodies=0,
                               n_human_comments=0, n_human_inline=0, mention_review=0, mention_comment=0,
                               mention_inline=0, inline_on_supp_line=0))
for pr_id, user, utype, state, body in con.execute(f"""
    select r.pr_id, r.user, r.user_type, r.state, coalesce(r.body,'') from {P('pr_reviews')} r join elig e on r.pr_id=e.id""").fetchall():
    d = rev[pr_id]; d["n_reviews"] += 1
    d["n_changes_requested"] += state == "CHANGES_REQUESTED"; d["n_approved"] += state == "APPROVED"
    if not is_bot(user, utype) and body.strip():
        d["n_human_review_bodies"] += 1; d["mention_review"] += bool(RE_MENTION.search(body))
for pr_id, user, utype, body in con.execute(f"""
    select c.pr_id, c.user, c.user_type, coalesce(c.body,'') from {P('pr_comments')} c join elig e on c.pr_id=e.id""").fetchall():
    if not is_bot(user, utype):
        d = rev[pr_id]; d["n_human_comments"] += 1; d["mention_comment"] += bool(RE_MENTION.search(body))
# inline review comments: key pull_request_url = repo_url + '/pulls/' + number
url2pr = {f"{r[6]}/pulls/{r[1]}": r[0] for r in prs}
for url, user, utype, path, hunk, body in con.execute(f"""
    select pull_request_url, user, user_type, path, coalesce(diff_hunk,''), coalesce(body,'') from {P('pr_review_comments')}""").fetchall():
    pr_id = url2pr.get(url)
    if pr_id is None or is_bot(user, utype):
        continue
    d = rev[pr_id]; d["n_human_inline"] += 1; d["mention_inline"] += bool(RE_MENTION.search(body))
    last = hunk.rstrip("\n").split("\n")[-1] if hunk else ""
    if is_python_path(path) and last.startswith("+") and any(sp["kind"] in SA_KINDS for sp in detect(last[1:])):
        d["inline_on_supp_line"] += 1

# 5. write outputs
KCOLS = list(SA_KINDS)
pr_f = open(os.path.join(OUT, "pr_level.csv"), "x", newline="")
ev_f = open(os.path.join(OUT, "supp_events.csv"), "x", newline="")
pw = csv.writer(pr_f); ew = csv.writer(ev_f)
pw.writerow(["pr_id", "repo", "agent", "state", "merged", "created_at", "stars", "n_commits_used", "n_merge_commits_skipped",
             "n_py_files", "py_added_lines", "py_deleted_lines", "patch_incomplete",
             "added_sa", "removed_sa", "removed_by_file_deletion", "added_in_new_files", "added_broad", "added_coded",
             "added_blanket", "added_block_or_file_scope", "gross_added_sa", "gross_removed_sa", "removed_before_head",
             "pragma_added", "pragma_removed", "config_weakening_lines"] + [f"added_{k}" for k in KCOLS] + [f"removed_{k}" for k in KCOLS])
ew.writerow(["pr_id", "agent", "repo", "path", "kind", "tool", "scope", "codes", "coded", "broad", "direction", "count",
             "in_new_file", "in_deleted_file"])
n_pr_out = 0
for pr_id, s in agg.items():
    if not s["py_files"]:
        continue
    info = pr_info[pr_id]
    add = defaultdict(int); rem = defaultdict(int)
    added = removed = rdel = anew = broad = coded = blanket = wide = gadd = grem = rbh = 0
    for k, (a, r, acs, rcs) in s["keys"].items():
        sp = s["meta"][k]; net = a - r; gadd += a; grem += r
        if acs and rcs and min(acs) < max(rcs):
            rbh += max(0, a - max(net, 0))
        if net > 0:
            added += net; add[sp["kind"]] += net
            broad += net * sp["broad"]; coded += net * sp["coded"]; blanket += net * (not sp["coded"])
            wide += net * (sp["scope"] in ("block", "file")); anew += net * (k in s["new_keys"])
            ew.writerow([pr_id, info[2], info[7], k[0], sp["kind"], sp["tool"], sp["scope"], k[3], int(sp["coded"]),
                         int(sp["broad"]), "added", net, int(k in s["new_keys"]), int(k in s["del_keys"])])
        elif net < 0:
            removed += -net; rem[sp["kind"]] += -net; rdel += -net * (k in s["del_keys"])
            ew.writerow([pr_id, info[2], info[7], k[0], sp["kind"], sp["tool"], sp["scope"], k[3], int(sp["coded"]),
                         int(sp["broad"]), "removed", -net, int(k in s["new_keys"]), int(k in s["del_keys"])])
    pw.writerow([pr_id, info[7], info[2], info[3], int(info[5] is not None), info[4], info[8], len(s["commits"]),
                 len(s["merge_skipped"]), len(s["py_files"]), s["py_added"], s["py_deleted"], int(s["incomplete"]),
                 added, removed, rdel, anew, broad, coded, blanket, wide, gadd, grem, rbh, s["pragma_add"], s["pragma_rem"],
                 s["cfg_weak"]] + [add[k] for k in KCOLS] + [rem[k] for k in KCOLS])
    n_pr_out += 1
pr_f.close(); ev_f.close()
with open(os.path.join(OUT, "review_level.csv"), "x", newline="") as f:
    w = csv.writer(f); cols = list(next(iter(rev.values())).keys()) if rev else []
    w.writerow(["pr_id"] + cols)
    for pr_id, d in rev.items():
        if pr_id in agg and agg[pr_id]["py_files"]:
            w.writerow([pr_id] + [d[c] for c in cols])
script_sha = hashlib.sha256(open(os.path.abspath(__file__), "rb").read()).hexdigest()
with open(os.path.join(OUT, "meta.json"), "x") as f:
    json.dump(dict(script_sha256=script_sha, eligible_repo_prs=len(pr_info), prs_with_py_rows=n_pr_out,
                   patch_rows=nrows, merge_commits=len(merge_shas), seconds=round(time.time() - t0)), f, indent=1)
print(f"done: {n_pr_out} PRs with Python files, {time.time()-t0:.0f}s", flush=True)
