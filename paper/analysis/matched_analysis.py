"""Rebuild four-to-one size matching and repository-cluster inference from derived rows."""

import collections
import gzip
import hashlib
import json
import math
import random
import sys
from pathlib import Path


def rank(repo, number):
    return hashlib.sha256(f"20261118|{repo}|{number}".encode()).hexdigest()


def matched(rows):
    cells = collections.defaultdict(lambda: [[], []])
    for r in rows:
        if r["status"] == "eligible":
            cells[(r["repo"], r["q"], r["form"])][r["group"] != "agent"].append(r)
    result = []
    for key, (agents, controls) in sorted(cells.items()):
        agents.sort(key=lambda r: rank(key[0], r["n"]))
        pool = {r["n"]: r for r in controls}
        tie = {n: rank(key[0], n) for n in pool}
        sets = [(a, []) for a in agents]
        for turn in range(4):
            for a, chosen in sets:
                if turn and not chosen:
                    continue
                x = a["lines"]
                possible = [
                    n
                    for n, r in pool.items()
                    if 4 * max(x, r["lines"]) <= 5 * min(x, r["lines"])
                ]
                if possible:
                    n = min(
                        possible,
                        key=lambda n: (
                            max(x, pool[n]["lines"]) / min(x, pool[n]["lines"]),
                            tie[n],
                        ),
                    )
                    chosen.append(pool.pop(n))
        result.extend((a, cs) for a, cs in sets if cs)
    return result


def student_sf(t, df):
    if t < 0:
        return 1 - student_sf(-t, df)
    angle = math.atan2(math.sqrt(df), t)
    exponent = df - 1
    s, c = math.sin(angle), math.cos(angle)
    integral = 1 - c if exponent % 2 else angle
    for k in range(3 if exponent % 2 else 2, exponent + 1, 2):
        integral = ((k - 1) * integral - s ** (k - 1) * c) / k
    total = math.sqrt(math.pi) * math.exp(
        math.lgamma(df / 2) - math.lgamma((df + 1) / 2)
    )
    return max(0, min(0.5, integral / total))


def critical(alpha, df):
    lo, hi = 0.0, 32.0
    for _ in range(55):
        mid = (lo + hi) / 2
        if student_sf(mid, df) > alpha:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def frequency(sets):
    if not sets:
        return {}
    repo = collections.defaultdict(lambda: [0.0, 0])
    a_total = c_total = 0.0
    for a, cs in sets:
        ax = float(a["added"] > 0)
        cx = sum(c["added"] > 0 for c in cs) / len(cs)
        a_total += ax
        c_total += cx
        v = repo[a["repo"]]
        v[0] += ax - cx
        v[1] += 1
    n = len(sets)
    g = len(repo)
    theta = (a_total - c_total) / n
    out = dict(
        repos=g,
        agent=n,
        comparison=sum(len(c) for _, c in sets),
        agent_pct=100 * a_total / n,
        comparison_pct=100 * c_total / n,
        diff_pp=100 * theta,
    )
    if g < 2:
        return out
    se = (
        math.sqrt(g / (g - 1) * sum((s - theta * k) ** 2 for s, k in repo.values()))
        / n
        * 100
    )
    out["se_pp"] = se
    d = theta * 100
    if not se:
        return out
    for name, alpha in [("ci90", 0.05), ("ci95", 0.025)]:
        v = critical(alpha, g - 1) * se
        out[name] = [d - v, d + v]
    out["tost"] = {}
    for margin in (1, 2):
        pl = student_sf((d + margin) / se, g - 1)
        pu = student_sf((margin - d) / se, g - 1)
        out["tost"][str(margin)] = dict(
            lower_p=pl, upper_p=pu, passes=(max(pl, pu) < 0.05 and g >= 14)
        )
    return out


def percentile(xs, p):
    at = (len(xs) - 1) * p
    i = int(at)
    return xs[i] + (at - i) * (xs[min(i + 1, len(xs) - 1)] - xs[i])


def secondary(sets, numerator, denominator):
    # Each control set has weight one, divided across its members.
    contributions = collections.defaultdict(lambda: [[0.0] * 5 for _ in range(2)])
    for a, cs in sets:
        for group, rr, w in ((0, [a], 1), (1, cs, 1 / len(cs))):
            for r in rr:
                u = contributions[a["repo"]][group]
                for j, v in enumerate(
                    (
                        w * r[numerator],
                        w * r[denominator],
                        r[denominator],
                        r["noqa"] - r["decidable"],
                        r["noqa"],
                    )
                ):
                    u[j] += v
    eligible = [v for _, v in sorted(contributions.items()) if all(u[1] > 0 for u in v)]
    arm_repos = [sum(v[g][1] > 0 for v in contributions.values()) for g in range(2)]
    if not eligible:
        return dict(repos=0, arm_repos=arm_repos, informative=False)
    total = [[sum(v[g][j] for v in eligible) for j in range(5)] for g in range(2)]
    undec = [u[3] / u[4] if u[4] else None for u in total]
    overall = [
        (
            sum(v[g][3] for v in contributions.values()),
            sum(v[g][4] for v in contributions.values()),
        )
        for g in range(2)
    ]
    overall_fraction = [a / b if b else None for a, b in overall]
    gate = len(eligible) >= 14 and min(u[2] for u in total) >= 30
    if denominator == "decidable":
        gate = gate and all(
            x is not None and x <= 0.20 for x in overall_fraction + undec
        )

    def delta(v):
        return 100 * (v[0] / v[1] - v[2] / v[3])

    vec = [(v[0][0], v[0][1], v[1][0], v[1][1]) for v in eligible]
    out = dict(
        repos=len(vec),
        arm_repos=arm_repos,
        raw_units=[u[2] for u in total],
        percent=[100 * u[0] / u[1] for u in total],
        diff_pp=delta([sum(t) for t in zip(*vec)]),
        informative=gate,
    )
    if denominator == "decidable":
        out.update(undecidable_on_support=undec, undecidable_all=overall_fraction)
    if len(vec) >= 2:
        rng = random.Random(20261118)
        bs = sorted(
            delta([sum(t) for t in zip(*(rng.choice(vec) for _ in vec))])
            for _ in range(10000)
        )
        out["ci95"] = [percentile(bs, 0.025), percentile(bs, 0.975)]
    return out


