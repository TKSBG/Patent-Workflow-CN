"""Synthetic fixtures exercise section boundaries and image relationship resolution."""

from contextlib import redirect_stderr, redirect_stdout
from importlib import util
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile


SCRIPT = Path(__file__).resolve().parents[1] / "skills/cn-patent-draft/scripts/audit_books.py"
spec = util.spec_from_file_location("audit_books", SCRIPT)
audit = util.module_from_spec(spec)
spec.loader.exec_module(audit)


def text(value):
    return f"<w:p><w:r><w:t>{value}</w:t></w:r></w:p>"


def picture(rid):
    return f'<w:p><w:r><w:drawing><a:blip r:embed="{rid}"/></w:drawing></w:r></w:p>'


def formula(operator):
    return (f"<w:p><m:oMath><m:{operator}><m:e><m:r><m:t>x</m:t></m:r></m:e>"
            f"</m:{operator}></m:oMath></w:p>")


def write_book(path, sections, images=None, notes=False):
    # A minimal OOXML subset for the reader, with synthetic bytes for image hashes.
    boundary = "<w:p><w:pPr><w:sectPr/></w:pPr></w:p>"
    body = boundary.join(sections)
    header = (f'<w:document xmlns:w="{audit.W[1:-1]}" xmlns:r="{audit.R[1:-1]}" '
              f'xmlns:m="{audit.M[1:-1]}" xmlns:a="urn:example">')
    with ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", header + "<w:body>" + body
                         + "<w:sectPr/></w:body></w:document>")
        links = []
        for rid, data in (images or {}).items():
            links.append(f'<Relationship Id="{rid}" Target="media/{rid}.png"/>')
            archive.writestr(f"word/media/{rid}.png", data)
        if notes:
            links.append('<Relationship Id="ext" TargetMode="External" Target="outside"/>')
            archive.writestr("word/comments.xml", "<comments/>")
            archive.writestr("docProps/core.xml", '<p xmlns="urn:test"><creator>ME</creator></p>')
        archive.writestr("word/_rels/document.xml.rels",
                         "<Relationships>" + "".join(links) + "</Relationships>")


class BooksTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)
        self.sections = [text("摘要"), picture("b"), text("1.示例"),
                         text("说明") + formula("rad"),
                         picture("a") + text("图1") + picture("b") + text("图2")]
        self.images = {"a": b"first", "b": b"second"}
        write_book(self.folder / "combined.docx", self.sections, self.images)
        for number, section in enumerate(self.sections, 1):
            write_book(self.folder / f"{number:02}.docx", [section], self.images)

    def check_result(self, status, *flags):
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            code = audit.main([str(self.folder), *flags])
        self.assertEqual(code, status, output.getvalue())
        return output.getvalue()

    def test_equivalent_runs_renamed_media_and_advisories(self):
        write_book(self.folder / "01.docx", [
            "<w:p/><w:p><w:r><w:t>摘</w:t></w:r><w:r><w:t>要</w:t></w:r></w:p>"
        ], notes=True)
        write_book(self.folder / "02.docx", [picture("z")], {"z": b"second"})
        output = self.check_result(0)
        for label in ("作者", "外部关系", "批注"):
            self.assertIn(label, output)
        self.assertNotIn("outside", output)

    def test_same_files_but_images_swapped(self):
        wrong = picture("b") + text("图1") + picture("a") + text("图2")
        write_book(self.folder / "05.docx", [wrong], self.images)
        self.assertIn("图片", self.check_result(1))

    def test_formula_with_identical_text_different_structure(self):
        write_book(self.folder / "04.docx", [text("说明") + formula("bar")])
        self.assertIn("公式", self.check_result(1))

    def test_caption_changed(self):
        write_book(self.folder / "05.docx", [self.sections[-1].replace("图2", "图3")],
                   self.images)
        self.assertIn("文字", self.check_result(1))

    def test_merged_sections(self):
        write_book(self.folder / "combined.docx", ["".join(self.sections)], self.images)
        self.assertIn("5 节", self.check_result(1))

    def test_missing_relationship(self):
        write_book(self.folder / "02.docx", [picture("missing")])
        self.assertIn("引用缺失", self.check_result(2))

    def test_missing_file(self):
        (self.folder / "01.docx").unlink()
        self.assertIn("01.docx", self.check_result(2))

    @unittest.skipUnless(util.find_spec("PIL") and util.find_spec("pypdfium2"),
                         "optional PDF dependencies unavailable")
    def test_pdf_pages(self):
        from PIL import Image
        pages = [Image.new("RGB", (80, 90), (i * 45,) * 3) for i in range(5)]
        for i, page in enumerate(pages, 1):
            page.save(self.folder / f"{i:02}.pdf")
        pages[0].save(self.folder / "combined.pdf", save_all=True, append_images=pages[1:])
        self.check_result(0, "--pdf")
        pages[0].save(self.folder / "05.pdf")
        self.assertIn("渲染不同", self.check_result(1, "--pdf"))
        pages[0].save(self.folder / "combined.pdf")
        self.assertIn("总页数不同", self.check_result(1, "--pdf"))


if __name__ == "__main__":
    unittest.main()
