"""Post hoc checks added on 2026-12-14 (manuscript revision). POST_HOC: not named in the frozen DESIGN.md, computed after
the confirmatory results were known, reported without a decision word. Predictions: paper/posthoc/PREDICTIONS-A.md.

P1. Breadth without the agent patch screen: H2a estimator with agent suppressions taken from the H1 agent sample
    (drawn by hash regardless of the Phase 1 screen), human units as in H2a.
P2. Recall of the Phase 1 patch screen among H1 agent PRs that add a suppression in the git diff.
P5. H1 with the size-capped PRs kept (PREDICTIONS-B.md).
P3. H1 on a common cohort: (a) confirmatory H1 on the repositories matched in the Python-PR analysis; (b) PRs that
    add >= 1 Python line, both groups created in the human window; (c) stratified risk difference over repository x
    size-quintile cells; (d) suppressions per 1,000 added Python lines in cohort (b).

Inputs (read-only): <study>/outputs/phase2/full1/. Outputs: <paper>/generated/{numbers_posthoc2.tex, tab_posthoc2.tex,
posthoc2.json}. Run: python3 -I paper/analysis/make_posthoc2.py <study_dir> <paper_dir>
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
repos, prs, sups, stratum = C.load_phase2(STUDY)
S = C.confirmatory_sets(prs, sups, stratum)
a1, h1, sa_a, sa_h = S["a1"], S["h1"], S["sa_a"], S["sa_h"]
R, MAC = {}, {}

adds = lambda p: int(p.get("added_sa", 0) > 0)
one = lambda p: 1
lines = lambda p: p.get("py_added_lines", 0)
haspy = lambda p: lines(p) > 0
W0, W1 = "2025-01-01", "2025-06-28T23:59:59Z"  # creation window of the AIDev v3 human sample
inwin = lambda p: W0 <= p["created_at"] <= W1
broad = lambda s: s["weight"] * s["broad"]
wt = lambda s: s["weight"]


def pct(x, d=1):
    return f"{100 * x:.{d}f}"


def pp(x, d=1):
    return f"{100 * x:+.{d}f}".replace("-", "$-$").replace("+", "$+$")


def sd_(x, d=1):
    return f"{abs(100 * x):.{d}f}"


def num(n):
    return f"{int(round(n)):,}"


def pfmt(p):
    return "$<$\\,0.001" if p < 1e-3 else f"{p:.3f}"


def mac(k, v):
    assert k.isalpha(), k
    MAC[k] = v


def pooled(A, Hh, m):
    return (sum(A[r][0] for r in m) / sum(A[r][1] for r in m), sum(Hh[r][0] for r in m) / sum(Hh[r][1] for r in m),
            sum(A[r][1] for r in m), sum(Hh[r][1] for r in m))


def contrast(A, Hh):
    b = C.bootstrap(A, Hh)
    m = sorted(set(A) & set(Hh))
    b["agent"], b["human"], b["n_agent"], b["n_human"] = pooled(A, Hh, m)
    return b


def clear(b, est="est"):
    return abs(b[est]) > 2 * b["sd"]


# ------------------------------------------------------------------------------------------- P1 symmetric H2a
a1_ids = {p["pr_id"] for p in a1}
sa_sym = [s for s in sups if s["side"] == "head_added" and s["repo"] in S["H"] and s["group"] == "agent"
          and s["pr_id"] in a1_ids]
R["P1"] = contrast(C.by_repo(sa_sym, broad, wt), C.by_repo(sa_h, broad, wt))
R["P1"]["agent_prs"] = len({s["pr_id"] for s in sa_sym})
R["P1"]["agent_lines"] = len(sa_sym)
# frozen H2a for reference (same code path)
R["H2a_ref"] = contrast(C.by_repo(sa_a, broad, wt), C.by_repo(sa_h, broad, wt))

# ------------------------------------------------------------------------------------------- P2 screen recall
adders = [p for p in a1 if adds(p)]
screened = [p for p in adders if p["role"] == "agent_both"]
unscreened = [p for p in adders if p["role"] == "agent_any"]
flagged = [p for p in a1 if p["role"] == "agent_both"]


def broad_share(ids):
    rows = [s for s in sa_sym if s["pr_id"] in ids]
    return sum(map(broad, rows)) / sum(map(wt, rows)), sum(map(wt, rows))


R["P2"] = dict(adders=len(adders), screened=len(screened), unscreened=len(unscreened),
               recall=len(screened) / len(adders), flagged=len(flagged),
               flagged_adds=sum(map(adds, flagged)),
               broad_screened=broad_share({p["pr_id"] for p in screened}),
               broad_unscreened=broad_share({p["pr_id"] for p in unscreened}))

# ------------------------------------------------------------------------------------------- P3 common cohort
apy, hpy = [p for p in a1 if haspy(p)], [p for p in h1 if haspy(p)]
m_py = sorted(set(C.by_repo(apy, adds, one)) & set(C.by_repo(hpy, adds, one)))
fix = set(m_py)
R["P3a"] = contrast(C.by_repo([p for p in a1 if p["repo"] in fix], adds, one),
                    C.by_repo([p for p in h1 if p["repo"] in fix], adds, one))
aw, hw = [p for p in apy if inwin(p)], [p for p in hpy if inwin(p)]
R["P3b"] = contrast(C.by_repo(aw, adds, one), C.by_repo(hw, adds, one))
A = C.by_repo(aw, lambda p: p.get("added_sa", 0), lambda p: lines(p) / 1000)
Hh = C.by_repo(hw, lambda p: p.get("added_sa", 0), lambda p: lines(p) / 1000)
R["P3d"] = contrast(A, Hh)
_m = set(A) & set(Hh)
R["P3d"]["n_agent"] = sum(1 for p in aw if p["repo"] in _m); R["P3d"]["n_human"] = sum(1 for p in hw if p["repo"] in _m)

# P3c: stratified (Mantel-Haenszel weighted) risk difference over repository x size-quintile cells.
pool = sorted(lines(p) for p in apy + hpy)
cuts = [pool[int(len(pool) * k / 5)] for k in range(1, 5)]


def qbin(x):
    for i, c in enumerate(cuts):
        if x <= c:
            return i
    return len(cuts)


cell = defaultdict(lambda: [[0, 0] for _ in range(5)])
for g, rows in (("a", apy), ("h", hpy)):
    for p in rows:
        c = cell[(p["repo"], g)][qbin(lines(p))]
        c[0] += adds(p); c[1] += 1


def mh(rs):
    num_, den = 0.0, 0.0
    for r in rs:
        for k in range(5):
            xa, na = cell[(r, "a")][k]; xh, nh = cell[(r, "h")][k]
            if na and nh:
                w = na * nh / (na + nh)
                num_ += w * (xa / na - xh / nh); den += w
    return num_ / den if den else None


cells_used = sum(1 for r in m_py for k in range(5) if cell[(r, "a")][k][1] and cell[(r, "h")][k][1])
pt = mh(m_py)
rng = random.Random(C.SEED); bs = []
for _ in range(C.B):
    v = mh([m_py[rng.randrange(len(m_py))] for _ in m_py])
    if v is not None:
        bs.append(v)
mu = sum(bs) / len(bs)
sd = (sum((x - mu) ** 2 for x in bs) / (len(bs) - 1)) ** 0.5
cen = [x - pt for x in bs]
p = min(1.0, 2 * min(sum(c >= abs(pt) for c in cen), sum(c <= -abs(pt) for c in cen)) / len(bs))
R["P3c"] = dict(est=pt, sd=sd, p=p, repos=len(m_py), cells=cells_used,
                n_agent=sum(cell[(r, "a")][k][1] for r in m_py for k in range(5) if cell[(r, "h")][k][1]),
                n_human=sum(cell[(r, "h")][k][1] for r in m_py for k in range(5) if cell[(r, "a")][k][1]))
# ------------------------------------------------------------------------------------------- provenance, matched shares
tested_a = a1 + [p for p in S["done"] if p["group"] == "agent" and p["role"] == "agent_supp"]
odd = lambda p: p.get("base_method") != "merge_base_at_creation" or bool(p.get("head_ref_differs_from_aidev"))
R["prov"] = dict(fallback_tested=sum(p.get("base_method") != "merge_base_at_creation" for p in tested_a),
                 headdiff_tested=sum(bool(p.get("head_ref_differs_from_aidev")) for p in tested_a),
                 human_odd=sum(map(odd, h1)))
R["P4"] = contrast(C.by_repo([p for p in a1 if not odd(p)], adds, one), C.by_repo(h1, adds, one))
dec = lambda s: s["kind"] == "noqa" and s["label"] in ("useful", "useless", "partially_useless")
useless = lambda s: s["weight"] * (s["label"] == "useless")
R["H2b_matched"] = contrast(C.by_repo([s for s in sa_a if dec(s)], useless, wt), C.by_repo([s for s in sa_h if dec(s)], useless, wt))
# P5: H1 with the size-capped PRs kept (diff-only outcome; predictions in PREDICTIONS-B.md)
Hs = S["H"]
capA = [p for p in prs if p["repo"] in Hs and p.get("status") in ("done", "excluded_size") and p["group"] == "agent"
        and p["role"] in ("agent_any", "agent_both")]
capH = [p for p in prs if p["repo"] in Hs and p.get("status") in ("done", "excluded_size") and p["group"] == "human"]
R["P5"] = contrast(C.by_repo(capA, adds, one), C.by_repo(capH, adds, one))
# breadth of noqa by group (H2a units), for the text after the per-form table was dropped
kb = lambda rows, kind: sum(broad(x) for x in rows if x["kind"] == kind) / sum(wt(x) for x in rows if x["kind"] == kind)
R["noqa_broad"] = dict(agent=kb(sa_a, "noqa"), human=kb(sa_h, "noqa"))
for k in ("P1", "P3a", "P3b", "P3c", "P3d", "P4", "P5"):
    R[k]["clear"] = clear(R[k])

json.dump(R, open(os.path.join(GEN, "posthoc2.json"), "w"), indent=1, default=str)

# ------------------------------------------------------------------------------------------- macros
r = R["P1"]
mac("SymA", pct(r["agent"])); mac("SymH", pct(r["human"])); mac("SymEst", pp(r["est"])); mac("SymSD", sd_(r["sd"]))
mac("SymP", pfmt(r["p"])); mac("SymRepos", str(r["repos"])); mac("SymPRs", num(r["agent_prs"]))
mac("SymNA", num(r["n_agent"])); mac("SymNH", num(r["n_human"]))
r = R["P2"]
mac("ScrAdders", num(r["adders"])); mac("ScrHit", num(r["screened"])); mac("ScrMiss", num(r["unscreened"]))
mac("ScrRecall", pct(r["recall"], 0)); mac("ScrFlagged", num(r["flagged"])); mac("ScrFlaggedAdds", num(r["flagged_adds"]))
mac("ScrBroadHit", pct(r["broad_screened"][0])); mac("ScrBroadMiss", pct(r["broad_unscreened"][0]))
for k, nm in (("P3a", "Fix"), ("P3b", "Win"), ("P3d", "WinKloc")):
    r = R[k]
    if nm == "WinKloc":
        mac(f"{nm}A", f"{r['agent']:.2f}"); mac(f"{nm}H", f"{r['human']:.2f}")
        mac(f"{nm}Est", f"{r['est']:+.2f}".replace("+", "$+$").replace("-", "$-$")); mac(f"{nm}SD", f"{r['sd']:.2f}")
    else:
        mac(f"{nm}A", pct(r["agent"])); mac(f"{nm}H", pct(r["human"])); mac(f"{nm}Est", pp(r["est"])); mac(f"{nm}SD", sd_(r["sd"]))
    mac(f"{nm}P", pfmt(r["p"])); mac(f"{nm}Repos", str(r["repos"]))
    mac(f"{nm}NA", num(r["n_agent"])); mac(f"{nm}NH", num(r["n_human"]))
r = R["P3c"]
mac("MhEst", pp(r["est"])); mac("MhSD", sd_(r["sd"])); mac("MhP", pfmt(r["p"])); mac("MhRepos", str(r["repos"]))
mac("MhCells", str(r["cells"])); mac("MhNA", num(r["n_agent"])); mac("MhNH", num(r["n_human"]))
r = R["prov"]
mac("ProvFallback", str(r["fallback_tested"])); mac("ProvHeadDiff", str(r["headdiff_tested"])); mac("ProvHumanOdd", str(r["human_odd"]))
r = R["P4"]
mac("ProvEst", pp(r["est"])); mac("ProvSD", sd_(r["sd"])); mac("ProvRepos", str(r["repos"]))
r = R["H2a_ref"]
mac("MatchTwoaA", pct(r["agent"])); mac("MatchTwoaH", pct(r["human"]))
r = R["H2b_matched"]
mac("MatchTwobA", pct(r["agent"])); mac("MatchTwobH", pct(r["human"])); mac("MatchTwobNA", num(r["n_agent"])); mac("MatchTwobNH", num(r["n_human"]))
mac("NoqaBroadA", pct(R["noqa_broad"]["agent"])); mac("NoqaBroadH", pct(R["noqa_broad"]["human"]))
r = R["P5"]
mac("NoCapEst", pp(r["est"])); mac("NoCapSD", sd_(r["sd"])); mac("NoCapRepos", str(r["repos"])); mac("NoCapNA", num(r["n_agent"])); mac("NoCapNH", num(r["n_human"]))
mac("MhShareA", pct(R["P3c"]["n_agent"] / sum(1 for p in apy if p["repo"] in fix), 0))
mac("MhShareH", pct(R["P3c"]["n_human"] / sum(1 for p in hpy if p["repo"] in fix), 0))
with open(os.path.join(GEN, "numbers_posthoc2.tex"), "w") as f:
    f.write("% Generated by paper/analysis/make_posthoc2.py. Do not edit.\n")
    for k in sorted(MAC):
        f.write(f"\\newcommand{{\\{k}}}{{{MAC[k]}}}\n")

# ------------------------------------------------------------------------------------------- table rows
def row(name, r, a, h, nA, nH, kloc=False):
    d = (f"{r['est']:+.2f}\\,$\\pm$\\,{r['sd']:.2f}".replace("+", "$+$").replace("-", "$-$") if kloc
         else f"{pp(r['est'])}\\,$\\pm$\\,{sd_(r['sd'])}")
    return f"{name} & {a} & {h} & {d} & {pfmt(r['p'])} & {r['repos']} & {nA} / {nH} \\\\"


T = ["% Generated by make_posthoc2.py"]
T.append("\\multicolumn{7}{@{}l}{\\emph{Common cohort and stratified checks}} \\\\")
r = R["P3a"]
T.append(row("\\quad All PRs, repositories of the Python-PR rows", r, pct(r["agent"]), pct(r["human"]), num(r["n_agent"]), num(r["n_human"])))
r = R["P3b"]
T.append(row("\\quad Python PRs, both created in the human window", r, pct(r["agent"]), pct(r["human"]), num(r["n_agent"]), num(r["n_human"])))
r = R["P3d"]
T.append(row("\\quad\\quad per 1,000 added lines", r, f"{r['agent']:.2f}", f"{r['human']:.2f}", num(r["n_agent"]), num(r["n_human"]), kloc=True))
r = R["P3c"]
T.append(f"\\quad Python PRs, stratified by repository and size & & & {pp(r['est'])}\\,$\\pm$\\,{sd_(r['sd'])} & {pfmt(r['p'])} & {r['repos']} & {num(r['n_agent'])} / {num(r['n_human'])} \\\\")
open(os.path.join(GEN, "tab_posthoc2.tex"), "w").write("\n".join(T) + "\n")

print("posthoc2 ok:", len(MAC), "macros")
for k in ("H2a_ref", "H2b_matched", "P1", "P3a", "P3b", "P3c", "P3d", "P4", "P5"):
    r = R[k]; print(k, {x: (round(r[x], 4) if isinstance(r[x], float) else r[x]) for x in ("est", "sd", "p", "repos", "agent", "human", "n_agent", "n_human", "clear", "cells") if x in r})
print("P2", R["P2"]); print("prov", R["prov"])
