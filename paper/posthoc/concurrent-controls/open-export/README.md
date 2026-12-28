# Export all-state creation records from GitHub

On a computer with access to api.github.com, run `python3 fetch-open-prs.pyz` (Python 3.9+). It uses only the Python standard library. By default it writes `quiet-linters-pr-export/quiet-linters-pr-metadata.zip`. Stop and rerun the same command in the same working directory to resume. GitHub's public rate limit can require waiting; an already configured GITHUB_TOKEN is optional. The export contains derived identifiers, dates, states, endpoint hashes and attribution flags. PR bodies and tokens are not written to the archive. The API returns PR state at observation, and the population is defined by creation date.

The exporter scans by ascending creation date, brackets the start of the study, stores completed pages and enforces project, date, pagination and duplicate checks. It requires independent records from every target project before producing the final ZIP. Run `python3 fetch-open-prs.pyz --verify quiet-linters-pr-export/quiet-linters-pr-metadata.zip` to validate the 131-project manifest offline. Then extract the ZIP and pass the directory to the parent `collect_matched_prs.py --metadata` workflow. The editable entry point here is packaged with `../github_pr_frame.py` and `../targets.csv`. No live opening-date results are claimed.

Rebuild the zip application from this folder with `python3 build.py`.
