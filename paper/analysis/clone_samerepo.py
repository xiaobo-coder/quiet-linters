"""Round X clone step: bare, default branch only, history since 2026-03-01 (same as round E). No checkout."""
import csv, json, os, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
LIST, CL = sys.argv[1], os.path.abspath(sys.argv[2]); os.makedirs(CL, exist_ok=True)
ENV = dict(PATH="/usr/bin:/bin:/opt/homebrew/bin", GIT_TERMINAL_PROMPT="0", HOME="/nonexistent",
           GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null", LC_ALL="C")
LIM = 2 * 1024 ** 3
def size(d):
    return sum(os.path.getsize(os.path.join(a, f)) for a, _, fs in os.walk(d) for f in fs)
def job(name):
    d = os.path.join(CL, name.replace("/", "_") + ".git")
    if os.path.exists(os.path.join(d, "HEAD")) and os.path.exists(d + ".ok"):
        return name, "cached", size(d)
    shutil.rmtree(d, ignore_errors=True)
    try:
        r = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "clone", "-q", "--bare", "--single-branch",
                            "--shallow-since=2026-03-01", f"https://github.com/{name}.git", d],
                           capture_output=True, text=True, timeout=1800, env=ENV)
        st = "ok" if r.returncode == 0 else "fail: " + r.stderr.strip()[-150:]
    except subprocess.TimeoutExpired:
        st = "timeout"
    s = size(d) if os.path.isdir(d) else 0
    if st == "ok" and s > LIM:
        shutil.rmtree(d, ignore_errors=True); st = "too_large"
    if st == "ok":
        open(d + ".ok", "w").close()
    elif os.path.isdir(d):
        shutil.rmtree(d, ignore_errors=True)
    print(name, st, round(s / 1e6), "MB", flush=True)
    return name, st, s
names = [r["full_name"] for r in csv.DictReader(open(LIST))]
with ThreadPoolExecutor(6) as ex:
    res = list(ex.map(job, names))
json.dump([dict(repo=n, status=s, bytes=b) for n, s, b in res], open(os.path.join(os.path.dirname(CL), "clone_status.json"), "w"), indent=1)
print("total GB", round(sum(b for _, s, b in res if s in ("ok", "cached")) / 1e9, 2))
