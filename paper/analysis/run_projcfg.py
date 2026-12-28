"""Post hoc check F (PREDICTIONS-F.md): checkers under each project's own configuration.
Step 1 (sample + fetch + container): python3 -I run_projcfg.py run <study_dir> <clones_dir> <work_dir>
Step 2 (analysis):                   python3 -I run_projcfg.py analyze <study_dir> <work_dir> <paper_dir>
Network: shallow git fetch of recorded PR head commits from github.com (step 1 only). Checkers run offline.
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
    rng = random.Random(20261214)
    by = defaultdict(list)
    for s in S["sa_a"] + S["sa_h"]:
        if s["kind"] in KINDS:
            by[(s["repo"], s["group"])].append(s)
    hum, ag = [], []
    for (r, g), rows in sorted(by.items()):
        rows = sorted(rows, key=lambda s: (s["pr_id"], s["path"], s["line"]))
        pick = rng.sample(rows, min(4, len(rows)))
        (hum if g == "human" else ag).extend(pick)
    ag = rng.sample(ag, min(len(hum), len(ag)))
    out = []
    for s in hum + ag:
        p = head[s["pr_id"]]
        out.append(dict(id=f"{s['group'][0]}-{s['pr_id']}-{s['line']}-{len(out)}", repo=s["repo"], group=s["group"],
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
               "-v", f"{os.path.join(HERE, 'projcfg_in_container.py')}:/opt/p.py:ro", IMAGE, "python", "/opt/p.py"]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
            open(os.path.join(od, "container.log"), "w").write(f"rc {r.returncode}\n{r.stderr[-2000:]}")
        except subprocess.TimeoutExpired:
            open(os.path.join(od, "container.log"), "w").write("timeout\n")
        print("ran", s, flush=True)


def classify(t, r):
    if r is None or not r.get("matched"):
        return "FAIL"
    codes = r.get("rm_codes")
    if codes is None:
        return "FAIL"
    if t["kind"] == "type_ignore" and codes and set(codes) <= {"import-not-found", "import-untyped", "import"}:
        return "ENV"
    if not codes:
        return "NONE"
    if t["coded"] and t["codes"]:
        listed = {c.strip().lower() for c in t["codes"].split(",") if c.strip()}
        return "HIDES" if {c.lower() for c in codes} & listed else "HIDES_OTHER"
    return "HIDES"


def analyze(work, paper):
    tg = json.load(open(os.path.join(work, "sample.json")))
    status = json.load(open(os.path.join(work, "status.json")))
    res = {}
    for s in os.listdir(os.path.join(work, "out")):
        f = os.path.join(work, "out", s, s + ".json")
        if os.path.exists(f):
            for r in json.load(open(f)):
                res[r["id"]] = r
    rows = []
    for t in tg:
        st = status.get(t["id"], "fetch_failed")
        r = res.get(t["id"])
        cls = classify(t, r) if st == "queued" else st.upper()
        rows.append(dict(t, cls=cls, kept_unused=(r or {}).get("kept_unused"), rm_codes=(r or {}).get("rm_codes")))
    gen = os.path.join(paper, "generated"); os.makedirs(gen, exist_ok=True)
    json.dump(rows, open(os.path.join(gen, "projcfg_rows.json"), "w"), indent=1)
    R = {"counts": defaultdict(lambda: defaultdict(int))}
    for x in rows:
        R["counts"][f"{x['group']}|{x['kind']}"][x["cls"]] += 1
    R["counts"] = {k: dict(v) for k, v in R["counts"].items()}
    dec = [x for x in rows if x["cls"] in ("HIDES", "HIDES_OTHER", "NONE")]
    # primary = prediction wording (coded directive: one of the listed codes); "any" counts HIDES_OTHER too
    for tag, hides in (("", lambda x: int(x["cls"] == "HIDES")), ("any_", lambda x: int(x["cls"] in ("HIDES", "HIDES_OTHER")))):
        for kind in KINDS + ("all",):
            sub = [x for x in dec if kind == "all" or x["kind"] == kind]
            A = C.by_repo([x for x in sub if x["group"] == "agent"], hides, lambda x: 1)
            H = C.by_repo([x for x in sub if x["group"] == "human"], hides, lambda x: 1)
            sa = sum(hides(x) for x in sub if x["group"] == "agent"); na = sum(1 for x in sub if x["group"] == "agent")
            sh = sum(hides(x) for x in sub if x["group"] == "human"); nh = sum(1 for x in sub if x["group"] == "human")
            b = C.bootstrap(A, H) if set(A) & set(H) else None
            R[tag + kind] = dict(agent=(sa, na), human=(sh, nh), boot=b and {k: b[k] for k in ("est", "sd", "p", "repos")})
            mm = set(A) & set(H)
            R[tag + kind]["matched_n"] = (int(sum(A[r][1] for r in mm)), int(sum(H[r][1] for r in mm)))
            un = [x for x in rows if (kind == "all" or x["kind"] == kind) and x["kept_unused"] is not None]
            R[tag + kind]["unused"] = {g: (sum(1 for x in un if x["group"] == g and x["kept_unused"]), sum(1 for x in un if x["group"] == g)) for g in ("agent", "human")}
    for kind in KINDS:  # unused when kept, project configuration (descriptive)
        u = [x for x in rows if x["kind"] == kind and x["kept_unused"] is not None]
        A = C.by_repo([x for x in u if x["group"] == "agent"], lambda x: int(x["kept_unused"]), lambda x: 1)
        H = C.by_repo([x for x in u if x["group"] == "human"], lambda x: int(x["kept_unused"]), lambda x: 1)
        b = C.bootstrap(A, H)
        R[kind]["unused_boot"] = b and {k: b[k] for k in ("est", "sd", "p", "repos")}
    gen = os.path.join(paper, "generated"); os.makedirs(gen, exist_ok=True)
    pct = lambda a: f"{100 * a[0] / a[1]:.1f}" if a[1] else "--"
    pp = lambda v: ("$+$" if v >= 0 else "$-$") + f"{abs(100 * v):.1f}"
    cnt = lambda c: sum(n for k, v in R["counts"].items() for cl, n in v.items() if cl == c)
    M = dict(PcN=len(rows), PcRepos=len({x["repo"] for x in rows}), PcHeads=len({(x["repo"], x["head"]) for x in rows}),
             PcFail=cnt("FAIL"), PcEnv=cnt("ENV"),
             PcTIA=pct(R["type_ignore"]["agent"]), PcTIH=pct(R["type_ignore"]["human"]),
             PcNQA=pct(R["noqa"]["agent"]), PcNQH=pct(R["noqa"]["human"]),
             PcTIn=R["type_ignore"]["agent"][1] + R["type_ignore"]["human"][1], PcNQn=R["noqa"]["agent"][1] + R["noqa"]["human"][1],
             PcAllNA=R["all"]["matched_n"][0], PcAllNH=R["all"]["matched_n"][1],
             PcAllEst=pp(R["all"]["boot"]["est"]), PcAllSD=f"{100 * R['all']['boot']['sd']:.1f}", PcAllRepos=R["all"]["boot"]["repos"],
             PcAnyEst=pp(R["any_all"]["boot"]["est"]), PcAnySD=f"{100 * R['any_all']['boot']['sd']:.1f}",
             PcUnNQA=pct(R["noqa"]["unused"]["agent"]), PcUnNQH=pct(R["noqa"]["unused"]["human"]),
             PcUnTIA=pct(R["type_ignore"]["unused"]["agent"]), PcUnTIH=pct(R["type_ignore"]["unused"]["human"]),
             PcUnNQEst=pp(R["noqa"]["unused_boot"]["est"]), PcUnNQSD=f"{100 * R['noqa']['unused_boot']['sd']:.1f}",
             PcUnNQRepos=R["noqa"]["unused_boot"]["repos"])
    open(os.path.join(gen, "numbers_projcfg.tex"), "w").write(
        "% generated by run_projcfg.py analyze (post hoc check F)\n" + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in M.items()))
    json.dump(R, open(os.path.join(gen, "projcfg.json"), "w"), indent=1, default=str)
    print(json.dumps(R, indent=1, default=str))


if MODE == "run":
    run_step(os.path.abspath(sys.argv[3]), os.path.abspath(sys.argv[4]))
else:
    analyze(os.path.abspath(sys.argv[3]), os.path.abspath(sys.argv[4]))
