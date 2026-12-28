"""Collect and size-match PRs using local Git object stores and pinned Ruff."""

import argparse, collections, concurrent.futures, csv, datetime as dt, functools, gzip, hashlib, json, os, re, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAPER = HERE.parents[1]
sys.path[:0] = [str(PAPER / "analysis"), str(PAPER.parent / "study-001/code")]
from heldout_git import classify
from supp_detect import detect, key_of, SA_KINDS, iter_patch_lines
from matched_analysis import matched

CONFIG = [
    "git",
    "--no-lazy-fetch",
    "--no-replace-objects",
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "diff.external=",
    "-c",
    "core.fsmonitor=false",
    "-c",
    "core.quotePath=false",
    "-c",
    "gc.auto=0",
]
ENV = dict(
    PATH="/usr/bin:/bin",
    GIT_NO_LAZY_FETCH="1",
    GIT_CONFIG_NOSYSTEM="1",
    GIT_CONFIG_GLOBAL="/dev/null",
    GIT_TERMINAL_PROMPT="0",
    LC_ALL="C",
    TZ="UTC",
)


def tag(repo):
    return repo.replace("/", "__")


def rank(repo, n):
    return hashlib.sha256(f"20261118|{repo}|{n}".encode()).hexdigest()


def git(g, args, alternates=False):
    env = ENV
    if alternates:
        env = {
            **ENV,
            "GIT_ALTERNATE_OBJECT_DIRECTORIES": os.pathsep.join(
                str(Path(k) / "objects") for k in alternates if k != g
            ),
        }
    return subprocess.run(
        CONFIG + ["--git-dir=" + g] + args, env=env, capture_output=True, timeout=180
    )


def jd(path, obj):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj, separators=(",", ":")) + "\n")
    temp.replace(path)


