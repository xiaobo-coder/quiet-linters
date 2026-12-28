#!/bin/bash
# Download pinned AIDev files (unauthenticated HTTPS). Data goes to data/aidev/<rev>/ (untrusted, never executed).
set -u
ROOT=${0:A:h:h}/data/aidev   # local path replaced for the artifact
V5=b37f9fd1613cfec55886105bb76721918d015dc7
V3=3ca0045773097b138b064550dfd6e72229f40bee
dl() { rev=$1; f=$2; d=$ROOT/$rev; mkdir -p "$d";
  if [ -s "$d/$f.done" ]; then return; fi
  nice -n 10 curl -sSL --retry 5 --retry-delay 10 -C - -o "$d/$f" "https://huggingface.co/datasets/hao-li/AIDev/resolve/$rev/$f" && echo ok > "$d/$f.done"
  echo "$(date -u +%FT%TZ) $rev $f $(stat -f %z "$d/$f")"; }
for f in repository.parquet pull_request.parquet pr_reviews.parquet pr_review_comments.parquet pr_comments.parquet pr_commits.parquet; do dl $V5 $f; done
for f in human_pull_request.parquet repository.parquet pull_request.parquet; do dl $V3 $f; done
dl $V5 pr_commit_details.parquet
dl $V3 pr_commit_details.parquet
echo ALLDONE
