"""Shared loaders for the paper analyses. Read-only access to the frozen study outputs.

Nothing here writes into study-001/. All paths are passed explicitly; run every script with `python3 -I`.
"""
import csv
import glob
import json
import os
import random
from collections import defaultdict

AGENTS = ["Claude_Code", "OpenAI_Codex", "Copilot", "Cursor", "Devin", "Google_Jules"]
AGENT_LABEL = {"Claude_Code": "Claude Code", "OpenAI_Codex": "Codex", "Copilot": "Copilot", "Cursor": "Cursor",
               "Devin": "Devin", "Google_Jules": "Jules"}
SEED, B = 20261118, 10000  # frozen in DESIGN.md section 8


def load_phase2(study, run="full1"):
    """Mirror of the frozen loader in code/phase2_analyze.py (skip repos without repo.json)."""
    base = os.path.join(study, "outputs/phase2", run)
    repos, prs, sups = [], [], []
    for d in sorted(glob.glob(os.path.join(base, "repos/*"))):
        repo = os.path.basename(d)
        if not os.path.exists(os.path.join(d, "repo.json")):
            continue
        with open(os.path.join(d, "repo.json")) as f:
            repos.append(json.load(f))
        for fn, lst in (("prs.jsonl", prs), ("supps.jsonl", sups)):
            p = os.path.join(d, fn)
            if os.path.exists(p):
                with open(p) as f:
                    for line in f:
                        r = json.loads(line)
                        r["repo"] = repo
                        lst.append(r)
    stratum = {r["full_name"].replace("/", "__"): r["stratum"] for r in repos}
    return repos, prs, sups, stratum


def confirmatory_sets(prs, sups, stratum):
    """Exactly the unit sets of the frozen confirmatory analysis (phase2_analyze.py, mode confirmatory)."""
    H = {r for r, s in stratum.items() if s == "H"}
    done = [p for p in prs if p.get("status") == "done" and p["repo"] in H]
    a1 = [p for p in done if p["group"] == "agent" and p["role"] in ("agent_any", "agent_both")]
    h1 = [p for p in done if p["group"] == "human"]
    agent_supp_prs = {p["pr_id"] for p in done if p["group"] == "agent" and p["role"] in ("agent_supp", "agent_both")}
    human_prs = {p["pr_id"] for p in h1}
    sa = [s for s in sups if s["side"] == "head_added" and s["repo"] in H]
    sa_a = [s for s in sa if s["group"] == "agent" and s["pr_id"] in agent_supp_prs]
    sa_h = [s for s in sa if s["group"] == "human" and s["pr_id"] in human_prs]
    return dict(H=H, done=done, a1=a1, h1=h1, sa_a=sa_a, sa_h=sa_h, agent_supp_prs=agent_supp_prs)


def by_repo(rows, num, den):
    d = defaultdict(lambda: [0.0, 0.0])
    for r in rows:
        d[r["repo"]][0] += num(r)
        d[r["repo"]][1] += den(r)
    return {k: tuple(v) for k, v in d.items() if v[1] > 0}


def bootstrap(a_by_repo, h_by_repo, b=B, seed=SEED):
    """Same procedure, seed and draw order as the frozen stats.cluster_bootstrap_diff, but also returns the
    bootstrap SD. Returns dict(est, lo, hi, p, sd, repos)."""
    repos = sorted(set(a_by_repo) & set(h_by_repo))
    if not repos:
        return None

    def est(rs):
        an = sum(a_by_repo[r][0] for r in rs); ad = sum(a_by_repo[r][1] for r in rs)
        hn = sum(h_by_repo[r][0] for r in rs); hd = sum(h_by_repo[r][1] for r in rs)
        if ad == 0 or hd == 0:
            return None
        return an / ad - hn / hd

    point = est(repos)
    rng = random.Random(seed)
    bs = []
    for _ in range(b):
        rs = [repos[rng.randrange(len(repos))] for _ in repos]
        v = est(rs)
        if v is not None:
            bs.append(v)
    bs.sort()
    lo = bs[int(0.025 * len(bs))]; hi = bs[int(0.975 * len(bs)) - 1]
    centred = [v - point for v in bs]
    p = 2 * min(sum(1 for c in centred if c >= abs(point)) / len(bs), sum(1 for c in centred if c <= -abs(point)) / len(bs))
    m = sum(bs) / len(bs)
    sd = (sum((v - m) ** 2 for v in bs) / (len(bs) - 1)) ** 0.5
    return dict(est=point, lo=lo, hi=hi, p=min(1.0, p), sd=sd, repos=len(repos), nboot=len(bs))


def within_repo(a_by_repo, h_by_repo):
    """Preregistered secondary estimator (DESIGN section 8): mean over repos of within-repo differences,
    repos with >= 1 unit in both groups. Returns dict(mean, sd, repos, diffs)."""
    repos = sorted(set(a_by_repo) & set(h_by_repo))
    diffs = [a_by_repo[r][0] / a_by_repo[r][1] - h_by_repo[r][0] / h_by_repo[r][1] for r in repos]
    if not diffs:
        return None
    m = sum(diffs) / len(diffs)
    sd = (sum((d - m) ** 2 for d in diffs) / (len(diffs) - 1)) ** 0.5 if len(diffs) > 1 else float("nan")
    return dict(mean=m, sd=sd, repos=len(diffs), diffs=dict(zip(repos, diffs)))


def is_test_path(path):
    """DESIGN section 8 sensitivity: test_*.py, *_test.py, tests/."""
    b = os.path.basename(path)
    return (b.startswith("test_") and (b.endswith(".py") or b.endswith(".pyi"))) or b.endswith("_test.py") \
        or "/tests/" in "/" + path


def load_phase1_flags(study):
    out = {}
    with open(os.path.join(study, "outputs/phase1/pr_level.csv")) as f:
        for r in csv.DictReader(f):
            out[r["pr_id"]] = r
    return out
