# Round V results (2026-12-22; run_ghdiff.py; PREDICTIONS-V.md b5eff41b...)
160 PRs sampled; 156 GitHub diffs fetched (4 agent pages failed, reported, not replaced).
Same "adds >= 1 suppression" outcome as GitHub's PR diff (frozen base / rebase-robust base):
- random agent (56): 98.2% / 100%;   random human (60): 96.7% / 100%
- changed-base agent (20): 70.0% / 100%;   changed-base human (20): 90.0% / 100%
Python added lines within 10% of GitHub's diff: random agent 83.9% / 94.6%; random human 80.0% / 95.0%;
changed-base agent 25.0% / 95.0%; changed-base human 15.0% / 100%.
V1-V4 all held. Reading: the frozen base is right for the outcome in ~97-98% of PRs and wrong mainly on rebased
branches; the rebase-robust base matches GitHub in every sampled PR, and with it H1 and H2a keep their signs and
sizes (round N: +6.3, -40.3 pp).
