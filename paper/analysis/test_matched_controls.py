import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from matched_analysis import critical, frequency, matched, student_sf


def r(repo, n, group, lines=100, form="merge", quarter="2025-Q1", added=0):
    return dict(
        repo=repo,
        n=n,
        group=group,
        lines=lines,
        form=form,
        q=quarter,
        status="eligible",
        added=added,
    )


class MatchedControlsTest(unittest.TestCase):
    def test_dates_form_caliper_and_no_reuse(self):
        rows = [
            r("p", 1, "agent"),
            r("p", 2, "agent"),
            r("p", 3, "comparison", 125),
            r("p", 4, "comparison", 126),
            r("p", 5, "comparison", 100, "squash"),
            r("p", 6, "comparison", 100, quarter="2025-Q2"),
            r("x", 7, "comparison"),
        ]
        one = matched(rows)
        self.assertEqual(len(one), 1)
        self.assertEqual([c["n"] for _, cs in one for c in cs], [3])
        self.assertEqual(one, matched(list(reversed(rows))))

    def test_one_weight_per_set(self):
        sets = [
            (
                r("a", 1, "agent", added=1),
                [r("a", i, "comparison") for i in range(2, 6)],
            ),
            (r("b", 7, "agent"), [r("b", 8, "comparison", added=1)]),
        ]
        o = frequency(sets)
        self.assertEqual(
            (o["agent_pct"], o["comparison_pct"], o["diff_pp"]), (50, 50, 0)
        )
        self.assertFalse(o["tost"]["2"]["passes"])

    def test_t_distribution_and_one_sided_decisions(self):
        self.assertAlmostEqual(critical(0.05, 20), 1.724718242920786, places=9)
        self.assertAlmostEqual(student_sf(0, 20), 0.5, places=12)
        sets = []
        for i in range(20):
            for j in range(100):
                sets.append(
                    (
                        r(str(i), 2 * j, "agent", added=int(j == 0 and i == 0)),
                        [r(str(i), 2 * j + 1, "comparison")],
                    )
                )
        out = frequency(sets)
        self.assertTrue(out["tost"]["1"]["passes"])
        self.assertGreater(out["ci90"][0], -1)
        self.assertLess(out["ci90"][1], 1)


if __name__ == "__main__":
    unittest.main()
