#!/usr/bin/env python3
"""Local Route C. Check an independent coverage plan against measured final marks."""
from __future__ import annotations

import argparse
import itertools
import json
import math
from pathlib import Path
import re
import sys
import unicodedata

# Route C's sheets.py draws radius .49 dots and default .34 outlines (paper mm).
# Override when the drawing style, export scale or actual measured stroke differs.
DEFAULT = {"dot_radius": .49, "line_width": .34}
KINDS = {"assembly", "section", "cutaway", "principle", "motion", "other"}
SECTIONS = {"section", "cutaway"}
ROLES = {"part", "module", "feature"}
WAIVABLE = {"missing_expected", "tight_dot", "tight_arrow", "far_arrow",
            "repeat_section", "nonstructural_only", "empty_expected", "empty_marks"}


def require(test, message):
    if not test:
        raise ValueError(message)


def label(x, path):
    require(isinstance(x, str) and x.strip(), path + " 应为非空字符串")
    return x.strip()


def number(x, path):
    require(type(x) in (str, int) and re.fullmatch("[1-9][0-9]*", str(x)),
            path + " 应为正整数标记")
    return int(x)


def refs(x, path):
    require(isinstance(x, list), path + " 应为数组")
    values = [number(v, path) for v in x]
    require(len(values) == len(set(values)), path + " 含重复标记")
    return set(values)


def measure(x, path, positive=False):
    require(type(x) in (int, float) and math.isfinite(x) and (x > 0 if positive else x >= 0),
            path + (" 应为有限正数" if positive else " 应为有限非负数"))
    return x


def settings(data, parent):
    raw = data.get("options", {})
    require(isinstance(raw, dict), "options 应为对象")
    require(not set(raw) - {"dot_radius", "line_width", "max_module_gap"},
            "options 只支持 dot_radius、line_width、max_module_gap")
    return {**parent, **{k: measure(v, k, True) for k, v in raw.items()}}


def norm(text):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).casefold())


