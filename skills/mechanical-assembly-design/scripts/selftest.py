"""Synthetic regression cases. Run directly from any directory."""
import json
import subprocess
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from audit_assembly import audit, object_pairs


class Cases(unittest.TestCase):
    def setUp(self):
        demo = Path(__file__).resolve().parents[1] / "references" / "example.json"
        self.data = json.loads(demo.read_text(encoding="utf-8"))
        self.cuts = self.data["holes"][0]["cuts"]

    def check(self):
        return audit(self.data)

    def test_complete_input_and_step_reorder(self):
        out = self.check()
        self.assertTrue(out["ok"])
        self.assertEqual(out["checked"]["step"]["matched"], 3)
        self.assertEqual(out["checked"]["holes"][0]["gap"], 2)
        self.assertEqual(out["checked"]["holes"][0]["cut_rows"], [2, 3])
        self.assertEqual(len(out["checked"]["states"]["unchecked"]), 2)

    def test_counterbore_dominates_and_separated_depth_matters(self):
        self.cuts[2]["x"] = 7.5
        self.assertFalse(self.check()["ok"])
        self.cuts[2]["z1"] = 6
        self.assertTrue(self.check()["ok"])
        self.cuts[2]["x"] = 5.5
        self.cuts[2]["z1"] = 10
        self.assertTrue(self.check()["checked"]["holes"][0]["overlap"])

    def test_contact_alone_does_not_retain(self):
        self.data["assembly"]["interfaces"].pop(1)
        self.assertEqual(self.check()["checked"]["assembly"]["without_path"], ["滑块"])

    def test_fixed_flag_must_be_local(self):
        joint = self.data["assembly"]["interfaces"][1]
        self.assertTrue(self.check()["ok"])
        joint["fixed_in_owner"] = True
        self.assertFalse(self.check()["ok"])

    def test_rebuild_motion_and_missing_interference(self):
        states = self.data["states"]["observed"]
        del states[0]["collisions"]
        states[1]["actual"] = 13
        states[2]["collisions"] = 1
        states[3]["rebuilt"] = False
        self.assertEqual(len(self.check()["issues"]), 4)

    def test_dependency_closure(self):
        self.data["package"]["links"][0][1] = "../old/bed.prt"
        self.assertFalse(self.check()["ok"])
        with TemporaryDirectory() as d:
            self.assertFalse(audit(self.data, Path(d))["ok"])

    def test_real_package_files(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            for entry in self.data["package"]["files"]:
                f = root / entry
                f.parent.mkdir(exist_ok=True)
                f.write_text("mock", encoding="utf-8")
            self.assertTrue(audit(self.data, root)["ok"])
            f.write_bytes(b"")
            self.assertFalse(audit(self.data, root)["ok"])

    def test_step_missing_instance(self):
        self.data["step"]["imported"][0] = self.data["step"]["imported"][1]
        self.assertFalse(self.check()["ok"])

    def test_step_augmenting_path(self):
        cube = lambda x: [x, 0, 0, x + 10, 10, 10]
        self.data["step"] = {"native": [cube(1), cube(0)], "imported": [cube(0), cube(2)], "tolerance": 1}
        self.assertTrue(self.check()["ok"])

    def test_fixed_chain_blocks_motion_in_either_order(self):
        edges = self.data["assembly"]["interfaces"]
        first, hinge = edges[:2]
        for extra in ([dict(first, a=hinge["a"], b=hinge["b"])],
                      [dict(first, a=hinge["b"], b=first["a"])]):
            self.data["assembly"]["interfaces"] = [hinge, first] + extra
            self.assertIn("固定链", " ".join(self.check()["issues"]))

    def test_named_states_do_not_leak(self):
        edges = self.data["assembly"]["interfaces"]
        fixed, slide = edges[:2]
        slide["state"] = "释放"
        stop = dict(fixed, a=slide["a"], b=slide["b"], state="锁紧")
        edges.append(stop)
        self.assertTrue(self.check()["ok"])
        stop["state"] = "释放"
        self.assertFalse(self.check()["ok"])
        del stop["state"]
        self.assertFalse(self.check()["ok"])

    def test_failed_contact_is_reported(self):
        self.data["assembly"]["interfaces"][-1]["mate_ok"] = False
        self.assertFalse(self.check()["ok"])

    def test_cyclic_references(self):
        pkg = self.data["package"]
        pkg["links"].append([pkg["files"][1], pkg["main"]])
        self.assertIn("循环", " ".join(self.check()["issues"]))

    def test_min_web_decimal_boundary(self):
        h = self.data["holes"][0]
        h["min_web"] = 0.2
        self.cuts[2]["x"] = 7.2
        self.assertTrue(self.check()["ok"])
        self.cuts[2]["x"] = 7.199999999
        self.assertFalse(self.check()["ok"])
        h["min_web"] = 0
        self.cuts[2]["x"] = 7
        self.assertFalse(self.check()["ok"])

    def test_motion_decimal_boundary_and_zero(self):
        r = self.data["states"]["observed"][0]
        r.update(target=1, actual=1.1, tolerance=0.1)
        self.assertTrue(self.check()["ok"])
        r.update(actual=1.100000001)
        self.assertFalse(self.check()["ok"])
        r.update(target=0, actual=1e-20, tolerance=0)
        self.assertFalse(self.check()["ok"])

    def test_step_decimal_boundary_and_zero(self):
        step = self.data["step"]
        step["native"][0][0] = 1
        step["imported"][1][0] = 1.1
        step["tolerance"] = 0.1
        self.assertTrue(self.check()["ok"])
        step["tolerance"] = 0
        step["imported"][1][0] = 1.0000000000000002
        self.assertFalse(self.check()["ok"])

    def test_no_relaxation_at_zero_for_decimal_json(self):
        row = self.data["states"]["observed"][0]
        row.update(target=1, tolerance=0)
        row["actual"] = json.loads("1.00000000000000001", parse_float=Decimal)
        self.assertFalse(self.check()["ok"])

    def test_overflow_exits_cleanly(self):
        for cut in self.cuts:
            cut["x"] = 1e308 if cut["id"] == "H1" else -1e308
        with TemporaryDirectory() as tmp:
            inp = Path(tmp) / "overflow.json"
            inp.write_text(json.dumps(self.data), encoding="utf-8")
            cmd = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).with_name("audit_assembly.py")), str(inp)]
            result = subprocess.run(cmd, capture_output=True, encoding="utf-8", check=False)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertIn("error", json.loads(result.stderr))
            self.assertNotIn("inf", result.stderr.lower())

    def test_invalid_input(self):
        self.cuts[0]["diameter"] = float("nan")
        with self.assertRaises(ValueError):
            self.check()
        with self.assertRaises(ValueError):
            json.loads('{"a": 1, "a": 2}', object_pairs_hook=object_pairs)


if __name__ == "__main__":
    unittest.main()