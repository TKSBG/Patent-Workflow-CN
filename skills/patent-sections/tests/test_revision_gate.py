"""Only synthetic inputs. No real CAD file or application is required."""

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pfk_revision_gate as gate


def fixture():
    scope = ["SYN-FRAME", "SYN-SLIDE"]
    cfg = dict(
        mode="geometry",
        changed=["SYN-SLIDE"],
        single_page_min_mm=120,
        plan="section-plan.json",
        checks="checks.json",
        coverage="coverage.json",
        roles={"7101": "part", "7100": "module"},
        views=dict(
            A=dict(figure=1, state="伸出"),
            B=dict(figure=2, state="退回"),
            C=dict(
                figure=3,
                allowed_box=[0, 0, 0, 20, 10, 10],
                expected_cut={"SYN-FRAME": 1},
                residual_solids={"SYN-FRAME": 1},
                index="obvious",
                reason="唯一轴线上保留孔口与外轮廓",
            ),
        ),
        sequences=[dict(keys=["A", "B"], fixed="SYN-FRAME", moving="SYN-SLIDE")],
    )
    checks = dict(
        partial=False,
        audit_leaders=True,
        issues=[],
        figures=[],
        ink_bounds_mm={"1": [26, 26, 170, 255], "2": [26, 50, 172, 242]},
    )
    plan = dict(step="source.txt", catalog="instances.json", audit_leaders=True, figures=[])
    cov = dict(required=[7101, 7100], views=[])
    for i, key in enumerate("ABC", 1):
        aim = dict(num=7101, body="SYN-SLIDE", expected="SYN-SLIDE", ok=True)
        box = [50, 170, 148, 220] if i == 1 else [50, 60, 148, 110]
        checks["figures"].append(
            dict(
                figure=i,
                page=1 if i < 3 else 2,
                bbox_mm=box,
                surface_hits=[aim],
                scale=1,
                new_faces=int(i == 3),
                cut_volume_mm3_before_after={"SYN-FRAME": [210, 120]} if i == 3 else {},
            )
        )
        plan["figures"].append(
            dict(
                number=i,
                page=1 if i < 3 else 2,
                ids=list(scope),
                view=[0, -1, 0],
                move={"SYN-SLIDE": [4, 0, 0]} if i == 1 else {},
                expect={"7101": "SYN-SLIDE"},
                leaders=[[7101, "L", 0.4, [4, 8]]],
            )
        )
        dot = dict(
            ref=7101,
            role="part",
            tip="dot",
            expected_body="SYN-SLIDE",
            hit_body="SYN-SLIDE",
            area=9,
            clear=1.5,
        )
        cov["views"].append(
            dict(
                key=key,
                kind="motion" if i < 3 else "cutaway",
                purpose=["伸出位置", "退回位置", "剖开导向面"][i - 1],
                marks=[dot],
                expected=[7101],
            )
        )
    plan["figures"][2].update(remove_box=[2, 1, 0, 14, 9, 8], cut_ids=["SYN-FRAME"])
    cov["views"][2]["marks"].append(
        dict(
            ref=7100,
            role="module",
            tip="arrow",
            expected_body="SYN-GUIDE",
            hit_body="SYN-GUIDE",
            clear=1,
            area=0,
        )
    )
    cov["views"][2]["expected"].append(7100)
    return cfg, plan, checks, cov


def write_example(root):
    cfg, plan, checks, cov = fixture()

    def save(name, data):
        path = root / name
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return gate.digest(path)

    (root / "source.txt").write_text("SYNTHETIC TEST DATA ONLY", encoding="ascii")
    checks.update(
        plan_sha256=save("section-plan.json", plan),
        source_sha256=gate.digest(root / "source.txt"),
        catalog_sha256=save("instances.json", {}),
    )
    save("coverage.json", cov)
    save("checks.json", checks)
    save("revision.json", cfg)
    return root / "revision.json"


def mock_readback():
    # A tag stream for parser tests. It is not an exported drawing.
    fields = [(0, "SECTION"), (2, "TABLES")]
    for name, pattern in [("NUM", "CONTINUOUS"), ("CTR", "CENTER2"), ("ZONE", "PHANTOM4")]:
        fields.extend([(0, "LAYER"), (2, name), (6, pattern)])
    fields.extend(
        [
            (0, "ENDSEC"),
            (0, "SECTION"),
            (2, "ENTITIES"),
            (0, "ZWMBALLOON"),
            (5, "F1"),
            (8, "NUM"),
            (0, "LWPOLYLINE"),
            (5, "F2"),
            (8, "ZONE"),
            (90, 4),
            (70, 129),
            (0, "ENDSEC"),
            (0, "EOF"),
        ]
    )
    tags = "".join(f"{code}\n{value}\n" for code, value in fields)
    mark = dict(tip="dot", target_mm=[2, 4], knee_mm=[7, 8])
    receipt = dict(
        template={"balloon": "NUM", "axis": ["CTR", "CENTER2"], "zone": ["ZONE", "PHANTOM4"]},
        layout_count=1,
        tolerance_mm=0.02,
        command="Zwm_BalloonInsert",
        balloons=[dict(mark, key="A", ref=7101, text="7101", handle="F1")],
        lines=[dict(handle="F2", role="zone")],
    )
    return tags, receipt, {("A", "7101"): mark}


