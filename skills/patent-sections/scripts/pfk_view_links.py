#!/usr/bin/env python3
"""核对本地路线 C 的母图、局部图和索引关系。只检查独立清单，不读取 CAD。"""
import argparse
import json
import math
import re
import sys
import unicodedata
from pathlib import Path


def check(test, message):
    if not test:
        raise ValueError(message)


def text(value, path):
    check(isinstance(value, str), path + " 必须为文字")
    return unicodedata.normalize("NFKC", value).strip()


def symbol(value, path):
    token = text(value, path)
    check(token and not any(c.isspace() for c in token), path + " 须为非空的单一代号")
    return token


def clean(value):
    return "".join(c for c in value.casefold() if c.isalnum())


def number(value, path):
    if type(value) is int:
        check(value > 0, path + " 必须为正整数")
        return str(value)
    label = text(value, path)
    match = re.fullmatch(r"图?\s*(\d+)\s*([A-Za-z]?)", label)
    check(match and int(match[1]) > 0, path + " 应为图号，例如 4、图4 或 4a")
    return str(int(match[1])) + match[2].lower()


def audit(data):
    check(isinstance(data, dict), "输入须为 JSON 对象")
    views = data.get("views")
    links = data.get("links")
    check(isinstance(views, list) and views, "views 须为非空数组")
    check(isinstance(links, list), "links 须为数组")
    errors = []
    registry, figures, owners = {}, {}, {}
    declarations = {"sources": set(), "details": set()}
    used = {"sources": set(), "details": set()}
    locations, relations, descriptions = {}, set(), {}

    def issue(code, path, message):
        errors.append(dict(code=code, path=path, message=message))

    def annotations(row, path):
        result = {}
        for field in ("direction", "state"):
            if field in row:
                value = text(row[field], path + "." + field)
                if not clean(value):
                    issue("empty_" + field, path, field + " 不得留空")
                result[field] = value
        return result

    for index, view in enumerate(views):
        path = f"views[{index}]"
        check(isinstance(view, dict), path + " 须为对象")
        key = symbol(view.get("key"), path + ".key")
        if key in registry:
            issue("duplicate_view", path, f"图键 {key} 重复，同图邻接放大应合并登记")
        registry[key] = annotations(view, path)
        if "number" in view or "fig" in view:
            val = number(view.get("number", view.get("fig")), path + ".number")
            if "fig" in view and number(view["fig"], path + ".fig") != val:
                issue("conflicting_number", path, f"{key} 的两个图号字段矛盾")
            if val in figures:
                issue("duplicate_number", path, f"图{val} 同时登记给 {figures[val]} 和 {key}")
            figures[val] = key
        for role in declarations:
            items = view.get(role, [])
            check(isinstance(items, list), path + "." + role + " 须为数组")
            for j, item in enumerate(items):
                where = f"{path}.{role}[{j}]"
                code = symbol(item, where)
                pair = key, code
                if pair in declarations[role]:
                    issue("duplicate_mark", where, f"{key} 内 {role} 重复代号 {code}")
                declarations[role].add(pair)
                if role == "sources":
                    previous = owners.setdefault(code, key)
                    if previous != key:
                        issue("ambiguous_source", where, f"代号 {code} 的母图同时为 {previous} 与 {key}")

    for index, row in enumerate(links):
        path = f"links[{index}]"
        check(isinstance(row, dict), path + " 须为对象")
        code, parent, child = (symbol(row.get(attr), path + "." + attr)
                               for attr in ("code", "parent", "child"))
        purpose = text(row.get("purpose", ""), path + ".purpose")
        kind = text(row.get("kind", ""), path + ".kind")
        if not clean(purpose):
            issue("empty_purpose", path, f"{code} 未说明要看清的关系或状态")
        if not clean(kind) or clean(kind) in {"其他", "其它", "待定", "未定", "other", "tbd"}:
            issue("unspecified_kind", path, f"{code} 需说明具体视图类型")
        pos = row.get("position")
        check(isinstance(pos, list) and len(pos) == 2 and all(
            type(v) in (int, float) and math.isfinite(v) for v in pos
        ), path + ".position 须为母图中的两个有限数值 [x,y]")
        for role, key in (("sources", parent), ("details", child)):
            if key not in registry:
                issue("unknown_view", path, f"未登记图键 {key}")
            elif (key, code) not in declarations[role]:
                issue("missing_mark", path, f"{key} 的 {role} 无代号 {code}")
            else:
                used[role].add((key, code))
        if owners.get(code, parent) != parent:
            issue("ambiguous_source", path, f"{code} 的母图与来源登记不符")
        if locations.setdefault((parent, code), pos) != pos:
            issue("ambiguous_position", path, f"{parent} 的 {code} 出现不同来源坐标")
        identity = (parent, child, code)
        if identity in relations:
            issue("duplicate_link", path, f"重复关系 {parent} → {child}，代号 {code}")
        relations.add(identity)
        note = dict(registry.get(child, {}))
        note.update(annotations(row, path))
        # One source may legitimately yield several views with different aims,
        # directions or states. A repeated single source position is expected.
        signature = (parent, code, clean(kind), clean(purpose),
                     note.get("direction", ""), note.get("state", ""))
        previous = descriptions.setdefault(signature, child)
        if previous != child:
            issue("indistinguishable_views", path,
                  f"{previous} 和 {child} 同用 {code}，请交代视向、状态或表达目的的差异")

    for role, message in (("sources", "母图标记未引至局部"), ("details", "局部标记无母图来源")):
        for key, code in sorted(declarations[role] - used[role]):
            issue("orphan_" + role, key, f"{message}，代号 {code}")
    return dict(ok=not errors, status="blocked" if errors else "passed",
                summary=dict(views=len(views), numbered=len(figures), links=len(links),
                             sources=len(declarations["sources"]), details=len(declarations["details"]),
                             same_view=sum(a == b for a, b, _ in relations), errors=len(errors)),
                errors=errors)


