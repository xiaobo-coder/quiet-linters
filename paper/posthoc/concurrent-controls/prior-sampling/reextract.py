"""Repeat prior-sampling measurements from local Git stores, with optional recovery."""

import argparse
import concurrent.futures
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
FRAME = HERE.parent
PAPER = FRAME.parents[1]
sys.path.insert(0, str(FRAME))
import collect_matched_prs as collector
from matched_analysis import matched


def extract(work, inventory, ruff, retry_unknown, workers):
    collector.inventory = inventory
    collector.RUFF = ruff.resolve()
    if (
        subprocess.check_output([collector.RUFF, "--version"], text=True).strip()
        != "ruff 0.17.5"
    ):
        raise ValueError("Expected Ruff 0.17.5")
    with gzip.open(FRAME / "rows.json.gz", "rt") as stream:
        subset = json.load(stream)["landed"]
    prior = {}
    retry_projects = set()
    if retry_unknown:
        retry_projects = set(
            json.loads((HERE / "archive_inventory.json").read_text())["by_project"]
        )
        with gzip.open(HERE / "extra_outcomes.json.gz", "rt") as stream:
            prior = json.load(stream)
    with (
        PAPER.parent / "study-001/outputs/phase2/selection/sample_prs.csv"
    ).open() as stream:
        role = {
            (r["full_name"].casefold(), int(r["number"])): r["role"]
            for r in csv.DictReader(stream)
        }
    groups = {}
    for r in subset:
        groups.setdefault(r["repo"], []).append(r)
    work.mkdir(parents=True, exist_ok=True)
    signature = hashlib.sha256(
        json.dumps([retry_unknown, inventory], sort_keys=True).encode()
    ).hexdigest()
    key = work / "inventory.sha256"
    if key.exists() and key.read_text() != signature:
        raise ValueError("Use a new work directory for a changed inventory or mode")
    key.write_text(signature)

    def project(repo):
        gitdirs = inventory[repo]["gitdirs"]
        primary = inventory[repo].get("primary", gitdirs[0])
        name = collector.tag(repo)
        result = work / (name + ".json")
        if result.exists():
            return json.loads(result.read_bytes())
        rows = groups[repo]
        updates = {}
        if retry_unknown and repo in retry_projects:
            missing = [
                dict(r)
                for r in rows
                if r["status"] in {"root_missing", "diff_unavailable"}
            ]
            source = work / (name + ".input.json")
            sizes = work / (name + ".sizes.json")
            collector.jd(source, dict(repo=repo, gitdir=primary, rows=missing))
            if not sizes.exists():
                collector.gated(source, sizes)
            for r in json.loads(sizes.read_bytes())["rows"]:
                if r["status"] in {"eligible", "zero", "cap"}:
                    updates[str(r["n"])] = {
                        k: r[k] for k in ("lines", "files", "status") if k in r
                    }
        subsets = [[], [], []]
        for r in rows:
            pr = str(r["n"])
            r.update(prior.get(repo, {}).get(pr, {}))
            r.update(updates.get(pr, {}))
            old_role = role.get((repo.casefold(), r["n"]))
            subsets[0].append(r)
            if old_role != "agent_supp":
                subsets[1].append(r)
            if old_role is None:
                subsets[2].append(r)
        needs = {}
        for candidates in subsets:
            for agent, controls in matched(candidates):
                for r in [agent] + controls:
                    if "added" not in r:
                        needs[r["n"]] = r
        env = dict(
            collector.ENV,
            GIT_ALTERNATE_OBJECT_DIRECTORIES=os.pathsep.join(
                str(Path(g) / "objects") for g in gitdirs if g != primary
            ),
        )
        outcomes = {}
        chosen = list(needs.values())
        for i in range(0, len(chosen), 6):
            for r, raw in collector.ranges(primary, env, chosen[i : i + 6], True):
                if raw is None:
                    raise ValueError(f"Matched diff unavailable for {repo} #{r['n']}")
                outcomes[str(r["n"])] = collector.checked(primary, gitdirs, r, raw)
        payload = (
            dict(recovered=updates, outcomes=outcomes) if retry_unknown else outcomes
        )
        collector.jd(result, payload)
        return payload

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        names = sorted(groups)
        records = dict(zip(names, pool.map(project, names)))
    if retry_unknown:
        records = {r: v for r, v in records.items() if v["recovered"] or v["outcomes"]}
    else:
        records = {r: v for r, v in records.items() if v}
    dest = work / ("rescued.json.gz" if retry_unknown else "extra_outcomes.json.gz")
    with dest.open("wb") as stream:
        with gzip.GzipFile(fileobj=stream, filename="", mode="wb", mtime=0) as out:
            out.write(
                json.dumps(records, sort_keys=True, separators=(",", ":")).encode()
            )
    return dest


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("work", type=Path)
    ap.add_argument("--inventory", type=Path, required=True)
    ap.add_argument("--ruff", type=Path, required=True)
    ap.add_argument("--retry-unknown", action="store_true")
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()
    print(
        extract(
            args.work,
            json.loads(args.inventory.read_bytes()),
            args.ruff,
            args.retry_unknown,
            args.workers,
        )
    )
