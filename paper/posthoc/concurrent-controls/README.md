# Same-period Python PR comparisons

The published results use numbered Git integrations dated from January 2025 through March 2026 and a separate comparison using the original AIDev PR records. The matched unit in the first sample is a landed PR, including GitHub web-flow commits with a trailing PR number as a squash proxy. The second sample uses recorded creation dates and PR states. No independently enumerated sample of all opened PRs was available for this release.

## Recompute from archived measurements

From the package root, run the following with CPython 3.12.

```sh
python3 -I paper/analysis/matched_analysis.py paper
python3 -I paper/analysis/test_matched_controls.py
```

The script rebuilds the matches from every candidate row in `rows.json.gz`, applies matched-set weights and writes `paper/generated/concurrent_controls.json` and `paper/generated/tab_concurrent_controls.tex`. The JSON includes both TOST p-values at each margin, 90% and 95% frequency intervals, repository support, counts before weighting, undecidable rates, two-parent merges and January–June 2025. Controls with `previous_control=true` were already selected in the original AIDev human sample. All outcomes are net of removed directives with the same detector key. Unavailable Git objects remain missing. The original cohort contains successful Phase 2 any-PR measurements in the target period.

## Rebuild Git measurements

The plan and its SHA-256 digest accompany the measurements. `targets.csv` identifies the repository, default branch and archived tip. `aidev-catalog.csv.gz` records the pinned catalog keys and integration times. The Git replay needs a recent Git with `--no-lazy-fetch` and Ruff 0.17.5. For each target supply one or more Git object directories in a local JSON inventory, for example `{"owner/project":{"gitdirs":["/path/to/project/.git"]}}`. For a bare clone use the bare repository directory. The stored tips and their histories must be present. Historically missing tree and blob objects affect which candidate diffs can be measured. A complete modern clone can therefore yield different eligible records. The released derived rows preserve the observed coverage.

```sh
D=paper/posthoc/concurrent-controls
python3 "$D/collect_matched_prs.py" work-landed --inventory inventory.json --ruff /path/to/ruff
python3 -I "$D/test_git_collector.py" /path/to/ruff
```

## Collect an independent opening-date cohort

The following requires access to GitHub's public PR API and Git object stores containing the historical default branch and PR heads. The metadata export includes open, closed and merged PRs. The collector links repository and PR number to the catalog, matches within repository, opening quarter and state, and computes both groups' diffs from the same base reconstruction. Use a fresh work directory for each export or Git inventory. A fixture exercises the exporter, reconstruction and checker. The release does not report live results for this cohort.

```sh
python3 "$D/github_pr_frame.py" "$D/targets.csv" work-pr-metadata
python3 "$D/collect_matched_prs.py" work-opened --metadata work-pr-metadata --inventory inventory.json --ruff /path/to/ruff
```

Each collector writes `cohort.json.gz` into its work directory. Its top-level key is the cohort name. Supply that gzip as `posthoc/concurrent-controls/rows.json.gz` beneath a separate analysis directory, then pass that directory to `matched_analysis.py` to summarize it.

`frame_flow.json` records first-parent coverage, numbered records and pre-sampling exclusions per project. The derived rows retain the group, PR number, dates, project, endpoint SHAs, eligibility status and size where observed. Suppression outcomes were measured only for matched changes.
