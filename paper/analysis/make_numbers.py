"""Every number in the paper comes from this script (plus make_figures.py / make_audit.py).

Inputs (read-only): <study>/outputs/phase2/full1/, <study>/outputs/phase1/, <study>/outputs/phase1_summary/,
<study>/outputs/phase2/selection/. Output: <paper>/generated/{results.json, numbers.tex, tab_*.tex}.

Evidence labels used in results.json and the paper:
  CONFIRMATORY  = frozen test, frozen script output (summary.json); reproduced here and asserted equal.
  PREREG_SECONDARY / PREREG_SENSITIVITY = specified in the frozen DESIGN.md section 8 but not run by the frozen
                  scripts; first computed by this script (after the confirmatory results were known).
  POST_HOC      = not in the design.
Run: python3 -I paper/analysis/make_numbers.py <study_dir> <paper_dir>
"""
import csv
import json
import os
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common as C  # noqa: E402

STUDY = os.path.abspath(sys.argv[1]); PAPER = os.path.abspath(sys.argv[2])
GEN = os.path.join(PAPER, "generated"); os.makedirs(GEN, exist_ok=True)
FROZEN = json.load(open(os.path.join(STUDY, "outputs/phase2/full1/analysis_confirmatory/summary.json")))
P1 = json.load(open(os.path.join(STUDY, "outputs/phase1_summary/summary.json")))
SEL = json.load(open(os.path.join(STUDY, "outputs/phase2/selection/selection_meta.json")))

repos, prs, sups, stratum = C.load_phase2(STUDY)
S = C.confirmatory_sets(prs, sups, stratum)
a1, h1, sa_a, sa_h = S["a1"], S["h1"], S["sa_a"], S["sa_h"]
R = {}  # results.json
MAC = {}  # LaTeX macros


def pct(x, d=1):
    return f"{100 * x:.{d}f}"


def pp(x, d=1):
    s = f"{100 * x:+.{d}f}"
    return s.replace("-", "$-$").replace("+", "$+$")


def ppn(x, d=1):  # unsigned magnitude
    return f"{abs(100 * x):.{d}f}"


def num(n):
    return f"{int(round(n)):,}"


def pfmt(p):
    return "$<$\\,0.001" if p < 1e-3 else f"{p:.3f}"  # 10,000 resamples: no finer resolution


# ---------------------------------------------------------------- H1, H2a, H2b (reproduce frozen results)
adds = lambda p: int(p.get("added_sa", 0) > 0)
broad = lambda s: s["weight"] * s["broad"]
w = lambda s: s["weight"]
dec = lambda s: s["kind"] == "noqa" and s["label"] in ("useful", "useless", "partially_useless")
useless = lambda s: s["weight"] * (s["label"] == "useless")
units = dict(
    H1=(C.by_repo(a1, adds, lambda p: 1), C.by_repo(h1, adds, lambda p: 1), len(a1), len(h1)),
    H2a=(C.by_repo(sa_a, broad, w), C.by_repo(sa_h, broad, w), len(sa_a), len(sa_h)),
    H2b=(C.by_repo([s for s in sa_a if dec(s)], useless, w), C.by_repo([s for s in sa_h if dec(s)], useless, w),
         sum(1 for s in sa_a if dec(s)), sum(1 for s in sa_h if dec(s))),
)
for h, (A, Hh, na, nh) in units.items():
    bt = C.bootstrap(A, Hh)
    fz = FROZEN[h]
    assert abs(bt["est"] - fz["estimate"]) < 1e-12 and abs(bt["lo"] - fz["ci"][0]) < 1e-12 \
        and abs(bt["hi"] - fz["ci"][1]) < 1e-12 and abs(bt["p"] - fz["p"]) < 1e-12, h
    assert bt["repos"] == fz["matched_repos"] and na == fz["n_agent"] and nh == fz["n_human"], h
    wr = C.within_repo(A, Hh)
    R[h] = dict(label="CONFIRMATORY", est=bt["est"], boot_sd=bt["sd"], ci=[bt["lo"], bt["hi"]], p=fz["p"],
                p_holm=fz["p_holm"], decision=fz["decision"], matched_repos=bt["repos"], n_agent=na, n_human=nh,
                nboot=bt["nboot"],
                secondary_within_repo=dict(label="PREREG_SECONDARY", mean=wr["mean"], sd=wr["sd"], repos=wr["repos"]))
    R[h]["within_repo_diffs"] = wr["diffs"]

arm = FROZEN["arm_shares"]
# matched-set pooled shares (the test statistic's two components)
def pooled(d, repos_):
    n = sum(d[r][0] for r in repos_); den = sum(d[r][1] for r in repos_)
    return n / den, n, den


for h, (A, Hh, na, nh) in units.items():
    m = sorted(set(A) & set(Hh))
    R[h]["matched_agent"] = pooled(A, m); R[h]["matched_human"] = pooled(Hh, m)
R["arm_shares_stratumH"] = arm
R["n_prs_H1"] = dict(agent=len(a1), human=len(h1), agent_adding=sum(adds(p) for p in a1),
                     human_adding=sum(adds(p) for p in h1))
