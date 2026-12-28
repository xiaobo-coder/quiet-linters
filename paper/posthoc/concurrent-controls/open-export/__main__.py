"""Resume a read-only GitHub PR metadata export for the 131 Quiet Linters projects."""
import argparse
import csv
import hashlib
import io
import json
import zipfile
from pathlib import Path

from github_pr_frame import START, STOP, github, normalize

VERSION = 1
WINDOW = [START, STOP]


def targets():
    import github_pr_frame
    loader = github_pr_frame.__loader__
    if hasattr(loader, "archive"):
        with zipfile.ZipFile(loader.archive) as archive:
            raw = archive.read("targets.csv")
    else:
        raw = Path(__file__).with_name("targets.csv").read_bytes()
    return sorted(row["repo"] for row in csv.DictReader(io.StringIO(raw.decode())))


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)


def fetch(repo, root, request=github):
    from datetime import datetime, timezone
    from urllib.parse import quote
    slug = repo.replace("/", "__")
    cache = root / ".pages" / slug
    cache.mkdir(parents=True, exist_ok=True)
    endpoint = "/repos/" + quote(repo, safe="/") + "/pulls"

    def page(number):
        path = cache / f"{number}.json"
        if path.exists():
            obj = json.loads(path.read_bytes())
            if obj["repo"] != repo or obj["page"] != number or obj["version"] != VERSION:
                raise ValueError("Invalid page cache " + str(path))
            return obj
        prs = request(endpoint, dict(state="all", sort="created", direction="asc", per_page=100, page=number))
        dates = [pr["created_at"] for pr in prs]
        if dates != sorted(dates):
            raise ValueError("Unexpected PR creation-date order for " + repo)
        items = [row for pr in prs if (row := normalize(repo, pr)) is not None]
        result = dict(version=VERSION, repo=repo, page=number, count=len(dates),
                      first=dates[0] if dates else "", last=dates[-1] if dates else "",
                      observed=datetime.now(timezone.utc).isoformat(), rows=items)
        save(path, result)
        return result

    def wholly_early(entry):
        return bool(entry["count"]) and entry["last"][:10] < START

    lo, hi = 0, 1
    while wholly_early(page(hi)):
        if page(hi)["count"] < 100:
            return dict(repo=repo, window=WINDOW, rows=[], first_page=hi, last_page=hi,
                        retrieved_at=page(hi)["observed"])
        lo, hi = hi, 2 * hi
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if wholly_early(page(mid)):
            lo = mid
        else:
            hi = mid
    first = hi
    rows = {}
    previous = page(lo)["last"] if lo else ""
    number = first
    while True:
        entry = page(number)
        if entry["count"] and entry["first"] < previous:
            raise ValueError("Inconsistent pagination. Restart this project's page cache: " + slug)
        for row in entry["rows"]:
            n = row["n"]
            if n in rows:
                raise ValueError("Duplicate PR encountered at adjacent pages: " + slug)
            rows[n] = row
        if entry["count"] < 100 or entry["last"][:10] >= STOP:
            break
        previous = entry["last"]
        number += 1
    return dict(repo=repo, window=WINDOW, retrieved_at=entry["observed"], first_page=first,
                last_page=number, rows=[rows[n] for n in sorted(rows)])


def verify(archive, projects):
    with zipfile.ZipFile(archive) as z:
        names = {r.replace("/", "__") + ".json" for r in projects}
        if len(z.namelist()) != len(names) + 1 or set(z.namelist()) != names | {"manifest.json"}:
            raise ValueError("The export must cover exactly the pinned project list.")
        meta = json.loads(z.read("manifest.json"))
        if meta["window"] != WINDOW or meta["version"] != VERSION or set(meta["sha256"]) != names:
            raise ValueError("Unexpected export specification.")
        total = 0
        for repo in projects:
            name = repo.replace("/", "__") + ".json"
            payload = z.read(name)
            if hashlib.sha256(payload).hexdigest() != meta["sha256"][name]:
                raise ValueError("Digest mismatch: " + name)
            data = json.loads(payload)
            if data["repo"] != repo or data["window"] != WINDOW:
                raise ValueError("Frame mismatch: " + name)
            seen = set()
            for row in data["rows"]:
                if row["repo"] != repo or row["form"] not in {"open", "closed", "merged"} or not START <= row["created_at"][:10] < STOP:
                    raise ValueError("Invalid metadata record: " + name)
                if row["n"] in seen:
                    raise ValueError("Duplicate PR: " + name)
                seen.add(row["n"])
            total += len(seen)
        return total


def collect(root, projects, request=github):
    root.mkdir(parents=True, exist_ok=True)
    files = {}
    for i, repo in enumerate(projects, 1):
        path = root / (repo.replace("/", "__") + ".json")
        if not path.exists():
            save(path, fetch(repo, root, request))
        files[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        print(f"[{i}/{len(projects)}] {repo}", flush=True)
    archive = root / "quiet-linters-pr-metadata.zip"
    temp = archive.with_suffix(".tmp")
    with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(files):
            z.write(root / name, name)
        z.writestr("manifest.json", json.dumps(dict(version=VERSION, window=WINDOW, sha256=files), sort_keys=True))
    n = verify(temp, projects)
    temp.replace(archive)
    return archive, n


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path, default=Path("quiet-linters-pr-export"))
    ap.add_argument("--verify", type=Path, metavar="ZIP")
    args = ap.parse_args()
    projects = targets()
    if args.verify:
        print("Verified", verify(args.verify, projects), "PR records in", len(projects), "projects.")
    else:
        archive, n = collect(args.output, projects)
        print("Verified", n, "PR records. Output:", archive.resolve())


if __name__ == "__main__":
    main()
