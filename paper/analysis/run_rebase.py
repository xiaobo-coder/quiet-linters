"""Post hoc round N (PREDICTIONS-N.md, hashed first): Phase 2 H1, H2a and per-line rates with a rebase-robust base.

  run     <study> <clones> <work> [k n]   recompute base and Python diff per Phase 2 PR (stdlib + git; clones are a
                                          copy of the Phase 2 clones; missing trees and blobs are fetched lazily)
  analyze <study> <work> <paper>          -> <paper>/generated/{rebase.json, numbers_rebase.tex}

Detector, net-key weights, size cap and estimators are those of Phase 2 (code/phase2_run.py, paper/analysis/common.py).
"""
import csv
import json
import os
import subprocess
import sys
import time
import zlib
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from rebase_base import corrected_base  # noqa: E402

MODE = sys.argv[1]
STUDY = os.path.abspath(sys.argv[2])
sys.path.insert(0, os.path.join(STUDY, "code"))
from supp_detect import detect, iter_patch_lines, is_python_path, key_of, SA_KINDS  # noqa: E402

CAP_FILES, CAP_ADDED = 50, 5000
GITC = ["git", "-c", "core.hooksPath=/dev/null", "-c", "credential.helper=", "-c", "protocol.file.allow=never",
        "-c", "core.quotePath=false"]
ENV = None


def git(d, *a, check=True, timeout=3600):
    r = subprocess.run(GITC + list(a), cwd=d, env=ENV, capture_output=True, text=True, errors="replace", timeout=timeout)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(a[:2])}: {r.stderr.strip()[:200]}")
    return r.stdout


def parse_diff(diff):
    """Same parsing as code/phase2_run.py parse_diff."""
    files = {}; cur = None; buf = []

    def flush():
        if cur is not None:
            cur["patch"] = "\n".join(buf)
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            flush(); buf = []
            cur = dict(status="M", old=None, new=None); files[len(files)] = cur; continue
        if cur is None:
            continue
        if line.startswith("--- "):
            cur["old"] = None if line[4:] == "/dev/null" else line[6:]
        elif line.startswith("+++ "):
            cur["new"] = None if line[4:] == "/dev/null" else line[6:]
        elif line.startswith("new file"):
            cur["status"] = "A"
        elif line.startswith("deleted file"):
            cur["status"] = "D"
        elif line.startswith("rename from"):
            cur["status"] = "R"
        elif line.startswith("@@") or (buf and line[:1] in "+- \\"):
            buf.append(line)
    flush()
    out = {}
    for f in files.values():
        path = f["new"] or f["old"]
        if not path or not is_python_path(path):
            continue
        add, rem = [], []
        for sign, text, o, n in iter_patch_lines(f.get("patch", "")):
            (add if sign == "+" else rem).append((n if sign == "+" else o, text))
        out[path] = dict(status=f["status"], old=f["old"], added=add, removed=rem)
    return out


def measure(files):
    keys = defaultdict(lambda: [[], []]); meta = {}
    for path, f in files.items():
        for ln, t in f["added"]:
            for sp in detect(t):
                k = key_of(path, sp); keys[k][0].append(ln); meta[k] = sp
        for ln, t in f["removed"]:
            for sp in detect(t):
                k = key_of(f["old"] or path, sp); keys[k][1].append(ln); meta[k] = sp
    units = []
    for k, (al, rl) in keys.items():
        net = len(al) - len(rl)
        if net > 0 and meta[k]["kind"] in SA_KINDS:
            w = net / len(al)
            units += [dict(kind=meta[k]["kind"], broad=bool(meta[k]["broad"]), coded=bool(meta[k]["coded"]),
                           scope=meta[k]["scope"], weight=round(w, 4)) for _ in al]
    return dict(n_py_files=len(files), py_added_lines=sum(1 for f in files.values() for _, t in f["added"] if t.strip()),
                added_sa=round(sum(u["weight"] for u in units), 3), added_broad=round(sum(u["weight"] for u in units if u["broad"]), 3),
                units=units)


