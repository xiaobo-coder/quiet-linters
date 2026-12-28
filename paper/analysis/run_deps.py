"""Post hoc round R (PREDICTIONS-R.md, hashed first): mypy with project dependencies, pilot.
  run     <semantic_work> <work>     sample from round Q, run deps_in_container.py per PR head snapshot (network for pip)
  items   <semantic_work> <work>     -> <work>/items.txt (blinded excerpts), key.json, auto.json
  analyze <work> <paper>             labels_codex.txt + labels_claude.txt -> generated/{deps.json, numbers_deps.tex}
The snapshots and round Q outputs come from run_semantic.py (round Q); the coders' prompt is round Q's.
"""
import json
import os
import random
import subprocess
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
IMAGE = "aidev-supp-checkers:1"
PRIO = ("union-attr", "attr-defined", "arg-type")
ENV_CODES = {"import-not-found", "import-untyped", "import"}
CATS = ("R", "S", "F", "U")


def q_results(sem):
    res = {}
    p = os.path.join(sem, "sandbox_results.jsonl.gz")
    if os.path.exists(p):
        import gzip
        for x in gzip.open(p, "rt"):
            r = json.loads(x); res[r["id"]] = r
        return res
    for d in sorted(os.listdir(os.path.join(sem, "out"))):
        for f in os.listdir(os.path.join(sem, "out", d)):
            if f.endswith(".json"):
                for r in json.load(open(os.path.join(sem, "out", d, f))):
                    res[r["id"]] = dict(r, snap=d)
    return res


def q_class(r):
    if r is None or not r.get("matched") or r.get("rm_diags") is None:
        return "FAIL"
    codes = {x["code"] for x in r["rm_diags"] if x["code"]}
    if not r["rm_diags"]:
        return "NONE"
    if codes and codes <= ENV_CODES:
        return "ENV"
    return "LABEL"


def sample(sem):
    tg = json.load(open(os.path.join(sem, "sample.json")))
    res = q_results(sem)
    rng = random.Random(20261218)
    out = []
    for g in ("agent", "human"):
        pool = [t for t in tg if t["group"] == g and t["kind"] == "type_ignore" and t["id"] in res and res[t["id"]].get("matched")]
        pool.sort(key=lambda t: t["id"])
        rng.shuffle(pool)
        pool.sort(key=lambda t: 0 if any(c in (t.get("codes") or "") for c in PRIO) else 1)  # stable: priority first
        per = Counter(); pick = []
        for t in pool:
            if per[t["repo"]] < 3 and len(pick) < 25:
                pick.append(dict(t, snap=res[t["id"]]["snap"])); per[t["repo"]] += 1
        out += pick
    return out


def run_one(sem, work, snap, ts):
    od = os.path.join(work, "out", snap); os.makedirs(od, exist_ok=True); os.chmod(od, 0o777)
    if os.path.exists(os.path.join(od, "result.json")):
        return snap, "cached"
    sd = os.path.join(work, "targets", snap); os.makedirs(sd, exist_ok=True)
    json.dump([dict(id=t["id"], file=t["file"], line=t["line"], kind=t["kind"]) for t in ts], open(os.path.join(sd, "targets.json"), "w"))
    tree = os.path.join(sem, "snap", snap, "tree")
    cmd = ["docker", "run", "--rm", "--network", "bridge", "--read-only", "--tmpfs", "/tmp:size=12g,exec", "--cpus", "2",
           "--memory", "6g", "--user", "10001", "--security-opt", "no-new-privileges", "--cap-drop", "ALL",
           "-v", f"{tree}:/snap/tree:ro", "-v", f"{os.path.join(sd, 'targets.json')}:/snap/targets.json:ro", "-v", f"{od}:/out",
           "-v", f"{os.path.join(HERE, 'deps_in_container.py')}:/opt/d.py:ro", IMAGE, "python", "/opt/d.py"]
    t0 = time.time()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=3000)
        open(os.path.join(od, "container.log"), "w").write(f"rc {r.returncode} {time.time() - t0:.0f}s\n{r.stderr[-3000:]}")
    except subprocess.TimeoutExpired:
        open(os.path.join(od, "container.log"), "w").write("timeout\n")
    return snap, f"{time.time() - t0:.0f}s"


