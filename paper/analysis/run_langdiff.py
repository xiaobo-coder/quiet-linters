"""Post hoc round L (PREDICTIONS-L.md, hashed before any fetch): agent vs human suppressions in TypeScript, Go and Rust
repositories, both groups measured from git like Phase 2.

  select  <study> <work>                   (mining venv with duckdb) -> <work>/sample.json
  run     <work> <clones> [k n]            (stdlib + git; shard k of n by crc32 of the repository) -> <work>/rows-k-of-n.jsonl
  rebase  <work> <clones> [k n]            recompute each row with the rebase-robust base of round N (rebase_base.py)
                                           -> <work>/rebased-k-of-n.jsonl
  analyze <study> <work> <paper> [prefix]  (stdlib) -> <paper>/generated/{langdiff.json, numbers_langdiff.tex};
                                           prefix "rebased-" (main, see PREDICTIONS-L.note) or "rows-" (planned base)

Fetch: refs/pull/N/head and the default branch over HTTPS from github.com (partial fetch, no API, no credentials,
global and system git config disabled, hooks off); repository content is data and is never executed.
"""
import hashlib
import json
import os
import random
import subprocess
import sys
import time
import zlib
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from supp_detect_ml import LANG_EXT, detect_ml, key_of, lang_of  # noqa: E402

MODE = sys.argv[1]
LANGS = {"TypeScript": "ts", "Go": "go", "Rust": "rust"}
PER_GROUP = 30
CAP_FILES, CAP_ADDED = 50, 5000
WINDOW = ("2025-01-01", "2025-06-28T23:59:59Z")


def select(study, work):
    import re
    import duckdb
    v3 = os.path.join(study, "data/aidev/3ca0045773097b138b064550dfd6e72229f40bee")
    v5 = os.path.join(study, "data/aidev/b37f9fd1613cfec55886105bb76721918d015dc7")
    bots = {"dependabot", "renovate", "pre-commit-ci", "github-actions", "copilot", "devin-ai-integration", "google-labs-jules"}
    sig = re.compile(r"co-authored-by:\s*claude|generated with \[?claude code|codex|cursor", re.IGNORECASE)
    hkey = lambda i: hashlib.sha256(str(i).encode()).hexdigest()
    c = duckdb.connect()
    repos = {u: (n, LANGS[l]) for u, n, l in c.execute(f"select url, full_name, language from '{v5}/repository.parquet'").fetchall()
             if l in LANGS}
    agent_urls = set(r[0] for r in c.execute(f"select html_url from '{v5}/pull_request.parquet'").fetchall())
    hum = defaultdict(list)
    for hid, number, user, body, ru, hu, created, merged in c.execute(
            f"select id, number, user, coalesce(body,''), repo_url, html_url, created_at, merged_at from '{v3}/human_pull_request.parquet'").fetchall():
        if ru not in repos:
            continue
        u = (user or "").lower()
        if u.endswith("[bot]") or u in bots or sig.search(body) or hu in agent_urls:
            continue
        hum[ru].append(dict(pr_id=hid, number=number, created_at=created, merged=int(merged is not None), group="human", agent="Human"))
    ag = defaultdict(list)
    for pid, number, agent, ru, created, merged in c.execute(
            f"select id, number, agent, repo_url, created_at, merged_at from '{v5}/pull_request.parquet'").fetchall():
        if ru in hum:
            ag[ru].append(dict(pr_id=pid, number=number, created_at=created, merged=int(merged is not None), group="agent", agent=agent))
    sample = []
    for ru in sorted(hum, key=lambda u: repos[u][0]):
        if not ag.get(ru):
            continue
        prs = sorted(hum[ru], key=lambda p: hkey(p["pr_id"]))[:PER_GROUP] + sorted(ag[ru], key=lambda p: hkey(p["pr_id"]))[:PER_GROUP]
        sample.append(dict(repo=repos[ru][0], lang=repos[ru][1], prs=prs))
    os.makedirs(work, exist_ok=True)
    json.dump(sample, open(os.path.join(work, "sample.json"), "x"), indent=1, default=str)
    print({l: (sum(1 for s in sample if s["lang"] == l), sum(len([p for p in s["prs"] if p["group"] == g]) for s in sample if s["lang"] == l))
           for l in LANGS.values() for g in ("human",)}, len(sample))


