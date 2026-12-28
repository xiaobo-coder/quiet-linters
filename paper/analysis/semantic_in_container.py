"""Runs inside aidev-supp-checkers:1 (--network none, read-only root, /tmp tmpfs). Post hoc round Q (from check F):
same steps as projcfg_in_container.py, but the diagnostics on the target line are kept with their messages.
/snap/<pr>/tree: Python files and config files of the PR head; /snap/<pr>/targets.json: [{id, file, line, kind}].
For each target: checker with the project's configuration, directive kept and directive removed. Output /out/<pr>.json.
"""
import json
import os
import re
import shutil
import subprocess
import sys

RX = {"noqa": re.compile(r"\s*#\s*noqa\b(?::\s*[A-Za-z]+[0-9]*(?:[\s,]+[A-Za-z]+[0-9]+)*)?", re.I),
      "type_ignore": re.compile(r"\s*#\s*type:\s*ignore\b(?:\s*\[[^\]]*\])?")}
ENV_CODES = {"import-not-found", "import-untyped", "import", "misc-import"}


def run(cmd, cwd, t):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=t)
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        return "timeout", "", ""


def ruff(cwd, f):
    rc, out, err = run(["ruff", "check", "--no-cache", "--force-exclude", "--output-format", "json",
                        "--extend-select", "RUF100", f], cwd, 120)
    try:
        return rc, json.loads(out or "[]"), err[-300:]
    except ValueError:
        return rc, None, err[-300:]


MYPY_LINE = re.compile(r"^(?P<f>[^:]+):(?P<l>\d+):(?:\d+:)? (?P<sev>error|note|warning): (?P<msg>.*?)(?:  \[(?P<code>[a-z0-9-]+)\])?$")


def mypy(cwd, f):
    rc, out, err = run(["mypy", "--warn-unused-ignores", "--show-error-codes", "--no-error-summary", "--no-pretty",
                        "--no-incremental", "--cache-dir=/dev/null", "--follow-imports=silent", "--show-column-numbers",
                        "--hide-error-context", f], cwd, 240)
    rows = []
    for ln in (out or "").splitlines():
        m = MYPY_LINE.match(ln.strip())
        if m:
            rows.append(dict(line=int(m["l"]), sev=m["sev"], code=m["code"] or "", msg=m["msg"][:300], file=m["f"]))
    return rc, rows, (err or "")[-300:] + ("" if rows or rc in (0, 1) else (out or "")[-300:])


def main():
    for pr in sorted(os.listdir("/snap")):
        src = os.path.join("/snap", pr)
        if not os.path.isfile(os.path.join(src, "targets.json")):
            continue
        work = "/tmp/w"
        shutil.rmtree(work, ignore_errors=True)
        shutil.copytree(os.path.join(src, "tree"), work)
        res = []
        for t in json.load(open(os.path.join(src, "targets.json"))):
            f, ln, kind = t["file"], t["line"], t["kind"]
            p = os.path.join(work, f)
            lines = open(p, encoding="utf-8", errors="surrogateescape").read().split("\n")
            orig = lines[ln - 1]
            m = RX[kind].search(orig)
            r = dict(t, matched=bool(m))
            if not m:
                res.append(r); continue
            if kind == "noqa":
                rc, d, e = ruff(work, f)
                r["kept_rc"], r["kept_err"] = rc, e
                r["kept_unused"] = None if d is None else any(x.get("code") == "RUF100" and x["location"]["row"] == ln for x in d)
            else:
                rc, d, e = mypy(work, f)
                r["kept_rc"], r["kept_err"] = rc, e
                r["kept_unused"] = any(x["line"] == ln and x["code"] == "unused-ignore" for x in d) if rc in (0, 1) else None
            lines[ln - 1] = orig[:m.start()] + orig[m.end():]
            open(p, "w", encoding="utf-8", errors="surrogateescape").write("\n".join(lines))
            if kind == "noqa":
                rc, d, e = ruff(work, f)
                r["rm_rc"], r["rm_err"] = rc, e
                r["rm_codes"] = None if d is None else sorted({x.get("code") or "" for x in d if x["location"]["row"] == ln} - {"RUF100"})
                r["rm_diags"] = None if d is None else [dict(code=x.get("code") or "", msg=(x.get("message") or "")[:300])
                                                        for x in d if x["location"]["row"] == ln and x.get("code") != "RUF100"]
            else:
                rc, d, e = mypy(work, f)
                r["rm_rc"], r["rm_err"] = rc, e
                r["rm_codes"] = sorted({x["code"] for x in d if x["line"] == ln and x["sev"] == "error"}) if rc in (0, 1) else None
                r["rm_diags"] = [dict(code=x["code"], msg=x["msg"]) for x in d if x["line"] == ln and x["sev"] in ("error", "note")] \
                    if rc in (0, 1) else None
            lines[ln - 1] = orig
            open(p, "w", encoding="utf-8", errors="surrogateescape").write("\n".join(lines))
            res.append(r)
        json.dump(res, open(os.path.join("/out", pr + ".json"), "w"), indent=1)
        shutil.rmtree(work, ignore_errors=True)
    open("/out/DONE", "w").write("done\n")


if __name__ == "__main__":
    sys.exit(main())
