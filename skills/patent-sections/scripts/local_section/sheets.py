"""A4 plates in model space mm, one editable DXF per page plus PDF and PNG."""

import csv
import hashlib
import io
import math
import os
from collections import defaultdict
from pathlib import Path

import ezdxf
import pypdfium2
from ezdxf.enums import TextEntityAlignment
from ezdxf import units
from PIL import ImageOps
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont


def choose_font(plan):
    """Keep figures readable without redistributing a CJK font."""
    prefix = plan.get("caption_prefix")
    if prefix == "Fig. ":
        return None, prefix
    if prefix not in (None, "图"):
        raise ValueError("caption_prefix should be '图' or 'Fig. '")
    if "font" in plan:
        font = Path(plan["font"])
    elif os.name == "nt" and os.environ.get("WINDIR"):
        font = Path(os.environ["WINDIR"]) / "Fonts" / "simsun.ttc"
    else:
        font = None
    if font is not None and font.is_file():
        face = TTFont("Song", str(font), subfontIndex=0)
        if not face.face.charToGlyph.get(ord("图")):
            raise ValueError("The caption font lacks the character 图")
        pdfmetrics.registerFont(face)
        return font, "图"
    if prefix or "font" in plan:
        raise ValueError("Set 'font' to an available Chinese TrueType font file")
    print("No Chinese font configured. Using 'Fig. ' for drawing labels.")
    return None, "Fig. "


def cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])


def crosses(a, b, c, d):
    return cross(a, b, c) * cross(a, b, d) < 0 and cross(c, d, a) * cross(c, d, b) < 0


def split_hatch(line, leaders):
    a, b = line
    total = math.dist(a, b)
    if total < 0.15:
        return []
    sections = [[0.0, 1.0]]
    for c, d in leaders:
        if not crosses(a, b, c, d):
            continue
        t = cross(c, d, a) / (cross(c, d, a) - cross(c, d, b))
        radius = (
            min(
                1.1,
                0.53 * total * math.dist(c, d) / max(1e-9, abs(cross(c, d, a) - cross(c, d, b))),
            )
            / total
        )
        nxt = []
        for u, v in sections:
            if u < t - radius:
                nxt.append([u, min(v, t - radius)])
            if v > t + radius:
                nxt.append([max(u, t + radius), v])
        sections = nxt

    def pt(t):
        return [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]

    return [[pt(u), pt(v)] for u, v in sections if (v - u) * total > 0.14]


class Page:
    def __init__(self, pdf, no, font, prefix, issues):
        self.pdf = pdf
        self.no = no
        self.issues = issues
        self.prefix = prefix
        self.box = [210, 297, 0, 0]
        self.doc = ezdxf.new("R2010", units=units.MM)
        if font:
            self.doc.styles.add("CN", font=font.name)
        self.m = self.doc.modelspace()
        self.pdf.setLineJoin(1)
        self.pdf.setLineCap(1)
        self.doc.header["$LWDISPLAY"] = 1
        self.doc.header["$MEASUREMENT"] = 1
        self.doc.set_modelspace_vport(height=306, center=(105, 148.5))

    def layer(self, name, width):
        self.pdf.setLineWidth(width * mm)
        if name not in self.doc.layers:
            lw = min([13, 15, 18, 20, 25, 30, 35, 40, 50], key=lambda v: abs(v - 100 * width))
            self.doc.layers.add(name, color=7, lineweight=lw)
        return {"layer": name}

    def bounds(self, x, y, w, h):
        a, b, c, d = self.box
        self.box = [min(a, x - w), min(b, y - h), max(c, x + w), max(d, y + h)]

    def paths(self, lines, layer, width):
        attr = self.layer(layer, width)
        p = self.pdf.beginPath()
        for z in lines:
            if len(z) < 2:
                continue
            self.m.add_lwpolyline(z, dxfattribs=attr)
            p.moveTo(*[c * mm for c in z[0]])
            for x, y in z[1:]:
                p.lineTo(x * mm, y * mm)
            for x, y in z:
                self.bounds(x, y, width / 2, width / 2)
        self.pdf.drawPath(p, fill=0, stroke=1)

    def circle(self, x, y, r, layer, width=0.18, dot=False):
        attr = self.layer(layer, width)
        self.pdf.circle(x * mm, y * mm, r * mm, stroke=int(not dot), fill=int(dot))
        if dot:
            self.m.add_lwpolyline(
                [(x - r / 2, y, 1), (x + r / 2, y, 1)],
                format="xyb",
                close=True,
                dxfattribs={**attr, "const_width": r},
            )
        else:
            self.m.add_circle((x, y), r, dxfattribs=attr)
        self.bounds(x, y, r + width / 2, r + width / 2)

    def text(self, x, y, s, h, layer):
        f = "Song" if "图" in s else "Helvetica"
        a = self.layer(layer, 0.25)
        self.pdf.setFont(f, h * mm)
        self.pdf.drawCentredString(x * mm, (y - h * 0.34) * mm, s)
        if layer.endswith("_REFERENCE") and len(s) >= 3:
            if "REF_ARIAL" not in self.doc.styles:
                self.doc.styles.add("REF_ARIAL", font="arial.ttf")
            style = "REF_ARIAL"
        else:
            style = "CN" if f == "Song" else "Standard"
        self.m.add_text(
            s, height=h * (0.76 if f == "Helvetica" else 0.89), dxfattribs={**a, "style": style}
        ).set_placement((x, y), align=TextEntityAlignment.MIDDLE_CENTER)
        self.bounds(x, y, pdfmetrics.stringWidth(s, f, h) / 2, h * 0.52)

    def close(self, root):
        self.text(105, 19, str(self.no), 4.6, "PAGE")
        if any(
            z < 0
            for z in (self.box[0] - 25, self.box[1] - 15, 195 - self.box[2], 272 - self.box[3])
        ):
            self.issues.append(f"page {self.no}: ink outside margins {self.box}")
        self.pdf.showPage()
        ps = self.doc.layout()
        ps.page_setup(size=(210, 297), margins=(0, 0, 0, 0), units="mm")
        ps.add_viewport(
            center=(105, 148.5), size=(210, 297), view_center_point=(105, 148.5), view_height=297
        )
        self.doc.saveas(root / "DXF" / ("sheet_%02d.dxf" % self.no))


