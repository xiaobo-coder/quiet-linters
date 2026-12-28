"""Phase 2: git-derived base..head diffs + pinned checkers in Docker (DESIGN.md §7).

Run: nice -n 10 <venv>/bin/python -I code/phase2_run.py <study_dir> <run_id> <max_repos> [workers]
Per repo: outputs/phase2/<run_id>/repos/<owner>__<name>/{prs.jsonl, supps.jsonl, repo.json} (create-only).
No credentials: HOME is a scratch dir, system/global git config disabled, credential helpers reset.
"""
import csv, json, os, re, shutil, subprocess, sys, time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

STUDY = os.path.abspath(sys.argv[1]); RUN = sys.argv[2]; MAXR = int(sys.argv[3])
WORKERS = int(sys.argv[4]) if len(sys.argv) > 4 else 2
sys.path.insert(0, os.path.join(STUDY, "code"))
from supp_detect import detect, iter_patch_lines, is_python_path, key_of, SA_KINDS  # noqa: E402

OUT = os.path.join(STUDY, "outputs/phase2", RUN)
REPOS = os.path.join(STUDY, "data/repos", RUN)  # fresh clone dir per run (no deletions)
SCR = os.path.join(STUDY, "scratch/phase2", RUN)
os.makedirs(os.path.join(OUT, "repos"), exist_ok=False)
os.makedirs(SCR, exist_ok=True); os.makedirs(os.path.join(SCR, "home"), exist_ok=True)
IMAGE = "aidev-supp-checkers:1"
SIZE_CAP_FILES, SIZE_CAP_ADDED = 50, 5000  # amendment A1: exclude PRs with > 50 changed Python files or > 5,000 added lines
ENV = dict(PATH="/usr/bin:/bin:/usr/sbin:/sbin:/usr/local/bin:/opt/homebrew/bin", HOME=os.path.join(SCR, "home"),
           GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null", GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="/bin/false",
           LC_ALL="C")
GITC = ["git", "-c", "core.hooksPath=/dev/null", "-c", "credential.helper=", "-c", "protocol.file.allow=never",
        "-c", "core.quotePath=false"]
ENV_SENSITIVE_PYLINT = {"import-error", "e0401", "no-name-in-module", "e0611", "no-member", "e1101",
                        "c-extension-no-member", "i1101"}
LOG = open(os.path.join(OUT, "progress.log"), "a")


def log(*a):
    LOG.write(time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a) + "\n"); LOG.flush()


def git(cwd, *args, timeout=900, check=True, text=True):
    r = subprocess.run(GITC + list(args), cwd=cwd, env=ENV, capture_output=True, timeout=timeout, text=text,
                       errors="replace" if text else None)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:3])}: {r.stderr.strip()[:300]}")
    return r.stdout


def parse_diff(diff):
    """-> dict path -> dict(status, added=[(lineno,text)], removed=[(lineno,text)], old_path)"""
    files = {}; cur = None; buf = []
    def flush():
        if cur is not None:
            cur["patch"] = "\n".join(buf)
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            flush(); buf = []
            cur = dict(status="M", old=None, new=None)
            files[len(files)] = cur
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
        elif line.startswith("rename from"):
            cur["status"] = "R"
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
        out[path] = dict(status=f["status"], old=f["old"], added=add, removed=rem)
    return out


def ruff_results(path):
    """-> dict (file, line) -> ('useless'|'partial'|'undecidable', msg)"""
    res = {}
    try:
        data = json.load(open(path))
    except Exception:
        return None
    for m in data:
        if m.get("code") != "RUF100":
            continue
        f = m["filename"].replace("/snap/base/", "").replace("/snap/head/", "")
        ln = m["location"]["row"]; msg = m["message"]
        if "unknown:" in msg or "non-enabled:" in msg:
            lab = "undecidable"
        elif "blanket" in msg:
            lab = "useless"
        else:
            lab = "unused_codes"  # resolved against the suppression's code list later
        res[(f, ln)] = (lab, msg)
    return res


