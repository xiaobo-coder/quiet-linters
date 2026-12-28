"""Post hoc round W (PREDICTIONS-W.md): landing and fixed-horizon fate of added suppressions.
Step 1: python3 -I run_landing.py run <study_dir> <units.json> <clones_dir> <work_dir> [workers]
        Blob-less partial clone of each default branch (history since 2024-10-01) plus each PR's base and head.
Step 2: python3 -I run_landing.py analyze <work_dir> <paper_dir>   (writes <paper_dir>/generated/landing.json, numbers_landing.tex)
"""
import datetime as dt
import difflib
import json
import os
import random
import subprocess
import sys
import threading
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

ENV = {"GIT_CONFIG_NOSYSTEM": "1", "HOME": "/nonexistent", "PATH": os.environ["PATH"], "GIT_TERMINAL_PROMPT": "0"}
LOCK = threading.Lock()
WINDOW_BEFORE, WINDOW_AFTER = 14, 60
HORIZONS = (180, 90)


def git(d, *a, timeout=1800):
    try:
        return subprocess.run(["git", "-C", d, *a], capture_output=True, text=True, timeout=timeout, env=ENV, errors="replace")
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(a, 124, "", "timeout")


def ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


class Repo:
    def __init__(self, d):
        self.d, self.cache = d, {}

    def lines(self, rev, path):
        k = (rev, path)
        if k not in self.cache:
            b = git(self.d, "show", f"{rev}:{path}")
            self.cache[k] = None if b.returncode != 0 else [x.strip() for x in b.stdout.split("\n")]
        return self.cache[k]


def prepare(clones, repo, default, revs):
    d = os.path.join(clones, repo + ".git")
    url = "https://github.com/" + repo.replace("__", "/", 1) + ".git"
    if not os.path.isdir(d):
        subprocess.run(["git", "init", "-q", "--bare", d], env=ENV, check=True)
        git(d, "remote", "add", "origin", url)
        git(d, "config", "remote.origin.promisor", "true")
        git(d, "config", "remote.origin.partialclonefilter", "blob:none")
    if git(d, "rev-parse", "-q", "--verify", "refs/remotes/origin/" + default).returncode != 0:
        r = git(d, "fetch", "-q", "--filter=blob:none", "--shallow-since=2024-10-01", "origin",
                f"+refs/heads/{default}:refs/remotes/origin/{default}")
        if r.returncode != 0:
            return None, "fetch_default_failed: " + r.stderr[-200:]
    missing = [x for x in revs if git(d, "cat-file", "-e", x + "^{commit}").returncode != 0]
    for i in range(0, len(missing), 50):
        git(d, "fetch", "-q", "--filter=blob:none", "--depth=1", "origin", *missing[i:i + 50])
    return d, None


def count(L, text):
    return 0 if L is None else L.count(text)


def fate(R, rev, path, text, nbase, base_set, kind_fn, ratio):
    L = R.lines(rev, path)
    if L is None:
        return "FILE_GONE"
    if L.count(text) > nbase:
        return "SURVIVES"
    k = kind_fn(text)
    for x in set(L) - base_set:
        if x and kind_fn(x) == k and difflib.SequenceMatcher(None, x, text).ratio() >= ratio:
            return "MODIFIED"
    return "REMOVED"


