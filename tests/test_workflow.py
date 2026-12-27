"""Checks use only the public example and generated files. No CAD libraries needed."""

from datetime import date
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
for name in ("cn-patent-draft", "cn-patent-innovation"):
    sys.path.insert(0, str(ROOT / "skills" / name / "scripts"))
import check_chart
import compose

DEMO = ROOT / "examples/demo"


class DraftTest(unittest.TestCase):
    def setUp(self):
        self.draft = compose.read(DEMO / "draft.json")
        self.plan = compose.read(DEMO / "section-plan.json")
        self.body = self.draft["embodiments"]

    def check(self):
        return compose.validate(self.draft, self.plan)

    def test_cross_index(self):
        refs, index = self.check()
        self.assertEqual(refs[-1], ["1202", "插销", "1200", "2、3", "3、4"])
        self.assertEqual(index[-1][4], "4")
        books = compose.sections(self.draft, self.plan)
        self.assertEqual(len(books), 5)
        self.assertEqual(books[1], [("image", 1)])
        self.assertIn("插销1202", books[3][-1][1])
        self.assertNotIn("{", books[3][-1][1])

    def test_wrong_name(self):
        self.body[-1] = self.body[-1].replace("插销{1202}", "滑板{1202}")
        with self.assertRaisesRegex(ValueError, "插销"):
            self.check()

    def test_bad_references(self):
        self.body[0] += "图99"
        with self.assertRaisesRegex(ValueError, "未知图号"):
            self.check()
        self.body[0] = "如图1，底座{9901}"
        with self.assertRaisesRegex(ValueError, "未知标记"):
            self.check()

    def test_untagged_part(self):
        self.body[0] = self.body[0].replace("{1000}", "")
        with self.assertRaisesRegex(ValueError, "缺少标记 1000"):
            self.check()

    def test_unused_view(self):
        self.body[-1] = self.body[-1].replace("图3", "提起位置")
        with self.assertRaisesRegex(ValueError, "图3"):
            self.check()

    def test_bad_leader(self):
        fig = self.plan["figures"][0]
        fig["leaders"].append(fig["leaders"][0])
        with self.assertRaisesRegex(ValueError, "重复"):
            self.check()

    def test_no_parent(self):
        del self.plan["parts"]["1100"]
        with self.assertRaisesRegex(ValueError, "上级"):
            self.check()

    def test_future_claim(self):
        self.draft["claims"][1] = "根据权利要求3所述的……"
        with self.assertRaisesRegex(ValueError, "在先项"):
            self.check()

    def test_image_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "book").mkdir()
            plan = root / "plan.json"
            report = {"issues": [], "partial": False, "audit_leaders": True,
                      "figures": [], "book_images": {}}
            for key, path in (("plan", plan), ("source", root / self.plan["step"]),
                              ("catalog", root / self.plan["catalog"])):
                path.write_bytes(key.encode())
                report[key + "_sha256"] = compose.digest(path)
            for v in self.plan["figures"]:
                n = v["number"]
                filename = f"book/fig_{n:02d}.png"
                (root / filename).write_bytes(bytes([n]))
                report["book_images"][filename] = compose.digest(root / filename)
                hits = [{"num": num, "ok": True, "body": body}
                        for num, body in v["expect"].items()]
                report["figures"].append({"figure": n, "page": v["page"], "surface_hits": hits})

            def run():
                (root / "checks.json").write_text(json.dumps(report), encoding="utf-8")
                return compose.verify_images(plan, self.plan, root)

            self.assertEqual(len(run()), 3)
            report["partial"] = True
            with self.assertRaisesRegex(ValueError, "部分"):
                run()
            report["partial"] = False
            (root / filename).write_bytes(b"stale")
            with self.assertRaisesRegex(ValueError, "文件变化"):
                run()
            plan.write_bytes(b"stale")
            with self.assertRaisesRegex(ValueError, "不一致"):
                run()


class EvidenceTest(unittest.TestCase):
    def test_separate_groups(self):
        result = check_chart.audit(DEMO / "evidence.csv", date(2026, 1, 1))
        self.assertEqual(len(result), 2)
        self.assertTrue(all("尚缺" in s for s in result))

    def test_missing_locator_for_direct_disclosure(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "chart.csv"
            p.write_text("source,version,group,scope,published,locator,F1\n"
                         "example,1,a,internal,,p1,D\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "直接披露缺依据"):
                check_chart.audit(p, date(2026, 1, 1))


if __name__ == "__main__":
    unittest.main()
