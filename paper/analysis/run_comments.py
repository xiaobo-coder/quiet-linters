"""Post hoc round P (PREDICTIONS-P.md, hashed first): comment-aware suppression detection on Phase 2.

  run     <study> <clones> <rebase_rows> <work>   rebuild each Phase 2 PR's Python diff (frozen and rebase-robust base)
                                                  and measure suppressions raw and comment-aware (stdlib + git)
  analyze <study> <work> <paper>                  -> <paper>/generated/{comments.json, numbers_comments.tex}

A marker counts in the comment-aware variant only if it lies in a COMMENT token of Python's tokenizer, run on the
whole file at the head (added lines) or base (removed lines). Characters outside comment tokens are masked
(non-space -> 'x') so that the frozen scope rules see the same layout. Files that do not tokenize keep the raw
detection (counted as fallback). Diff parsing, net-key weights, size cap and estimators are those of Phase 2.
"""
import io
import json
import os
import subprocess
import sys
import time
import tokenize
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
MODE = sys.argv[1]
STUDY = os.path.abspath(sys.argv[2])
sys.path.insert(0, os.path.join(STUDY, "code"))
from supp_detect import detect, iter_patch_lines, is_python_path, key_of, SA_KINDS  # noqa: E402

CAP_FILES, CAP_ADDED = 50, 5000
GITC = ["git", "-c", "core.hooksPath=/dev/null", "-c", "credential.helper=", "-c", "protocol.file.allow=never",
        "-c", "core.quotePath=false"]
ENV = None
STATS = Counter()


def git(d, *a, check=True, timeout=3600):
    r = subprocess.run(GITC + list(a), cwd=d, env=ENV, capture_output=True, text=True, errors="replace", timeout=timeout)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(a[:2])}: {r.stderr.strip()[:200]}")
    return r.stdout


def parse_diff(diff):
    """Same parsing as code/phase2_run.py parse_diff (copied from run_rebase.py)."""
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
        out[path] = dict(status=f["status"], old=f["old"], new=f["new"], added=add, removed=rem)
    return out


def comment_masks(d, rev, path):
    """{lineno: masked line} for lines holding a comment token, or None if the file does not tokenize."""
    try:
        text = git(d, "cat-file", "blob", f"{rev}:{path}", timeout=600)
    except Exception:  # noqa: BLE001
        return None
    lines = text.splitlines(True)
    spans = defaultdict(list)
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.COMMENT and tok.start[0] == tok.end[0]:
                spans[tok.start[0]].append((tok.start[1], tok.end[1]))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return None
    out = {}
    for ln in range(1, len(lines) + 1):
        src = lines[ln - 1].rstrip("\r\n")
        sp = spans.get(ln, [])
        out[ln] = (src, "".join(ch if any(a <= i < b for a, b in sp) or ch.isspace() else "x" for i, ch in enumerate(src)))
    return out


def measure(d, files, base, head, aware):
    keys = defaultdict(lambda: [[], []]); meta = {}
    cache = {}

    def lines_for(side, path, ln, t):
        dets = detect(t)
        if not aware or not dets:
            return dets
        rev = head if side == 0 else base
        if (rev, path) not in cache:
            cache[(rev, path)] = comment_masks(d, rev, path)
            STATS["files"] += 1; STATS["fallback"] += cache[(rev, path)] is None
        m = cache[(rev, path)]
        if m is None:
            return dets
        src, masked = m.get(ln, (None, None))
        if src is None or src.rstrip() != t.rstrip("\r\n").rstrip():
            STATS["line_mismatch"] += 1
            return dets
        kept = detect(masked)
        STATS["dropped"] += max(0, len(dets) - len(kept))
        return kept
    for path, f in files.items():
        for ln, t in f["added"]:
            for sp in lines_for(0, f["new"] or path, ln, t):
                k = key_of(path, sp); keys[k][0].append(ln); meta[k] = sp
        for ln, t in f["removed"]:
            for sp in lines_for(1, f["old"] or path, ln, t):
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


