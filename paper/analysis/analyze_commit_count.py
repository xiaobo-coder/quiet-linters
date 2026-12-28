"""Follow the exploratory COUNT-PLAN.md for numbered two-parent merges."""
from bisect import bisect_left
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_pr_merges import GROUPS, estimate, summarize


def overlap(signed, unsigned):
    return signed * unsigned / (signed + unsigned)


def compare(rows, cuts):
    # Map (repository, size bin) to the counts and positive outcomes by branch length.
    cells = defaultdict(lambda: defaultdict(lambda: {g: [0, 0] for g in GROUPS}))
    for row in rows:
        base = (row["repo"], bisect_left(cuts, row["py_lines"]))
        length = sum(row["side_counts"].values())
        if length < 1:
            raise ValueError("Included merge has an empty incoming branch")
        group = cells[base][length][row["group"]]
        group[0] += 1
        group[1] += int(row["directives"] > 0)

    measures = ("before", "balanced", "paired_change", "mean_count_before", "mean_count_balanced")
    vectors = {m: defaultdict(lambda: [0., 0., 0., 0.]) for m in measures}
    retained = defaultdict(Counter)
    base_cells = exact_cells = 0
    for (repo, _), lengths in sorted(cells.items()):
        shared = {k: lengths[k] for k in sorted(lengths)
                  if all(lengths[k][g][0] for g in GROUPS)}
        if not shared:
            continue
        base_cells += 1
        exact_cells += len(shared)
        totals = [sum(block[g][0] for block in shared.values()) for g in GROUPS]
        base_weight = overlap(*totals)
        weights = {k: overlap(*(block[g][0] for g in GROUPS)) for k, block in shared.items()}
        total_weight = sum(weights.values())
        common_mean_count = sum(w * k for k, w in weights.items()) / total_weight
        for i, g in enumerate(GROUPS):
            total = totals[i]
            retained[repo][g] += total
            before = sum(block[g][1] for block in shared.values()) / total
            balanced = sum(weights[k] * block[g][1] / block[g][0]
                           for k, block in shared.items()) / total_weight
            mean_count = sum(k * block[g][0] for k, block in shared.items()) / total
            values = (before, balanced, balanced - before, mean_count, common_mean_count)
            for name, value in zip(measures, values):
                vector = vectors[name][repo]
                vector[2*i] += base_weight * value
                vector[2*i+1] += base_weight

    result = {"shared_repository_size_cells": base_cells,
              "shared_repository_size_count_cells": exact_cells}
    for name in measures:
        outcome = not name.startswith("mean_count")
        # Since both estimators use identical repository denominators, estimating
        # their componentwise change produces the paired change in every draw.
        result[name] = estimate(vectors[name], 100 if outcome else 1, retained, bootstrap=outcome)
    eligible = Counter(row["group"] for row in rows)
    result["eligible_merges"] = dict(eligible)
    result["retained_fraction_of_eligible"] = {
        g: sum(counts[g] for counts in retained.values()) / eligible[g]
        for g in GROUPS if eligible[g]}
    return result


def main(paper):
    with gzip.open(paper / "posthoc/pr-merges/rows.jsonl.gz", "rt") as source:
        rows = [row for row in map(json.loads, source)
                if row["status"] == "included" and "2026-04-01" <= row["date"] < "2026-12-01"]
    original = summarize(rows, bootstrap=False)
    cuts = original["pooled_size_cutpoints"]
    result = compare(rows, cuts)
    result["original_size_cutpoints"] = cuts
    result["original_size_adjusted_percent"] = original["size_adjusted_percent"]
    output = paper / "generated/merge_commit_count.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
