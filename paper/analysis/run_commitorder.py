"""Post hoc round H (PREDICTIONS-H.md): when in the PR does the suppression arrive?
Step 1: python3 -I run_commitorder.py run <study_dir> <clones_dir> <work_dir>
        Partial, shallow git fetch (--filter=tree:0, --depth=300) of the recorded PR heads and bases from github.com;
        trees and blobs of the touched files are fetched lazily by git. No code is run. Resumable (rows.jsonl).
Step 2: python3 -I run_commitorder.py analyze <study_dir> <work_dir> <paper_dir>
"""
import json
import os
import random
import re
import subprocess
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common as C  # noqa: E402

MODE, STUDY = sys.argv[1], os.path.abspath(sys.argv[2])
sys.path.insert(0, os.path.join(STUDY, "code"))
LIMIT = int(os.environ.get("QL_LIMIT", "0"))
ENV = {"GIT_CONFIG_NOSYSTEM": "1", "HOME": "/nonexistent", "PATH": os.environ["PATH"], "GIT_TERMINAL_PROMPT": "0"}
QUIET_MSG = re.compile(r"\b(lint|linter|linting|lints|mypy|ruff|flake8|pylint|pyright|pyre|type[- ]?check\w*|type errors?|"
                       r"typing|ci|pre-commit|precommit|noqa|type: ?ignore|checks?)\b", re.I)


def git(d, *a, timeout=900, text=True):
    try:
        return subprocess.run(["git", "-C", d, *a], capture_output=True, text=text, timeout=timeout, env=ENV,
                              errors="replace" if text else None)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(a, 124, "", "timeout")


def code_part(line):
    i = line.find("#")
    return (line[:i] if i >= 0 else line).rstrip()


def sample():
    repos, prs, sups, stratum = C.load_phase2(STUDY)
    S = C.confirmatory_sets(prs, sups, stratum)
    byid = {p["pr_id"]: p for p in prs}
    out = {}
    for s in S["sa_a"] + S["sa_h"]:
        p = byid[s["pr_id"]]
        t = out.setdefault(s["pr_id"], dict(pr_id=s["pr_id"], repo=s["repo"], group=p["group"], agent=p.get("agent", ""),
                                            number=p["number"], base=p["base"], head=p["head"], targets=[]))
        if (s["path"], s["line"]) not in {(x["path"], x["line"]) for x in t["targets"]}:
            t["targets"].append(dict(path=s["path"], line=s["line"]))
    return sorted(out.values(), key=lambda t: (t["repo"], t["pr_id"]))


def ensure(d, h, number):
    if git(d, "cat-file", "-e", h + "^{commit}").returncode == 0:
        return True
    git(d, "fetch", "-q", "--filter=tree:0", "--depth=300", "origin", h)
    if git(d, "cat-file", "-e", h + "^{commit}").returncode != 0 and number:
        git(d, "fetch", "-q", "--filter=tree:0", "--depth=300", "origin", f"+refs/pull/{number}/head:refs/pr/{number}")
    return git(d, "cat-file", "-e", h + "^{commit}").returncode == 0


def only_suppressions(d, c):
    from supp_detect import detect
    r = git(d, "diff", "--no-color", "-U0", "--no-ext-diff", f"{c}^", c, "--", "*.py", "*.pyi")
    if r.returncode != 0:
        return None
    add = [l[1:] for l in r.stdout.split("\n") if l.startswith("+") and not l.startswith("+++")]
    rem = [l[1:] for l in r.stdout.split("\n") if l.startswith("-") and not l.startswith("---")]
    if not add:
        return False
    remc = Counter(code_part(x).strip() for x in rem)
    for a in add:
        if not detect(a):
            return False
        cp = code_part(a).strip()
        if cp and remc[cp] <= 0:
            return False
        if cp:
            remc[cp] -= 1
    return all(v == 0 or k == "" for k, v in remc.items())


