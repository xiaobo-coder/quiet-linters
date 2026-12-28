"""Post hoc round J (PREDICTIONS-J.md): do added suppressions survive at the default-branch tip?
Step 1: python3 -I run_survival.py run <study_dir> <clones_dir> <work_dir>
        Uses the partial clones of round H; fetches each repository's current default-branch tip (shallow, partial).
Step 2: python3 -I run_survival.py analyze <study_dir> <work_dir> <paper_dir>
"""
import json
import os
import random
import subprocess
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common as C  # noqa: E402

MODE, STUDY = sys.argv[1], os.path.abspath(sys.argv[2])
sys.path.insert(0, os.path.join(STUDY, "code"))
ENV = {"GIT_CONFIG_NOSYSTEM": "1", "HOME": "/nonexistent", "PATH": os.environ["PATH"], "GIT_TERMINAL_PROMPT": "0"}


def git(d, *a, timeout=900):
    try:
        return subprocess.run(["git", "-C", d, *a], capture_output=True, text=True, timeout=timeout, env=ENV, errors="replace")
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(a, 124, "", "timeout")


def units():
    repos, prs, sups, stratum = C.load_phase2(STUDY)
    S = C.confirmatory_sets(prs, sups, stratum)
    byid = {p["pr_id"]: p for p in prs}
    out = {}
    for s in S["sa_a"] + S["sa_h"]:
        p = byid[s["pr_id"]]
        if p.get("merged") != "1":
            continue
        t = out.setdefault(s["pr_id"], dict(pr_id=s["pr_id"], repo=s["repo"], group=p["group"], agent=p.get("agent", ""),
                                            base=p["base"], head=p["head"], created_at=p["created_at"], targets=[]))
        if (s["path"], s["line"]) not in {(x["path"], x["line"]) for x in t["targets"]}:
            t["targets"].append(dict(path=s["path"], line=s["line"]))
    return sorted(out.values(), key=lambda t: (t["repo"], t["pr_id"]))


def run_step(clones, work):
    from supp_detect import detect
    os.makedirs(work, exist_ok=True)
    us = units()
    json.dump(us, open(os.path.join(work, "units.json"), "w"), indent=1)
    print("units", len(us), "repos", len({u["repo"] for u in us}), flush=True)
    rows_f = os.path.join(work, "rows.jsonl")
    done = {json.loads(x)["pr_id"] for x in open(rows_f)} if os.path.exists(rows_f) else set()
    tips = {}
    tf = os.path.join(work, "tips.json")
    if os.path.exists(tf):
        tips = json.load(open(tf))
    for u in us:
        if u["pr_id"] in done:
            continue
        d = os.path.join(clones, u["repo"] + ".git")
        r = dict(pr_id=u["pr_id"], repo=u["repo"], group=u["group"], agent=u["agent"], created_at=u["created_at"])
        if not os.path.isdir(d):
            r["status"] = "no_clone"
        else:
            if u["repo"] not in tips:
                ls = git(d, "ls-remote", "origin", "HEAD").stdout.split()
                tip = ls[0] if ls else None
                if tip and git(d, "cat-file", "-e", tip + "^{commit}").returncode != 0:
                    git(d, "fetch", "-q", "--filter=tree:0", "--depth=1", "origin", tip)
                date = git(d, "log", "-1", "--format=%cI", tip).stdout.strip() if tip else ""
                tips[u["repo"]] = dict(tip=tip, date=date)
                json.dump(tips, open(tf, "w"), indent=1)
            tip = tips[u["repo"]]["tip"]
            if not tip or git(d, "cat-file", "-e", tip + "^{commit}").returncode != 0:
                r["status"] = "no_tip"
            else:
                tipfiles = {}

                def at_tip(path):
                    if path not in tipfiles:
                        b = git(d, "show", f"{tip}:{path}")
                        tipfiles[path] = None if b.returncode != 0 else {x.strip() for x in b.stdout.split("\n")}
                    return tipfiles[path]

                sup, base = [], []
                paths = sorted({t["path"] for t in u["targets"]})
                for t in u["targets"]:
                    b = git(d, "show", f"{u['head']}:{t['path']}")
                    L = b.stdout.split("\n") if b.returncode == 0 else []
                    if not (0 < t["line"] <= len(L)):
                        continue
                    txt = L[t["line"] - 1].strip()
                    f = at_tip(t["path"])
                    sup.append("FILE_GONE" if f is None else ("SURVIVES" if txt in f else "REMOVED"))
                dd = git(d, "diff", "--no-color", "-U0", u["base"], u["head"], "--", *paths)
                cand = []
                cur = None
                for l in dd.stdout.split("\n"):
                    if l.startswith("+++ b/"):
                        cur = l[6:]
                    elif l.startswith("+") and not l.startswith("+++") and cur:
                        s = l[1:].strip()
                        if len(s) >= 20 and not detect(s):
                            cand.append((cur, s))
                random.Random(f"20261215-{u['pr_id']}").shuffle(cand)
                for path, s in cand[:5]:
                    f = at_tip(path)
                    base.append("FILE_GONE" if f is None else ("SURVIVES" if s in f else "REMOVED"))
                r.update(status="done" if sup else "no_lines", sup=sup, base=base, tip_date=tips[u["repo"]]["date"])
        with open(rows_f, "a") as f:
            f.write(json.dumps(r) + "\n")
        print(u["repo"], u["pr_id"], r["status"], dict(Counter(r.get("sup", []))), flush=True)


