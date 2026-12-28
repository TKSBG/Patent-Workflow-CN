"""Audit declared assembly evidence. Python 3.9+, no CAD session or external packages."""
import argparse
import json
import math
import sys
from collections import defaultdict, deque
from decimal import Decimal, localcontext
from graphlib import CycleError, TopologicalSorter
from itertools import combinations
from pathlib import Path, PureWindowsPath


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def object_pairs(pairs):
    obj = dict(pairs)
    require(len(pairs) == len(obj), "JSON 键重复")
    return obj


def fields(obj, required, optional=""):
    require(isinstance(obj, dict), "应为对象")
    missing = set(required.split()) - obj.keys()
    extra = obj.keys() - set((required + " " + optional).split())
    require(not missing and not extra, f"缺少字段 {sorted(missing)}，未知字段 {sorted(extra)}")


def name(s):
    require(isinstance(s, str) and s and s == s.strip(), f"名称为空或含首尾空白 {s!r}")
    return s


def num(x, low=-math.inf):
    require(type(x) in (float, int, Decimal) and math.isfinite(x) and x >= low, "数值非法或越界")
    require(not x or float(x) != 0, "数值过小，超出可报告范围")
    return x


def dec(x):
    # Compare the decimal values a designer typed, without a hidden epsilon.
    return Decimal(str(x))


def items(seq, allow_empty=False):
    require(isinstance(seq, list) and (seq or allow_empty), "应为符合长度要求的数组")
    return seq


def names(seq, allow_empty=False):
    result = {name(s) for s in items(seq, allow_empty)}
    require(len(result) == len(seq), "名称重复")
    return result


def reachable(root, edges):
    seen = {root}
    pending = [root]
    while pending:
        for node in edges[pending.pop()]:
            if node not in seen:
                seen.add(node)
                pending.append(node)
    return seen


def holes(groups, issues):
    results = []
    part_ids = set()
    for g in items(groups):
        fields(g, "id min_web cuts")
        ident, limit = name(g["id"]), num(g["min_web"], 0)
        require(ident not in part_ids, f"重复孔组 {ident}")
        part_ids.add(ident)
        centers = {}
        sections = []
        for c in items(g["cuts"]):
            fields(c, "id x y diameter z0 z1")
            k = name(c["id"])
            xy = (dec(num(c["x"])), dec(num(c["y"])))
            require(centers.setdefault(k, xy) == xy, f"{ident}/{k} 同孔段不同轴")
            require(num(c["diameter"]) > 0 and num(c["z0"]) < num(c["z1"]), f"{ident}/{k} 尺寸错误")
            sections.append((k, dec(c["diameter"]) / 2, dec(c["z0"]), dec(c["z1"])))
        require(len(centers) >= 2, f"{ident} 至少需要两处独立孔")
        worst = {}
        for (i, a), (j, b) in combinations(enumerate(sections, 1), 2):
            if a[0] == b[0]:
                continue
            pair = tuple(sorted((a[0], b[0])))
            (x1, y1), (x2, y2) = centers[a[0]], centers[b[0]]
            side = ((x1 - x2)**2 + (y1 - y2)**2).sqrt() - a[1] - b[1]
            end = max(a[2], b[2]) - min(a[3], b[3])
            gap = (max(Decimal(0), side)**2 + max(Decimal(0), end)**2).sqrt()
            overlap = side < 0 and end < 0
            require(math.isfinite(float(gap)) and (gap == 0 or float(gap) > 0),
                    f"{ident} 计算结果超出可报告范围")
            candidate = (not overlap, gap, i, j)
            worst[pair] = min(candidate, worst.get(pair, candidate))
        for pair, (separate, gap, i, j) in sorted(worst.items()):
            results.append(dict(group=ident, pair=pair, cut_rows=[i, j], gap=float(gap), overlap=not separate))
            label = f"{ident} {pair[0]} / {pair[1]}"
            if not separate:
                issues.append(f"{label} 孔体相交")
            elif gap == 0 or gap < dec(limit):
                issues.append(f"{label} 净壁 {gap:.9g} mm，需要保持正值且不小于 {limit} mm")
    return results


