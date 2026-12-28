"""Regression checks for Git path handling, matched support and the sparse-cohort rule."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract_pr_merges import net_counts
from analyze_pr_merges import summarize
from analyze_commit_count import compare


class NumberedMergeTests(unittest.TestCase):
    def test_hunk_lines_and_pure_rename(self):
        records = ":100644 100644 aaa bbb M\0café.py\0:100644 100644 ccc ccc R100\0old.py\0new.py"
        patch = ("diff --git a/café.py b/café.py\n--- a/café.py\n+++ b/café.py\n"
                 "@@ -1 +1,3 @@\n-x = 0  # noqa: E501\n+++  # noqa: E501\n"
                 "+  \n+y = 2  # type: ignore\n"
                 "diff --git a/old.py b/new.py\nsimilarity index 100%\n"
                 "rename from old.py\nrename to new.py\n")
        self.assertEqual(net_counts(records + "\0\0" + patch), (2, 2, 1, 1))
        self.assertEqual(net_counts(""), (0, 0, 0, 0))

    def test_sparse_and_unpaired_groups(self):
        def row(repo, group, lines, directives, broad=0, status="included"):
            return dict(repo=repo, group=group, py_lines=lines, directives=directives,
                        broad=broad, status=status)
        data = [row("p", "signed", 10, 2, 1), row("p", "unsigned", 10, 1),
                row("q", "signed", 50, 4), row("p", "signed", 5100, 20, status="size_cap")]
        r = summarize(data)
        self.assertEqual(r["per_kloc"]["paired_repositories"], 1)
        self.assertEqual(r["per_kloc"]["difference"], 100)
        self.assertNotIn("percentile_95", r["per_kloc"])
        self.assertEqual(r["broad_percent"]["difference"], 50)
        self.assertEqual(r["size_adjusted_percent"]["paired_cells"], 1)
        self.assertEqual(r["size_adjusted_percent"]["difference"], 0)
        self.assertEqual(r["descriptive_size_scope"]["signed"]["size_cap"]["directives"], 20)

    def test_count_balance_holds_rows_and_outer_weights_fixed(self):
        def rows(repo, group, count, total, positive):
            return [dict(repo=repo, group=group, py_lines=10, side_counts={group: count},
                         directives=int(i < positive)) for i in range(total)]
        # The first repository has risks 0 and 1 at counts 1 and 2 in both groups.
        # Unequal mixes produce a difference until count is balanced. The second
        # repository has a true within-count difference. The third has no overlap.
        data = (rows("a", "signed", 1, 1, 0) + rows("a", "unsigned", 1, 3, 0)
                + rows("a", "signed", 2, 3, 3) + rows("a", "unsigned", 2, 1, 1)
                + rows("a", "unsigned", 9, 8, 8)
                + rows("b", "signed", 1, 2, 2) + rows("b", "unsigned", 1, 2, 0)
                + rows("c", "signed", 1, 2, 2) + rows("c", "unsigned", 2, 2, 0))
        out = compare(data, [10, 10, 10, 10])
        self.assertEqual(out["shared_repository_size_count_cells"], 3)
        self.assertEqual(out["shared_repository_size_cells"], 2)
        self.assertEqual(out["balanced"]["merges_on_support"], {"signed": 6, "unsigned": 6})
        self.assertAlmostEqual(out["before"]["difference"], 200/3)
        self.assertAlmostEqual(out["balanced"]["difference"], 100/3)
        self.assertAlmostEqual(out["paired_change"]["difference"], -100/3)
        self.assertEqual(out["mean_count_balanced"]["difference"], 0)
        self.assertNotIn("percentile_95", out["paired_change"])

    def test_eight_paired_repositories(self):
        data = [dict(repo=str(i), group=g, py_lines=10, directives=1, broad=0,
                     status="included") for i in range(8) for g in ("signed", "unsigned")]
        r = summarize(data)
        self.assertEqual(r["per_kloc"]["percentile_95"], [0, 0])
        self.assertEqual(r["per_kloc"]["merges_on_support"], {"signed": 8, "unsigned": 8})


if __name__ == "__main__":
    unittest.main()