def run_repo(u_list, study, clones, work, detect):
    repo = u_list[0]["repo"]
    meta = json.load(open(os.path.join(study, "outputs/phase2/full1/repos", repo, "repo.json")))
    default = meta.get("default_branch") or "main"
    revs = sorted({u["base"] for u in u_list} | {u["head"] for u in u_list})
    d, err = prepare(clones, repo, default, revs)
    out = []
    if d is None:
        for u in u_list:
            out.append(dict(pr_id=u["pr_id"], repo=repo, group=u["group"], agent=u["agent"], status=err))
        return out
    ref = "refs/remotes/origin/" + default
    tip_date = ts(git(d, "log", "-1", "--format=%cI", ref).stdout.strip())
    R = Repo(d)

    def kind_fn(s):
        return tuple(sorted({x["kind"] for x in detect(s)}))

    for u in u_list:
        r = dict(pr_id=u["pr_id"], repo=repo, group=u["group"], agent=u["agent"], created_at=u["created_at"],
                 tip_date=iso(tip_date.astimezone(dt.timezone.utc)))
        if git(d, "cat-file", "-e", u["head"] + "^{commit}").returncode != 0 or \
           git(d, "cat-file", "-e", u["base"] + "^{commit}").returncode != 0:
            r["status"] = "no_base_or_head"
            out.append(r)
            continue
        items = []
        for t in u["targets"]:
            L = R.lines(u["head"], t["path"])
            if L and 0 < t["line"] <= len(L):
                items.append(("sup", t["path"], L[t["line"] - 1]))
        paths = sorted({t["path"] for t in u["targets"]})
        dd = git(d, "diff", "--no-color", "-U0", u["base"], u["head"], "--", *paths)
        cand, cur = [], None
        for l in dd.stdout.split("\n"):
            if l.startswith("+++ b/"):
                cur = l[6:]
            elif l.startswith("+") and not l.startswith("+++") and cur:
                s = l[1:].strip()
                if len(s) >= 20 and not detect(s):
                    cand.append((cur, s))
        random.Random(f"20261215-{u['pr_id']}").shuffle(cand)
        items += [("base", p, s) for p, s in cand[:5]]
        c0 = ts(u["created_at"])
        commits = {}
        res = []
        for typ, path, text in items:
            bl = R.lines(u["base"], path)
            nbase = count(bl, text)
            bset = set(bl or [])
            if path not in commits:
                lg = git(d, "log", "--first-parent", "--reverse", "--format=%H %cI",
                         "--since=" + iso(c0 - dt.timedelta(days=WINDOW_BEFORE)),
                         "--until=" + iso(c0 + dt.timedelta(days=WINDOW_AFTER)), ref, "--", path)
                commits[path] = [x.split() for x in lg.stdout.split("\n") if x.strip()]
            land = None
            for h, cd in commits[path]:
                if count(R.lines(h, path), text) > nbase:
                    land = (h, cd)
                    break
            e = dict(type=typ, path=path, landed=bool(land))
            if land:
                ld = ts(land[1])
                e["land_date"] = land[1]
                e["land_days"] = round((ld - c0).total_seconds() / 86400, 2)
                ratio = 0.6 if typ == "sup" else 0.8
                for H in HORIZONS:
                    if ld + dt.timedelta(days=H) > tip_date:
                        e[f"h{H}"] = "NOT_ELIGIBLE"
                        continue
                    snap = git(d, "rev-list", "-1", "--first-parent", "--before=" + iso(ld + dt.timedelta(days=H)), ref).stdout.strip()
                    e[f"h{H}"] = fate(R, snap, path, text, nbase, bset, kind_fn, ratio) if snap else "NO_SNAPSHOT"
                e["tip"] = fate(R, ref, path, text, nbase, bset, kind_fn, ratio)
            res.append(e)
        r.update(status="done", items=res)
        out.append(r)
        with LOCK:
            print(repo, u["pr_id"], Counter((x["type"], x.get("h180", "NL" if not x["landed"] else "?")) for x in res), flush=True)
    return out


def run_step(study, units_f, clones, work, workers):
    sys.path.insert(0, os.path.join(study, "code"))
    from supp_detect import detect
    os.makedirs(clones, exist_ok=True)
    os.makedirs(work, exist_ok=True)
    us = json.load(open(units_f))
    rows_f = os.path.join(work, "rows.jsonl")
    done = {json.loads(x)["repo"] for x in open(rows_f)} if os.path.exists(rows_f) else set()
    byrepo = defaultdict(list)
    for u in us:
        if u["repo"] not in done:
            byrepo[u["repo"]].append(u)
    print("repos to do", len(byrepo), flush=True)

    def job(repo):
        try:
            out = run_repo(byrepo[repo], study, clones, work, detect)
        except Exception as ex:  # record and continue
            out = [dict(pr_id=u["pr_id"], repo=repo, group=u["group"], agent=u["agent"], status="error: " + repr(ex)[:200])
                   for u in byrepo[repo]]
        with LOCK:
            with open(rows_f, "a") as f:
                for r in out:
                    f.write(json.dumps(r) + "\n")
            print("REPO DONE", repo, Counter(r["status"][:20] for r in out), flush=True)

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(job, sorted(byrepo)))