def outside_tip(previous, guide, contours, gap=1.35):
    """Stop short of the first visible contour along the final leader segment."""
    x, y = previous
    dx, dy = guide[0] - x, guide[1] - y
    length = math.hypot(dx, dy)
    limit = float("inf")
    for curve in contours:
        for a, b in zip(curve, curve[1:]):
            ux, uy = b[0] - a[0], b[1] - a[1]
            det = dx * uy - dy * ux
            if abs(det) < 1e-10:
                continue
            ax, ay = a[0] - x, a[1] - y
            t, s = (ax * uy - ay * ux) / det, (ax * dy - ay * dx) / det
            if 0 <= t <= 1 + 1e-7 and -1e-7 <= s <= 1 + 1e-7:
                limit = min(limit, t)
    if not math.isfinite(limit) or length * limit < 4.5 + gap:
        raise ValueError("Move the arrow elbow outside the target and allow space for its head")
    scale = limit - gap / length
    return (x + dx * scale, y + dy * scale)


def draw_arrow(page, previous, tip, layer):
    """Use a taper in DXF. Both formats share the same arrowhead base and tip."""
    length = math.dist(previous, tip)
    ux, uy = ((tip[i] - previous[i]) / length for i in (0, 1))
    x, y = tip
    bx, by = x - 3.1 * ux, y - 3.1 * uy
    attr = page.layer(layer, 0.18)
    page.m.add_lwpolyline([(bx, by, 1.1, 0), (x, y, 0, 0)], format="xyse", dxfattribs=attr)
    p = page.pdf.beginPath()
    p.moveTo(x * mm, y * mm)
    for t in (-0.55, 0.55):
        px, py = bx - t * uy, by + t * ux
        p.lineTo(px * mm, py * mm)
        page.bounds(px, py, 0.1, 0.1)
    p.close()
    page.pdf.drawPath(p, fill=1, stroke=0)


