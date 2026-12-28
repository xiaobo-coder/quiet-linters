"""Post hoc round Q (PREDICTIONS-Q.md, hashed first): what the suppressed warnings say.
  run     <study> <clones> <work>            sample, fetch heads, rerun checkers without each directive (round F sandbox)
  items   <study> <work>                     -> <work>/items.txt (blinded excerpts), key.json, auto.json
  analyze <study> <work> <paper>             labels_codex.txt + labels_claude.txt -> generated/{semantic.json, numbers_semantic.tex}
Network: shallow git fetch of recorded PR head commits from github.com (run only). Checkers run offline, no dependencies.
"""
import json
import os
import random
import re
import shutil
import subprocess
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common as C  # noqa: E402

MODE, STUDY = sys.argv[1], os.path.abspath(sys.argv[2])
sys.path.insert(0, os.path.join(STUDY, "code"))
IMAGE = "aidev-supp-checkers:1"
KINDS = ("noqa", "type_ignore")
CONF = re.compile(r"(^|/)(pyproject\.toml|setup\.cfg|mypy\.ini|\.mypy\.ini|ruff\.toml|\.ruff\.toml|tox\.ini|\.flake8|py\.typed)$")
ENV = {"GIT_CONFIG_NOSYSTEM": "1", "HOME": "/nonexistent", "PATH": os.environ["PATH"], "GIT_TERMINAL_PROMPT": "0"}


def git(d, *a, timeout=600, text=True):
    return subprocess.run(["git", "-C", d, *a], capture_output=True, text=text, timeout=timeout, env=ENV)


def sample():
    repos, prs, sups, stratum = C.load_phase2(STUDY)
    S = C.confirmatory_sets(prs, sups, stratum)
    head = {p["pr_id"]: p for p in prs}
    rng = random.Random(20261216)
    hum = sorted([s for s in S["sa_h"] if s["kind"] in KINDS], key=lambda s: (s["repo"], s["pr_id"], s["path"], s["line"]))
    by = defaultdict(list)
    for s in S["sa_a"]:
        if s["kind"] in KINDS:
            by[s["repo"]].append(s)
    pool = []
    for r, rows in sorted(by.items()):
        rows = sorted(rows, key=lambda s: (s["pr_id"], s["path"], s["line"]))
        pool.extend(rng.sample(rows, min(8, len(rows))))
    ag = sorted(rng.sample(pool, min(len(hum), len(pool))), key=lambda s: (s["repo"], s["pr_id"], s["path"], s["line"]))
    out = []
    for s in hum + ag:
        p = head[s["pr_id"]]
        out.append(dict(id=f"{s['group'][0]}-{s['pr_id']}-{s['line']}-{len(out)}", repo=s["repo"], group=s["group"], agent=s.get("agent"),
                        pr_id=s["pr_id"], number=p.get("number"), head=p["head"], file=s["path"], line=s["line"],
                        kind=s["kind"], coded=bool(s["coded"]), codes=s.get("codes", ""), weight=s["weight"]))
    return out