def analyze(work, paper):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import common as C
    rows = [json.loads(x) for x in open(os.path.join(work, "rows.jsonl"))]
    ok = [r for r in rows if r["status"] == "done"]
    R = dict(status={g: dict(Counter(r["status"][:24] for r in rows if r["group"] == g)) for g in ("agent", "human")})
    its = lambda r, typ: [x for x in r["items"] if x["type"] == typ]
    land = lambda xs: (sum(x["landed"] for x in xs), len(xs))
    def rem(H):
        return lambda xs: (sum(x.get(H) == "REMOVED" for x in xs),
                           sum(x.get(H) in ("SURVIVES", "MODIFIED", "REMOVED") for x in xs))
    for g in ("agent", "human"):
        G = [r for r in ok if r["group"] == g]
        S = [x for r in G for x in its(r, "sup")]; Bs = [x for r in G for x in its(r, "base")]
        R[g] = dict(prs=len(G), sup_land=land(S), base_land=land(Bs),
                    land_days_median=sorted(x["land_days"] for x in S if x["landed"])[len([x for x in S if x["landed"]]) // 2]
                    if any(x["landed"] for x in S) else None)
        for H in ("h180", "h90", "tip"):
            R[g][H] = dict(sup=dict(Counter(x.get(H, "NOT_LANDED") for x in S)), base=dict(Counter(x.get(H, "NOT_LANDED") for x in Bs)),
                           sup_rem=rem(H)(S), base_rem=rem(H)(Bs))
    for H in ("h180", "h90", "tip"):
        f = rem(H)
        A = C.by_repo([r for r in ok if r["group"] == "agent"], lambda r: f(its(r, "sup"))[0], lambda r: f(its(r, "sup"))[1])
        Hh = C.by_repo([r for r in ok if r["group"] == "human"], lambda r: f(its(r, "sup"))[0], lambda r: f(its(r, "sup"))[1])
        b = C.bootstrap(A, Hh, seed=20261222)
        R[H + "_agent_minus_human"] = b and {k: b[k] for k in ("est", "sd", "p", "repos")}
        for g in ("agent", "human"):
            G = [r for r in ok if r["group"] == g]
            Sg = C.by_repo(G, lambda r: f(its(r, "sup"))[0], lambda r: f(its(r, "sup"))[1])
            Bg = C.by_repo(G, lambda r: f(its(r, "base"))[0], lambda r: f(its(r, "base"))[1])
            bb = C.bootstrap(Sg, Bg, seed=20261222)
            R[H + "_" + g + "_sup_minus_base"] = bb and {k: bb[k] for k in ("est", "sd", "p", "repos")}
    # robustness: agent suppression - ordinary removal at 180 days without the repository with most removed suppressions
    ag = [r for r in ok if r["group"] == "agent"]
    cnt = Counter(r["repo"] for r in ag for x in its(r, "sup") if x.get("h180") == "REMOVED")
    top = cnt.most_common(1)[0][0]
    rest = [r for r in ag if r["repo"] != top]
    f = rem("h180")
    ts_, tb_ = f([x for r in rest for x in its(r, "sup")]), f([x for r in rest for x in its(r, "base")])
    R["h180_agent_wo_top"] = dict(repo=top, sup=ts_[0] / ts_[1], base=tb_[0] / tb_[1], diff=ts_[0] / ts_[1] - tb_[0] / tb_[1])
    R["human_not_landed_top"] = Counter(r["repo"] for r in ok if r["group"] == "human"
                                        for x in its(r, "sup") if not x["landed"]).most_common(1)
    gen = os.path.join(paper, "generated"); os.makedirs(gen, exist_ok=True)
    def rnd(o):
        if isinstance(o, float):
            return round(o, 10)
        if isinstance(o, dict):
            return {k: rnd(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [rnd(v) for v in o]
        return o
    R = rnd(R)
    json.dump(R, open(os.path.join(gen, "landing.json"), "w"), indent=1, sort_keys=True)
    pct = lambda t: f"{100 * t[0] / t[1]:.1f}" if t[1] else "--"
    pp = lambda x: ("$+$" if x >= 0 else "$-$") + f"{abs(100 * x):.1f}"
    sd = lambda b: f"{100 * b['sd']:.1f}"
    A, Hm = R["agent"], R["human"]
    keep = lambda g, H: (g[H]["sup"].get("SURVIVES", 0) + g[H]["sup"].get("MODIFIED", 0), g[H]["sup_rem"][1])
    M = dict(LdgPrsA=A["prs"], LdgPrsH=Hm["prs"], LdgNA=A["sup_land"][1], LdgNH=Hm["sup_land"][1],
             LdgLandA=pct(A["sup_land"]), LdgLandH=pct(Hm["sup_land"]),
             LdgLandDaysA=f"{A['land_days_median']:.1f}", LdgLandDaysH=f"{Hm['land_days_median']:.1f}",
             LdgHumNotLanded=Hm["sup_land"][1] - Hm["sup_land"][0], LdgHumNotLandedTop=R["human_not_landed_top"][0][1],
             LdgEligA=A["h180"]["sup_rem"][1], LdgEligH=Hm["h180"]["sup_rem"][1],
             LdgKeepA=pct(keep(A, "h180")), LdgKeepH=pct(keep(Hm, "h180")),
             LdgModA=pct((A["h180"]["sup"].get("MODIFIED", 0), A["sup_land"][0])),
             LdgModH=pct((Hm["h180"]["sup"].get("MODIFIED", 0), Hm["sup_land"][0])),
             LdgRemA=pct(A["h180"]["sup_rem"]), LdgRemH=pct(Hm["h180"]["sup_rem"]),
             LdgRemBaseA=pct(A["h180"]["base_rem"]), LdgRemBaseH=pct(Hm["h180"]["base_rem"]),
             LdgGoneA=A["h180"]["sup"].get("FILE_GONE", 0), LdgGoneH=Hm["h180"]["sup"].get("FILE_GONE", 0),
             LdgAH=pp(R["h180_agent_minus_human"]["est"]), LdgAHSD=sd(R["h180_agent_minus_human"]),
             LdgAHRepos=R["h180_agent_minus_human"]["repos"],
             LdgSBA=pp(R["h180_agent_sup_minus_base"]["est"]), LdgSBASD=sd(R["h180_agent_sup_minus_base"]),
             LdgSBARepos=R["h180_agent_sup_minus_base"]["repos"],
             LdgSBH=pp(R["h180_human_sup_minus_base"]["est"]), LdgSBHSD=sd(R["h180_human_sup_minus_base"]),
             LdgSBAWoTop=pp(R["h180_agent_wo_top"]["diff"]),
             LdgAHNinety=pp(R["h90_agent_minus_human"]["est"]), LdgAHNinetySD=sd(R["h90_agent_minus_human"]),
             LdgSBANinety=pp(R["h90_agent_sup_minus_base"]["est"]), LdgSBANinetySD=sd(R["h90_agent_sup_minus_base"]))
    with open(os.path.join(gen, "numbers_landing.tex"), "w") as fo:
        fo.write("% generated by run_landing.py analyze (post hoc round W)\n")
        for k in sorted(M):
            fo.write(f"\\newcommand{{\\{k}}}{{{M[k]}}}\n")
    print(json.dumps(R, indent=1, sort_keys=True))


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run_step(os.path.abspath(sys.argv[2]), sys.argv[3], os.path.abspath(sys.argv[4]), os.path.abspath(sys.argv[5]),
                 int(sys.argv[6]) if len(sys.argv) > 6 else 4)
    else:
        analyze(os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3]))
