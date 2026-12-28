# Post hoc round R: mypy with project dependencies (pilot; written and hashed before any computation)

Co-author request (2026-12-16): rerun mypy with each project's dependencies installed, so that type errors that depend
on library types become visible. Approved by the first author 2026-12-16.
Sample: from the round Q sample, 25 agent and 25 human `type: ignore` lines (seed 20261218), lines with the codes
union-attr, attr-defined or arg-type first, then other lines; at most 3 per repository.
Procedure, per PR head snapshot of round Q: a fresh container (non-root, read-only root, tmpfs, network for pip only)
creates a venv and installs the dependencies declared in pyproject.toml ([project] dependencies, Poetry dependencies),
requirements*.txt files at the top level and setup.cfg install_requires, as prebuilt wheels only
(pip --only-binary=:all:); the project itself is not installed and no repository code is run. If the batch install
fails, each dependency is tried alone. mypy (same pinned version, project configuration) then runs with the venv
python, with the directive kept and removed. Recorded: dependencies declared/installed, time, diagnostics with messages.
Labelable items (a diagnostic other than a missing import) are labeled blind by the same two model coders and prompt
as round Q (R, S, F, U).

Predictions:
- R1: for at least half of the snapshots every declared dependency installs as a wheel.
- R2: at least twice as many sampled lines give a labelable diagnostic as in round Q without dependencies.
- R3: among labeled items, both coders agree on R for at least 20% in each group.
- R4: the median time per snapshot (install plus mypy runs) is under 5 minutes.
Descriptive only; no group test.