def run(clones, work, k, n):
    global ENV
    home = os.path.join(work, "_home"); os.makedirs(home, exist_ok=True)
    ENV = dict(PATH="/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin", HOME=home, GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL="/dev/null", GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="/bin/false", LC_ALL="C")
    base = os.path.join(STUDY, "outputs/phase2/full1/repos")
    outp = os.path.join(work, f"rows-{k}-of-{n}.jsonl")
    done = {json.loads(x)["pr_id"] for x in open(outp)} if os.path.exists(outp) else set()
    out = open(outp, "a")
    for repo in sorted(os.listdir(base)):
        if zlib.crc32(repo.encode()) % n != k or not os.path.exists(os.path.join(base, repo, "repo.json")):
            continue
        meta = json.load(open(os.path.join(base, repo, "repo.json")))
        prs = [json.loads(x) for x in open(os.path.join(base, repo, "prs.jsonl"))] if os.path.exists(os.path.join(base, repo, "prs.jsonl")) else []
        todo = [p for p in prs if p.get("base") and p.get("head") and p["pr_id"] not in done]
        if not todo:
            continue
        t0 = time.time(); d = os.path.join(clones, repo)
        sh = os.path.join(d, ".git", "shallow")  # Phase 2's depth-1 tree fetch left shallow markers; history is present
        if os.path.exists(sh):
            os.replace(sh, sh + ".phase2")
        tip = f"refs/remotes/origin/{meta['default_branch']}"
        recs = []
        for p in todo:
            rec = dict(pr_id=p["pr_id"], repo=repo, group=p["group"], role=p["role"], agent=p["agent"],
                       frozen_status=p["status"], frozen_base=p["base"], head=p["head"])
            try:
                b, how = corrected_base(git, d, p["head"], tip, p["base"])
                rec.update(base=b, method=how)
                if b == p["base"]:
                    rec["same_base"] = True
                recs.append(rec)
            except Exception as e:  # noqa: BLE001
                rec.update(status="error", error=str(e)[:200]); recs.append(rec)
        new = sorted({r["base"] for r in recs if r.get("base") and not r.get("same_base")})
        for i in range(0, len(new), 40):
            git(d, "fetch", "-q", "--refetch", "--depth=1", "--filter=blob:none", "origin", *new[i:i + 40], check=False)
        sh = os.path.join(d, ".git", "shallow")  # depth-1 tree fetches mark commits shallow; keep history walkable
        if os.path.exists(sh):
            os.replace(sh, sh + f".{int(time.time())}")
        for rec in recs:
            if rec.get("status") == "error":
                continue
            try:
                m = measure(parse_diff(git(d, "diff", "-M", "--unified=0", "--no-color", "--no-ext-diff", rec["base"], rec["head"],
                                           "--", "*.py", "*.pyi")))
                rec.update(m)
                rec["status"] = "excluded_size" if (m["n_py_files"] > CAP_FILES or m["py_added_lines"] > CAP_ADDED) else "done"
            except Exception as e:  # noqa: BLE001
                rec.update(status="error", error=str(e)[:200])
        for r in recs:
            out.write(json.dumps(r) + "\n")
        out.flush()
        print(repo, len(recs), Counter(r.get("method") for r in recs).most_common(), Counter(r.get("status") for r in recs).most_common(),
              f"{time.time() - t0:.0f}s", flush=True)
    print("shard done", flush=True)


