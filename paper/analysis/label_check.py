"""Label validation: automatic labels (coder 1) vs. the blind AI second coder (coder 2) on the 100-item audit,
and the sensitivity of H1 and H2a to coder 2's labels (POST_HOC).

Coder 1 = the automatic labels that the frozen detector assigned (form, codes, scope, broad). Every audit item is a
detector hit, so coder 1 says "genuine" for all 100. Coder 2 = GPT-6.1-sol through the Codex CLI, given the blind
sheet and the codebook of audit/AUDIT-INSTRUCTIONS.md (labels in audit/codex2/labels-codex-100.csv). No person
labeled any item.

Sensitivity: for each stratum (group x automatic breadth) the audit gives q = share coder 2 calls genuine and
b = share coder 2 calls genuine and broad. Every added suppression of the confirmatory sets is then weighted by
these stratum rates (expected values), and the frozen estimator and bootstrap are rerun. H1: a PR adds a genuine
suppression with probability 1 - prod(1 - q) over its added suppressions. Variant "no generated": the same with
items coder 2 marked generated or vendored counted as not genuine. Sampling error of the 100-item audit is not
propagated.
Run: python3 -I paper/analysis/label_check.py <study_dir> <paper_dir>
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
GEN = os.path.join(PAPER, "generated")
AUD = os.path.join(PAPER, "audit")
key = {r["item_id"]: r for r in csv.DictReader(open(os.path.join(AUD, "audit_key_DO_NOT_OPEN.csv"), encoding="utf-8"))}
cx = {r["item_id"]: r for r in csv.DictReader(open(os.path.join(AUD, "codex2/labels-codex-100.csv"), encoding="utf-8"))}
assert set(key) == set(cx) and len(key) == 100
KIND = {"noqa": "noqa", "type_ignore": "type_ignore", "pyright_ignore": "pyright", "pylint": "pylint", "nosec": "nosec",
        "ruff_file_noqa": "file_level", "mypy_file_ignore": "file_level"}
STRATA = ["agent_broad", "agent_targeted", "human_broad", "human_targeted"]


def kappa(pairs):
    n = len(pairs)
    if n == 0:
        return None
    po = sum(a == b for a, b in pairs) / n
    ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / n ** 2
    return None if pe == 1 else (po - pe) / (1 - pe)


items = []
for i in sorted(key):
    k, c = key[i], cx[i]
    tools = [t.strip().lower() for t in c["Q2_tool"].split(";") if t.strip()]
    coded2 = c["Q3_rule_code_given"].strip().upper() == "Y"
    scope2 = c["Q4_scope"].strip().lower()
    items.append(dict(id=i, stratum=k["stratum"], group=k["group"], auto_broad=k["auto_broad"] == "1",
                      auto_tool=KIND[k["auto_kind"]], auto_coded=k["auto_coded"] == "1", auto_scope=k["auto_scope"],
                      genuine=c["Q1_genuine_suppression"].strip().upper() == "Y",
                      q1=c["Q1_genuine_suppression"].strip().upper(),
                      generated=c["Q1b_generated_or_vendored"].strip().upper() == "Y",
                      tools=tools, tool1=tools[0] if tools else "", coded=coded2, scope=scope2,
                      broad=(not coded2) or scope2 in ("block", "file"), reason=c["Q5_reason"].strip().upper(),
                      notes=c["notes"], repo=None))
sheet = {r["item_id"]: r for r in csv.DictReader(open(os.path.join(AUD, "audit_sheet_blind.csv"), encoding="utf-8"))}
for it in items:
    it["repo"] = sheet[it["id"]]["repository"]; it["file"] = sheet[it["id"]]["file"]; it["line"] = sheet[it["id"]]["line"]


def agree(sub):
    g = [x for x in sub if x["genuine"]]
    o = dict(n=len(sub), genuine=len(g), not_genuine=sum(x["q1"] == "N" for x in sub), unsure=sum(x["q1"] == "?" for x in sub),
             generated=sum(x["generated"] for x in sub))
    for name, f1, f2 in (("tool", lambda x: x["auto_tool"], lambda x: x["auto_tool"] if x["auto_tool"] in x["tools"] else x["tool1"]),
                         ("coded", lambda x: x["auto_coded"], lambda x: x["coded"]),
                         ("scope", lambda x: x["auto_scope"], lambda x: x["scope"]),
                         ("broad", lambda x: x["auto_broad"], lambda x: x["broad"])):
        pr = [(f1(x), f2(x)) for x in g]
        o[name] = dict(agree=sum(a == b for a, b in pr), n=len(pr), kappa=kappa(pr))
    return o


R = dict(label="POST_HOC", coder1="automatic labels (frozen detector)", coder2="GPT-6.1-sol via Codex CLI, blind",
         all=agree(items), by_group={g: agree([x for x in items if x["group"] == g]) for g in ("agent", "human")},
         by_stratum={s: agree([x for x in items if x["stratum"] == s]) for s in STRATA})
# broad confusion: rows automatic, columns coder 2
conf = {}
for g in ("agent", "human", "all"):
    for ab in (True, False):
        sub = [x for x in items if (g == "all" or x["group"] == g) and x["auto_broad"] == ab]
        conf[f"{g}_{'broad' if ab else 'targeted'}"] = dict(
            broad=sum(x["genuine"] and x["broad"] for x in sub), targeted=sum(x["genuine"] and not x["broad"] for x in sub),
            not_genuine=sum(not x["genuine"] for x in sub), n=len(sub))
R["broad_confusion"] = conf
R["broad_kappa_all100"] = kappa([(x["auto_broad"], x["genuine"] and x["broad"]) for x in items])
R["disagreements"] = [dict(id=x["id"], stratum=x["stratum"], repo=x["repo"], file=x["file"], line=x["line"],
                           auto=dict(tool=x["auto_tool"], coded=x["auto_coded"], scope=x["auto_scope"], broad=x["auto_broad"]),
                           codex=dict(q1=x["q1"], tools=x["tools"], coded=x["coded"], scope=x["scope"], broad=x["broad"]),
                           notes=x["notes"])
                      for x in items if (not x["genuine"]) or x["auto_tool"] not in x["tools"] or x["auto_coded"] != x["coded"]
                      or x["auto_scope"] != x["scope"] or x["auto_broad"] != x["broad"]]
R["generated_items"] = [dict(id=x["id"], stratum=x["stratum"], repo=x["repo"], file=x["file"]) for x in items if x["generated"]]
R["q5"] = {g: dict(Counter(x["reason"] for x in items if x["group"] == g and x["genuine"])) for g in ("agent", "human")}

# ---------------------------------------------------------------- sensitivity of H1 and H2a
rate = {}
for s in STRATA:
    sub = [x for x in items if x["stratum"] == s]
    n = len(sub)
    rate[s] = dict(q=sum(x["genuine"] for x in sub) / n, b=sum(x["genuine"] and x["broad"] for x in sub) / n,
                   q_ng=sum(x["genuine"] and not x["generated"] for x in sub) / n,
                   b_ng=sum(x["genuine"] and x["broad"] and not x["generated"] for x in sub) / n)
R["stratum_rates"] = rate
repos, prs, sups, stratum = C.load_phase2(STUDY)
S = C.confirmatory_sets(prs, sups, stratum)
a1, h1, sa_a, sa_h = S["a1"], S["h1"], S["sa_a"], S["sa_h"]
st = lambda s: f"{s['group']}_{'broad' if s['broad'] else 'targeted'}"
rows = defaultdict(list)
for s in sups:
    if s["side"] == "head_added" and s["weight"] > 0:
        rows[(s["group"], s["pr_id"])].append(s)


def h1_set(qk):
    def adds(p):
        miss = 1.0
        for s in rows[(p["group"], p["pr_id"])]:
            miss *= 1 - rate[st(s)][qk]
        return 1 - miss
    return C.by_repo(a1, adds, lambda p: 1), C.by_repo(h1, adds, lambda p: 1)


def h2_set(qk, bk):
    num = lambda s: s["weight"] * rate[st(s)][bk]
    den = lambda s: s["weight"] * rate[st(s)][qk]
    return C.by_repo(sa_a, num, den), C.by_repo(sa_h, num, den)


def pooled(A, H):
    m = sorted(set(A) & set(H))
    return sum(A[r][0] for r in m) / sum(A[r][1] for r in m), sum(H[r][0] for r in m) / sum(H[r][1] for r in m)


sens = {}
# identity check: with q = b-indicator = 1 the frozen numbers come back
FROZEN = json.load(open(os.path.join(STUDY, "outputs/phase2/full1/analysis_confirmatory/summary.json")))
for name, (h1k, h2k) in dict(codex=("q", ("q", "b")), codex_no_generated=("q_ng", ("q_ng", "b_ng"))).items():
    A, H = h1_set(h1k); bt1 = C.bootstrap(A, H); pa1, ph1 = pooled(A, H)
    A, H = h2_set(*h2k); bt2 = C.bootstrap(A, H); pa2, ph2 = pooled(A, H)
    sens[name] = dict(H1=dict(est=bt1["est"], sd=bt1["sd"], p=bt1["p"], repos=bt1["repos"], agent=pa1, human=ph1),
                      H2a=dict(est=bt2["est"], sd=bt2["sd"], p=bt2["p"], repos=bt2["repos"], agent=pa2, human=ph2))
# detector fix found through the disagreements (POST_HOC): code list after a space, see space_bracket.py
fixed = {(r["group"], r["pr_id"], r["path"], int(r["line"]), r["kind"]) for r in
         csv.DictReader(open(os.path.join(AUD, "space_bracket.csv"), encoding="utf-8")) if r["space_bracket_codes"] == "1"}
fb = lambda s: s["weight"] * (s["broad"] and (s["group"], s["pr_id"], s["path"], s["line"], s["kind"]) not in fixed)
A, H = C.by_repo(sa_a, fb, lambda s: s["weight"]), C.by_repo(sa_h, fb, lambda s: s["weight"])
bt = C.bootstrap(A, H); pa, ph = pooled(A, H)
sens["space_bracket_fixed"] = dict(H2a=dict(est=bt["est"], sd=bt["sd"], p=bt["p"], repos=bt["repos"], agent=pa, human=ph),
                                   fixed_agent=sum(1 for k in fixed if k[0] == "agent"), fixed_human=sum(1 for k in fixed if k[0] == "human"))
R["sensitivity"] = sens
R["frozen"] = dict(H1=FROZEN["H1"]["estimate"], H2a=FROZEN["H2a"]["estimate"])
json.dump(R, open(os.path.join(GEN, "labels.json"), "w"), indent=1)

# ---------------------------------------------------------------- macros and table
def pct(x, d=1): return f"{100 * x:.1f}" if d == 1 else f"{100 * x:.{d}f}"
def pp(x): return f"{100 * x:+.1f}".replace("-", "$-$").replace("+", "$+$")
def kf(x): return f"{x:.2f}"


M = {}
a = R["all"]
M["LabN"] = str(a["n"]); M["LabGenuine"] = str(a["genuine"]); M["LabNotGenuine"] = str(a["not_genuine"]); M["LabUnsure"] = str(a["unsure"])
M["LabGenerated"] = str(a["generated"])
for f, F in (("tool", "Tool"), ("coded", "Coded"), ("scope", "Scope"), ("broad", "Broad")):
    M[f"Lab{F}Agree"] = str(a[f]["agree"]); M[f"Lab{F}N"] = str(a[f]["n"])
    M[f"Lab{F}Kappa"] = kf(a[f]["kappa"]) if a[f]["kappa"] is not None else "--"
for g, G in (("agent", "A"), ("human", "H")):
    b = R["by_group"][g]
    M[f"LabGenuine{G}"] = str(b["genuine"]); M[f"LabBroadAgree{G}"] = str(b["broad"]["agree"]); M[f"LabBroadN{G}"] = str(b["broad"]["n"])
    M[f"LabGenerated{G}"] = str(b["generated"])
M["LabBroadKappaAll"] = kf(R["broad_kappa_all100"])
M["LabDisagree"] = str(len(R["disagreements"]))
for name, N in (("codex", "Cx"), ("codex_no_generated", "CxNG")):
    for h, H in (("H1", "One"), ("H2a", "Twoa")):
        r = sens[name][h]
        M[f"Sens{N}{H}Est"] = pp(r["est"]); M[f"Sens{N}{H}SD"] = f"{abs(100 * r['sd']):.1f}"
        M[f"Sens{N}{H}A"] = pct(r["agent"]); M[f"Sens{N}{H}H"] = pct(r["human"]); M[f"Sens{N}{H}Repos"] = str(r["repos"])
        M[f"Sens{N}{H}P"] = "$<$\\,0.001" if r["p"] < 1e-3 else f"{r['p']:.3f}"
r = sens["space_bracket_fixed"]
M["SensFixTwoaEst"] = pp(r["H2a"]["est"]); M["SensFixTwoaSD"] = f"{abs(100 * r['H2a']['sd']):.1f}"
M["SensFixTwoaA"] = pct(r["H2a"]["agent"]); M["SensFixTwoaH"] = pct(r["H2a"]["human"])
M["SensFixTwoaP"] = "$<$\\,0.001" if r["H2a"]["p"] < 1e-3 else f"{r['H2a']['p']:.3f}"
M["SensFixNA"] = str(r["fixed_agent"]); M["SensFixNH"] = str(r["fixed_human"])
with open(os.path.join(GEN, "numbers_labels.tex"), "w") as f:
    f.write("% Generated by paper/analysis/label_check.py. Do not edit.\n")
    for k in sorted(M):
        assert k.isalpha(), k
        f.write(f"\\newcommand{{\\{k}}}{{{M[k]}}}\n")

lines = []
lab = dict(agent_broad="Agent, broad", agent_targeted="Agent, targeted", human_broad="Human, broad", human_targeted="Human, targeted")
for s in STRATA:
    b = R["by_stratum"][s]; c = conf[s]
    lines.append(f"{lab[s]} & {b['n']} & {b['genuine']} & {c['broad']} & {c['targeted']} & {b['tool']['agree']}/{b['tool']['n']} & "
                 f"{b['coded']['agree']}/{b['coded']['n']} & {b['scope']['agree']}/{b['scope']['n']} & {b['broad']['agree']}/{b['broad']['n']} & {b['generated']} \\\\")
lines.append("\\midrule")
ca = conf["all_broad"]; ct = conf["all_targeted"]
lines.append(f"All & {a['n']} & {a['genuine']} & {ca['broad'] + ct['broad']} & {ca['targeted'] + ct['targeted']} & {a['tool']['agree']}/{a['tool']['n']} & "
             f"{a['coded']['agree']}/{a['coded']['n']} & {a['scope']['agree']}/{a['scope']['n']} & {a['broad']['agree']}/{a['broad']['n']} & {a['generated']} \\\\")
lines.append(f"Cohen's $\\kappa$ & & & & & {M['LabToolKappa']} & {M['LabCodedKappa']} & {M['LabScopeKappa']} & {M['LabBroadKappa']} & \\\\")
with open(os.path.join(GEN, "tab_labels.tex"), "w") as f:
    f.write("% Generated by label_check.py\n" + "\n".join(lines) + "\n")
print("labels ok:", json.dumps({k: R["all"][k] for k in R["all"]}), "\nsens", json.dumps(sens, indent=0))
print("disagreements", len(R["disagreements"]), "generated", len(R["generated_items"]))

# rows appended to the sensitivity table (Table sens)
sr = lambda r: f"{pp(r['est'])}\\,$\\pm$\\,{abs(100 * r['sd']):.1f} & {r['repos']} & --"
L = ["\\addlinespace", "\\multicolumn{5}{l}{\\emph{Label checks (Section~\\ref{sec:labels})}} \\\\",
     f"H1, second coder's genuine rates & post hoc & {sr(sens['codex']['H1'])} \\\\",
     f"H2a, second coder's breadth rates & post hoc & {sr(sens['codex']['H2a'])} \\\\",
     f"H2a, also without generated code & post hoc & {sr(sens['codex_no_generated']['H2a'])} \\\\",
     f"H2a, codes after a space read & post hoc & {sr(sens['space_bracket_fixed']['H2a'])} \\\\"]
with open(os.path.join(GEN, "tab_sens_labels.tex"), "w") as f:
    f.write("% Generated by label_check.py\n" + "\n".join(L) + "\n")
