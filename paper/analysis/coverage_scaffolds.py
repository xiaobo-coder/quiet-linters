"""Check archive observability and compare two released repair systems on common issues."""

from collections import Counter, defaultdict
import csv
import gzip
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from matched_analysis import critical
from task_pairs import interval, read

AREA = "posthoc/coverage-and-scaffolds"
UNKNOWN = {"diff_unavailable", "root_missing"}


def agent_rows(paper):
    base = paper / "posthoc/concurrent-controls"
    phase = paper.parent / "study-001/outputs"
    with (phase / "phase2/selection/sample_prs.csv").open() as f:
        prior = {
            (r["full_name"].casefold(), int(r["number"])) for r in csv.DictReader(f)
        }
    with (phase / "phase1/pr_level.csv").open() as f:
        screen = {int(r["pr_id"]): r for r in csv.DictReader(f)}
    with gzip.open(base / "aidev-catalog.csv.gz", "rt") as f:
        ids = {
            (r["repo"].casefold(), int(r["number"])): int(r["id"])
            for r in csv.DictReader(f)
        }
    first = read(base / "prior-sampling/extra_outcomes.json.gz")
    expansion = read(base / "prior-sampling/rescued.json.gz")
    for r in read(base / "rows.json.gz")["landed"]:
        if r["group"] != "agent":
            continue
        repo = r["repo"]
        n = str(r["n"])
        r.update(first.get(repo, {}).get(n, {}))
        for family in ("recovered", "outcomes"):
            r.update(expansion.get(repo, {}).get(family, {}).get(n, {}))
        key = repo.casefold(), int(n)
        r["prior"] = key in prior
        r["screen"] = screen.get(ids[key])
        if r["screen"] and r["screen"]["repo"].casefold() != key[0]:
            raise ValueError("Inconsistent repository identifier")
        yield r


def eligible_screen(s):
    return (
        s is not None
        and 1 <= int(s["py_added_lines"]) <= 5000
        and 1 <= int(s["n_py_files"]) <= 50
    )


def support(cells):
    return {
        key: len(a["missing"]) * len(a["known"]) / (len(a["missing"]) + len(a["known"]))
        for key, a in cells.items()
        if set(a) == {"missing", "known"}
    }


def standardized(cells, weights=None, baseline=None):
    strata = []
    totals = Counter()
    for key, weight in (support(cells) if weights is None else weights).items():
        arms = cells[key]
        m, k = arms["missing"], arms["known"]
        x, y = sum(m) / len(m), sum(k) / len(k)
        if baseline is not None:
            old = baseline[key]
            x -= sum(old["missing"]) / len(old["missing"])
            y -= sum(old["known"]) / len(old["known"])
        strata.append((key[0], weight, x, y))
        totals.update({"missing_prs": len(m), "known_prs": len(k)})
    if not strata:
        return {"cells": 0, "repos": 0}
    mass = math.fsum(row[1] for row in strata)
    m, k = (math.fsum(x[1] * x[j] for x in strata) / mass for j in (2, 3))
    gap = 100 * (m - k)
    scores = defaultdict(float)
    for repo, w, x, y in strata:
        scores[repo] += w * (100 * (x - y) - gap)
    g = len(scores)
    limits = None
    if g > 1:
        se = math.sqrt(g / (g - 1) * math.fsum(v * v for v in scores.values())) / mass
        radius = se * critical(0.025, g - 1)
        limits = [gap - radius, gap + radius]
    return dict(
        cells=len(strata),
        repos=g,
        **totals,
        missing_pct=100 * m,
        known_pct=100 * k,
        diff_pp=gap,
        ci95=limits,
    )


