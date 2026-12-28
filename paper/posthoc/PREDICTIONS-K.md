# Post hoc round K: suppressions in agent PRs beyond Python (written 2026-12-15, before mining)

Status: POST HOC, descriptive, agents only (AIDev has patches only for agent PRs). Data: the AIDev v5 snapshot already
used for Phase 1 (pull_request, repository, pr_commits, pr_commit_details); no new download.
Units: agent PRs in repositories whose primary language is TypeScript, JavaScript, Go, Java or Rust, counting only files
of that language (TypeScript: .ts/.tsx/.mts/.cts; JavaScript: .js/.jsx/.mjs/.cjs; Go: .go; Java: .java; Rust: .rs).
Method as Phase 1: merge commits skipped; per (file, kind, scope, codes) key net added minus removed over the PR's
commits; a PR adds a suppression if any key is net positive. Detector: paper/analysis/supp_detect_ml.py (forms:
@ts-ignore, @ts-expect-error, @ts-nocheck, eslint-disable[-line|-next-line], tslint:disable, biome-ignore; //nolint,
//lint:ignore, #nosec; @SuppressWarnings, @SuppressFBWarnings, NOSONAR, NOPMD, CHECKSTYLE:OFF, noinspection;
#[allow(..)], #![allow(..)], #[expect(..)]). Coverage and formatter pragmas are not counted.
Outcomes per language: share of PRs that add >= 1 suppression; added suppressions per 1,000 added lines of the language;
share of added suppressions that name no rule (blanket); share whose scope is wider than one line; strict forms
(@ts-expect-error, #[expect]) among type or lint escapes; by agent. Repository bootstrap SD (seed 20261118, 10,000).
Python reference: Phase 1 values (same miner logic, Python detector).
Predictions:
K1. In every language, between 2% and 15% of agent PRs add >= 1 suppression.
K2. TypeScript has the highest share among the five languages; Go and Java have the two lowest.
K3. Among agent-added TypeScript type escapes, @ts-ignore outnumbers @ts-expect-error.
K4. The blanket share (no rule named) is highest in TypeScript and JavaScript and lowest in Java and Rust.
K5. In every language, agents add between 0.5 and 5 suppressions per 1,000 added lines.
Precision check: 30 random added lines per language, read by hand, before the results are written up.
