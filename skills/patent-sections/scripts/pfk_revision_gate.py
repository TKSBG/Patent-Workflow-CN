#!/usr/bin/env python3
"""Optional Route C check after reprojecting a complete set. No CAD automation."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from pathlib import Path


def demand(ok, why):
    if not ok:
        raise ValueError(why)


def unique(items):
    out = {}
    for key, value in items:
        demand(key not in out, f"重复键 {key}")
        out[key] = value
    return out


def words(x):
    return isinstance(x, str) and bool(x.strip())


def vector(x, n):
    return (
        isinstance(x, list)
        and len(x) == n
        and all(type(v) in (int, float) and math.isfinite(v) for v in x)
    )


def rect(a, b):
    return vector(a, 2 * b) and all(a[i] < a[i + b] for i in range(b))


def strings(a, path):
    demand(
        isinstance(a, list) and all(words(x) for x in a) and len(a) == len(set(a)),
        f"{path} 应为无重复的字符串数组",
    )
    return set(a)


def read(file):
    return json.loads(file.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def digest(file):
    h = hashlib.sha256()
    with file.open("rb") as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def tag_records(stream):
    """Stream ASCII DXF. Discard geometry and binary proxy payloads."""
    record = {}
    for raw in stream:
        code = int(raw)
        line = next(stream, None)
        demand(line is not None, "DXF 组码缺值")
        if code == 0:
            if record:
                yield record
            record = {0: line.strip().upper()}
        elif record and code in (2, 5, 6, 8, 70, 90):
            record.setdefault(code, line.strip())
    if record:
        yield record


def inventory(stream):
    layers, entities = {}, {}
    section = None
    end = False
    for rec in tag_records(stream):
        kind = rec[0]
        if kind == "SECTION":
            section = rec[2]
        elif kind == "ENDSEC":
            section = None
        elif kind == "EOF":
            end = True
        elif section == "TABLES" and kind == "LAYER":
            demand(rec[2] not in layers, "模板层重复")
            layers[rec[2]] = rec[6].upper()
        elif section == "ENTITIES" and 5 in rec:
            h = rec[5].upper()
            demand(h and h not in entities, "DXF 句柄缺失或重复")
            entities[h] = rec
        elif section == "ENTITIES" and kind == "ZWMBALLOON":
            raise ValueError("原生序号缺少句柄")
    demand(end and layers and entities, "回读 DXF 不完整，需完整 ASCII DXF")
    return layers, entities


def native(receipt, data, marks, layouts, planned):
    """Validate reopened DXF identity. Text and shape still require native readback."""
    layers, entities = data
    balloon = {h for h, rec in entities.items() if rec[0] == "ZWMBALLOON"}
    template = receipt["template"]
    demand(template["balloon"] in layers, "未找到机械序号层")
    tol = receipt["tolerance_mm"]
    demand(vector([tol], 1) and tol > 0, "回读公差应为正数")
    demand(
        type(receipt["layout_count"]) is int and receipt["layout_count"] == layouts,
        "DWG 回读布局数与附图页数不符",
    )
    demand(
        receipt["command"].casefold() in {"zwm_ballooninsert", "zwcad_mech_insert_balloon"},
        "缺少中望机械二级序号命令记录",
    )
    marks = marks.copy()
    seen = set()
    for row in receipt["balloons"]:
        h = row["handle"].upper()
        key = row["key"], str(row["ref"])
        demand(
            key in marks and h in balloon and h not in seen,
            f"{key} 对应原生序号不存在、重复或未登记",
        )
        seen.add(h)
        mark = marks.pop(key)
        demand(entities[h][8] == template["balloon"], f"{h} 序号图层错误")
        demand(row["text"] == key[1] and row["tip"] == mark["tip"], f"{h} 回读文字或端型不符")
        for field in ("target_mm", "knee_mm"):
            p, q = mark[field], row[field]
            demand(
                vector(p, 2) and vector(q, 2) and math.dist(p, q) <= tol, f"{h} 回读 {field} 不符"
            )
    demand(seen and seen == balloon and not marks, "原生序号与计划未能一一对应")
    declared = receipt["lines"]
    demand(sorted(row["role"] for row in declared) == sorted(planned), "辅助线与预期不符")
    used = set()
    for line in declared:
        h = line["handle"].upper()
        role = line["role"]
        demand(
            role in ("axis", "zone") and h not in used and h in entities, f"{h} 模板辅助线身份有误"
        )
        used.add(h)
        r = entities[h]
        layer, pattern = template[role]
        demand(
            r.get(8) == layer
            and layers.get(layer) == pattern.upper()
            and pattern.upper() not in ("CONTINUOUS", "BYLAYER", "BYBLOCK")
            and r.get(6, "BYLAYER").upper() == "BYLAYER",
            f"{h} 图层或随层线型错误",
        )
        demand(r[0] in ("LINE", "CIRCLE", "ELLIPSE", "LWPOLYLINE"), f"{h} 不支持此辅助线类型")
        if r[0] == "LWPOLYLINE":
            flags = int(r.get(70, "0"))
            demand(int(r[90]) >= 2 and flags & 128, f"{h} 应沿整条多段线生成线型")
            if role == "zone":
                demand(flags & 1, f"{h} 区域框未闭合")
        elif role == "zone":
            demand(r[0] == "CIRCLE", f"{h} 请用闭合多段线或圆作区域框")
    demand(
        used
        == {
            h for h, r in entities.items() if r.get(8) in {template["axis"][0], template["zone"][0]}
        },
        "辅助线图层含未核验图元",
    )
    return {"balloons": len(seen), "template_lines": len(used)}


def review(cfg, plan, checks, coverage, links=None):
    demand(cfg["mode"] in ("geometry", "zwcad-mechanical"), "必须明确审查模式")
    demand(checks["issues"] == [], "原渲染报告仍有问题")
    demand(plan["audit_leaders"] is True, "未启用射线核验")
    views = cfg["views"]
    want = set(views)
    figs = unique((r["number"], r) for r in plan["figures"])
    got = unique((r["figure"], r) for r in checks["figures"])
    cov = unique((m["key"], m) for m in coverage["views"])
    by_number = unique((v["figure"], k) for k, v in views.items())
    demand(
        want and want == set(cov) and set(figs) == set(got) == set(by_number),
        "计划、渲染和覆盖表的图号不完整或不一致，不能用局部试图通过",
    )
    if links is not None:
        for v in links["views"]:
            demand(v["key"] in want, "母图索引含未知视图")
            n = v.get("number", v.get("fig"))
            if n is not None:
                demand(
                    str(n).removeprefix("图") == str(views[v["key"]]["figure"]), "母图索引图号不符"
                )
    changed = strings(cfg["changed"], "changed")
    affected, marked, covered, motions = [], {}, set(), set()
    pages, roles = {}, cfg["roles"]
    demand(roles and coverage["required"], "缺少独立角色表或全册必标清单")
    demand(0 < cfg["single_page_min_mm"] <= 297, "需给出单图占高复核阈值")
    for key, v in views.items():
        num = v["figure"]
        a, b, c = figs[num], got[num], cov[key]
        ids = strings(a["ids"], key)
        demand(
            words(c["purpose"])
            and c["kind"] in ("assembly", "section", "cutaway", "principle", "motion", "other"),
            f"{key} 缺表达目的或视图类型",
        )
        demand(ids, f"{key} 未登记消隐实体")
        scope = ids | strings(v.get("previous_ids", []), key)
        if scope & changed:
            affected.append(key)
            covered |= scope & changed
        page = b["page"]
        demand(
            type(page) is int and page > 0 and page == a.get("page", num), f"{key} 页码与计划不一致"
        )
        box = b["bbox_mm"]
        demand(rect(box, 2), f"{key} 缺少有效图形范围")
        for other, old in pages.setdefault(page, []):
            demand(
                any(box[i] >= old[i + 2] or old[i] >= box[i + 2] for i in (0, 1)),
                f"{other} 与 {key} 包围框重叠，核实合页布局",
            )
        pages[page].append((key, box))
        hits = unique((str(hit["num"]), hit) for hit in b["surface_hits"])
        anchors = unique((str(row[0]), row[1:]) for row in b.get("anchors_mm", []))
        refs = unique((str(m["ref"]), m) for m in c["marks"])
        demand(
            c["expected"] and set(map(str, c["expected"])) <= set(refs),
            f"{key} 本图缺少应标清单或漏标",
        )
        demand(
            set(hits) == {str(x[0]) for x in a.get("leaders", [])} <= set(refs),
            f"{key} 渲染引线与首碰报告或回读清单不一致",
        )
        arrows = list(map(str, a.get("group_arrows", [])))
        demand(len(arrows) == len(set(arrows)), f"{key} 重复的模块箭头")
        demand(not arrows or "tip_types" in b, f"{key} 缺模块箭头回读，请重新渲染")
        if "tip_types" in b:
            tips = b["tip_types"]
            demand(
                isinstance(tips, dict)
                and set(tips) == set(hits) == set(anchors) == set(refs)
                and set(tips.values()) <= {"dot", "arrow"}
                and {n for n, t in tips.items() if t == "arrow"} == set(arrows)
                and all(vector(point, 2) for point in anchors.values()),
                f"{key} 计划箭头、渲染端型或端点清单不符",
            )
            for n, tip in tips.items():
                # CAD may replace the end symbol. native() still verifies every final tip.
                demand(
                    cfg["mode"] == "zwcad-mechanical" or refs[n]["tip"] == tip,
                    f"{key}/{n} 端型与渲染不符",
                )
                hit = hits[n]
                demand(
                    hit.get("ok") is True
                    and not hit.get("ambiguous")
                    and hit["body"] == hit["expected"] == a["expect"][n]
                    and hit["body"] in ids,
                    f"{key}/{n} 代表点未命中指定实体",
                )
        for m in c["marks"]:
            ref = str(m["ref"])
            role = roles[ref]
            demand(
                role in ("part", "module", "feature") and m["role"] == role,
                f"{key}/{ref} 角色与独立标号表不符",
            )
            demand((key, ref) not in marked, f"{key}/{ref} 重复标记")
            marked[key, ref] = m
            expected = m["expected_body"]
            demand(words(expected) and m["hit_body"] == expected, f"{key}/{ref} 首碰目标不符")
            if m["tip"] == "dot":
                demand(
                    vector([m["clear"], m["area"]], 2) and min(m["clear"], m["area"]) > 0,
                    f"{key}/{ref} 实心点仅露线或可见面无效",
                )
            if role == "part":
                if cfg["mode"] == "zwcad-mechanical":
                    point = anchors.get(ref)
                    demand(
                        vector(point, 2)
                        and vector(m["target_mm"], 2)
                        and math.dist(point, m["target_mm"]) <= 1e-5,
                        f"{key}/{ref} 点位变更后应重新执行射线检查",
                    )
                hit = hits.get(ref, {})
                demand(
                    m["tip"] == "dot"
                    and expected in ids
                    and hit.get("ok") is True
                    and not hit.get("ambiguous")
                    and a["expect"][ref] == expected
                    and hit["body"] == hit["expected"] == expected,
                    f"{key}/{ref} 未取得实体首碰证据",
                )
            elif role == "module":
                demand(
                    m["tip"] == "arrow" and vector([m["clear"]], 1) and m["clear"] > 0,
                    f"{key}/{ref} 需用外部短箭头指向模块",
                )
            else:
                demand(m["tip"] in ("dot", "arrow"), f"{key}/{ref} 特征端型不明确")
        if "remove_box" in a or c["kind"] in ("section", "cutaway"):
            window, cut = v["allowed_box"], a["remove_box"]
            demand(
                rect(window, 3)
                and rect(cut, 3)
                and all(window[i] <= cut[i] < cut[i + 3] <= window[i + 3] for i in range(3)),
                f"{key} 剖切越出允许区域",
            )
            cuts = b["cut_volume_mm3_before_after"]
            demand(
                cuts
                and set(cuts) == set(v["residual_solids"]) == set(v["expected_cut"])
                and set(cuts) <= ids
                and set(cuts) <= set(a.get("cut_ids", ids)),
                f"{key} 实际切中实例和预期不一致",
            )
            for k, volumes in cuts.items():
                demand(
                    vector(volumes, 2)
                    and 0 < volumes[1] < volumes[0]
                    and type(v["residual_solids"][k]) is int
                    and v["residual_solids"][k] == v["expected_cut"][k] > 0,
                    f"{key}/{k} 未切开、整件切除或残余体数量有误",
                )
            demand(b["new_faces"] > 0, f"{key} 无新切面")
        if "detail" in a or "remove_box" in a or c["kind"] == "cutaway":
            if v.get("index") == "obvious":
                demand(words(v["reason"]), f"{key} 自明剖视应记录判断依据")
            else:
                records = {r["key"]: r for r in links["views"]} if links else {}
                demand(
                    v["index"] == "linked"
                    and links
                    and any(
                        r["child"] == key
                        and r["code"] in records[key]["details"]
                        and r["code"] in records[r["parent"]]["sources"]
                        for r in links["links"]
                    ),
                    f"{key} 缺母图回查或明确的免标依据",
                )
        if c["kind"] == "motion":
            motions.add(key)

    demand(set(map(str, coverage["required"])) <= {n for _, n in marked}, "全册缺少必标对象")
    omitted = cfg.get("outside", {})
    demand(
        changed - covered == set(omitted) and all(words(s) for s in omitted.values()),
        "有变更实例未查明关联视图，或排除理由已过期",
    )
    stages = set()
    for series in cfg["sequences"]:
        seq = series["keys"]
        demand(
            len(seq) >= 2 and len(set(seq)) == len(seq) and set(seq) <= motions,
            "动作组至少应有两张不同的已登记动作图",
        )
        fixed, moving = series["fixed"], series["moving"]
        demand(fixed != moving, "固定基准和运动件不能相同")
        previous, labels, camera = None, set(), None
        for k in seq:
            a = figs[views[k]["figure"]]
            b = got[views[k]["figure"]]
            label = views[k]["state"]
            demand(words(label) and label not in labels, f"{k} 状态缺失或重复")
            labels.add(label)
            stages.add(k)
            view = (a["view"], a.get("right"), b["scale"])
            if camera is None:
                camera = view
            demand(
                camera == view and vector(a["view"], 3) and b["scale"] > 0,
                f"{k} 对照图视向或比例改变",
            )
            demand({fixed, moving} <= set(a["ids"]), f"{k} 缺固定基准或运动件")
            moves = a.get("move", {})
            pos = moves.get(moving, [0, 0, 0])
            demand(
                moves.get(fixed, [0, 0, 0]) == [0, 0, 0] and vector(pos, 3) and pos != previous,
                f"{k} 基准移动或相邻位姿未改变",
            )
            previous = pos
    demand(stages == motions, "有动作图未纳入时序核对")
    demand(set(pages) == set(range(1, len(pages) + 1)), "附图页码不连续")
    demand(set(checks["ink_bounds_mm"]) == {str(p) for p in pages}, "回读墨迹页码不符")
    reviewed, threshold = [], cfg["single_page_min_mm"]
    demand(vector([threshold], 1) and threshold > 0, "需给单图页占高复核阈值")
    for page, items in pages.items():
        ink = checks["ink_bounds_mm"][str(page)]
        demand(rect(ink, 2), "缺少墨迹范围")
        if len(items) == 1 and ink[3] - ink[1] < threshold:
            key = items[0][0]
            demand(words(views[key].get("keep_page")), f"{key} 建议合页或记录保留单页理由")
            reviewed.append(key)
    return {
        "views": len(views),
        "affected": sorted(affected),
        "pages": len(pages),
        "marks": len(marked),
        "motions": len(motions),
        "kept_singles": reviewed,
    }, marked


def audit(file):
    cfg = read(file)
    root = file.parent
    plan_file, report_file = root / cfg["plan"], root / cfg["checks"]
    plan, checks = read(plan_file), read(report_file)
    coverage = read(root / cfg["coverage"])
    demand(digest(plan_file) == checks["plan_sha256"], "计划已过期，需重新投影")
    demand(
        digest(plan_file.parent / plan["step"]) == checks["source_sha256"], "模型已变更，需重新投影"
    )
    if cfg.get("legacy_checks") is not True:
        demand(
            "partial" in checks and "audit_leaders" in checks and "catalog_sha256" in checks,
            "未核实报告版本、实例目录或审查选项",
        )
    if "catalog_sha256" in checks:
        demand(
            digest(plan_file.parent / plan["catalog"]) == checks["catalog_sha256"], "实例目录已变更"
        )
    demand(
        checks.get("partial", False) is False and checks.get("audit_leaders", True) is True,
        "请无缓存全量渲染并开启引线检查",
    )
    if cfg.get("book_images", False) or "book_images" in checks:
        images = checks["book_images"]
        demand(len(images) == len(plan["figures"]), "插图数不匹配")
        demand(
            set(images) == {f"book/fig_{v['number']:02d}.png" for v in plan["figures"]},
            "插图未按图号一一对应",
        )
        for name, sha in images.items():
            demand(digest(report_file.parent / name) == sha, "插图已过期 " + name)
    links = read(root / cfg["links"]) if "links" in cfg else None
    result, marks = review(cfg, plan, checks, coverage, links)
    if cfg["mode"] == "zwcad-mechanical":
        src = root / cfg["native"]
        receipt = read(src)
        dwg, dxf = (src.parent / receipt[k] for k in ("dwg", "dxf"))
        with dwg.open("rb") as f:
            demand(f.read(6).startswith(b"AC10"), "需要原 DWG")
        demand(
            receipt["reopened"] is True
            and digest(dwg) == receipt["dwg_sha256"]
            and digest(dxf) == receipt["dxf_sha256"],
            "重开凭据与交付文件不符",
        )
        with dxf.open(encoding=receipt.get("encoding", "utf-8-sig")) as stream:
            result["native"] = native(
                receipt, inventory(stream), marks, result["pages"], cfg["line_roles"]
            )
    else:
        demand("native" not in cfg, "含中望回读数据时请显式启用机械模式")
        result["native"] = "not_requested"
    return {
        "ok": True,
        "scope": cfg["mode"],
        "summary": result,
        "legacy_checks": cfg.get("legacy_checks") is True,
    }


def prepare(path, plan_path, checks):
    """Collect identifiers. Leave independent judgments and measurements blank."""
    dest = path.parent
    cover = dest / "coverage.json"
    demand(
        not path.exists() and not cover.exists() and path.resolve() != cover.resolve(),
        "需要两个未占用的独立清单文件名",
    )
    plan = read(plan_path)
    cv = dict(required=[], views=[])
    payload = dict(
        mode=None,
        plan=Path(os.path.relpath(plan_path, dest)).as_posix(),
        checks=Path(os.path.relpath(checks, dest)).as_posix(),
        coverage=cover.name,
        changed=None,
        roles={ref: None for ref in plan["parts"]},
        single_page_min_mm=None,
        views={},
        sequences=[],
    )
    for v in plan["figures"]:
        key = f"F{v['number']:02d}"
        row = {"figure": v["number"]}
        if "remove_box" in v:
            row.update(allowed_box=None, expected_cut={}, residual_solids={})
        if "detail" in v or "remove_box" in v:
            row.update(index=None)
        payload["views"][key] = row
        cv["views"].append(
            dict(
                key=key,
                purpose=None,
                kind=None,
                expected=[],
                marks=[
                    dict(
                        ref=x[0],
                        role=None,
                        tip=None,
                        expected_body=v["expect"][str(x[0])],
                        hit_body=None,
                        clear=None,
                        area=None,
                    )
                    for x in v.get("leaders", [])
                ],
            )
        )
    for f, content in ((path, payload), (cover, cv)):
        with f.open("x", encoding="utf-8") as stream:
            print(json.dumps(content, ensure_ascii=False, indent=2), file=stream)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision", type=Path, help="revision.json")
    parser.add_argument(
        "--init", type=Path, metavar="PLAN", help="create incomplete revision and coverage forms"
    )
    parser.add_argument("--checks", type=Path, help="render report path for --init")
    parser.add_argument("--out", type=Path, help="write a new JSON report")
    args = parser.parse_args()
    if args.init and args.out or args.checks and not args.init:
        parser.error("--init and --checks create forms, --out is for review only")
    try:
        if args.init:
            prepare(
                args.revision, args.init, args.checks or args.init.parent / "plates/checks.json"
            )
            print('{"status":"incomplete_forms_created"}')
            return 0
        result = audit(args.revision)
    except (
        OSError,
        ValueError,
        LookupError,
        TypeError,
        AttributeError,
        OverflowError,
        RecursionError,
    ) as exc:
        result = {"ok": False, "error": str(exc)}
    raw = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2)
    if args.out:
        try:
            with args.out.open("x", encoding="utf-8") as stream:
                print(raw, file=stream)
        except OSError as exc:
            print(exc, file=sys.stderr)
            return 2
    print(raw)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
