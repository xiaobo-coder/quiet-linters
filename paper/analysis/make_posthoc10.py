"""Post hoc round U (PREDICTIONS-U.md, hashed first): one model per outcome.

U-freq: conditional Poisson rate ratio (repository fixed effects conditioned out, log-lines exposure) of suppressions
per added Python line; U-prob: Mantel-Haenszel odds ratio of adding >= 1 suppression over repository x size-quintile
cells; U-broad: Mantel-Haenszel odds ratio of a broad suppression over repositories (net-key weights). Repository-
clustered bootstrap (frozen B and seed); SD of the log ratio; 90% normal interval exp(log +- 1.645 SD) for an equivalence reading. Also fitted on the PRs removed by the size cap (round N
rows, rebase-robust base). Run: python3 -I make_posthoc10.py <study-001> <paper>
"""
import json, math, os, random, sys
from collections import defaultdict
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import common as C
STUDY, PAPER = (os.path.abspath(a) for a in sys.argv[1:3])
repos, prs, sups, stratum = C.load_phase2(STUDY)
S = C.confirmatory_sets(prs, sups, stratum)
lines = lambda p: p.get("py_added_lines", 0)
adds = lambda p: int(p.get("added_sa", 0) > 0)


def rate_ratio(cells):
    """cells: repo -> (A, La, H, Lh). Conditional Poisson MLE of theta; None if undefined."""
    cs = [(a, la, h, lh) for a, la, h, lh in cells if a + h > 0 and la > 0 and lh > 0]
    if not cs or sum(a for a, *_ in cs) == 0 or sum(h for _, _, h, _ in cs) == 0:
        return None
    def score(lt):
        t = math.exp(lt)
        return sum(a - (a + h) * t * la / (t * la + lh) for a, la, h, lh in cs)
    lo, hi = -20.0, 20.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if score(mid) > 0: lo = mid
        else: hi = mid
    return (lo + hi) / 2


def mh_or(strata):
    """strata: list of (a_yes, a_no, h_yes, h_no) -> log MH odds ratio or None."""
    num = den = 0.0
    for a, b, c, d in strata:
        n = a + b + c + d
        if n == 0 or (a + b) == 0 or (c + d) == 0:
            continue
        num += a * d / n; den += b * c / n
    return math.log(num / den) if num > 0 and den > 0 else None


def boot(units_by_repo, fn):
    rs = sorted(units_by_repo); point = fn([units_by_repo[r] for r in rs])
    rng = random.Random(C.SEED); bs = []
    for _ in range(C.B):
        v = fn([units_by_repo[rs[rng.randrange(len(rs))]] for _ in rs])
        if v is not None: bs.append(v)
    m = sum(bs) / len(bs); sd = (sum((x - m) ** 2 for x in bs) / (len(bs) - 1)) ** 0.5
    return dict(log=point, ratio=math.exp(point), sd=sd, clear=abs(point) > 2 * sd, repos=len(rs), nboot=len(bs))


def fit(apy, hpy, sa_a, sa_h):
    out = {}
    # U-freq: per repository (A, La, H, Lh)
    d = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
    for p in apy: d[p["repo"]][0] += p.get("added_sa", 0); d[p["repo"]][1] += lines(p)
    for p in hpy: d[p["repo"]][2] += p.get("added_sa", 0); d[p["repo"]][3] += lines(p)
    both = {r: tuple(v) for r, v in d.items() if v[1] > 0 and v[3] > 0}
    out["freq"] = boot(both, lambda cl: rate_ratio(cl))
    # U-prob: repository x size-quintile cells; bootstrap resamples repositories with their cells
    pool = sorted(lines(p) for p in apy + hpy)
    cuts = [pool[int(len(pool) * k / 5)] for k in range(1, 5)]
    q = lambda x: next((i for i, c in enumerate(cuts) if x <= c), 4)
    cell = defaultdict(lambda: defaultdict(lambda: [0, 0, 0, 0]))
    for p in apy: c = cell[p["repo"]][q(lines(p))]; c[0 if adds(p) else 1] += 1
    for p in hpy: c = cell[p["repo"]][q(lines(p))]; c[2 if adds(p) else 3] += 1
    byr = {r: [tuple(v) for v in cs.values()] for r, cs in cell.items() if r in both}
    out["prob"] = boot(byr, lambda groups: mh_or([s for g in groups for s in g]))
    # U-broad: one stratum per repository, weighted units
    b = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
    for s in sa_a: b[s["repo"]][0 if s["broad"] else 1] += s["weight"]
    for s in sa_h: b[s["repo"]][2 if s["broad"] else 3] += s["weight"]
    bb = {r: [tuple(v)] for r, v in b.items() if v[0] + v[1] > 0 and v[2] + v[3] > 0}
    out["broad"] = boot(bb, lambda groups: mh_or([s for g in groups for s in g]))
    return out