ENV = None
GITC = ["git", "-c", "core.hooksPath=/dev/null", "-c", "credential.helper=", "-c", "protocol.file.allow=never",
        "-c", "core.quotePath=false", "-c", "fetch.prune=false"]


def git(d, *a, timeout=1800, check=True):
    r = subprocess.run(GITC + list(a), cwd=d, env=ENV, capture_output=True, text=True, errors="replace", timeout=timeout)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(a[:2])}: {r.stderr.strip()[:200]}")
    return r.stdout


def parse(diff, lang):
    """-> {path: dict(old=old_path, added=[text], removed=[text])} for files of the language."""
    files = {}; cur = None; old = None
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            cur = None; old = None; continue
        if line.startswith("--- "):
            old = None if line[4:] == "/dev/null" else line[6:]; continue
        if line.startswith("+++ "):
            new = None if line[4:] == "/dev/null" else line[6:]
            path = new or old
            cur = files.setdefault(path, dict(old=old, added=[], removed=[])) if lang_of(path) == lang else None
            continue
        if cur is None or line.startswith("@@") or line.startswith("\\"):
            continue
        if line[:1] == "+":
            cur["added"].append(line[1:])
        elif line[:1] == "-":
            cur["removed"].append(line[1:])
    return files


def measure(files, lang):
    keys = defaultdict(lambda: [0, 0]); meta = {}
    added = 0
    for path, f in files.items():
        added += sum(1 for t in f["added"] if t.strip())
        for t in f["added"]:
            for sp in detect_ml(t, lang):
                k = key_of(path, sp); keys[k][0] += 1; meta[k] = sp
        for t in f["removed"]:
            for sp in detect_ml(t, lang):
                k = key_of(f["old"] or path, sp); keys[k][1] += 1; meta[k] = sp
    out = dict(n_files=len(files), added_lines=added, added_sa=0, removed_sa=0, added_blanket=0, added_strict=0,
               added_kinds={})
    kinds = Counter()
    for k, (a, r) in keys.items():
        net = a - r; sp = meta[k]
        if net > 0:
            out["added_sa"] += net; out["added_blanket"] += net * (not sp["coded"]); out["added_strict"] += net * sp["strict"]
            kinds[sp["kind"]] += net
        elif net < 0:
            out["removed_sa"] += -net
    out["added_kinds"] = dict(kinds)
    return out


