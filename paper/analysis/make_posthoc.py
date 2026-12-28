"""Post hoc checks added on 2026-12-09 (manuscript revision). Every quantity here is POST_HOC: not named in the frozen
DESIGN.md, computed after the confirmatory results were known, and reported without a decision word.

1. H1 eligibility and size. Agent PRs entered AIDev's agent table only if they touch a Python file; the AIDev human
   PRs have no patches, so the human sample could not be filtered that way, and some human PRs add no Python line.
   We rerun the frozen H1 estimator (a) on PRs that add >= 1 non-blank Python line, (b) the same among merged PRs,
   (c) as a rate per 1,000 added Python lines, (d) within size quintiles and standardized to the human size mix, and
   (e) leaving out one repository at a time and the four repositories with the most agent PRs.
2. H1 per form: share of PRs (adding >= 1 Python line) that add >= 1 suppression of a given form.
3. Rule codes: the most frequent rule codes among coded added suppressions in the H2a units.

Inputs (read-only): <study>/outputs/phase2/full1/. Outputs: <paper>/generated/{numbers_posthoc.tex, tab_h1size.tex,
tab_codes.tex, fig_size.tex, posthoc.json}. Same seed and resample count as the frozen bootstrap.
Run: python3 -I paper/analysis/make_posthoc.py <study_dir> <paper_dir>
"""
import json
import os
import random
import sys
from collections import Counter, defaultdict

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
merged = lambda p: p.get("merged") == "1"


def pct(x, d=1):
    return f"{100 * x:.{d}f}"


def pp(x, d=1):
    return f"{100 * x:+.{d}f}".replace("-", "$-$").replace("+", "$+$")


def sd_(x, d=1):
    return f"{abs(100 * x):.{d}f}"


def num(n):
    return f"{int(round(n)):,}"


def pfmt(p):
    return "$<$\\,0.001" if p < 1e-3 else f"{p:.3f}"  # 10,000 resamples: no finer resolution


def mac(k, v):
    assert k.isalpha(), k
    MAC[k] = v


def h1_on(ag, hu):
    """Frozen H1 estimator and bootstrap on given PR lists; adds pooled matched shares."""
    A, Hh = C.by_repo(ag, adds, one), C.by_repo(hu, adds, one)
    b = C.bootstrap(A, Hh)
    m = sorted(set(A) & set(Hh))
    b["agent"] = sum(A[r][0] for r in m) / sum(A[r][1] for r in m)
    b["human"] = sum(Hh[r][0] for r in m) / sum(Hh[r][1] for r in m)
    b["n_agent"] = sum(A[r][1] for r in m); b["n_human"] = sum(Hh[r][1] for r in m)
    return b, A, Hh, m


