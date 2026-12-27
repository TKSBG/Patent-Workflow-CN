"""Build editable review documents. Text and figure numbering remain Word paragraphs."""

from collections import Counter
from datetime import datetime, timezone
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from PIL import Image


def element(name, **attrs):
    node = OxmlElement("w:" + name)
    for key, val in attrs.items():
        node.set(qn("w:" + key), str(val))
    return node


def create():
    doc = Document()
    core = doc.core_properties
    core.title = "五书工作稿"
    core.author = core.last_modified_by = core.comments = ""
    core.created = core.modified = datetime.now(timezone.utc).replace(tzinfo=None)
    for kind in ("Normal", "Heading 1", "Title", "Header", "Footer"):
        s = doc.styles[kind]
        s.font.name = "Times New Roman"
        s.font.color.rgb = RGBColor(0, 0, 0)
        s.font.bold = kind in ("Heading 1", "Title", "Header")
        s.font.size = Pt({"Title": 16, "Header": 16, "Footer": 11}.get(kind, 14))
        fonts = s.element.get_or_add_rPr().rFonts
        for key in list(fonts.attrib):
            if "theme" in key.lower():
                del fonts.attrib[key]
        fonts.set(qn("w:eastAsia"), "宋体")
        para = s.paragraph_format
        para.space_before = Pt(5 if kind == "Heading 1" else 0)
        para.space_after = Pt(6 if kind == "Title" else 0)
        para.line_spacing = 1.5 if kind == "Normal" else 1.2
        for border in s.element.xpath("./w:pPr/w:pBdr"):
            border.getparent().remove(border)
    return doc


def set_page(sec, title, numbered):
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.left_margin = sec.top_margin = Mm(30)
    sec.right_margin = sec.bottom_margin = Mm(25)
    sec.header_distance, sec.footer_distance = Mm(15), Mm(17.5)
    sec.header.is_linked_to_previous = sec.footer.is_linked_to_previous = False
    hdr = sec.header.paragraphs[0]
    hdr.style = "Header"
    hdr.alignment = WD_ALIGN_PARAGRAPH.CENTER
    hdr.add_run(title)
    border = element("pBdr")
    border.append(element("bottom", val="single", sz=8, space=3, color="000000"))
    hdr._p.get_or_add_pPr().insert(1, border)
    footer = sec.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer._p.append(element("fldSimple", instr="PAGE"))
    sect = sec._sectPr
    for old in sect.xpath("./w:pgNumType|./w:lnNumType"):
        sect.remove(old)
    if numbered:
        sect.insert_element_before(element("lnNumType", countBy=5, restart="newPage"),
                                   "w:cols", "w:docGrid")
    sect.insert_element_before(element("pgNumType", start=1), "w:cols", "w:docGrid")


def image_widths(views, images):
    # One constant pixel pitch keeps paired views at the same magnification.
    per_page = Counter(v.get("page", v["number"]) for v in views)
    dims = {}
    ratio = float("inf")
    for v in views:
        n = v["number"]
        count = per_page[v.get("page", n)]
        if count > 4:
            raise ValueError("五书工作稿每页支持 1 至 4 图，请拆页")
        with Image.open(images[n]) as im:
            w, h = im.size
        dims[n] = w
        ratio = min(ratio, 153 / w, (225 / count - 17) / h)
    return {n: Mm(w * ratio) for n, w in dims.items()}


def insert(doc, items, images, widths, starts):
    for kind, val in items:
        if kind in ("figure", "image"):
            para = doc.add_paragraph()
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            para.paragraph_format.line_spacing = 1.0
            para.paragraph_format.space_before = Mm(6)
            para.paragraph_format.page_break_before = kind == "figure" and val in starts
            para.paragraph_format.keep_with_next = kind == "figure"
            para.add_run().add_picture(str(images[val]), width=widths[val])
            if kind == "figure":
                caption = doc.add_paragraph(f"图{val}")
                caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
                caption.paragraph_format.line_spacing = 1.1
            continue
        style = {"heading": "Heading 1", "title": "Title"}.get(kind, "Normal")
        para = doc.add_paragraph(val, style)
        if kind == "title":
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if kind in ("title", "heading"):
            para.paragraph_format.keep_with_next = True
        else:
            para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            para.paragraph_format.first_line_indent = Pt(28 if kind == "text" else 0)


def build(out, titles, sections, images, views):
    widths = image_widths(views, images)
    starts = {b["number"] for a, b in zip(views, views[1:])
              if b.get("page", b["number"]) != a.get("page", a["number"])}
    combined = create()
    for i, (title, items) in enumerate(zip(titles, sections), start=1):
        part = create()
        for doc in (part, combined):
            sec = (doc.add_section(WD_SECTION.NEW_PAGE)
                   if doc is combined and i > 1 else doc.sections[0])
            set_page(sec, title, i in (3, 4))
            insert(doc, items, images, widths, starts)
        part.save(out / f"{i:02d}.docx")
    combined.save(out / "combined.docx")
