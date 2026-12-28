#!/bin/sh
# Recompute every number, table and figure source of the paper from the derived data in this package,
# then compare them byte for byte with paper/expected/. Needs Python 3.12 (standard library only). No network.
set -e
R=$(cd "$(dirname "$0")" && pwd)
python3 -I "$R/data/restore_inputs.py"
# The 250 per-repository folders of Phase 2 are shipped as one archive; unpack it once (standard library only).
if [ ! -d "$R/study-001/outputs/phase2/full1/repos" ]; then
  python3 -I -c "import tarfile,sys; t=tarfile.open(sys.argv[1]); t.extractall(sys.argv[2], filter='data') if hasattr(tarfile,'data_filter') else t.extractall(sys.argv[2])" \
    "$R/study-001/outputs/phase2/full1/repos.tar.gz" "$R/study-001/outputs/phase2/full1"
fi
python3 -I "$R/paper/analysis/make_numbers.py" "$R/study-001" "$R/paper" > /dev/null
python3 -I "$R/paper/analysis/make_figures.py" "$R/paper" > /dev/null
python3 -I "$R/paper/analysis/label_check.py" "$R/study-001" "$R/paper" > /dev/null
python3 -I "$R/paper/analysis/make_posthoc.py" "$R/study-001" "$R/paper" > /dev/null
python3 -I "$R/paper/analysis/make_posthoc2.py" "$R/study-001" "$R/paper" > /dev/null
python3 -I "$R/paper/analysis/make_posthoc3.py" "$R/study-001" "$R/paper" > /dev/null
python3 -I "$R/paper/analysis/analyze_heldout.py" "$R/paper" > /dev/null
python3 -I "$R/paper/analysis/make_posthoc4.py" "$R/study-001" "$R/paper" > /dev/null
python3 -I "$R/paper/analysis/make_posthoc5.py" "$R/study-001" "$R/paper" > /dev/null
python3 -I "$R/paper/analysis/make_posthoc7.py" "$R/study-001" "$R/paper" > /dev/null
# round H: commit histories of the suppression-adding PRs (fetch step: run_commitorder.py run, needs network)
python3 -I "$R/paper/analysis/run_commitorder.py" analyze "$R/study-001" "$R/paper/posthoc/commitorder" "$R/paper" > /dev/null
# check F: per-snapshot checker outputs from the PR heads (fetch + container step: run_projcfg.py run, needs network and Docker)
python3 -I "$R/paper/analysis/run_projcfg.py" analyze "$R/study-001" "$R/paper/posthoc/projcfg" "$R/paper" > /dev/null
# round J: survival of added suppressions at the default-branch tip (fetch step: run_survival.py run, needs network)
python3 -I "$R/paper/analysis/run_survival.py" analyze "$R/study-001" "$R/paper/posthoc/survival" "$R/paper" > /dev/null
# round K: agent PRs in TypeScript, JavaScript, Go, Java and Rust (mining step: mine_ml.py over the AIDev parquet files)
python3 -I "$R/paper/analysis/make_posthoc6.py" "$R/study-001" "$R/paper/posthoc/multilang" "$R/paper" > /dev/null
# round L: agent vs human PRs in TypeScript, Go and Rust from git (fetch steps: run_langdiff.py select/run/rebase)
python3 -I "$R/paper/analysis/run_langdiff.py" analyze "$R/study-001" "$R/paper/posthoc/langdiff" "$R/paper" rebased- > /dev/null
# round N: Phase 2 with a rebase-robust base (recompute step: run_rebase.py run on a copy of the Phase 2 clones)
python3 -I "$R/paper/analysis/run_rebase.py" analyze "$R/study-001" "$R/paper/posthoc/rebase" "$R/paper" > /dev/null
# round O: detector recall in the Phase 2 diffs and net counting (sample step: run_recall.py sample on the copied clones)
python3 -I "$R/paper/analysis/run_recall.py" analyze "$R/study-001" "$R/paper/posthoc/recall" "$R/paper" > /dev/null
# round P: comment-aware detection in the Phase 2 diffs (run step: run_comments.py run on the copied clones)
python3 -I "$R/paper/analysis/run_comments.py" analyze "$R/study-001" "$R/paper/posthoc/comments" "$R/paper" > /dev/null
# round Q: what the suppressed warnings say (run step: run_semantic.py run + items, Docker sandbox; labels from two blind model coders)
python3 -I "$R/paper/analysis/run_semantic.py" analyze "$R/study-001" "$R/paper/posthoc/semantic" "$R/paper" > /dev/null
# round R: mypy with project dependencies, pilot (run step: run_deps.py run + items, Docker with network for pip)
python3 -I "$R/paper/analysis/run_deps.py" analyze "$R/paper/posthoc/deps" "$R/paper" > /dev/null
# p rule check (post hoc): absolute-exceedance two-sided p for the frozen tests, same bootstrap draws
python3 -I "$R/paper/analysis/check_pvalue.py" "$R/study-001" "$R/paper" > /dev/null
# round S: repository-level view of H2a (same repository weights in both groups)
python3 -I "$R/paper/analysis/make_posthoc9.py" "$R/study-001" "$R/paper" > /dev/null
# round U: one model per outcome (conditional Poisson rate ratio, Mantel-Haenszel odds ratios), kept and capped PRs
python3 -I "$R/paper/analysis/make_posthoc10.py" "$R/study-001" "$R/paper" > /dev/null
# round V: reconstructed diffs against the PR diff shown by github.com (fetch step: run_ghdiff.py run, needs network)
python3 -I "$R/paper/analysis/run_ghdiff.py" analyze "$R/study-001" "$R/paper" "$R/paper/posthoc/ghdiff" > /dev/null
# round W: landing and 180-day fate of added suppressions (fetch step: run_landing.py run, needs network)
python3 -I "$R/paper/analysis/run_landing.py" analyze "$R/paper/posthoc/landing" "$R/paper" > /dev/null
# round X: same repositories, 2026 commits (clone step: clone_samerepo.py, then extract_heldout.py on samerepo_repos.csv)
python3 -I "$R/paper/analysis/analyze_samerepo.py" "$R/paper" > /dev/null
# Commit subjects with PR numbers and explicit two-parent PR merges
python3 -I "$R/paper/analysis/analyze_samerepo_pr.py" "$R/paper" > /dev/null
python3 -I "$R/paper/analysis/analyze_pr_merges.py" "$R/paper" > /dev/null
python3 -I "$R/paper/analysis/analyze_commit_count.py" "$R/paper" > /dev/null
# Same-period size-matched PRs and equivalence tests
python3 -I "$R/paper/analysis/matched_analysis.py" "$R/paper"
python3 -I "$R/paper/analysis/prior_sampling.py" "$R/paper"
python3 -I "$R/paper/analysis/task_pairs.py" "$R/paper"
python3 -I "$R/paper/analysis/coverage_scaffolds.py" "$R/paper"
# Independent human ratings of reproduced diagnostics
python3 -I "$R/paper/analysis/analyze_semantic_human.py" "$R/paper" > /dev/null
# size cap, descriptive (post hoc)
python3 -I "$R/paper/analysis/make_posthoc8.py" "$R/study-001" "$R/paper" "$R/paper/posthoc/rebase/rows-0-of-1.jsonl" > /dev/null
fail=0
for f in "$R"/paper/expected/*; do
  b=$(basename "$f")
  if cmp -s "$f" "$R/paper/generated/$b"; then echo "same     $b"; else echo "DIFFERS  $b"; fail=1; fi
done
[ $fail -eq 0 ] && echo "All outputs reproduce byte for byte." || { echo "Some outputs differ."; exit 1; }
