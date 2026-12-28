"""Runs inside aidev-supp-checkers:1 (non-root, read-only root, /tmp tmpfs, network for pip only). Post hoc round R.
/snap/tree: Python and config files of one PR head (read-only); /snap/targets.json: [{id, file, line, kind}].
Installs the declared dependencies as wheels only into a venv (no project install, no repository code run), then runs
mypy (project configuration, venv python) with each directive kept and removed. Output: /out/result.json.
"""
import configparser
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib

RX = re.compile(r"\s*#\s*type:\s*ignore\b(?:\s*\[[^\]]*\])?")
MYPY_LINE = re.compile(r"^(?P<f>[^:]+):(?P<l>\d+):(?:\d+:)? (?P<sev>error|note|warning): (?P<msg>.*?)(?:  \[(?P<code>[a-z0-9-]+)\])?$")
LAST_ERR = {}
NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def run(cmd, cwd, t, env=None):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=t, env=env)
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        return "timeout", "", ""


def clean(req):
    req = req.split("#", 1)[0].strip()
    if not req or req.startswith(("-", ".", "/")) or "://" in req or " @ " in req or req.startswith("git+"):
        return None
    m = NAME.match(req)
    if not m or m.group(1).lower() == "python":
        return None
    return req


def declared(tree):
    deps, src = [], []
    p = os.path.join(tree, "pyproject.toml")
    if os.path.isfile(p):
        try:
            d = tomllib.load(open(p, "rb"))
            for r in d.get("project", {}).get("dependencies", []) or []:
                deps.append(r); src.append("project")
            for k, v in (d.get("tool", {}).get("poetry", {}).get("dependencies", {}) or {}).items():
                if k.lower() != "python":
                    ver = v if isinstance(v, str) else (v.get("version", "") if isinstance(v, dict) else "")
                    ver = ver.replace("^", ">=").replace("~", ">=") if ver and ver[0] in "^~" else ver
                    deps.append(k + (ver if ver and ver[0] in "<>=!" else "")); src.append("poetry")
        except Exception:  # noqa: BLE001
            src.append("pyproject_unreadable")
    for f in sorted(os.listdir(tree)):
        if re.match(r"requirements.*\.txt$", f) and os.path.isfile(os.path.join(tree, f)):
            for ln in open(os.path.join(tree, f), encoding="utf-8", errors="replace"):
                deps.append(ln); src.append(f)
    p = os.path.join(tree, "setup.cfg")
    if os.path.isfile(p):
        c = configparser.ConfigParser()
        try:
            c.read(p)
            for ln in c.get("options", "install_requires", fallback="").split("\n"):
                deps.append(ln); src.append("setup.cfg")
        except Exception:  # noqa: BLE001
            pass
    out = []
    for r in deps:
        r = clean(r)
        if r and r not in out:
            out.append(r)
    return out, sorted(set(src))


def mypy(cwd, f, py):
    rc, out, err = run(["mypy", "--python-executable", py, "--warn-unused-ignores", "--show-error-codes", "--no-error-summary",
                        "--no-pretty", "--no-incremental", "--cache-dir=/dev/null", "--follow-imports=silent",
                        "--show-column-numbers", "--hide-error-context", f], cwd, 600)
    rows = []
    if rc not in (0, 1):
        LAST_ERR[f] = ((err or "") + (out or ""))[-400:]
    for ln in (out or "").splitlines():
        m = MYPY_LINE.match(ln.strip())
        if m:
            rows.append(dict(line=int(m["l"]), sev=m["sev"], code=m["code"] or "", msg=m["msg"][:300]))
    return rc, rows


def main():
    t0 = time.time()
    tree = "/snap/tree"
    res = dict(started=t0)
    deps, src = declared(tree)
    res.update(declared=deps, sources=src)
    env = dict(os.environ, PIP_DISABLE_PIP_VERSION_CHECK="1", PIP_NO_INPUT="1", HOME="/tmp/home")
    os.makedirs("/tmp/home", exist_ok=True)
    run([sys.executable, "-m", "venv", "/tmp/v"], "/tmp", 300)
    py = "/tmp/v/bin/python"
    pip = [py, "-m", "pip", "install", "--only-binary=:all:", "--no-cache-dir", "-q"]
    ok = []
    if deps:
        rc, _, err = run(pip + deps, "/tmp", 1500, env)
        res["batch_rc"], res["batch_err"] = rc, (err or "")[-600:]
        if rc == 0:
            ok = list(deps)
        else:
            for d in deps:
                r1, _, _ = run(pip + [d], "/tmp", 600, env)
                if r1 == 0:
                    ok.append(d)
    res["installed"] = ok
    res["install_s"] = round(time.time() - t0, 1)
    work = "/tmp/w"
    shutil.copytree(tree, work)
    out = []
    for t in json.load(open("/snap/targets.json")):
        p = os.path.join(work, t["file"])
        lines = open(p, encoding="utf-8", errors="surrogateescape").read().split("\n")
        orig = lines[t["line"] - 1]
        m = RX.search(orig)
        r = dict(t, matched=bool(m))
        if m:
            rc, d = mypy(work, t["file"], py)
            r["kept_rc"] = rc
            r["kept_unused"] = any(x["line"] == t["line"] and x["code"] == "unused-ignore" for x in d) if rc in (0, 1) else None
            lines[t["line"] - 1] = orig[:m.start()] + orig[m.end():]
            open(p, "w", encoding="utf-8", errors="surrogateescape").write("\n".join(lines))
            rc, d = mypy(work, t["file"], py)
            r["rm_rc"] = rc
            if rc not in (0, 1):
                r["rm_err"] = LAST_ERR.get(t["file"], "")
            r["rm_diags"] = [dict(code=x["code"], msg=x["msg"]) for x in d if x["line"] == t["line"] and x["sev"] in ("error", "note")] \
                if rc in (0, 1) else None
            lines[t["line"] - 1] = orig
            open(p, "w", encoding="utf-8", errors="surrogateescape").write("\n".join(lines))
        out.append(r)
    res["targets"] = out
    res["total_s"] = round(time.time() - t0, 1)
    json.dump(res, open("/out/result.json", "w"), indent=1)


if __name__ == "__main__":
    sys.exit(main())