def run(work, clones, k=0, n=1):
    global ENV
    home = os.path.join(clones, "_home"); os.makedirs(home, exist_ok=True)
    ENV = dict(PATH="/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin", HOME=home, GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL="/dev/null", GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="/bin/false", LC_ALL="C")
    sample = json.load(open(os.path.join(work, "sample.json")))
    mine = [s for s in sample if zlib.crc32(s["repo"].encode()) % n == k]
    outp = os.path.join(work, f"rows-{k}-of-{n}.jsonl")
    done = set()
    if os.path.exists(outp):
        done = {json.loads(x)["pr_id"] for x in open(outp)}
    out = open(outp, "a")
    print("shard", k, n, len(mine), "repos", flush=True)
    for s in mine:
        todo = [p for p in s["prs"] if p["pr_id"] not in done]
        if not todo:
            continue
        t0 = time.time(); full = s["repo"]; d = os.path.join(clones, full.replace("/", "__"))
        recs = []
        try:
            if not os.path.isdir(os.path.join(d, ".git")):
                os.makedirs(d, exist_ok=True); git(d, "init", "-q")
                git(d, "remote", "add", "origin", f"https://github.com/{full}.git")
            hl = git(d, "ls-remote", "--symref", "origin", "HEAD", timeout=120).split("\n")[0]
            default = hl.split("refs/heads/")[1].split("\t")[0]
            specs = [f"+refs/heads/{default}:refs/remotes/origin/{default}"] + [f"+refs/pull/{p['number']}/head:refs/pr/{p['number']}" for p in todo]
            for i in range(0, len(specs), 40):
                r = subprocess.run(GITC + ["fetch", "-q", "--filter=tree:0", "origin"] + specs[i:i + 40], cwd=d, env=ENV,
                                   capture_output=True, text=True, timeout=3600)
                if r.returncode != 0:
                    for sp in specs[i:i + 40]:
                        subprocess.run(GITC + ["fetch", "-q", "--filter=tree:0", "origin", sp], cwd=d, env=ENV,
                                       capture_output=True, text=True, timeout=3600)
            plan = []
            for p in todo:
                rec = dict(p, repo=full, lang=s["lang"])
                head = git(d, "rev-parse", "-q", "--verify", f"refs/pr/{p['number']}^{{commit}}", check=False).strip()
                if not head:
                    rec["status"] = "head_ref_missing"; recs.append(rec); continue
                at = git(d, "rev-list", "-1", "--first-parent", f"--before={p['created_at']}", f"refs/remotes/origin/{default}", check=False).strip()
                base = git(d, "merge-base", at, head, check=False).strip() if at else ""
                if not base or base == head:
                    rec["status"] = "base_unresolved"; recs.append(rec); continue
                rec.update(base=base, head=head); plan.append(rec)
            shas = sorted({x for r in plan for x in (r["base"], r["head"])})
            for i in range(0, len(shas), 40):
                git(d, "fetch", "-q", "--refetch", "--depth=1", "--filter=blob:none", "origin", *shas[i:i + 40], timeout=3600, check=False)
            pats = [f"*{e}" for e in LANG_EXT[s["lang"]]]
            for rec in plan:
                try:
                    diff = git(d, "diff", "-M", "--unified=0", "--no-color", "--no-ext-diff", rec["base"], rec["head"], "--", *pats, timeout=3600)
                    m = measure(parse(diff, s["lang"]), s["lang"])
                    rec.update(m)
                    rec["status"] = "capped" if (m["n_files"] > CAP_FILES or m["added_lines"] > CAP_ADDED) else "done"
                except Exception as e:  # noqa: BLE001
                    rec["status"] = "error"; rec["error"] = str(e)[:200]
                recs.append(rec)
        except Exception as e:  # noqa: BLE001
            for p in todo:
                if not any(r["pr_id"] == p["pr_id"] for r in recs):
                    recs.append(dict(p, repo=full, lang=s["lang"], status="repo_error", error=str(e)[:200]))
        for r in recs:
            out.write(json.dumps(r, default=str) + "\n")
        out.flush()
        print(full, s["lang"], len(recs), Counter(r["status"] for r in recs).most_common(), f"{time.time() - t0:.0f}s", flush=True)
    print("shard done", flush=True)


