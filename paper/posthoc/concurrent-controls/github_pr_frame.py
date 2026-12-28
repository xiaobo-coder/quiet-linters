"""Export the opening-date GitHub PR frame, including open and unmerged PRs.

Run on a host with GitHub API access. Each completed repository is checkpointed.
Only identifiers, dates, endpoint SHAs, PR state and screening flags are saved.
"""

import argparse
import csv
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

START, STOP = "2025-01-01", "2026-04-01"
MARKER = re.compile(
    r"co-authored-by:\s*(?:claude|copilot|codex|cursor|aider|gemini)|generated (?:with|by)\s*\[?(?:claude|copilot|codex|cursor)|noreply@anthropic\.com|chatgpt-codex-connector|devin-ai-integration|google-labs-jules|copilot-swe-agent|cursoragent@cursor\.com|(?:^|[\s/:])(?:codex|copilot|cursor|jules|devin)/",
    re.I,
)
BOT = re.compile(r"\[bot\]|dependabot|renovate|pre-commit-ci|github-actions", re.I)


def github(path, query=None):
    url = "https://api.github.com" + path + ("?" + urlencode(query) if query else "")
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "quiet-linters-pr-study",
    }
    # Public data only. A configured token raises the API request allowance.
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    for attempt in range(5):
        try:
            with urlopen(Request(url, headers=headers), timeout=60) as f:
                return json.load(f)
        except HTTPError as e:
            limited = e.code == 429 or (
                e.code == 403 and e.headers.get("X-RateLimit-Remaining") == "0"
            )
            if (not limited and e.code not in (500, 502, 503, 504)) or attempt == 4:
                raise
            delay = max(1, int(e.headers.get("Retry-After") or 0))
            if limited:
                delay = max(
                    delay,
                    int(e.headers.get("X-RateLimit-Reset") or 0) - int(time.time()) + 1,
                )
            time.sleep(max(delay, 2**attempt))
        except URLError:
            if attempt == 4:
                raise
            time.sleep(2**attempt)


def normalize(repo, pr):
    user = pr.get("user") or {}
    head = pr.get("head") or {}
    base = pr.get("base") or {}
    creation = pr["created_at"][:10]
    if not START <= creation < STOP:
        return None
    author = user.get("login") or ""
    material = "\n".join((author, pr.get("body") or "", head.get("ref") or ""))
    return dict(
        repo=repo,
        n=int(pr["number"]),
        pr_id=pr["id"],
        created_at=pr["created_at"],
        merged_at=pr.get("merged_at"),
        form="merged" if pr.get("merged_at") else pr["state"],
        base=base.get("sha"),
        head=head.get("sha"),
        head_repo=(head.get("repo") or {}).get("full_name"),
        missing_author=not bool(author),
        bot=(user.get("type") == "Bot" or bool(BOT.search(author))),
        agent_marker=bool(MARKER.search(material)),
    )


def export(repo, get=github):
    endpoint = "/repos/" + quote(repo, safe="/") + "/pulls"
    out = {}
    page = 1
    while True:
        prs = get(
            endpoint,
            dict(
                state="all", sort="created", direction="desc", per_page=100, page=page
            ),
        )
        for pr in prs:
            row = normalize(repo, pr)
            if row:
                out[row["n"]] = row
        if len(prs) < 100 or min(pr["created_at"][:10] for pr in prs) < START:
            break
        page += 1
    return sorted(out.values(), key=lambda r: r["n"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("targets", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with args.targets.open() as f:
        repos = sorted({r["repo"] for r in csv.DictReader(f)})
    for repo in repos:
        dest = args.output / (repo.replace("/", "__") + ".json")
        if dest.exists():
            continue
        rows = export(repo)
        temp = dest.with_suffix(".tmp")
        temp.write_text(
            json.dumps(
                dict(
                    repo=repo,
                    retrieved_at=datetime.now(timezone.utc).isoformat(),
                    rows=rows,
                ),
                separators=(",", ":"),
            )
            + "\n"
        )
        temp.replace(dest)


if __name__ == "__main__":
    main()
