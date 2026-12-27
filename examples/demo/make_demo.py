"""Build a synthetic pin-and-slide teaching model from five named solids."""

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
from OCP.BRepPrimAPI import (
    BRepPrimAPI_MakeBox,
    BRepPrimAPI_MakeCone,
    BRepPrimAPI_MakeCylinder,
)
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPCAFControl import STEPCAFControl_Writer
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDocStd import TDocStd_Document
from OCP.TopAbs import TopAbs_EDGE, TopAbs_SOLID
from OCP.TopoDS import TopoDS
from OCP.XCAFDoc import XCAFDoc_DocumentTool

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "skills" / "patent-sections" / "scripts"))
from local_section import geometry as geom


def block(x, y, z0, z1, radius=0):
    """Rectangular stock, centered in X and Y, with optional rounded corners."""
    shape = BRepPrimAPI_MakeBox(gp_Pnt(-x / 2, -y / 2, z0), x, y, z1 - z0).Shape()
    if not radius:
        return shape
    fillet = BRepFilletAPI_MakeFillet(shape)
    for edge in geom.each(shape, TopAbs_EDGE):
        bounds = geom.box(edge)
        if bounds[5] - bounds[2] > 0:
            fillet.Add(radius, TopoDS.Edge_s(edge))
    return fillet.Shape()


def axis(x, y, z):
    return gp_Ax2(gp_Pnt(x, y, z), gp_Dir(0, 0, 1))


def cylinder(radius, z0, z1, x=0, y=0):
    return BRepPrimAPI_MakeCylinder(axis(x, y, z0), radius, z1 - z0).Shape()


def remove(a, b):
    return BRepAlgoAPI_Cut(a, b).Shape()


def join(a, b):
    return BRepAlgoAPI_Fuse(a, b).Shape()


def solids():
    """All dimensions are in mm. Joints and clearances are illustrative."""
    base = block(80, 58, 0, 8, 6)
    for x in (-30, 30):
        for y in (-20, 20):
            base = remove(base, cylinder(3, -1, 9, x, y))
            base = remove(base, cylinder(5, 5, 9, x, y))

    # Open along X. The two legs flank the moving slide.
    bridge = remove(block(32, 46, 8, 40, 3), block(34, 23, 7, 28))
    bridge = remove(bridge, cylinder(9, 27, 41))
    sleeve = join(cylinder(9, 26, 40), cylinder(12, 40, 44))
    sleeve = remove(sleeve, cylinder(5.6, 25, 45))

    slide = block(114, 22, 8, 18, 3)
    for x in (-36, 0, 36):
        slide = remove(slide, cylinder(6, 7, 19, x))

    # A turned pin. Its shoulder rests on the flange in the inserted state.
    nose = BRepPrimAPI_MakeCone(axis(0, 0, 10), 4, 5, 1).Shape()
    pin = join(nose, cylinder(5, 11, 44))
    pin = join(pin, cylinder(7.5, 44, 50))
    pin = join(pin, cylinder(11, 50, 57))
    pin = join(pin, BRepPrimAPI_MakeCone(axis(0, 0, 57), 11, 10, 1).Shape())

    return {
        "base": base,
        "bridge": bridge,
        "sleeve": sleeve,
        "slide": slide,
        "pin": pin,
    }


def write_step(parts, filename):
    doc = TDocStd_Document(TCollection_ExtendedString("MDTV-XCAF"))
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    for name, shape in parts.items():
        bodies = list(geom.each(shape, TopAbs_SOLID))
        if len(bodies) != 1 or not BRepCheck_Analyzer(shape).IsValid():
            raise ValueError(f"Expected one valid solid for {name}")
        label = tool.AddShape(bodies[0], False)
        TDataStd_Name.Set_s(label, TCollection_ExtendedString(name))
    writer = STEPCAFControl_Writer()
    if not writer.Transfer(doc) or writer.Write(filename) != IFSelect_RetDone:
        raise RuntimeError("STEP export failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("build/demo"),
        help="Demo directory. Regenerates assembly.step, instances.json and section-plan.json.",
    )
    args = parser.parse_args()
    if args.out.resolve() == HERE:
        parser.error("Select an output directory separate from the source example")
    args.out.mkdir(parents=True, exist_ok=True)
    # Using a relative filename keeps Open Cascade independent of path encoding.
    os.chdir(args.out)
    parts = solids()
    write_step(parts, "assembly.step")
    rows = geom.catalog("assembly.step")
    aliases = {row["name"]: row for row in rows.values()}
    if len(rows) != len(parts) or aliases.keys() != parts.keys():
        raise RuntimeError("Lost or duplicate STEP names")
    Path("instances.json").write_text(
        json.dumps(aliases, indent=2) + "\n", encoding="utf-8"
    )
    shutil.copyfile(HERE / "section-plan.json", "section-plan.json")


if __name__ == "__main__":
    main()