R["n_supp_prs_H2"] = dict(agent=len({s["pr_id"] for s in sa_a}), human=len({s["pr_id"] for s in sa_h}),
                          agent_repos=len({s["repo"] for s in sa_a}), human_repos=len({s["repo"] for s in sa_h}))

# H1 within-repo sign counts (POST_HOC)
A, Hh = units["H1"][0], units["H1"][1]
diffs = R["H1"]["within_repo_diffs"].values()
R["H1_sign_counts"] = dict(label="POST_HOC", agent_higher=sum(d > 0 for d in diffs), equal=sum(d == 0 for d in diffs),
                           human_higher=sum(d < 0 for d in diffs),
                           both_zero=sum(1 for r in R["H1"]["within_repo_diffs"] if A[r][0] == 0 and Hh[r][0] == 0))

# ---------------------------------------------------------------- composition of added suppressions (POST_HOC)
def comp(rows):
    tot = sum(w(s) for s in rows)
    seg = Counter()
    kinds = Counter(); kinds_broad = Counter()
    for s in rows:
        k = s["kind"]
        kk = {"ruff_file_noqa": "file_level", "mypy_file_ignore": "file_level"}.get(k, k)
        kinds[kk] += w(s); kinds_broad[kk] += w(s) * s["broad"]
        if s["scope"] in ("block", "file"):
            seg["scope"] += w(s)
        elif not s["coded"]:
            seg["blanket_type_ignore" if k == "type_ignore" else "blanket_other"] += w(s)
        else:
            seg["targeted"] += w(s)
    return dict(total=tot, seg={k: v / tot for k, v in seg.items()}, seg_n=dict(seg), kinds=dict(kinds),
                kinds_broad=dict(kinds_broad))


R["composition"] = dict(label="POST_HOC", agent=comp(sa_a), human=comp(sa_h))

# breadth without type: ignore (POST_HOC)
nt = lambda rows: [s for s in rows if s["kind"] != "type_ignore"]
bt = C.bootstrap(C.by_repo(nt(sa_a), broad, w), C.by_repo(nt(sa_h), broad, w))
R["H2a_no_type_ignore"] = dict(label="POST_HOC", **bt, n_agent=len(nt(sa_a)), n_human=len(nt(sa_h)),
                               agent=sum(broad(s) for s in nt(sa_a)) / sum(w(s) for s in nt(sa_a)),
                               human=sum(broad(s) for s in nt(sa_h)) / sum(w(s) for s in nt(sa_h)))
# only type: ignore (POST_HOC)
ti = lambda rows: [s for s in rows if s["kind"] == "type_ignore"]
bt = C.bootstrap(C.by_repo(ti(sa_a), broad, w), C.by_repo(ti(sa_h), broad, w))
R["H2a_type_ignore_only"] = dict(label="POST_HOC", **bt, n_agent=len(ti(sa_a)), n_human=len(ti(sa_h)),
                                 agent=sum(broad(s) for s in ti(sa_a)) / sum(w(s) for s in ti(sa_a)),
                                 human=sum(broad(s) for s in ti(sa_h)) / sum(w(s) for s in ti(sa_h)))

# H2a concentration and leave-one-repo-out (POST_HOC)
A, Hh = units["H2a"][0], units["H2a"][1]
m = sorted(set(A) & set(Hh))
loo = []
for r in m:
    rs = [x for x in m if x != r]
    loo.append(sum(A[x][0] for x in rs) / sum(A[x][1] for x in rs) - sum(Hh[x][0] for x in rs) / sum(Hh[x][1] for x in rs))
hum_by_repo = sorted(((Hh[r][1], r) for r in m), reverse=True)
top4 = [r for _, r in hum_by_repo[:4]]
rs = [x for x in m if x not in top4]
drop4 = sum(A[x][0] for x in rs) / sum(A[x][1] for x in rs) - sum(Hh[x][0] for x in rs) / sum(Hh[x][1] for x in rs)
bt4 = C.bootstrap({k: A[k] for k in rs}, {k: Hh[k] for k in rs})
R["H2a_robust"] = dict(label="POST_HOC", loo_min=min(loo), loo_max=max(loo),
                       top4_repos_human_share=sum(Hh[r][1] for r in top4) / sum(Hh[r][1] for r in m),
                       drop_top4=dict(est=drop4, sd=bt4["sd"], p=bt4["p"], repos=bt4["repos"]),
                       human_supp_prs_in_matched=len({s["pr_id"] for s in sa_h if s["repo"] in set(m)}))
# per-PR breadth (POST_HOC): mean +- SD over suppression-adding PRs of the PR's broad share
def per_pr(rows):
    d = defaultdict(lambda: [0.0, 0.0])
    for s in rows:
        d[s["pr_id"]][0] += broad(s); d[s["pr_id"]][1] += w(s)
    v = [a / b for a, b in d.values() if b > 0]
    mu = sum(v) / len(v)
    return dict(mean=mu, sd=(sum((x - mu) ** 2 for x in v) / (len(v) - 1)) ** 0.5, n=len(v),
                any_broad=sum(1 for x in v if x > 0) / len(v))


R["per_pr_broad"] = dict(label="POST_HOC", agent=per_pr(sa_a), human=per_pr(sa_h))


