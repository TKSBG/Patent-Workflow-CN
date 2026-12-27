"""Cross-check a Chinese patent draft and its section plan, then assemble review copies."""

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

TITLES = ("说明书摘要", "摘要附图", "权利要求书", "说明书", "说明书附图")
TEXT = ("title", "abstract", "field", "problem")
LISTS = ("claims", "background", "solution", "effects", "embodiments")


def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError(f"JSON 键重复 {k}")
        result[k] = v
    return result


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parent(n, scheme):
    if scheme != "module4" or n.endswith("000"):
        return ""
    return n[0] + "000" if n.endswith("00") else n[:2] + "00"


def nonempty(x):
    return isinstance(x, str) and bool(x.strip())


def validate(d, p):
    for field in TEXT:
        if not nonempty(d.get(field)):
            raise ValueError("缺少正文 " + field)
    for field in LISTS:
        items = d.get(field)
        if not isinstance(items, list) or not items or not all(map(nonempty, items)):
            raise ValueError("需要非空段落列表 " + field)
    parts, views = p["parts"], p["figures"]
    scheme = p.get("reference_scheme")
    if scheme not in (None, "module4"):
        raise ValueError("标号方案应为 module4 或省略")
    if not parts or not views:
        raise ValueError("缺少标记或附图")
    refs = [["标记", "名称", "所属", "图号", "实施方式段落"]]
    index = [["图号", "页码", "内容", "图内标记", "实施方式段落"]]
    drawn = {k: [] for k in parts}
    mentioned = {k: [] for k in parts}
    figures = {str(i): [] for i in range(1, len(views) + 1)}
    for k, name in parts.items():
        if not re.fullmatch(r"[1-9][0-9]*", k) or not nonempty(name):
            raise ValueError(f"无效标记或名称 {k}")
        if scheme == "module4":
            if len(k) != 4 or (k[1] == "0" and not k.endswith("000")):
                raise ValueError(f"四位标记错误 {k}")
            if parent(k, scheme) and parent(k, scheme) not in parts:
                raise ValueError(f"缺少上级标记 {k}")
    if type(d.get("abstract_figure")) is not int or str(d["abstract_figure"]) not in figures:
        raise ValueError("摘要附图编号不存在")
    for i, claim in enumerate(d["claims"], 1):
        for number in re.findall(r"权利要求\s*([0-9]+)", claim):
            if not 0 < int(number) < i:
                raise ValueError(f"权利要求{i}引用了无效的在先项{number}")
    for paragraph, text in enumerate(d["embodiments"], 1):
        if any(c in re.sub(r"\{[0-9]+\}", "", text) for c in "{}"):
            raise ValueError(f"实施方式第{paragraph}段标记格式错误")
        for match in re.finditer(r"\{([0-9]+)\}", text):
            key = match[1]
            if key not in parts:
                raise ValueError(f"实施方式第{paragraph}段未知标记 {key}")
            if not text[:match.start()].endswith(parts[key]):
                raise ValueError(f"实施方式第{paragraph}段 {key} 应紧跟名称“{parts[key]}”")
            if paragraph not in mentioned[key]:
                mentioned[key].append(paragraph)
        for no in re.findall(r"图\s*([0-9]+)", text):
            if no not in figures:
                raise ValueError(f"实施方式第{paragraph}段引用了未知图号 {no}")
            if paragraph not in figures[no]:
                figures[no].append(paragraph)
    page = 0
    for i, cfg in enumerate(views, 1):
        pos = cfg.get("page", i)
        if (type(cfg["number"]) is not int or cfg["number"] != i or
                type(pos) is not int or pos < 1 or pos not in (page, page + 1)):
            raise ValueError(f"图号或分页不连续，检查图{i}")
        page = pos
        if not nonempty(cfg.get("caption")) or not figures[str(i)]:
            raise ValueError(f"图{i}缺图题或未被实施方式引用")
        marks = [str(item[0]) for item in cfg.get("leaders", [])]
        if len(marks) != len(set(marks)) or not set(marks) <= parts.keys():
            raise ValueError(f"图{i}有重复或未知标记")
        for k in marks:
            drawn[k].append(i)
        index.append([f"图{i}", page, cfg["caption"], "、".join(marks), join(figures[str(i)])])
    for k in sorted(parts, key=int):
        if not drawn[k] or not mentioned[k]:
            where = "图内引线" if not drawn[k] else "具体实施方式"
            raise ValueError(f"{where}缺少标记 {k} {parts[k]}")
        refs.append([k, parts[k], parent(k, scheme), join(drawn[k]), join(mentioned[k])])
    return refs, index


def join(ids):
    return "、".join(map(str, ids))