def unique(fields):
    result = {}
    for k, v in fields:
        check(k not in result, f"JSON 属性重复 {k}")
        result[k] = v
    return result


def demo():
    a = dict(code="A", parent="M", child="X", purpose="辨认定位接触面",
             position=[8, -2], kind="局部剖视")
    sample = dict(
        views=[dict(key="M", number=1, sources=["A", "B"], details=["B"]),
               dict(key="X", number=2, details=["A"], direction="前视"),
               dict(key="Y", number=3, details=["A"], direction="左前斜视")],
        links=[a, dict(a, child="Y"),
               dict(a, child="M", code="B", kind="邻接放大", purpose="辨认止口", position=[0, 0])])
    passed = audit(sample)
    invalid = dict(views=sample["views"] + [dict(key="Z", number=3, details=["D"])],
                   links=sample["links"] + [dict(a, purpose="", position=[8, 2])])
    failed = audit(invalid)
    expected = {"duplicate_number", "orphan_details", "duplicate_link", "empty_purpose",
                "ambiguous_position"}
    ok = passed["ok"] and not failed["ok"] and expected <= {e["code"] for e in failed["errors"]}
    return dict(ok=ok, positive=passed, negative=failed)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("plan", nargs="?", help="UTF-8 view-links.json，或 - 表示标准输入")
    cli.add_argument("--out", type=Path, help="另存 UTF-8 JSON 报告")
    cli.add_argument("--demo", action="store_true", help="核对合成正反例")
    cli.add_argument("--strict", action="store_true", help="兼容选项，所有错误默认阻断")
    args = cli.parse_args()
    if bool(args.plan) == args.demo:
        cli.error("请在输入清单和 --demo 之间选一项")
    try:
        if args.demo:
            result = demo()
        else:
            src = None if args.plan == "-" else Path(args.plan)
            if args.out and src:
                check(src.resolve() != args.out.resolve() and
                      (not args.out.exists() or not src.samefile(args.out)), "报告不得覆盖输入清单")
            raw = src.read_bytes() if src else sys.stdin.buffer.read()
            result = audit(json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique))
        report = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        if args.out:
            args.out.write_text(report, encoding="utf-8")
    except (OSError, ValueError, OverflowError, RecursionError) as err:
        print(json.dumps(dict(ok=False, status="invalid", error=str(err)), ensure_ascii=False))
        return 2
    print(report, end="")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
