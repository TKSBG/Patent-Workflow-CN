"""Optional mechanical regression specific to examples/demo. Run after rendering."""

import argparse
import hashlib
import json
import math
import os
import re
import sys
from itertools import combinations
from pathlib import Path

import ezdxf
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.GeomAbs import GeomAbs_Cylinder
from OCP.gp import gp_Trsf, gp_Vec
from OCP.TopAbs import TopAbs_FACE
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/patent-sections/scripts"))
from local_section import geometry as geom


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def check_plates(plan, report):
    require(
        not report["partial"] and not report["issues"], "Incomplete or flagged plates"
    )
    for field, path in (
        ("source", "assembly.step"),
        ("catalog", "instances.json"),
        ("plan", "section-plan.json"),
    ):
        digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        require(report[field + "_sha256"] == digest, f"Stale plates for {path}")
    figures = report["figures"]
    require([f["figure"] for f in figures] == [1, 2, 3], "Missing or reordered figures")
    for cfg, fig, count in zip(plan["figures"], figures, [3, 5, 3], strict=True):
        hits = fig["surface_hits"]
        require(len(hits) == count and all(h["ok"] for h in hits), f"Hits: {hits}")
        actual = {str(h["num"]): h["body"] for h in hits}
        require(len(actual) == count and actual == cfg["expect"], f"Targets: {actual}")
        arrow_ids = set(map(str, cfg.get("group_arrows", [])))
        tips = {k: "arrow" if k in arrow_ids else "dot" for k in actual}
        require(fig["tip_types"] == tips, f"Wrong tip type: {tips}")
    require(set(figures[0]["tip_types"].values()) == {"arrow"}, "Module arrows missing")
    _, down, up = plan["figures"]
    for key in ("view", "right", "remove_box", "cut_ids"):
        require(down.get(key) == up.get(key), f"Different section {key}")
    require(math.isclose(figures[1]["scale"], figures[2]["scale"]), "Scale mismatch")
    for fig in figures[1:]:
        require(fig["section_strokes"] > 0, "Missing section hatches")
    pages = sorted(Path("plates/DXF").glob("*.dxf"))
    require([p.name for p in pages] == ["sheet_01.dxf", "sheet_02.dxf"], "DXF pages")
    for page in pages:
        doc = ezdxf.readfile(page)
        audit = doc.audit()
        require(not audit.errors and not audit.fixes, f"DXF audit failed for {page}")
        require(len(doc.modelspace()) > 0, f"Empty DXF: {page}")
        wide = [obj for obj in doc.modelspace().query("LWPOLYLINE") if obj.has_width]
        heads = [obj for obj in wide if not obj.closed]
        dots = [obj for obj in wide if obj.closed and obj.dxf.const_width > 0]
        require(len(dots) == (0 if page == pages[0] else 8), f"Dot count mismatch: {page}")
        require(len(wide) == len(dots) + len(heads), f"Unexpected leader type: {page}")
        expected = figures[0]["anchors_mm"] if page == pages[0] else []
        require(len(heads) == len(expected), f"Arrow count mismatch: {page}")
        for head, (num, x, y) in zip(heads, expected, strict=True):
            pts = head.get_points("xyse")
            require(len(pts) == 2 and pts[0][2] > 0 and pts[0][3] == 0,
                    f"Invalid taper: {num}")
            require(math.dist((x, y), pts[1][:2]) < 1e-6, f"Arrow moved: {num}")


def check_pairs(parts, state):
    # The actual solids, before any illustration cuts, at two discrete positions.
    for (a, first), (b, second) in combinations(parts.items(), 2):
        common = BRepAlgoAPI_Common(first, second)
        require(common.IsDone(), f"Intersection failed for {a}, {b}")
        volume = abs(geom.mass(common.Shape()))
        require(volume < 1e-7, f"{state}: {a} and {b} overlap by {volume} mm^3")


def check_dimensions(parts, raised_pin):
    slide = parts["slide"]
    bottom, top = geom.box(slide)[2::3]
    base_top = geom.box(parts["base"])[5]
    tip = geom.box(parts["pin"])[2]
    raised_tip = geom.box(raised_pin)[2]
    sleeve_bottom = geom.box(parts["sleeve"])[2]
    require(
        bottom == base_top and top < raised_tip < sleeve_bottom, "Pin/slide position"
    )

    # Only full-height cylindrical walls on the centre line belong to the three holes.
    holes = []
    for face in geom.each(slide, TopAbs_FACE):
        surface = BRepAdaptor_Surface(TopoDS.Face_s(face))
        if surface.GetType() == GeomAbs_Cylinder:
            x, y, _ = surface.Cylinder().Location().Coord()
            if abs(y) < 1e-6 and geom.box(face)[2::3] == [bottom, top]:
                holes.append(round(x, 6))
    require(sorted(holes) == [-36, 0, 36], f"Through holes: {holes}")
    measured = [
        top - bottom,
        max(holes),
        top - tip,
        tip - base_top,
        raised_tip - tip,
        raised_tip - top,
    ]
    require(measured == [10, 36, 8, 2, 13, 5], f"Unexpected dimensions: {measured}")
    draft = load(ROOT / "examples/demo/draft.json")
    prose = "\n".join(draft["embodiments"])
    stated = [float(x) for x in re.findall(r"(-?\d+(?:\.\d+)?)\s*mm", prose)]
    require(stated == measured, f"Draft {stated} and STEP {measured} differ (mm)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "demo", type=Path, help="Directory containing the STEP and plates/"
    )
    os.chdir(parser.parse_args().demo)
    plan = load("section-plan.json")
    check_plates(plan, load("plates/checks.json"))
    rows = geom.read_step("assembly.step")
    parts = dict(rows)
    require(
        len(rows) == 5 and set(parts) == {"pin", "slide", "bridge", "base", "sleeve"},
        "Expected five named solids",
    )
    for k, shape in parts.items():
        require(BRepCheck_Analyzer(shape).IsValid(), f"Invalid solid: {k}")
    overview, down, up = plan["figures"]
    require(
        not overview.get("move") and not down.get("move"), "Unexpected initial pose"
    )
    require(up["move"] == {"pin": [0, 0, 13]}, "Only the pin should rise 13 mm")
    lift = gp_Trsf()
    lift.SetTranslation(gp_Vec(*up["move"]["pin"]))
    raised = parts["pin"].Moved(TopLoc_Location(lift))
    check_pairs(parts, "inserted")
    check_pairs({**parts, "pin": raised}, "raised")
    check_dimensions(parts, raised)
    print("PASS: 5 solids, 20 pairs, 6 dimensions, 2 DXFs, 3 figures, 11 leader hits")


if __name__ == "__main__":
    main()