def availability(rows, sets):
    """Project-level coverage restrictions, applied to the original matches."""
    counts = collections.defaultdict(lambda: [[0, 0], [0, 0]])
    for row in rows:
        arm = int(row["group"] == "comparison")
        v = counts[row["repo"]][arm]
        v[0] += row["status"] in {"eligible", "cap", "zero"}
        v[1] += 1
    result = {}
    for threshold in (50, 80, 100):
        repos = {
            repo
            for repo, arms in counts.items()
            if all(total and known * 100 >= threshold * total for known, total in arms)
        }
        keep = [(a, cs) for a, cs in sets if a["repo"] in repos]
        result[str(threshold)] = frequency(keep)
    differences = collections.defaultdict(list)
    for agent, controls in sets:
        difference = int(agent["added"] > 0) - sum(
            c["added"] > 0 for c in controls
        ) / len(controls)
        differences[agent["repo"]].append(difference)
    total = sum(sum(parts) for parts in differences.values())
    n = len(sets)
    points = [
        100 * (total - sum(v)) / (n - len(v))
        for v in differences.values()
        if n > len(v)
    ]
    if points:
        result["leave_one_repo_out_range_pp"] = [min(points), max(points)]
    return result


def summary(rows):
    sets = matched(rows)
    for a, cs in sets:
        for r in [a] + cs:
            if "added" not in r:
                raise ValueError("Missing matched outcome")
    counts = collections.Counter((r["group"], r["status"]) for r in rows)
    out = {
        "flow": {
            g: {s: n for (arm, s), n in sorted(counts.items()) if arm == g}
            for g in ["agent", "comparison"]
        },
        "projects_with_selected_rows": len({r["repo"] for r in rows}),
        "frequency": frequency(sets),
        "breadth": secondary(sets, "broad", "added"),
        "unused": secondary(sets, "unused", "decidable"),
        "first_half_2025": frequency(
            [(a, cs) for a, cs in sets if a["q"] in ("2025-Q1", "2025-Q2")]
        ),
    }
    if sets:
        out["size"] = {
            "agent_geomean": math.exp(
                sum(math.log(a["lines"]) for a, _ in sets) / len(sets)
            ),
            "control_geomean": math.exp(
                sum(sum(math.log(c["lines"]) for c in cs) / len(cs) for _, cs in sets)
                / len(sets)
            ),
            "max_ratio": max(
                max(a["lines"], c["lines"]) / min(a["lines"], c["lines"])
                for a, cs in sets
                for c in cs
            ),
        }
    if any(r["form"] in ("merge", "squash") for r in rows):
        out["availability_sensitivity"] = availability(rows, sets)
        out["two_parent"] = frequency(
            [(a, cs) for a, cs in sets if a["form"] == "merge"]
        )
        out["new_controls"] = sum(
            not c.get("previous_control", False) for _, cs in sets for c in cs
        )
        out["matched_by_form"] = {
            f: dict(
                agent=sum(a["form"] == f for a, _ in sets),
                comparison=sum(len(cs) for a, cs in sets if a["form"] == f),
            )
            for f in ("merge", "squash")
        }
        out["largest_project_fraction"] = max(
            collections.Counter(a["repo"] for a, _ in sets).values(), default=0
        ) / max(1, len(sets))
    return out


def table(results):
    r = results["landed"]
    lines = ["% Generated by matched_analysis.py"]
    for name, label in [
        ("frequency", "PRs adding a directive"),
        ("breadth", "Broad among added directives"),
        ("unused", "Unused among decidable " + r"\texttt{noqa}"),
    ]:
        v = r[name]
        g = v["repos"]
        pct = (
            [v["agent_pct"], v["comparison_pct"]]
            if name == "frequency" and g
            else v.get("percent")
        )
        interval = v.get("ci95") if v.get("informative", g >= 14) else None

        def number(x, signed=False):
            if x < 0:
                return r"$-$" + f"{abs(x):.1f}"
            return (r"$+$" if signed and x else "") + f"{x:.1f}"

        cells = [
            label,
            str(g),
            number(pct[0]) if pct else "--",
            number(pct[1]) if pct else "--",
            number(v["diff_pp"], True) if pct else "--",
            "[" + number(interval[0]) + ", " + number(interval[1]) + "]"
            if interval
            else "--",
        ]
        lines.append(" & ".join(cells) + r" \\")
    return "\n".join(lines) + "\n"


def run(paper):
    with gzip.open(paper / "posthoc/concurrent-controls/rows.json.gz", "rt") as f:
        data = json.load(f)
    results = {name: summary(rows) for name, rows in data.items()}
    dest = paper / "generated/concurrent_controls.json"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(json.dumps(results, sort_keys=True, indent=2) + "\n")
    if "landed" in results:
        (dest.parent / "tab_concurrent_controls.tex").write_text(table(results))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
