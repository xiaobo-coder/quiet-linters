"""Phase 1 descriptive summary (agent PRs only). Writes outputs/phase1_summary/ (create-only) and REPORT-phase1.md.

Run: <venv>/bin/python -I code/phase1_report.py <study_dir>
"""
import csv, json, os, sys
from collections import Counter, defaultdict

STUDY = os.path.abspath(sys.argv[1])
sys.path.insert(0, os.path.join(STUDY, "code"))
from stats import cluster_bootstrap_ci  # noqa: E402

IN = os.path.join(STUDY, "outputs/phase1"); OUT = os.path.join(STUDY, "outputs/phase1_summary")
os.makedirs(OUT, exist_ok=False)
AGENTS = ["Claude_Code", "OpenAI_Codex", "Copilot", "Cursor", "Devin", "Google_Jules"]
prs = list(csv.DictReader(open(os.path.join(IN, "pr_level.csv"))))
rev = {r["pr_id"]: r for r in csv.DictReader(open(os.path.join(IN, "review_level.csv")))}
ev = list(csv.DictReader(open(os.path.join(IN, "supp_events.csv"))))
I = lambda x: int(float(x))


def ci_prop(rows, num, den=lambda r: 1):
    by = defaultdict(lambda: [0, 0])
    for r in rows:
        d = den(r)
        if d:
            by[r["repo"]][0] += num(r); by[r["repo"]][1] += d
    if not by or sum(v[1] for v in by.values()) == 0:
        return None
    p, lo, hi = cluster_bootstrap_ci({k: tuple(v) for k, v in by.items()}, B=1000)
    return dict(est=round(p, 4), lo=round(lo, 4), hi=round(hi, 4), n=sum(v[1] for v in by.values()), repos=len(by))


def summarize(rows, evrows):
    s = {}
    s["prs"] = len(rows); s["repos"] = len({r["repo"] for r in rows})
    s["patch_incomplete_share"] = round(sum(I(r["patch_incomplete"]) for r in rows) / max(1, len(rows)), 4)
    s["pr_adds_sa"] = ci_prop(rows, lambda r: int(I(r["added_sa"]) > 0))
    added = sum(I(r["added_sa"]) for r in rows); kloc = sum(I(r["py_added_lines"]) for r in rows) / 1000
    s["added_sa_total"] = added; s["added_py_kloc"] = round(kloc, 1)
    s["added_sa_per_kloc"] = round(added / kloc, 3) if kloc else None
    s["broad_share_of_added"] = ci_prop(rows, lambda r: I(r["added_broad"]), lambda r: I(r["added_sa"]))
    s["blanket_share_of_added"] = ci_prop(rows, lambda r: I(r["added_blanket"]), lambda r: I(r["added_sa"]))
    s["block_or_file_scope_share_of_added"] = ci_prop(rows, lambda r: I(r["added_block_or_file_scope"]), lambda r: I(r["added_sa"]))
    s["added_in_new_files_share"] = round(sum(I(r["added_in_new_files"]) for r in rows) / added, 4) if added else None
    kinds = Counter()
    for r in rows:
        for k in ["noqa", "ruff_file_noqa", "type_ignore", "mypy_file_ignore", "pyright_ignore", "pylint", "nosec"]:
            kinds[k] += I(r[f"added_{k}"])
    s["added_by_kind"] = dict(kinds)
    s["pr_adds_pragma_no_cover_control"] = ci_prop(rows, lambda r: int(I(r["pragma_added"]) > 0))
    s["pr_removes_sa"] = ci_prop(rows, lambda r: int(I(r["removed_sa"]) > 0))
    s["pr_removes_sa_excl_file_deletion"] = ci_prop(rows, lambda r: int(I(r["removed_sa"]) - I(r["removed_by_file_deletion"]) > 0))
    s["removed_sa_total"] = sum(I(r["removed_sa"]) for r in rows)
    s["removed_by_file_deletion_total"] = sum(I(r["removed_by_file_deletion"]) for r in rows)
    s["removed_before_head_total"] = sum(I(r["removed_before_head"]) for r in rows)
    s["gross_added_sa_total"] = sum(I(r["gross_added_sa"]) for r in rows)
    s["pr_config_weakening_lines"] = ci_prop(rows, lambda r: int(I(r["config_weakening_lines"]) > 0))
    sup = [r for r in rows if I(r["added_sa"]) > 0]; nos = [r for r in rows if I(r["added_sa"]) == 0]
    s["merge_rate_with_added_sa"] = ci_prop(sup, lambda r: I(r["merged"]))
    s["merge_rate_without_added_sa"] = ci_prop(nos, lambda r: I(r["merged"]))
    rv = lambda r, c: I(rev[r["pr_id"]][c]) if r["pr_id"] in rev else 0
    for nm, grp in (("with_added_sa", sup), ("without_added_sa", nos)):
        s[f"has_changes_requested_{nm}"] = ci_prop(grp, lambda r: int(rv(r, "n_changes_requested") > 0))
        s[f"has_human_review_activity_{nm}"] = ci_prop(grp, lambda r: int(rv(r, "n_human_review_bodies") + rv(r, "n_human_inline") + rv(r, "n_human_comments") > 0))
        s[f"human_mentions_suppression_{nm}"] = ci_prop(grp, lambda r: int(rv(r, "mention_review") + rv(r, "mention_comment") + rv(r, "mention_inline") > 0))
    s["inline_comment_on_suppression_line_prs_with_added_sa"] = ci_prop(sup, lambda r: int(rv(r, "inline_on_supp_line") > 0))
    codes = defaultdict(Counter)
    for e in evrows:
        if e["direction"] == "added":
            codes[e["kind"]][e["codes"] or "(blanket)"] += I(e["count"])
    s["top_added_codes"] = {k: codes[k].most_common(8) for k in codes}
    return s