def run_step(clones, work):
    from supp_detect import detect  # noqa: E402
    os.makedirs(clones, exist_ok=True); os.makedirs(work, exist_ok=True)
    tg = sample()
    json.dump(tg, open(os.path.join(work, "sample.json"), "w"), indent=1)
    print("sample", len(tg), "repos", len({t["repo"] for t in tg}), flush=True)
    status = {}
    byrepo = defaultdict(list)
    for t in tg:
        byrepo[t["repo"]].append(t)
    for repo, ts in sorted(byrepo.items()):
        d = os.path.join(clones, repo.replace("/", "__") + ".git")
        if not os.path.isdir(d):
            subprocess.run(["git", "init", "-q", "--bare", d], env=ENV, check=True)
            git(d, "remote", "add", "origin", f"https://github.com/{repo.replace('__', '/', 1) if '/' not in repo else repo}.git")
        heads = sorted({t["head"] for t in ts})
        for h in heads:
            if git(d, "cat-file", "-e", h + "^{commit}").returncode != 0:
                r = git(d, "fetch", "-q", "--depth=1", "origin", h, timeout=1800)
                if r.returncode != 0:
                    nums = {t["number"] for t in ts if t["head"] == h}
                    for n in nums:
                        git(d, "fetch", "-q", "--depth=1", "origin", f"+refs/pull/{n}/head:refs/pr/{n}", timeout=1800)
        for h in heads:
            snap = os.path.join(work, "snap", repo.replace("/", "__") + "__" + h[:12])
            tree = os.path.join(snap, "tree")
            if git(d, "cat-file", "-e", h + "^{commit}").returncode != 0:
                for t in ts:
                    if t["head"] == h:
                        status[t["id"]] = "fetch_failed"
                continue
            if not os.path.isdir(tree):
                ents = []
                for e in git(d, "ls-tree", "-r", "-z", h).stdout.split("\0"):
                    if not e or "\t" not in e:
                        continue
                    meta, n = e.split("\t", 1); mode, typ, oid = meta.split()
                    if typ == "blob" and mode in ("100644", "100755") and (n.endswith((".py", ".pyi")) or CONF.search(n)) \
                            and ".." not in n.split("/") and not n.startswith("/"):
                        ents.append((oid, n))
                ents = ents[:30000]
                tmp = tree + ".part"
                shutil.rmtree(tmp, ignore_errors=True)
                r = subprocess.run(["git", "-C", d, "cat-file", "--batch"], input="".join(o + "\n" for o, _ in ents).encode(),
                                   capture_output=True, timeout=1800, env=ENV)
                buf, pos = r.stdout, 0
                for oid, n in ents:  # output order = input order: "<oid> blob <size>\n<data>\n"
                    nl = buf.index(b"\n", pos); size = int(buf[pos:nl].split()[2]); pos = nl + 1
                    p = os.path.join(tmp, n); os.makedirs(os.path.dirname(p), exist_ok=True)
                    open(p, "wb").write(buf[pos:pos + size]); pos += size + 1
                os.makedirs(tmp, exist_ok=True); os.rename(tmp, tree)  # atomic: a killed run leaves no partial tree
            mine = []
            for t in ts:
                if t["head"] != h:
                    continue
                p = os.path.join(tree, t["file"])
                try:
                    txt = open(p, encoding="utf-8", errors="replace").read().split("\n")[t["line"] - 1]
                except (OSError, IndexError):
                    status[t["id"]] = "line_missing"; continue
                if not any(s["kind"] == t["kind"] for s in detect(txt)):
                    status[t["id"]] = "line_changed"; continue
                mine.append(dict(id=t["id"], file=t["file"], line=t["line"], kind=t["kind"]))
                status[t["id"]] = "queued"
            if mine:
                json.dump(mine, open(os.path.join(snap, "targets.json"), "w"), indent=1)
        print(repo, len(ts), flush=True)
    json.dump(status, open(os.path.join(work, "status.json"), "w"), indent=1)
    out = os.path.join(work, "out"); os.makedirs(out, exist_ok=True)
    snaps = sorted(os.listdir(os.path.join(work, "snap")))
    for s in snaps:
        sd = os.path.join(work, "snap", s)
        if not os.path.isfile(os.path.join(sd, "targets.json")) or os.path.exists(os.path.join(out, s, "DONE")):
            continue
        od = os.path.join(out, s); os.makedirs(od, exist_ok=True)
        os.chmod(od, 0o777)  # container runs as uid 10001
        stage = os.path.join(work, "stage"); os.makedirs(stage, exist_ok=True)
        link = os.path.join(stage, s)
        if os.path.islink(link):
            os.unlink(link)
        cmd = ["docker", "run", "--rm", "--network", "none", "--read-only", "--tmpfs", "/tmp:size=2g", "--cpus", "2",
               "--memory", "3g", "--user", "10001", "--security-opt", "no-new-privileges",
               "-v", f"{sd}:/snap/{s}:ro", "-v", f"{od}:/out",
               "-v", f"{os.path.join(HERE, 'semantic_in_container.py')}:/opt/p.py:ro", IMAGE, "python", "/opt/p.py"]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
            open(os.path.join(od, "container.log"), "w").write(f"rc {r.returncode}\n{r.stderr[-2000:]}")
        except subprocess.TimeoutExpired:
            open(os.path.join(od, "container.log"), "w").write("timeout\n")
        print("ran", s, flush=True)




