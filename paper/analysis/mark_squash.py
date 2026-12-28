"""Round XP: list round X commits whose subject ends with "(#N)" (squash-merged PRs). Git plumbing only."""
import gzip, json, os, re, subprocess, sys
from collections import defaultdict
CL, COMMITS, OUT = (os.path.abspath(a) for a in sys.argv[1:4])
ENV = dict(PATH="/usr/bin:/bin:/opt/homebrew/bin", GIT_TERMINAL_PROMPT="0", HOME="/nonexistent",
           GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null", LC_ALL="C")
op = gzip.open if COMMITS.endswith(".gz") else open
want = defaultdict(set)
for x in op(COMMITS, "rt"):
    c = json.loads(x); want[c["repo"]].add(c["sha"])
RX = re.compile(r"\(#[0-9]+\)\s*$")
out = {}
for repo in sorted(want):
    d = os.path.join(CL, repo.replace("/", "_") + ".git")
    log = subprocess.run(["git", "-C", d, "log", "HEAD", "--no-merges", "--format=%H %s"], capture_output=True,
                         text=True, env=ENV, errors="replace").stdout
    out[repo] = sorted(h for h, _, s in (l.partition(" ") for l in log.split("\n") if l) if h in want[repo] and RX.search(s))
json.dump(out, open(OUT, "w"), indent=0, sort_keys=True)
print("repos", len(out), "squash commits", sum(map(len, out.values())))