def analyze(work, paper):
    rows = [json.loads(x) for x in open(os.path.join(work, "rows.jsonl"))]
    ok = [r for r in rows if r["status"] == "done"]
    R = dict(status={g: dict(Counter(r["status"] for r in rows if r["group"] == g)) for g in ("agent", "human")})
    surv = lambda xs: (sum(x == "SURVIVES" for x in xs), sum(x != "FILE_GONE" for x in xs))
    for g in ("agent", "human"):
        s = [x for r in ok if r["group"] == g for x in r["sup"]]; b = [x for r in ok if r["group"] == g for x in r["base"]]
        R[g] = dict(sup=dict(Counter(s)), base=dict(Counter(b)), sup_surv=surv(s), base_surv=surv(b), prs=sum(1 for r in ok if r["group"] == g))
    A = C.by_repo([r for r in ok if r["group"] == "agent"], lambda r: surv(r["sup"])[0], lambda r: surv(r["sup"])[1])
    H = C.by_repo([r for r in ok if r["group"] == "human"], lambda r: surv(r["sup"])[0], lambda r: surv(r["sup"])[1])
    b = C.bootstrap(A, H)
    R["agent_minus_human"] = b and {k: b[k] for k in ("est", "sd", "p", "repos")}
    for g in ("agent", "human"):
        # suppression - baseline within group: bootstrap over repositories of (sup share - base share)
        Sg = C.by_repo([r for r in ok if r["group"] == g], lambda r: surv(r["sup"])[0], lambda r: surv(r["sup"])[1])
        Bg = C.by_repo([r for r in ok if r["group"] == g], lambda r: surv(r["base"])[0], lambda r: surv(r["base"])[1])
        bb = C.bootstrap(Sg, Bg)
        R[g + "_sup_minus_base"] = bb and {k: bb[k] for k in ("est", "sd", "p", "repos")}
    # robustness: agent suppression - baseline survival without the repository with most agent suppressions
    ag = [r for r in ok if r["group"] == "agent"]
    cnt = Counter()
    for r in ag:
        cnt[r["repo"]] += surv(r["sup"])[1]
    top = cnt.most_common(1)[0][0]
    rest = [r for r in ag if r["repo"] != top]
    s_ = [x for r in rest for x in r["sup"]]; b_ = [x for r in rest for x in r["base"]]
    ts, tb = surv(s_), surv(b_)
    R["agent_wo_top"] = dict(repo=top, sup=ts[0] / ts[1], base=tb[0] / tb[1], diff=ts[0] / ts[1] - tb[0] / tb[1])
    gen = os.path.join(paper, "generated"); os.makedirs(gen, exist_ok=True)
    json.dump(R, open(os.path.join(gen, "survival.json"), "w"), indent=1, sort_keys=True)
    pct = lambda t: f"{100 * t[0] / t[1]:.1f}" if t[1] else "--"
    pp = lambda x: ("$+$" if x >= 0 else "$-$") + f"{abs(100 * x):.1f}"
    M = dict(SvPrsA=R["agent"]["prs"], SvPrsH=R["human"]["prs"],
             SvNA=R["agent"]["sup_surv"][1], SvNH=R["human"]["sup_surv"][1],
             SvA=pct(R["agent"]["sup_surv"]), SvH=pct(R["human"]["sup_surv"]),
             SvBaseA=pct(R["agent"]["base_surv"]), SvBaseH=pct(R["human"]["base_surv"]),
             SvEst=pp(R["agent_minus_human"]["est"]), SvSD=f"{100 * R['agent_minus_human']['sd']:.1f}",
             SvRepos=R["agent_minus_human"]["repos"],
             SvDiffA=pp(R["agent_sup_minus_base"]["est"]), SvDiffASD=f"{100 * R['agent_sup_minus_base']['sd']:.1f}",
             SvDiffH=pp(R["human_sup_minus_base"]["est"]), SvDiffHSD=f"{100 * R['human_sup_minus_base']['sd']:.1f}",
             SvDiffAWoTop=pp(R["agent_wo_top"]["diff"]))
    with open(os.path.join(gen, "numbers_survival.tex"), "w") as f:
        f.write("% generated by run_survival.py analyze (post hoc round J)\n")
        for k in sorted(M):
            f.write(f"\\newcommand{{\\{k}}}{{{M[k]}}}\n")
    print(json.dumps(R, indent=1))


if MODE == "run":
    run_step(os.path.abspath(sys.argv[3]), os.path.abspath(sys.argv[4]))
else:
    analyze(os.path.abspath(sys.argv[3]), os.path.abspath(sys.argv[4]))