def coverage(rows, no_prior, complete, newly_read):
    flow = Counter()
    raw = defaultdict(Counter)
    cells = defaultdict(lambda: defaultdict(list))
    calibration = Counter({k: 0 for k in ("TP", "FN", "FP", "TN")})
    for r in rows:
        flow["candidates"] += 1
        if no_prior and r["prior"]:
            continue
        flow["after_prior_rule"] += 1
        s = r["screen"]
        if s is None:
            flow["screen_record_absent"] += 1
            continue
        flow["with_screen_record"] += 1
        if not eligible_screen(s):
            flow["outside_screen_size_limits"] += 1
            continue
        flow["screen_within_limits"] += 1
        if int(s["patch_incomplete"]):
            flow["flagged_incomplete_within_limits"] += 1
            if complete:
                continue
        hit = int(int(s["added_sa"]) > 0)
        if r["status"] not in UNKNOWN | {"eligible", "zero", "cap"}:
            raise ValueError("Unexpected archive status")
        status = "missing" if r["status"] in UNKNOWN else "known"
        raw[status].update({"prs": 1, "flagged": hit})
        L = int(s["py_added_lines"])
        size = sum(L > bound for bound in (10, 50, 250))
        cells[r["repo"], r["q"], r["form"], size][status].append(hit)
        if r["status"] == "eligible":
            observed = r.get("added")
            if observed is None:
                observed = newly_read.get(r["repo"], {}).get(str(r["n"]))
                if observed is not None:
                    flow["newly_measured"] += 1
            if observed is None:
                flow["eligible_unmeasured"] += 1
                continue
            truth = observed > 0
            calibration[
                {(1, True): "TP", (0, True): "FN", (1, False): "FP", (0, False): "TN"}[
                    hit, truth
                ]
            ] += 1
    return dict(
        flow=flow, raw=raw, standardized=standardized(cells), calibration=calibration
    ), cells


def systems(paper):
    original = read(paper / "posthoc/same-issue/issues.json.gz")["issues"]
    dataset = read(paper / AREA / "attempts.json.gz")
    groups = defaultdict(lambda: defaultdict(list))
    flow = defaultdict(Counter)
    for a in dataset["attempts"]:
        groups[a["system"]][a["issue"]].append(a)
        flow[a["system"]][a["status"]] += 1
    results = {}
    for system, rows in sorted(groups.items()):
        subsets = {}
        for resolved in (False, True):
            triplets = defaultdict(list)
            totals = Counter()
            for key, attempts in sorted(rows.items()):
                r = original[key]
                if r["reference"]["status"] != "eligible":
                    continue
                first, second = (
                    [
                        a
                        for a in arm
                        if a["status"] == "eligible" and (not resolved or a["resolved"])
                    ]
                    for arm in (r["attempts"], attempts)
                )
                if not first or not second:
                    continue
                x, y = (
                    sum(a["added"] > 0 for a in arm) / len(arm)
                    for arm in (first, second)
                )
                triplets[r["repo"].casefold()].append(
                    (x, y, int(r["reference"]["added"] > 0))
                )
                totals.update(
                    {
                        "openhands_attempts": len(first),
                        "swe_agent_attempts": len(second),
                    }
                )
            estimates = {}
            for name, i, j in [
                ("openhands_vs_ref", 0, 2),
                ("swe_agent_vs_ref", 1, 2),
                ("swe_agent_vs_openhands", 1, 0),
            ]:
                if len(triplets) < 2:
                    continue
                pairs = {
                    repo: [(v[i], v[j]) for v in rr] for repo, rr in triplets.items()
                }
                est = interval(pairs)
                estimates[name] = {
                    k: est[k]
                    for k in (
                        "issues",
                        "repos",
                        "model_pct",
                        "reference_pct",
                        "diff_pp",
                        "ci95",
                    )
                }
                if est["se_pp"] == 0:
                    estimates[name]["ci95"] = None
                    estimates[name]["interval_status"] = (
                        "no observed between-issue variation"
                    )
            subsets["resolved" if resolved else "all"] = dict(
                issues=sum(map(len, triplets.values())),
                repos=len(triplets),
                **totals,
                estimates=estimates,
            )
        results[system] = subsets
    return dict(shard_flow=dataset["flow"], linked_status=flow, systems=results)


def run(paper):
    rows = list(agent_rows(paper))
    outcomes = json.loads((paper / AREA / "landed_additions.json").read_text())
    estimates = {
        f"{prior}_{complete}": coverage(
            rows, prior == "exclude_prior", complete == "complete", outcomes
        )
        for prior in ("exclude_prior", "include_prior")
        for complete in ("complete", "all_patches")
    }
    no_prior = estimates["exclude_prior_complete"][1]
    inclusive = estimates["include_prior_complete"][1]
    weights = support(no_prior)
    fixed = dict(
        inclusive=standardized(inclusive, weights),
        excluded=standardized(no_prior, weights),
        excluded_minus_inclusive=standardized(no_prior, weights, baseline=inclusive),
    )
    estimates = {k: v[0] for k, v in estimates.items()}
    path = paper / "generated"
    path.mkdir(exist_ok=True)
    (path / "coverage_scaffolds.json").write_text(
        json.dumps(
            dict(coverage=estimates, fixed_cells=fixed, benchmark=systems(paper)),
            sort_keys=True,
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]))
