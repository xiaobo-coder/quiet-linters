"""Fixture tests for the commit attribution rule of extract_heldout.py (post hoc held-out replication E).
Run: python3 -I paper/analysis/test_attribution.py   (prints "attribution tests passed 11")
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "study-001/code")]
from heldout_git import classify

CASES = [
    (("A", "a@x", "GitHub", "noreply@github.com", "Fix bug\n\nGenerated with [Claude Code](https://claude.com/claude-code)\n\nCo-Authored-By: Claude <noreply@anthropic.com>"), "Claude_Code"),
    (("copilot-swe-agent[bot]", "198982749+Copilot@users.noreply.github.com", "GitHub", "x", "Add x"), "Copilot"),
    (("Bob", "b@x", "GitHub", "x", "Add x (#12)\n\nCo-authored-by: copilot-swe-agent[bot] <1+Copilot@users.noreply.github.com>"), "Copilot"),
    (("Cursor Agent", "cursoragent@cursor.com", "x", "x", "m"), "Cursor"),
    (("devin-ai-integration[bot]", "x", "x", "x", "m"), "Devin"),
    (("google-labs-jules[bot]", "x", "x", "x", "m"), "Google_Jules"),
    (("Bob", "b@x", "x", "x", "m\n\nCo-authored-by: Codex <codex@openai.com>"), "OpenAI_Codex"),
    (("dependabot[bot]", "x", "x", "x", "Bump x"), "bot"),
    (("Bob", "b@x", "x", "x", "feat\n\nCo-authored-by: aider (gpt) <noreply@aider.chat>"), "other_ai"),
    (("Bob", "b@x", "GitHub", "noreply@github.com", "Refactor parser (#99)"), "human"),
    (("Claudette Smith", "c@x", "x", "x", "Fix"), "human"),
]
for args, exp in CASES:
    g, a = classify(*args)
    assert (a or g) == exp, (exp, a or g)
print("attribution tests passed", len(CASES))