apy = [p for p in S["a1"] if lines(p) > 0]; hpy = [p for p in S["h1"] if lines(p) > 0]
R = {"kept": fit(apy, hpy, S["sa_a"], S["sa_h"])}
# capped stratum: round N rows with status excluded_size (rebase-robust base), same roles
rows = [json.loads(x) for x in open(os.path.join(PAPER, "posthoc/rebase/rows-0-of-1.jsonl"))]
cap = [r for r in rows if r.get("status") == "excluded_size" and r["repo"] in S["H"]]
ca = [r for r in cap if r["group"] == "agent" and r["role"] in ("agent_any", "agent_both") and lines(r) > 0]
ch = [r for r in cap if r["group"] == "human" and lines(r) > 0]
supp_ids = {r["pr_id"] for r in cap if r["group"] == "agent" and r["role"] in ("agent_supp", "agent_both")}
cua = [dict(u, repo=r["repo"]) for r in cap if r["pr_id"] in supp_ids for u in r.get("units", [])]
cuh = [dict(u, repo=r["repo"]) for r in cap if r["group"] == "human" for u in r.get("units", [])]
R["capped"] = fit(ca, ch, cua, cuh)
R["capped"]["n"] = dict(agent_prs=len(ca), human_prs=len(ch), agent_units=len(cua), human_units=len(cuh))
k = R["kept"]
R["predictions"] = dict(U1=0.8 <= k["freq"]["ratio"] <= 1.25 and not k["freq"]["clear"],
                        U2=0.8 <= k["prob"]["ratio"] <= 1.25 and not k["prob"]["clear"],
                        U3=k["broad"]["ratio"] < 0.5 and k["broad"]["clear"],
                        U4=0.5 <= R["capped"]["broad"]["ratio"] <= 2 and not R["capped"]["broad"]["clear"])
os.makedirs(os.path.join(PAPER, "generated"), exist_ok=True)
json.dump(R, open(os.path.join(PAPER, "generated/posthoc10.json"), "w"), indent=1, sort_keys=True)
L = ["% generated by make_posthoc10.py (post hoc round U)"]
for st, nm in (("kept", "Mk"), ("capped", "Mc")):
    for o, on in (("freq", "Freq"), ("prob", "Prob"), ("broad", "Broad")):
        r = R[st][o]
        L.append(f"\\newcommand{{\\{nm}{on}}}{{{r['ratio']:.2f}}}")
        L.append(f"\\newcommand{{\\{nm}{on}SD}}{{{r['sd']:.2f}}}")
        L.append(f"\\newcommand{{\\{nm}{on}Repos}}{{{r['repos']}}}")
        L.append(f"\\newcommand{{\\{nm}{on}Lo}}{{{math.exp(r['log'] - 1.645 * r['sd']):.2f}}}")
        L.append(f"\\newcommand{{\\{nm}{on}Hi}}{{{math.exp(r['log'] + 1.645 * r['sd']):.2f}}}")
open(os.path.join(PAPER, "generated/numbers_posthoc10.tex"), "w").write("\n".join(L) + "\n")
print(json.dumps(R, indent=1, sort_keys=True))
