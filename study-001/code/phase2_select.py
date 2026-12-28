"""Phase 2 sample selection (rule frozen in DESIGN.md §6). Create-only outputs in outputs/phase2/selection/.

Run: <venv>/bin/python -I code/phase2_select.py <study_dir>
"""
import csv, hashlib, json, os, re, sys
from collections import defaultdict

STUDY = os.path.abspath(sys.argv[1])
import duckdb  # noqa: E402

V5 = os.path.join(STUDY, "data/aidev/b37f9fd1613cfec55886105bb76721918d015dc7")
V3 = os.path.join(STUDY, "data/aidev/3ca0045773097b138b064550dfd6e72229f40bee")
OUT = os.path.join(STUDY, "outputs/phase2/selection")
os.makedirs(OUT, exist_ok=False)
AGENT_ORDER = ["Claude_Code", "OpenAI_Codex", "Copilot", "Cursor", "Devin", "Google_Jules"]
BOTS = {"dependabot", "renovate", "pre-commit-ci", "github-actions", "copilot", "devin-ai-integration", "google-labs-jules"}
RE_AGENT_SIG = re.compile(r"co-authored-by:\s*claude|generated with \[?claude code|codex|cursor", re.IGNORECASE)
hkey = lambda i: hashlib.sha256(str(i).encode()).hexdigest()

# phase-1 PR table
pr1 = {}
with open(os.path.join(STUDY, "outputs/phase1/pr_level.csv")) as f:
    for r in csv.DictReader(f):
        pr1[int(r["pr_id"])] = r
con = duckdb.connect(); con.execute("SET threads=4")
repos = {r[0]: r for r in con.execute(f"select url, full_name, stars, language from '{V5}/repository.parquet' where language='Python'").fetchall()}
name2url = {r[1]: u for u, r in repos.items()}
num = {r[0]: (r[1], r[2]) for r in con.execute(f"select id, number, repo_url from '{V5}/pull_request.parquet'").fetchall()}
agent_urls = set(r[0] for r in con.execute(f"select html_url from '{V5}/pull_request.parquet'").fetchall())
# commit lists (file order)
commits = defaultdict(list)
for pr_id, sha in con.execute(f"select pr_id, sha from '{V5}/pr_commits.parquet'").fetchall():
    if pr_id in pr1 and sha not in commits[pr_id]:
        commits[pr_id].append(sha)

# human PRs (v3)
humans = defaultdict(list)
for hid, number, user, body, repo_url, html_url, created, merged, state in con.execute(
        f"select id, number, user, coalesce(body,''), repo_url, html_url, created_at, merged_at, state from '{V3}/human_pull_request.parquet'").fetchall():
    if repo_url not in repos:
        continue
    u = (user or "").lower()
    if u.endswith("[bot]") or u in BOTS or RE_AGENT_SIG.search(body) or html_url in agent_urls:
        continue
    humans[repo_url].append(dict(pr_id=hid, number=number, created_at=created, merged=int(merged is not None), state=state))

by_repo_agent = defaultdict(lambda: defaultdict(int))
agent_prs_repo = defaultdict(list)
for pr_id, r in pr1.items():
    url = name2url.get(r["repo"])
    if url is None:
        continue
    agent_prs_repo[url].append(pr_id)
    if int(r["added_sa"]) > 0:
        by_repo_agent[r["agent"]][url] += 1

stratum_h = [u for u in humans if agent_prs_repo.get(u)]
stratum_h.sort(key=lambda u: (-len(agent_prs_repo[u]), repos[u][1]))
selected = set(stratum_h)
stratum_a = []
queues = {a: sorted(by_repo_agent[a].items(), key=lambda kv: (-kv[1], repos[kv[0]][1])) for a in AGENT_ORDER}
ptr = {a: 0 for a in AGENT_ORDER}
while len(selected) < 250 and any(ptr[a] < len(queues[a]) for a in AGENT_ORDER):
    for a in AGENT_ORDER:
        if len(selected) >= 250:
            break
        while ptr[a] < len(queues[a]) and queues[a][ptr[a]][0] in selected:
            ptr[a] += 1
        if ptr[a] < len(queues[a]):
            u = queues[a][ptr[a]][0]; selected.add(u); stratum_a.append((u, a)); ptr[a] += 1
# combined order: interleave H and A 1:1
combined = []
for i in range(max(len(stratum_h), len(stratum_a))):
    if i < len(stratum_h): combined.append((stratum_h[i], "H", ""))
    if i < len(stratum_a): combined.append((stratum_a[i][0], "A", stratum_a[i][1]))

with open(os.path.join(OUT, "sample_repos.csv"), "x", newline="") as f:
    w = csv.writer(f); w.writerow(["order", "repo_url", "full_name", "stars", "stratum", "picked_for_agent", "pilot"])
    for i, (u, s, a) in enumerate(combined):
        w.writerow([i, u, repos[u][1], repos[u][2], s, a, int(i < 20)])
with open(os.path.join(OUT, "sample_prs.csv"), "x", newline="") as f:
    w = csv.writer(f)
    w.writerow(["repo_url", "full_name", "group", "role", "pr_id", "number", "agent", "created_at", "merged", "n_commits",
                "first_sha", "last_sha"])
    for i, (u, s, a) in enumerate(combined):
        fn = repos[u][1]
        ids = agent_prs_repo[u]
        supp = sorted([p for p in ids if int(pr1[p]["added_sa"]) > 0], key=hkey)[:20]
        anyp = sorted(ids, key=hkey)[:30] if s == "H" else []
        rows = [(p, "agent_both" if p in anyp else "agent_supp") for p in supp]
        rows += [(p, "agent_any") for p in anyp if p not in supp]
        for p, role in rows:
            r = pr1[p]; cs = commits.get(p, [])
            w.writerow([u, fn, "agent", role, p, num[p][0], r["agent"], r["created_at"], r["merged"], len(cs),
                        cs[0] if cs else "", cs[-1] if cs else ""])
        if s == "H":
            for h in sorted(humans[u], key=lambda d: hkey(d["pr_id"]))[:30]:
                w.writerow([u, fn, "human", "human", h["pr_id"], h["number"], "Human", h["created_at"], h["merged"], "", "", ""])
json.dump(dict(stratum_h=len(stratum_h), stratum_a=len(stratum_a), total=len(combined),
               human_prs_eligible=sum(len(v) for v in humans.values()), human_repos=len(humans)),
          open(os.path.join(OUT, "selection_meta.json"), "x"), indent=1)
print(len(stratum_h), len(stratum_a), len(combined))