def analyze(work, paper):
    import common as C
    repos, prs, sups, stratum = C.load_phase2(STUDY)
    S = C.confirmatory_sets(prs, sups, stratum)
    H = S["H"]
    rows = {}
    for f in sorted(os.listdir(work)):
        if f.startswith("rows-"):
            for x in open(os.path.join(work, f)):
                r = json.loads(x); rows[r["pr_id"]] = r
    R = dict(methods=dict(Counter(r.get("method") for r in rows.values())),
             changed_base={g: sum(1 for r in rows.values() if r["group"] == g and not r.get("same_base") and r.get("base"))
                           for g in ("agent", "human")},
             n={g: sum(1 for r in rows.values() if r["group"] == g) for g in ("agent", "human")})
    # corrected unit sets, same rules as confirmatory_sets
    done = [r for r in rows.values() if r.get("status") == "done" and r["repo"] in H]
    a1 = [r for r in done if r["group"] == "agent" and r["role"] in ("agent_any", "agent_both")]
    h1 = [r for r in done if r["group"] == "human"]
    supp_ids = {r["pr_id"] for r in done if r["group"] == "agent" and r["role"] in ("agent_supp", "agent_both")}
    sa_a = [dict(u, repo=r["repo"]) for r in done if r["pr_id"] in supp_ids for u in r["units"]]
    sa_h = [dict(u, repo=r["repo"]) for r in h1 for u in r["units"]]
    adds = lambda p: int(p.get("added_sa", 0) > 0)

    def con(A, Hh, num, den):
        b = C.bootstrap(C.by_repo(A, num, den), C.by_repo(Hh, num, den))
        b["clear"] = abs(b["est"]) > 2 * b["sd"]
        ma = set(C.by_repo(A, num, den)) & set(C.by_repo(Hh, num, den))
        b["a"] = sum(num(x) for x in A if x["repo"] in ma) / sum(den(x) for x in A if x["repo"] in ma)
        b["h"] = sum(num(x) for x in Hh if x["repo"] in ma) / sum(den(x) for x in Hh if x["repo"] in ma)
        b["na"] = sum(1 for x in A if x["repo"] in ma); b["nh"] = sum(1 for x in Hh if x["repo"] in ma)
        return b
    R["H1"] = con(a1, h1, adds, lambda p: 1)
    R["H2a"] = con(sa_a, sa_h, lambda s: s["weight"] * s["broad"], lambda s: s["weight"])
    apy = [p for p in a1 if p["py_added_lines"] > 0]; hpy = [p for p in h1 if p["py_added_lines"] > 0]
    R["H1py"] = con(apy, hpy, adds, lambda p: 1)
    R["kloc"] = con(apy, hpy, lambda p: p["added_sa"], lambda p: p["py_added_lines"] / 1000)
    # not in PREDICTIONS-N (added after N1-N4 were evaluated): Mantel-Haenszel over repository x size-quintile cells
    pool = sorted(p["py_added_lines"] for p in apy + hpy)
    cuts = [pool[int(len(pool) * q / 5)] for q in range(1, 5)]
    qb = lambda x: next((i for i, c in enumerate(cuts) if x <= c), 4)
    cell = defaultdict(lambda: [[0, 0] for _ in range(5)])
    for g, rs in (("a", apy), ("h", hpy)):
        for p in rs:
            c = cell[(p["repo"], g)][qb(p["py_added_lines"])]; c[0] += adds(p); c[1] += 1
    mrep = sorted({p["repo"] for p in apy} & {p["repo"] for p in hpy})

    def mhs(rs):
        n_ = d_ = 0.0
        for r in rs:
            for q in range(5):
                xa, na = cell[(r, "a")][q]; xh, nh = cell[(r, "h")][q]
                if na and nh:
                    w = na * nh / (na + nh); n_ += w * (xa / na - xh / nh); d_ += w
        return n_ / d_ if d_ else None
    import random
    pt = mhs(mrep); rng = random.Random(C.SEED); bs = []
    for _ in range(C.B):
        v = mhs([mrep[rng.randrange(len(mrep))] for _ in mrep])
        if v is not None:
            bs.append(v)
    mu = sum(bs) / len(bs); sdv = (sum((x - mu) ** 2 for x in bs) / (len(bs) - 1)) ** 0.5
    R["mh"] = dict(est=pt, sd=sdv, repos=len(mrep), clear=abs(pt) > 2 * sdv,
                   cells=sum(1 for x in mrep for q in range(5) if cell[(x, "a")][q][1] and cell[(x, "h")][q][1]))
    # frozen references on the same code path
    R["frozen"] = dict(H1=C.bootstrap(C.by_repo(S["a1"], adds, lambda p: 1), C.by_repo(S["h1"], adds, lambda p: 1))["est"])
    # N1 validation against the AIDev patches (agent PRs with complete patches)
    p1 = {r["pr_id"]: r for r in csv.DictReader(open(os.path.join(STUDY, "outputs/phase1/pr_level.csv")))}
    old = {p["pr_id"]: p for p in prs}
    v = dict(n=0, agree_new=0, agree_old=0, lines_new=0, lines_old=0)
    for r in rows.values():
        q = p1.get(str(r["pr_id"])); o = old.get(r["pr_id"])
        if r["group"] != "agent" or not q or q["patch_incomplete"] != "0" or "py_added_lines" not in r or not o or "py_added_lines" not in o:
            continue
        pa = int(q["added_sa"]) > 0; pl = int(q["py_added_lines"])
        v["n"] += 1
        v["agree_new"] += (r["added_sa"] > 0) == pa; v["agree_old"] += (o.get("added_sa", 0) > 0) == pa
        if pl > 0:
            v["lines_new"] += 0.9 <= r["py_added_lines"] / pl <= 1.1; v["lines_old"] += 0.9 <= o["py_added_lines"] / pl <= 1.1
    R["validation"] = v
    R["N"] = dict(N1=v["agree_new"] > v["agree_old"] and v["lines_new"] > v["lines_old"], N2=R["H1"]["est"] < R["frozen"]["H1"],
                  N3=R["H2a"]["est"] < 0 and R["H2a"]["clear"], N4=not R["kloc"]["clear"])
    gen = os.path.join(paper, "generated"); os.makedirs(gen, exist_ok=True)
    json.dump(R, open(os.path.join(gen, "rebase.json"), "w"), indent=1, sort_keys=True)
    pp = lambda x: ("$+$" if x >= 0 else "$-$") + f"{abs(100 * x):.1f}"
    M = dict(RbChangedA=R["changed_base"]["agent"], RbChangedH=R["changed_base"]["human"], RbNA=f"{R['n']['agent']:,}".replace(",", "{,}"), RbNH=R["n"]["human"],
             RbAgreeNew=f"{100 * v['agree_new'] / v['n']:.1f}", RbAgreeOld=f"{100 * v['agree_old'] / v['n']:.1f}",
             RbLinesNew=f"{100 * v['lines_new'] / v['n']:.1f}", RbLinesOld=f"{100 * v['lines_old'] / v['n']:.1f}", RbValN=f"{v['n']:,}".replace(",", "{,}"))
    for key, tag in (("H1", "One"), ("H2a", "Two"), ("H1py", "Py")):
        M[f"Rb{tag}Est"] = pp(R[key]["est"]); M[f"Rb{tag}SD"] = f"{100 * R[key]['sd']:.1f}"; M[f"Rb{tag}Repos"] = R[key]["repos"]
        M[f"Rb{tag}A"] = f"{100 * R[key]['a']:.1f}"; M[f"Rb{tag}H"] = f"{100 * R[key]['h']:.1f}"
    M["RbOneInA"] = round(1 / R["H1"]["a"]); M["RbOneInH"] = round(1 / R["H1"]["h"])
    M["RbMhEst"] = pp(R["mh"]["est"]); M["RbMhSD"] = f"{100 * R['mh']['sd']:.1f}"; M["RbMhCells"] = R["mh"]["cells"]
    M["RbKlocA"] = f"{R['kloc']['a']:.2f}"; M["RbKlocH"] = f"{R['kloc']['h']:.2f}"
    M["RbKlocEst"] = ("$+$" if R["kloc"]["est"] >= 0 else "$-$") + f"{abs(R['kloc']['est']):.2f}"; M["RbKlocSD"] = f"{R['kloc']['sd']:.2f}"
    with open(os.path.join(gen, "numbers_rebase.tex"), "w") as fh:
        fh.write("% generated by run_rebase.py analyze (post hoc round N)\n")
        for k2 in sorted(M):
            fh.write(f"\\newcommand{{\\{k2}}}{{{M[k2]}}}\n")
    print(json.dumps({k: R[k] for k in ("N", "validation", "methods", "changed_base", "frozen")}, indent=1))
    print(json.dumps({k: {x: R[k][x] for x in ("est", "sd", "repos", "a", "h", "na", "nh")} for k in ("H1", "H2a", "H1py", "kloc")}, indent=1))


if MODE == "run":
    k, n = (int(sys.argv[5]), int(sys.argv[6])) if len(sys.argv) > 6 else (0, 1)
    run(os.path.abspath(sys.argv[3]), os.path.abspath(sys.argv[4]), k, n)
else:
    analyze(os.path.abspath(sys.argv[3]), os.path.abspath(sys.argv[4]))
