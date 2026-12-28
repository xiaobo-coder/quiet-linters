"""Post hoc held-out replication E (2026-12-14): agent-signed vs unsigned commits in 20 repositories outside the
Phase 2 sample, author dates 2026-04-01 to 2026-11-30. POST HOC; predictions in paper/posthoc/PREDICTIONS-E.md.

Inputs (derived, read-only): <paper>/posthoc/heldout/{commits.jsonl, supps.jsonl, meta.json} written by
extract_heldout.py. Outputs: <paper>/generated/{numbers_heldout.tex, heldout.json}.
Same estimator, seed and resample count as the frozen bootstrap (via common.py).
Run: python3 -I paper/analysis/analyze_heldout.py <paper_dir>
"""
import json
import os
import random
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common as C  # noqa: E402

PAPER = os.path.abspath(sys.argv[1])
SRC = os.path.join(PAPER, "posthoc", "heldout")
GEN = os.path.join(PAPER, "generated"); os.makedirs(GEN, exist_ok=True)
commits = [json.loads(x) for x in open(os.path.join(SRC, "commits.jsonl"))]
sups = [json.loads(x) for x in open(os.path.join(SRC, "supps.jsonl"))]
meta = json.load(open(os.path.join(SRC, "meta.json")))
for r in commits + sups:
    r["repo"] = r["repo"].replace("/", "__")
done = [c for c in commits if c["status"] == "done"]
ag = [c for c in done if c["group"] == "agent"]; hu = [c for c in done if c["group"] == "human"]
adds = lambda c: int(c["added_sa"] > 0)
one = lambda c: 1
lines = lambda c: c["py_added_lines"]
R, MAC = {}, {}


def contrast(A, Hh):
    b = C.bootstrap(A, Hh)
    if b is None:
        return None
    m = sorted(set(A) & set(Hh))
    b["agent"] = sum(A[r][0] for r in m) / sum(A[r][1] for r in m)
    b["human"] = sum(Hh[r][0] for r in m) / sum(Hh[r][1] for r in m)
    return b


# E1 per 1,000 added Python lines
R["E1"] = contrast(C.by_repo(ag, lambda c: c["added_sa"], lambda c: lines(c) / 1000),
                   C.by_repo(hu, lambda c: c["added_sa"], lambda c: lines(c) / 1000))
# E2 share of commits adding >= 1 suppression
R["E2"] = contrast(C.by_repo(ag, adds, one), C.by_repo(hu, adds, one))
m2 = sorted(set(C.by_repo(ag, adds, one)) & set(C.by_repo(hu, adds, one)))
R["E2"]["n_agent"] = sum(1 for c in ag if c["repo"] in set(m2)); R["E2"]["n_human"] = sum(1 for c in hu if c["repo"] in set(m2))
# E3 stratified by repository x size quintile (cut points on all units)
pool = sorted(lines(c) for c in ag + hu)
cuts = [pool[int(len(pool) * k / 5)] for k in range(1, 5)]
qbin = lambda x: next((i for i, c in enumerate(cuts) if x <= c), len(cuts))
cell = defaultdict(lambda: [[0, 0] for _ in range(5)])
for g, rows in (("a", ag), ("h", hu)):
    for c in rows:
        x = cell[(c["repo"], g)][qbin(lines(c))]; x[0] += adds(c); x[1] += 1


def mh(rs):
    num, den = 0.0, 0.0
    for r in rs:
        for k in range(5):
            xa, na = cell[(r, "a")][k]; xh, nh = cell[(r, "h")][k]
            if na and nh:
                w = na * nh / (na + nh); num += w * (xa / na - xh / nh); den += w
    return num / den if den else None


pt = mh(m2); rng = random.Random(C.SEED); bs = []
for _ in range(C.B):
    v = mh([m2[rng.randrange(len(m2))] for _ in m2])
    if v is not None:
        bs.append(v)
mu = sum(bs) / len(bs); sd = (sum((x - mu) ** 2 for x in bs) / (len(bs) - 1)) ** 0.5
cen = [x - pt for x in bs]
R["E3"] = dict(est=pt, sd=sd, repos=len(m2),
               p=min(1.0, 2 * min(sum(c >= abs(pt) for c in cen), sum(c <= -abs(pt) for c in cen)) / len(bs)))
