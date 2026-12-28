"""Extract net directive counts from final public benchmark patches (PyArrow only)."""

import argparse
from collections import Counter
import codecs
import gzip
import hashlib
import json
import re
import sys
from pathlib import Path

PAPER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PAPER.parent / "study-001/code"))
sys.path.insert(0, str(PAPER / "analysis"))
from common import is_test_path
from supp_detect import detect, is_python_path, key_of, SA_KINDS

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
FILES = {
    "references": "b2f037217a849732bf2e9b9d2b59d11561d03b4191a55c3142e1e58248817cfa",
    "attempts": "14048dd1fcd22ce094b6e85f8a38f223a9ef1327031aaaad052804870212efa1",
}


def file_path(raw):
    raw = raw.split("\t", 1)[0].strip()
    if raw.startswith('"') and raw.endswith('"'):
        raw = codecs.escape_decode(raw[1:-1].encode("utf-8"))[0].decode(
            "utf-8", "surrogateescape"
        )
    if raw == "/dev/null":
        return ""
    return raw[2:] if raw.startswith(("a/", "b/")) else raw


def heading_paths(heading):
    if heading.startswith('diff --git "'):
        parts = re.fullmatch(
            r'diff --git ("(?:\\.|[^"\\])*"|a/.*?) ("(?:\\.|[^"\\])*"|b/.*)', heading
        )
        if parts:
            return file_path(parts[1]), file_path(parts[2])
    old, sep, new = heading.removeprefix("diff --git ").partition(" b/")
    if not sep:
        return None
    return file_path(old), new


def scan(patch):
    """Check hunk lengths; track both path sides so moved directives use the frozen key."""
    paths, net = set(), Counter()
    lines_added = 0
    existing = set()
    additions = Counter()
    if not patch or not patch.strip():
        return paths, net, lines_added, existing, additions
    content = patch.split("\n")
    if not any(line.startswith("diff --git ") for line in content):
        raise ValueError("unrecognized patch format")
    current = None
    old = new = ""
    old_left = new_left = 0
    in_hunk = False

    def finish():
        if current is None:
            return
        if old_left or new_left:
            raise ValueError("truncated hunk")
        names = [p for p in (old, new) if is_python_path(p)]
        if names:
            paths.add(names[-1])
            if old == new and not is_test_path(new):
                existing.add(new)

    for text in content:
        if text.startswith("diff --git "):
            finish()
            pair = heading_paths(text)
            if pair is None:
                raise ValueError("malformed file heading")
            old, new = pair
            current = text
            in_hunk = False
            continue
        if current is None:
            if text.strip():
                raise ValueError("unexpected patch preamble")
            continue
        if old_left or new_left:
            marker, line = text[:1], text[1:]
            if text.startswith("\\ No newline"):
                continue
            if marker not in {" ", "+", "-"}:
                raise ValueError("bad hunk line")
            old_left -= int(marker != "+")
            new_left -= int(marker != "-")
            if min(old_left, new_left) < 0:
                raise ValueError("hunk length mismatch")
            path = new if marker == "+" else old
            if marker != " " and is_python_path(path):
                if marker == "+" and line.strip():
                    lines_added += 1
                    additions[path] += 1
                if "#" in line:
                    for directive in detect(line):
                        if directive["kind"] in SA_KINDS:
                            net[key_of(path, directive)] += 1 if marker == "+" else -1
            continue
        if text.startswith("@@"):
            h = HUNK.match(text)
            if not h:
                raise ValueError("unrecognized hunk header")
            old_left = int(h[2]) if h[2] is not None else 1
            new_left = int(h[4]) if h[4] is not None else 1
            in_hunk = True
        elif not in_hunk and text.startswith("--- "):
            old = file_path(text[4:])
        elif not in_hunk and text.startswith("+++ "):
            new = file_path(text[4:])
        elif in_hunk and text and not text.startswith("\\ No newline"):
            raise ValueError("unexpected text after hunk")
    finish()
    return paths, net, lines_added, existing, additions


def measure(parts):
    paths, total, lines = set(), Counter(), 0
    file_lines = {}
    for patch in parts:
        try:
            files, net, added, existing, additions = scan(patch)
        except (ValueError, UnicodeError):
            return {"status": "unreadable"}, {}
        if paths & files:
            return {"status": "ambiguous_split"}, {}
        file_lines.update({p: additions[p] for p in existing if additions[p]})
        paths.update(files)
        total.update(net)
        lines += added
    count = sum(n for n in total.values() if n > 0)
    status = (
        "over_cap"
        if len(paths) > 50 or lines > 5000
        else "eligible"
        if lines
        else "zero"
    )
    file_counts = Counter()
    for key, n in total.items():
        if n > 0:
            file_counts[key[0]] += n
    return dict(status=status, lines=lines, files=len(paths), added=count), {
        p: file_counts[p] for p in file_lines
    }


def extract(references, attempts, destination):
    from pyarrow.parquet import ParquetFile

    for name, file in [("references", references), ("attempts", attempts)]:
        with file.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != FILES[name]:
                raise ValueError("Wrong public dataset revision: " + name)
    refs = {}
    reference_paths = {}
    for batch in ParquetFile(references).iter_batches(
        columns=["instance_id", "repo", "base_commit", "patch", "test_patch"]
    ):
        for r in batch.to_pylist():
            key = r["instance_id"]
            if key in refs:
                raise ValueError("Duplicate reference issue")
            ref, reference_paths[key] = measure([r["patch"], r["test_patch"]])
            refs[key] = dict(
                repo=r["repo"],
                base=r["base_commit"],
                reference=ref,
                attempts=[],
            )
    seen = set()
    total = unmatched = 0
    cols = ["instance_id", "trajectory_id", "repo", "model_patch", "resolved"]
    for batch in ParquetFile(attempts).iter_batches(batch_size=256, columns=cols):
        for r in batch.to_pylist():
            total += 1
            ident = r["trajectory_id"]
            if ident in seen:
                raise ValueError("Duplicate attempt identifier")
            seen.add(ident)
            row = refs.get(r["instance_id"])
            if row is None:
                unmatched += 1
                continue
            if r["repo"] != row["repo"] or r["resolved"] not in (0, 1):
                raise ValueError("Invalid repository or benchmark resolution label")
            out, model_paths = (
                measure([r["model_patch"]])
                if r["model_patch"] is not None
                else ({"status": "unavailable"}, {})
            )
            if row["reference"]["status"] == "eligible" and out["status"] == "eligible":
                ref_paths = reference_paths[r["instance_id"]]
                same = ref_paths.keys() & model_paths.keys()
                if same:
                    out["shared_model"] = int(any(model_paths[p] for p in same))
                    out["shared_ref"] = int(any(ref_paths[p] for p in same))
            row["attempts"].append(dict(id=ident, resolved=r["resolved"], **out))
    data = dict(released_attempts=total, unmatched_attempts=unmatched, issues=refs)
    tmp = destination.with_suffix(".tmp")
    with tmp.open("wb") as file:
        with gzip.GzipFile(fileobj=file, filename="", mode="wb", mtime=0) as out:
            out.write(json.dumps(data, separators=(",", ":"), sort_keys=True).encode())
    tmp.replace(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("references", "attempts", "destination"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    extract(args.references, args.attempts, args.destination)
