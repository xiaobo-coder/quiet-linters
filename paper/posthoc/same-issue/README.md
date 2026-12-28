# Warning suppressions on repairs of the same GitHub issue

The reference data come from I. Badertdinov and colleagues, *SWE-rebench: An Automated Pipeline for Task Collection and Decontaminated Evaluation of Software Engineering Agents* (2025), arXiv:2505.20411. The second dataset releases OpenHands 0.54.0 attempts by Qwen3-Coder-480B-A35B-Instruct. Both dataset cards specify CC BY 4.0. This directory distributes derived counts and identifiers. The upstream authors and Nebius supply the original patches and agent runs.

| Input | Pinned dataset | SHA-256 of input Parquet |
|---|---|---|
| Filtered references, including the separate test patch | [nebius/SWE-rebench](https://huggingface.co/datasets/nebius/SWE-rebench/tree/89cdfbab4ab1bd8f5a658bb212d1b63624f4f881) | b2f037217a849732bf2e9b9d2b59d11561d03b4191a55c3142e1e58248817cfa |
| Released final patches and resolution labels | [nebius/SWE-rebench-openhands-trajectories](https://huggingface.co/datasets/nebius/SWE-rebench-openhands-trajectories/tree/3545538) | 14048dd1fcd22ce094b6e85f8a38f223a9ef1327031aaaad052804870212efa1 |

From the replication package root, rebuild the derived counts from the two raw Parquet files using Python 3.12 and PyArrow. Extraction checks both source digests, uniqueness of identifiers and agreement of repository names. It reads final patches and resolution labels. Repository programs and trajectory conversations are not used.

```sh
python3 -I paper/posthoc/same-issue/extract.py /path/to/references.parquet /path/to/trajectories.parquet paper/posthoc/same-issue/issues.json.gz
python3 -I paper/analysis/task_pairs.py paper
```

The second command uses derived counts and the standard library. It creates `paper/generated/task_pairs.json` and the table for the manuscript. The JSON also reports the ordered archive decomposition and historical Claude Code and OpenAI Codex comparisons against their matched unmarked controls. The complete offline workflow is `sh reproduce.sh` under Python 3.12.

The two public files contain 6,542 references and 67,074 attempts. Of the 60,948 attempts linked to the 5,731 observed reference issues, 59,836 passed attempt eligibility, 1,076 added zero qualifying lines, 25 could not be parsed and 11 exceeded the cap. Eight linked reference patches added zero qualifying lines. Applying eligibility to both sides retained 59,797 attempts on 5,683 issues. Among these, 5,362 issues had a shared pre-existing non-test file on at least one eligible attempt. `shared_model` and `shared_ref` are binary indicators for each pair and are absent when that pair has no eligible common file. The shared-file reference can differ across attempts on an issue. Full upstream patches combine implementation and test edits. The issue identifiers establish task correspondence, and the upstream changes have unverified authorship. See the dated analysis plans in this directory for the sequence of decisions. The SHA-256 files record their contents and are self-attested.