def selection(repo):
    fout = W / "frame" / (tag(repo) + ".json")
    if fout.exists():
        return
    inv = inventory[repo]
    sources = sorted(
        inv["gitdirs"], key=lambda g: ("/ql-rebase-p2/" not in g, "/full1/" not in g)
    )
    stats = collections.Counter()
    candidates = []
    tip = ""
    g = ""
    ref = ""
    for g in sources:
        for ref in [
            "refs/remotes/origin/" + inv["default"],
            "refs/heads/" + inv["default"],
        ]:
            v = git(g, ["rev-parse", "--verify", "-q", ref + "^{commit}"])
            if v.returncode == 0:
                break
        else:
            continue
        tip = inv.get("tip") or v.stdout.decode().strip()
        fmt = "%H%x00%P%x00%ct%x00%an%x00%ae%x00%cn%x00%ce%x00%B%x00"
        proc = git(
            g,
            [
                "log",
                "--first-parent",
                "--since=2024-12-20T00:00:00Z",
                "--until=2026-04-01T00:00:00Z",
                "--format=" + fmt,
                tip,
            ],
        )
        if proc.returncode or not proc.stdout.strip():
            continue
        data = proc.stdout.decode(errors="replace").split("\0")
        for k in range(0, len(data) - 7, 8):
            sha, parents, stamp, an, ae, cn, ce, msg = data[k : k + 8]
            sha = sha.strip()
            when = dt.datetime.fromtimestamp(int(stamp), dt.timezone.utc).date()
            if not dt.date(2025, 1, 1) <= when < dt.date(2026, 4, 1):
                continue
            stats["spine_in_window"] += 1
            ps = parents.split()
            subject = msg.split("\n", 1)[0]
            if len(ps) == 2 and (
                m := re.match(r"^Merge pull request #(\d+) from ", subject)
            ):
                form = "merge"
            elif (
                len(ps) == 1
                and ce.lower() == "noreply@github.com"
                and cn.lower() == "github"
                and (m := re.search(r"\(#(\d+)\)\s*$", subject))
            ):
                form = "squash"
            else:
                continue
            number = int(m.group(1))
            quarter = f"{when.year}-Q{(when.month - 1) // 3 + 1}"
            flag = classify(an, ae, "", "", msg)[0]
            if re.search(
                r"(?im)^co-authored-by:.*(?:\[bot\]|dependabot|renovate|github-actions)",
                msg,
            ):
                flag = "bot"
            candidates.append(
                dict(
                    n=number,
                    h=sha,
                    b=ps[0],
                    side=ps[1] if form == "merge" else "",
                    form=form,
                    q=quarter,
                    date=str(when),
                    flag=flag,
                )
            )
        if stats["spine_in_window"]:
            break
    repeats = collections.Counter(v["n"] for v in candidates)
    cells = collections.defaultdict(lambda: [[], []])
    for v in candidates:
        stats["header_" + v["form"]] += 1
        if repeats[v["n"]] != 1:
            stats["duplicate"] += 1
            continue
        record = catalog[repo].get(v["n"])
        if record:
            if (
                not record["merged_at"]
                or abs(
                    (
                        dt.date.fromisoformat(record["merged_at"][:10])
                        - dt.date.fromisoformat(v["date"])
                    ).days
                )
                > 1
            ):
                stats["catalog_date_mismatch"] += 1
                continue
            v["group"] = "agent"
        elif v["flag"] == "human":
            v["group"] = "comparison"
        else:
            stats["marked_control"] += 1
            continue
        cells[(v["q"], v["form"])][0 if record else 1].append(v)
    rows = []
    shallowfile = Path(g) / "shallow"
    shallow = (
        set(shallowfile.read_text().splitlines()) if shallowfile.is_file() else set()
    )
    for key, (ags, cons) in sorted(cells.items()):
        if not ags:
            continue
        rows.extend(ags)
        cap = min(600, 30 * len(ags))
        kept = 0
        for v in sorted(cons, key=lambda r: rank(repo, r["n"])):
            if kept == cap:
                break
            if v["form"] == "merge":
                proc = git(
                    g,
                    [
                        "log",
                        "--format=%H%x00%P%x00%an%x00%ae%x00%cn%x00%ce%x00%B%x00",
                        v["side"],
                        "^" + v["b"],
                    ],
                )
                data = proc.stdout.decode(errors="replace").split("\0")
                if proc.returncode or len(data) < 8:
                    stats["side_missing"] += 1
                    continue
                bad = False
                nonmerge = 0
                for i in range(0, len(data) - 6, 7):
                    h, ps, an, ae, cn, ce, msg = data[i : i + 7]
                    if h.strip() in shallow:
                        bad = True
                        break
                    if len(ps.split()) < 2:
                        nonmerge += 1
                        if classify(an, ae, cn, ce, msg)[0] != "human" or re.search(
                            r"(?im)^co-authored-by:.*(?:\[bot\]|dependabot|renovate|github-actions)",
                            msg,
                        ):
                            bad = True
                            break
                if bad or not nonmerge:
                    stats["side_unqualified"] += 1
                    continue
            kept += 1
            rows.append(v)
    for v in rows:
        v.pop("flag")
        v.pop("side")
    jd(fout, dict(repo=repo, tip=tip, gitdir=g, reference=ref, flow=stats, rows=rows))


def blocks(raw):
    if not raw:
        return []
    headers, body = raw.split(b"\0\0", 1)
    info = iter(headers.split(b"\0"))
    paths = []
    for h in info:
        mode = h.split()[-1][:1]
        old = next(info)
        new = next(info) if mode in (b"R", b"C") else old
        paths.append((old, new))
    parts = re.split(rb"(?m)^diff --git ", body)[1:]
    if len(parts) != len(paths):
        raise ValueError("raw records and patch blocks differ")
    return [(old, new, b) for (old, new), b in zip(paths, parts)]


def additions(b):
    active = False
    for line in b.split(b"\n"):
        if line.startswith(b"@@ "):
            active = True
        elif active and line[:1] == b"+":
            yield line[1:]


SEP = b"QL-RECORD-END\n"


def run_input(g, env, arguments, payload):
    return subprocess.run(
        CONFIG + ["--git-dir=" + g] + arguments,
        env=env,
        input=payload,
        capture_output=True,
        timeout=360,
    )


def only_exact_renames(g, env, row):
    """Prove zero added lines for an object-identical move in a partial clone."""
    cmd = CONFIG + [
        "--git-dir=" + g,
        "diff-tree",
        "--no-renames",
        "-r",
        "--raw",
        "--no-abbrev",
        "-z",
        row["b"],
        row["h"],
        "--",
        "*.py",
        "*.pyi",
    ]
    try:
        result = subprocess.run(cmd, env=env, capture_output=True, timeout=60)
    except subprocess.TimeoutExpired:
        return False
    if result.returncode:
        return False
    entries = result.stdout.rstrip(b"\0").split(b"\0")
    removed = collections.Counter()
    added = collections.Counter()
    for header in entries[::2]:
        parts = header.removeprefix(b":").split()
        if len(parts) != 5:
            return False
        old_mode, new_mode, old_sha, new_sha, status = parts
        if status == b"D":
            removed[old_mode, old_sha] += 1
        elif status == b"A":
            added[new_mode, new_sha] += 1
        else:
            return False
    return bool(removed) and removed == added and max(removed.values()) == 1


