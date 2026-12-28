"""Model and re-read four STEP states and catch a prohibited pin motion."""
import argparse
import hashlib
import json
import math
from itertools import combinations
from pathlib import Path

from OCP.Bnd import Bnd_Box
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.BRepPrimAPI import (BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone,
                            BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakePrism)
from OCP.GProp import GProp_GProps
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Vec
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPCAFControl import STEPCAFControl_Writer
from OCP.STEPControl import STEPControl_Reader
from OCP.TCollection import TCollection_ExtendedString as Text
from OCP.TDataStd import TDataStd_Name
from OCP.TDocStd import TDocStd_Document
from OCP.TopAbs import TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.XCAFDoc import XCAFDoc_DocumentTool

from audit_assembly import audit


def ensure(ok, message):
    if not ok:
        raise RuntimeError(message)


def solids(s):
    it = TopExp_Explorer(s, TopAbs_SOLID)
    while it.More():
        yield it.Current()
        it.Next()


def bounds(s):
    b = Bnd_Box()
    BRepBndLib.AddOptimal_s(s, b, False, False)
    return [round(v, 6) for v in b.Get()]


def volume(s):
    g = GProp_GProps()
    BRepGProp.VolumeProperties_s(s, g)
    return abs(g.Mass())


def op(kind, a, b):
    task = kind(a, b)
    ensure(task.IsDone(), 'boolean operation failed')
    return task.Shape()


def cut(a, b):
    return op(BRepAlgoAPI_Cut, a, b)


def join(a, b):
    return op(BRepAlgoAPI_Fuse, a, b)


def axis(x, y, z):
    return gp_Ax2(gp_Pnt(x, y, z), gp_Dir(0, 0, 1))


def cyl(x, y, r, z0, z1):
    return BRepPrimAPI_MakeCylinder(axis(x, y, z0), r, z1 - z0).Shape()


def block(x, y, z, w, d, h):
    return BRepPrimAPI_MakeBox(gp_Pnt(x-w/2, y-d/2, z), w, d, h).Shape()


def fastener(x, y):
    # Smooth envelope. Length under head 35 mm, socket across flats 4 mm.
    screw = join(cyl(x, y, 2.47, 1.5, 36.5), cyl(x, y, 4.25, 36.5, 41.5))
    polygon = BRepBuilderAPI_MakePolygon()
    for j in range(6):
        t, r = j * math.pi/3, 4/math.sqrt(3)
        polygon.Add(gp_Pnt(x+r*math.cos(t), y+r*math.sin(t), 39))
    polygon.Close()
    flat = BRepBuilderAPI_MakeFace(polygon.Wire()).Face()
    return cut(screw, BRepPrimAPI_MakePrism(flat, gp_Vec(0, 0, 3)).Shape())


def frame():
    base = block(0, 0, 0, 116, 68, 8)
    cap = cut(block(0, 0, 32, 42, 58, 10), cyl(0, 0, 8, 31, 43))
    parts = {}
    for side, y in [('front', -21), ('back', 21)]:
        rail = block(0, y, 8, 42, 15.6, 24)
        for i, x in enumerate((-14, 14)):
            base = cut(base, cyl(x, y, 2.5, 0.8, 9))
            rail = cut(rail, cyl(x, y, 2.8, 7, 33))
            cap = cut(cap, cyl(x, y, 2.8, 31, 43))
            cap = cut(cap, cyl(x, y, 4.6, 36.5, 43))
            parts[f'bolt_{side}_{i}'] = fastener(x, y)
        parts['rail_' + side] = rail
    sleeve = join(cyl(0, 0, 8, 29, 42), cyl(0, 0, 11, 42, 45))
    parts.update(base=base, cap=cap, sleeve=cut(sleeve, cyl(0, 0, 5.2, 28, 46)))
    return parts


