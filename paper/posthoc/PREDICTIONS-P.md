# Post hoc round P: comment-aware detection (written and hashed before any computation)

Review F asked whether markers inside strings or docstrings inflate the counts (the audit found 1 of 100 in a string).
Method: for every Phase 2 PR (frozen base, and the rebase-robust base of round N), rebuild the Python diff as in
Phase 2. A marker found by the frozen regular expressions on an added (removed) line counts only if it lies inside a
COMMENT token of Python's tokenizer run on the whole file at the head (base). Characters outside comment tokens are
masked (non-space -> 'x') so that scope rules stay the same. If the file does not tokenize, the raw detection is kept
and the file is counted as a fallback. Net counting, weights, size cap and estimators are unchanged.

Predictions:
- P1: with the frozen base, the raw pipeline reproduces the frozen H1 estimate to 0.1 pp (validation).
- P2: comment-aware detection drops fewer than 3% of the added static-analysis units in each group.
- P3: H1 changes by less than 0.5 pp (both bases) and stays clear and positive.
- P4: H2a stays negative and clear (both bases).
- P5: fewer than 5% of the files with a detected marker fall back to raw detection.
