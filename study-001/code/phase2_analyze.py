"""Phase 2 analysis.

Mode `pilot`: availability/coverage only (PR resolution, checker coverage, decidable rates, timing, disk) and
agent-side useless-at-birth descriptives. It deliberately does NOT compute any human-group rate or agent-vs-human
contrast (those are confirmatory, DESIGN §8, and only run in mode `confirmatory` on the full sample).

Run: <venv>/bin/python -I code/phase2_analyze.py <study_dir> <run_id> pilot|confirmatory
"""
import glob, json, os, sys
from collections import Counter, defaultdict

STUDY = os.path.abspath(sys.argv[1]); RUN = sys.argv[2]; MODE = sys.argv[3]
sys.path.insert(0, os.path.join(STUDY, "code"))
import stats  # noqa: E402

BASE = os.path.join(STUDY, "outputs/phase2", RUN)
OUT = os.path.join(BASE, f"analysis_{MODE}"); os.makedirs(OUT, exist_ok=False)
repos, prs, sups = [], [], []
for d in sorted(glob.glob(os.path.join(BASE, "repos/*"))):
    repo = os.path.basename(d)
    if not os.path.exists(os.path.join(d, "repo.json")):
        continue  # repo not finished (run stopped): its buffered supps.jsonl may be incomplete
    repos.append(json.load(open(os.path.join(d, "repo.json"))))
    for fn, lst in (("prs.jsonl", prs), ("supps.jsonl", sups)):
        p = os.path.join(d, fn)
        if os.path.exists(p):
            for line in open(p):
                r = json.loads(line); r["repo"] = repo; lst.append(r)
stratum = {r["full_name"].replace("/", "__"): r["stratum"] for r in repos}
res = dict(run=RUN, mode=MODE, repos=len(repos), repo_status=dict(Counter(r.get("status") for r in repos)),
           repo_seconds_total=sum(r.get("seconds", 0) for r in repos),
           repo_bytes_total=sum(r.get("git_dir_bytes", 0) for r in repos),
           pr_status=dict(Counter(f"{p['group']}:{p.get('status')}" for p in prs)),
           base_method=dict(Counter(p.get("base_method") for p in prs if p.get("status") == "done")),
           head_differs_from_aidev=sum(1 for p in prs if p.get("head_ref_differs_from_aidev")),
           checked_prs=dict(Counter(p["group"] for p in prs if p.get("checked"))),
           container_seconds_total=round(sum(p.get("container_s", 0) for p in prs), 1),
           container_rc=dict(Counter(p.get("container_rc") for p in prs if p.get("checked"))))
if MODE == "pilot":
    ag = [s for s in sups if s["group"] == "agent" and s["side"] == "head_added"]
    res["agent_added_label_by_kind"] = {k: dict(Counter(s["label"] for s in ag if s["kind"] == k))
                                         for k in sorted({s["kind"] for s in ag})}
    res["agent_base_existing_label_by_kind"] = {k: dict(Counter(s["label"] for s in sups if s["group"] == "agent"
                                                               and s["side"] == "base_existing" and s["kind"] == k))
                                                for k in sorted({s["kind"] for s in sups})}
    dec = [s for s in ag if s["kind"] in ("noqa", "pylint") and s["label"] in ("useful", "useless", "partially_useless")]
    res["agent_added_ruff_pylint_decidable"] = len(dec)
    res["agent_added_ruff_pylint_useless_share_PILOT"] = round(sum(s["weight"] for s in dec if s["label"] == "useless") /
                                                               max(1e-9, sum(s["weight"] for s in dec)), 4) if dec else None
    res["human_note"] = "human-group rates intentionally not computed in pilot mode (confirmatory, DESIGN §8)"