def moving(pitch, x, z):
    slide = block(x, 0, 8, 132, 26, 10)
    for offset in (-pitch, 0, pitch):
        slide = cut(slide, cyl(x + offset, 0, 5.6, 7, 19))
    tip = BRepPrimAPI_MakeCone(axis(0, 0, z+11), 4, 5, 1).Shape()
    pin = join(tip, cyl(0, 0, 5, z+12, z+45))
    pin = join(pin, cyl(0, 0, 7.5, z+45, z+49))
    pin = join(pin, cyl(0, 0, 10, z+49, z+55))
    return dict(slide=slide, pin=pin)


def clashes(parts):
    hits = []
    boxes = {k: bounds(s) for k, s in parts.items()}
    for a, b in combinations(parts, 2):
        p, q = boxes[a], boxes[b]
        if any(min(p[i+3], q[i+3]) - max(p[i], q[i]) <= 1e-6 for i in range(3)):
            continue
        excess = volume(op(BRepAlgoAPI_Common, parts[a], parts[b]))
        if excess > 1e-6:
            hits.append(dict(pair=[a, b], volume_mm3=round(excess, 6)))
    return hits


def transfer(parts, file):
    doc = TDocStd_Document(Text('MDTV-XCAF'))
    tree = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    rows = []
    for name, shape in parts.items():
        pieces = list(solids(shape))
        ensure(len(pieces) == 1 and BRepCheck_Analyzer(shape).IsValid(), 'invalid ' + name)
        label = tree.AddShape(pieces[0], False)
        TDataStd_Name.Set_s(label, Text(name))
        rows.append(dict(id=name, bbox_mm=bounds(shape), volume_mm3=round(volume(shape), 6)))
    writer = STEPCAFControl_Writer()
    ensure(writer.Transfer(doc) and writer.Write(str(file)) == IFSelect_RetDone, 'STEP write')
    rd = STEPControl_Reader()
    ensure(rd.ReadFile(str(file)) == IFSelect_RetDone and rd.TransferRoots(), 'STEP read')
    back = list(solids(rd.OneShape()))
    evidence = dict(native=[v['bbox_mm'] for v in rows], imported=[bounds(s) for s in back], tolerance=0.001)
    check = audit(dict(units='mm', step=evidence))
    ensure(check['ok'], 'STEP bounds mismatch')
    ensure(all(BRepCheck_Analyzer(s).IsValid() for s in back), 'invalid reloaded solid')
    before, after = sorted(volume(s) for s in parts.values()), sorted(volume(s) for s in back)
    ensure(all(math.isclose(x, y, rel_tol=1e-6, abs_tol=1e-4)
               for x, y in zip(before, after)), 'STEP volume mismatch')
    return dict(file=file.name, sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
                parts=rows, reloaded=check['checked']['step'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('build/indexer'))
    parser.add_argument('--pitch', type=float, default=32, help='mm, 24..40')
    parser.add_argument('--lift', type=float, default=11, help='mm, >7 and <=15')
    a = parser.parse_args()
    if not (24 <= a.pitch <= 40 and 7 < a.lift <= 15):
        parser.error('require 24 <= pitch <= 40 and 7 < lift <= 15 mm')
    if a.out.exists():
        parser.error('use a new output directory')
    a.out.mkdir(parents=True)
    fixed = frame()
    log = dict(units='mm', pitch=a.pitch, lift=a.lift, states={})
    for label, pos, height in [('engaged', 0, 0), ('released', 0, a.lift),
                               ('transit', a.pitch/2, a.lift), ('relocked', a.pitch, 0)]:
        parts = {**fixed, **moving(a.pitch, pos, height)}
        hits = clashes(parts)
        ensure(not hits, f'{label} clashes {hits}')
        log['states'][label] = dict(x=pos, z_lift=height, tip_above_slide_mm=height-7,
                                    overlaps=hits, **transfer(parts, a.out/(label+'.step')))
    bad = clashes({**fixed, **moving(a.pitch, a.pitch/2, 0)})
    ensure(len(bad) == 1 and set(bad[0]['pair']) == {'slide', 'pin'}, 'negative control failed')
    log['blocked_move'] = bad
    (a.out/'report.json').write_text(json.dumps(log, indent=2)+'\n', encoding='utf-8')
    print('PASS: four independent STEP states. Blocked move:', bad)


if __name__ == '__main__':
    main()
