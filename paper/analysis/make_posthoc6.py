"""Post hoc round K (2026-12-15), predictions in paper/posthoc/PREDICTIONS-K.md (hashed first). POST HOC, agents only.
Suppressions added by agent PRs in TypeScript, JavaScript, Go, Java and Rust repositories, with Phase 1 Python as the
reference. Units: agent PRs that add >= 1 line of the language. Repository bootstrap SD (seed 20261118, 10,000 draws).
Inputs (read-only): <ml_dir>/{pr_level_ml.csv, supp_events_ml.csv}[.gz] (from mine_ml.py; shipped gzipped in
paper/posthoc/multilang/), <study>/outputs/phase1/pr_level.csv.
Outputs: <paper>/generated/{numbers_posthoc6.tex, posthoc6.json}.
Run: python3 -I paper/analysis/make_posthoc6.py <study_dir> <ml_dir> <paper_dir>
"""
import csv
import gzip
import json
import os
import random
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common as C  # noqa: E402

STUDY, ML, PAPER = (os.path.abspath(a) for a in sys.argv[1:4])
GEN = os.path.join(PAPER, "generated"); os.makedirs(GEN, exist_ok=True)
LANGS = ["py", "ts", "js", "go", "java", "rust"]
NAME = {"py": "Py", "ts": "Ts", "js": "Js", "go": "Go", "java": "Java", "rust": "Rust"}

def opencsv(name):
    """<ml_dir>/<name>, or <name>.gz as shipped in paper/posthoc/multilang/."""
    f = os.path.join(ML, name)
    return open(f) if os.path.exists(f) else gzip.open(f + ".gz", "rt")


rows = defaultdict(list)  # lang -> list of dict(repo, agent, lines, add, any, blanket, wide)
for r in csv.DictReader(opencsv("pr_level_ml.csv")):
    if int(r["added_lines"]) > 0:
        rows[r["lang"]].append(dict(repo=r["repo"], agent=r["agent"], lines=int(r["added_lines"]),
                                    add=int(r["added_sa"]), blanket=int(r["added_blanket"]), wide=int(r["added_wide"])))
for r in csv.DictReader(open(os.path.join(STUDY, "outputs", "phase1", "pr_level.csv"))):
    if int(r["py_added_lines"]) > 0:
        rows["py"].append(dict(repo=r["repo"], agent=r["agent"], lines=int(r["py_added_lines"]),
                               add=int(r["added_sa"]), blanket=int(r["added_blanket"]),
                               wide=int(r["added_block_or_file_scope"])))


def by_repo(rs):
    g = defaultdict(lambda: [0, 0, 0, 0, 0, 0])  # n_prs, n_any, add, lines, blanket, wide
    for x in rs:
        t = g[x["repo"]]
        t[0] += 1; t[1] += x["add"] > 0; t[2] += x["add"]; t[3] += x["lines"]; t[4] += x["blanket"]; t[5] += x["wide"]
    return list(g.values())


STATS = {
    "share": lambda u: 100 * sum(t[1] for t in u) / sum(t[0] for t in u),
    "kloc": lambda u: 1000 * sum(t[2] for t in u) / sum(t[3] for t in u),
    "blanket": lambda u: (100 * sum(t[4] for t in u) / s) if (s := sum(t[2] for t in u)) else None,
    "wide": lambda u: (100 * sum(t[5] for t in u) / s) if (s := sum(t[2] for t in u)) else None,
}


def boot_sd(stat, units):
    pt = stat(units)
    rng = random.Random(C.SEED); bs = []
    for _ in range(C.B):
        v = stat([units[rng.randrange(len(units))] for _ in units])
        if v is not None:
            bs.append(v)
    mu = sum(bs) / len(bs)
    return pt, (sum((x - mu) ** 2 for x in bs) / (len(bs) - 1)) ** 0.5