def one_pr(d, t):
    r = dict(pr_id=t["pr_id"], repo=t["repo"], group=t["group"], agent=t["agent"])
    if not ensure(d, t["head"], t["number"]):
        r["status"] = "head_missing"; return r
    ensure(d, t["base"], None)
    has_base = git(d, "cat-file", "-e", t["base"] + "^{commit}").returncode == 0
    rng = ["--reverse", "--no-merges", "--topo-order", t["head"]] + (["^" + t["base"]] if has_base else [])
    cs = [x for x in git(d, "rev-list", *rng).stdout.split() if x]
    r["n_commits"] = len(cs); r["n_merges"] = len([x for x in git(d, "rev-list", "--merges", t["head"], *(["^" + t["base"]] if has_base else [])).stdout.split() if x])
    r["has_base"] = has_base; r["hit_depth"] = len(cs) >= 290
    if not has_base or not cs:
        r["status"] = "no_range"; return r
    res = []
    for tg in t["targets"]:
        blob = git(d, "show", f"{t['head']}:{tg['path']}")
        lines = blob.stdout.split("\n") if blob.returncode == 0 else []
        if not (0 < tg["line"] <= len(lines)):
            res.append(dict(tg, idx=None, why="line_missing")); continue
        want = lines[tg["line"] - 1].strip()
        idx = None
        for i, c in enumerate(cs):
            dd = git(d, "diff", "--no-color", "-U0", "--no-ext-diff", f"{c}^", c, "--", tg["path"])
            if dd.returncode != 0 and i == 0:
                dd = git(d, "show", "--no-color", "-U0", "--format=", c, "--", tg["path"])
            if any(l.startswith("+") and not l.startswith("+++") and l[1:].strip() == want for l in dd.stdout.split("\n")):
                idx = i; break
        res.append(dict(tg, idx=idx, why=None if idx is not None else "not_found"))
    r["targets"] = res
    intro = sorted({x["idx"] for x in res if x["idx"] is not None})
    r["intro"] = []
    for i in intro:
        c = cs[i]
        msg = git(d, "log", "-1", "--format=%B", c).stdout.strip()
        r["intro"].append(dict(idx=i, sha=c, subject=msg.split("\n")[0][:200], msg_quiet=bool(QUIET_MSG.search(msg)),
                               only_supp=only_suppressions(d, c)))
    r["status"] = "done" if intro else "unresolved"
    return r


def run_step(clones, work):
    os.makedirs(clones, exist_ok=True); os.makedirs(work, exist_ok=True)
    tg = sample()
    if LIMIT:
        tg = tg[:LIMIT]
    json.dump(tg, open(os.path.join(work, "sample.json"), "w"), indent=1)
    print("sample", len(tg), "PRs", len({t["repo"] for t in tg}), "repos", flush=True)
    import glob
    import zlib
    k, n = (int(x) for x in os.environ.get("QL_SHARD", "0/1").split("/"))
    rows_f = os.path.join(work, f"rows-{k}of{n}.jsonl" if n > 1 else "rows.jsonl")
    done = {json.loads(x)["pr_id"] for f in glob.glob(os.path.join(work, "rows*.jsonl")) for x in open(f)}
    for t in tg:
        if t["pr_id"] in done or zlib.crc32(t["repo"].encode()) % n != k:
            continue
        d = os.path.join(clones, t["repo"] + ".git")
        if not os.path.isdir(d):
            subprocess.run(["git", "init", "-q", "--bare", d], env=ENV, check=True)
            git(d, "remote", "add", "origin", f"https://github.com/{t['repo'].replace('__', '/', 1)}.git")
            git(d, "config", "remote.origin.promisor", "true")
            git(d, "config", "remote.origin.partialclonefilter", "tree:0")
        r = one_pr(d, t)
        with open(rows_f, "a") as f:
            f.write(json.dumps(r) + "\n")
        print(t["repo"], t["pr_id"], r["status"], r.get("n_commits"), flush=True)