def audit(data, strict=False):
    require(isinstance(data, dict), "输入必须是 JSON 对象")
    required = refs(data.get("required"), "required")
    opts = settings(data, DEFAULT)
    views = data.get("views")
    require(isinstance(views, list) and views, "views 应含至少一幅图")
    by_key = {}
    issues = []
    roles = {}
    coverage = {}
    seen = set()

    def report(code, key, text, ref=None, warning=False, pair=None):
        row = {"code": code, "key": key, "message": text,
               "level": "warning" if warning else "blocker"}
        if ref is not None:
            row["ref"] = ref
        if pair is not None:
            row["pair"] = pair
        issues.append(row)

    for i, view in enumerate(views):
        require(isinstance(view, dict), f"views[{i}] 应为对象")
        k = label(view.get("key"), f"views[{i}].key")
        require(k not in by_key, f"视图 key 重复 {k}")
        kind = label(view.get("kind"), k + ".kind")
        require(kind in KINDS, f"{k} 的 kind 不受支持")
        purpose = label(view.get("purpose"), k + ".purpose")
        require(norm(purpose), f"{k} 需要具体表达目的")
        want = refs(view.get("expected"), k + ".expected")
        pair = label(view["pair"], k + ".pair") if view.get("pair") is not None else None
        marks = view.get("marks")
        require(isinstance(marks, list), f"{k}.marks 应为数组")
        conf = settings(view, opts)
        valid = set()
        marked = set()
        by_key[k] = dict(kind=kind, purpose=purpose, pair=pair, expected=want,
                         marked=marked, valid=valid)
        if not want and kind in SECTIONS:
            report("empty_expected", k, "剖视未列本图应标件，请核对切面与配合对象。", warning=True)
        if not marks and not want and kind in {"assembly", "other", "motion"}:
            report("empty_marks", k, "本图没有标记，请核实是否有意留空。", warning=True)
        for j, m in enumerate(marks):
            prefix = f"{k}.marks[{j}]"
            require(isinstance(m, dict), prefix + " 应为对象")
            n = number(m.get("ref"), prefix + ".ref")
            tip = m.get("tip")
            require(tip in ("dot", "arrow"), prefix + ".tip 应为 dot 或 arrow")
            auto = "module" if 1000 <= n <= 9999 and n % 100 == 0 else "part"
            role = label(m.get("role", auto), prefix + ".role")
            require(role in ROLES, prefix + ".role 应为 module、part 或 feature")
            clear = measure(m.get("clear"), prefix + ".clear")
            area = measure(m.get("area"), prefix + ".area")
            cfg = settings(m, conf)
            r = cfg["dot_radius"]
            half = cfg["line_width"] / 2
            start = len(issues)
            if n in marked:
                report("duplicate_ref", k, "同图重复引出，请核对相同实例和对称件。", n)
            if roles.setdefault(n, role) != role:
                report("role_conflict", k, "同一标号跨图归属不一致。", n)
            marked.add(n)
            seen.add(n)
            if role == "module":
                if tip != "arrow":
                    report("module_tip", k, "模块或组件应以箭头指向整组轮廓外侧。", n)
                if clear == 0:
                    report("module_overlap", k, "模块箭头尖端落在实体上或接触轮廓，移至外侧留白。", n)
                elif clear < half:
                    report("tight_arrow", k, "模块尖端至实体的间距不足半线宽，缩印后可能粘连。", n, True)
                elif "max_module_gap" in cfg and clear > cfg["max_module_gap"]:
                    report("far_arrow", k, "尖端与实体间距大于项目设定，请核实所指模块。", n, True)
            else:
                if role == "part" and tip != "dot":
                    report("part_tip", k, "实体件用实心圆点，特征边界可明确指定 feature。", n)
                if tip == "dot":
                    if not clear or not area:
                        report("line_only", k, "该处只有线或无可见面，改视向、拆遮挡件或改剖面。", n)
                    elif clear < r or area < math.pi * r * r:
                        report("dot_outside", k, f"可见半径 {clear:g} mm、面积 {area:g} mm²，容不下半径 {r:g} mm 的点。", n)
                    elif clear < r + half:
                        report("tight_dot", k, "圆点与轮廓余量小于半线宽，请检查缩印。", n, True)
                if "expected_body" in m or "hit_body" in m:
                    exp = label(m.get("expected_body"), prefix + ".expected_body")
                    if m.get("hit_body") != exp:
                        report("wrong_body", k, f"预期 {exp}，实测命中 {m.get('hit_body')}。", n)
            if not any(q["level"] == "blocker" for q in issues[start:]):
                valid.add(n)
                coverage.setdefault(n, set()).add(k)
        for n in sorted(want - marked):
            report("missing_expected", k, "本图漏标，应在本图补引或记录可核验的替代视图。", n)

    for k, v in by_key.items():
        p = v["pair"]
        if p and (p == k or p not in by_key or by_key[p]["pair"] not in (None, k)):
            report("bad_pair", k, "关联图缺失、自指或与反向声明矛盾。", pair=p)
    sections = [(k, v) for k, v in by_key.items() if v["kind"] in SECTIONS]
    for (k, v), (p, w) in itertools.combinations(sections, 2):
        if norm(v["purpose"]) == norm(w["purpose"]) and (
                (v["expected"] or v["marked"]) == (w["expected"] or w["marked"])):
            report("repeat_section", k, "两图剖视目的和对象相同。核实新增信息，必要时合并或改为互补角度。",
                   warning=True, pair=p)
    for n in sorted(required):
        if n not in seen:
            report("missing_global", "*", "全册未引出必标件。", n)
        elif n not in coverage:
            report("invalid_only", "*", "必标件仅有无效落点。", n)
        elif roles[n] == "part" and all(by_key[k]["kind"] in {"motion", "principle"}
                                        for k in coverage[n]):
            report("nonstructural_only", "*", "仅在动作或原理图出现，核实结构视图能否定位。", n, True)

    waivers = data.get("waivers", [])
    require(isinstance(waivers, list), "waivers 应为数组")
    for w in waivers:
        require(isinstance(w, dict), "豁免项应为对象")
        code = label(w.get("code"), "waivers.code")
        key = label(w.get("key"), "waivers.key")
        reason = label(w.get("reason"), "waivers.reason")
        ref = number(w["ref"], "waivers.ref") if "ref" in w else None
        pair = w.get("pair")
        require(code in WAIVABLE, f"{code} 不可豁免")
        matches = [i for i in issues if i["code"] == code and i["key"] == key
                   and i.get("ref") == ref and i.get("pair") == pair and i["level"] != "waived"]
        require(len(matches) == 1, f"豁免须唯一命中本次问题 {key} {code} {ref} {pair}")
        item = matches[0]
        if code == "missing_expected":
            alt = label(w.get("alternative"), "waivers.alternative")
            require(alt != key and alt in coverage.get(ref, set()),
                    f"替代视图 {alt} 未有效引出 {ref}")
            item["alternative"] = alt
        item.update(level="waived", reason=reason)
    errors, warnings, waived = ([i for i in issues if i["level"] == level]
                                for level in ("blocker", "warning", "waived"))
    ok = not errors and not (strict and warnings)
    return {"ok": ok, "status": "blocked" if not ok else "review" if warnings else "passed",
            "summary": {"views": len(views), "required": len(required),
                        "covered": len(required & set(coverage)), "blockers": len(errors),
                        "warnings": len(warnings), "waived": len(waived)},
            "strict": strict, "options": opts, "blockers": errors, "warnings": warnings,
            "waived": waived, "coverage": {str(n): sorted(coverage.get(n, ())) for n in sorted(required)}}


