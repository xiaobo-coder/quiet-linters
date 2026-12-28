# Human detector audit, rater 1 (independent, not an author; asked not to be named), 2026-12-14

Input: the rater returned item ids and answers (the right-hand column block has row numbers one lower than the
workbook, item ids correct; scored by item id). Part B: rater reported NO for all B001-B100.
Workbook: QL-human-audit.xlsx sha256 738f092d...; key audit_key_HIDDEN.json (opened only after the answers arrived).

Part A (detected added suppressions; 99 of 100 answered, A088 [agent_targeted] left blank)
- Genuine suppression: 98/99 (A027 human_targeted = NOT_SUPPRESSION; the GPT second coder also said N: noqa in a docstring).
- Breadth agreement with the detector on the 98 genuine items: 96/98, Cohen's kappa 0.96.
  agent_broad 23/25, agent_targeted 24/24, human_broad 25/25, human_targeted 24/24.
- Both disagreements (A065, A084) are agent items the detector called BROAD and the rater called TARGETED; the GPT second
  coder agreed with the rater on both (coded, line scope). Same direction as the space-before-bracket cases: they make
  agent suppressions look broader, i.e. work against the reported H2a direction.
Part B (added lines the detector did not flag; held-out commits; 70 near misses + 30 random comment lines, 50/50 agent/human)
- Missed suppressions: 0/100 (rater). Independent regex check of the 100 lines for suppression syntax: 0 hits.
  Sampling frames: near misses agent 3,040 / human 1,759 lines; other comment lines agent 137,589 / human 88,990.
Limits: one rater (a second rater was not available); Part B uses held-out commits, not Phase 2 PRs.

# Rater 2 (independent, not an author, asked not to be named), 2026-12-14
Part A: 100/100 answered; genuine 99/100 (A027 NOT_SUPPRESSION, as rater 1 and the model coder); breadth agreement with
the detector 97/99, kappa 0.96; disagreements A065 and A084 (the same items as rater 1). Part B: 0/100 missed (all NO).
Inter-rater (Part A, 99 items answered by both): 99/99 identical, Cohen's kappa 1.00. Part B: both raters NO for all 100.