def assembly(data, issues):
    fields(data, "root instances interfaces")
    nodes, root = names(data["instances"]), name(data["root"])
    require(root in nodes, "基准件未列入实例")
    relations, labels = [], set()
    for e in items(data["interfaces"], True):
        fields(e, "a b kind", "location retention mate_ok dof fixed_in_owner fixed_at_top state")
        a, b, kind = e["a"], e["b"], name(e["kind"])
        require(name(a) in nodes and name(b) in nodes and a != b, f"接口端点异常 {a} / {b}")
        tag = f"{a} → {b}"
        require(kind in ("fixed", "moving", "contact"), f"{tag} 未知关系 {kind}")
        for key in ("mate_ok", "fixed_in_owner", "fixed_at_top"):
            require(key not in e or type(e[key]) is bool, f"{tag} {key} 应为布尔值")
        if kind == "contact":
            name(e.get("state"))
            if e.get("mate_ok") is False:
                issues.append(f"{tag} 接触配合求解失败")
            continue  # Contact alone cannot establish a retained assembly path.
        state = name(e["state"]) if "state" in e else None
        if state is not None:
            labels.add(state)
        valid = True
        for key in ["location", "retention"] + (["dof"] if kind == "moving" else []):
            if not isinstance(e.get(key), str) or not e[key].strip():
                issues.append(f"{tag} 未说明 {key}")
                valid = False
        if e.get("mate_ok") is not True:
            issues.append(f"{tag} 配合求解失败或未回读")
            valid = False
        if kind == "moving" and e.get("fixed_in_owner") is not False:
            issues.append(f"{tag} 运动件在所属装配被固定或缺少本级固定状态")
            valid = False
        if valid:
            relations.append((state, a, b, kind))

    # Test each alternative state independently. An unlabelled joint is always active.
    disconnected = set()
    for state in sorted(labels) or [None]:
        edges, rigid, motion = defaultdict(set), defaultdict(set), []
        for active, a, b, kind in relations:
            if active is not None and active != state:
                continue
            edges[a].add(b)
            edges[b].add(a)
            if kind == "fixed":
                rigid[a].add(b)
                rigid[b].add(a)
            else:
                motion.append((a, b))
        group = {}
        for node in rigid:
            if node not in group:
                for peer in reachable(node, rigid):
                    group[peer] = node
        prefix = f"[{state}] " if state is not None else ""
        for a, b in motion:
            if a in group and group.get(b) == group[a]:
                issues.append(f"{prefix}{a} → {b} 同一固定链内声明相对运动")
        missing = nodes - reachable(root, edges)
        if missing:
            issues.append(f"{prefix}缺少已说明的保持路径 {sorted(missing)}")
            disconnected.update(missing)
    return dict(instances=len(nodes), without_path=sorted(disconnected), named_states=sorted(labels))


def states(data, issues):
    fields(data, "required check_interference observed")
    required = names(data["required"])
    checks = names(data["check_interference"], True)
    require(checks <= required, "必检干涉状态未列入 required")
    seen, checked = set(), set()
    for row in items(data["observed"], True):
        fields(row, "id rebuilt target actual tolerance", "collisions")
        sid = name(row["id"])
        require(sid in required and sid not in seen, f"未计划或重复的状态 {sid}")
        seen.add(sid)
        require(type(row["rebuilt"]) is bool, f"{sid} rebuilt 应为布尔值")
        if not row["rebuilt"]:
            issues.append(f"{sid} 重建失败")
        if abs(dec(num(row["actual"])) - dec(num(row["target"]))) > dec(num(row["tolerance"], 0)):
            issues.append(f"{sid} 回读位置超差")
        if "collisions" in row:
            count = row["collisions"]
            require(type(count) is int and count >= 0, f"{sid} 干涉数无效")
            checked.add(sid)
            if count:
                issues.append(f"{sid} 有 {count} 组未处置干涉")
    if required - seen:
        issues.append(f"缺少位置记录 {sorted(required - seen)}")
    if checks - checked:
        issues.append(f"缺少干涉记录 {sorted(checks - checked)}")
    return dict(observed=len(seen), checked=sorted(checked), unchecked=sorted(required - checked))


