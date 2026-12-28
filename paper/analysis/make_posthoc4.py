"""Post hoc round G (2026-12-15), predictions in paper/posthoc/PREDICTIONS-G.md (hashed first). POST HOC.
G1. H1 among merged PRs that add >= 1 Python line, Mantel-Haenszel over repository x size-quintile cells.
G2. Held-out commits with the agent side restricted to Claude Code: share adding (G2a), per 1,000 lines (G2b),
    breadth (G2c).
Inputs (read-only): <study>/outputs/phase2/full1/, <paper>/posthoc/heldout/. Outputs: <paper>/generated/
{numbers_posthoc4.tex, posthoc4.json}. Run: python3 -I paper/analysis/make_posthoc4.py <study_dir> <paper_dir>
"""
import json
import os
import random
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common as C  # noqa: E402

STUDY = os.path.abspath(sys.argv[1]); PAPER = os.path.abspath(sys.argv[2])
GEN = os.path.join(PAPER, "generated"); os.makedirs(GEN, exist_ok=True)
R, MAC = {}, {}


def boot(stat, units):
    pt = stat(units)
    rng = random.Random(C.SEED); bs = []
    for _ in range(C.B):
        v = stat([units[rng.randrange(len(units))] for _ in units])
        if v is not None:
            bs.append(v)
    mu = sum(bs) / len(bs)
    sd = (sum((x - mu) ** 2 for x in bs) / (len(bs) - 1)) ** 0.5
    cen = [x - pt for x in bs]
    p = min(1.0, 2 * min(sum(c >= abs(pt) for c in cen), sum(c <= -abs(pt) for c in cen)) / len(bs))
    return dict(est=pt, sd=sd, p=p, clear=abs(pt) > 2 * sd)


def mh_cells(A, H, size, outcome):
    """Mantel-Haenszel risk difference over repository x size-quintile cells (cut points on A + H)."""
    pool = sorted(size(u) for u in A + H)
    cuts = [pool[int(len(pool) * k / 5)] for k in range(1, 5)]
    qb = lambda x: next((i for i, c in enumerate(cuts) if x <= c), 4)
    cell = defaultdict(lambda: [[0, 0] for _ in range(5)])
    for g, rows in (("a", A), ("h", H)):
        for u in rows:
            c = cell[(u["repo"], g)][qb(size(u))]; c[0] += outcome(u); c[1] += 1
    m = sorted({u["repo"] for u in A} & {u["repo"] for u in H})

    def mh(rs):
        n_, d_ = 0.0, 0.0
        for r in rs:
            for k in range(5):
                xa, na = cell[(r, "a")][k]; xh, nh = cell[(r, "h")][k]
                if na and nh:
                    w = na * nh / (na + nh); n_ += w * (xa / na - xh / nh); d_ += w
        return n_ / d_ if d_ else None
    r = boot(mh, m)
    both = [(x, k) for x in m for k in range(5) if cell[(x, "a")][k][1] and cell[(x, "h")][k][1]]
    r.update(cells=len(both), repos=len({x for x, _ in both}),
             n_agent=sum(cell[(x, "a")][k][1] for x, k in both), n_human=sum(cell[(x, "h")][k][1] for x, k in both))
    return r


def contrast(A, H):
    b = C.bootstrap(A, H)
    m = sorted(set(A) & set(H))
    b["agent"] = sum(A[r][0] for r in m) / sum(A[r][1] for r in m)
    b["human"] = sum(H[r][0] for r in m) / sum(H[r][1] for r in m)
    b["clear"] = abs(b["est"]) > 2 * b["sd"]
    return b


# G1
repos, prs, sups, stratum = C.load_phase2(STUDY)
S = C.confirmatory_sets(prs, sups, stratum)
lines = lambda p: p.get("py_added_lines", 0)
merged = lambda p: p.get("merged") == "1"
adds = lambda p: int(p.get("added_sa", 0) > 0)
am = [p for p in S["a1"] if lines(p) > 0 and merged(p)]; hm = [p for p in S["h1"] if lines(p) > 0 and merged(p)]
R["G1"] = mh_cells(am, hm, lines, adds)
R["G1"]["n_agent_all"], R["G1"]["n_human_all"] = len(am), len(hm)

# G2
SRC = os.path.join(PAPER, "posthoc", "heldout")
commits = [json.loads(x) for x in open(os.path.join(SRC, "commits.jsonl"))]
hs = [json.loads(x) for x in open(os.path.join(SRC, "supps.jsonl"))]
for r in commits + hs:
    r["repo"] = r["repo"].replace("/", "__")
done = [c for c in commits if c["status"] == "done"]
ag = [c for c in done if c["group"] == "agent" and c["agent"] == "Claude_Code"]
hu = [c for c in done if c["group"] == "human"]
one = lambda c: 1
R["G2a"] = contrast(C.by_repo(ag, lambda c: int(c["added_sa"] > 0), one), C.by_repo(hu, lambda c: int(c["added_sa"] > 0), one))
R["G2b"] = contrast(C.by_repo(ag, lambda c: c["added_sa"], lambda c: c["py_added_lines"] / 1000),
                    C.by_repo(hu, lambda c: c["added_sa"], lambda c: c["py_added_lines"] / 1000))
sa = [s for s in hs if s["group"] == "human" or s.get("agent") == "Claude_Code"]
bw = lambda s: s["weight"] * s["broad"]; wt = lambda s: s["weight"]
R["G2c"] = contrast(C.by_repo([s for s in sa if s["group"] == "agent"], bw, wt),
                    C.by_repo([s for s in sa if s["group"] == "human"], bw, wt))
R["G2"] = dict(agent_commits=len(ag), human_commits=len(hu))

json.dump(R, open(os.path.join(GEN, "posthoc4.json"), "w"), indent=1, sort_keys=True)


def pp(x, d=1):
    return ("$+$" if x >= 0 else "$-$") + f"{abs(100 * x):.{d}f}"


MAC.update(GoneEst=pp(R["G1"]["est"]), GoneSD=f"{100 * R['G1']['sd']:.1f}", GoneRepos=R["G1"]["repos"],
           GoneCells=R["G1"]["cells"], GoneNA=f"{R['G1']['n_agent']:,}", GoneNH=f"{R['G1']['n_human']:,}",
           GtwoaEst=pp(R["G2a"]["est"]), GtwoaSD=f"{100 * R['G2a']['sd']:.1f}", GtwoaRepos=R["G2a"]["repos"],
           GtwobEst=("$+$" if R["G2b"]["est"] >= 0 else "$-$") + f"{abs(R['G2b']['est']):.2f}",
           GtwobSD=f"{R['G2b']['sd']:.2f}", GtwobRepos=R["G2b"]["repos"],
           GtwocEst=pp(R["G2c"]["est"]), GtwocSD=f"{100 * R['G2c']['sd']:.1f}", GtwocRepos=R["G2c"]["repos"],
           GtwoN=f"{R['G2']['agent_commits']:,}")
with open(os.path.join(GEN, "numbers_posthoc4.tex"), "w") as f:
    f.write("% Generated by make_posthoc4.py (post hoc round G)\n")
    for k in sorted(MAC):
        f.write(f"\\newcommand{{\\{k}}}{{{MAC[k]}}}\n")
print(json.dumps({k: {a: (round(b, 4) if isinstance(b, float) else b) for a, b in v.items()} for k, v in R.items()}, indent=1))