def draw(page, cfg, d, parts, caption=True):
    no = cfg["number"]
    pre = "F%02d_" % no
    mid = d["mid"]
    sc = d["scale"]
    w, h = d["ext"]
    cx, cy = cfg.get("center", [110, 155])

    def pos(p):
        if len(p) == 3:
            p = [sum(a * b for a, b in zip(p, d[k])) for k in ("right", "up")]
        return (cx + (p[0] - mid[0]) * sc, cy + (p[1] - mid[1]) * sc)

    leaders = []
    texts = []
    dots = []
    guides = []
    arrows = set(map(str, cfg.get("group_arrows", [])))
    contours = [[pos(q) for q in line] for line in d["lines"]]
    numbers = []
    # Reserve a consistent outside column on each side, preserving old short-label placements.
    long_marks = max((len(str(q[0])) for q in cfg.get("leaders", [])), default=0) >= 3
    shoulders = cfg.get("shoulder_labels", any(len(str(q[0])) >= 4 for q in cfg.get("leaders", [])))
    reach = 77.0
    lead_start = 4.5
    elbow = 9.0
    if (long_marks or shoulders) and cfg.get("leaders"):
        half = max(pdfmetrics.stringWidth(str(q[0]), "Helvetica", 5.25) for q in cfg["leaders"]) / 2
        reach = min(reach, 84.5 - half)
        lead_start = max(lead_start, half + 1.15)
        elbow = max(9.0, lead_start + 1.5)
        if reach - half - w / 2 < 1.0:
            page.issues.append(f"figure {no}: insufficient numeral clearance, reduce size width")

    for item in cfg.get("leaders", []):
        num, side, frac, pt = item[:4]
        if side not in ["L", "R"] or str(num) not in parts:
            raise ValueError("Missing numeral/side " + str(item))
        sign = 1 if side == "R" else -1
        lx = cx + sign * reach
        ly = cy + (frac - 0.5) * h
        x, y = pos(pt)
        if (
            abs(x - cx) > w / 2 + 0.1
            or abs(y - cy) > h / 2 + 0.1
            or ("detail" in cfg and math.hypot(x - cx, y - cy) > w / 2)
        ):
            page.issues.append(f"figure {no}: anchor {num} outside")
        path = (
            [(lx - sign * lead_start, ly), (lx - sign * elbow, ly)]
            + [tuple(v) for v in item[4:]]
            + [(x, y)]
        )
        if shoulders:
            # Numeric text above the whole horizontal shelf, retaining clear paper below the glyphs.
            span = max(4.8, half + 1.2)
            shelf_y = ly - 1.75
            path[:2] = [(lx + sign * span, shelf_y), (lx - sign * span, shelf_y)]
            ly += 1.63
        guides.append((x, y))
        if str(num) in arrows:
            x, y = outside_tip(path[-2], (x, y), contours)
            path[-1] = (x, y)
        leaders.append(path)
        texts.append((lx, ly, str(num)))
        dots.append((x, y))
        numbers.append(num)
    links = [(a, b) for l in leaders for a, b in zip(l, l[1:])]
    for j, l in enumerate(leaders):
        for k, m in enumerate(leaders[:j]):
            if any(crosses(a, b, c, e) for a, b in zip(l, l[1:]) for c, e in zip(m, m[1:])):
                page.issues.append(f"figure {no}: leaders {numbers[j]} and {numbers[k]} cross")
            if math.dist(texts[k][:2], texts[j][:2]) < 7:
                page.issues.append(f"figure {no}: numerals {numbers[j]} and {numbers[k]} too close")
    if long_marks:
        # Do not allow a routed leader to enter another reference label.
        for j, (tx, ty, txt) in enumerate(texts):
            rx = pdfmetrics.stringWidth(txt, "Helvetica", 5.25) / 2 + 0.55
            ry = 2.8
            rect = [(tx - rx, ty - ry), (tx + rx, ty - ry), (tx + rx, ty + ry), (tx - rx, ty + ry)]
            for k, line in enumerate(leaders):
                if j == k:
                    continue
                if any(abs(x - tx) < rx and abs(y - ty) < ry for x, y in line) or any(
                    crosses(a, b, c, e)
                    for a, b in zip(line, line[1:])
                    for c, e in zip(rect, rect[1:] + rect[:1])
                ):
                    page.issues.append(f"figure {no}: leader {numbers[k]} enters numeral {txt}")
    hatch = [t for l in d["hatch"] for t in split_hatch([pos(q) for q in l], links)]
    if hatch:
        page.paths(hatch, pre + "SECTION", 0.15)
    page.paths(contours, pre + "VISIBLE", cfg.get("weight", 0.34))
    if "detail" in cfg:
        page.circle(cx, cy, cfg["detail"][2] * sc, pre + "DETAIL", 0.20)
    for mx, my, r in cfg.get("marks", []):
        page.circle(*pos((mx, my)), r * sc, pre + "DETAIL", 0.18)
    if leaders:
        page.paths(leaders, pre + "LEADER", 0.22)
    for num, path in zip(numbers, leaders):
        if str(num) in arrows:
            draw_arrow(page, path[-2], path[-1], pre + "LEADER")
        else:
            page.circle(*path[-1], 0.49, pre + "LEADER", dot=True)
    for x, y, s in texts:
        page.text(x, y, s, 5.25, pre + "REFERENCE")
    if caption:
        page.text(
            cx,
            cy - h / 2 - 10 + cfg.get("raise_caption", 0),
            page.prefix + str(no),
            5.35,
            pre + "CAPTION",
        )
    for hit in d.get("hits", []):
        if hit.get("ambiguous"):
            page.issues.append(
                f"figure {no}: {hit['num']} hits multiple solids at equal depth: {hit['ambiguous']}"
            )
        elif not hit["ok"]:
            page.issues.append(
                f"figure {no}: {hit['num']} hit {hit['body']} instead of {hit['expected']}"
            )
    return dict(
        surface_hits=d.get("hits", []),
        figure=no,
        page=page.no,
        scale=sc,
        bbox_mm=[cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2],
        solids=len(cfg["ids"]),
        lines=len(d["lines"]),
        section_strokes=len(hatch),
        new_faces=d["cut_faces"],
        cut_volume_mm3_before_after=d["cuts"],
        visible_hatch_sources_before_crop=d["visible_hatch_parts"],
        representative_mm=[(num, *pt) for num, pt in zip(numbers, guides)],
        tip_types={str(n): "arrow" if str(n) in arrows else "dot" for n in numbers},
        anchors_mm=[(num, *pt) for num, pt in zip(numbers, dots)],
    )