def run(clones, rebase_rows, work):
    global ENV
    home = os.path.join(work, "_home"); os.makedirs(home, exist_ok=True)
    ENV = dict(PATH="/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin", HOME=home, GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL="/dev/null", GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="/bin/false", LC_ALL="C")
    src = {}
    for x in open(rebase_rows):
        r = json.loads(x)
        src.setdefault(r["pr_id"], r)  # first complete record, as in round N
    outp = os.path.join(work, "rows.jsonl")
    done = {json.loads(x)["pr_id"] for x in open(outp)} if os.path.exists(outp) else set()
    out = open(outp, "a")
    byrepo = defaultdict(list)
    for r in src.values():
        if r.get("base") and r.get("head") and r["pr_id"] not in done:
            byrepo[r["repo"]].append(r)
    for repo in sorted(byrepo):
        t0 = time.time(); d = os.path.join(clones, repo)
        for r in byrepo[repo]:
            rec = dict(pr_id=r["pr_id"], repo=repo, group=r["group"], role=r["role"], agent=r["agent"])
            for tag, b in (("frozen", r["frozen_base"]), ("rebased", r["base"])):
                try:
                    files = parse_diff(git(d, "diff", "-M", "--unified=0", "--no-color", "--no-ext-diff", b, r["head"],
                                           "--", "*.py", "*.pyi"))
                    for aware in (False, True):
                        m = measure(d, files, b, r["head"], aware)
                        m["status"] = "excluded_size" if (m["n_py_files"] > CAP_FILES or m["py_added_lines"] > CAP_ADDED) else "done"
                        rec[f"{tag}_{'aware' if aware else 'raw'}"] = m
                except Exception as e:  # noqa: BLE001
                    rec[f"{tag}_error"] = str(e)[:200]
            out.write(json.dumps(rec) + "\n")
        out.flush()
        print(repo, len(byrepo[repo]), f"{time.time() - t0:.0f}s", dict(STATS), flush=True)
    json.dump(dict(STATS), open(os.path.join(work, f"stats-{int(time.time())}.json"), "w"))
    print("done", flush=True)


