"""Post hoc round T (PREDICTIONS-T.md, hashed first): symmetric base handling for H1.

  run     <study> <clones> <work>     resolve a base for the Phase 2 PRs left base_unresolved, with the rebase-robust
                                      rule of round N, and measure their Python diff (stdlib + git; clones are a copy
                                      of the Phase 2 clones; missing objects are fetched lazily from the origin)
  analyze <study> <work> <paper>      -> <paper>/generated/{symbase.json, numbers_symbase.tex}
Head: refs/pr/N, or the AIDev last commit when reachable (as in Phase 2). Detector, net-key weights, size cap and
estimators are those of Phase 2 and Section 5.3.
"""
import csv, json, os, sys
from collections import Counter, defaultdict
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
MODE, STUDY = sys.argv[1], os.path.abspath(sys.argv[2])
src = open(os.path.join(HERE, "run_rebase.py")).read().split("\nif MODE == \"run\":")[0]
NS = {"__file__": os.path.join(HERE, "run_rebase.py"), "__name__": "run_rebase_lib"}
_argv = sys.argv; sys.argv = ["run_rebase.py", "lib", STUDY]; exec(compile(src, "run_rebase.py", "exec"), NS); sys.argv = _argv
from rebase_base import corrected_base  # noqa: E402


def unresolved():
    base = os.path.join(STUDY, "outputs/phase2/full1/repos")
    last = {}
    with open(os.path.join(STUDY, "outputs/phase2/selection/sample_prs.csv")) as f:
        for r in csv.DictReader(f):
            last[r["pr_id"]] = r.get("last_sha") or ""
    out = defaultdict(list)
    for repo in sorted(os.listdir(base)):
        p = os.path.join(base, repo, "prs.jsonl")
        if os.path.exists(p):
            for x in open(p):
                r = json.loads(x)
                if r["status"] == "base_unresolved":
                    r["repo"] = repo; r["last_sha"] = last.get(r["pr_id"], ""); out[repo].append(r)
    return out


def run(clones, work):
    home = os.path.join(work, "_home"); os.makedirs(home, exist_ok=True)
    NS["ENV"] = dict(PATH="/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin", HOME=home, GIT_CONFIG_NOSYSTEM="1",
                     GIT_CONFIG_GLOBAL="/dev/null", GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="/bin/false", LC_ALL="C")
    git = NS["git"]
    out = open(os.path.join(work, "rows.jsonl"), "w")
    for repo, prs in unresolved().items():
        d = os.path.join(clones, repo)
        meta = json.load(open(os.path.join(STUDY, "outputs/phase2/full1/repos", repo, "repo.json")))
        tip = f"refs/remotes/origin/{meta['default_branch']}"
        sh = os.path.join(d, ".git", "shallow")
        if os.path.exists(sh):
            os.replace(sh, sh + ".phase2")
        for p in prs:
            rec = dict(pr_id=p["pr_id"], repo=repo, group=p["group"], role=p["role"], agent=p["agent"], number=p["number"],
                       created_at=p["created_at"], merged=p["merged"])
            try:
                head = git(d, "rev-parse", "--verify", "-q", f"refs/pr/{p['number']}^{{commit}}", check=False).strip()
                if p["last_sha"] and git(d, "cat-file", "-t", p["last_sha"], check=False).strip() == "commit":
                    head = p["last_sha"]
                if not head:
                    rec.update(status="head_missing"); out.write(json.dumps(rec) + "\n"); continue
                b, how = corrected_base(git, d, head, tip, None)
                rec.update(head=head, base=b, method=how)
                if not b or b == head:
                    rec.update(status="base_unresolved"); out.write(json.dumps(rec) + "\n"); continue
                git(d, "fetch", "-q", "--refetch", "--depth=1", "--filter=blob:none", "origin", b, head, check=False)
                if os.path.exists(sh):
                    os.replace(sh, sh + ".t")
                m = NS["measure"](NS["parse_diff"](git(d, "diff", "-M", "--unified=0", "--no-color", "--no-ext-diff", b, head, "--", "*.py", "*.pyi")))
                rec.update(m)
                rec["status"] = "excluded_size" if (m["n_py_files"] > NS["CAP_FILES"] or m["py_added_lines"] > NS["CAP_ADDED"]) else "done"
            except Exception as e:  # noqa: BLE001
                rec.update(status="error", error=str(e)[:200])
            out.write(json.dumps(rec) + "\n"); out.flush()
        print(repo, Counter(json.loads(x)["status"] for x in open(os.path.join(work, "rows.jsonl")) if json.loads(x)["repo"] == repo), flush=True)


if MODE == "run":
    run(os.path.abspath(sys.argv[3]), os.path.abspath(sys.argv[4]))