def demo():
    def dot(n, radius=1.2, area=8):
        return {"ref": n, "tip": "dot", "clear": radius, "area": area}

    def cut(k, aim, marks):
        return {"key": k, "kind": "section", "purpose": aim, "expected": [2101, 2105],
                "marks": marks}

    outside = {"ref": 2100, "tip": "arrow", "clear": 1, "area": 0}
    bad = {"required": [2101, 2105], "views": [
        cut("A", "定位关系", [dot(2101, 0, 0), dict(outside, clear=0)]),
        cut("B", "定位关系", [dot(2101)])]}
    good = {"required": [2101, 2105], "views": [
        cut("A", "定位关系", [dot(2101), dot(2105), outside]),
        dict(cut("B", "端面配合", [dot(2101)]), kind="cutaway", pair="A")],
        "waivers": [{"code": "missing_expected", "key": "B", "ref": 2105,
                     "alternative": "A", "reason": "B 的剖切面越过该定位件，A 保留其外露端。"}]}
    fail, passed = audit(bad), audit(good, strict=True)
    codes = {i["code"] for i in fail["blockers"] + fail["warnings"]}
    ok = not fail["ok"] and {"module_overlap", "missing_global", "missing_expected",
                             "line_only", "repeat_section"} <= codes and passed["ok"]
    return {"ok": ok, "negative_case": fail, "corrected_case": passed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", nargs="?", help="UTF-8 coverage.json or - for stdin")
    parser.add_argument("--out", type=Path, help="also save a UTF-8 JSON report")
    parser.add_argument("--strict", action="store_true", help="stop on unwaived warnings")
    parser.add_argument("--json", action="store_true", help="JSON is always emitted")
    parser.add_argument("--demo", action="store_true", help="run a negative and corrected case")
    args = parser.parse_args()
    if bool(args.plan) == args.demo:
        parser.error("provide either coverage.json or --demo")
    try:
        if args.demo:
            result = demo()
        else:
            path = Path(args.plan) if args.plan != "-" else None
            if args.out and path:
                require(args.out.resolve() != path.resolve(), "报告不得覆盖输入清单")
            raw = path.read_bytes() if path else sys.stdin.buffer.read()
            result = audit(json.loads(raw.decode("utf-8-sig")), args.strict)
        text = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        if args.out:
            args.out.write_text(text, encoding="utf-8")
    except (ValueError, OSError, OverflowError) as err:
        print(json.dumps({"ok": False, "status": "invalid", "error": str(err)}, ensure_ascii=False))
        return 2
    print(text, end="")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
