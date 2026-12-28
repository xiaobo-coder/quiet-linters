"""Post hoc round O (PREDICTIONS-O.md, hashed first): detector recall and net counting in the Phase 2 diffs.

  sample  <study> <clones> <work>     diffs of stratum-H H1 PRs with the round N base (paper/posthoc/rebase/), on the
                                      copied clones -> <work>/{items.txt, key.json, gross.json, prompt.txt}
  analyze <study> <work> <paper>      reads <work>/labels_codex.txt -> <paper>/generated/{recall.json, numbers_recall.tex}
"""
import json
import os
import random
import re
import subprocess
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
MODE = sys.argv[1]
STUDY = os.path.abspath(sys.argv[2])
sys.path.insert(0, os.path.join(STUDY, "code"))
from supp_detect import detect, iter_patch_lines, is_python_path, SA_KINDS  # noqa: E402

PAPER_POSTHOC = os.path.join(os.path.dirname(HERE), "posthoc")
KW = re.compile(r"noqa|ignore|disable|enable|pylint|mypy|pyright|pyre|type:|nosec|bandit|flake8|ruff|skip|suppress|lint|pragma", re.I)
GITC = ["git", "-c", "core.hooksPath=/dev/null", "-c", "credential.helper=", "-c", "protocol.file.allow=never", "-c", "core.quotePath=false"]


def h1_rows():
    rows = {}
    for x in open(os.path.join(PAPER_POSTHOC, "rebase", "rows-0-of-1.jsonl")):
        r = json.loads(x); rows[r["pr_id"]] = r
    H = set()
    for d in os.listdir(os.path.join(STUDY, "outputs/phase2/full1/repos")):
        f = os.path.join(STUDY, "outputs/phase2/full1/repos", d, "repo.json")
        if os.path.exists(f) and json.load(open(f))["stratum"] == "H":
            H.add(d)
    return [r for r in rows.values() if r.get("status") == "done" and r["repo"] in H and
            (r["group"] == "human" or r["role"] in ("agent_any", "agent_both"))]


def added_lines(d, base, head):
    out = subprocess.run(GITC + ["diff", "-M", "--unified=0", "--no-color", "--no-ext-diff", base, head, "--", "*.py", "*.pyi"],
                         cwd=d, capture_output=True, text=True, errors="replace", timeout=3600).stdout
    lines = []; cur = None; buf = []
    def flush():
        if cur and is_python_path(cur):
            for sign, text, o, n in iter_patch_lines("\n".join(buf)):
                if sign == "+":
                    lines.append((cur, text))
    for l in out.split("\n"):
        if l.startswith("diff --git "):
            flush(); cur = None; buf = []
        elif l.startswith("+++ "):
            cur = None if l[4:] == "/dev/null" else l[6:]
        elif l.startswith("@@") or (buf and l[:1] in "+- \\"):
            buf.append(l)
    flush()
    return lines


def sample(clones, work):
    os.makedirs(work, exist_ok=True)
    cand = {"agent": defaultdict(list), "human": defaultdict(list)}
    gross = {}
    for r in sorted(h1_rows(), key=lambda r: r["pr_id"]):
        d = os.path.join(clones, r["repo"])
        try:
            ls = added_lines(d, r["base"], r["head"])
        except Exception:  # noqa: BLE001
            continue
        g = 0
        for path, t in ls:
            sps = [s for s in detect(t) if s["kind"] in SA_KINDS]
            if sps:
                g += 1; continue
            if "#" in t:
                c = t[t.index("#"):].strip()
                if len(c) > 2:
                    cand[r["group"]]["kw" if KW.search(c) else "plain"].append((r["pr_id"], r["repo"], t.strip()[:200]))
        gross[r["pr_id"]] = dict(group=r["group"], repo=r["repo"], gross=g, net=r["added_sa"])
    rng = random.Random(20261216)
    items = []
    for grp in ("agent", "human"):
        for kind, k in (("kw", 100), ("plain", 50)):
            pool = cand[grp][kind][:]; rng.shuffle(pool); per = defaultdict(int); got = 0
            for pid, repo, t in pool:
                if per[pid] >= 3:
                    continue
                per[pid] += 1; items.append(dict(group=grp, kind=kind, pr_id=pid, repo=repo, text=t)); got += 1
                if got == k:
                    break
    rng.shuffle(items)
    for i, it in enumerate(items, 1):
        it["id"] = f"R{i:03d}"
    json.dump(items, open(os.path.join(work, "key.json"), "w"), indent=1)
    json.dump(gross, open(os.path.join(work, "gross.json"), "w"))
    with open(os.path.join(work, "items.txt"), "w") as f:
        for it in items:
            f.write(f"{it['id']}\t{it['text']}\n")
    print({g: {k: len(v) for k, v in cand[g].items()} for g in cand}, len(items))


