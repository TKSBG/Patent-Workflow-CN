"""Check the plan contract without loading a CAD kernel."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from local_section.plan import check_index, load, validate


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.aliases = {"solid": {"index": 1, "name": "unit", "bbox": [0, 0, 0, 1, 1, 1]}}
        self.fig = {
            "number": 1,
            "caption": "局部示意图",
            "ids": ["solid"],
            "view": [0, -1, 0],
            "leaders": [[1101, "L", 0.4, [0.5, 0.5]]],
            "expect": {"1101": "solid"},
        }
        self.plan = {
            "parts": {"1101": "定位件"},
            "figures": [self.fig],
            "audit_leaders": True,
        }

    def test_flat_scheme_does_not_require_parents(self):
        validate(self.plan, self.aliases)
        self.assertEqual(check_index(self.aliases["solid"], 1), 0)

    def test_module4_requires_parents_and_every_reference(self):
        self.plan["reference_scheme"] = "module4"
        with self.assertRaisesRegex(ValueError, "Missing parent 1100"):
            validate(self.plan, self.aliases)
        self.plan["parts"].update({"1000": "模块", "1100": "组件"})
        with self.assertRaisesRegex(ValueError, "References absent"):
            validate(self.plan, self.aliases)
        self.fig["leaders"].extend([[1000, "R", 0.9, [0.2, 0.8]], [1100, "R", 0.2, [0.5, 0.1]]])
        self.fig["expect"].update({"1000": "solid", "1100": "solid"})
        validate(self.plan, self.aliases)

    def test_duplicate_json_key_cannot_silently_replace_name(self):
        with patch.object(Path, "read_text", return_value='{"1101":"A","1101":"B"}'):
            with self.assertRaisesRegex(ValueError, "Repeated JSON key"):
                load("plan.json")

    def test_duplicate_leader_on_one_figure(self):
        self.fig["leaders"] *= 2
        with self.assertRaisesRegex(ValueError, "Duplicate or unknown reference"):
            validate(self.plan, self.aliases)

    def test_audit_needs_expected_occurrence(self):
        self.fig.pop("expect")
        with self.assertRaisesRegex(ValueError, "Expected a selected solid"):
            validate(self.plan, self.aliases)

    def test_unknown_moving_part(self):
        self.fig["move"] = {"solld": [0, 0, 5]}
        with self.assertRaisesRegex(ValueError, "move"):
            validate(self.plan, self.aliases)

    def test_unsafe_dimensions(self):
        for field, value in [
            ("detail", [0, 0, 0]),
            ("view", [0, -1, float("nan")]),
            ("size", [0, 90]),
            ("pitch", -0.1),
            ("center", [5]),
        ]:
            with self.subTest(field=field):
                self.fig[field] = value
                with self.assertRaises(ValueError):
                    validate(self.plan, self.aliases)
                del self.fig[field]

    def test_zero_catalog_index_cannot_select_last_solid(self):
        self.aliases["solid"]["index"] = 0
        with self.assertRaisesRegex(ValueError, "catalog index"):
            check_index(self.aliases["solid"], 2)

    def test_missing_requested_figure(self):
        with self.assertRaisesRegex(ValueError, "unknown figures"):
            validate(self.plan, self.aliases, only=[1, 2])

    def test_unknown_scheme_does_not_disable_checks(self):
        self.plan["reference_scheme"] = "modul4"
        with self.assertRaisesRegex(ValueError, "reference_scheme"):
            validate(self.plan, self.aliases)


if __name__ == "__main__":
    unittest.main()
