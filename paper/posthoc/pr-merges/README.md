# Numbered two-parent pull-request merges

The protocol in `PLAN.md` was fixed after inspecting merge-header counts and the earlier commit results. Its SHA-256 is `cb0f2c7749164e0c8a7e2e7b232de1a1c123893817ac5b90868c25ecacdbe849`. This is a post hoc follow-up. Merge date, group signature and the landed first-parent diff define the new unit. A branch may contain several contributors, and a project can use several integration methods. The absence of a signature does not establish unaided human authorship.

`rows.jsonl.gz` contains one JSON object for every qualifying merge header, including exclusions. Each row records the repository, merge number, SHA, both parent SHAs, UTC committer date, side-commit classification counts, and status. Rows with a classified group also report the group. Rows with measured diffs report changed Python files, nonblank added Python lines, net new directives and the broad subset. The legacy classifier calls unsigned ordinary side commits `human` in `side_counts`. No commit messages, individual identities or code lines are stored here.

`../samerepo/meta.json` names the archived tips. The pipeline used all 128 snapshots marked `done` from the original list of 141 repositories. `shallow.json.gz` records their exact shallow boundaries, keyed by repository. Archived clones are named by replacing the slash in the full repository name with an underscore and adding `.git`. The first-parent spine and second-parent-only histories are evaluated at the recorded tips. Git integration methods that do not produce conventional numbered merge subjects fall outside this frame.

From the artifact root, reproduce the estimates from the shipped data with

```sh
python3 -I paper/analysis/analyze_pr_merges.py paper
cmp paper/generated/pr_merges.json paper/expected/pr_merges.json
```

With the archived bare clones, the following commands also repeat collection and the stratified source audit. Run in a scratch copy of the artifact.

```sh
python3 -I paper/analysis/extract_pr_merges.py /path/to/clones paper/posthoc/pr-merges/rerun.jsonl.gz
python3 -I paper/analysis/check_pr_merges.py /path/to/clones paper/posthoc/pr-merges/rerun.jsonl.gz
```

`pr_merges.json` reports the selection flow, eligible groups, paired repository count, PR counts on common support, and group numerators and denominators. The breadth comparison requires observed directives in both groups in each contributing repository. Its support counts describe all eligible PRs in those repositories. For the stratified contrast, only repository-by-quintile cells with both groups contribute. Numerators and denominators in that contrast are weighted sums. Percentile intervals use 10,000 paired draws of repositories, and the report omits intervals below eight repositories. The additional descriptive size-cap breakdown records how many directives the cap excludes. The original frozen PR study used a different interval convention (bootstrap SD).

After observing the adjusted contrast, we repeated it on branches with exactly one non-merge side commit and omitted each repository in turn, recomputing the size quintiles. These are exploratory sensitivity analyses. The generated manuscript table is also shipped as an expected output.

The later exploratory design in `COUNT-PLAN.md` fixes the same merges and repository-by-size weights to compare estimates before and after giving both groups identical incoming commit-count distributions. It uses the original size cutpoints and keeps exact count cells with both groups. Its SHA-256 is `09cc2599f739eeaaf5d5f62b73de8627c5fb11cf43bc57b8b3c4ed946728c7ae`. Run `python3 -I paper/analysis/analyze_commit_count.py paper` to reproduce `paper/expected/merge_commit_count.json`. The JSON includes group rates, retained fractions, the mean count in each group and the paired change with a repository bootstrap interval.