def analyze(work, paper):
    import common as C  # noqa: F401
    items = {it["id"]: it for it in json.load(open(os.path.join(work, "key.json")))}
    lab = {}
    for line in open(os.path.join(work, "labels_codex.txt")):
        p = line.rstrip("\n").split("\t")
        if len(p) >= 2 and p[0] in items:
            lab[p[0]] = (p[1].strip().upper()[:1], p[2].strip() if len(p) > 2 else "")
    R = dict(labeled=len(lab), items=len(items))
    for g in ("agent", "human"):
        ids = [i for i, it in items.items() if it["group"] == g]
        R[g] = dict(n=len(ids), yes=sum(lab.get(i, ("?",))[0] == "Y" for i in ids),
                    yes_items=[dict(items[i], tool=lab[i][1]) for i in ids if lab.get(i, ("?",))[0] == "Y"])
    gross = json.load(open(os.path.join(work, "gross.json")))
    for g in ("agent", "human"):
        xs = [v for v in gross.values() if v["group"] == g]
        R[g]["h1_prs"] = len(xs)
        R[g]["flip"] = sum((v["gross"] > 0) != (v["net"] > 0) for v in xs)
        R[g]["flip_share"] = R[g]["flip"] / len(xs)
    R["O"] = dict(O1=R["agent"]["yes"] <= 3 and R["human"]["yes"] <= 3, O2=abs(R["agent"]["yes"] - R["human"]["yes"]) <= 3,
                  O3=R["agent"]["flip_share"] <= 0.02 and R["human"]["flip_share"] <= 0.02)
    gen = os.path.join(paper, "generated"); os.makedirs(gen, exist_ok=True)
    json.dump(R, open(os.path.join(gen, "recall.json"), "w"), indent=1, sort_keys=True)
    M = dict(RcN=R["items"], RcYesA=R["agent"]["yes"], RcYesH=R["human"]["yes"], RcFlipA=R["agent"]["flip"], RcFlipH=R["human"]["flip"],
             RcFlipAp=f"{100 * R['agent']['flip_share']:.1f}", RcFlipHp=f"{100 * R['human']['flip_share']:.1f}",
             RcPrsA=R["agent"]["h1_prs"], RcPrsH=R["human"]["h1_prs"])
    with open(os.path.join(gen, "numbers_recall.tex"), "w") as f:
        f.write("% generated by run_recall.py analyze (post hoc round O)\n")
        for k in sorted(M):
            f.write(f"\\newcommand{{\\{k}}}{{{M[k]}}}\n")
    print(json.dumps({k: R[k] for k in ("O", "labeled")}), {g: {k: R[g][k] for k in ("n", "yes", "flip", "h1_prs")} for g in ("agent", "human")})
    for g in ("agent", "human"):
        for it in R[g]["yes_items"]:
            print(g, it["id"], it["tool"], "|", it["text"][:120])


if MODE == "sample":
    sample(os.path.abspath(sys.argv[3]), os.path.abspath(sys.argv[4]))
else:
    sys.path.insert(0, HERE)
    analyze(os.path.abspath(sys.argv[3]), os.path.abspath(sys.argv[4]))
