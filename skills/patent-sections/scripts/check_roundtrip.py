"""Compare model-space content of two patent-sections DXFs in storage order."""

import argparse
import math
from numbers import Real
from pathlib import Path
import sys

import ezdxf
from ezdxf.math import Vec3


TOLERANCE = 1e-6
COMMON = (
    "layer linetype color true_color transparency lineweight ltscale invisible "
    "elevation thickness extrusion"
).split()
FIELDS = {
    "LWPOLYLINE": "count flags const_width".split(),
    "CIRCLE": "center radius".split(),
    "TEXT": (
        "text insert align_point style height width rotation oblique halign valign "
        "text_generation_flag"
    ).split(),
}
LAYER = "name color true_color linetype lineweight plot".split()
STYLE = "name font bigfont height width oblique flags generation_flags".split()


class Difference(ValueError):
    """The compared model-space fields differ."""


def check_value(location, left, right):
    if isinstance(left, (Vec3, tuple)) and isinstance(right, (Vec3, tuple)):
        if len(left) == len(right):
            for i, (a, b) in enumerate(zip(left, right)):
                check_value(f"{location}[{i}]", a, b)
            return
    elif isinstance(left, Real) and isinstance(right, Real):
        if math.isfinite(left) and math.isfinite(right) and abs(left - right) <= TOLERANCE:
            return
    elif left == right:
        return
    raise Difference(f"{location}: {left!r} != {right!r}")


def check_fields(label, left, right, fields):
    for key in fields:
        a = left.dxf.get_default(key)
        b = right.dxf.get_default(key)
        if key == "linetype":
            a, b = a.casefold(), b.casefold()
        check_value(f"{label}.{key}", a, b)


def supported(doc, label):
    entities = list(doc.modelspace())
    if not entities:
        raise ValueError(f"{label}: empty model space")
    for index, entity in enumerate(entities, 1):
        if entity.dxftype() not in FIELDS:
            raise ValueError(f"{label}: unsupported entity #{index} {entity.dxftype()}")
    return entities


def compare(source, reread):
    """Return the number of matching entities or raise at the first difference."""
    original = supported(source, "source")
    actual = supported(reread, "reread")
    if source.units != ezdxf.units.MM:
        raise ValueError("Expected a patent-sections source in millimetres")
    check_value("$INSUNITS", source.units, reread.units)
    check_value("entity count", len(original), len(actual))
    layers, styles = set(), set()
    for index, (a, b) in enumerate(zip(original, actual), 1):
        kind = a.dxftype()
        label = f"entity #{index} {kind}"
        check_value(f"entity #{index}.type", kind, b.dxftype())
        check_fields(label, a, b, COMMON + FIELDS[kind])
        layers.add(a.dxf.layer)
        if kind == "TEXT":
            styles.add(a.dxf.style)
        if kind == "LWPOLYLINE":
            # Each point contains x, y, start width, end width and bulge.
            for i, (p, q) in enumerate(zip(a.get_points("xyseb"), b.get_points("xyseb")), 1):
                check_value(f"{label}.vertex #{i}", p, q)

    for name in sorted(layers):
        a = source.layers.get(name)
        b = reread.layers.get(name)
        check_fields(f"layer {name}", a, b, LAYER)
        # Frozen, frozen in new viewports and locked. Ignore the referenced bit.
        check_value(f"layer {name}.flags", a.dxf.flags & 7, b.dxf.flags & 7)
    for name in sorted(styles):
        check_fields(f"style {name}", source.styles.get(name), reread.styles.get(name), STYLE)
    return len(original)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Original DXF in mm")
    parser.add_argument("reread", type=Path, help="DXF exported after reopening the DWG")
    args = parser.parse_args()
    try:
        if args.source.samefile(args.reread):
            raise ValueError("Provide two distinct DXF files")
        count = compare(ezdxf.readfile(args.source), ezdxf.readfile(args.reread))
    except Difference as exc:
        print(f"DIFFERENT: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError, ezdxf.DXFError) as exc:
        print(f"UNCHECKED: {exc}", file=sys.stderr)
        return 2
    print(f"MATCH: {count} ordered model-space entities. Paper space and DWG not inspected.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