ENV_CODES = {"import-not-found", "import-untyped", "import"}
CATS = ("R", "S", "F", "U")


def results(work):
    res = {}
    for d in sorted(os.listdir(os.path.join(work, "out"))):
        for f in os.listdir(os.path.join(work, "out", d)):
            if f.endswith(".json"):
                for r in json.load(open(os.path.join(work, "out", d, f))):
                    res[r["id"]] = dict(r, snap=d)
    return res


def auto_class(t, r):
    if r is None or not r.get("matched") or r.get("rm_diags") is None:
        return "FAIL"
    codes = {x["code"] for x in r["rm_diags"] if x["code"]}
    if not r["rm_diags"]:
        return "NONE"
    if t["kind"] == "type_ignore" and codes and codes <= ENV_CODES:
        return "ENV"
    return "LABEL"


def items(work):
    tg = json.load(open(os.path.join(work, "sample.json")))
    res = results(work)
    rng = random.Random(20261217)
    auto, lab = {}, []
    for t in tg:
        r = res.get(t["id"]); c = auto_class(t, r)
        auto[t["id"]] = c
        if c == "LABEL":
            lab.append((t, r))
    rng.shuffle(lab)
    key, out = {}, []
    for i, (t, r) in enumerate(lab, 1):
        q = f"Q{i:03d}"
        key[q] = t["id"]
        p = os.path.join(work, "snap", r["snap"], "tree", t["file"])
        lines = open(p, encoding="utf-8", errors="replace").read().split("\n")
        lo, hi = max(1, t["line"] - 10), min(len(lines), t["line"] + 10)
        ex = "\n".join(f"{'>>' if n == t['line'] else '  '} {n:5d} | {lines[n - 1][:160]}" for n in range(lo, hi + 1))
        dg = "\n".join(f"   [{x['code']}] {x['msg']}" for x in r["rm_diags"])
        tool = "mypy" if t["kind"] == "type_ignore" else "ruff"
        out.append(f"=== {q}  file: {t['file']}  checker: {tool}\nDiagnostics on the marked line when its suppression comment is removed:\n{dg}\nCode (the marked line still shows the comment):\n{ex}\n")
    open(os.path.join(work, "items.txt"), "w").write("\n".join(out))
    json.dump(key, open(os.path.join(work, "key.json"), "w"), indent=1)
    json.dump(auto, open(os.path.join(work, "auto.json"), "w"), indent=1)
    from collections import Counter
    print(len(out), "items;", Counter((t["group"], t["kind"], auto[t["id"]]) for t in tg))


def read_labels(path):
    L = {}
    for ln in open(path):
        parts = ln.strip().split()
        if len(parts) >= 2 and parts[0].startswith("Q") and parts[1] in CATS:
            L[parts[0]] = parts[1]
    return L