def run_step(sem, work):
    os.makedirs(work, exist_ok=True)
    tg = sample(sem)
    json.dump(tg, open(os.path.join(work, "sample.json"), "w"), indent=1)
    by = defaultdict(list)
    for t in tg:
        by[t["snap"]].append(t)
    print("sample", len(tg), "snapshots", len(by), Counter(t["group"] for t in tg), flush=True)
    with ThreadPoolExecutor(int(os.environ.get("QL_DEPS_PAR", "3"))) as ex:
        for snap, msg in ex.map(lambda kv: run_one(sem, work, kv[0], kv[1]), sorted(by.items())):
            print("ran", snap, msg, flush=True)
    print("done", flush=True)


def results(work):
    res, snaps = {}, {}
    for s in sorted(os.listdir(os.path.join(work, "out"))):
        p = os.path.join(work, "out", s, "result.json")
        if os.path.exists(p):
            r = json.load(open(p))
            snaps[s] = {k: r[k] for k in ("declared", "installed", "install_s", "total_s", "sources") if k in r}
            for t in r["targets"]:
                res[t["id"]] = dict(t, snap=s)
    return res, snaps


def items(sem, work):
    tg = json.load(open(os.path.join(work, "sample.json")))
    res, _ = results(work)
    rng = random.Random(20261219)
    auto, lab = {}, []
    for t in tg:
        c = q_class(res.get(t["id"]))
        auto[t["id"]] = c
        if c == "LABEL":
            lab.append((t, res[t["id"]]))
    rng.shuffle(lab)
    key, out = {}, []
    for i, (t, r) in enumerate(lab, 1):
        q = f"D{i:03d}"
        key[q] = t["id"]
        lines = open(os.path.join(sem, "snap", t["snap"], "tree", t["file"]), encoding="utf-8", errors="replace").read().split("\n")
        lo, hi = max(1, t["line"] - 10), min(len(lines), t["line"] + 10)
        ex = "\n".join(f"{'>>' if n == t['line'] else '  '} {n:5d} | {lines[n - 1][:160]}" for n in range(lo, hi + 1))
        dg = "\n".join(f"   [{x['code']}] {x['msg']}" for x in r["rm_diags"])
        out.append(f"=== {q}  file: {t['file']}  checker: mypy\nDiagnostics on the marked line when its suppression comment is removed:\n{dg}\nCode (the marked line still shows the comment):\n{ex}\n")
    open(os.path.join(work, "items.txt"), "w").write("\n".join(out))
    json.dump(key, open(os.path.join(work, "key.json"), "w"), indent=1)
    json.dump(auto, open(os.path.join(work, "auto.json"), "w"), indent=1)
    print(len(out), "items;", Counter((t["group"], auto[t["id"]]) for t in tg))


def read_labels(path):
    L = {}
    for ln in open(path):
        p = ln.strip().split()
        if len(p) >= 2 and p[0].startswith("D") and p[1] in CATS:
            L[p[0]] = p[1]
    return L