def rebase(work, clones, k=0, n=1):
    global ENV
    from rebase_base import corrected_base
    home = os.path.join(clones, "_home"); os.makedirs(home, exist_ok=True)
    ENV = dict(PATH="/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin", HOME=home, GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL="/dev/null", GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="/bin/false", LC_ALL="C")
    rows = []
    for f in sorted(os.listdir(work)):
        if f.startswith("rows-") and f.endswith(".jsonl"):
            rows += [json.loads(x) for x in open(os.path.join(work, f))]
    byrepo = defaultdict(list)
    for r in rows:
        if zlib.crc32(r["repo"].encode()) % n == k:
            byrepo[r["repo"]].append(r)
    outp = os.path.join(work, f"rebased-{k}-of-{n}.jsonl")
    done = {json.loads(x)["pr_id"] for x in open(outp)} if os.path.exists(outp) else set()
    out = open(outp, "a")
    for repo in sorted(byrepo):
        todo = [r for r in byrepo[repo] if r["pr_id"] not in done]
        if not todo:
            continue
        t0 = time.time(); d = os.path.join(clones, repo.replace("/", "__"))
        sh = os.path.join(d, ".git", "shallow")
        if os.path.exists(sh):
            os.replace(sh, sh + ".run")
        tips = [x for x in git(d, "for-each-ref", "--format=%(refname)", "refs/remotes/origin", check=False).split()]
        recs = []
        for r in todo:
            r = dict(r)
            if not r.get("base") or not tips:
                recs.append(r); continue
            r["frozen_base"] = r["base"]
            b, how = corrected_base(git, d, r["head"], tips[0], r["base"])
            r["base"] = b; r["method"] = how
            recs.append(r)
        new = sorted({r["base"] for r in recs if r.get("method") and r["base"] != r["frozen_base"]})
        for i in range(0, len(new), 40):
            git(d, "fetch", "-q", "--refetch", "--depth=1", "--filter=blob:none", "origin", *new[i:i + 40], timeout=3600, check=False)
        if os.path.exists(sh):
            os.replace(sh, sh + f".{int(time.time())}")
        pats = [f"*{e}" for e in LANG_EXT[todo[0]["lang"]]]
        for r in recs:
            if not r.get("method") or r["base"] == r["frozen_base"]:
                continue
            try:
                diff = git(d, "diff", "-M", "--unified=0", "--no-color", "--no-ext-diff", r["base"], r["head"], "--", *pats, timeout=3600)
                m = measure(parse(diff, r["lang"]), r["lang"]); r.update(m)
                r["status"] = "capped" if (m["n_files"] > CAP_FILES or m["added_lines"] > CAP_ADDED) else "done"
            except Exception as e:  # noqa: BLE001
                r["status"] = "error"; r["error"] = str(e)[:200]
        for r in recs:
            out.write(json.dumps(r, default=str) + "\n")
        out.flush()
        print(repo, len(recs), Counter(r.get("method") for r in recs).most_common(), f"{time.time() - t0:.0f}s", flush=True)
    print("shard done", flush=True)


