"""Solid-aware section views. All source and view coordinates in mm, orthographic."""

import math
from functools import lru_cache
import numpy as np
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_EDGE, TopAbs_SOLID, TopAbs_FACE
from OCP.TopoDS import TopoDS, TopoDS_Compound
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Lin, gp_Trsf, gp_Vec
from OCP.TopLoc import TopLoc_Location
from OCP.BRepBndLib import BRepBndLib
from OCP.Bnd import Bnd_Box
from OCP.BRep import BRep_Builder
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
from OCP.HLRAlgo import HLRAlgo_Projector
from OCP.GCPnts import GCPnts_QuasiUniformDeflection
from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector


def each(s, kind):
    it = TopExp_Explorer(s, kind)
    while it.More():
        yield it.Current()
        it.Next()


def box(s):
    b = Bnd_Box()
    BRepBndLib.AddOptimal_s(s, b, False, False)
    return [round(x, 6) for x in b.Get()]


def mass(s):
    g = GProp_GProps()
    BRepGProp.VolumeProperties_s(s, g)
    return g.Mass()


@lru_cache(2)
def read_step(filename):
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.XCAFDoc import XCAFDoc_DocumentTool
    from OCP.TDocStd import TDocStd_Document
    from OCP.TDF import TDF_LabelSequence, TDF_Label
    from OCP.TDataStd import TDataStd_Name
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.IFSelect import IFSelect_RetDone

    doc = TDocStd_Document(TCollection_ExtendedString("MDTV-XCAF"))
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    rd = STEPCAFControl_Reader()
    if rd.ReadFile(str(filename)) != IFSelect_RetDone or not rd.Transfer(doc):
        raise ValueError("Cannot read STEP " + str(filename))
    out = []

    def walk(l, loc):
        ref = TDF_Label()
        if st.GetReferredShape_s(l, ref):
            loc = loc.Multiplied(st.GetLocation_s(l))
            l = ref
        if st.IsAssembly_s(l):
            ch = TDF_LabelSequence()
            st.GetComponents_s(l, ch, False)
            for i in range(1, ch.Length() + 1):
                walk(ch.Value(i), loc)
        else:
            a = TDataStd_Name()
            name = (
                a.Get().ToExtString() if l.FindAttribute(TDataStd_Name.GetID_s(), a) else "unnamed"
            )
            for s in each(st.GetShape_s(l).Moved(loc), TopAbs_SOLID):
                out.append((name, s))

    seq = TDF_LabelSequence()
    st.GetFreeShapes(seq)
    for i in range(1, seq.Length() + 1):
        walk(seq.Value(i), TopLoc_Location())
    if not out:
        raise ValueError("STEP contains no solids")
    print("STEP:", len(out), "solids", flush=True)
    return out


def catalog(filename):
    return {
        str(i): dict(index=i, name=n, bbox=box(s))
        for i, (n, s) in enumerate(read_step(filename), 1)
    }


def unit(v):
    a = np.asarray(v, dtype=float)
    if not np.isfinite(a).all() or np.linalg.norm(a) < 1e-9:
        raise ValueError("Invalid view")
    return a / np.linalg.norm(a)


def project(shape, n, u, defl):
    p = HLRBRep_Algo()
    p.Add(shape)
    p.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*n), gp_Dir(*u))))
    p.Update()
    p.Hide()
    h = HLRBRep_HLRToShape(p)
    lines = []
    seen = set()
    for comp in (h.VCompound(), h.OutLineVCompound()):
        if comp.IsNull():
            continue
        for e in each(comp, TopAbs_EDGE):
            crv = BRepAdaptor_Curve(TopoDS.Edge_s(e))
            pts = GCPnts_QuasiUniformDeflection(crv, defl)
            if pts.IsDone() and pts.NbPoints() >= 2:
                a = [pts.Value(i) for i in range(1, pts.NbPoints() + 1)]
            else:
                a = [crv.Value(crv.FirstParameter()), crv.Value(crv.LastParameter())]
            z = tuple((round(t.X(), 6), round(t.Y(), 6)) for t in a)
            if len(z) == 2 and math.dist(*z) < 1e-5:
                continue
            key = min(z, z[::-1])
            if key not in seen:
                seen.add(key)
                lines.append(z)
    if not lines:
        raise ValueError("Empty HLR projection")
    return lines