def package(data, issues, folder):
    fields(data, "main files links")
    files, main = names(data["files"]), name(data["main"])
    require(main in files, "总装未列入文件清单")
    for f in sorted(files):
        require(not PureWindowsPath(f).anchor and "\\" not in f and ":" not in f
                and not set(f.split("/")) & {"", ".", ".."}, f"需要包内规范相对路径 {f}")
        if folder:
            path = (folder / f).resolve()
            if not path.is_relative_to(folder) or not path.is_file() or not path.stat().st_size:
                issues.append(f"包内文件缺失、越界或为空 {f}")
    edges = defaultdict(set)
    for edge in items(data["links"], True):
        require(len(items(edge)) == 2, "每条依赖需要两个端点")
        a, b = map(name, edge)
        if a not in files or b not in files or a == b:
            issues.append(f"无效或外部引用 {a} → {b}")
        else:
            edges[a].add(b)
    try:
        tuple(TopologicalSorter(edges).static_order())
    except CycleError as exc:
        issues.append("存在循环依赖 " + " → ".join(reversed(exc.args[1])))
    missing = sorted(files - reachable(main, edges))
    if missing:
        issues.append(f"从总装无法到达 {missing}")
    return dict(files=len(files), manifest_only=folder is None, unreachable=missing)


def step(data, issues):
    fields(data, "native imported tolerance")
    tol = num(data["tolerance"], 0)
    src, dst = items(data["native"]), items(data["imported"], True)
    for box in src + dst:
        require(len(items(box)) == 6, "包围盒需要六个坐标")
        require(all(num(box[i]) < num(box[i + 3]) for i in range(3)), "包围盒上下界无效")
    tol = dec(tol)
    src, dst = ([[dec(v) for v in box] for box in batch] for batch in (src, dst))
    candidates = [[j for j, b in enumerate(dst) if all(abs(x-y) <= tol for x, y in zip(a, b))]
                  for a in src]
    # Augmenting paths avoid reusing the same imported body for two instances.
    owner = {}
    for start in range(len(src)):
        pending = deque([start])
        previous = {start: None}
        while pending:
            i = pending.popleft()
            free = next((j for j in candidates[i] if j not in owner), None)
            if free is not None:
                while True:
                    owner[free] = i
                    if i == start:
                        break
                    i, free = previous[i]
                break
            for j in candidates[i]:
                if owner[j] not in previous:
                    previous[owner[j]] = (i, j)
                    pending.append(owner[j])
    if len(owner) != len(src) or len(src) != len(dst):
        issues.append("STEP 实体与原生实体无法一一匹配")
    return dict(native=len(src), imported=len(dst), matched=len(owner),
                multiple_candidates=sum(len(row) > 1 for row in candidates),
                unmatched_native=sorted(set(range(len(src))) - set(owner.values())),
                unmatched_imported=sorted(set(range(len(dst))) - owner.keys()))


def audit(data, folder=None):
    fields(data, "units", "holes assembly states package step")
    require(data["units"] == "mm" and len(data) > 1, "使用 mm 并至少提供一个检查模块")
    require(folder is None or "package" in data, "--root 需提供 package 模块")
    issues, checked = [], {}
    with localcontext() as context:
        context.prec = 48
        for fn in (holes, assembly, states, step):
            if fn.__name__ in data:
                checked[fn.__name__] = fn(data[fn.__name__], issues)
    if "package" in data:
        checked["package"] = package(data["package"], issues, folder.resolve() if folder else None)
    return dict(ok=not issues, checked=checked, issues=issues)


def main():
    parser = argparse.ArgumentParser(description="核对装配证据表，仅检查提交的模块和记录。")
    parser.add_argument("input", type=Path)
    parser.add_argument("--root", type=Path, help="附加检查包内实际文件是否存在且非空")
    args = parser.parse_args()
    try:
        result = audit(json.loads(args.input.read_text(encoding="utf-8-sig"),
                                  parse_float=Decimal, object_pairs_hook=object_pairs), args.root)
        output = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False)
    except (ValueError, TypeError, OSError, ArithmeticError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(output)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())