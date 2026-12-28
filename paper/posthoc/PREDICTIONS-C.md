# Post hoc checks P6-P9 (written 2026-12-14, before running them; round C of the manuscript revision)

Status: POST HOC; not in the frozen design; does not change the confirmatory tests. Derived Phase 2 outputs only.
Estimators, seed (20261118) and 10,000 repository resamples as in make_posthoc2.py. Decision rule for every check:
"clear" if |estimate| > 2 bootstrap SD.

P6. Joint H1 comparison: PRs that add >= 1 Python line, both groups created in the human window (2025-01-01 to
    2025-06-28), Mantel-Haenszel risk difference over repository x size-quintile cells (quintiles of this cohort).
    Prediction: not clear; |estimate| < 2 pp.
P7. H2a equal-repository estimate: mean over matched repositories of the within-repository breadth difference, with a
    repository bootstrap SD (the frozen secondary estimator reports only the SD over repositories).
    Prediction: negative and clear; smaller in magnitude than the pooled -37.4 pp.
P8. H2a within form on common support: breadth difference for type: ignore only and for noqa only, each on the
    repositories with both groups for that form.
    Prediction: type: ignore negative and clear; noqa not clear.
P9. Provenance sensitivity for the adjusted comparisons: P3c (repository x size, Python PRs) and H2a without agent PRs
    that used a fallback base or a head ref that differs from AIDev.
    Prediction: both estimates within 1 bootstrap SD of the versions with all PRs.