def ranges(g, env, rows, patch):
    # A missing subtree may stop Git in the middle of a batch. Preserve completed
    # records and retry the remaining suffix separately to locate unreadable pairs.
    args = [
        "diff-tree",
        "--stdin",
        "-r",
        "-m",
        "--always",
        "--no-ext-diff",
        "--no-textconv",
        "--raw",
        "--no-abbrev",
        "-z",
    ]
    args += (["--patch", "-M", "-U0"] if patch else ["--no-renames"]) + [
        "--",
        "*.py",
        "*.pyi",
    ]
    pending = list(rows)
    while pending:
        payload = b"".join(
            (r["h"] + " " + r["b"] + "\n").encode() + SEP for r in pending
        )
        try:
            p = run_input(g, env, args, payload)
        except subprocess.TimeoutExpired:
            if len(pending) == 1:
                yield pending[0], None
                return
            k = len(pending) // 2
            yield from ranges(g, env, pending[:k], patch)
            pending = pending[k:]
            continue
        pieces = p.stdout.split(SEP)
        done = len(pieces) - 1
        if done > len(pending):
            raise ValueError("Bad Git batch delimiter")
        for r, part in zip(pending, pieces[:done]):
            h, _, data = part.partition(b"\0")
            if h.rstrip() != r["h"].encode():
                # Empty diffs can have no commit header on some Git releases.
                if part.strip():
                    raise ValueError("Mismatched Git batch record")
                data = b""
            yield r, data
        if done == len(pending):
            return
        if not p.returncode:
            raise ValueError("Git batch terminated without a record")
        # Probe the failing record separately to distinguish a missing object
        # from an interrupted batch or a buffering issue.
        r = pending[done]
        if patch and only_exact_renames(g, env, r):
            yield r, b""
            pending = pending[done + 1 :]
            continue
        try:
            if patch:
                one = subprocess.run(
                    CONFIG
                    + [
                        "--git-dir=" + g,
                        "diff",
                        "--raw",
                        "-z",
                        "-p",
                        "-M",
                        "-U0",
                        "--no-ext-diff",
                        "--no-textconv",
                        r["b"],
                        r["h"],
                        "--",
                        "*.py",
                        "*.pyi",
                    ],
                    env=env,
                    capture_output=True,
                    timeout=180,
                )
            else:
                one = subprocess.run(
                    CONFIG
                    + [
                        "--git-dir=" + g,
                        "diff",
                        "--raw",
                        "--no-abbrev",
                        "-z",
                        "--no-renames",
                        "--no-ext-diff",
                        r["b"],
                        r["h"],
                        "--",
                        "*.py",
                        "*.pyi",
                    ],
                    env=env,
                    capture_output=True,
                    timeout=180,
                )
        except subprocess.TimeoutExpired:
            yield r, None
            pending = pending[done + 1 :]
            continue
        yield r, one.stdout if not one.returncode else None
        pending = pending[done + 1 :]