def analyze(work, paper):
    import common as C
    repos, prs, sups, stratum = C.load_phase2(STUDY)
    S = C.confirmatory_sets(prs, sups, stratum)
    H = S["H"]
    rows = {}
    import gzip
    rp = os.path.join(work, "rows.jsonl")
    for x in (open(rp) if os.path.exists(rp) else gzip.open(rp + ".gz", "rt")):
        r = json.loads(x); rows.setdefault(r["pr_id"], r)
    adds = lambda p: int(p.get("added_sa", 0) > 0)

    def con(A, Hh, num, den):
        b = C.bootstrap(C.by_repo(A, num, den), C.by_repo(Hh, num, den))
        b["clear"] = abs(b["est"]) > 2 * b["sd"]
        return b
    R = dict(frozen_H1=C.bootstrap(C.by_repo(S["a1"], adds, lambda p: 1), C.by_repo(S["h1"], adds, lambda p: 1))["est"],
             frozen_H2a=C.bootstrap(C.by_repo(S["sa_a"] if "sa_a" in S else [], lambda s: s["weight"] * s["broad"], lambda s: s["weight"]),
                                    C.by_repo(S["sa_h"] if "sa_h" in S else [], lambda s: s["weight"] * s["broad"], lambda s: s["weight"]))["est"]
             if "sa_a" in S else None)
    for tag in ("frozen", "rebased"):
        for var in ("raw", "aware"):
            key = f"{tag}_{var}"
            done = [dict(r[key], repo=r["repo"], group=r["group"], role=r["role"], pr_id=r["pr_id"]) for r in rows.values()
                    if key in r and r[key]["status"] == "done" and r["repo"] in H]
            a1 = [p for p in done if p["group"] == "agent" and p["role"] in ("agent_any", "agent_both")]
            h1 = [p for p in done if p["group"] == "human"]
            sa_a = [dict(u, repo=p["repo"]) for p in done if p["group"] == "agent" and p["role"] in ("agent_supp", "agent_both") for u in p["units"]]
            sa_h = [dict(u, repo=p["repo"]) for p in h1 for u in p["units"]]
            R[key] = dict(H1=con(a1, h1, adds, lambda p: 1),
                          H2a=con(sa_a, sa_h, lambda s: s["weight"] * s["broad"], lambda s: s["weight"]),
                          units_a=round(sum(u["weight"] for u in sa_a), 2), units_h=round(sum(u["weight"] for u in sa_h), 2),
                          units_a1=round(sum(p["added_sa"] for p in a1), 2), n_a1=len(a1), n_h1=len(h1),
                          adds_a1=sum(adds(p) for p in a1), adds_h1=sum(adds(p) for p in h1))
    st = Counter()
    for f in os.listdir(work):
        if f.startswith("stats-"):
            st.update(json.load(open(os.path.join(work, f))))
    R["stats"] = dict(st)
    # PRs whose H1 outcome flips (frozen base, done in both variants)
    flips = Counter()
    for r in rows.values():
        if "frozen_raw" in r and "frozen_aware" in r and r["frozen_raw"]["status"] == "done" and r["repo"] in H:
            if adds(r["frozen_raw"]) != adds(r["frozen_aware"]):
                flips[r["group"]] += 1
    R["flips"] = dict(flips)
    fr, fa, rr, ra = (R[k] for k in ("frozen_raw", "frozen_aware", "rebased_raw", "rebased_aware"))
    drop = lambda raw, aw, g: 1 - aw[f"units_{g}"] / raw[f"units_{g}"]
    R["P"] = dict(P1=abs(fr["H1"]["est"] - R["frozen_H1"]) < 0.001,
                  P2=all(drop(fr, fa, g) < 0.03 for g in ("a", "h")),
                  P3=all(abs(aw["H1"]["est"] - raw["H1"]["est"]) < 0.005 and aw["H1"]["clear"] and aw["H1"]["est"] > 0 for raw, aw in ((fr, fa), (rr, ra))),
                  P4=all(aw["H2a"]["est"] < 0 and aw["H2a"]["clear"] for aw in (fa, ra)),
                  P5=st["fallback"] / max(1, st["files"]) < 0.05)
    R["drop"] = {g: drop(fr, fa, g) for g in ("a", "h")}
    gen = os.path.join(paper, "generated"); os.makedirs(gen, exist_ok=True)
    json.dump(R, open(os.path.join(gen, "comments.json"), "w"), indent=1, sort_keys=True, default=str)
    pp = lambda x: ("$+$" if x >= 0 else "$-$") + f"{abs(100 * x):.1f}"
    M = dict(CmDropA=f"{100 * R['drop']['a']:.1f}", CmDropH=f"{100 * R['drop']['h']:.1f}",
             CmFlipA=flips["agent"], CmFlipH=flips["human"],
             CmFallback=f"{100 * st['fallback'] / max(1, st['files']):.1f}", CmFallbackN=st["fallback"])
    for key, tag in (("frozen_aware", "F"), ("rebased_aware", "R")):
        M[f"Cm{tag}OneEst"] = pp(R[key]["H1"]["est"]); M[f"Cm{tag}OneSD"] = f"{100 * R[key]['H1']['sd']:.1f}"
        M[f"Cm{tag}TwoEst"] = pp(R[key]["H2a"]["est"]); M[f"Cm{tag}TwoSD"] = f"{100 * R[key]['H2a']['sd']:.1f}"
    with open(os.path.join(gen, "numbers_comments.tex"), "w") as fh:
        fh.write("% generated by run_comments.py analyze (post hoc round P)\n")
        for k2 in sorted(M):
            fh.write(f"\\newcommand{{\\{k2}}}{{{M[k2]}}}\n")
    print(json.dumps({k: R[k] for k in ("P", "drop", "flips", "stats", "frozen_H1", "frozen_H2a")}, indent=1, default=str))
    for k in ("frozen_raw", "frozen_aware", "rebased_raw", "rebased_aware"):
        print(k, {h: (round(100 * R[k][h]["est"], 2), round(100 * R[k][h]["sd"], 2), R[k][h]["clear"]) for h in ("H1", "H2a")},
              {x: R[k][x] for x in ("units_a", "units_h", "n_a1", "n_h1", "adds_a1", "adds_h1")})


if MODE == "run":
    run(os.path.abspath(sys.argv[3]), os.path.abspath(sys.argv[4]), os.path.abspath(sys.argv[5]))
else:
    analyze(os.path.abspath(sys.argv[3]), os.path.abspath(sys.argv[4]))
