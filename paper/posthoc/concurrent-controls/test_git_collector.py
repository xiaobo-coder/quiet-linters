"""Check both the Git diff and Ruff measurement at known, freshly created PR heads."""

import importlib.util, json, os, subprocess, tempfile, sys
from pathlib import Path

mod = Path(__file__).resolve().with_name("collect_matched_prs.py")
spec = importlib.util.spec_from_file_location("collector", mod)
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
with tempfile.TemporaryDirectory() as t:
    root = Path(t)
    repo = root / "g"
    repo.mkdir()
    work = root / "work"
    work.mkdir()
    for k in ["frame", "gate", "gate-out", "metadata"]:
        (work / k).mkdir()
    env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Fixture",
        "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "Fixture",
        "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
    }

    def cmd(*args, date="2025-01-01T01:00:00Z"):
        return (
            subprocess.check_output(
                [
                    "git",
                    "-c",
                    "core.hooksPath=/dev/null",
                    "-c",
                    "commit.gpgSign=false",
                    *args,
                ],
                cwd=repo,
                env={**env, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date},
                stderr=subprocess.DEVNULL,
            )
            .decode()
            .strip()
        )

    cmd("init", "--initial-branch=main")
    (repo / "a.py").write_text("x = 1\n")
    cmd("add", "a.py")
    cmd("commit", "-m", "Initial")
    base = cmd("rev-parse", "HEAD")
    records = []
    for n, text in [
        (1, "x = 1\ny = 2  # noqa: F401\n"),
        (2, "x = 1\nimport os  # noqa: F401\n"),
    ]:
        cmd("checkout", "-q", "--detach", base)
        (repo / "a.py").write_text(text)
        cmd("add", "a.py")
        cmd("commit", "-m", "Change", date="2025-02-03T00:00:00Z")
        records.append(
            dict(
                n=n,
                head=cmd("rev-parse", "HEAD"),
                created_at="2025-02-02T00:00:00Z",
                form="closed",
                missing_author=False,
                bot=False,
                agent_marker=False,
            )
        )
    c.W = work
    c.inventory = {
        "r/p": {"gitdirs": [str(repo / ".git")], "default": "main", "tip": base}
    }
    c.catalog = {"r/p": {1: {}}}
    c.RUFF = Path(sys.argv[1]).resolve()
    (work / "metadata/r__p.json").write_text(json.dumps(dict(repo="r/p", rows=records)))
    c.opening("r/p", work / "metadata")
    c.single(work / "frame/r__p.json")
    data = json.loads((work / "gate-out/r__p.json").read_text())["results"]
    assert (
        sorted(data) == ["1", "2"]
        and data["1"]["added"] == 1
        and data["2"]["added"] == 1
        and data["1"]["decidable"] == 1
        and data["2"]["decidable"] == 1
        and data["1"]["unused"] == 1
        and data["2"]["unused"] == 0
    ), data
    print(
        "All-state frame, merge-base, matching, two Git diffs and pinned Ruff reproduced both known fixture labels."
    )