else:
    H = {r for r, s in stratum.items() if s == "H"}
    def by_repo(rows, num, den):
        d = defaultdict(lambda: [0.0, 0.0])
        for r in rows:
            d[r["repo"]][0] += num(r); d[r["repo"]][1] += den(r)
        return {k: tuple(v) for k, v in d.items() if v[1] > 0}
    done = [p for p in prs if p.get("status") == "done" and p["repo"] in H]
    a1 = [p for p in done if p["group"] == "agent" and p["role"] in ("agent_any", "agent_both")]
    h1 = [p for p in done if p["group"] == "human"]
    out = {}
    A = by_repo(a1, lambda p: int(p.get("added_sa", 0) > 0), lambda p: 1); Hh = by_repo(h1, lambda p: int(p.get("added_sa", 0) > 0), lambda p: 1)
    out["H1"] = stats.cluster_bootstrap_diff(A, Hh) + (len(a1), len(h1))
    agent_supp_prs = {p["pr_id"] for p in done if p["group"] == "agent" and p["role"] in ("agent_supp", "agent_both")}
    human_prs = {p["pr_id"] for p in h1}
    sa = [s for s in sups if s["side"] == "head_added" and s["repo"] in H]
    sa_a = [s for s in sa if s["group"] == "agent" and s["pr_id"] in agent_supp_prs]
    sa_h = [s for s in sa if s["group"] == "human" and s["pr_id"] in human_prs]
    A = by_repo(sa_a, lambda s: s["weight"] * s["broad"], lambda s: s["weight"]); Hh = by_repo(sa_h, lambda s: s["weight"] * s["broad"], lambda s: s["weight"])
    out["H2a"] = stats.cluster_bootstrap_diff(A, Hh) + (len(sa_a), len(sa_h))
    # amendment A2: primary H2b = ruff RUF100 on noqa only; pylint secondary; mypy not evaluable without dependencies
    def useless_cmp(kinds):
        dec = lambda s: s["kind"] in kinds and s["label"] in ("useful", "useless", "partially_useless")
        da, dh = [s for s in sa_a if dec(s)], [s for s in sa_h if dec(s)]
        A = by_repo(da, lambda s: s["weight"] * (s["label"] == "useless"), lambda s: s["weight"])
        Hh = by_repo(dh, lambda s: s["weight"] * (s["label"] == "useless"), lambda s: s["weight"])
        if not (set(A) & set(Hh)):
            return (None, None, None, 1.0, 0, len(da), len(dh))
        return stats.cluster_bootstrap_diff(A, Hh) + (len(da), len(dh))
    out["H2b"] = useless_cmp(("noqa",))
    sec = useless_cmp(("pylint",))
    res["secondary_pylint_useless_diff"] = dict(zip(["estimate", "lo", "hi", "p", "matched_repos", "n_agent", "n_human"], sec))
    res["mypy"] = "not evaluable without dependencies (amendment A2); labels kept in supps.jsonl, not analysed"
    und = lambda rows: sum(1 for s in rows if s["kind"] == "noqa" and s["label"] == "undecidable") / max(1, sum(1 for s in rows if s["kind"] == "noqa"))
    res["noqa_undecidable_share"] = dict(agent=round(und(sa_a), 4), human=round(und(sa_h), 4))
    # descriptive pooled shares per arm (context for the contrasts)
    pool = lambda rows, num, den: round(sum(num(r) for r in rows) / max(1e-9, sum(den(r) for r in rows)), 4)
    res["arm_shares"] = dict(
        pr_adds_sa=dict(agent=pool(a1, lambda p: int(p.get("added_sa", 0) > 0), lambda p: 1), human=pool(h1, lambda p: int(p.get("added_sa", 0) > 0), lambda p: 1)),
        broad=dict(agent=pool(sa_a, lambda s: s["weight"] * s["broad"], lambda s: s["weight"]), human=pool(sa_h, lambda s: s["weight"] * s["broad"], lambda s: s["weight"])),
        noqa_useless=dict(agent=pool([s for s in sa_a if s["kind"] == "noqa" and s["label"] != "undecidable"], lambda s: s["weight"] * (s["label"] == "useless"), lambda s: s["weight"]),
                          human=pool([s for s in sa_h if s["kind"] == "noqa" and s["label"] != "undecidable"], lambda s: s["weight"] * (s["label"] == "useless"), lambda s: s["weight"])))
    # amendment A1: exclusions per arm / agent (all repos and stratum H)
    def excl(rows):
        c = defaultdict(lambda: [0, 0])
        for p in rows:
            if p.get("status") in ("done", "excluded_size"):
                k = "human" if p["group"] == "human" else p["agent"]
                c[k][1] += 1; c[k][0] += p["status"] == "excluded_size"
                c["agent_all" if p["group"] == "agent" else "human_all"][1] += 0
        return {k: dict(excluded=v[0], total=v[1], share=round(v[0] / v[1], 4) if v[1] else None) for k, v in c.items()}
    res["size_exclusions_all_repos"] = excl(prs)
    res["size_exclusions_stratum_H"] = excl([p for p in prs if p["repo"] in H])
    for arm in ("agent", "human"):
        rows = [p for p in prs if p["group"] == arm and p.get("status") in ("done", "excluded_size")]
        res[f"size_exclusions_{arm}_arm"] = dict(excluded=sum(p["status"] == "excluded_size" for p in rows), total=len(rows))
    padj = stats.holm([out[h][3] for h in ("H1", "H2a", "H2b")])
    spec = dict(H1=(0.01, -1, 30), H2a=(0.10, 1, 30), H2b=(0.10, 1, 30))
    for i, h in enumerate(("H1", "H2a", "H2b")):
        est, lo, hi, p, nrep, na, nh = out[h]; sesoi, sign, nmin = spec[h]
        informative = nrep >= 14 and (h == "H1" or (na >= nmin and nh >= nmin))
        if h == "H2b":
            informative = informative and und(sa_a) <= 0.2 and und(sa_h) <= 0.2
        res[h] = dict(estimate=est, ci=[lo, hi], p=p, p_holm=padj[i], matched_repos=nrep, n_agent=na, n_human=nh,
                      decision=stats.decide(est, lo, hi, padj[i], sesoi, sign, informative))
json.dump(res, open(os.path.join(OUT, "summary.json"), "x"), indent=1, default=str)
print(json.dumps(res, indent=1, default=str))
