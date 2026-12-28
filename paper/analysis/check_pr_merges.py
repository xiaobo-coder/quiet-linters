"""Audit a deterministic stratified sample using Git revision ranges, numstat, and whole blobs."""
from collections import Counter, defaultdict
from hashlib import sha256
import gzip
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "study-001/code")]
from heldout_git import GITC, ENV, classify
from supp_detect import detect, key_of, SA_KINDS


def git(path, *args):
    output = subprocess.run(GITC + list(args), cwd=path, env=ENV, capture_output=True,
                            check=True).stdout
    return output.decode("utf8", "replace")


def stat(path, first, sha):
    records = iter(git(path, "diff", "-M", "--numstat", "-z", first, sha,
                       "--", "*.py", "*.pyi").split("\0"))
    pairs = []
    for record in records:
        if not record:
            break
        added, removed, name = record.split("\t", 2)
        if name:
            old = new = name
        else:
            old, new = next(records), next(records)
        pairs.append((old, new, added, removed))
    return pairs


def contents(path, ref, name):
    probe = subprocess.run(GITC + ["cat-file", "-e", ref + ":" + name], cwd=path,
                           env=ENV, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if probe.returncode:
        return ""
    return git(path, "cat-file", "blob", ref + ":" + name)


def audit_outcomes(row, path):
    first, sha = row["first_parent"], row["sha"]
    pairs = stat(path, first, sha)
    counts, broad = Counter(), {}
    nonblank = 0
    for old, new, added, removed in pairs:
        if added == "-":
            continue
        names = [old] if old == new else [old, new]
        patch = git(path, "diff", "-M", "-U0", "--no-ext-diff", "--no-textconv",
                    first, sha, "--", *names)
        delta = {"+": [], "-": []}
        hunk = False
        for line in patch.split("\n"):
            if line.startswith("diff --git "):
                hunk = False
            elif line.startswith("@@ "):
                hunk = True
            elif hunk and line[:1] in ("+", "-"):
                delta[line[0]].append(line[1:])
        assert len(delta["+"]) == int(added) and len(delta["-"]) == int(removed)
        nonblank += sum(bool(line.strip()) for line in delta["+"])
        # Unchanged lines cancel on a single path. For a rename, Phase 2 keys its
        # changed lines by their original and landed filenames separately.
        if old == new:
            before = contents(path, first, old).split("\n")
            after = contents(path, sha, new).split("\n")
        else:
            before, after = delta["-"], delta["+"]
        for sign, name, lines in ((-1, old, before), (1, new, after)):
            for line in lines:
                for directive in detect(line):
                    if directive["kind"] in SA_KINDS:
                        k = key_of(name, directive)
                        counts[k] += sign
                        broad[k] = directive["broad"]
    returned = (len(pairs), nonblank, sum((+counts).values()),
                sum(n for k, n in (+counts).items() if broad[k]))
    expected = tuple(row[k] for k in ("py_files", "py_lines", "directives", "broad"))
    assert returned == expected, (row["sha"], returned, expected)


def main(clones, filename):
    with gzip.open(filename, "rt") as f:
        rows = [json.loads(line) for line in f]
    strata = defaultdict(list)
    for row in rows:
        group = (row["date"][:7] == "2026-12", row.get("group"), row["status"],
                 bool(row.get("directives")))
        strata[group].append(row)
    sample = [r for values in strata.values() for r in
              sorted(values, key=lambda r: sha256(r["sha"].encode()).digest())[:2]]
    outcomes = 0
    for row in sample:
        path = clones / (row["repo"].replace("/", "_") + ".git")
        sha, first, second = row["sha"], row["first_parent"], row["second_parent"]
        assert git(path, "show", "-s", "--format=%P", sha).split() == [first, second]
        counts = Counter()
        fields = git(path, "log", "--no-merges", "-z", "--no-notes", "--no-show-signature",
                     "--format=tformat:%an%x00%ae%x00%cn%x00%ce%x00%B", second,
                     "^" + first).split("\0")
        assert fields.pop() == "" and len(fields) % 5 == 0
        for i in range(0, len(fields), 5):
            counts[classify(*fields[i:i+5])[0]] += 1
        assert dict(counts) == row["side_counts"], (sha, counts, row["side_counts"])
        if row["status"] in ("included", "no_python_additions"):
            audit_outcomes(row, path)
            outcomes += 1
    print(f"Verified side attribution for {len(sample)} merges and diff outcomes for {outcomes}.")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
