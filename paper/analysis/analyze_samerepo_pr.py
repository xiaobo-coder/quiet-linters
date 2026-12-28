"""Analyze commits with a trailing PR number in the April–November sample.

Use the frozen commit-analysis estimator on the subset identified in squash_shas.json.gz.
The proxy records a numbering convention; it does not verify the merge method or author.
Run: python3 -I paper/analysis/analyze_samerepo_pr.py <paper_dir>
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
SRC = os.path.join(PAPER, "posthoc", "samerepo")
GEN = os.path.join(PAPER, "generated"); os.makedirs(GEN, exist_ok=True)
import gzip  # noqa: E402
commits = [json.loads(x) for x in gzip.open(os.path.join(SRC, "commits.jsonl.gz"), "rt")]
sups = [json.loads(x) for x in gzip.open(os.path.join(SRC, "supps.jsonl.gz"), "rt")]
meta = json.load(open(os.path.join(SRC, "meta.json")))
SQ = json.load(gzip.open(os.path.join(SRC, "squash_shas.json.gz"), "rt"))
SQ = {(r, h) for r, hs in SQ.items() for h in hs}
commits = [c for c in commits if (c["repo"], c["sha"]) in SQ]
sups = [s_ for s_ in sups if (s_["repo"], s_["sha"]) in SQ]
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
paired_repos = set(m2)
R["E2"]["n_agent"] = sum(c["repo"] in paired_repos for c in ag)
R["E2"]["n_human"] = sum(c["repo"] in paired_repos for c in hu)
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
signed_directive_repos = {row["repo"] for row in sa if row["group"] == "agent"}
unsigned_directive_repos = {row["repo"] for row in sa if row["group"] == "human"}
paired_directive_repos = signed_directive_repos & unsigned_directive_repos
for group in ("agent", "human"):
    R["E4"]["n_" + group] = sum(row["weight"] for row in sa
                                 if row["group"] == group and row["repo"] in paired_directive_repos)
for k in ("E1", "E2", "E3", "E4"):
    R[k]["clear"] = abs(R[k]["est"]) > 2 * R[k]["sd"]
# X5: E4 without the four repositories with the most human suppressions (weighted)
hw = Counter()
for s_ in sa:
    if s_["group"] == "human":
        hw[s_["repo"]] += s_["weight"]
top4 = [k for k, _ in hw.most_common(4)]
R["X5"] = contrast(C.by_repo([s for s in sa if s["group"] == "agent" and s["repo"] not in top4], lambda s: s["weight"] * s["broad"], lambda s: s["weight"]),
                   C.by_repo([s for s in sa if s["group"] == "human" and s["repo"] not in top4], lambda s: s["weight"] * s["broad"], lambda s: s["weight"]))
R["X5"]["dropped"] = top4
R["X5"]["clear"] = abs(R["X5"]["est"]) > 2 * R["X5"]["sd"]
R["E4"]["human_top4_share"] = sum(hw[k] for k in top4) / sum(hw.values())
# descriptives
R["desc"] = dict(repos_with_units=len({c["repo"] for c in done}), agent_commits=len(ag), human_commits=len(hu),
                 capped_agent=sum(1 for c in commits if c["group"] == "agent" and c["status"] != "done"),
                 capped_human=sum(1 for c in commits if c["group"] == "human" and c["status"] != "done"),
                 agents=dict(Counter(c["agent"] for c in ag)),
                 median_lines_agent=sorted(map(lines, ag))[len(ag) // 2], median_lines_human=sorted(map(lines, hu))[len(hu) // 2],
                 dropped=dict(Counter({k: sum(m.get(k, 0) for m in meta["repos"]) for k in ("other_ai", "bot", "boundary")})),
                 agent_share_of_units=len(ag) / (len(ag) + len(hu)))
def rnd(o):
    if isinstance(o, float):
        return round(o, 6)
    if isinstance(o, dict):
        return {k: rnd(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [rnd(v) for v in o]
    return o


json.dump(rnd(R), open(os.path.join(GEN, "samerepo_pr.json"), "w"), indent=1, sort_keys=True)


def mac(k, v):
    assert k.isalpha(), k
    MAC[k] = v


pct = lambda x, d=1: f"{100 * x:.{d}f}"
pp = lambda x: f"{100 * x:+.1f}".replace("-", "$-$").replace("+", "$+$")
sd_ = lambda x: f"{abs(100 * x):.1f}"
num = lambda n: f"{int(round(n)):,}"
pf = lambda p: "$<$\\,0.001" if p < 1e-3 else f"{p:.3f}"
d = R["desc"]
mac("SpRepos", str(d["repos_with_units"])); mac("SpNA", num(d["agent_commits"])); mac("SpNH", num(d["human_commits"]))
mac("SpMedA", num(d["median_lines_agent"])); mac("SpMedH", num(d["median_lines_human"]))
mac("SpCCShare", pct(d["agents"].get("Claude_Code", 0) / d["agent_commits"], 0))
r = R["E1"]
mac("SpKlocA", f"{r['agent']:.2f}"); mac("SpKlocH", f"{r['human']:.2f}")
mac("SpKlocEst", f"{r['est']:+.2f}".replace("+", "$+$").replace("-", "$-$")); mac("SpKlocSD", f"{r['sd']:.2f}")
mac("SpKlocP", pf(r["p"])); mac("SpKlocRepos", str(r["repos"]))
r = R["E2"]
mac("SpAddA", pct(r["agent"])); mac("SpAddH", pct(r["human"])); mac("SpAddEst", pp(r["est"])); mac("SpAddSD", sd_(r["sd"]))
mac("SpAddP", pf(r["p"])); mac("SpAddRepos", str(r["repos"]))
r = R["E3"]
mac("SpMhEst", pp(r["est"])); mac("SpMhSD", sd_(r["sd"])); mac("SpMhP", pf(r["p"]))
# post hoc bound (2026-12-23): 90% interval of this size-stratified difference against the frozen smallest effect
# of interest for H1 (1 pp; two one-sided tests at 5% each) and a 2 pp reference margin.
lo3, hi3 = r["est"] - 1.645 * r["sd"], r["est"] + 1.645 * r["sd"]
R["E3"]["bound90"] = dict(lo=lo3, hi=hi3, within1pp=(-0.01 < lo3 and hi3 < 0.01), within2pp=(-0.02 < lo3 and hi3 < 0.02))
pp2 = lambda x: f"{100 * x:+.2f}".replace("-", "$-$").replace("+", "$+$")
mac("SpMhLo", pp2(lo3)); mac("SpMhHi", pp2(hi3))
mac("SpMhWithinOne", "yes" if R["E3"]["bound90"]["within1pp"] else "no")
mac("SpMhWithinTwo", "yes" if R["E3"]["bound90"]["within2pp"] else "no")
r = R["E4"]
mac("SpBroadA", pct(r["agent"])); mac("SpBroadH", pct(r["human"])); mac("SpBroadEst", pp(r["est"])); mac("SpBroadSD", sd_(r["sd"]))
mac("SpBroadP", pf(r["p"])); mac("SpBroadRepos", str(r["repos"]))
mac("SpBroadNA", num(r["n_agent"])); mac("SpBroadNH", num(r["n_human"]))
# post hoc equivalence view (not predicted): 90% interval of the per-line difference vs +-25% of the human rate
r = R["E1"]
lo, hi, marg = r["est"] - 1.645 * r["sd"], r["est"] + 1.645 * r["sd"], 0.25 * r["human"]
R["E1"]["equiv90"] = dict(lo=lo, hi=hi, margin=marg, inside=(-marg < lo and hi < marg))
mac("SpKlocLo", f"{lo:+.2f}".replace("+", "$+$").replace("-", "$-$")); mac("SpKlocHi", f"{hi:+.2f}".replace("+", "$+$").replace("-", "$-$"))
mac("SpKlocMargin", f"{marg:.2f}")
r = R["X5"]
mac("SpTopEst", pp(r["est"])); mac("SpTopSD", sd_(r["sd"])); mac("SpTopRepos", str(r["repos"]))
mac("SpTopShare", pct(R["E4"]["human_top4_share"], 0))
mac("SpNRepoList", str(len(meta["repos"])))
json.dump(rnd(R), open(os.path.join(GEN, "samerepo_pr.json"), "w"), indent=1, sort_keys=True)
with open(os.path.join(GEN, "numbers_samerepo_pr.tex"), "w") as f:
    f.write("% Generated by paper/analysis/analyze_samerepo_pr.py. Do not edit.\n")
    for k in sorted(MAC):
        f.write(f"\\newcommand{{\\{k}}}{{{MAC[k]}}}\n")
print("samerepo_pr ok:", len(MAC), "macros")
for k in ("E1", "E2", "E3", "E4", "X5"):
    print(k, {x: (round(v, 4) if isinstance(v, float) else v) for x, v in R[k].items()})
print(R["desc"])
