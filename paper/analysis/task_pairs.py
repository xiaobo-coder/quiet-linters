"""Issue-paired estimates from SWE-rebench and a fixed-control acquisition diagnostic."""

import collections
import csv
import gzip
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from matched_analysis import critical, frequency, matched, student_sf


def read(path):
    with gzip.open(path, "rt") as stream:
        return json.load(stream)


def interval(repo_pairs):
    n = sum(len(x) for x in repo_pairs.values())
    g = len(repo_pairs)
    model = math.fsum(x for pairs in repo_pairs.values() for x, _ in pairs) / n
    ref = math.fsum(y for pairs in repo_pairs.values() for _, y in pairs) / n
    d = (model - ref) * 100
    sums = [
        math.fsum(100 * (x - y) - d for x, y in pairs) for pairs in repo_pairs.values()
    ]
    se = math.sqrt(g / (g - 1) * math.fsum(v * v for v in sums)) / n
    res = dict(
        issues=n,
        repos=g,
        model_pct=model * 100,
        reference_pct=ref * 100,
        diff_pp=d,
        se_pp=se,
    )
    for name, tail in (("ci95", 0.025), ("ci90", 0.05)):
        delta = critical(tail, g - 1) * se
        res[name] = [d - delta, d + delta]
    tests = {}
    for m in (1, 2):
        if se == 0:
            tests[str(m)] = None
            continue
        lo = student_sf((d + m) / se, g - 1)
        hi = student_sf((m - d) / se, g - 1)
        tests[str(m)] = dict(
            lower_p=lo, upper_p=hi, passes=(g >= 14 and max(lo, hi) < 0.05)
        )
    res["tost"] = tests
    return res


def benchmark(paper):
    folder = paper / "posthoc/same-issue"
    data = read(folder / "issues.json.gz")
    original = paper / "posthoc/concurrent-controls/targets.csv"
    with original.open() as f:
        projects = {r["repo"].casefold() for r in csv.DictReader(f)}
    rows = data["issues"]
    rflow = collections.Counter()
    mflow = collections.Counter()
    masks = ("all", "similar_size", "resolved", "shared_files")
    by = {m: collections.defaultdict(list) for m in masks}
    detail = {m: collections.Counter() for m in masks}
    same_support = collections.defaultdict(list)
    scope_change = collections.defaultdict(list)
    for record in rows.values():
        ref = record["reference"]
        attempts = record["attempts"]
        repo = record["repo"].casefold()
        if not attempts:
            continue
        rflow[ref["status"]] += 1
        mflow.update(r["status"] for r in attempts)
        if ref["status"] != "eligible":
            continue
        applicable = [a for a in attempts if a["status"] == "eligible"]
        for m in masks:
            chosen = applicable
            if m == "similar_size":
                chosen = [
                    a
                    for a in applicable
                    if 4 * max(a["lines"], ref["lines"])
                    <= 5 * min(a["lines"], ref["lines"])
                ]
            elif m == "resolved":
                chosen = [a for a in applicable if a["resolved"]]
            elif m == "shared_files":
                chosen = [a for a in applicable if "shared_model" in a]
            if not chosen:
                continue
            if m == "shared_files":
                positive = sum(a["shared_model"] for a in chosen)
                y = sum(a["shared_ref"] for a in chosen) / len(chosen)
                whole_model = sum(a["added"] > 0 for a in chosen) / len(chosen)
                whole_ref = int(ref["added"] > 0)
                same_support[repo].append((whole_model, whole_ref))
                scope_change[repo].append((positive / len(chosen) - whole_model, y - whole_ref))
            else:
                positive = sum(a["added"] > 0 for a in chosen)
                y = int(ref["added"] > 0)
            by[m][repo].append((positive / len(chosen), y))
            v = detail[m]
            v["attempts"] += len(chosen)
            v["positive_attempts"] += positive
            v["reference_positive_issue_weight"] += y
            v["issues_reference_only"] += bool(y and positive == 0)
            v["issues_attempt_only"] += bool(not y and positive > 0)
            v["issues_both_ever"] += bool(y and positive > 0)
            v["issues_neither"] += bool(not y and positive == 0)
    return {
        "whole_patches_on_shared_support": interval(same_support),
        "shared_minus_whole_on_same_pairs": interval(scope_change),
        "released_references": len(rows),
        "released_attempts": data["released_attempts"],
        "matched_reference_tasks": sum(rflow.values()),
        "joined_attempts": sum(mflow.values()),
        "unmatched_attempts": data["unmatched_attempts"],
        "reference_flow": dict(rflow),
        "attempt_flow": dict(mflow),
        "original_project_overlap": len(set(by["all"]) & projects),
        **{m: {**interval(by[m]), **detail[m]} for m in masks},
    }