def kappa(a, b, keys):
    n = len(keys)
    po = sum(a[k] == b[k] for k in keys) / n
    pe = sum((sum(a[k] == c for k in keys) / n) * (sum(b[k] == c for k in keys) / n) for c in CATS)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def analyze(work, paper):
    from collections import Counter
    tg = {t["id"]: t for t in json.load(open(os.path.join(work, "sample.json")))}
    key = json.load(open(os.path.join(work, "key.json"))); auto = json.load(open(os.path.join(work, "auto.json")))
    A = read_labels(os.path.join(work, "labels_codex.txt")); B = read_labels(os.path.join(work, "labels_claude.txt"))
    both = sorted(set(A) & set(B) & set(key))
    R = dict(n_sample=len(tg), n_items=len(key), n_both=len(both), missing=sorted(set(key) - set(both)),
             kappa=kappa(A, B, both), agree=sum(A[q] == B[q] for q in both) / len(both))
    R["auto"] = {f"{g}_{k}": dict(Counter(auto[i] for i, t in tg.items() if t["group"] == g and t["kind"] == k))
                 for g in ("agent", "human") for k in KINDS}
    cell = defaultdict(Counter)
    for q in both:
        t = tg[key[q]]
        lab = A[q] if A[q] == B[q] else "D"
        cell[f"{t['group']}_{t['kind']}"][lab] += 1
        cell[f"{t['group']}_{t['kind']}_codex"][A[q]] += 1; cell[f"{t['group']}_{t['kind']}_claude"][B[q]] += 1
    R["cells"] = {k: dict(v) for k, v in sorted(cell.items())}
    sh = lambda g, k, c: cell[f"{g}_{k}"][c] / max(1, sum(cell[f"{g}_{k}"].values()))
    R["Q"] = dict(Q1=all(sh(g, "type_ignore", "R") >= 0.20 for g in ("agent", "human")),
                  Q2=all(sh(g, "noqa", "S") > 0.5 for g in ("agent", "human")),
                  Q3=R["kappa"] >= 0.6, Q4=R["n_items"] < 0.5 * R["n_sample"])
    gen = os.path.join(paper, "generated"); os.makedirs(gen, exist_ok=True)
    json.dump(R, open(os.path.join(gen, "semantic.json"), "w"), indent=1, sort_keys=True)
    M = dict(SeN=R["n_sample"], SeItems=R["n_items"], SeKappa=f"{R['kappa']:.2f}", SeAgree=f"{100 * R['agree']:.0f}")
    for g, tg_ in (("agent", "A"), ("human", "H")):
        for k, tk in (("type_ignore", "TI"), ("noqa", "NQ")):
            c = cell[f"{g}_{k}"]; n = sum(c.values())
            M[f"Se{tk}N{tg_}"] = n
            for lab in ("R", "S", "F", "U", "D"):
                M[f"Se{tk}{lab}{tg_}"] = c[lab]
            au = R["auto"][f"{g}_{k}"]
            M[f"Se{tk}Env{tg_}"] = au.get("ENV", 0); M[f"Se{tk}None{tg_}"] = au.get("NONE", 0); M[f"Se{tk}Fail{tg_}"] = au.get("FAIL", 0)
            M[f"Se{tk}All{tg_}"] = sum(au.values())
    for g, tg_ in (("agent", "A"), ("human", "H")):
        M[f"SeRCodex{tg_}"] = sum(cell[f"{g}_{k}_codex"]["R"] for k in KINDS)
        M[f"SeRClaude{tg_}"] = sum(cell[f"{g}_{k}_claude"]["R"] for k in KINDS)
        M[f"SeN{tg_}"] = sum(sum(cell[f"{g}_{k}"].values()) for k in KINDS)
        for lab in ("R", "S", "F", "U", "D"):
            M[f"Se{lab}{tg_}"] = sum(cell[f"{g}_{k}"][lab] for k in KINDS)
    asy = Counter()
    for q in both:
        t = tg[key[q]]
        if A[q] == "R" and B[q] != "R" and t["repo"] == "marimo-team__marimo":
            asy[t["group"]] += 1
    M["SeRCodexOneRepo"] = asy["human"]
    with open(os.path.join(gen, "numbers_semantic.tex"), "w") as fh:
        fh.write("% generated by run_semantic.py analyze (post hoc round Q)\n")
        for k2 in sorted(M):
            fh.write(f"\\newcommand{{\\{k2}}}{{{M[k2]}}}\n")
    print(json.dumps({k: R[k] for k in ("Q", "kappa", "agree", "n_items", "n_both", "cells", "auto")}, indent=1))


if __name__ == "__main__":
    if MODE == "run":
        run_step(os.path.abspath(sys.argv[3]), os.path.abspath(sys.argv[4]))
    elif MODE == "items":
        items(os.path.abspath(sys.argv[3]))
    else:
        analyze(os.path.abspath(sys.argv[3]), os.path.abspath(sys.argv[4]))