def sections(d, p):
    captions = [f"图{v['number']}为{v['caption'].rstrip('。')}。" for v in p["figures"]]
    legend = "附图标记中，" + "，".join(f"{k}为{p['parts'][k]}" for k in sorted(p["parts"], key=int)) + "。"
    body = [re.sub(r"\{([0-9]+)\}", r"\1", t) for t in d["embodiments"]]
    spec = [("title", d["title"])]
    for name, paras in (
        ("技术领域", [d["field"]]), ("背景技术", d["background"]),
        ("发明内容", [d["problem"], *d["solution"]]),
        ("有益效果", d["effects"]), ("附图说明", captions + [legend]),
        ("具体实施方式", body),
    ):
        spec.append(("heading", name))
        spec.extend(("text", text) for text in paras)
    return [
        [("text", d["abstract"])], [("image", d["abstract_figure"])],
        [("claim", f"{i}. {t}") for i, t in enumerate(d["claims"], 1)],
        spec, [("figure", v["number"]) for v in p["figures"]],
    ]


def verify_images(plan_path, p, folder):
    report = read(folder / "checks.json")
    if report.get("issues") != [] or report.get("partial") is not False:
        raise ValueError("图册未通过检查或仅导出了部分视图")
    if report.get("audit_leaders") is not True or p.get("audit_leaders") is not True:
        raise ValueError("请开启 audit_leaders 并重新出图")
    for key, file in (("plan", plan_path), ("source", plan_path.parent / p["step"]),
                      ("catalog", plan_path.parent / p["catalog"])):
        if digest(file) != report.get(key + "_sha256"):
            raise ValueError(f"{file.name} 与出图时不一致，请重新核对并出图")
    if len(report["figures"]) != len(p["figures"]):
        raise ValueError("图册数量不符")
    images = {}
    for v, result in zip(p["figures"], report["figures"]):
        n = v["number"]
        if n != result["figure"] or v.get("page", n) != result["page"]:
            raise ValueError(f"图{n}与检查记录次序不符")
        hits = result["surface_hits"]
        numbers = [str(item[0]) for item in v.get("leaders", [])]
        if (sorted(numbers) != sorted(str(h["num"]) for h in hits) or
                any(h.get("ok") is not True or h["body"] != v["expect"][str(h["num"])] for h in hits)):
            raise ValueError(f"图{n}引线复核不完整")
        name = f"book/fig_{n:02d}.png"
        img = folder / name
        if not img.is_file() or digest(img) != report.get("book_images", {}).get(name):
            raise ValueError(f"图{n}缺图或文件变化，请用 --book-images 重新出图")
        images[n] = img
    return images


def save_text(out, data, tables, images):
    lines = ["# 五书文字底稿" if not images else "# 五书排版底稿"]
    for title, items in zip(TITLES, data):
        lines.append("## " + title)
        for kind, value in items:
            if kind in ("image", "figure"):
                lines.append(f"![图{value}](images/fig_{value:02d}.png)" if images
                             else f"〔待插入图{value}〕")
                if kind == "figure":
                    lines.append(f"图{value}")
            else:
                lines.append(("### " if kind in ("heading", "title") else "") + value)
    (out / "draft.md").write_text("\n\n".join(lines) + "\n", encoding="utf-8")
    for name, table in zip(("nums", "figs"), tables):
        with (out / (name + ".csv")).open("w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerows(table)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("draft", type=Path)
    cli.add_argument("plan", type=Path)
    cli.add_argument("--out", type=Path, required=True, help="New directory for the review copy")
    cli.add_argument("--plates", type=Path, help="Use complete --book-images output and build DOCX")
    args = cli.parse_args()
    d, p = read(args.draft), read(args.plan)
    tables = validate(d, p)
    data = sections(d, p)
    images = verify_images(args.plan, p, args.plates) if args.plates else {}
    if images:
        from word_books import build
    out = args.out
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError("输出目录已有内容，请换用新目录以免混入旧稿")
    out.mkdir(parents=True, exist_ok=True)
    if images:
        (out / "images").mkdir()
        for img in images.values():
            (out / "images" / img.name).write_bytes(img.read_bytes())
        build(out, TITLES, data, images, p["figures"])
    save_text(out, data, tables, images)
    print(f"已核对 {len(p['parts'])} 个标记、{len(p['figures'])} 幅图、{len(d['claims'])} 项权利要求的所列字段。")
    print("已输出五书 Word 工作稿及双表。" if images else "仅生成文字底稿及双表，尚未核实几何和图像。")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, ImportError, KeyError, IndexError, TypeError) as exc:
        raise SystemExit(f"ERROR: {exc}") from None
