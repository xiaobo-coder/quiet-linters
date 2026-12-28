# DESIGN — study-001: "Agents suppress less, but worse?"

Status: **FROZEN v1 (2026-11-18)** — see `SHA256SUMS`. Before the freeze this file was DRAFT; revision notes at the end.
Scope: **Python only, phases 1–2.** RQ3 (post-merge PUI, FSE'25-style history chains) is phase 3 and out of scope here.
No model calls anywhere in this study. No GitHub token / REST API; data come from AIDev (Hugging Face) and public `git` over HTTPS.

## 1. Questions

- **RQ1 Prevalence.** How often do agent PRs add static-analysis suppressions, compared with human PRs in the same repositories? (per PR; per KLOC of added Python lines; by agent and by tool)
- **RQ2 Quality.** Among added suppressions, what share is (a) *broad* (blanket = no rule code, or block/file scope) and (b) *useless at birth* (the pinned checker reports it as unused at the PR head)? Agent vs human.
- **RQ4 Hygiene.** How often do agent PRs remove pre-existing suppressions; in phase 2, how often do they remove suppressions that were useless at the base commit, versus leave them in touched files?
- **RQ5 Review response.** Merge rate and review/comment activity of PRs that add suppressions vs PRs that do not; share of human review comments that mention suppressions; suppressions added in an earlier commit and gone at the PR head ("removed before head").
- Headline hypothesis (OVERLAP.md §6): agents add suppressions **no more often** than humans, but a **higher share of theirs are useless or broad**. Two-sided tests throughout.

## 2. Data

- AIDev v5, HF revision `b37f9fd1613cfec55886105bb76721918d015dc7` (AIDev-pop, repos > 100 stars): `pull_request`, `repository`, `pr_commits`, `pr_commit_details` (per-commit per-file patch), `pr_reviews`, `pr_review_comments`, `pr_comments`. File sha256 and sizes: `data/aidev_SHA256SUMS.txt`, `data/aidev_sizes.txt`.
- AIDev v3, revision `3ca0045773097b138b064550dfd6e72229f40bee`: `human_pull_request` (6,618 human PRs, created 2025-01-01..2025-06-28, sampled by the AIDev authors from the same repositories as agent PRs, repos > 500 stars). **Verified: no AIDev version contains patches or commits for these human PRs** (0 of 6,618 ids in v3 or v5 `pr_commit_details`/`pr_commits`). v4/v5 contain no human PR table.
- Public git (HTTPS, no credentials, no REST API) for phase 2 and for all human-PR diffs: `git ls-remote --symref` for the default branch, `git fetch` of `refs/pull/<N>/head` and of the default branch.
- Untrusted-data rule: downloaded files and clones live under `data/`; nothing in them is executed; parquet is read with `python3 -I`; checkers run in a container with `--network none`, read-only mounts, repository configuration ignored (no plugins can load).

## 3. Units and scope

- **Repository scope (primary):** AIDev-pop repositories with `repository.language == 'Python'` (v5 metadata).
- **File scope:** paths ending in `.py` or `.pyi`.
- **Unit of analysis:** the PR. Clustering unit for inference: the repository.
- **Agent PR eligible for phase 1:** in scope repo, ≥ 1 `pr_commit_details` row for a Python file. PRs where any Python-file row has a null patch (GitHub omits large patches) are kept but flagged `patch_incomplete`; sensitivity analysis excludes them.
- **Human PR eligible:** in v3 `human_pull_request`, repo in scope, author login not ending in `[bot]` and not in {dependabot, renovate, pre-commit-ci, github-actions, copilot, devin-ai-integration, google-labs-jules}, body without an agent signature (`Co-Authored-By: Claude`, `Generated with Claude Code`, `codex`, `cursor` branch markers are not observable — residual contamination is a stated threat), and `html_url` not in v5 agent PRs.

## 4. Suppression detectors (regex, per source line; `code/supp_detect.py`, tests in `code/tests/test_detect.py`)

| kind | pattern (comment) | tool | codes | scope |
|---|---|---|---|---|
| noqa | `# noqa` / `# noqa: E501,F401` (case-insensitive) | ruff/flake8 | codes after `:` | line |
| ruff_file_noqa | `# ruff: noqa[: codes]`, `# flake8: noqa[: codes]` | ruff/flake8 | optional | file |
| type_ignore | `# type: ignore` / `# type: ignore[code,...]` | mypy | bracket list | line |
| mypy_file_ignore | `# mypy: ignore-errors` | mypy | none | file |
| pyright_ignore | `# pyright: ignore[...]` | pyright | bracket list | line |
| pylint | `# pylint: disable=`, `disable-next=`, `disable-line=`, `skip-file` | pylint | `=` list | `disable-next`/`disable-line` or trailing `disable` → line; own-line `disable` → block; `skip-file` → file |
| nosec | `# nosec` / `# nosec B602` | bandit | `Bnnn` list | line |
| pragma_no_cover | `# pragma: no cover` | coverage | — | **control only** (not a static-analysis suppression; never pooled with the others) |

- **coded** = at least one rule code given and none is `all`. **broad** = not coded OR scope ∈ {block, file}. **targeted** = coded AND line scope.
- A line may carry several suppressions; each counts. Markers inside string literals are a known small false-positive source (no tokenizer on patch fragments).
- **PR-level net counting (phase 1).** For each PR, every `+`/`-` line of every Python-file patch over all commits is scanned; suppressions are keyed by (path, kind, scope, codes). Net(key) = #added − #removed. Positive net → *added* suppressions; negative net → *removed* suppressions. A suppression that is merely carried over on an edited line cancels. Gross added/removed counts are also stored. Removals in files with status `removed` are counted separately (`removed_by_file_deletion`).
- **Removed before head (RQ5):** per key, gross added > max(net, 0) with at least one later-commit removal (commit order = order of first appearance in `pr_commits`).
- **Added-line denominator:** non-blank added lines in Python files (gross over commits; phase 2 uses the base..head diff).
- **Config-level weakening (exploratory, descriptive only):** added lines in `pyproject.toml`, `setup.cfg`, `tox.ini`, `.flake8`, `ruff.toml`, `.ruff.toml`, `.pylintrc`, `pylintrc`, `mypy.ini`, `.pre-commit-config.yaml` matching `ignore|extend-ignore|per-file-ignores|disable|ignore_errors|ignore_missing_imports|exclude`.

## 5. Phase 1 outputs (agent PRs only; descriptive)

Per agent and pooled: eligible PRs; share of PRs with ≥ 1 net-added SA suppression; added suppressions per KLOC; tool mix; broad share; coded share; top codes; share of PRs with net-removed suppressions (RQ4); removal-by-file-deletion share; RQ5 merge rate (merged_at not null) for PRs with vs without net-added suppressions, review counts, share of human (non-bot) review/inline/issue comments matching the suppression-mention regex
`noqa|type:\s*ignore|type-ignore|pylint:\s*disable|pylint disable|nosec|pragma: no cover|suppress(ed|ing|ion)?\b.*(warning|lint|error|type)|(lint|type|mypy|ruff|flake8|pylint)\s+(warning|error)s?\s+(ignored|silenced)`.
Agent-vs-agent contrasts in phase 1 are descriptive (no tests). Repo-clustered bootstrap 95% CIs are reported for per-agent proportions.

## 6. Phase 2 sample (rule frozen here)

1. Candidate repos: scope repos with ≥ 1 phase-1 agent PR that has ≥ 1 net-added SA suppression (count per repo per agent = `n_supp_prs`).
2. **Stratum H (human baseline):** scope repos with ≥ 1 eligible v3 human PR and ≥ 1 eligible agent PR (any). All such repos are included (expected ≤ 154).
3. **Stratum A:** remaining slots up to 250 repos total. Round-robin over agents in the fixed order Claude_Code, OpenAI_Codex, Copilot, Cursor, Devin, Google_Jules; each turn takes that agent's next not-yet-selected repo ranked by `n_supp_prs` desc, then `full_name` asc; agents with no remaining repos are skipped.
4. **Pilot** = first 20 repos of the combined order (stratum H ranked by total eligible agent PRs desc, interleaved 1:1 with stratum A order) — used for time/disk projection only; its results are reported as pilot.
5. PRs per repo: all agent PRs with net-added SA suppressions, capped at 20 per repo by ascending `sha256(str(pr_id))`; all eligible human PRs (cap 30, same ordering); plus, for RQ1 in stratum H, up to 30 eligible agent PRs of any kind (same ordering) for the diff-only prevalence comparison.
6. Stop rule: if the pilot projects > 80 GB disk or > 12 h wall clock for 250 repos, stop after the pilot and report.

## 7. Phase 2 procedure

- **Git (host, no code execution):** `git init` + `git fetch --filter=blob:none` is not used (needs lazy network during archive); instead `git fetch --depth=<n_commits+1>` of `refs/pull/<N>/head` (agent: n from `pr_commits`; human: 50) and `git fetch --shallow-since=2024-11-01` of the default branch. Head = PR head ref tip (if AIDev's last commit sha is reachable it is used instead and the mismatch is logged). Base = `git merge-base <default> <head>`; if none, the first-parent ancestor at depth n (agent) or the PR is marked `base_unresolved` and dropped. Git runs with `-c core.hooksPath=/dev/null -c protocol.file.allow=never`, `GIT_TERMINAL_PROMPT=0`, no credential helper.
- **Diff:** `git diff -M --unified=0 base head -- '*.py' '*.pyi'`; same detectors on the diff (now base..head; net by construction).
- **Snapshot:** `git archive <sha>` of the tree (only `.py/.pyi` files plus nothing else) into a scratch dir; deleted after each PR.
- **Container:** image `aidev-supp-checkers:1` (`code/docker/Dockerfile`; base `python@sha256:a0f57064cbdcd6285fa45f51237ab0b35ea8ebaed06a1f5973e89e19dfb86704` = Python 3.12.15; `ruff==0.17.5`, `mypy==2.4.1`, `pylint==4.1.4`, astroid 4.3.4). Run flags: `--network none --read-only --tmpfs /tmp --cpus 2 --memory 3g --user 10001`, snapshot mounted read-only. At most 2 containers concurrently; host side under `nice -n 10`. Per-tool timeout 300 s per snapshot.
- **Checkers, on the PR's changed Python files only, at base and at head, repository configuration ignored:**
  - ruff: `ruff check --isolated --no-cache --select ALL --output-format json <files>`; RUF100 messages classify each `noqa` as `unused` (useless), `unknown` (code not a ruff rule → *undecidable*), `non-enabled`/`duplicated` (recorded). With `--select ALL` "useless" means *no ruff rule fires there*, a conservative (lower-bound) notion.
  - mypy: `mypy --config-file= --warn-unused-ignores --ignore-missing-imports --follow-imports=silent --no-incremental --cache-dir=/dev/null --show-error-codes <files>`; `unused-ignore` → useless. Third-party dependencies are **not installed**: mypy labels are *environment-dependent* and reported separately (secondary), never pooled into the primary useless share.
  - pylint: `pylint --rcfile=/opt/empty-pylintrc --enable=all --persistent=n --score=n --output-format=parseable <files>`; `I0021 useless-suppression` → useless, `I0020 suppressed-message` → useful. Pylint codes whose firing depends on installed dependencies (`import-error` E0401, `no-name-in-module` E0611, `no-member` E1101, `c-extension-no-member` I1101) are *undecidable*.
  - nosec, pyright, mypy file-level, ruff file-level noqa: not checked (no cheap unused-report) → *undecidable*; counted in broad share only.
- **Useless at birth:** a suppression on a head line that is an added line of base..head and is reported useless at head by its checker. Line matching via the diff's new-line numbers.
- **RQ4 (phase 2):** suppressions reported useless at base in files the PR changes: share removed at head vs kept.
- **Checker failures** (syntax error under Python 3.12, timeout, crash) → the file is *undecidable*; failure rate is reported; gate: if > 20 % of checked suppressions are undecidable for a tool, that tool's useless share is NON_INFORMATIVE.

## 8. Agent-vs-human comparison (confirmatory; computed only after this freeze)

- Population: stratum H repos; both groups measured with the **same git-derived base..head diff** (AIDev patches are not used for the comparison, to avoid measurement asymmetry).
- **H1 (RQ1):** difference in share of PRs with ≥ 1 added SA suppression, agent − human.
- **H2a (RQ2, broad):** difference in broad share among added SA suppressions, agent − human.
- **H2b (RQ2, useless):** difference in useless-at-birth share among *decidable* added suppressions (ruff + pylint pooled; mypy secondary), agent − human.
- Estimator: pooled proportions over all PRs/suppressions in the matched repo set. Secondary estimator: mean over repos of within-repo differences (repos with ≥ 1 unit in both groups).
- Inference: **repository-clustered bootstrap** (resample repos with replacement, B = 10,000, seed 20261118), two-sided 95 % percentile CI; two-sided bootstrap p (2·min tail share of the centred distribution); Holm over {H1, H2a, H2b}.
- **Smallest effect of interest:** H1: 1 percentage point; H2a/H2b: 10 percentage points.
- **Decision words** (per hypothesis): `SUPPORTED` = Holm-adjusted p < .05, CI excludes 0, and the point estimate meets the SESOI in the predicted direction (H1: agent ≤ human i.e. diff < 0; H2: diff > 0); `CONTRADICTED` = same but in the opposite direction; `DIFFERENCE_NOT_ESTABLISHED` = otherwise; `NON_INFORMATIVE` = fewer than 14 repos with both groups, or fewer than 30 added suppressions per group (H2a) / 30 decidable added suppressions per group (H2b), or the undecidable gate fails.
- Sensitivity (labelled as such): agent PRs restricted to created ≤ 2025-06-30 (human sample window); excluding `patch_incomplete`; per-agent contrasts; excluding test files (`test_*.py`, `*_test.py`, `tests/`).
- Threats noted in advance: human sample is small, older (H1 2025) and from > 500-star repos; invisible agent use among "human" PRs biases toward no difference; changed-files-only checking and missing dependencies bias mypy/pylint; ruff `--select ALL` makes "useless" conservative.

## 9. Revision notes
- 2026-11-18 DRAFT written after: dataset schema inspection, verification that no human-PR patches exist in any AIDev version, checker image build and a synthetic smoke test (`scratch/smoke/a.py`). No agent-vs-human quantity had been computed. Phase-1 agent-only descriptives may run before or after the freeze (they contain no comparison).
- 2026-11-18 FROZEN v1.
