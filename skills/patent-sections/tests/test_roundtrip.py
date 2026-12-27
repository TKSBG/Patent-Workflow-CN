"""Compare only synthetic patent-sections entities. No CAD application needed."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    import ezdxf
except ModuleNotFoundError as exc:
    if exc.name != "ezdxf":
        raise
    ezdxf = None
else:
    from check_roundtrip import Difference, compare
    from ezdxf.enums import TextEntityAlignment


def drawing():
    doc = ezdxf.new("R2010", units=ezdxf.units.MM)
    doc.layers.add("F01_LEADER", color=7, lineweight=20)
    doc.styles.add("REF_ARIAL", font="arial.ttf")
    m = doc.modelspace()
    m.add_lwpolyline(
        [(10, 20, 1), (11, 20, 1)],
        format="xyb",
        close=True,
        dxfattribs={"const_width": 0.49, "layer": "F01_LEADER"},
    )
    m.add_text("1101", height=4, dxfattribs={"style": "REF_ARIAL"}).set_placement(
        (30, 40), align=TextEntityAlignment.MIDDLE_CENTER
    )
    m.add_circle((50, 60), 12)
    return doc


@unittest.skipUnless(ezdxf, "Install ezdxf to run DXF comparison tests")
class RoundtripTests(unittest.TestCase):
    def setUp(self):
        self.source, self.reread = drawing(), drawing()
        self.m = self.reread.modelspace()

    def test_identical_content_with_roundoff(self):
        self.m[2].dxf.radius += 1e-8
        self.assertEqual(compare(self.source, self.reread), 3)

    def test_changed_vertex_or_bulge(self):
        for vertex in [(10.01, 20, 0, 0, 1), (10, 20, 0, 0, -1)]:
            self.m[0][0] = vertex
            with self.assertRaisesRegex(Difference, "vertex #1"):
                compare(self.source, self.reread)

    def test_changed_text_and_alignment(self):
        self.m[1].dxf.text = "1201"
        with self.assertRaisesRegex(Difference, "TEXT.text"):
            compare(self.source, self.reread)
        self.m[1].dxf.text = "1101"
        self.m[1].dxf.align_point = (31, 40)
        with self.assertRaisesRegex(Difference, "align_point"):
            compare(self.source, self.reread)

    def test_layer_lineweight(self):
        self.reread.layers.get("F01_LEADER").dxf.lineweight = 35
        with self.assertRaisesRegex(Difference, "lineweight"):
            compare(self.source, self.reread)

    def test_text_font(self):
        self.reread.styles.get("REF_ARIAL").dxf.font = "other.ttf"
        with self.assertRaisesRegex(Difference, "font"):
            compare(self.source, self.reread)

    def test_changed_circle(self):
        self.m[2].dxf.radius -= 0.01
        with self.assertRaisesRegex(Difference, "radius"):
            compare(self.source, self.reread)

    def test_missing_entity(self):
        self.m.delete_entity(self.m[2])
        with self.assertRaisesRegex(Difference, "entity count"):
            compare(self.source, self.reread)

    def test_unsupported_type_on_both_sides(self):
        for doc in (self.source, self.reread):
            doc.modelspace().add_line((0, 0), (2, 2))
        with self.assertRaisesRegex(ValueError, "unsupported entity"):
            compare(self.source, self.reread)

    def test_units(self):
        self.reread.units = ezdxf.units.IN
        with self.assertRaisesRegex(Difference, "INSUNITS"):
            compare(self.source, self.reread)


if __name__ == "__main__":
    unittest.main()
