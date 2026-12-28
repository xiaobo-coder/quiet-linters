# Acquisition history and recovery

This sensitivity analysis uses the original 35,050 candidate IDs and the original repository, quarter, integration method and size matches. Before each new match, `prior_sampling.py` joins the complete Phase 2 selection manifest by repository and PR number. The first exclusion removes PRs selected exclusively by the suppression screen. The second removes every Phase 2 selection in either group. The initial and expanded Git archives are reported separately. Other archives can have selection histories of their own. The additional stores are public-repository Git clones identified through their origin; this release reports per-project counts without private filesystem paths.

From the root of the replication package run:

```sh
python3 -I paper/analysis/prior_sampling.py paper
```

The command reproduces `paper/expected/prior_sampling.json` and `paper/expected/tab_archive_selection.tex` in the generated directory. The JSON records all three outcomes, denominators, clustered uncertainty, both TOST p-values per margin, candidate flow by original role, matched role counts, and newly recovered eligibility. `PLAN.md` records the prior-sampling diagnostic and `RECOVERY.md` the subsequent object recovery. Both are exploratory plans written after the pooled estimate was known.

## Repeat the underlying measurements

`extra_outcomes.json.gz` contains the newly needed observations for matches after either exclusion in the original stores. `rescued.json.gz` contains newly determined eligibility and new matched measurements in the expanded stores. To regenerate them, supply the original or expanded local object inventory respectively. Each inventory maps a public repository name to `{"primary":"/path/to/primary/.git","gitdirs":["/path/to/primary/.git","/path/to/other/.git"]}`. Object files must already be available locally. Use a new work directory if the contents of any store change. Modern complete clones need not reproduce historical missingness. Reanalysis from the supplied derived files does not require Git, Ruff or network access.

```sh
S=paper/posthoc/concurrent-controls/prior-sampling
python3 -I "$S/reextract.py" original-run --inventory original.json --ruff /path/to/ruff
python3 -I "$S/reextract.py" expanded-run --inventory expanded.json --retry-unknown --ruff /path/to/ruff
```

The Git extractor reads repository data without executing project code. For newly matched files with added noqa directives it measures unused status with isolated Ruff 0.17.5 under the original labeling rule. `archive_inventory.json` gives the scope of the recovery search. The differential cannot establish causality or represent unmerged PRs.