def assemble(rows, cfg, by_id=None):
    b = BRep_Builder()
    c = TopoDS_Compound()
    b.MakeCompound(c)
    tags = {}
    report = {}
    bounds = cfg.get("remove_box")
    if bounds:
        a, d = np.array(bounds[:3]), np.array(bounds[3:])
        if not (a < d).all():
            raise ValueError("Invalid cutter")
        cutter = BRepPrimAPI_MakeBox(gp_Pnt(*a), gp_Pnt(*d)).Shape()
    ids = cfg["ids"]
    if len(set(ids)) != len(ids) or not set(cfg.get("cut_ids", [])).issubset(ids):
        raise ValueError("Invalid id selection")
    for k in ids:
        s = rows[k]
        if k in cfg.get("move", {}):
            tr = gp_Trsf()
            tr.SetTranslation(gp_Vec(*cfg["move"][k]))
            s = s.Moved(TopLoc_Location(tr))
        if bounds and k in cfg.get("cut_ids", ids):
            bb = box(s)
            if np.all(bb[:3] < d - 1e-6) and np.all(bb[3:] > a + 1e-6):
                op = BRepAlgoAPI_Cut(s, cutter)
                if not op.IsDone():
                    raise ValueError("Cut failed " + k)
                t = op.Shape()
                if not BRepCheck_Analyzer(t).IsValid():
                    raise ValueError("Invalid section " + k)
                m0, m1 = mass(s), mass(t)
                if m0 <= 0 or m1 > m0 + 1e-5:
                    raise ValueError("Check mass " + k)
                if m0 - m1 > 1e-6:
                    # Only faces created from the tool (not coincident original faces).
                    fs = [f for f in each(t, TopAbs_FACE)]
                    for side in each(cutter, TopAbs_FACE):
                        for mod in op.Modified(side):
                            for f in fs:
                                if f.IsSame(mod):
                                    tags[hash(f)] = (f, k)
                    report[k] = [round(m0, 5), round(m1, 5)]
                    if m1 < 1e-7:
                        continue
                    s = t
        if by_id is not None:
            by_id[k] = s
        b.Add(c, s)
    if bounds and not tags:
        raise ValueError("No new cut faces. Verify cutter and assembly units.")
    return c, tags, report


def clipped(lines, circle):
    if not circle:
        return lines
    cx, cy, r = circle
    if r <= 0:
        raise ValueError("Invalid detail radius")
    out = []
    for line in lines:
        z = []
        for (x, y), (X, Y) in zip(line, line[1:]):
            dx = X - x
            dy = Y - y
            a = dx * dx + dy * dy
            if a < 1e-16:
                continue
            b = (x - cx) * dx + (y - cy) * dy
            d = b * b - a * ((x - cx) ** 2 + (y - cy) ** 2 - r * r)
            if d <= 0:
                continue
            s = max(0, (-b - math.sqrt(d)) / a)
            t = min(1, (-b + math.sqrt(d)) / a)
            if t - s < 1e-9:
                continue
            l = (x + s * dx, y + s * dy)
            h = (x + t * dx, y + t * dy)
            if z and math.dist(z[-1], l) > 1e-6:
                out.append(z)
                z = []
            if not z:
                z = [l]
            z.append(h)
        if len(z) > 1:
            out.append(z)
    return out


def hatches(c, tags, lines, u, v, n, sc, cfg):
    # Split hatch lines at every projected boundary. Only the nearest BREP face
    # at the midpoint of a visible interval can contribute a hatch stroke.
    occ = IntCurvesFace_ShapeIntersector()
    occ.Load(c, 1e-6)
    depth = 20 + 2 * max(map(abs, box(c))) * math.sqrt(3)
    seg = np.array([(a, b) for l in lines for a, b in zip(l, l[1:])])
    stats = {}
    out = []
    signs = cfg.get("hatch", {})
    delta = cfg.get("pitch", 2.3) / sc
    if delta <= 0:
        raise ValueError("Invalid hatch pitch")
    for sign in sorted({signs.get(part, 1) for f, part in tags.values()}):
        if not sign:
            continue
        q = unit([1, sign])
        w = unit([-sign, 1])
        z = seg @ w
        al = seg @ q
        for k in range(math.ceil(z.min() / delta), math.ceil(z.max() / delta)):
            y = (k + 0.273) * delta
            mask = (z[:, 0] > y) != (z[:, 1] > y)
            r = z[mask]
            h = al[mask]
            xs = np.unique(
                np.round(h[:, 0] + (h[:, 1] - h[:, 0]) * (y - r[:, 0]) / (r[:, 1] - r[:, 0]), 7)
            )
            for lo, hi in zip(xs, xs[1:]):
                if (hi - lo) * sc < 0.16:
                    continue
                x1, y1 = q * ((lo + hi) * 0.5) + w * y
                p = u * x1 + v * y1 + depth * n
                occ.PerformNearest(gp_Lin(gp_Pnt(*p), gp_Dir(*(-n))), 0, 2 * depth)
                if not occ.IsDone() or not occ.NbPnt():
                    continue
                f = occ.Face(1)
                tag = tags.get(hash(f))
                if tag is None or not tag[0].IsSame(f):
                    continue
                part = tag[1]
                if signs.get(part, 1) != sign:
                    continue
                stats[part] = stats.get(part, 0) + 1
                out.append([(q * lo + w * y).tolist(), (q * hi + w * y).tolist()])
    return out, stats


