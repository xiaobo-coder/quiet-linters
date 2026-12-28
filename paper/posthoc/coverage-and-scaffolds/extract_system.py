"""Measure final SWE-agent patches in the two pinned public shards."""

import argparse
import collections
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAPER = HERE.parents[1]
SHARDS = [
    "5a395e8c7bb8ddc4b8f4d268506b3a0e2cf9b5ec3922600117322fe788067a13",
    "fca106cce0f09891c2fadc032fb304da9ae5a7c31d2a39eb7ec70a7bdd4a9882",
]
CONFIGS = {f"swe-agent-llama-{size}" for size in ("8b", "70b", "405b")}


def extract(paths, destination):
    import pyarrow.parquet as pq

    spec = importlib.util.spec_from_file_location(
        "benchmark_patch", PAPER / "posthoc/same-issue/extract.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with gzip.open(PAPER / "posthoc/same-issue/issues.json.gz", "rt") as stream:
        issues = json.load(stream)["issues"]
    records = []
    flow = collections.Counter()
    for shard, (path, digest) in enumerate(zip(paths, SHARDS, strict=True)):
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("Unexpected input shard or order")
        index = 0
        for chunk in pq.ParquetFile(path).iter_batches(
            batch_size=128,
            columns=["instance_id", "model_name", "generated_patch", "target"],
        ):
            for r in chunk.to_pylist():
                issue = r["instance_id"]
                row = dict(
                    shard=shard,
                    row=index,
                    issue=issue,
                    system=r["model_name"],
                    resolved=r["target"],
                )
                index += 1
                flow["released"] += 1
                if row["system"] not in CONFIGS or type(row["resolved"]) is not bool:
                    raise ValueError("Unexpected model or outcome encoding")
                if issue not in issues:
                    flow["no_reference"] += 1
                    continue
                if not issues[issue]["attempts"]:
                    flow["no_openhands_attempt"] += 1
                    continue
                patch = r["generated_patch"]
                if patch is None:
                    detail = {"status": "unavailable"}
                else:
                    detail, _ = module.measure([patch])
                records.append({**row, **detail})
    payload = json.dumps(
        {"flow": dict(flow), "attempts": records}, separators=(",", ":"), sort_keys=True
    ).encode()
    temp = destination.with_suffix(".tmp")
    with (
        temp.open("wb") as f,
        gzip.GzipFile(fileobj=f, filename="", mode="wb", mtime=0) as out,
    ):
        out.write(payload)
    temp.replace(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shards", nargs=2, type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    extract(args.shards, args.destination)
