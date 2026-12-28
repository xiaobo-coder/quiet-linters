"""Hardened codex exec runner for AI second-coder labeling (2026-12-05; copied for QUIETLINT 2026-12-07, unchanged otherwise).
python3 -I codexrun.py <prompt_file> <schema_file> <out_json> <log_jsonl>
No shell tool, read-only sandbox, MCP/web/plugins disabled, empty temp cwd. Retries at most twice.
"""
import json, os, re, shutil, subprocess, sys, tempfile, time, hashlib
from pathlib import Path
CODEX = os.environ.get("CODEX", "codex")  # path to the Codex CLI
MODEL, EFFORT = os.environ.get("CODEX_MODEL", "openai.gpt-6.1-sol"), "high"  # model id as named by the provider used
PRICE = (2.0, 0.20, 10.0)
DISABLED = ['shell_tool', 'apps', 'plugins', 'browser_use', 'browser_use_external', 'in_app_browser', 'computer_use',
            'image_generation', 'view_image', 'multi_agent', 'skill_search', 'tool_suggest', 'sleep_tool']
TIMEOUT = 1800


def mcp():
    return sorted(set(re.findall(r'^\[mcp_servers\.([A-Za-z0-9_-]+)\]', (Path.home() / ".codex/config.toml").read_text(), re.M)))


def once(prompt, schema_path):
    cwd = tempfile.mkdtemp(prefix="codexql2-")
    args = [CODEX, "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only", "-C", cwd, "-m", MODEL,
            "-c", f'model_reasoning_effort="{EFFORT}"', "-c", "notify=[]", "-c", 'web_search="disabled"']
    for n in mcp():
        args += ["-c", f"mcp_servers.{n}.enabled=false"]
    args += sum([["--disable", f] for f in DISABLED], []) + ["--output-schema", schema_path, "--json", "-"]
    t0 = time.time()
    try:
        pr = subprocess.run(args, input=prompt, capture_output=True, text=True, timeout=TIMEOUT)
        out, code, err = pr.stdout, pr.returncode, pr.stderr[-800:]
    except subprocess.TimeoutExpired:
        out, code, err = "", -1, "timeout"
    finally:
        shutil.rmtree(cwd, ignore_errors=True)
    ev = []
    for l in out.splitlines():
        try: ev.append(json.loads(l))
        except Exception: pass
    own = [e.get("item", {}).get("type") for e in ev if e.get("type") == "item.completed"
           and e.get("item", {}).get("type") not in ("agent_message", "reasoning", "error")]
    msgs = [e["item"].get("text", "") for e in ev if e.get("type") == "item.completed" and e.get("item", {}).get("type") == "agent_message"]
    usage = next((e.get("usage") for e in reversed(ev) if e.get("type") == "turn.completed"), None)
    cost = None
    if usage:
        c = usage.get("cached_input_tokens", 0) or 0
        cost = ((usage.get("input_tokens", 0) - c) * PRICE[0] + c * PRICE[1] + usage.get("output_tokens", 0) * PRICE[2]) / 1e6
    res = dict(exit=code, stderr=err, own_tools=own, usage=usage, cost_usd=cost, seconds=round(time.time() - t0, 1))
    if own: return None, {**res, "error": "own_tool"}
    if not msgs: return None, {**res, "error": "no_message"}
    try: return json.loads(msgs[-1]), res
    except Exception: return None, {**res, "error": "unparsable", "text": msgs[-1][:300]}


def main():
    pf, sf, of, lf = sys.argv[1:5]
    prompt = open(pf).read()
    expect = int(sys.argv[5]) if len(sys.argv) > 5 else None
    for attempt in (1, 2, 3):
        j, res = once(prompt, sf)
        if j is not None and expect is not None and len(j.get("items", [])) != expect:
            res["error"] = f"count {len(j.get('items', []))} != {expect}"; j = None
        with open(lf, "a") as f:
            f.write(json.dumps(dict(prompt=pf, attempt=attempt, model=MODEL, effort=EFFORT, time=time.strftime("%F %T"),
                                    prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(), **res)) + "\n")
        if j is not None:
            json.dump(j, open(of, "w"), indent=1); print("OK", pf, res.get("cost_usd")); return 0
        print("FAIL", pf, attempt, res.get("error"), res.get("stderr", "")[-300:])
    return 1


if __name__ == "__main__":
    sys.exit(main())