def mypy_results(path):
    res = {}; failed = set(); cur = None
    if not os.path.exists(path):
        return None, None
    for line in open(path, errors="replace"):
        line = line.rstrip("\n")
        if line.startswith("### rc "):
            rc = line[7:].strip()
            if rc not in ("0", "1") and cur:
                failed.add(cur)
            continue
        if line.startswith("### "):
            cur = line[4:]; continue
        m = re.match(r"^(.+?):(\d+): error: (.*)$", line)
        if m:
            if "[unused-ignore]" in m.group(3) or 'Unused "type: ignore' in m.group(3):
                res[(m.group(1), int(m.group(2)))] = ("useless", m.group(3))
            if "[syntax]" in m.group(3):
                failed.add(m.group(1))
    return res, failed


def pylint_results(path):
    useless = defaultdict(set); useful = set()
    if not os.path.exists(path):
        return None
    for line in open(path, errors="replace"):
        m = re.match(r"^(.+?):(\d+): \[(I0021|I0020)\([^)]*\)[^\]]*\] (.*)$", line.strip())
        if not m:
            continue
        f, ln, code, msg = m.group(1), int(m.group(2)), m.group(3), m.group(4)
        if code == "I0021":
            mm = re.search(r"'([^']+)'", msg); useless[(f, ln)].add(mm.group(1).lower() if mm else "")
        else:
            mm = re.search(r"\(from line (\d+)\)", msg)
            if mm:
                useful.add((f, int(mm.group(1))))
    return useless, useful


def classify(sp, path, ln, ruff, mypy, mypy_failed, pyl, side_failed):
    """Label one suppression instance at (path, ln) on one snapshot side."""
    k = sp["kind"]
    if k == "noqa":
        if ruff is None or ("ruff", path) in side_failed:
            return "undecidable"
        r = ruff.get((path, ln))
        if r is None:
            return "useful"
        if r[0] == "undecidable":
            return "undecidable"
        if r[0] == "useless":
            return "useless"
        used = set(re.findall(r"`([A-Z]+[0-9]+)`", r[1].split("unused:")[-1].split(";")[0]))
        return "useless" if sp["codes"] and set(sp["codes"]) <= used else "partially_useless"
    if k == "type_ignore":
        if mypy is None or path in (mypy_failed or ()):
            return "undecidable"
        return "useless" if (path, ln) in mypy else "useful"
    if k == "pylint" and sp["scope"] != "file":
        if pyl is None or ("pylint", path) in side_failed:
            return "undecidable"
        useless, useful = pyl
        if sp["codes"] and set(sp["codes"]) <= ENV_SENSITIVE_PYLINT:
            return "undecidable"
        if (path, ln) in useful:
            return "useful"
        if (path, ln) in useless:
            return "useless"
        return "undecidable"
    return "undecidable"


