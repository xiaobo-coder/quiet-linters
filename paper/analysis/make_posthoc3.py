"""Post hoc checks P6-P9 (round C of the manuscript revision, 2026-12-14). POST_HOC: not in the frozen DESIGN.md,
computed after the confirmatory results were known. Predictions: paper/posthoc/PREDICTIONS-C.md (hashed first).

P6. Joint H1: Python-adding PRs, both in the human window, Mantel-Haenszel over repository x size-quintile cells.
P7. H2a equal-repository mean with a repository bootstrap SD; per-repository contributions (CSV).
P8. H2a within form (type: ignore; noqa) on common support.
P9. P3c and H2a without agent PRs with a fallback base or a substituted head.

Inputs (read-only): <study>/outputs/phase2/full1/. Outputs: <paper>/generated/{numbers_posthoc3.tex, posthoc3.json,
h2a_repos.csv}. Run: python3 -I paper/analysis/make_posthoc3.py <study_dir> <paper_dir>
"""
import csv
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
repos, prs, sups, stratum = C.load_phase2(STUDY)
S = C.confirmatory_sets(prs, sups, stratum)
a1, h1, sa_a, sa_h = S["a1"], S["h1"], S["sa_a"], S["sa_h"]
R, MAC = {}, {}

adds = lambda p: int(p.get("added_sa", 0) > 0)
lines = lambda p: p.get("py_added_lines", 0)
haspy = lambda p: lines(p) > 0
W0, W1 = "2025-01-01", "2025-06-28T23:59:59Z"
inwin = lambda p: W0 <= p["created_at"] <= W1
broad = lambda s: s["weight"] * s["broad"]
wt = lambda s: s["weight"]
odd = lambda p: p.get("base_method") != "merge_base_at_creation" or bool(p.get("head_ref_differs_from_aidev"))


def pp(x, d=1):
    return f"{100 * x:+.{d}f}".replace("-", "$-$").replace("+", "$+$")


def sd_(x, d=1):
    return f"{abs(100 * x):.{d}f}"


def pfmt(p):
    return "$<$\\,0.001" if p < 1e-3 else f"{p:.3f}"


def mac(k, v):
    assert k.isalpha(), k
    MAC[k] = v


def boot(stat, units):
    """Repository bootstrap of stat(list_of_repos); same seed and draw order as the frozen procedure."""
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
    return dict(est=pt, sd=sd, p=p, repos=len(units), clear=abs(pt) > 2 * sd)


def mh_check(apy, hpy):
    pool = sorted(lines(p) for p in apy + hpy)
    cuts = [pool[int(len(pool) * k / 5)] for k in range(1, 5)]
    qb = lambda x: next((i for i, c in enumerate(cuts) if x <= c), 4)
    cell = defaultdict(lambda: [[0, 0] for _ in range(5)])
    for g, rows in (("a", apy), ("h", hpy)):
        for p in rows:
            c = cell[(p["repo"], g)][qb(lines(p))]; c[0] += adds(p); c[1] += 1
    m = sorted({p["repo"] for p in apy} & {p["repo"] for p in hpy})

    def mh(rs):
        n_, d_ = 0.0, 0.0
        for r in rs:
            for k in range(5):
                xa, na = cell[(r, "a")][k]; xh, nh = cell[(r, "h")][k]
                if na and nh:
                    w = na * nh / (na + nh); n_ += w * (xa / na - xh / nh); d_ += w
        return n_ / d_ if d_ else None
    r = boot(mh, m)
    r["cells"] = sum(1 for x in m for k in range(5) if cell[(x, "a")][k][1] and cell[(x, "h")][k][1])
    r["n_agent"] = sum(cell[(x, "a")][k][1] for x in m for k in range(5) if cell[(x, "h")][k][1])
    r["n_human"] = sum(cell[(x, "h")][k][1] for x in m for k in range(5) if cell[(x, "a")][k][1])
    r["repos"] = sum(1 for x in m if any(cell[(x, "a")][k][1] and cell[(x, "h")][k][1] for k in range(5)))
    return r


def pooled_contrast(A_rows, H_rows):
    b = C.bootstrap(C.by_repo(A_rows, broad, wt), C.by_repo(H_rows, broad, wt))
    b["clear"] = abs(b["est"]) > 2 * b["sd"]
    return b


# P6 joint H1
apy, hpy = [p for p in a1 if haspy(p)], [p for p in h1 if haspy(p)]
R["P3c_ref"] = mh_check(apy, hpy)
R["P6"] = mh_check([p for p in apy if inwin(p)], [p for p in hpy if inwin(p)])

