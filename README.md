# Quiet Linters: artifact

Data and scripts for the paper "Quiet Linters: Measuring Warning Suppression in Agent-Linked Python Pull Requests"
by Xiaobo Chen (University of Massachusetts Amherst; ORCID [0009-0008-7235-6205](https://orcid.org/0009-0008-7235-6205))
and Danqing Ma (Northeastern University). Version 1.0.

## What the study is about

A suppression comment changes which diagnostics a static analyzer reports. A pull request can therefore clear a diagnostic while leaving program behavior unchanged.

```python
user = find_user(uid)
name = user.name  # type: ignore[union-attr]   <- the warning is gone, the possible None is still there
```

The study counts such comments (`# noqa`, `# type: ignore`, `# pyright: ignore`, `# pylint: disable`, `# nosec`
and their file-level forms) in PRs written by six AI coding agents and in PRs written by people, in the same Python
repositories of the public AIDev dataset. It asks three questions, each tested under a plan frozen before the
comparison:

1. How often do agent and human PRs add a suppression? (H1)
2. How often is an added suppression broad, that is, blanket or wider than one line? (H2a)
3. How often does an added `noqa` suppress nothing at the PR head? (H2b)

## Same-task and archive checks

The original archive estimate was +3.53 percentage points. Removing 56 suppression-selected agent PRs and their controls gave −1.75 points before rematching and −1.62 afterward. In a separate analysis of public SWE-rebench data, 59,797 eligible OpenHands attempts and their upstream references covered 5,683 GitHub issues across 1,669 repositories. Giving each issue equal weight yielded 1.18% versus 4.47% with an added suppression. On 53,378 comparable pairs, counting only shared, pre-existing non-test files narrowed the difference by 1.98 points (95% interval +1.36 to +2.61). The benchmark covers one model and the upstream provenance does not establish unassisted human authorship. Source revisions, denominators, extraction and sensitivity definitions are in [the benchmark protocol](paper/posthoc/same-issue/README.md).

The supplemental coverage study measured 765 additional agent landings. On fixed strata in 22 repositories, excluding prior acquisitions narrowed the screen-positive difference between unreadable and readable agent landings by 5.13 points (paired 95% interval 3.07 to 7.18). A second repair system contributed 5,547 eligible SWE-agent 70B attempts on 220 issues also attempted by OpenHands. SWE-agent minus OpenHands was −0.39 points (−1.29 to +0.52). Only six upstream fixes were positive on that support. [Data, protocols and reanalysis](paper/posthoc/coverage-and-scaffolds/README.md)

## Main results

| Question | Agent | Human | Agent minus human | Reading |
|---|---|---|---|---|
| (1) PRs that add a suppression, frozen test | 14.9% | 8.7% | +6.2 ± 1.5 pp, 131 repositories | agents more often, against the prediction |
| (1) same repository and PR size, PRs that add Python (post hoc) | | | −0.1 ± 1.8 pp | no clear gap |
| (1) suppressions per 1,000 added Python lines (post hoc) | 2.08 | 2.01 | | about the same |
| (2) broad share of added suppressions, frozen test | 33.8% | 71.2% | −37.4 ± 11.2 pp, 23 repositories | agents less often broad, against the prediction |
| (1) per 1,000 added Python lines, same repositories, 2026 commits (post hoc) | 2.05 | 2.09 | −0.04 ± 0.25, 101 repositories | about the same |
| (2) broad share, same repositories, 2026 commits (post hoc) | 13.5% | 14.8% | −1.4 ± 5.4 pp, 69 repositories | no clear gap |
| (3) unused `noqa` at birth, frozen test | | | 7 matched repositories | not informative |

Estimates are mean ± bootstrap SD (repository-clustered). The per-PR gap shrinks after accounting for larger agent PRs and unequal
sample filters; the breadth gap comes mostly from blanket human `# type: ignore` comments in a few repositories and did not replicate
in 2026 commits from the same repositories.
All results describe PRs below the frozen size cap (at most 50 changed Python files and 5,000 added lines).

In a post hoc check of numbered two-parent PR merges, the April–November size-adjusted difference was +6.2 percentage points (95% repository interval 2.3 to 10.3; 21 paired repositories). On branches with one incoming non-merge commit it was −1.4 points (−4.0 to 2.0; 13 repositories). On 2,141 merges sharing a repository, Python-size quintile and exact incoming commit count with the other group, the difference was +5.9 points before balancing commit count and +5.8 points afterward (95% interval +1.0 to +10.2). The paired change was −0.18 points (−0.65 to +0.63). The signed label records a signature anywhere on a branch. Six paired repositories supported the December per-line check. The protocol, exclusion flow and denominators are in `paper/posthoc/pr-merges/` and `paper/expected/pr_merges.json`.

In 64 repositories, the matched frequency gap in warning suppression was +3.5 percentage points. Of 102 agent-linked pull requests with a new directive, 52 had previously been fetched solely because their patches contained suppressions. Removing this sampling stratum and rematching changed the gap to −1.6 points (95% interval −4.1 to +0.8). After recovering additional Git objects and removing all Phase 2 selections, 534 agent-linked and 1,181 unmarked landings in 27 repositories yielded −2.3 points (95% interval −4.7 to +0.1). Neither equivalence margin passed after these exclusions. In the initial matched cohort, 20 repositories supplied breadth observations in both groups and ten supplied decidable unused labels. The corresponding counts after recovery and full exclusion were 9 and 3. Acquisition protocols, candidate-level deltas, sensitivity results and extraction code are in `paper/posthoc/concurrent-controls/prior-sampling/`. The offline replay regenerates the two new outputs together with the preceding 76. A resumable exporter for separate all-state PR creation records is in `paper/posthoc/concurrent-controls/open-export/`.

## Reproduce the paper's numbers

Requirements: CPython 3.12 (tested with 3.12.15, standard library only) and a POSIX shell (on Windows: Git Bash, `sh reproduce.sh`).
No network, no Docker and no model calls.

The compact distribution keeps 35 larger inputs in `data/inputs.tar.xz`. The command below restores and verifies them automatically. To inspect the data first, run `python3 -I data/restore_inputs.py` from the repository root. The file paths and contents after restoration match the full release.

```sh
./reproduce.sh
```

The script reruns every analysis step on the derived data, writes `paper/generated/` and compares each file byte for
byte with `paper/expected/`. It ends with `All outputs reproduce byte for byte.` It also re-derives the three frozen
confirmatory results from the per-PR records and checks them against the frozen `summary.json`.

The reference JSON files match the documented CPython 3.12 runtime. Comparing the previous package with two reruns identified 217 last-place floating-point differences across 18 JSON files, all smaller than 7×10⁻¹³. All integers, categories, paper tables and figures agreed. The underlying frozen study data and checksums are preserved.

Further checks:

```sh
# detector unit tests (prints "all tests passed 22")
python3 -I -c "import sys, runpy; sys.path.insert(0, 'study-001/code'); runpy.run_path('study-001/code/tests/test_detect.py', run_name='__main__')"
# commit attribution rule of the held-out sample (prints "attribution tests passed 11")
python3 -I paper/analysis/test_attribution.py
# numbered-merge parsing, common support and sparse intervals
python3 -I paper/analysis/test_pr_merges.py
# file integrity
shasum -a 256 -c MANIFEST.sha256
# frozen plan
cd study-001 && shasum -a 256 -c SHA256SUMS
```

On first run `reproduce.sh` unpacks `study-001/outputs/phase2/full1/repos.tar.gz`; `.gitignore` keeps the unpacked
folder and `paper/generated/` out of git.

## Layout

```
quiet-linters/
  reproduce.sh           reruns all analyses and checks them against paper/expected/
  MANIFEST.sha256        SHA-256 of every file
  study-001/
    DESIGN.md            frozen analysis plan (hashes in SHA256SUMS)
    code/                detector (supp_detect.py) and tests, mining, sampling, diff, checker and statistics
                         scripts, checker container definition (docker/)
    outputs/phase1/      agent PRs from the AIDev patches: per-PR and per-suppression counts
    outputs/phase2/      agent and human PRs rebuilt from public git: sample, per-PR records, per-suppression
                         labels, frozen confirmatory summary (full1/analysis_confirmatory/summary.json)
  paper/
    analysis/            scripts that make every number, table and figure of the paper
    expected/            their outputs, for the byte-for-byte check
    audit/               100-item detector audit: codebook, blind sheet, key, model coder (codex2/),
                         two human raters (human/)
    posthoc/             data, predictions and results of the post hoc checks (table below)
```

## Post hoc checks

Each check after the frozen tests has its predictions and decision rules in `paper/posthoc/PREDICTIONS-<round>.md`,
written and hashed before it was run, and from round F on its outcome in `RESULTS-<round>.md`. None of them changes
the frozen tests. Steps marked "fetch" need network access to github.com or the AIDev files and are not run by
`reproduce.sh`; their outputs are included, and `reproduce.sh` runs the analysis step on them.

| Round | Question | Script (in `paper/analysis/`) | Data | Paper |
|---|---|---|---|---|
| A, B | PR size, PRs that add Python, merged PRs, per-line rates, repository robustness | `make_posthoc.py` | Phase 2 | Sec. 5.3 |
| B | breadth without the agent patch screen; screen recall; common cohort; no size cap | `make_posthoc2.py` | Phase 2 | Secs. 5.3, 5.4 |
| C | period and size together; equal-repository breadth; breadth within `noqa` | `make_posthoc3.py` | Phase 2 | Secs. 5.3, 5.4 |
| E | held-out commit sample from other repositories | `extract_heldout.py` (fetch), `analyze_heldout.py` | `posthoc/heldout/` | Sec. 5.6 |
| F | ruff and mypy with each project's own configuration | `run_projcfg.py` (fetch, Docker) | `posthoc/projcfg/` | Sec. 5.8 |
| G | merged Python PRs within repository-by-size cells | `make_posthoc4.py` | Phase 2 | Sec. 5.3 |
| H | when in the PR the suppression arrives | `run_commitorder.py` (fetch) | `posthoc/commitorder/` | SI S1 |
| I | bounds for the human PRs without a base | `make_posthoc5.py` | Phase 2 | Sec. 7 |
| J | survival of added suppressions after merge | `run_survival.py` (fetch) | `posthoc/survival/` | Sec. 5.9, SI S2 |
| K | agent PRs in five other languages | `mine_ml.py` (fetch), `make_posthoc6.py` | `posthoc/multilang/` | SI S3 |
| L | agent vs human PRs in TypeScript, Go and Rust | `run_langdiff.py` (fetch) | `posthoc/langdiff/` | SI S3 |
| M | pooled H1 on the PRs of shared repository-by-size cells | `make_posthoc7.py` | Phase 2 | Sec. 5.3 |
| N | a base robust to rebased PR branches | `run_rebase.py`, `rebase_base.py` | `posthoc/rebase/` | Sec. 5.7 |
| O | detector recall in the Phase 2 diffs | `run_recall.py` | `posthoc/recall/` | Sec. 4.8 |
| P | comment-aware detection (Python tokenizer) | `run_comments.py` | `posthoc/comments/` | Sec. 7 |
| Q | what the suppressed warnings say (remove the comment, rerun the checker) | `run_semantic.py` (Docker) | `posthoc/semantic/` | Sec. 5.5 |
| R | mypy with project dependencies (pilot) | `run_deps.py` (Docker, network for wheels) | `posthoc/deps/` | Sec. 5.5 |
| - | PRs removed by the size cap | `make_posthoc8.py` | Phase 2 | Sec. 5.3 |
| - | absolute-exceedance two-sided p for the frozen tests | `check_pvalue.py` | Phase 2 | Sec. 4.5 |
| S | H2a per repository: direction counts, same repository weights in both groups | `make_posthoc9.py` | Phase 2 | Table 7 |
| T | symmetric base handling: can git rebuild the PRs left without a base? | `run_symbase.py` (fetch) | `posthoc/symbase/` | Sec. 7 |
| U | one model per outcome: rate ratio per line, odds ratios of adding and of breadth; kept and capped PRs | `make_posthoc10.py` | Phase 2, `posthoc/rebase/` | Secs. 5.3, 5.4 |
| V | both bases against the PR diff shown by github.com (160 sampled PRs; counts only, no code kept) | `run_ghdiff.py` (fetch) | `posthoc/ghdiff/` | Sec. 5.7 |
| W | landing on the default branch and fate 180 days later (verified landing, common horizon; statuses only, no code kept) | `run_landing.py` (fetch) | `posthoc/landing/` | Sec. 5.9, SI S2 |
| X | same 141 repositories, commits 2026-04 to 2026-11, one rule for both groups (derived counts only) | `clone_samerepo.py`, `extract_heldout.py` (fetch), `analyze_samerepo.py` | `posthoc/samerepo/` | Sec. 5.6 |
| XP | non-merge commits with a trailing PR number, a proxy for squash merges | `mark_squash.py`, `analyze_samerepo_pr.py` | `posthoc/samerepo/squash_shas.json.gz` | Sec. 5.6 |
| Numbered merges | two-parent merges on the default branch in April–November and December 1–14 | `extract_pr_merges.py`, `analyze_pr_merges.py`, `check_pr_merges.py` | `posthoc/pr-merges/` | Sec. 5.6, Table 8 |

`make_audit.py`, `space_bracket.py`, `extract_heldout.py` and `build_audit_xlsx.py` need repository clones and are not
run by `reproduce.sh`; their outputs are included.

Safety note: some projects' type-checker configurations load plugin files from the repository, so running mypy or
pylint on a checkout can execute repository code. Rounds F, Q and R ran the checkers in a read-only container
(offline in F and Q; round R needed network to install wheels); use such a sandbox if you rerun them.

## Who made the labels

An independent human rater assessed the 122 reproduced diagnostics and the 16 pilot diagnostics before seeing model judgments. The main set contained 60 false alarms, 54 style or hygiene findings, six unclear cases and two possible runtime faults, one in each contributor group. Both possible-fault lines landed, one survived at 180 days and the other lacked a full follow-up window. The pilot overlaps the main set on 14 underlying lines. Linked counts, human–model agreements and four-category confusion matrices are regenerated from `paper/posthoc/semantic-human/labels.csv` with `paper/analysis/analyze_semantic_human.py`.

1. Detector: regular expressions (`study-001/code/supp_detect.py`) assign form, rule codes and scope.
2. Checkers: pinned ruff 0.17.5, mypy 2.4.1 and pylint 4.1.4 on Python 3.12, in an offline container, decide whether
   a suppression is used.
3. Detector audit: 100 items labeled blind by GPT-6.1-sol (Codex command-line tool 0.174, reasoning effort high;
   `paper/audit/codex2/`) and by two independent human raters who are not authors and are not named
   (`paper/audit/human/`).
4. Model coders in post hoc rounds: GPT-6.2-sol for commit messages (round H) and undetected comment lines (round O);
   GPT-6.2-sol and Claude Opus 5.5 for the suppressed warnings (rounds Q and R). Each saw only its blinded items; the
   prompts, labels and keys are in the round folders.

## What is not included

1. Raw AIDev files. They are public on Hugging Face (dataset `hao-li/AIDev`, revisions `b37f9fd` and `3ca0045`);
   `study-001/code/download_aidev.sh` fetches them.
2. Repository clones and full source files. The warning-audit item files include bounded code excerpts and checker messages. The separate detector audit sheet keeps only the marked suppression line; the nine-line context
   that the coders saw is third-party code and can be rebuilt with `make_audit.py` (repository, head commit, path and
   line are in the sheet and the key). The audit prompt texts are left out for the same reason;
   `audit/codex2/manifest.json` lists their SHA-256 hashes and `audit/codex2/build.py` rebuilds them.
3. Commit author names and e-mail addresses. Blinded items quote public comment lines and commit messages, with agent
   names removed from the messages.

## License

Code: MIT (see `LICENSE`). Derived data: CC BY 4.0. AIDev is licensed CC BY 4.0 by its authors; file paths,
repository names and PR identifiers come from AIDev and from the public repositories.

## Citation

See `CITATION.cff`.