def analyze(work, paper):
    import glob
    seen, rows = set(), []
    for f in sorted(glob.glob(os.path.join(work, "rows*.jsonl"))):
        for x in open(f):
            r = json.loads(x)
            if r["pr_id"] not in seen:
                seen.add(r["pr_id"]); rows.append(r)
    rows.sort(key=lambda r: (r["repo"], r["pr_id"]))
    for r in rows:
        r["FOLLOWUP"] = any(i["idx"] > 0 for i in r.get("intro", []))
        r["QUIET_MSG"] = any(i["msg_quiet"] for i in r.get("intro", []))
        r["QUIET_ONLY"] = any(i["only_supp"] for i in r.get("intro", []))
        r["QUIET"] = r["QUIET_MSG"] or r["QUIET_ONLY"]
        r["MULTI"] = r.get("n_commits", 0) > 1
    ok = [r for r in rows if r["status"] == "done"]
    R = dict(status={g: dict(Counter(r["status"] for r in rows if r["group"] == g)) for g in ("agent", "human")})
    one = lambda r: 1
    for k in ("FOLLOWUP", "QUIET", "QUIET_MSG", "QUIET_ONLY", "MULTI"):
        A = C.by_repo([r for r in ok if r["group"] == "agent"], lambda r: int(r[k]), one)
        H = C.by_repo([r for r in ok if r["group"] == "human"], lambda r: int(r[k]), one)
        b = C.bootstrap(A, H)
        R[k] = dict(agent=(sum(r[k] for r in ok if r["group"] == "agent"), sum(1 for r in ok if r["group"] == "agent")),
                    human=(sum(r[k] for r in ok if r["group"] == "human"), sum(1 for r in ok if r["group"] == "human")),
                    boot=b and {x: b[x] for x in ("est", "sd", "p", "repos")})
        if b:
            m = set(A) & set(H)
            R[k]["matched"] = dict(agent=(sum(A[r][0] for r in m), sum(A[r][1] for r in m)),
                                   human=(sum(H[r][0] for r in m), sum(H[r][1] for r in m)))
    # within multi-commit PRs
    mk = [r for r in ok if r["MULTI"]]
    for k in ("FOLLOWUP", "QUIET"):
        R["multi_" + k] = {g: (sum(r[k] for r in mk if r["group"] == g), sum(1 for r in mk if r["group"] == g)) for g in ("agent", "human")}
    R["by_agent"] = {}
    for a in sorted({r["agent"] for r in ok if r["group"] == "agent"}):
        s = [r for r in ok if r["group"] == "agent" and r["agent"] == a]
        R["by_agent"][a] = dict(n=len(s), FOLLOWUP=sum(r["FOLLOWUP"] for r in s), QUIET=sum(r["QUIET"] for r in s),
                                MULTI=sum(r["MULTI"] for r in s))
    # blind second coder (labels_codex.txt + label_key.json in work): S = message fixes or silences static-check findings
    key = json.load(open(os.path.join(work, "label_key.json")))
    lab = dict(l.split() for l in open(os.path.join(work, "labels_codex.txt")) if l.strip())
    bysha = {(v["pr_id"], v["sha"]): lab[k] for k, v in key.items()}
    cm = Counter()
    for r in ok:
        for i in r["intro"]:
            cm[(bool(i["msg_quiet"]), bysha[(r["pr_id"], i["sha"])] == "S")] += 1
        r["QUIET_V"] = any(bysha[(r["pr_id"], i["sha"])] == "S" or i["only_supp"] for i in r["intro"])
    R["regex_vs_coder"] = dict(tp=cm[(True, True)], fp=cm[(True, False)], fn=cm[(False, True)], tn=cm[(False, False)],
                               labels=dict(Counter(lab.values())))
    A = C.by_repo([r for r in ok if r["group"] == "agent"], lambda r: int(r["QUIET_V"]), one)
    H = C.by_repo([r for r in ok if r["group"] == "human"], lambda r: int(r["QUIET_V"]), one)
    b = C.bootstrap(A, H); m = set(A) & set(H)
    R["QUIET_V"] = dict(agent=(sum(r["QUIET_V"] for r in ok if r["group"] == "agent"), sum(1 for r in ok if r["group"] == "agent")),
                        human=(sum(r["QUIET_V"] for r in ok if r["group"] == "human"), sum(1 for r in ok if r["group"] == "human")),
                        boot={x: b[x] for x in ("est", "sd", "p", "repos")},
                        matched=dict(agent=(sum(A[x][0] for x in m), sum(A[x][1] for x in m)), human=(sum(H[x][0] for x in m), sum(H[x][1] for x in m))))
    for a_ in R["by_agent"]:
        R["by_agent"][a_]["QUIET_V"] = sum(r["QUIET_V"] for r in ok if r["group"] == "agent" and r["agent"] == a_)
    gen = os.path.join(paper, "generated"); os.makedirs(gen, exist_ok=True)
    json.dump(R, open(os.path.join(gen, "commitorder.json"), "w"), indent=1, sort_keys=True)
    pct = lambda t: f"{100 * t[0] / t[1]:.1f}"
    pp = lambda x: ("$+$" if x >= 0 else "$-$") + f"{abs(100 * x):.1f}"
    rc = R["regex_vs_coder"]
    M = dict(CoNA=R["QUIET"]["agent"][1], CoNH=R["QUIET"]["human"][1], CoRepos=R["QUIET"]["boot"]["repos"],
             CoIntro=sum(rc[k] for k in ("tp", "fp", "fn", "tn")),
             CoQuietA=pct(R["QUIET"]["agent"]), CoQuietH=pct(R["QUIET"]["human"]),
             CoQuietEst=pp(R["QUIET"]["boot"]["est"]), CoQuietSD=f"{100 * R['QUIET']['boot']['sd']:.1f}",
             CoRegexP=f"{rc['tp'] / (rc['tp'] + rc['fp']):.2f}", CoRegexR=f"{rc['tp'] / (rc['tp'] + rc['fn']):.2f}",
             CoVA=pct(R["QUIET_V"]["agent"]), CoVH=pct(R["QUIET_V"]["human"]), CoVnA=R["QUIET_V"]["agent"][0], CoVnH=R["QUIET_V"]["human"][0],
             CoVEst=pp(R["QUIET_V"]["boot"]["est"]), CoVSD=f"{100 * R['QUIET_V']['boot']['sd']:.1f}",
             CoOnlyA=R["QUIET_ONLY"]["agent"][0], CoOnlyH=R["QUIET_ONLY"]["human"][0], CoOnlyAp=pct(R["QUIET_ONLY"]["agent"]),
             CoOnlyEst=pp(R["QUIET_ONLY"]["boot"]["est"]), CoOnlySD=f"{100 * R['QUIET_ONLY']['boot']['sd']:.1f}",
             CoFollowA=pct(R["FOLLOWUP"]["agent"]), CoFollowH=pct(R["FOLLOWUP"]["human"]),
             CoMultiA=pct(R["MULTI"]["agent"]), CoMultiH=pct(R["MULTI"]["human"]))
    with open(os.path.join(gen, "numbers_commitorder.tex"), "w") as f:
        f.write("% generated by run_commitorder.py analyze (post hoc round H)\n")
        for k_ in sorted(M):
            f.write(f"\\newcommand{{\\{k_}}}{{{M[k_]}}}\n")
    slim = [dict(pr_id=r["pr_id"], repo=r["repo"], group=r["group"], agent=r["agent"], status=r["status"],
                 n_commits=r.get("n_commits"), FOLLOWUP=r["FOLLOWUP"], QUIET=r["QUIET"], QUIET_MSG=r["QUIET_MSG"],
                 QUIET_ONLY=r["QUIET_ONLY"], QUIET_V=r.get("QUIET_V")) for r in rows]
    json.dump(slim, open(os.path.join(gen, "commitorder_rows.json"), "w"), indent=1)
    print(json.dumps(R, indent=1, default=str))


if MODE == "run":
    run_step(os.path.abspath(sys.argv[3]), os.path.abspath(sys.argv[4]))
else:
    analyze(os.path.abspath(sys.argv[3]), os.path.abspath(sys.argv[4]))