def run_container(snapdir, outdir):
    t = time.time()
    cmd = ["docker", "run", "--rm", "--network", "none", "--read-only", "--tmpfs", "/tmp", "--cpus", "2",
           "--memory", "3g", "--user", "10001", "--security-opt", "no-new-privileges",
           "-v", f"{snapdir}:/snap:ro", "-v", f"{outdir}:/out", "-v",
           f"{os.path.join(STUDY, 'code/docker/run_checkers.sh')}:/opt/run_checkers.sh:ro",
           IMAGE, "sh", "/opt/run_checkers.sh"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    return r.returncode, time.time() - t


def write_snapshot(repo, sha, files, dest):
    os.makedirs(dest, exist_ok=True); ok = []
    for f in files:
        if " " in f or f.startswith("/") or ".." in f.split("/"):
            continue
        try:
            data = git(repo, "show", f"{sha}:{f}", text=False, timeout=300)
        except Exception:
            continue
        p = os.path.join(dest, f); os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(data); ok.append(f)
    return ok


def process_repo(row, prs):
    full = row["full_name"]; t0 = time.time()
    rdir = os.path.join(REPOS, full.replace("/", "__")); odir = os.path.join(OUT, "repos", full.replace("/", "__"))
    os.makedirs(odir, exist_ok=False)
    meta = dict(full_name=full, stratum=row["stratum"], n_prs=len(prs))
    try:
        if not os.path.exists(os.path.join(rdir, ".git")):
            os.makedirs(rdir, exist_ok=True); git(rdir, "init", "-q")
            git(rdir, "remote", "add", "origin", f"https://github.com/{full}.git")
        head_line = git(rdir, "ls-remote", "--symref", "origin", "HEAD", timeout=120).split("\n")[0]
        default = head_line.split("refs/heads/")[1].split("\t")[0]
        meta["default_branch"] = default
        specs = [f"+refs/heads/{default}:refs/remotes/origin/{default}"] + \
                [f"+refs/pull/{p['number']}/head:refs/pr/{p['number']}" for p in prs]
        tf = time.time()
        for i in range(0, len(specs), 40):  # commit graph only
            r = subprocess.run(GITC + ["fetch", "-q", "--filter=tree:0", "origin"] + specs[i:i + 40], cwd=rdir, env=ENV,
                               capture_output=True, text=True, timeout=1800)
            if r.returncode != 0:  # some PR refs may be gone: retry one by one
                for s in specs[i:i + 40]:
                    subprocess.run(GITC + ["fetch", "-q", "--filter=tree:0", "origin", s], cwd=rdir, env=ENV,
                                   capture_output=True, text=True, timeout=1800)
        meta["fetch_commits_s"] = round(time.time() - tf)
        # resolve base/head for all PRs before any shallow fetch
        plan = []
        for p in prs:
            rec = dict(pr_id=p["pr_id"], number=p["number"], group=p["group"], role=p["role"], agent=p["agent"],
                       created_at=p["created_at"], merged=p["merged"])
            try:
                head = git(rdir, "rev-parse", "--verify", "-q", f"refs/pr/{p['number']}^{{commit}}").strip()
            except Exception:
                rec["status"] = "head_ref_missing"; plan.append(rec); continue
            if p.get("last_sha"):
                ok = subprocess.run(GITC + ["cat-file", "-e", p["last_sha"] + "^{commit}"], cwd=rdir, env=ENV,
                                    capture_output=True).returncode == 0
                rec["aidev_last_sha_reachable"] = ok
                if ok and p["last_sha"] != head:
                    rec["head_ref_differs_from_aidev"] = True; head = p["last_sha"]
            at = git(rdir, "rev-list", "-1", "--first-parent", f"--before={p['created_at']}",
                     f"refs/remotes/origin/{default}", check=False).strip()
            base = git(rdir, "merge-base", at, head, check=False).strip() if at else ""
            rec["base_method"] = "merge_base_at_creation"
            if not base and p.get("first_sha"):
                base = git(rdir, "rev-parse", "-q", "--verify", p["first_sha"] + "^1", check=False).strip()
                rec["base_method"] = "first_commit_parent"
            if not base or base == head:
                rec["status"] = "base_unresolved"; plan.append(rec); continue
            rec.update(base=base, head=head, status="planned"); plan.append(rec)
        shas = sorted({x for r in plan if r["status"] == "planned" for x in (r["base"], r["head"])})
        tf = time.time()
        for i in range(0, len(shas), 40):
            git(rdir, "fetch", "-q", "--refetch", "--depth=1", "--filter=blob:none", "origin", *shas[i:i + 40],
                timeout=3600, check=False)
        meta["fetch_trees_s"] = round(time.time() - tf)
        prf = open(os.path.join(odir, "prs.jsonl"), "x"); spf = open(os.path.join(odir, "supps.jsonl"), "x")
        for rec in plan:
            if rec["status"] != "planned":
                prf.write(json.dumps(rec) + "\n"); continue
            try:
                handle_pr(rdir, rec, spf)
            except Exception as e:  # noqa: BLE001
                rec["status"] = "error"; rec["error"] = str(e)[:300]
            prf.write(json.dumps(rec) + "\n"); prf.flush()
        prf.close(); spf.close()
        meta["status"] = "done"
    except Exception as e:  # noqa: BLE001
        meta["status"] = "error"; meta["error"] = str(e)[:500]
    meta["seconds"] = round(time.time() - t0)
    meta["git_dir_bytes"] = int(subprocess.run(["du", "-sk", rdir], capture_output=True, text=True).stdout.split()[0]) * 1024 \
        if os.path.exists(rdir) else 0
    json.dump(meta, open(os.path.join(odir, "repo.json"), "x"), indent=1)
    log(full, meta.get("status"), meta.get("seconds"), "s", meta.get("git_dir_bytes", 0) // 2**20, "MB", meta.get("error", ""))
    return meta


def handle_pr(rdir, rec, spf):
    base, head = rec["base"], rec["head"]
    diff = git(rdir, "diff", "-M", "--unified=0", "--no-color", "--no-ext-diff", base, head, "--", "*.py", "*.pyi",
               timeout=1800)
    files = parse_diff(diff)
    rec["n_py_files"] = len(files)
    rec["py_added_lines"] = sum(1 for f in files.values() for _, t in f["added"] if t.strip())
    keys = defaultdict(lambda: [[], []]); meta = {}
    for path, f in files.items():
        for ln, t in f["added"]:
            for sp in detect(t):
                k = key_of(path, sp); keys[k][0].append(ln); meta[k] = sp
        for ln, t in f["removed"]:
            for sp in detect(t):
                k = key_of(f["old"] or path, sp); keys[k][1].append(ln); meta[k] = sp
    added_units = []; removed_units = []
    for k, (al, rl) in keys.items():
        net = len(al) - len(rl)
        if net > 0:
            w = net / len(al)
            added_units += [(k, ln, w) for ln in al]
        elif net < 0:
            removed_units.append((k, -net))
    sa_added = [(k, ln, w) for k, ln, w in added_units if meta[k]["kind"] in SA_KINDS]
    rec["added_sa"] = round(sum(w for _, _, w in sa_added), 3)
    rec["removed_sa"] = sum(n for k, n in removed_units if meta[k]["kind"] in SA_KINDS)
    rec["added_broad"] = round(sum(w for k, _, w in sa_added if meta[k]["broad"]), 3)
    rec["added_pragma"] = round(sum(w for k, _, w in added_units if meta[k]["kind"] == "pragma_no_cover"), 3)
    if rec["n_py_files"] > SIZE_CAP_FILES or rec["py_added_lines"] > SIZE_CAP_ADDED:  # amendment A1 (RUN_LOG)
        rec["checked"] = False; rec["status"] = "excluded_size"; return
    if not sa_added:
        rec["checked"] = False; rec["status"] = "done"; return
    # checker run on changed files at base and head
    sdir = os.path.join(SCR, f"snap_{rec['pr_id']}"); odir = os.path.join(SCR, f"out_{rec['pr_id']}")
    shutil.rmtree(sdir, ignore_errors=True); shutil.rmtree(odir, ignore_errors=True)
    os.makedirs(odir); os.chmod(odir, 0o777)
    # Efficiency (RUN_LOG 14:20): check only files that carry SA suppressions -- head: files with added SA
    # suppressions (all that useless-at-birth needs); base: changed files whose base blob contains a marker.
    head_files = sorted({k[0] for k, _, _ in sa_added if files.get(k[0], {}).get("status") != "D"})
    cand = [f["old"] or p for p, f in files.items() if f["status"] != "A"]
    base_files = []
    for i in range(0, len(cand), 200):
        r = subprocess.run(GITC + ["grep", "-l", "-E", r"#.*(noqa|type: *ignore|pylint: *(disable|skip-file)|mypy: *ignore-errors)",
                                   base, "--"] + cand[i:i + 200], cwd=rdir, env=ENV, capture_output=True, text=True, timeout=900)
        base_files += [x.split(":", 1)[1] for x in r.stdout.splitlines() if ":" in x]
    rec["n_checked_head_files"] = len(head_files); rec["n_checked_base_files"] = len(base_files)
    hok = write_snapshot(rdir, head, head_files, os.path.join(sdir, "head"))
    bok = write_snapshot(rdir, base, base_files, os.path.join(sdir, "base"))
    open(os.path.join(sdir, "head.files"), "w").write("\n".join(hok) + ("\n" if hok else ""))
    open(os.path.join(sdir, "base.files"), "w").write("\n".join(bok) + ("\n" if bok else ""))
    subprocess.run(["chmod", "-R", "a+rX", sdir])
    rc, secs = run_container(sdir, odir)
    rec["container_rc"] = rc; rec["container_s"] = round(secs, 1); rec["checked"] = True
    labels = {}
    for side, flist in (("head", hok), ("base", bok)):
        ruff = ruff_results(os.path.join(odir, f"{side}.ruff.json"))
        mypy, mfail = mypy_results(os.path.join(odir, f"{side}.mypy.txt"))
        pyl = pylint_results(os.path.join(odir, f"{side}.pylint.txt"))
        failed = set()
        try:
            if open(os.path.join(odir, f"{side}.ruff.rc")).read().strip() not in ("0", "1"):
                failed |= {("ruff", f) for f in flist}
        except Exception:
            failed |= {("ruff", f) for f in flist}
        try:
            prc = int(open(os.path.join(odir, f"{side}.pylint.rc")).read().strip())
            if prc == 124 or prc & 32:
                failed |= {("pylint", f) for f in flist}
            for line in open(os.path.join(odir, f"{side}.pylint.txt"), errors="replace"):
                mm = re.match(r"^(.+?):\d+: \[E0001", line)
                if mm:
                    failed.add(("pylint", mm.group(1)))
        except Exception:
            failed |= {("pylint", f) for f in flist}
        if ruff is not None:  # syntax errors -> ruff reports E999/'SyntaxError' entries: mark file failed
            try:
                for m in json.load(open(os.path.join(odir, f"{side}.ruff.json"))):
                    if m.get("code") in (None, "E999") or "SyntaxError" in str(m.get("message", ""))[:40]:
                        failed.add(("ruff", m["filename"].replace(f"/snap/{side}/", "")))
                        failed.add(("pylint", m["filename"].replace(f"/snap/{side}/", "")))
            except Exception:
                pass
        labels[side] = (ruff, mypy, mfail, pyl, failed, set(flist))
    # head: added suppressions -> useless at birth
    ruff, mypy, mfail, pyl, failed, present = labels["head"]
    for k, ln, w in sa_added:
        sp = meta[k]
        lab = classify(sp, k[0], ln, ruff, mypy, mfail, pyl, failed) if k[0] in present else "undecidable"
        spf.write(json.dumps(dict(pr_id=rec["pr_id"], group=rec["group"], agent=rec["agent"], side="head_added",
                                  path=k[0], line=ln, weight=round(w, 4), kind=sp["kind"], scope=sp["scope"],
                                  codes=k[3], coded=sp["coded"], broad=sp["broad"], label=lab)) + "\n")
    # base: suppressions in changed files at base; removed at head?
    ruff, mypy, mfail, pyl, failed, present = labels["base"]
    removed_lines = defaultdict(set)
    for p, f in files.items():
        for ln, t in f["removed"]:
            removed_lines[f["old"] or p].add(ln)
    for f in sorted(present):
        try:
            src = open(os.path.join(sdir, "base", f), errors="replace").read().split("\n")
        except Exception:
            continue
        for i, t in enumerate(src, 1):
            for sp in detect(t):
                if sp["kind"] not in SA_KINDS:
                    continue
                lab = classify(sp, f, i, ruff, mypy, mfail, pyl, failed)
                spf.write(json.dumps(dict(pr_id=rec["pr_id"], group=rec["group"], agent=rec["agent"], side="base_existing",
                                          path=f, line=i, kind=sp["kind"], scope=sp["scope"], codes=",".join(sp["codes"]),
                                          coded=sp["coded"], broad=sp["broad"], label=lab,
                                          line_removed_in_pr=i in removed_lines[f])) + "\n")
    shutil.rmtree(sdir, ignore_errors=True); shutil.rmtree(odir, ignore_errors=True)
    rec["status"] = "done"


def main():
    sel = os.path.join(STUDY, "outputs/phase2/selection")
    repos = list(csv.DictReader(open(os.path.join(sel, "sample_repos.csv"))))[:MAXR]
    repos.sort(key=lambda r: (r["stratum"] != "H", int(r["order"])))  # amendment A4: stratum H first (run order only)
    prs = defaultdict(list)
    for r in csv.DictReader(open(os.path.join(sel, "sample_prs.csv"))):
        prs[r["full_name"]].append(r)
    log("start", RUN, len(repos), "repos")
    t0 = time.time()
    with ThreadPoolExecutor(WORKERS) as ex:
        metas = list(ex.map(lambda r: process_repo(r, prs[r["full_name"]]), repos))
    json.dump(dict(run=RUN, repos=len(repos), seconds=round(time.time() - t0),
                   repo_bytes=sum(m.get("git_dir_bytes", 0) for m in metas)),
              open(os.path.join(OUT, "run_meta.json"), "x"), indent=1)
    log("end", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