class ObjectReader:
    def __init__(self, g, env):
        self.processes = [
            subprocess.Popen(
                CONFIG + ["--git-dir=" + g, "cat-file", mode],
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            for mode in ("--batch", "--batch-check=%(objecttype)")
        ]
        self.tree = functools.lru_cache(512)(self._tree)
        self.has = functools.lru_cache(50000)(self._has)
        self.root = functools.lru_cache(15000)(self._root)

    def close(self):
        for p in self.processes:
            p.stdin.close()
            p.stdout.close()
            p.wait(timeout=10)
        for f in (self.tree, self.has, self.root):
            f.cache_clear()

    def _has(self, oid):
        p = self.processes[1]
        p.stdin.write(oid + b"\n")
        p.stdin.flush()
        return p.stdout.readline().strip() == b"blob"

    def get(self, oid):
        p = self.processes[0]
        p.stdin.write(oid + b"\n")
        p.stdin.flush()
        hdr = p.stdout.readline().split()
        if len(hdr) == 2 and hdr[-1] == b"missing":
            return None
        if len(hdr) != 3:
            raise RuntimeError("Invalid cat-file response")
        data = p.stdout.read(int(hdr[2]))
        assert p.stdout.read(1) == b"\n"
        return data

    def _root(self, sha):
        obj = self.get(sha.encode())
        if obj is None or not obj.startswith(b"tree "):
            return None
        return obj[5:45]

    def _tree(self, oid):
        if not oid:
            return {}
        data = self.get(oid)
        if data is None:
            return None
        result = {}
        i = 0
        while i < len(data):
            j = data.index(b" ", i)
            k = data.index(b"\0", j + 1)
            result[data[j + 1 : k]] = (data[i:j], data[k + 1 : k + 21].hex().encode())
            i = k + 21
        return result

    def changed(self, old, new, before, after):
        if old == new:
            return True
        a = self.tree(old)
        b = self.tree(new)
        if a is None or b is None:
            return False
        empty = (b"", None)
        for name in a.keys() | b.keys():
            x, ox = a.get(name, empty)
            y, ny = b.get(name, empty)
            if x == y and ox == ny:
                continue
            if x == b"40000" or y == b"40000":
                if not self.changed(
                    ox if x == b"40000" else None,
                    ny if y == b"40000" else None,
                    before,
                    after,
                ):
                    return False
            if name.endswith((b".py", b".pyi")):
                if ox and x not in (b"40000", b"160000"):
                    before.append(ox)
                if ny and y not in (b"40000", b"160000"):
                    after.append(ny)
                if x == b"160000" or y == b"160000":
                    return False
        return True


def gated(f, dest):
    frame = json.loads(f.read_text())
    g = frame["gitdir"]
    repo = frame["repo"]
    rows = frame["rows"]
    env = {
        **ENV,
        "GIT_ALTERNATE_OBJECT_DIRECTORIES": os.pathsep.join(
            str(Path(k) / "objects") for k in inventory[repo]["gitdirs"] if k != g
        ),
    }
    if not rows:
        jd(dest, dict(repo=repo, rows=rows))
        return
    reader = ObjectReader(g, env)
    ready = []
    try:
        for i, r in enumerate(rows):
            if not r["b"] or not r["h"]:
                r["status"] = "endpoint_missing"
                continue
            a = reader.root(r["b"])
            b = reader.root(r["h"])
            if not a or not b or reader.tree(a) is None or reader.tree(b) is None:
                r["status"] = "root_missing"
                continue
            before = []
            after = []
            if not reader.changed(a, b, before, after):
                r["status"] = "diff_unavailable"
                continue
            if not before and not after:
                r.update(status="zero", lines=0, files=0)
                continue
            if (
                before
                and sorted(before) == sorted(after)
                and only_exact_renames(g, env, r)
            ):
                r.update(status="zero", lines=0, files=len(before))
                continue
            if max(len(before), len(after)) > 50:
                r["status"] = "cap"
                continue
            if any(not reader.has(oid) for oid in set(before) ^ set(after)):
                r["status"] = "diff_unavailable"
                continue
            ready.append(r)
    finally:
        reader.close()
    for pos in range(0, len(ready), 10):
        for r, data in ranges(g, env, ready[pos : pos + 10], True):
            if data is None:
                r["status"] = "diff_unavailable"
                continue
            parts = blocks(data)
            n = sum(
                1
                for _, _, b in parts
                for line in additions(b)
                if line.decode("utf8", "replace").strip()
            )
            r.update(
                files=len(parts),
                lines=n,
                status="zero"
                if not n
                else "cap"
                if len(parts) > 50 or n > 5000
                else "eligible",
            )
    jd(dest, dict(repo=repo, rows=rows))


def measure_units(raw):
    loc = collections.defaultdict(lambda: [[], 0])
    meta = {}
    for old, new, b in blocks(raw):
        old = old.decode("utf8", "surrogateescape")
        new = new.decode("utf8", "surrogateescape")
        start = re.search(rb"(?m)^@@ ", b)
        if not start:
            continue
        patch = b[start.start() :].decode("utf8", "replace")
        for sign, line, _, lineno in iter_patch_lines(patch):
            if "#" not in line:
                continue
            for sp in detect(line):
                if sp["kind"] not in SA_KINDS:
                    continue
                key = key_of(new if sign == "+" else old, sp)
                meta[key] = sp
                if sign == "+":
                    loc[key][0].append(lineno)
                else:
                    loc[key][1] += 1
    out = []
    for key, (lines, removed) in loc.items():
        net = len(lines) - removed
        if net > 0:
            out.extend((key[0], n, meta[key], net / len(lines)) for n in lines)
    return out


def checked(g, alts, r, raw):
    units = measure_units(raw)
    totals = {
        "added": round(sum(w for _, _, _, w in units), 6),
        "broad": round(sum(w for _, _, s, w in units if s["broad"]), 6),
        "noqa": 0.0,
        "decidable": 0.0,
        "unused": 0.0,
    }
    noqa = [(p, n, s, w) for p, n, s, w in units if s["kind"] == "noqa"]
    if not noqa:
        return totals
    totals["noqa"] = sum(w for _, _, _, w in noqa)
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        files = []
        bad = set()
        for p in sorted({p for p, _, _, _ in units}):
            path = Path(p)
            if path.is_absolute() or ".." in path.parts:
                raise ValueError("unsafe snapshot path")
            blob = git(g, ["cat-file", "blob", r["h"] + ":" + p], alts)
            if blob.returncode:
                bad.add(p)
                continue
            (base / path).parent.mkdir(parents=True, exist_ok=True)
            (base / path).write_bytes(blob.stdout)
            files.append(p)
        try:
            res = (
                subprocess.run(
                    [
                        str(RUFF),
                        "check",
                        "--isolated",
                        "--no-cache",
                        "--select",
                        "ALL",
                        "--output-format",
                        "json",
                        "--",
                    ]
                    + files,
                    cwd=base,
                    env=ENV,
                    capture_output=True,
                    timeout=300,
                )
                if files
                else None
            )
        except subprocess.TimeoutExpired:
            res = None
        diagnostics = {}
        if res is None or res.returncode not in (0, 1):
            bad.update(files)
        else:
            for m in json.loads(res.stdout):
                p = os.path.relpath(Path(m["filename"]).resolve(), base.resolve())
                if p not in files:
                    raise ValueError("Unrecognized Ruff snapshot path")
                msg = m["message"]
                code = m.get("code")
                if (
                    code in (None, "E999", "invalid-syntax")
                    or "SyntaxError" in msg[:40]
                ):
                    bad.add(p)
                if code == "RUF100":
                    diagnostics[(p, m["location"]["row"])] = msg
        for p, n, s, w in noqa:
            msg = diagnostics.get((p, n), "")
            if p in bad or "unknown:" in msg or "non-enabled:" in msg:
                continue
            totals["decidable"] += w
            unused = set(
                re.findall(r"`([A-Z]+[0-9]+)`", msg.split("unused:")[-1].split(";")[0])
            )
            if msg and ("blanket" in msg or (s["codes"] and set(s["codes"]) <= unused)):
                totals["unused"] += w
    return {k: round(v, 6) for k, v in totals.items()}


def single(path):
    dest = W / "gate" / path.name
    if not dest.exists():
        gated(path, dest)
    data = json.loads(dest.read_text())
    repo = data["repo"]
    g = json.loads(path.read_text())["gitdir"]
    alts = inventory[repo]["gitdirs"]
    env = {
        **ENV,
        "GIT_ALTERNATE_OBJECT_DIRECTORIES": os.pathsep.join(
            str(Path(k) / "objects") for k in alts if k != g
        ),
    }
    fout = W / "gate-out" / path.name
    if fout.exists():
        return
    for r in data["rows"]:
        r["repo"] = repo
    sets = matched(data["rows"])
    want = [r for a, cs in sets for r in [a] + cs]
    results = {}
    for i in range(0, len(want), 8):
        for r, raw in ranges(g, env, want[i : i + 8], True):
            if raw is None:
                raise ValueError(f"unavailable matched diff {repo} {r['n']}")
            results[str(r["n"])] = checked(g, alts, r, raw)
    jd(fout, dict(repo=repo, results=results))


def opening(repo, metadata_dir):
    f = W / "frame" / (tag(repo) + ".json")
    if f.exists():
        return
    meta = json.loads((metadata_dir / (tag(repo) + ".json")).read_text())
    if meta["repo"] != repo:
        raise ValueError("Metadata repository mismatch")
    cells = collections.defaultdict(lambda: [[], []])
    known = catalog[repo]
    for record in meta["rows"]:
        n = record["n"]
        created = record["created_at"]
        date = created[:10]
        if not "2025-01-01" <= date < "2026-04-01":
            continue
        agent = n in known
        if not agent and (
            record["missing_author"] or record["bot"] or record["agent_marker"]
        ):
            continue
        q = f"{date[:4]}-Q{(int(date[5:7]) - 1) // 3 + 1}"
        row = dict(
            n=n,
            h=record["head"] or "",
            b="",
            form=record["form"],
            q=q,
            date=date,
            created_at=created,
            group="agent" if agent else "comparison",
        )
        cells[q, record["form"]][not agent].append(row)
    inv = inventory[repo]
    g = inv["gitdirs"][0]
    refs = ["refs/remotes/origin/" + inv["default"], "refs/heads/" + inv["default"]]
    tip = inv.get("tip")
    if not tip:
        for ref in refs:
            res = git(g, ["rev-parse", "-q", "--verify", ref + "^{commit}"])
            if not res.returncode:
                tip = res.stdout.decode().strip()
                break
    if not tip:
        raise ValueError("Cannot resolve default tip for " + repo)
    selected = []
    for _, (aa, cc) in sorted(cells.items()):
        selected.extend(aa)
        selected.extend(
            sorted(cc, key=lambda r: rank(repo, r["n"]))[: min(600, 30 * len(aa))]
        )
    for r in selected:
        if not r["h"]:
            continue
        at = git(
            g,
            ["rev-list", "--first-parent", "-1", "--before=" + r["created_at"], tip],
            inv["gitdirs"],
        )
        if at.returncode or not at.stdout.strip():
            continue
        base = git(
            g, ["merge-base", at.stdout.decode().strip(), r["h"]], inv["gitdirs"]
        )
        if not base.returncode:
            r["b"] = base.stdout.decode().strip()
    jd(f, dict(repo=repo, tip=tip, gitdir=g, rows=selected))


def main():
    global W, inventory, catalog, RUFF
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--ruff", type=Path, required=True)
    parser.add_argument(
        "--metadata",
        type=Path,
        help="Directory of all-state GitHub PR exports. Omit for numbered landings.",
    )
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    W = args.work.resolve()
    W.mkdir(exist_ok=True, parents=True)
    RUFF = args.ruff.resolve()
    if subprocess.check_output([RUFF, "--version"]).decode().strip() != "ruff 0.17.5":
        raise ValueError("Ruff 0.17.5 required")
    inventory = json.loads(args.inventory.read_text())
    with (HERE / "targets.csv").open() as f:
        targets = {r["repo"]: r for r in csv.DictReader(f)}
    if set(inventory) != set(targets):
        raise ValueError("Supply object locations for the 131 target repositories.")
    for repo, inv in inventory.items():
        inv["default"] = targets[repo]["default_branch"]
        inv["tip"] = targets[repo]["tip"]
    catalog = collections.defaultdict(dict)
    with gzip.open(HERE / "aidev-catalog.csv.gz", "rt") as f:
        for row in csv.DictReader(f):
            catalog[row["repo"]][int(row["number"])] = row
    mode = "creation" if args.metadata else "landed"
    marker = W / "mode.txt"
    if marker.exists() and marker.read_text() != mode:
        raise ValueError("Use different work directories for the two cohorts.")
    marker.write_text(mode)
    for d in ("frame", "gate", "gate-out"):
        (W / d).mkdir(exist_ok=True)

    def process(repo):
        if args.metadata:
            opening(repo, args.metadata)
        else:
            selection(repo)
        single(W / "frame" / (tag(repo) + ".json"))

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(process, sorted(inventory)))
    rows = []
    for repo in sorted(inventory):
        name = tag(repo) + ".json"
        measured = json.loads((W / "gate-out" / name).read_text())["results"]
        for r in json.loads((W / "gate" / name).read_text())["rows"]:
            r["repo"] = repo
            r.update(measured.get(str(r["n"]), {}))
            rows.append(r)
    with gzip.open(W / "cohort.json.gz", "wt") as f:
        json.dump({mode: rows}, f, separators=(",", ":"), sort_keys=True)


if __name__ == "__main__":
    main()