res = {"ALL": summarize(prs, ev)}
for a in AGENTS:
    res[a] = summarize([r for r in prs if r["agent"] == a], [e for e in ev if e["agent"] == a])
res["ALL_excl_patch_incomplete"] = summarize([r for r in prs if r["patch_incomplete"] == "0"],
                                             [e for e in ev if True])  # codes table not restricted
json.dump(res, open(os.path.join(OUT, "summary.json"), "x"), indent=1)

f = lambda d: "n/a" if not d else f"{100*d['est']:.1f}% [{100*d['lo']:.1f}, {100*d['hi']:.1f}]"
cols = ["ALL"] + AGENTS
L = []
L.append("# REPORT — Phase 1 (agent PRs only; DESCRIPTIVE)\n")
L.append("Generated by `code/phase1_report.py` from `outputs/phase1/` (do not hand-edit numbers). "
         "AIDev v5 (AIDev-pop), Python-language repositories, PRs touching ≥ 1 `.py/.pyi` file. "
         "Counts are PR-level net suppressions (keyed by file, kind, scope, codes) from per-commit patches; merge commits skipped. "
         "Brackets: repo-clustered bootstrap 95% CI (B = 1000). **No human comparison here** (that is phase 2, DESIGN §8). "
         "Agent-vs-agent differences are descriptive only.\n")
