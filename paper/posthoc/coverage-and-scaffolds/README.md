# Archive coverage and a second public repair system

The field diagnostic links the AIDev commit-patch screen already shipped in `study-001/outputs/phase1/pr_level.csv` to the expanded numbered-landing inventory, by catalog PR ID, repository and number. It measures screen-positive prevalence conditional on a recorded screen. After all prior selections are excluded and the screen size/completeness rules applied, there are 1,973 PRs, including 1,071 with unknown landed-diff eligibility. A record missing from the screen does not enter either arm. The screen is available for agent PRs only. Raising or lowering its measured prevalence does not recover an unobserved landed outcome.

The added field file records the number of landed directives for 765 previously unmeasured, eligible agent changes in 86 projects. The complete-screen calibration after prior-sample exclusions uses 337 of these plus 522 previously measured outcomes. Its four counts are 33 true positive, three false negative, zero false positive and 823 true negative, with the landed diff as reference. The stored data also support the inclusive and incomplete-patch sensitivities. The common-cell protocol was specified after the first two coverage estimates were known.

The external data come from [Nebius SWE-agent trajectories, revision 68195a1](https://huggingface.co/datasets/nebius/SWE-agent-trajectories/tree/68195a1). The dataset uses CC BY 4.0 and Llama-based models. This analysis uses archived shards 0 and 1 of 12. The two files contain 13,340 attempts. Repeated attempts receive the same aggregate weight per issue regardless of their number. The release labels the 70B, 8B and 405B configurations. The derived gzip contains the source shard and row offset because the release has no trajectory ID column. The OpenHands and reference measures, their licenses and their versions are described in [the same-issue package](../same-issue/README.md). No trajectory messages, raw patches or test logs are redistributed here.

| Source shard | SHA-256 |
|---|---|
| train-00000-of-00012.parquet | 5a395e8c7bb8ddc4b8f4d268506b3a0e2cf9b5ec3922600117322fe788067a13 |
| train-00001-of-00012.parquet | fca106cce0f09891c2fadc032fb304da9ae5a7c31d2a39eb7ec70a7bdd4a9882 |

From the package root, regenerate the inference using the shipped derived records and CPython 3.12. The calculation uses only the standard library.

```sh
python3 -I paper/analysis/coverage_scaffolds.py paper
```

The output is `paper/generated/coverage_scaffolds.json`. It includes group-specific flows, screen confusion matrices, common-support counts, the three fixed-cell contrasts, system comparisons by label, success restrictions and repository-clustered intervals. An interval is recorded as null when a system comparison has no estimated variance. These zero-event subsets supply no precise bound on an underlying difference.

To rebuild the newly derived inputs, run these from the same root. Raw Parquet extraction also requires PyArrow. The Git step requires the recovered object inventory and the public objects it references. The inventory is a JSON mapping from repository name to a primary Git directory and a list of pooled Git directories, under the keys `primary` and `gitdirs`. Machine-specific paths are supplied by the reproducer.

```sh
python3 -I paper/posthoc/coverage-and-scaffolds/extract_system.py /data/train-00000-of-00012.parquet /data/train-00001-of-00012.parquet paper/posthoc/coverage-and-scaffolds/attempts.json.gz
python3 -I paper/posthoc/coverage-and-scaffolds/read_landings.py /data/expanded-inventory.json paper/posthoc/coverage-and-scaffolds/landed_additions.json
```