# ------------------------------------------------------------------------------------------- 1. eligibility, size
R["sizes"] = {}
for g, rows in (("agent", a1), ("human", h1)):
    L = sorted(lines(p) for p in rows)
    R["sizes"][g] = dict(n=len(rows), no_py_line=sum(1 for p in rows if not haspy(p)),
                         no_py_file=sum(1 for p in rows if p.get("n_py_files", 0) == 0),
                         median_lines=L[len(L) // 2], merged=sum(map(merged, rows)))
    Lp = sorted(lines(p) for p in rows if haspy(p))
    R["sizes"][g]["median_lines_py"] = Lp[len(Lp) // 2]

conf, _, _, _ = h1_on(a1, h1)
R["H1_conf"] = conf
apy, hpy = [p for p in a1 if haspy(p)], [p for p in h1 if haspy(p)]
R["H1_py"], A_py, H_py, m_py = h1_on(apy, hpy)
R["H1_py_merged"], _, _, _ = h1_on([p for p in apy if merged(p)], [p for p in hpy if merged(p)])

# rate per 1,000 added Python lines (all H1 PRs; PRs without added lines add 0 to both sums)
A = C.by_repo(a1, lambda p: p.get("added_sa", 0), lambda p: lines(p) / 1000)
Hh = C.by_repo(h1, lambda p: p.get("added_sa", 0), lambda p: lines(p) / 1000)
b = C.bootstrap(A, Hh); m = sorted(set(A) & set(Hh))
b["agent"] = sum(A[r][0] for r in m) / sum(A[r][1] for r in m); b["human"] = sum(Hh[r][0] for r in m) / sum(Hh[r][1] for r in m)
b["n_agent"] = sum(1 for p in a1 if p["repo"] in set(m) and haspy(p)); b["n_human"] = sum(1 for p in h1 if p["repo"] in set(m) and haspy(p))
R["per_kloc"] = b

# size quintiles of the pooled PRs that add >= 1 Python line (cut points fixed on the full sample)
pool = sorted(lines(p) for p in apy + hpy)
cuts = [pool[int(len(pool) * k / 5)] for k in range(1, 5)]


def qbin(x):
    for i, c in enumerate(cuts):
        if x <= c:
            return i
    return len(cuts)


edges = [1] + [c + 1 for c in cuts]
labels = [f"{edges[i]:,}--{cuts[i]:,}" if i < len(cuts) else f"$>${cuts[-1]:,}" for i in range(5)]
R["quintiles"] = []
for k in range(5):
    ag = [p for p in apy if qbin(lines(p)) == k]; hu = [p for p in hpy if qbin(lines(p)) == k]
    QA, QH = C.by_repo(ag, adds, one), C.by_repo(hu, adds, one)
    b = C.bootstrap(QA, QH)
    mk = set(QA) & set(QH)  # shares on the repositories with both groups in this quintile, as the estimate
    ag = [p for p in ag if p["repo"] in mk]; hu = [p for p in hu if p["repo"] in mk]
    R["quintiles"].append(dict(label=labels[k], n_agent=len(ag), n_human=len(hu),
                               agent=sum(map(adds, ag)) / len(ag), human=sum(map(adds, hu)) / len(hu),
                               est=b["est"], sd=b["sd"], p=b["p"], repos=b["repos"]))

# standardized difference: agent quintile rates weighted by the human size mix, minus the human rate.
# Repository-clustered bootstrap over the matched repositories of R["H1_py"], same seed and B.
cell = defaultdict(lambda: [[0, 0] for _ in range(5)])  # (repo, group) -> per-quintile [adders, PRs]
for g, rows in (("a", apy), ("h", hpy)):
    for p in rows:
        c = cell[(p["repo"], g)][qbin(lines(p))]
        c[0] += adds(p); c[1] += 1


def std_diff(rs):
    ca = [[0, 0] for _ in range(5)]; ch = [[0, 0] for _ in range(5)]
    for r in rs:
        for k in range(5):
            for tgt, g in ((ca, "a"), (ch, "h")):
                tgt[k][0] += cell[(r, g)][k][0]; tgt[k][1] += cell[(r, g)][k][1]
    nh = sum(c[1] for c in ch)
    ks = [k for k in range(5) if ca[k][1] and ch[k][1]]
    if not ks or nh == 0:
        return None
    wsum = sum(ch[k][1] for k in ks)
    ag = sum(ch[k][1] / wsum * ca[k][0] / ca[k][1] for k in ks)
    hu = sum(ch[k][1] / wsum * ch[k][0] / ch[k][1] for k in ks)
    return ag - hu, ag, hu


pt = std_diff(m_py)
rng = random.Random(C.SEED); bs = []
for _ in range(C.B):
    v = std_diff([m_py[rng.randrange(len(m_py))] for _ in m_py])
    if v is not None:
        bs.append(v[0])
mu = sum(bs) / len(bs)
sd = (sum((x - mu) ** 2 for x in bs) / (len(bs) - 1)) ** 0.5
cen = [x - pt[0] for x in bs]
p = min(1.0, 2 * min(sum(c >= abs(pt[0]) for c in cen), sum(c <= -abs(pt[0]) for c in cen)) / len(bs))
R["H1_std"] = dict(est=pt[0], agent=pt[1], human=pt[2], sd=sd, p=p, repos=len(m_py))

# robustness by repository (confirmatory H1 units and PRs with >= 1 Python line)
for key, (ag, hu) in (("conf", (a1, h1)), ("py", (apy, hpy))):
    _, A, Hh, m = h1_on(ag, hu)
    est = lambda rs: sum(A[r][0] for r in rs) / sum(A[r][1] for r in rs) - sum(Hh[r][0] for r in rs) / sum(Hh[r][1] for r in rs)
    loo = [est([x for x in m if x != r]) for r in m]
    top4 = [r for _, r in sorted(((A[r][1], r) for r in m), reverse=True)[:4]]
    rest = [x for x in m if x not in top4]
    b4 = C.bootstrap({k: A[k] for k in rest}, {k: Hh[k] for k in rest})
    R[f"H1_robust_{key}"] = dict(loo_min=min(loo), loo_max=max(loo), top4_agent_share=sum(A[r][1] for r in top4) / sum(A[r][1] for r in m),
                                 drop4=dict(est=b4["est"], sd=b4["sd"], p=b4["p"], repos=b4["repos"]))

# ------------------------------------------------------------------------------------------- 2. H1 per form
FORMS = [("type_ignore", ("type_ignore",)), ("noqa", ("noqa",)), ("other", ("pyright_ignore", "pylint", "nosec", "ruff_file_noqa", "mypy_file_ignore"))]
kinds_by_pr = defaultdict(set)
for s in sups:
    if s["side"] == "head_added":
        kinds_by_pr[(s["group"], s["pr_id"])].add(s["kind"])
R["H1_form"] = {}
for nm, ks in FORMS:
    f = lambda p, ks=ks: int(bool(kinds_by_pr[(p["group"], p["pr_id"])] & set(ks)) and adds(p))
    A, Hh = C.by_repo(apy, f, one), C.by_repo(hpy, f, one)
    b = C.bootstrap(A, Hh); m = sorted(set(A) & set(Hh))
    b["agent"] = sum(A[r][0] for r in m) / sum(A[r][1] for r in m); b["human"] = sum(Hh[r][0] for r in m) / sum(Hh[r][1] for r in m)
    R["H1_form"][nm] = b

# ------------------------------------------------------------------------------------------- 3. rule codes (H2a units)
def codes(rows):
    c = Counter(); rep = defaultdict(set)
    for s in rows:
        if s["coded"]:
            for code in s["codes"].split(","):
                code = code.strip()
                if code:
                    c[(s["kind"], code)] += s["weight"]; rep[(s["kind"], code)].add(s["repo"])
    return c, rep


ca, ra = codes(sa_a); ch, rh = codes(sa_h)
R["codes"] = dict(agent_total=sum(ca.values()), human_total=sum(ch.values()),
                  agent_top=[(k[0], k[1], v, len(ra[k]), ch.get(k, 0)) for k, v in ca.most_common(10)],
                  human_top=[(k[0], k[1], v, len(rh[k])) for k, v in ch.most_common(5)])
TC = {"type_ignore": "type: ignore", "noqa": "noqa", "pylint": "pylint", "pyright_ignore": "pyright", "nosec": "nosec"}
union = sum(v for (k, c), v in ca.items() if k == "type_ignore" and c in ("union-attr", "attr-defined", "arg-type", "assignment", "return-value"))
R["codes"]["agent_type_checker_core"] = union

# ------------------------------------------------------------------------------------------- 4. H2a label error budget
# How many matched-set human suppressions (weighted) would have to be wrongly labeled broad, or agent suppressions
# wrongly labeled targeted, for the point estimate to reach the frozen smallest effect of interest (-10 pp)?
broad = lambda s: s["weight"] * s["broad"]
A2, H2 = C.by_repo(sa_a, broad, lambda s: s["weight"]), C.by_repo(sa_h, broad, lambda s: s["weight"])
m2 = sorted(set(A2) & set(H2))
an, ad = sum(A2[r][0] for r in m2), sum(A2[r][1] for r in m2)
hn, hd = sum(H2[r][0] for r in m2), sum(H2[r][1] for r in m2)
R["H2a_budget"] = dict(agent=an / ad, human=hn / hd, agent_den=ad, human_den=hd, human_broad=hn,
                       flips_human=(hn / hd - (an / ad + 0.10)) * hd, flips_agent=((hn / hd - 0.10) - an / ad) * ad)

json.dump(R, open(os.path.join(GEN, "posthoc.json"), "w"), indent=1, default=str)

# ------------------------------------------------------------------------------------------- macros
z = R["sizes"]
mac("SzNoPyH", num(z["human"]["no_py_line"])); mac("SzNoPyA", num(z["agent"]["no_py_line"]))
mac("SzNoPyShareH", pct(z["human"]["no_py_line"] / z["human"]["n"], 0)); mac("SzNoPyShareA", pct(z["agent"]["no_py_line"] / z["agent"]["n"], 0))
mac("SzNoPyFileH", num(z["human"]["no_py_file"]))
mac("SzMedA", num(z["agent"]["median_lines"])); mac("SzMedH", num(z["human"]["median_lines"]))
mac("SzMedPyA", num(z["agent"]["median_lines_py"])); mac("SzMedPyH", num(z["human"]["median_lines_py"]))
mac("SzMergedA", pct(z["agent"]["merged"] / z["agent"]["n"], 0)); mac("SzMergedH", pct(z["human"]["merged"] / z["human"]["n"], 0))
for key, nm in (("H1_py", "Py"), ("H1_py_merged", "PyMerged")):
    r = R[key]
    mac(f"HOne{nm}A", pct(r["agent"])); mac(f"HOne{nm}H", pct(r["human"])); mac(f"HOne{nm}Est", pp(r["est"]))
    mac(f"HOne{nm}SD", sd_(r["sd"])); mac(f"HOne{nm}P", pfmt(r["p"])); mac(f"HOne{nm}Repos", str(r["repos"]))
    mac(f"HOne{nm}NA", num(r["n_agent"])); mac(f"HOne{nm}NH", num(r["n_human"]))
r = R["per_kloc"]
mac("KlocA", f"{r['agent']:.2f}"); mac("KlocH", f"{r['human']:.2f}"); mac("KlocEst", f"{r['est']:+.2f}".replace("+", "$+$").replace("-", "$-$"))
mac("KlocSD", f"{r['sd']:.2f}"); mac("KlocP", pfmt(r["p"])); mac("KlocRepos", str(r["repos"]))
r = R["H1_std"]
mac("StdA", pct(r["agent"])); mac("StdH", pct(r["human"])); mac("StdEst", pp(r["est"])); mac("StdSD", sd_(r["sd"]))
mac("StdP", pfmt(r["p"])); mac("StdRepos", str(r["repos"]))
q = R["quintiles"]
mac("QTopA", pct(q[-1]["agent"])); mac("QTopH", pct(q[-1]["human"])); mac("QTopEst", pp(q[-1]["est"])); mac("QTopSD", sd_(q[-1]["sd"]))
mac("QTopCut", num(cuts[-1])); mac("QLowCut", num(cuts[0]))
for key, nm in (("H1_robust_conf", "Conf"), ("H1_robust_py", "Py")):
    r = R[key]
    mac(f"RobOne{nm}LooMin", pp(r["loo_min"])); mac(f"RobOne{nm}LooMax", pp(r["loo_max"]))
    mac(f"RobOne{nm}DropEst", pp(r["drop4"]["est"])); mac(f"RobOne{nm}DropSD", sd_(r["drop4"]["sd"]))
    mac(f"RobOne{nm}DropP", pfmt(r["drop4"]["p"])); mac(f"RobOne{nm}TopShare", pct(r["top4_agent_share"], 0))
for nm, M in (("type_ignore", "TI"), ("noqa", "Noqa"), ("other", "Other")):
    r = R["H1_form"][nm]
    mac(f"Form{M}A", pct(r["agent"])); mac(f"Form{M}H", pct(r["human"])); mac(f"Form{M}Est", pp(r["est"]))
    mac(f"Form{M}SD", sd_(r["sd"])); mac(f"Form{M}P", pfmt(r["p"]))
c = R["codes"]
mac("CodesUnion", num(ca[("type_ignore", "union-attr")])); mac("CodesUnionRepos", str(len(ra[("type_ignore", "union-attr")])))
mac("CodesA", num(c["agent_total"])); mac("CodesH", num(c["human_total"]))
mac("CodesTypeCore", num(c["agent_type_checker_core"])); mac("CodesTypeCoreShare", pct(c["agent_type_checker_core"] / c["agent_total"], 0))
r = R["H2a_budget"]
mac("FlipH", num(r["flips_human"])); mac("FlipHShare", pct(r["flips_human"] / r["human_broad"], 0)); mac("FlipA", num(r["flips_agent"]))
mac("FlipHDen", num(r["human_den"])); mac("FlipHBroad", num(r["human_broad"]))
mac("RiskRatio", f"{R['H1_conf']['agent'] / R['H1_conf']['human']:.1f}")
mac("RiskRatioPy", f"{R['H1_py']['agent'] / R['H1_py']['human']:.1f}")
with open(os.path.join(GEN, "numbers_posthoc.tex"), "w") as f:
    f.write("% Generated by paper/analysis/make_posthoc.py. Do not edit.\n")
    for k in sorted(MAC):
        f.write(f"\\newcommand{{\\{k}}}{{{MAC[k]}}}\n")

# ------------------------------------------------------------------------------------------- table: H1 eligibility and size
def row(name, r, a, h, diff, nA, nH):
    return f"{name} & {a} & {h} & {diff} & {pfmt(r['p'])} & {r['repos']} & {nA} / {nH} \\\\"


T = ["% Generated by make_posthoc.py"]
r = R["H1_conf"]
T.append(row("Confirmatory H1 (all sampled PRs)", r, pct(r["agent"]), pct(r["human"]), f"{pp(r['est'])}\\,$\\pm$\\,{sd_(r['sd'])}",
             num(r["n_agent"]), num(r["n_human"])))
r = R["H1_py"]
T.append(row("PRs that add $\\geq$1 Python line", r, pct(r["agent"]), pct(r["human"]), f"{pp(r['est'])}\\,$\\pm$\\,{sd_(r['sd'])}",
             num(r["n_agent"]), num(r["n_human"])))
r = R["H1_py_merged"]
T.append(row("\\quad and merged", r, pct(r["agent"]), pct(r["human"]), f"{pp(r['est'])}\\,$\\pm$\\,{sd_(r['sd'])}",
             num(r["n_agent"]), num(r["n_human"])))
r = R["H1_std"]
T.append(row("\\quad standardized to the human size mix", r, pct(r["agent"]), pct(r["human"]), f"{pp(r['est'])}\\,$\\pm$\\,{sd_(r['sd'])}",
             num(R["H1_py"]["n_agent"]), num(R["H1_py"]["n_human"])))
r = R["per_kloc"]
T.append(row("Suppressions per 1,000 added lines", r, f"{r['agent']:.2f}", f"{r['human']:.2f}",
             f"{r['est']:+.2f}\\,$\\pm$\\,{r['sd']:.2f}".replace("+", "$+$").replace("-", "$-$"), num(r["n_agent"]), num(r["n_human"])))
T.append("\\addlinespace")
T.append("\\multicolumn{7}{@{}l}{\\emph{PRs that add $\\geq$1 Python line, by size quintile (added Python lines)}} \\\\")
for qq in R["quintiles"]:
    T.append(row(f"\\quad {qq['label']} lines", qq, pct(qq["agent"]), pct(qq["human"]), f"{pp(qq['est'])}\\,$\\pm$\\,{sd_(qq['sd'])}",
                 num(qq["n_agent"]), num(qq["n_human"])))
T.append("\\addlinespace")
T.append("\\multicolumn{7}{@{}l}{\\emph{PRs that add $\\geq$1 Python line, by form of the added suppression}} \\\\")
for nm, lab in (("type_ignore", "\\texttt{type: ignore}"), ("noqa", "\\texttt{noqa}"), ("other", "other forms")):
    r = R["H1_form"][nm]
    T.append(row(f"\\quad {lab}", r, pct(r["agent"]), pct(r["human"]), f"{pp(r['est'])}\\,$\\pm$\\,{sd_(r['sd'])}",
                 num(R["H1_py"]["n_agent"]), num(R["H1_py"]["n_human"])))
T.append("\\addlinespace")
T.append("\\multicolumn{7}{@{}l}{\\emph{Repository robustness}} \\\\")
for key, lab in (("H1_robust_conf", "all PRs"), ("H1_robust_py", "Python PRs")):
    r = R[key]
    T.append(f"\\quad Leave one repo out ({lab}) & & & {pp(r['loo_min'])} to {pp(r['loo_max'])} & & & \\\\")
    d = r["drop4"]
    T.append(f"\\quad Without 4 largest agent repos ({lab}) & & & {pp(d['est'])}\\,$\\pm$\\,{sd_(d['sd'])} & {pfmt(d['p'])} & {d['repos']} & \\\\")
open(os.path.join(GEN, "tab_h1size.tex"), "w").write("\n".join(T) + "\n")

# ------------------------------------------------------------------------------------------- table: rule codes
T = ["% Generated by make_posthoc.py"]
for kind, code, v, nrep, vh in c["agent_top"]:
    T.append(f"\\texttt{{{TC[kind]}}} & \\texttt{{{code}}} & {num(v)} & {nrep} & {num(vh)} \\\\")
T.append("\\midrule")
T.append(f"\\multicolumn{{2}}{{@{{}}l}}{{All codes}} & {num(c['agent_total'])} & {len({s['repo'] for s in sa_a if s['coded']})} & {num(c['human_total'])} \\\\")
open(os.path.join(GEN, "tab_codes.tex"), "w").write("\n".join(T) + "\n")

# ------------------------------------------------------------------------------------------- figure: H1 by size
HEAD = "% Generated by paper/analysis/make_posthoc.py from the frozen outputs. Do not edit.\n"
xs = list(range(1, 6))
ymax = 10 * (int(max(max(qq["agent"], qq["human"]) for qq in q) * 10) + 1)
F = [HEAD, r"\begin{tikzpicture}[font=\figfont]",
     r"\begin{axis}[scale only axis, width=0.80\linewidth, height=3.4cm, axis lines*=left, axis line style={hsText, line width=0.6pt},"
     r" tick style={hsText}, xmin=0.5, xmax=5.5, ymin=0, ymax=%d, xtick={1,2,3,4,5}," % ymax,
     r" xticklabels={%s}," % ",".join("{%s}" % qq["label"].replace("--", "--").replace("$>$", "$>$") for qq in q),
     r" xlabel={Added Python lines in the PR (size quintile)}, ylabel={Share of PRs (\%)},"
     r" ymajorgrids, grid style={hsLight, line width=0.3pt},"
     r" legend style={draw=none, at={(0.02,0.98)}, anchor=north west, font=\figfont}, legend cell align=left]"]
F.append(r"\addplot[hsBlueDk, line width=1.0pt, mark=*, mark size=2.2pt] coordinates {%s};" % " ".join(
    "(%d,%.2f)" % (x, 100 * qq["agent"]) for x, qq in zip(xs, q)))
F.append(r"\addlegendentry{Agent PRs}")
F.append(r"\addplot[hsText, line width=1.0pt, dashed, mark=square*, mark size=2.0pt, mark options={solid, fill=white}] coordinates {%s};" % " ".join(
    "(%d,%.2f)" % (x, 100 * qq["human"]) for x, qq in zip(xs, q)))
F.append(r"\addlegendentry{Human PRs}")
F += [r"\end{axis}", r"\end{tikzpicture}"]
open(os.path.join(GEN, "fig_size.tex"), "w").write("\n".join(F) + "\n")

print("posthoc ok:", len(MAC), "macros")
for k in ("H1_conf", "H1_py", "H1_py_merged", "per_kloc", "H1_std"):
    r = R[k]; print(k, {x: (round(r[x], 4) if isinstance(r[x], float) else r[x]) for x in ("est", "sd", "p", "repos", "agent", "human") if x in r})
print("quintiles", [(qq["label"], qq["n_agent"], qq["n_human"], round(qq["agent"], 3), round(qq["human"], 3), round(qq["est"], 3), round(qq["sd"], 3)) for qq in q])
print("robust", R["H1_robust_conf"], R["H1_robust_py"])
print("form", {k: (round(v["agent"], 3), round(v["human"], 3), round(v["est"], 3), round(v["sd"], 3), round(v["p"], 4)) for k, v in R["H1_form"].items()})
print("codes", R["codes"])