# ---------------------------------------------------------------- analysis
def analyze(study, work, paper, prefix="rebased-"):
    import common as C
    rows = []
    for f in sorted(os.listdir(work)):
        if f.startswith(prefix) and f.endswith(".jsonl"):
            rows += [json.loads(x) for x in open(os.path.join(work, f))]
    seen = set(); uniq = []
    for r in rows:
        if r["pr_id"] not in seen:
            seen.add(r["pr_id"]); uniq.append(r)
    rows = uniq
    R = dict(status={l: {g: dict(Counter(r["status"] for r in rows if r["lang"] == l and r["group"] == g)) for g in ("agent", "human")}
                     for l in LANGS.values()})
    units = [r for r in rows if r["status"] == "done" and r.get("added_lines", 0) > 0]

    def boot(stat, us):
        pt = stat(us)
        rng = random.Random(C.SEED); bs = []
        for _ in range(C.B):
            v = stat([us[rng.randrange(len(us))] for _ in us])
            if v is not None:
                bs.append(v)
        mu = sum(bs) / len(bs); sd = (sum((x - mu) ** 2 for x in bs) / (len(bs) - 1)) ** 0.5
        return dict(est=pt, sd=sd, clear=abs(pt) > 2 * sd, repos=len(us))

    def contrast(sel, num, den):
        """pooled agent - human over repositories with both groups; num/den per PR."""
        g = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
        for r in sel:
            t = g[r["repo"]]; i = 0 if r["group"] == "agent" else 2
            t[i] += num(r); t[i + 1] += den(r)
        us = [t for t in g.values() if t[1] > 0 and t[3] > 0]
        if len(us) < 2:
            return None

        def st(u):
            a1 = sum(t[0] for t in u); a2 = sum(t[1] for t in u); h1 = sum(t[2] for t in u); h2 = sum(t[3] for t in u)
            return a1 / a2 - h1 / h2 if a2 and h2 else None
        res = boot(st, us)
        res.update(a=sum(t[0] for t in us) / sum(t[1] for t in us), h=sum(t[2] for t in us) / sum(t[3] for t in us),
                   na=sum(t[1] for t in us), nh=sum(t[3] for t in us))
        return res

    def mh(sel):
        cuts = {}
        for l in LANGS.values():
            xs = sorted(r["added_lines"] for r in sel if r["lang"] == l)
            if xs:
                cuts[l] = [xs[int(len(xs) * q / 5)] for q in (1, 2, 3, 4)]
        q = lambda r: sum(r["added_lines"] > c for c in cuts[r["lang"]])
        cells = defaultdict(lambda: [0, 0, 0, 0])
        for r in sel:
            t = cells[(r["repo"], q(r))]; i = 0 if r["group"] == "agent" else 2
            t[i] += r["added_sa"] > 0; t[i + 1] += 1
        byrepo = defaultdict(list)
        for (repo, _), t in cells.items():
            if t[1] and t[3]:
                byrepo[repo].append(t)
        us = list(byrepo.values())
        if len(us) < 2:
            return None

        def st(u):
            num = den = 0.0
            for cs in u:
                for a, na, h, nh in cs:
                    w = na * nh / (na + nh); num += w * (a / na - h / nh); den += w
            return num / den if den else None
        res = boot(st, us); res["cells"] = sum(len(c) for c in us)
        return res

    any_ = lambda r: int(r["added_sa"] > 0)
    one = lambda r: 1
    for name, sel in [("ts", [r for r in units if r["lang"] == "ts"]), ("gorust", [r for r in units if r["lang"] in ("go", "rust")]),
                      ("go", [r for r in units if r["lang"] == "go"]), ("rust", [r for r in units if r["lang"] == "rust"])]:
        R[name] = dict(
            share=contrast(sel, any_, one),
            kloc=contrast(sel, lambda r: r["added_sa"], lambda r: r["added_lines"] / 1000),
            blanket=contrast(sel, lambda r: r["added_blanket"], lambda r: r["added_sa"]),
            mh=mh(sel),
            share_window=contrast([r for r in sel if WINDOW[0] <= r["created_at"][:10] <= WINDOW[1][:10]], any_, one),
            share_merged=contrast([r for r in sel if r["merged"]], any_, one),
            prs={g: sum(1 for r in sel if r["group"] == g) for g in ("agent", "human")},
            repos=len({r["repo"] for r in sel}))
    ts = [r for r in units if r["lang"] == "ts"]
    R["ts"]["strict"] = contrast(ts, lambda r: r["added_kinds"].get("ts_expect_error", 0),
                                 lambda r: r["added_kinds"].get("ts_expect_error", 0) + r["added_kinds"].get("ts_ignore", 0))
    T = R["ts"]
    R["L"] = dict(
        L1=bool(T["share"] and T["share"]["est"] > 0),
        L2=bool(T["mh"] and not T["mh"]["clear"]),
        L3=bool(T["kloc"] and not T["kloc"]["clear"]),
        L4=bool(T["blanket"] and T["blanket"]["est"] < 0),
        L5=bool(T["strict"] and T["strict"]["est"] > 0),
        L6=bool(R["gorust"]["kloc"] and not R["gorust"]["kloc"]["clear"]))
    # validation: agent PRs against the AIDev patches (round K miner output, complete patches only)
    import csv
    import gzip
    mlf = os.path.join(paper, "posthoc", "multilang", "pr_level_ml.csv.gz")
    if os.path.exists(mlf):
        ml = {r["pr_id"]: r for r in csv.DictReader(gzip.open(mlf, "rt")) if r["patch_incomplete"] == "0"}
        planned = {}
        for f in sorted(os.listdir(work)):
            if f.startswith("rows-") and f.endswith(".jsonl"):
                for x in open(os.path.join(work, f)):
                    r = json.loads(x); planned.setdefault(r["pr_id"], r)
        v = dict(n=0, adds_new=0, adds_old=0, lines_new=0, lines_old=0)
        for r in rows:
            q = ml.get(str(r["pr_id"])); o = planned.get(r["pr_id"])
            if r["group"] != "agent" or not q or "added_lines" not in r or not o or "added_lines" not in o:
                continue
            pa = int(q["added_sa"]) > 0; pl = int(q["added_lines"])
            v["n"] += 1; v["adds_new"] += (r["added_sa"] > 0) == pa; v["adds_old"] += (o["added_sa"] > 0) == pa
            if pl:
                v["lines_new"] += 0.9 <= r["added_lines"] / pl <= 1.1; v["lines_old"] += 0.9 <= o["added_lines"] / pl <= 1.1
        R["validation"] = v
    gen = os.path.join(paper, "generated"); os.makedirs(gen, exist_ok=True)
    json.dump(R, open(os.path.join(gen, "langdiff.json"), "w"), indent=1, sort_keys=True)
    M = {}
    pp = lambda x: ("$+$" if x >= 0 else "$-$") + f"{abs(100 * x):.1f}"
    f1 = lambda x: f"{100 * x:.1f}"
    for nm, tag in [("ts", "Ts"), ("gorust", "Gr")]:
        X = R[nm]
        th = lambda v: f"{v:,}".replace(",", "{,}")
        M[f"Ld{tag}PrsA"] = th(X["prs"]["agent"]); M[f"Ld{tag}PrsH"] = th(X["prs"]["human"]); M[f"Ld{tag}Repos"] = X["repos"]
        for key, kt in [("share", "Share"), ("blanket", "Blanket"), ("share_window", "Win"), ("share_merged", "Merged"),
                        ("mh", "Mh")] + ([("strict", "Strict")] if nm == "ts" else []):
            c = X.get(key)
            if not c:
                continue
            M[f"Ld{tag}{kt}Est"] = pp(c["est"]); M[f"Ld{tag}{kt}SD"] = f1(c["sd"]); M[f"Ld{tag}{kt}Rp"] = c["repos"]
            if "a" in c:
                M[f"Ld{tag}{kt}A"] = f1(c["a"]); M[f"Ld{tag}{kt}H"] = f1(c["h"])
        c = X["kloc"]
        if c:
            M[f"Ld{tag}KlocA"] = f"{c['a']:.2f}"; M[f"Ld{tag}KlocH"] = f"{c['h']:.2f}"
            M[f"Ld{tag}KlocEst"] = ("$+$" if c["est"] >= 0 else "$-$") + f"{abs(c['est']):.2f}"; M[f"Ld{tag}KlocSD"] = f"{c['sd']:.2f}"
            M[f"Ld{tag}KlocRp"] = c["repos"]
    if "validation" in R and R["validation"]["n"]:
        v = R["validation"]
        for kk in ("adds_new", "adds_old", "lines_new", "lines_old"):
            M["LdVal" + kk.title().replace("_", "")] = f"{100 * v[kk] / v['n']:.1f}"
        M["LdValN"] = f"{v['n']:,}".replace(",", "{,}")
    with open(os.path.join(gen, "numbers_langdiff.tex"), "w") as fh:
        fh.write("% generated by run_langdiff.py analyze (post hoc round L)\n")
        for k2 in sorted(M):
            fh.write(f"\\newcommand{{\\{k2}}}{{{M[k2]}}}\n")
    print(json.dumps(R["L"]), json.dumps({k: R[k] for k in ("ts", "gorust")}, indent=1, default=str)[:4000])


if MODE == "select":
    select(os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3]))
elif MODE == "rebase":
    k, n = (int(sys.argv[4]), int(sys.argv[5])) if len(sys.argv) > 5 else (0, 1)
    rebase(os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3]), k, n)
elif MODE == "run":
    k, n = (int(sys.argv[4]), int(sys.argv[5])) if len(sys.argv) > 5 else (0, 1)
    run(os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3]), k, n)
else:
    analyze(os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3]), os.path.abspath(sys.argv[4]),
            sys.argv[5] if len(sys.argv) > 5 else "rebased-")