def generate(rows, cfg):
    n = unit(cfg["view"])
    u = unit(cfg.get("right", np.cross([0, 0, 1], n)))
    if abs(np.dot(n, u)) > 1e-6:
        raise ValueError("Right must be perpendicular to view")
    v = np.cross(n, u)
    c, tags, report = assemble(rows, cfg)
    lines = project(c, n, u, cfg.get("deflection", 0.005))
    crop = cfg.get("detail")
    visible = clipped(lines, crop)
    if not visible:
        raise ValueError("Empty detail")
    xy = np.array([point for line in visible for point in line])
    low, high = xy.min(0), xy.max(0)
    if crop:
        low = np.array(crop[:2]) - crop[2]
        high = low + 2 * crop[2]
    size = np.array(cfg.get("size", [136, 204]))
    if (high <= low).any():
        raise ValueError("Projection must have nonzero width and height")
    sc = float(min(size / (high - low)))
    hatch, stats = hatches(c, tags, lines, u, v, n, sc, cfg) if tags else ([], {})
    hatch = clipped(hatch, crop)
    if tags and not hatch and not cfg.get("allow_unhatched"):
        raise ValueError("No visible section hatching")
    return dict(
        lines=visible,
        hatch=hatch,
        scale=sc,
        mid=((low + high) / 2).tolist(),
        ext=((high - low) * sc).tolist(),
        right=u.tolist(),
        up=v.tolist(),
        cuts=report,
        cut_faces=len(tags),
        visible_hatch_parts=stats,
    )


def audit_anchors(rows, cfg, d):
    visible = {}
    c, _, _ = assemble(rows, cfg, visible)
    u = np.array(d["right"])
    v = np.array(d["up"])
    n = np.cross(u, v)
    depth = 20 + 2 * max(map(abs, box(c))) * math.sqrt(3)
    hits = []
    candidates = {}
    # Conservative screen bounds of every occurrence before the exact intersection.
    from itertools import product

    for k, s in visible.items():
        b = box(s)
        corners = np.array(list(product(*zip(b[:3], b[3:]))))
        ax = corners @ u
        ay = corners @ v
        candidates[k] = (ax.min(), ax.max(), ay.min(), ay.max())
    inter = {}
    for l in cfg.get("leaders", []):
        pt = l[3]
        x, y = (np.dot(u, pt), np.dot(v, pt)) if len(pt) == 3 else pt
        ray = gp_Lin(gp_Pnt(*(x * u + y * v + depth * n)), gp_Dir(*(-n)))
        t = []
        for k, (xmin, xmax, ymin, ymax) in candidates.items():
            if x < xmin - 1e-5 or x > xmax + 1e-5 or y < ymin - 1e-5 or y > ymax + 1e-5:
                continue
            if k not in inter:
                caster = IntCurvesFace_ShapeIntersector()
                caster.Load(visible[k], 1e-6)
                inter[k] = caster
            caster = inter[k]
            caster.Perform(ray, 0, depth * 2)
            if caster.IsDone() and caster.NbPnt() > 0:
                t.append((caster.WParameter(1), k, [round(z, 6) for z in caster.Pnt(1).Coord()]))
        t.sort()
        key = t[0][1] if t else None
        want = cfg.get("expect", {}).get(str(l[0]))
        # A contact edge can hit two solids at the same depth. Lexical sorting
        # of part IDs should not decide whether such an ambiguous anchor passes.
        ambiguous = [solid for depth_at_hit, solid, _ in t if depth_at_hit - t[0][0] <= 1e-6]
        hits.append(
            dict(
                num=l[0],
                body=key,
                expected=want,
                xyz=t[0][2] if t else None,
                ambiguous=ambiguous if len(ambiguous) > 1 else [],
                ok=len(ambiguous) == 1 and key == want,
            )
        )
    return hits