def archival(paper):
    folder = paper / "posthoc/concurrent-controls"
    rows = read(folder / "rows.json.gz")["landed"]
    extra = read(folder / "prior-sampling/extra_outcomes.json.gz")
    rescue = read(folder / "prior-sampling/rescued.json.gz")
    with (
        paper.parent / "study-001/outputs/phase2/selection/sample_prs.csv"
    ).open() as f:
        role = {
            (r["full_name"].casefold(), int(r["number"])): r["role"]
            for r in csv.DictReader(f)
        }
    with gzip.open(folder / "aidev-catalog.csv.gz", "rt") as f:
        agents = {
            (r["repo"].casefold(), int(r["number"])): r["agent"]
            for r in csv.DictReader(f)
        }
    for r in rows:
        r.update(extra.get(r["repo"], {}).get(str(r["n"]), {}))
    frames = {}

    def prior(r):
        return role.get((r["repo"].casefold(), r["n"]))

    for name in ("first", "expanded"):
        if name == "expanded":
            for r in rows:
                loc = rescue.get(r["repo"], {})
                n = str(r["n"])
                r.update(loc.get("recovered", {}).get(n, {}))
                r.update(loc.get("outcomes", {}).get(n, {}))
        all_sets = matched(rows)
        fixed = [(a, cs) for a, cs in all_sets if prior(a) != "agent_supp"]
        rerun = matched([r for r in rows if prior(r) != "agent_supp"])
        out = {
            k: frequency(v)
            for k, v in [
                ("full", all_sets),
                ("fixed_controls", fixed),
                ("rematched", rerun),
            ]
        }
        ab = out["fixed_controls"]["diff_pp"] - out["full"]["diff_pp"]
        bc = out["rematched"]["diff_pp"] - out["fixed_controls"]["diff_pp"]
        out["composition_change_pp"] = ab
        out["rematching_change_pp"] = bc
        out["total_change_pp"] = ab + bc
        if name == "expanded":
            agent_result = {}
            for k, ss in [
                ("all", all_sets),
                ("no_prior_selections", matched([r for r in rows if prior(r) is None])),
            ]:
                agent_result[k] = {}
                for label in ("Claude_Code", "OpenAI_Codex"):
                    chosen = [
                        (a, c)
                        for a, c in ss
                        if agents[a["repo"].casefold(), a["n"]] == label
                    ]
                    agent_result[k][label] = frequency(chosen)
            out["named_agents"] = agent_result
        frames[name] = out
    return frames


def signed(x):
    return (r"$-$" if x < 0 else r"$+$") + f"{abs(x):.1f}"


def table(stats):
    lines = ["% Generated by task_pairs.py"]
    for name, label in (
        ("all", "Eligible patches"),
        ("similar_size", "Similar added lines"),
        ("resolved", "Resolved attempts"),
        ("shared_files", "Shared non-test files"),
    ):
        v = stats[name]
        lo, hi = v["ci95"]
        cells = [
            label,
            f"{v['issues']:,}",
            f"{v['attempts']:,}",
            f"{v['model_pct']:.1f}",
            f"{v['reference_pct']:.1f}",
            signed(v["diff_pp"]),
            "[" + signed(lo) + ", " + signed(hi) + "]",
        ]
        lines.append(" & ".join(cells) + r" \\")
    return "\n".join(lines) + "\n"


def run(paper):
    stats = {"same_issue": benchmark(paper), "archival": archival(paper)}
    out = paper / "generated"
    out.mkdir(exist_ok=True)
    (out / "task_pairs.json").write_text(
        json.dumps(stats, sort_keys=True, indent=2) + "\n"
    )
    (out / "tab_task_pairs.tex").write_text(table(stats["same_issue"]))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
