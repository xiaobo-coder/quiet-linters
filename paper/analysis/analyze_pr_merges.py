"""Compare numbered two-parent merges on the support specified in posthoc/pr-merges/PLAN.md."""
from bisect import bisect_left
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import random
import sys

GROUPS = ("signed", "unsigned")
SEED, DRAWS = 20261118, 10000


def interval(values):
    ordered = sorted(values)

    def quantile(p):
        index = p * (len(ordered) - 1)
        low = int(index)
        return ordered[low] + (index - low) * (ordered[low + 1] - ordered[low])

    return [quantile(0.025), quantile(0.975)]


def estimate(contributions, scale, counts, bootstrap=True):
    # Each repository contributes [signed numerator, denominator, unsigned numerator, denominator].
    repos = sorted(r for r, (_, d, _, e) in contributions.items() if d and e)
    result = {"paired_repositories": len(repos),
              "merges_on_support": {g: sum(counts[r][g] for r in repos) for g in GROUPS}}
    if not repos:
        return result
    vectors = [contributions[r] for r in repos]
    a, d, b, e = map(sum, zip(*vectors))
    result.update(signed=scale*a/d, unsigned=scale*b/e, difference=scale*(a/d-b/e),
                  numerator_denominator={"signed": [a, d], "unsigned": [b, e]})
    if bootstrap and len(repos) >= 8:
        rng = random.Random(SEED)
        draws = []
        for _ in range(DRAWS):
            sample = [vectors[rng.randrange(len(vectors))] for _ in vectors]
            x, n, y, m = map(sum, zip(*sample))
            draws.append(scale*(x/n-y/m))
        result["percentile_95"] = interval(draws)
    return result


def summarize(frame, bootstrap=True):
    rows = [r for r in frame if r["status"] == "included"]
    flow = Counter(r["status"] for r in frame)
    groups = Counter(r["group"] for r in rows)
    result = dict(frame=len(frame), frame_repositories=len({r["repo"] for r in frame}),
                  flow=dict(flow), eligible=dict(groups),
                  eligible_repositories=len({r["repo"] for r in rows}))
    # Descriptive scope check: how many directives lie outside the planned size cap?
    # The primary estimates below still use eligible changes only.
    size_scope = {}
    for group in GROUPS:
        by_status = {}
        for status in ("included", "size_cap"):
            subset = [r for r in frame if r.get("group") == group and r["status"] == status]
            by_status[status] = {"merges": len(subset), "directives": sum(r["directives"] for r in subset),
                                 "added_lines": sum(r["py_lines"] for r in subset)}
        size_scope[group] = by_status
    result["descriptive_size_scope"] = size_scope
    if not rows:
        return result
    sizes = sorted(r["py_lines"] for r in rows)
    cuts = [sizes[len(sizes)*k//5] for k in range(1, 5)]
    result["pooled_size_cutpoints"] = cuts
    cells = defaultdict(lambda: [[0, 0], [0, 0]])
    counts = defaultdict(Counter)
    totals = defaultdict(lambda: defaultdict(lambda: [0, 0, 0, 0]))
    for r in rows:
        repo, group = r["repo"], r["group"]
        g = GROUPS.index(group)
        pos = int(r["directives"] > 0)
        counts[repo][group] += 1
        for outcome, numerator, denominator in (("per_kloc", r["directives"], r["py_lines"]),
                                                 ("any_percent", pos, 1),
                                                 ("broad_percent", r["broad"], r["directives"])):
            vector = totals[outcome][repo]
            vector[2*g] += numerator
            vector[2*g+1] += denominator
        bin_values = cells[repo, bisect_left(cuts, r["py_lines"])][g]
        bin_values[0] += pos
        bin_values[1] += 1
    for outcome, scale in (("per_kloc", 1000), ("any_percent", 100), ("broad_percent", 100)):
        result[outcome] = estimate(totals[outcome], scale, counts, bootstrap)
    weighted = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
    matched = defaultdict(Counter)
    both = 0
    for (repo, _), ((a, n), (b, m)) in sorted(cells.items()):
        if not n or not m:
            continue
        both += 1
        weight = n*m/(n+m)
        contribution = weighted[repo]
        for i, value in enumerate((weight*a/n, weight, weight*b/m, weight)):
            contribution[i] += value
        matched[repo].update(signed=n, unsigned=m)
    result["size_adjusted_percent"] = estimate(weighted, 100, matched, bootstrap)
    result["size_adjusted_percent"]["paired_cells"] = both
    return result


def write_table(result, path):
    early = result["apr_nov"]
    single = result["exploratory_single_side_commit"]
    specs = [
        ("Suppressions per 1,000 lines", early["per_kloc"], 2),
        ("Merges adding a suppression (\\%)", early["any_percent"], 1),
        ("Within repository and size (\\%)", early["size_adjusted_percent"], 1),
        ("Single-commit branches, adjusted (\\%)", single["size_adjusted_percent"], 1),
        ("Broad share of directives (\\%)", early["broad_percent"], 1),
    ]
    def signed(x, digits):
        return ("$-$" if x < 0 else "$+$") + f"{abs(x):.{digits}f}"
    lines = ["% Generated by analyze_pr_merges.py from pr_merges.json."]
    for label, outcome, digits in specs:
        lo, hi = outcome["percentile_95"]
        columns = [label, str(outcome["paired_repositories"]), f"{outcome['signed']:.{digits}f}",
                   f"{outcome['unsigned']:.{digits}f}", signed(outcome["difference"], digits),
                   "[" + signed(lo, digits) + ", " + signed(hi, digits) + "]"]
        lines.append(" & ".join(columns) + r" \\")
    path.write_text("\n".join(lines) + "\n", encoding="utf8")


def main(paper):
    with gzip.open(paper / "posthoc/pr-merges/rows.jsonl.gz", "rt") as source:
        rows = [json.loads(line) for line in source]
    result = {}
    for name, start, stop in (("apr_nov", "2026-04-01", "2026-12-01"),
                              ("dec_1_14", "2026-12-01", "2026-12-15")):
        result[name] = summarize([r for r in rows if start <= r["date"] < stop])
    # Follow-up after observing the primary results. Restriction to one side
    # commit gives each merge one opportunity to carry a tool signature.
    early = [r for r in rows if "2026-04-01" <= r["date"] < "2026-12-01"]
    single = [r for r in early if sum(r["side_counts"].values()) == 1]
    result["exploratory_single_side_commit"] = summarize(single)
    included = [r for r in early if r["status"] == "included"]
    # Recalculate pooled quintile cutpoints and common support after each omission.
    omissions = []
    for repo in sorted({r["repo"] for r in included}):
        reduced = summarize([r for r in included if r["repo"] != repo], bootstrap=False)
        omissions.append(dict(omitted_repository=repo,
                              adjusted_difference=reduced["size_adjusted_percent"]["difference"]))
    result["exploratory_leave_one_out"] = omissions
    output = paper / "generated/pr_merges.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf8")
    write_table(result, output.with_name("tab_pr_merges.tex"))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
