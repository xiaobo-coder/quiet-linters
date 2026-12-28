"""Complete auxiliary-screen calibration using the existing repository Git inventory."""

import argparse
from collections import defaultdict
import concurrent.futures
import importlib.util
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PAPER = HERE.parents[1]
sys.path.insert(0, str(PAPER / "analysis"))
from coverage_scaffolds import agent_rows, eligible_screen


def run(inventory, output):
    spec = importlib.util.spec_from_file_location(
        "landed", PAPER / "posthoc/concurrent-controls/collect_matched_prs.py"
    )
    c = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(c)
    groups = defaultdict(list)
    for r in agent_rows(PAPER):
        if (
            eligible_screen(r["screen"])
            and r["status"] == "eligible"
            and "added" not in r
        ):
            groups[r["repo"]].append(r)

    def measure(repo):
        record = inventory[repo]
        primary = record["primary"]
        env = {
            **c.ENV,
            "GIT_ALTERNATE_OBJECT_DIRECTORIES": os.pathsep.join(
                str(Path(k) / "objects") for k in record["gitdirs"] if k != primary
            ),
        }
        results = {}
        rows = groups[repo]
        for i in range(0, len(rows), 6):
            for row, raw in c.ranges(primary, env, rows[i : i + 6], True):
                if raw is None:
                    raise ValueError((repo, row["n"], "missing eligible diff"))
                results[str(row["n"])] = int(
                    round(sum(weight for _, _, _, weight in c.measure_units(raw)))
                )
        if len(results) != len(rows):
            raise ValueError("Incomplete repository")
        return repo, results

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        result = dict(pool.map(measure, sorted(groups)))
    tmp = output.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n")
    tmp.replace(output)
    print(
        "Newly measured",
        sum(map(len, result.values())),
        "landed outcomes across",
        len(result),
        "repositories.",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(json.loads(args.inventory.read_text()), args.output)