def export_book_images(out, parts, data, dpi):
    """Redraw one figure per page to keep other figures and page text out of crops."""
    (out / "book").mkdir(exist_ok=True)
    hashes = {}
    padding = max(1, round(1.0 * dpi / 25.4))
    for cfg, d in data:
        number = cfg["number"]
        buf = io.BytesIO()
        pdf = canvas.Canvas(buf, pagesize=(210 * mm, 297 * mm), pageCompression=1)
        single = Page(pdf, number, None, "", [])
        draw(single, cfg, d, parts, caption=False)
        pdf.showPage()
        pdf.save()
        with pypdfium2.PdfDocument(buf.getvalue()) as doc:
            page = doc[0]
            pixels = page.render(scale=dpi / 72).to_pil().convert("L")
            page.close()
        box = ImageOps.invert(pixels).getbbox()
        if not box:
            raise ValueError(f"Empty book image for figure {number}")
        image = ImageOps.expand(pixels.crop(box), border=padding, fill=255)
        name = f"book/fig_{number:02d}.png"
        image.save(out / name, dpi=(dpi, dpi))
        hashes[name] = hashlib.sha256((out / name).read_bytes()).hexdigest()
    return hashes


def render(out, plan, data, dpi, book_images=False):
    font, prefix = choose_font(plan)
    (out / "DXF").mkdir(exist_ok=True)
    (out / "PNG").mkdir(exist_ok=True)
    fn = out / "figures.pdf"
    pdf = canvas.Canvas(str(fn), pagesize=(210 * mm, 297 * mm), pageCompression=1)
    pdf.setTitle(plan.get("title", "说明书附图"))
    pdf.setAuthor("patent-sections")
    parts = plan["parts"]
    pages = defaultdict(list)
    fig = []
    issues = []
    area = {}
    used = defaultdict(list)
    for cfg, d in data:
        pages[cfg.get("page", cfg["number"])].append((cfg, d))
    for i, items in pages.items():
        page = Page(pdf, i, font, prefix, issues)
        for cfg, d in items:
            fig.append(draw(page, cfg, d, parts))
            for l in cfg.get("leaders", []):
                used[str(l[0])].append(cfg["number"])
        page.close(out)
        area[i] = page.box
    pdf.save()
    with pypdfium2.PdfDocument(str(fn)) as doc:
        for j, k in enumerate(pages):
            page = doc[j]
            im = page.render(scale=dpi / 72).to_pil()
            im.save(out / "PNG" / ("sheet_%02d.png" % k), dpi=(dpi, dpi))
            page.close()
    for f, tab in [
        (
            "reference.csv",
            [["标记", "名称", "出现图号"]]
            + [[n, parts[n], "、".join(map(str, used[n]))] for n in sorted(used, key=int)],
        ),
        (
            "captions.csv",
            [["图号", "附图说明"]]
            + [
                [
                    "图" + str(cfg["number"]),
                    "图" + str(cfg["number"]) + "为" + cfg["caption"] + "。",
                ]
                for cfg, d in data
            ],
        ),
    ]:
        with (out / f).open("w", encoding="utf-8-sig", newline="") as dest:
            csv.writer(dest).writerows(tab)
    report = dict(figures=fig, ink_bounds_mm=area, caption_prefix=prefix, issues=issues)
    if book_images:
        report["book_images"] = export_book_images(out, parts, data, dpi)
    return report
