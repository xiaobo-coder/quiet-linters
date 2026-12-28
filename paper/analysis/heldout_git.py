"""Git metadata classification and diff parsing shared by the two calendar-window samples."""
import os
import re
import subprocess

from supp_detect import is_python_path, iter_patch_lines

ENV = dict(PATH="/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", GIT_TERMINAL_PROMPT="0", HOME="/nonexistent",
           GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null", LC_ALL="C")
GITC = ["git", "-c", "core.hooksPath=/dev/null", "-c", "diff.external=", "-c", "core.fsmonitor=false"]

AGENTS = [
    ("Claude_Code", r"generated with \[claude code\]|co-authored-by:\s*claude|noreply@anthropic\.com"),
    ("Copilot", r"copilot-swe-agent|co-authored-by:\s*copilot\b"),
    ("OpenAI_Codex", r"chatgpt-codex-connector|co-authored-by:\s*codex\b"),
    ("Cursor", r"cursoragent@cursor\.com|cursor\[bot\]|co-authored-by:\s*cursor\b"),
    ("Devin", r"devin-ai-integration"),
    ("Google_Jules", r"google-labs-jules"),
]
OTHER_AI = r"\baider\b|co-authored-by:[^\n]*\bgemini\b|openhands|windsurf|co-authored-by:\s*amp\b|co-authored-by:[^\n]*\bai\b"
BOT = r"\[bot\]|dependabot|renovate|pre-commit-ci|github-actions"


def git(cwd, *args):
    r = subprocess.run(GITC + list(args), cwd=cwd, env=ENV, capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:300])
    return r.stdout


def classify(an, ae, cn, ce, msg):
    text = "\n".join((an, ae, cn, ce, msg)).lower()
    for name, rx in AGENTS:
        if re.search(rx, text):
            return "agent", name
    if re.search(OTHER_AI, text):
        return "other_ai", ""
    if re.search(BOT, "\n".join((an, ae, cn, ce)).lower()):
        return "bot", ""
    return "human", ""


def parse_diff(diff):
    files, cur, buf = {}, None, []

    def flush():
        if cur is not None:
            cur["patch"] = "\n".join(buf)
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            flush(); buf = []
            cur = dict(status="M", old=None, new=None); files[len(files)] = cur
            continue
        if cur is None:
            continue
        if line.startswith("--- "):
            cur["old"] = None if line[4:] == "/dev/null" else line[6:]
        elif line.startswith("+++ "):
            cur["new"] = None if line[4:] == "/dev/null" else line[6:]
        elif line.startswith("new file"):
            cur["status"] = "A"
        elif line.startswith("deleted file"):
            cur["status"] = "D"
        elif line.startswith("@@") or (buf and line[:1] in "+- \\"):
            buf.append(line)
    flush()
    out = {}
    for f in files.values():
        path = f["new"] or f["old"]
        if not path or not is_python_path(path):
            continue
        add, rem = [], []
        for sign, text, o, n in iter_patch_lines(f.get("patch", "")):
            (add if sign == "+" else rem).append((n if sign == "+" else o, text))
        out[path] = dict(old=f["old"], added=add, removed=rem)
    return out
