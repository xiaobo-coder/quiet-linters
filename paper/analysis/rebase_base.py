"""Rebase-robust PR base (post hoc round N, PREDICTIONS-N.md). Pure git plumbing on an existing clone.

corrected_base(git, d, head, tip, frozen_base) -> (base, method)
  1. merge-base(head, tip) if it is not the head itself       (unmerged, squash- or rebase-merged PRs)
  2. else merge-base(head, M^1) for the first default-branch merge commit M whose second parent is the head
  3. else the frozen base (merge base at creation)
`git(d, *args, check=False)` must return stdout (str).
"""


def corrected_base(git, d, head, tip, frozen_base):
    mb = git(d, "merge-base", head, tip, check=False).strip()
    if mb and mb != head:
        return mb, "merge_base_tip"
    if mb == head:
        out = git(d, "rev-list", "--merges", "--ancestry-path", "--reverse", "--parents", f"{head}..{tip}", check=False)
        for line in out.split("\n"):
            parts = line.split()
            if len(parts) >= 3 and head in parts[2:]:
                b = git(d, "merge-base", head, parts[1], check=False).strip()
                if b and b != head:
                    return b, "merge_commit_parent"
                break
    return frozen_base, "frozen"
