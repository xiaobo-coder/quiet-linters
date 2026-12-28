"""Collect landed changes in numbered, two-parent PR merges at the archived repository tips."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "study-001/code")]
from heldout_git import ENV, GITC, classify, git
from supp_detect import SA_KINDS, detect, key_of

MERGE = re.compile(r"^Merge pull request #([1-9][0-9]*) from \S+")
DATES = ("2026-04-01", "2026-12-01", "2026-12-15")


def candidate_merges(path, tip):
    output = git(path, "log", "--no-show-signature", "--first-parent", "--merges",
                 "--format=%H%x00%P%x00%ct%x00%s", tip)
    candidates = {}
    for line in output.split("\n"):
        if not line:
            continue
        sha, parents, stamp, subject = line.split("\0", 3)
        match = MERGE.match(subject)
        day = datetime.fromtimestamp(int(stamp), timezone.utc).date().isoformat()
        if len(parents.split()) == 2 and match and DATES[0] <= day < DATES[2]:
            candidates[sha] = (int(match[1]), day)
    return candidates


def branch_graph(path, tip):
    # NULs delimit fields and records; normal commit message text is retained only for classification.
    cmd = GITC + ["log", "-z", "--no-show-signature", "--no-notes",
                  "--format=tformat:%H%x00%P%x00%an%x00%ae%x00%cn%x00%ce%x00%B", tip]
    data = subprocess.check_output(cmd, cwd=path, env=ENV).decode("utf8", "replace").split("\0")
    assert data.pop() == "" and len(data) % 7 == 0
    graph = {}
    for i in range(0, len(data), 7):
        sha, parents, an, ae, cn, ce, message = data[i:i + 7]
        ancestors = parents.split()
        group = classify(an, ae, cn, ce, message)[0] if len(ancestors) < 2 else None
        graph[sha] = ancestors, group
    return graph


def net_counts(patch):
    if not patch:
        return 0, 0, 0, 0
    raw, diff = patch.split("\0\0", 1)
    records = iter(raw.split("\0"))
    paths = []
    for header in records:
        status = header.split()[-1][0]
        old = next(records)
        new = next(records) if status in ("R", "C") else old
        paths.append((old, new))
    # Raw records provide exact filenames and include changes with no text hunks.
    blocks = re.split(r"^diff --git ", diff, flags=re.MULTILINE)[1:]
    if len(blocks) != len(paths):
        raise ValueError("Git raw records and patch sections disagree")
    counts, broad = Counter(), {}
    lines = 0
    for (old, new), block in zip(paths, blocks):
        in_hunk = False
        for line in block.split("\n"):
            if line.startswith("@@ "):
                in_hunk = True
            if not in_hunk or line[:1] not in ("+", "-"):
                continue
            adding = line[0] == "+"
            lines += int(adding and bool(line[1:].strip()))
            for directive in detect(line[1:]):
                if directive["kind"] in SA_KINDS:
                    key = key_of(new if adding else old, directive)
                    counts[key] += 1 if adding else -1
                    broad[key] = directive["broad"]
    added = sum(n for n in counts.values() if n > 0)
    added_broad = sum(n for key, n in counts.items() if n > 0 and broad[key])
    return len(paths), lines, added, added_broad


def repository(record, clones):
    name, tip = record["repo"], record["head"]
    path = clones / (name.replace("/", "_") + ".git")
    candidates = candidate_merges(path, tip)
    if not candidates:
        return []
    numbers = Counter(n for n, _ in candidates.values())
    graph = branch_graph(path, tip)
    shallow_file = path / "shallow"
    shallow = set(shallow_file.read_text().split()) if shallow_file.exists() else set()
    spine = []
    cursor = tip
    while cursor:
        spine.append(cursor)
        parents = graph[cursor][0]
        cursor = parents[0] if parents else None

    rows = []
    seen = set()
    # Before each merge, seen is precisely the reachable history of its first parent.
    for sha in reversed(spine):
        parents = graph[sha][0]
        todo = parents[1:]
        history = Counter()
        boundary = False
        while todo:
            side = todo.pop()
            if side in seen:
                continue
            seen.add(side)
            older, group = graph[side]
            todo.extend(older)
            boundary |= side in shallow
            if group:
                history[group] += 1
        seen.add(sha)
        if sha not in candidates:
            continue
        number, day = candidates[sha]
        row = dict(repo=name, number=number, sha=sha, first_parent=parents[0],
                   second_parent=parents[1], date=day, side_counts=dict(sorted(history.items())))
        rows.append(row)
        if numbers[number] > 1:
            row["status"] = "duplicate_number"
        elif boundary or not history:
            row["status"] = "incomplete_history"
        elif history["agent"]:
            row["group"] = "signed"
        elif history["other_ai"] or history["bot"]:
            row["status"] = "other_signature"
        else:
            row["group"] = "unsigned"
        if "status" in row:
            continue
        patch = git(path, "diff", "--raw", "-z", "-p", "-M", "-U0", "--no-color", "--no-ext-diff", "--no-textconv",
                    parents[0], sha, "--", "*.py", "*.pyi")
        files, lines, added, broad = net_counts(patch)
        if not lines:
            status = "no_python_additions"
        elif files > 50 or lines > 5000:
            status = "size_cap"
        else:
            status = "included"
        row.update(status=status, py_files=files, py_lines=lines, directives=added, broad=broad)
    assert len(rows) == len(candidates)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clones", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    meta = json.loads((ROOT / "paper/posthoc/samerepo/meta.json").read_bytes())
    repos = [r for r in meta["repos"] if r.get("status") == "done"]
    with ThreadPoolExecutor(args.jobs) as pool:
        rows = [item for output in pool.map(lambda r: repository(r, args.clones), repos) for item in output]
    rows.sort(key=lambda r: (r["repo"], r["date"], r["sha"]))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent) as temporary:
        staged = Path(temporary) / "rows.gz"
        with staged.open("wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as target:
            for row in rows:
                target.write((json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode())
        staged.replace(args.output)
    print(f"{len(rows)} numbered merge records from {len(repos)} archived tips")


if __name__ == "__main__":
    main()