def per_pr_count(rows):
    d = Counter()
    for s in rows:
        d[s["pr_id"]] += w(s)
    v = sorted(d.values()); mu = sum(v) / len(v)
    return dict(mean=mu, sd=(sum((x - mu) ** 2 for x in v) / (len(v) - 1)) ** 0.5, median=v[len(v) // 2], n=len(v),
                max=v[-1])


R["per_pr_count"] = dict(label="POST_HOC", agent=per_pr_count(sa_a), human=per_pr_count(sa_h))

# ---------------------------------------------------------------- preregistered sensitivity analyses
flags = C.load_phase1_flags(STUDY)


def run_sens(a1f, sa_af, h1f=h1, sa_hf=sa_h, adds_f=adds):
    o = {}
    A = C.by_repo(a1f, adds_f, lambda p: 1); Hh = C.by_repo(h1f, adds_f, lambda p: 1)
    o["H1"] = dict(**C.bootstrap(A, Hh), n_agent=len(a1f), n_human=len(h1f)) if set(A) & set(Hh) else None
    A = C.by_repo(sa_af, broad, w); Hh = C.by_repo(sa_hf, broad, w)
    o["H2a"] = dict(**C.bootstrap(A, Hh), n_agent=len(sa_af), n_human=len(sa_hf)) if set(A) & set(Hh) else None
    return o


sens = {}
early = lambda p: p["created_at"][:10] <= "2025-06-30"
ids_early = {p["pr_id"] for p in S["done"] if p["group"] == "agent" and early(p)}
sens["agent_created_le_2025_06_30"] = run_sens([p for p in a1 if early(p)], [s for s in sa_a if s["pr_id"] in ids_early])
inc = lambda pid: flags.get(pid, {}).get("patch_incomplete") == "1"
sens["excl_patch_incomplete"] = run_sens([p for p in a1 if not inc(p["pr_id"])], [s for s in sa_a if not inc(s["pr_id"])])
# excluding test files: a PR "adds" if it has a net-added SA suppression outside test paths
nontest_adders = defaultdict(float)
for s in sups:
    if s["side"] == "head_added" and not C.is_test_path(s["path"]):
        nontest_adders[(s["group"], s["pr_id"])] += s["weight"]
# every done PR with added_sa > 0 was checked (head_added rows exist): assert
for p in S["done"]:
    if p.get("added_sa", 0) > 0:
        assert p.get("checked"), p["pr_id"]
adds_nt = lambda p: int(nontest_adders.get((p["group"], p["pr_id"]), 0) > 0)
sens["excl_test_files"] = run_sens(a1, [s for s in sa_a if not C.is_test_path(s["path"])],
                                   sa_hf=[s for s in sa_h if not C.is_test_path(s["path"])], adds_f=adds_nt)
per_agent = {}
for ag in C.AGENTS:
    a1g = [p for p in a1 if p["agent"] == ag]
    if not a1g:
        continue
    o = run_sens(a1g, [s for s in sa_a if s["agent"] == ag])
    o["H1_share"] = sum(adds(p) for p in a1g) / len(a1g); o["H1_n"] = len(a1g)
    sg = [s for s in sa_a if s["agent"] == ag]
    o["H2a_share"] = (sum(broad(s) for s in sg) / sum(w(s) for s in sg)) if sg else None; o["H2a_n"] = len(sg)
    per_agent[ag] = o
sens["per_agent"] = per_agent
R["sensitivity"] = dict(label="PREREG_SENSITIVITY", **sens)
R["test_share_added"] = dict(label="POST_HOC", agent=sum(w(s) for s in sa_a if C.is_test_path(s["path"])) / sum(w(s) for s in sa_a),
                             human=sum(w(s) for s in sa_h if C.is_test_path(s["path"])) / sum(w(s) for s in sa_h))

# ---------------------------------------------------------------- H2b / secondary context
ua = [s for s in sa_a if s["kind"] == "noqa"]; uh = [s for s in sa_h if s["kind"] == "noqa"]
R["H2b_context"] = dict(agent_noqa=len(ua), human_noqa=len(uh),
                        agent_labels=dict(Counter(s["label"] for s in ua)), human_labels=dict(Counter(s["label"] for s in uh)),
                        undecidable=FROZEN["noqa_undecidable_share"], pylint_secondary=FROZEN["secondary_pylint_useless_diff"])
# agent-only useless-at-birth across all 250 repos (descriptive, preregistered RQ2 measure for agents)
allA = [s for s in sups if s["side"] == "head_added" and s["group"] == "agent" and s["kind"] == "noqa"
        and s["label"] in ("useful", "useless", "partially_useless")]
R["agent_noqa_useless_all_repos"] = dict(label="DESCRIPTIVE", n=len(allA), share=sum(useless(s) for s in allA) / sum(w(s) for s in allA),
                                          prs=len({s["pr_id"] for s in allA}), repos=len({s["repo"] for s in allA}))

# RQ4 phase 2 (descriptive): useless-at-base noqa in changed files, removed at head?
be = [s for s in sups if s["side"] == "base_existing" and s["kind"] == "noqa" and s["label"] == "useless" and s["group"] == "agent"]
byp = Counter(s["pr_id"] for s in be)
R["rq4_agent_base_useless_noqa"] = dict(label="DESCRIPTIVE", n=len(be), removed=sum(s["line_removed_in_pr"] for s in be),
                                        prs=len(byp), top_pr_share=byp.most_common(1)[0][1] / len(be) if be else None,
                                        top5_pr_share=sum(c for _, c in byp.most_common(5)) / len(be) if be else None)

# ---------------------------------------------------------------- coverage, sample flow
R["coverage"] = dict(repos=FROZEN["repos"], repo_status=FROZEN["repo_status"], pr_status=FROZEN["pr_status"],
                     checked=FROZEN["checked_prs"], container_s=FROZEN["container_seconds_total"],
                     base_method=FROZEN["base_method"], head_differs=FROZEN["head_differs_from_aidev"],
                     excl_agent=FROZEN["size_exclusions_agent_arm"], excl_human=FROZEN["size_exclusions_human_arm"],
                     excl_H=FROZEN["size_exclusions_stratum_H"], selection=SEL)
sample_roles = Counter()
with open(os.path.join(STUDY, "outputs/phase2/selection/sample_prs.csv")) as f:
    for r in csv.DictReader(f):
        sample_roles[r["role"]] += 1
R["coverage"]["sample_roles"] = dict(sample_roles)
R["phase1"] = {k: dict(prs=v["prs"], repos=v["repos"], pr_adds=v["pr_adds_sa"]["est"], added=v["added_sa_total"],
                       per_kloc=v["added_sa_per_kloc"], broad=v["broad_share_of_added"]["est"] if v.get("broad_share_of_added") else None,
                       blanket=v["blanket_share_of_added"]["est"] if v.get("blanket_share_of_added") else None,
                       removes=v["pr_removes_sa"]["est"], merge_with=v["merge_rate_with_added_sa"]["est"],
                       merge_without=v["merge_rate_without_added_sa"]["est"],
                       n_adding=v["merge_rate_with_added_sa"]["n"], by_kind=v.get("added_by_kind"),
                       removed_total=v.get("removed_sa_total"), removed_before_head=v.get("removed_before_head_total"),
                       gross_added=v.get("gross_added_sa_total"),
                       mention_with=v["human_mentions_suppression_with_added_sa"]["est"], mention_without=v["human_mentions_suppression_without_added_sa"]["est"])
             for k, v in P1.items()}
R["phase1_raw_keys"] = sorted(P1["ALL"].keys())
# phase-1 concentration (DESCRIPTIVE; RUN_LOG reports the same quantities computed ad hoc)
vals = sorted((int(float(r["added_sa"])) for r in flags.values() if int(float(r["added_sa"])) > 0), reverse=True)
k1 = max(1, int(round(0.01 * len(vals))))
R["phase1_concentration"] = dict(label="DESCRIPTIVE", adding_prs=len(vals), median=sorted(vals)[len(vals) // 2],
                                 p90=sorted(vals)[int(0.9 * len(vals))], max=vals[0], top1pct_share=sum(vals[:k1]) / sum(vals))

json.dump(R, open(os.path.join(GEN, "results.json"), "w"), indent=1, default=str)

# ---------------------------------------------------------------- LaTeX macros
def mac(name, val):
    assert name.isalpha(), name
    MAC[name] = val


for h, nm in (("H1", "One"), ("H2a", "Twoa"), ("H2b", "Twob")):
    r = R[h]
    mac(f"H{nm}Est", pp(r["est"])); mac(f"H{nm}Abs", ppn(r["est"])); mac(f"H{nm}SD", ppn(r["boot_sd"]))
    mac(f"H{nm}Lo", pp(r["ci"][0])); mac(f"H{nm}Hi", pp(r["ci"][1]))
    mac(f"H{nm}P", pfmt(r["p"])); mac(f"H{nm}PHolm", pfmt(r["p_holm"])); mac(f"H{nm}Dec", r["decision"].replace("_", "\\_"))
    mac(f"H{nm}Repos", str(r["matched_repos"])); mac(f"H{nm}NA", num(r["n_agent"])); mac(f"H{nm}NH", num(r["n_human"]))
    mac(f"H{nm}MatchA", pct(r["matched_agent"][0])); mac(f"H{nm}MatchH", pct(r["matched_human"][0]))
    sw = r["secondary_within_repo"]
    mac(f"H{nm}WMean", pp(sw["mean"])); mac(f"H{nm}WSD", ppn(sw["sd"])); mac(f"H{nm}WRepos", str(sw["repos"]))
mac("HOneA", pct(arm["pr_adds_sa"]["agent"])); mac("HOneH", pct(arm["pr_adds_sa"]["human"]))
mac("HTwoaA", pct(arm["broad"]["agent"])); mac("HTwoaH", pct(arm["broad"]["human"]))
mac("HTwobA", pct(arm["noqa_useless"]["agent"])); mac("HTwobH", pct(arm["noqa_useless"]["human"]))
mac("NBoot", f"{C.B:,}")
mac("OneInA", str(round(1 / arm["pr_adds_sa"]["agent"]))); mac("OneInH", str(round(1 / arm["pr_adds_sa"]["human"])))
n = R["n_prs_H1"]
mac("HOneAddA", num(n["agent_adding"])); mac("HOneAddH", num(n["human_adding"]))
n = R["n_supp_prs_H2"]
mac("SuppPRsA", num(n["agent"])); mac("SuppPRsH", num(n["human"])); mac("SuppReposA", str(n["agent_repos"])); mac("SuppReposH", str(n["human_repos"]))
sc = R["H1_sign_counts"]
mac("HOneAgentHigher", str(sc["agent_higher"])); mac("HOneHumanHigher", str(sc["human_higher"])); mac("HOneEqual", str(sc["equal"]))
mac("HOneBothZero", str(sc["both_zero"]))
for g, G in (("agent", "A"), ("human", "H")):
    c = R["composition"][g]
    for seg, S_ in (("targeted", "Targeted"), ("blanket_type_ignore", "BlanketTI"), ("blanket_other", "BlanketOther"), ("scope", "Scope")):
        mac(f"Comp{G}{S_}", pct(c["seg"].get(seg, 0)))
    mac(f"Comp{G}Total", num(c["total"]))
    ti_tot = c["kinds"].get("type_ignore", 0)
    mac(f"Comp{G}TIShare", pct(ti_tot / c["total"]))
    mac(f"Comp{G}TIBroad", pct(c["kinds_broad"].get("type_ignore", 0) / ti_tot))
for key, nm in (("H2a_no_type_ignore", "NoTI"), ("H2a_type_ignore_only", "OnlyTI")):
    r = R[key]
    mac(f"{nm}A", pct(r["agent"])); mac(f"{nm}H", pct(r["human"])); mac(f"{nm}Est", pp(r["est"])); mac(f"{nm}SD", ppn(r["sd"]))
    mac(f"{nm}P", pfmt(r["p"])); mac(f"{nm}Repos", str(r["repos"])); mac(f"{nm}NA", num(r["n_agent"])); mac(f"{nm}NH", num(r["n_human"]))
r = R["H2a_robust"]
mac("LooMin", pp(r["loo_min"])); mac("LooMax", pp(r["loo_max"])); mac("TopFourShare", pct(r["top4_repos_human_share"], 0))
mac("DropFourEst", pp(r["drop_top4"]["est"])); mac("DropFourSD", ppn(r["drop_top4"]["sd"])); mac("DropFourP", pfmt(r["drop_top4"]["p"]))
mac("DropFourRepos", str(r["drop_top4"]["repos"])); mac("HumanSuppPRsMatched", str(r["human_supp_prs_in_matched"]))
for g, G in (("agent", "A"), ("human", "H")):
    r = R["per_pr_broad"][g]
    mac(f"PerPRBroad{G}", pct(r["mean"])); mac(f"PerPRBroadSD{G}", pct(r["sd"])); mac(f"PerPRAnyBroad{G}", pct(r["any_broad"]))
    r = R["per_pr_count"][g]
    mac(f"PerPRCount{G}", f"{r['mean']:.1f}"); mac(f"PerPRCountSD{G}", f"{r['sd']:.1f}"); mac(f"PerPRMedian{G}", f"{r['median']:.0f}")
    mac(f"PerPRMax{G}", f"{r['max']:.0f}")
mac("TestShareA", pct(R["test_share_added"]["agent"])); mac("TestShareH", pct(R["test_share_added"]["human"]))
c = R["H2b_context"]
mac("NoqaUndecA", pct(c["undecidable"]["agent"])); mac("NoqaUndecH", pct(c["undecidable"]["human"]))
ps = c["pylint_secondary"]
mac("PylintEst", pp(ps["estimate"])); mac("PylintRepos", str(ps["matched_repos"])); mac("PylintNA", str(ps["n_agent"])); mac("PylintNH", str(ps["n_human"]))
r = R["agent_noqa_useless_all_repos"]
mac("AllUselessShare", pct(r["share"])); mac("AllUselessN", num(r["n"])); mac("AllUselessPRs", num(r["prs"])); mac("AllUselessRepos", str(r["repos"]))
r = R["rq4_agent_base_useless_noqa"]
mac("RqFourN", num(r["n"])); mac("RqFourRemoved", num(r["removed"])); mac("RqFourShare", pct(r["removed"] / r["n"]))
mac("RqFourPRs", num(r["prs"])); mac("RqFourTopFive", pct(r["top5_pr_share"], 0))
cv = R["coverage"]
mac("PtwoRepos", str(cv["repos"])); mac("PtwoReposH", str(cv["selection"]["stratum_h"])); mac("PtwoReposA", str(cv["selection"]["stratum_a"]))
ps_ = cv["pr_status"]
mac("PtwoAgentDone", num(ps_["agent:done"])); mac("PtwoHumanDone", num(ps_["human:done"]))
mac("PtwoAgentExcl", num(ps_["agent:excluded_size"])); mac("PtwoHumanExcl", num(ps_["human:excluded_size"]))
mac("PtwoHumanBaseUnres", num(ps_["human:base_unresolved"])); mac("PtwoAgentBaseUnres", num(ps_["agent:base_unresolved"]))
mac("PtwoAgentHeadMissing", num(ps_.get("agent:head_ref_missing", 0)))
mac("PtwoCheckedA", num(cv["checked"]["agent"])); mac("PtwoCheckedH", num(cv["checked"]["human"]))
mac("PtwoContainerH", f"{cv['container_s'] / 3600:.1f}")
mac("PtwoExclShareA", pct(cv["excl_agent"]["excluded"] / cv["excl_agent"]["total"])); mac("PtwoExclShareH", pct(cv["excl_human"]["excluded"] / cv["excl_human"]["total"]))
mac("PtwoExclCC", pct(cv["excl_H"]["Claude_Code"]["share"]))
mac("PtwoSampledAgentPRs", num(sum(v for k, v in cv["sample_roles"].items() if k != "human")))
mac("PtwoSampledHumanPRs", num(cv["sample_roles"].get("human", 0)))
mac("PtwoHumanEligible", num(cv["selection"]["human_prs_eligible"])); mac("PtwoHumanRepos", str(cv["selection"]["human_repos"]))
mac("PtwoFirstParent", str(cv["base_method"]["first_commit_parent"])); mac("PtwoHeadDiffers", str(cv["head_differs"]))
mac("PtwoRepoErrors", str(cv["repo_status"].get("error", 0)))
p1 = R["phase1"]["ALL"]
mac("PoneAgentPRs", num(p1["prs"])); mac("PoneRepos", num(p1["repos"])); mac("PoneAdds", pct(p1["pr_adds"]))
mac("PoneAdded", num(p1["added"])); mac("PoneKloc", f"{p1['per_kloc']:.2f}"); mac("PoneBroad", pct(p1["broad"]))
mac("PoneBlanket", pct(p1["blanket"])); mac("PoneRemoves", pct(p1["removes"])); mac("PoneMergeWith", pct(p1["merge_with"]))
mac("PoneMergeWithout", pct(p1["merge_without"])); mac("PoneNAdding", num(p1["n_adding"]))
pc = R["phase1_concentration"]
mac("PoneConcPRs", num(pc["adding_prs"])); mac("PoneConcMedian", str(pc["median"])); mac("PoneConcPninety", str(pc["p90"]))
mac("PoneConcMax", num(pc["max"])); mac("PoneConcTop", pct(pc["top1pct_share"]))
mac("PoneMentionWith", pct(p1["mention_with"])); mac("PoneMentionWithout", pct(p1["mention_without"]))
mac("PoneRemovedBeforeHead", num(p1["removed_before_head"])); mac("PoneGrossAdded", num(p1["gross_added"]))
bk = p1["by_kind"]; tot = sum(bk.values())
mac("PoneTIShare", pct(bk["type_ignore"] / tot)); mac("PoneNoqaShare", pct(bk["noqa"] / tot))
adds_range = [R["phase1"][a]["pr_adds"] for a in C.AGENTS]
mac("PoneAddsMin", pct(min(adds_range))); mac("PoneAddsMax", pct(max(adds_range)))
sn = R["sensitivity"]
for key, nm in (("agent_created_le_2025_06_30", "Early"), ("excl_patch_incomplete", "Complete"), ("excl_test_files", "NoTests")):
    for h, hn in (("H1", "One"), ("H2a", "Twoa")):
        r = sn[key][h]
        mac(f"Sens{nm}{hn}Est", pp(r["est"])); mac(f"Sens{nm}{hn}SD", ppn(r["sd"])); mac(f"Sens{nm}{hn}Repos", str(r["repos"]))
mac("HOneDiffMaxAgent", pp(max(v["H1"]["est"] for v in per_agent.values() if v["H1"] and v["H1"]["repos"] >= 14)))
mac("HOneDiffMinAgent", pp(min(v["H1"]["est"] for v in per_agent.values() if v["H1"] and v["H1"]["repos"] >= 14)))

import ast  # noqa: E402
_tree = ast.parse(open(os.path.join(STUDY, "code/tests/test_detect.py")).read())
_cases = [n for n in ast.walk(_tree) if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "CASES" for t in n.targets)]
mac("DetectorCases", str(len(_cases[0].value.elts)))
mac("PtwoContainerRuns", num(sum(FROZEN["container_rc"].values())))
with open(os.path.join(GEN, "numbers.tex"), "w") as f:
    f.write("% Generated by paper/analysis/make_numbers.py. Do not edit.\n")
    for k in sorted(MAC):
        f.write(f"\\newcommand{{\\{k}}}{{{MAC[k]}}}\n")

# ---------------------------------------------------------------- highlights (each <= 85 characters; not used by the paper)
HL = [f"Field study of suppression comments in agent and human PRs in {R['H1']['matched_repos']} Python repos",
      f"Agent PRs added suppressions more often than human PRs: {pct(arm['pr_adds_sa']['agent'])}% vs {pct(arm['pr_adds_sa']['human'])}%",
      f"Fewer agent suppressions were broad ({pct(arm['broad']['agent'])}% vs {pct(arm['broad']['human'])}%), via blanket type: ignore",
      "Both results contradict the frozen hypothesis; useless-at-birth was not testable",
      "CI can flag every added suppression with a cheap diff check, no model needed"]
for h in HL:
    assert len(h) <= 85, (len(h), h)
open(os.path.join(GEN, "highlights.txt"), "w").write("\n".join(HL) + "\n")

# ---------------------------------------------------------------- tables
def best_two(vals, lower=True):
    """indices of best and second best (ties share the mark)."""
    v = sorted(set(x for x in vals if x is not None), reverse=not lower)
    return (v[0] if v else None), (v[1] if len(v) > 1 else None)


def mark(x, s, b1, b2):
    if x is None:
        return s
    if b1 is not None and round(x, 4) == round(b1, 4):
        return f"\\best{{{s}}}"
    if b2 is not None and round(x, 4) == round(b2, 4):
        return f"\\second{{{s}}}"
    return s


# Table: confirmatory tests
DEC = lambda d: d.replace('_', '\\_')
rows = []
lab = dict(H1="H1 frequency", H2a="H2a breadth", H2b="H2b useless at birth")
pred = dict(H1="$\\leq$", H2a="$>$", H2b="$>$")
keys = dict(H1="pr_adds_sa", H2a="broad", H2b="noqa_useless")
for h in ("H1", "H2a", "H2b"):
    r = R[h]
    rows.append(f"{lab[h]} ({pred[h]}) & {pct(arm[keys[h]]['agent'])} & {pct(arm[keys[h]]['human'])} & "
                f"{pp(r['est'])}\\,$\\pm$\\,{ppn(r['boot_sd'])} & {pfmt(r['p_holm'])} & {r['matched_repos']} & "
                f"{num(r['n_agent'])} / {num(r['n_human'])} & {DEC(r['decision'])} \\\\")
with open(os.path.join(GEN, "tab_confirm.tex"), "w") as f:
    f.write("% Generated by make_numbers.py\n" + "\n".join(rows) + "\n")

# Table: sensitivity / robustness
def srow(name, label, r, extra=""):
    if r is None:
        return f"{name} & {label} & \\multicolumn{{3}}{{c}}{{no matched repositories}} \\\\"
    return (f"{name} & {label} & {pp(r['est'])}\\,$\\pm$\\,{ppn(r['sd'])} & {r['repos']} & "
            f"{num(r['n_agent'])} / {num(r['n_human'])}{extra} \\\\")


lines = []
for h, hn in (("H1", "H1"), ("H2a", "H2a")):
    lines.append(f"\\multicolumn{{5}}{{l}}{{\\emph{{{hn}}}}} \\\\")
    r = R[h]
    lines.append(f"Confirmatory estimate & planned & {pp(r['est'])}\\,$\\pm$\\,{ppn(r['boot_sd'])} & {r['matched_repos']} & "
                 f"{num(r['n_agent'])} / {num(r['n_human'])} \\\\")
    sw = r["secondary_within_repo"]
    lines.append(f"Mean within-repo difference & planned, later & {pp(sw['mean'])}\\,$\\pm$\\,{ppn(sw['sd'])} & {sw['repos']} & -- \\\\")
    for key, nm in (("agent_created_le_2025_06_30", "Agent PRs created $\\leq$ 2025-06-30"),
                    ("excl_patch_incomplete", "Excluding incomplete patches"),
                    ("excl_test_files", "Excluding test files")):
        lines.append(srow(nm, "planned, later", sn[key][h]))
    if h == "H2a":
        lines.append(srow("Without \\texttt{type: ignore}", "post hoc", R["H2a_no_type_ignore"]))
        lines.append(srow("\\texttt{type: ignore} only", "post hoc", R["H2a_type_ignore_only"]))
        d4 = R["H2a_robust"]["drop_top4"]
        lines.append(f"Without the 4 largest human repos & post hoc & {pp(d4['est'])}\\,$\\pm$\\,{ppn(d4['sd'])} & {d4['repos']} & -- \\\\")
        lines.append(f"Leave one repo out (range) & post hoc & {pp(R['H2a_robust']['loo_min'])} to {pp(R['H2a_robust']['loo_max'])} & "
                     f"{R['H2a']['matched_repos'] - 1} & -- \\\\")
    if h == "H1":
        lines.append("\\addlinespace")
with open(os.path.join(GEN, "tab_sens.tex"), "w") as f:
    f.write("% Generated by make_numbers.py\n" + "\n".join(lines) + "\n")

# Table: per agent (stratum H)
lines = []
order = [a for a in C.AGENTS if a in per_agent]
h1s = [per_agent[a]["H1_share"] for a in order]
b1, b2 = best_two([per_agent[a]["H2a_share"] if per_agent[a]["H2a_n"] >= 30 else None for a in order], lower=True)
for a in order:
    o = per_agent[a]
    h1r, h2r = o["H1"], o["H2a"]
    c1 = f"{pp(h1r['est'])}\\,$\\pm$\\,{ppn(h1r['sd'])} ({h1r['repos']})" if h1r else "--"
    c2 = f"{pp(h2r['est'])}\\,$\\pm$\\,{ppn(h2r['sd'])} ({h2r['repos']})" if h2r else "--"
    bs = pct(o["H2a_share"]) if o["H2a_share"] is not None else "--"
    # 2026-12-09: no best/second marks; a lower broad share is not shown to be safer (Discussion)
    lines.append(f"{C.AGENT_LABEL[a]} & {num(o['H1_n'])} & {pct(o['H1_share'])} & {c1} & {num(o['H2a_n'])} & {bs} & {c2} \\\\")
lines.append("\\midrule")
lines.append(f"All agents & {num(len(a1))} & {pct(arm['pr_adds_sa']['agent'])} & {pp(R['H1']['est'])}\\,$\\pm$\\,{ppn(R['H1']['boot_sd'])} ({R['H1']['matched_repos']}) & "
             f"{num(len(sa_a))} & {pct(arm['broad']['agent'])} & {pp(R['H2a']['est'])}\\,$\\pm$\\,{ppn(R['H2a']['boot_sd'])} ({R['H2a']['matched_repos']}) \\\\")
lines.append(f"Human & {num(len(h1))} & {pct(arm['pr_adds_sa']['human'])} & -- & {num(len(sa_h))} & {pct(arm['broad']['human'])} & -- \\\\")
with open(os.path.join(GEN, "tab_agents.tex"), "w") as f:
    f.write("% Generated by make_numbers.py\n" + "\n".join(lines) + "\n")

# Table: composition by kind
KL = [("noqa", "\\texttt{\\# noqa}"), ("type_ignore", "\\texttt{\\# type: ignore}"), ("pyright_ignore", "\\texttt{\\# pyright: ignore}"),
      ("pylint", "\\texttt{\\# pylint: disable}"), ("nosec", "\\texttt{\\# nosec}"), ("file_level", "file-level (\\texttt{ruff}/\\texttt{mypy})")]
ca, ch = R["composition"]["agent"], R["composition"]["human"]
lines = []
for k, l in KL:
    na_, nh_ = ca["kinds"].get(k, 0), ch["kinds"].get(k, 0)
    if na_ == 0 and nh_ == 0:
        continue
    ba = pct(ca["kinds_broad"].get(k, 0) / na_) if na_ else "--"
    bh = pct(ch["kinds_broad"].get(k, 0) / nh_) if nh_ else "--"
    lines.append(f"{l} & {num(na_)} & {pct(na_ / ca['total'])} & {ba} & {num(nh_)} & {pct(nh_ / ch['total'])} & {bh} \\\\")
lines.append("\\midrule")
lines.append(f"All & {num(ca['total'])} & 100.0 & {pct(arm['broad']['agent'])} & {num(ch['total'])} & 100.0 & {pct(arm['broad']['human'])} \\\\")
with open(os.path.join(GEN, "tab_kinds.tex"), "w") as f:
    f.write("% Generated by make_numbers.py\n" + "\n".join(lines) + "\n")

# Table: phase 1 per agent (descriptive)
lines = []
vals = [R["phase1"][a]["broad"] for a in C.AGENTS]
b1, b2 = best_two(vals, lower=True)
for a in C.AGENTS:
    r = R["phase1"][a]
    lines.append(f"{C.AGENT_LABEL[a]} & {num(r['prs'])} & {num(r['repos'])} & {pct(r['pr_adds'])} & {num(r['added'])} & "
                 f"{r['per_kloc']:.2f} & {pct(r['broad'])} & {pct(r['removes'])} \\\\")
r = R["phase1"]["ALL"]
lines.append("\\midrule")
lines.append(f"All agents & {num(r['prs'])} & {num(r['repos'])} & {pct(r['pr_adds'])} & {num(r['added'])} & {r['per_kloc']:.2f} & {pct(r['broad'])} & {pct(r['removes'])} \\\\")
with open(os.path.join(GEN, "tab_phase1.tex"), "w") as f:
    f.write("% Generated by make_numbers.py\n" + "\n".join(lines) + "\n")

print("ok:", len(MAC), "macros")
for h in ("H1", "H2a", "H2b"):
    r = R[h]; print(h, round(r["est"], 4), "sd", round(r["boot_sd"], 4), "within", round(r["secondary_within_repo"]["mean"], 4),
                     round(r["secondary_within_repo"]["sd"], 4), r["secondary_within_repo"]["repos"])
print("sens", json.dumps({k: {h: (round(v[h]["est"], 4), round(v[h]["sd"], 4), v[h]["repos"]) for h in ("H1", "H2a")}
                          for k, v in sn.items() if k not in ("per_agent", "label")}))
print("per_agent", {a: (round(o["H1_share"], 3), o["H1"] and round(o["H1"]["est"], 3), o["H1"] and o["H1"]["repos"],
                        o["H2a_n"], o["H2a_share"] and round(o["H2a_share"], 3), o["H2a"] and round(o["H2a"]["est"], 3),
                        o["H2a"] and o["H2a"]["repos"]) for a, o in per_agent.items()})
print("noTI", R["H2a_no_type_ignore"]["agent"], R["H2a_no_type_ignore"]["human"], R["H2a_no_type_ignore"]["est"], R["H2a_no_type_ignore"]["p"])
print("onlyTI", R["H2a_type_ignore_only"]["agent"], R["H2a_type_ignore_only"]["human"], R["H2a_type_ignore_only"]["est"], R["H2a_type_ignore_only"]["p"])
print("robust", R["H2a_robust"]); print("perpr", R["per_pr_broad"], R["per_pr_count"]); print("rq4", R["rq4_agent_base_useless_noqa"])
print("comp", R["composition"]["agent"]["seg"], R["composition"]["human"]["seg"]); print("sign", R["H1_sign_counts"])