class RevisionTests(unittest.TestCase):
    def test_blank_template_cannot_pass(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = root / "revision.json"
            plan = root / "section-plan.json"
            fixture_plan = dict(fixture()[1], parts={"7101": "SYN"})
            plan.write_text(json.dumps(fixture_plan), encoding="utf-8")
            gate.prepare(path, plan, root / "checks.json")
            self.assertIsNone(gate.read(path)["mode"])
            self.assertIsNone(gate.read(root / "coverage.json")["views"][0]["marks"][0]["hit_body"])
            with self.assertRaises(ValueError):
                gate.prepare(path, plan, root / "checks.json")

    def test_source_change(self):
        with tempfile.TemporaryDirectory() as path:
            root = Path(path)
            file = write_example(root)
            summary = gate.audit(file)["summary"]
            self.assertEqual(summary["affected"], ["A", "B", "C"])
            self.assertEqual(summary["native"], "not_requested")
            (root / "source.txt").write_text("different")
            with self.assertRaisesRegex(ValueError, "模型"):
                gate.audit(file)

    def test_bad_illustrations(self):
        for key, mutation in [
            ("partial", lambda a, b, c, d: c["figures"].pop()),
            ("lost hit", lambda a, b, c, d: c["figures"][0]["surface_hits"].clear()),
            (
                "near tie",
                lambda a, b, c, d: c["figures"][0]["surface_hits"][0].update(ambiguous=["u", "v"]),
            ),
            ("wrong role", lambda a, b, c, d: d["views"][2]["marks"][1].update(tip="dot")),
            ("wrong target", lambda a, b, c, d: d["views"][2]["marks"][1].update(hit_body="OTHER")),
            ("no motion", lambda a, b, c, d: b["figures"][0].update(move={})),
            ("no sequence", lambda a, b, c, d: a.update(sequences=[])),
            ("page overlap", lambda a, b, c, d: c["figures"][0].update(bbox_mm=[48, 70, 148, 115])),
            ("half page", lambda a, b, c, d: c["ink_bounds_mm"].update({"2": [40, 120, 160, 201]})),
            ("split", lambda a, b, c, d: a["views"]["C"].update(residual_solids={"SYN-FRAME": 2})),
            ("overcut", lambda a, b, c, d: b["figures"][2].update(remove_box=[2, 1, 0, 14, 9, 80])),
            ("no index", lambda a, b, c, d: a["views"]["C"].update(index="linked")),
            ("missed", lambda a, b, c, d: a["changed"].append("SYN-OTHER")),
        ]:
            with self.subTest(key=key):
                inputs = fixture()
                mutation(*inputs)
                with self.assertRaises(ValueError):
                    gate.review(*inputs)

    def test_reported_tips_and_cad_override(self):
        cfg, plan, checks, cov = fixture()
        section = plan["figures"][2]
        section["leaders"].append([7100, "R", 0.7, [4, 9]])
        section["expect"]["7100"] = "SYN-FRAME"
        section["group_arrows"] = [7100]
        for row, view in zip(checks["figures"], cov["views"]):
            row.update(anchors_mm=[[7101, 8, 10]], tip_types={"7101": "dot"})
            view["marks"][0].update(target_mm=[8, 10])
        result = checks["figures"][2]
        result["anchors_mm"].append([7100, 22, 10])
        result["tip_types"]["7100"] = "arrow"
        result["surface_hits"].append(
            dict(num=7100, body="SYN-FRAME", expected="SYN-FRAME", ok=True)
        )
        gate.review(cfg, plan, checks, cov)
        result["tip_types"]["7100"] = "dot"
        with self.assertRaisesRegex(ValueError, "渲染端型"):
            gate.review(cfg, plan, checks, cov)
        section["group_arrows"] = []
        with self.assertRaisesRegex(ValueError, "端型与渲染"):
            gate.review(cfg, plan, checks, cov)
        cfg["mode"] = "zwcad-mechanical"
        gate.review(cfg, plan, checks, cov)
        del result["tip_types"]["7100"]
        with self.assertRaisesRegex(ValueError, "渲染端型"):
            gate.review(cfg, plan, checks, cov)

    def test_native_records(self):
        tags, native, marks = mock_readback()

        def verify(stream):
            return gate.native(native, gate.inventory(io.StringIO(stream)), marks, 1, ["zone"])

        self.assertEqual(verify(tags)["balloons"], 1)
        for word, wrong in [
            ("ZWMBALLOON", "LEADER"),
            ("PHANTOM4", "CONTINUOUS"),
            ("129", "1"),
            ("129", "128"),
            ("F2", "F1"),
        ]:
            with self.subTest(word=word), self.assertRaises(ValueError):
                verify(tags.replace(word, wrong))
        native["balloons"][0]["tip"] = "arrow"
        with self.assertRaisesRegex(ValueError, "端型"):
            verify(tags)
        native["balloons"][0]["tip"] = "dot"
        native["balloons"][0]["target_mm"] = [2, 5]
        with self.assertRaises(ValueError):
            verify(tags)


if __name__ == "__main__":
    unittest.main()