def analyze(work, paper):
    tg = {t["id"]: t for t in json.load(open(os.path.join(work, "sample.json")))}
    key = json.load(open(os.path.join(work, "key.json"))); auto = json.load(open(os.path.join(work, "auto.json")))
    snaps = json.load(open(os.path.join(work, "snaps.json")))
    qauto = json.load(open(os.path.join(work, "q_auto.json")))
    A = read_labels(os.path.join(work, "labels_codex.txt")); B = read_labels(os.path.join(work, "labels_claude.txt"))
    both = sorted(set(A) & set(B) & set(key))
    n = len(both)
    po = sum(A[q] == B[q] for q in both) / n if n else 0
    pe = sum((sum(A[q] == c for q in both) / n) * (sum(B[q] == c for q in both) / n) for c in CATS) if n else 0
    R = dict(n=len(tg), items=len(key), labeled=n, agree=po, kappa=(po - pe) / (1 - pe) if pe < 1 else 1.0)
    full = [s for s in snaps.values() if s.get("declared") and len(s["installed"]) == len(s["declared"])]
    R["snapshots"] = len(snaps); R["full_install"] = len(full); R["no_decl"] = sum(1 for s in snaps.values() if not s.get("declared"))
    times = sorted(s["total_s"] for s in snaps.values() if "total_s" in s)
    R["median_s"] = times[len(times) // 2] if times else None
    R["auto"] = {g: dict(Counter(auto[i] for i, t in tg.items() if t["group"] == g)) for g in ("agent", "human")}
    R["q_auto"] = {g: dict(Counter(qauto[i] for i, t in tg.items() if t["group"] == g)) for g in ("agent", "human")}
    cell = defaultdict(Counter)
    for q in both:
        g = tg[key[q]]["group"]
        cell[g][A[q] if A[q] == B[q] else "D"] += 1
        cell[g + "_codex"][A[q]] += 1; cell[g + "_claude"][B[q]] += 1
    R["cells"] = {k: dict(v) for k, v in sorted(cell.items())}
    lab_now = sum(1 for i in tg if auto[i] == "LABEL"); lab_q = sum(1 for i in tg if qauto[i] == "LABEL")
    R["lab_now"], R["lab_q"] = lab_now, lab_q
    R["R"] = dict(R1=R["full_install"] >= 0.5 * (R["snapshots"] - R["no_decl"]), R2=lab_now >= 2 * lab_q,
                  R3=all(cell[g]["R"] >= 0.2 * max(1, sum(cell[g].values())) for g in ("agent", "human")),
                  R4=(R["median_s"] or 1e9) < 300)
    gen = os.path.join(paper, "generated"); os.makedirs(gen, exist_ok=True)
    json.dump(R, open(os.path.join(gen, "deps.json"), "w"), indent=1, sort_keys=True)
    M = dict(DpN=R["n"], DpSnaps=R["snapshots"], DpFull=R["full_install"], DpNoDecl=R["no_decl"], DpMedMin=f"{(R['median_s'] or 0) / 60:.1f}",
             DpLabNow=lab_now, DpLabQ=lab_q, DpKappa=f"{R['kappa']:.2f}", DpAgree=f"{100 * po:.0f}")
    for g, t in (("agent", "A"), ("human", "H")):
        c = cell[g]
        M[f"DpLab{t}"] = sum(c.values())
        for lab in ("R", "S", "F", "U", "D"):
            M[f"Dp{lab}{t}"] = c[lab]
        M[f"DpRCodex{t}"] = cell[g + "_codex"]["R"]; M[f"DpRClaude{t}"] = cell[g + "_claude"]["R"]
        M[f"DpNone{t}"] = R["auto"][g].get("NONE", 0); M[f"DpEnv{t}"] = R["auto"][g].get("ENV", 0)
        M[f"DpRun{t}"] = sum(v for k, v in R["auto"][g].items() if k != "FAIL"); M[f"DpFail{t}"] = R["auto"][g].get("FAIL", 0)
    with open(os.path.join(gen, "numbers_deps.tex"), "w") as fh:
        fh.write("% generated by run_deps.py analyze (post hoc round R)\n")
        for k in sorted(M):
            fh.write(f"\\newcommand{{\\{k}}}{{{M[k]}}}\n")
    print(json.dumps(R, indent=1))


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "run":
        run_step(os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3]))
    elif mode == "items":
        items(os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3]))
        res, snaps = results(os.path.abspath(sys.argv[3]))
        json.dump(snaps, open(os.path.join(sys.argv[3], "snaps.json"), "w"), indent=1)
        qres = q_results(os.path.abspath(sys.argv[2]))
        tg = json.load(open(os.path.join(sys.argv[3], "sample.json")))
        json.dump({t["id"]: q_class(qres.get(t["id"])) for t in tg}, open(os.path.join(sys.argv[3], "q_auto.json"), "w"), indent=1)
    else:
        analyze(os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3]))
