"""Plan validation, first contour and independent review cases."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from local_section.plan import _check_leaders
from local_section.sheets import outside_tip
from pfk_coverage_gate import demo as coverage_cases
from pfk_view_links import demo as index_cases


class ArrowTests(unittest.TestCase):
    def test_first_edge_not_internal_target(self):
        edges = [[(12, 0), (12, 20)], [(8, 0), (8, 20)]]
        point = outside_tip((0, 5), (16, 5), edges)
        self.assertAlmostEqual(point[0], 8 - 1.35)
        self.assertAlmostEqual(point[1], 5)
        self.assertAlmostEqual(outside_tip((20, 5), (0, 5), edges)[0], 12 + 1.35)

    def test_no_space_or_no_contour(self):
        for x in [3, 17]:
            with self.assertRaises(ValueError):
                outside_tip((0, 5), (16, 5), [[(x, 0), (x, 20)]])

    def test_reference_must_be_unique_and_checked(self):
        view = dict(number=1, ids=["frame"], leaders=[[1000, "L", .5, [4, 5]]],
                    expect={"1000": "frame"})
        parts = {"1000": "assembly"}
        self.assertEqual(_check_leaders(view, parts, True), {"1000"})
        self.assertEqual(_check_leaders(dict(view, group_arrows=[1000]), parts, True), {"1000"})
        for values, audit in [([1000, "1000"], True), ([1100], True), ([1000], False)]:
            with self.assertRaises(ValueError):
                _check_leaders(dict(view, group_arrows=values), parts, audit)

    def test_parent_references_and_coverage(self):
        self.assertTrue(index_cases()["ok"])
        self.assertTrue(coverage_cases()["ok"])


if __name__ == "__main__":
    unittest.main()