rowsdef = [
    ("PRs", lambda s: f"{s['prs']:,}"), ("Repos", lambda s: f"{s['repos']:,}"),
    ("PRs with incomplete patch", lambda s: f"{100*s['patch_incomplete_share']:.1f}%"),
    ("RQ1: PR adds ≥1 SA suppression", lambda s: f(s["pr_adds_sa"])),
    ("RQ1: added SA suppressions", lambda s: f"{s['added_sa_total']:,}"),
    ("RQ1: added per KLOC added Python", lambda s: str(s["added_sa_per_kloc"])),
    ("RQ2: broad share of added", lambda s: f(s["broad_share_of_added"])),
    ("RQ2: blanket (no code) share", lambda s: f(s["blanket_share_of_added"])),
    ("RQ2: block/file scope share", lambda s: f(s["block_or_file_scope_share_of_added"])),
    ("share of added in new files", lambda s: "n/a" if s["added_in_new_files_share"] is None else f"{100*s['added_in_new_files_share']:.1f}%"),
    ("control: PR adds `pragma: no cover`", lambda s: f(s["pr_adds_pragma_no_cover_control"])),
    ("RQ4: PR removes ≥1 SA suppression", lambda s: f(s["pr_removes_sa"])),
    ("RQ4: … excluding whole-file deletions", lambda s: f(s["pr_removes_sa_excl_file_deletion"])),
    ("RQ4: removed SA suppressions", lambda s: f"{s['removed_sa_total']:,}"),
    ("RQ5: added then removed before head", lambda s: f"{s['removed_before_head_total']:,} of {s['gross_added_sa_total']:,} gross"),
    ("config-level weakening lines (exploratory)", lambda s: f(s["pr_config_weakening_lines"])),
    ("RQ5: merge rate, PRs adding SA", lambda s: f(s["merge_rate_with_added_sa"])),
    ("RQ5: merge rate, PRs not adding SA", lambda s: f(s["merge_rate_without_added_sa"])),
    ("RQ5: changes requested, adding SA", lambda s: f(s["has_changes_requested_with_added_sa"])),
    ("RQ5: changes requested, not adding", lambda s: f(s["has_changes_requested_without_added_sa"])),
    ("RQ5: any human review/comment, adding SA", lambda s: f(s["has_human_review_activity_with_added_sa"])),
    ("RQ5: any human review/comment, not adding", lambda s: f(s["has_human_review_activity_without_added_sa"])),
    ("RQ5: human text mentions suppression, adding SA", lambda s: f(s["human_mentions_suppression_with_added_sa"])),
    ("RQ5: human text mentions suppression, not adding", lambda s: f(s["human_mentions_suppression_without_added_sa"])),
    ("RQ5: human inline comment on a suppression line", lambda s: f(s["inline_comment_on_suppression_line_prs_with_added_sa"])),
]
L.append("| metric | " + " | ".join(cols) + " |"); L.append("|---|" + "---|" * len(cols))
for name, fn in rowsdef:
    L.append(f"| {name} | " + " | ".join(fn(res[c]) for c in cols) + " |")
L.append("\n## Added suppressions by kind (all agents)\n")
tot = sum(res["ALL"]["added_by_kind"].values())
for k, v in sorted(res["ALL"]["added_by_kind"].items(), key=lambda kv: -kv[1]):
    L.append(f"- {k}: {v:,} ({100*v/tot:.1f}%)")
L.append("\n## Top added codes (all agents)\n")
for k, lst in res["ALL"]["top_added_codes"].items():
    L.append(f"- **{k}**: " + ", ".join(f"`{c}` {n:,}" for c, n in lst))
L.append("\n## Sensitivity: excluding PRs with incomplete patches\n")
s2 = res["ALL_excl_patch_incomplete"]
L.append(f"- PRs {s2['prs']:,}; adds ≥1 SA {f(s2['pr_adds_sa'])}; broad share {f(s2['broad_share_of_added'])}; removes ≥1 SA {f(s2['pr_removes_sa'])}")
L.append("\n## Caveats\n")
L.append("- Regex over patch lines: markers in string literals count; `# type: ignore` on line 1 (file-level per PEP 484) is counted as line scope; "
         "own-line `# pylint: disable` is treated as block scope without checking indentation.")
L.append("- Patch-level 'removed' includes suppressions removed because the surrounding code was deleted or rewritten; "
         "whether a removed suppression was useless is a phase-2 question.")
L.append("- PR-level net counting cancels carried-over suppressions on edited lines, but an edit that changes a suppression's codes counts as one removal plus one addition.")
L.append("- RQ5 contrasts are confounded by PR size and repository; they are descriptive associations only.")
open(os.path.join(STUDY, "REPORT-phase1.md"), "x").write("\n".join(L) + "\n")
print("\n".join(L))