R = {}
for L in LANGS:
    u = by_repo(rows[L])
    R[L] = dict(prs=len(rows[L]), repos=len(u), added=sum(t[2] for t in u))
    for k, f in STATS.items():
        R[L][k], R[L][k + "_sd"] = boot_sd(f, u)
    # robustness: blanket share without the repository that adds the most blanket lines
    g = defaultdict(lambda: [0, 0])
    for x in rows[L]:
        g[x["repo"]][0] += x["blanket"]; g[x["repo"]][1] += x["add"]
    top = max(g, key=lambda k: g[k][0])
    R[L]["blanket_top_repo"] = top; R[L]["blanket_top_lines"] = g[top][0]
    R[L]["blanket_wo_top"] = 100 * (sum(v[0] for v in g.values()) - g[top][0]) / (R[L]["added"] - g[top][1])
    # by agent: share of PRs adding >= 1
    ag = defaultdict(lambda: [0, 0])
    for x in rows[L]:
        ag[x["agent"]][0] += 1; ag[x["agent"]][1] += x["add"] > 0
    R[L]["agents"] = {a: dict(prs=n, share=100 * k / n) for a, (n, k) in ag.items()}
    print(L, {k: (round(v, 2) if isinstance(v, float) else v) for k, v in R[L].items() if k != "agents"}, flush=True)

# strict vs. loose forms (net added lines), from events
ev = defaultdict(int)
for r in csv.DictReader(opencsv("supp_events_ml.csv")):
    if r["direction"] == "added":
        ev[(r["lang"], r["kind"])] += int(r["count"])
R["forms"] = {f"{a}|{b}": v for (a, b), v in sorted(ev.items())}
ts_ign, ts_exp = ev[("ts", "ts_ignore")], ev[("ts", "ts_expect_error")]
rs_allow, rs_exp = ev[("rust", "allow")], ev[("rust", "expect")]
R["ts_expect_share"] = 100 * ts_exp / (ts_exp + ts_ign)
R["rust_expect_share"] = 100 * rs_exp / (rs_exp + rs_allow)
FIVE = ["ts", "js", "go", "java", "rust"]
sh = sorted(FIVE, key=lambda L: R[L]["share"]); bl = sorted(FIVE, key=lambda L: R[L]["blanket"])
R["K1"] = all(2 <= R[L]["share"] <= 15 for L in FIVE)
R["K2"] = sh[-1] == "ts" and set(sh[:2]) == {"go", "java"}
R["K3"] = ts_ign > ts_exp
R["K4"] = set(bl[-2:]) == {"ts", "js"} and set(bl[:2]) == {"java", "rust"}
R["K5"] = all(0.5 <= R[L]["kloc"] <= 5 for L in FIVE)
R["order_share"] = sh; R["order_blanket"] = bl
json.dump(R, open(os.path.join(GEN, "posthoc6.json"), "w"), indent=1, sort_keys=True)
print({k: R[k] for k in ["K1", "K2", "K3", "K4", "K5", "order_share", "order_blanket", "ts_expect_share",
                         "rust_expect_share"]})

M = []
f1 = lambda v: f"{v:.1f}"
f2 = lambda v: f"{v:.2f}"
for L in LANGS:
    n = NAME[L]
    M += [(f"Ml{n}Prs", f"{R[L]['prs']:,}".replace(",", "{,}")), (f"Ml{n}Repos", f"{R[L]['repos']:,}".replace(",", "{,}")),
          (f"Ml{n}Share", f1(R[L]["share"])), (f"Ml{n}ShareSD", f1(R[L]["share_sd"])),
          (f"Ml{n}Kloc", f2(R[L]["kloc"])), (f"Ml{n}KlocSD", f2(R[L]["kloc_sd"])),
          (f"Ml{n}Blanket", f1(R[L]["blanket"])), (f"Ml{n}BlanketSD", f1(R[L]["blanket_sd"])),
          (f"Ml{n}Wide", f1(R[L]["wide"])), (f"Ml{n}BlanketWoTop", f1(R[L]["blanket_wo_top"])), (f"Ml{n}WideSD", f1(R[L]["wide_sd"]))]
M += [("MlTsExpectShare", f1(R["ts_expect_share"])), ("MlRustExpectShare", f1(R["rust_expect_share"])),
      ("MlTsIgnoreN", f"{ts_ign:,}".replace(",", "{,}")), ("MlTsExpectN", f"{ts_exp:,}".replace(",", "{,}")),
      ("MlPrsAll", f"{sum(R[L]['prs'] for L in FIVE):,}".replace(",", "{,}")),
      ("MlReposAll", f"{sum(R[L]['repos'] for L in FIVE):,}".replace(",", "{,}"))]
with open(os.path.join(GEN, "numbers_posthoc6.tex"), "w") as fh:
    fh.write("% generated by make_posthoc6.py (post hoc round K)\n")
    for k, v in M:
        fh.write(f"\\newcommand{{\\{k}}}{{{v}}}\n")