# P7 H2a equal-repository mean, bootstrap SD; contributions
A = C.by_repo(sa_a, broad, wt); Hh = C.by_repo(sa_h, broad, wt)
m = sorted(set(A) & set(Hh))
eq = lambda rs: sum(A[r][0] / A[r][1] - Hh[r][0] / Hh[r][1] for r in rs) / len(rs)
R["P7"] = boot(eq, m)
tot_h = sum(Hh[r][1] for r in m); tot_a = sum(A[r][1] for r in m)
rows = []
for r in m:
    rows.append(dict(repo=r, agent_lines_w=round(A[r][1], 2), agent_broad=round(A[r][0] / A[r][1], 4),
                     human_lines_w=round(Hh[r][1], 2), human_broad=round(Hh[r][0] / Hh[r][1], 4),
                     human_share_of_matched=round(Hh[r][1] / tot_h, 4), agent_share_of_matched=round(A[r][1] / tot_a, 4),
                     human_type_ignore_lines=sum(1 for s in sa_h if s["repo"] == r and s["kind"] == "type_ignore")))
rows.sort(key=lambda x: -x["human_share_of_matched"])
with open(os.path.join(GEN, "h2a_repos.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
R["P7"]["top4_human_share"] = sum(x["human_share_of_matched"] for x in rows[:4])

# P8 within form
for kind, key in (("type_ignore", "P8ti"), ("noqa", "P8nq")):
    R[key] = pooled_contrast([s for s in sa_a if s["kind"] == kind], [s for s in sa_h if s["kind"] == kind])
    R[key]["agent_lines"] = sum(1 for s in sa_a if s["kind"] == kind)
    R[key]["human_lines"] = sum(1 for s in sa_h if s["kind"] == kind)

# P9 provenance
oddids = {p["pr_id"] for p in prs if p["group"] == "agent" and odd(p)}
R["P9mh"] = mh_check([p for p in apy if p["pr_id"] not in oddids], hpy)
R["P9h2a"] = pooled_contrast([s for s in sa_a if s["pr_id"] not in oddids], sa_h)
R["H2a_ref"] = pooled_contrast(sa_a, sa_h)
R["P9"] = dict(odd_agent_prs=len(oddids),
               mh_within_1sd=abs(R["P9mh"]["est"] - R["P3c_ref"]["est"]) <= R["P3c_ref"]["sd"],
               h2a_within_1sd=abs(R["P9h2a"]["est"] - R["H2a_ref"]["est"]) <= R["H2a_ref"]["sd"])

json.dump(R, open(os.path.join(GEN, "posthoc3.json"), "w"), indent=1, default=str)

# P8ti equals make_numbers.py OnlyTI* (same estimator, same value); its macros come from numbers.tex.
for k, nm in (("P6", "Joint"), ("P7", "EqRepo"), ("P8nq", "OnlyNQ"), ("P9mh", "ProvMh"), ("P9h2a", "ProvTwoa")):
    r = R[k]
    mac(f"{nm}Est", pp(r["est"])); mac(f"{nm}SD", sd_(r["sd"])); mac(f"{nm}P", pfmt(r["p"])); mac(f"{nm}Repos", str(r["repos"]))
for k, nm in (("P6", "Joint"), ("P9mh", "ProvMh")):
    mac(f"{nm}Cells", str(R[k]["cells"])); mac(f"{nm}NA", f"{R[k]['n_agent']:,}"); mac(f"{nm}NH", f"{R[k]['n_human']:,}")
mac("OnlyNQNA", str(R["P8nq"]["agent_lines"])); mac("OnlyNQNH", str(R["P8nq"]["human_lines"]))
mac("ProvOddPRs", str(R["P9"]["odd_agent_prs"]))
with open(os.path.join(GEN, "numbers_posthoc3.tex"), "w") as f:
    f.write("% Generated by paper/analysis/make_posthoc3.py. Do not edit.\n")
    for k in sorted(MAC):
        f.write(f"\\newcommand{{\\{k}}}{{{MAC[k]}}}\n")
print("posthoc3 ok:", len(MAC), "macros")
for k in ("P3c_ref", "P6", "P7", "P8ti", "P8nq", "P9mh", "H2a_ref", "P9h2a"):
    r = R[k]; print(k, {x: (round(r[x], 4) if isinstance(r[x], float) else r[x]) for x in ("est", "sd", "p", "repos", "cells", "n_agent", "n_human", "clear", "agent_lines", "human_lines", "top4_human_share") if x in r})
print("P9", R["P9"])
