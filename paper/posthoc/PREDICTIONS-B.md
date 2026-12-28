# Post hoc check P5 (written 2026-12-14 before running it)

Status: POST HOC; not in the frozen design; does not change the confirmatory tests. Derived Phase 2 outputs only.
Question: the size cap (amendment A1) removed 16.6% of resolved agent and 11.0% of resolved human PRs. The H1
outcome needs only the diff, which was also computed for capped PRs. Does H1 change if capped PRs are kept?
Estimator: frozen H1 estimator and bootstrap (seed 20261118, 10,000 resamples), stratum H, capped PRs included.
Prediction: the difference grows (capped PRs are large and large PRs add suppressions more often), above +6.2 pp.
Decision rule: "clear" if |estimate| > 2 bootstrap SD.