# E4 breadth of added suppressions
sa = [s for s in sups]
R["E4"] = contrast(C.by_repo([s for s in sa if s["group"] == "agent"], lambda s: s["weight"] * s["broad"], lambda s: s["weight"]),
                   C.by_repo([s for s in sa if s["group"] == "human"], lambda s: s["weight"] * s["broad"], lambda s: s["weight"]))
R["E4"]["n_agent"] = sum(s["weight"] for s in sa if s["group"] == "agent" and s["repo"] in set(
    k for k in C.by_repo([x for x in sa if x["group"] == "human"], one, one)))
R["E4"]["n_human"] = sum(s["weight"] for s in sa if s["group"] == "human" and s["repo"] in set(
    k for k in C.by_repo([x for x in sa if x["group"] == "agent"], one, one)))
for k in ("E1", "E2", "E3", "E4"):
    R[k]["clear"] = abs(R[k]["est"]) > 2 * R[k]["sd"]
# descriptives
R["desc"] = dict(repos_with_units=len({c["repo"] for c in done}), agent_commits=len(ag), human_commits=len(hu),
                 capped_agent=sum(1 for c in commits if c["group"] == "agent" and c["status"] != "done"),
                 capped_human=sum(1 for c in commits if c["group"] == "human" and c["status"] != "done"),
                 agents=dict(Counter(c["agent"] for c in ag)),
                 median_lines_agent=sorted(map(lines, ag))[len(ag) // 2], median_lines_human=sorted(map(lines, hu))[len(hu) // 2],
                 dropped=dict(Counter({k: sum(m.get(k, 0) for m in meta["repos"]) for k in ("other_ai", "bot", "boundary")})),
                 agent_share_of_units=len(ag) / (len(ag) + len(hu)))
json.dump(R, open(os.path.join(GEN, "heldout.json"), "w"), indent=1, sort_keys=True)


def mac(k, v):
    assert k.isalpha(), k
    MAC[k] = v


pct = lambda x, d=1: f"{100 * x:.{d}f}"
pp = lambda x: f"{100 * x:+.1f}".replace("-", "$-$").replace("+", "$+$")
sd_ = lambda x: f"{abs(100 * x):.1f}"
num = lambda n: f"{int(round(n)):,}"
pf = lambda p: "$<$\\,0.001" if p < 1e-3 else f"{p:.3f}"
d = R["desc"]
mac("HoRepos", str(d["repos_with_units"])); mac("HoNA", num(d["agent_commits"])); mac("HoNH", num(d["human_commits"]))
mac("HoMedA", num(d["median_lines_agent"])); mac("HoMedH", num(d["median_lines_human"]))
mac("HoCCShare", pct(d["agents"].get("Claude_Code", 0) / d["agent_commits"], 0))
r = R["E1"]
mac("HoKlocA", f"{r['agent']:.2f}"); mac("HoKlocH", f"{r['human']:.2f}")
mac("HoKlocEst", f"{r['est']:+.2f}".replace("+", "$+$").replace("-", "$-$")); mac("HoKlocSD", f"{r['sd']:.2f}")
mac("HoKlocP", pf(r["p"])); mac("HoKlocRepos", str(r["repos"]))
r = R["E2"]
mac("HoAddA", pct(r["agent"])); mac("HoAddH", pct(r["human"])); mac("HoAddEst", pp(r["est"])); mac("HoAddSD", sd_(r["sd"]))
mac("HoAddP", pf(r["p"])); mac("HoAddRepos", str(r["repos"]))
r = R["E3"]
mac("HoMhEst", pp(r["est"])); mac("HoMhSD", sd_(r["sd"])); mac("HoMhP", pf(r["p"]))
r = R["E4"]
mac("HoBroadA", pct(r["agent"])); mac("HoBroadH", pct(r["human"])); mac("HoBroadEst", pp(r["est"])); mac("HoBroadSD", sd_(r["sd"]))
mac("HoBroadP", pf(r["p"])); mac("HoBroadRepos", str(r["repos"]))
mac("HoBroadNA", num(r["n_agent"])); mac("HoBroadNH", num(r["n_human"]))
with open(os.path.join(GEN, "numbers_heldout.tex"), "w") as f:
    f.write("% Generated by paper/analysis/analyze_heldout.py. Do not edit.\n")
    for k in sorted(MAC):
        f.write(f"\\newcommand{{\\{k}}}{{{MAC[k]}}}\n")
print("heldout ok:", len(MAC), "macros")
for k in ("E1", "E2", "E3", "E4"):
    print(k, {x: (round(v, 4) if isinstance(v, float) else v) for x, v in R[k].items()})
print(R["desc"])
