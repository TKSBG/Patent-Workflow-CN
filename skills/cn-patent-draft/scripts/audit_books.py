"""Compare five DOCX booklets against their combined document, entirely offline."""

import argparse
from contextlib import closing
import hashlib
from itertools import zip_longest
from pathlib import Path
import posixpath
import sys
from urllib.parse import unquote
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile


BOOKS = ("说明书摘要", "摘要附图", "权利要求书", "说明书", "说明书附图")
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
V = "{urn:schemas-microsoft-com:vml}"


def math_key(node):
    """Keep operator/argument structure, including non-text symbols such as m:chr."""
    if node.tag == M + "t":
        return node.text or ""
    pieces = []
    for child in node:
        if child.tag.startswith(M) and child.tag != M + "rPr":
            value = math_key(child)
            if child.tag == M + "r":
                pieces.extend(value)
            else:
                pieces.append(value)
    # Word may split a single string into multiple runs.
    merged = []
    for item in pieces:
        if isinstance(item, str) and merged and isinstance(merged[-1], str):
            merged[-1] += item
        else:
            merged.append(item)
    if node.tag == M + "r":
        return merged
    attrs = tuple(sorted((k, v) for k, v in node.items() if k.startswith(M)))
    return node.tag, attrs, tuple(merged)


def image_key(rid, relationships, archive, cache):
    rel = relationships.get(rid)
    if rel is None or rel.get("TargetMode") == "External":
        raise ValueError("正文图片未嵌入或引用缺失")
    target = unquote(rel.attrib["Target"])
    name = posixpath.normpath(posixpath.join("/word", target)).lstrip("/")
    if name not in cache:
        cache[name] = hashlib.sha256(archive.read(name)).digest()
    return cache[name]


def paragraph_key(paragraph, relationships, archive, cache):
    tokens = []

    def visit(node):
        if node.tag == W + "t":
            if tokens and isinstance(tokens[-1], str):
                tokens[-1] += node.text or ""
            elif node.text:
                tokens.append(node.text)
        elif node.tag == M + "oMath":
            tokens.append(("公式", math_key(node)))
        elif node.tag == V + "imagedata" or node.tag.endswith("}blip"):
            rid = node.get(R + "embed") or node.get(R + "id")
            tokens.append(("图片", image_key(rid, relationships, archive, cache)))
        elif node.tag != W + "pPr":
            for child in node:
                visit(child)

    visit(paragraph)
    return tuple(tokens)


def read_docx(path):
    warnings = set()
    with ZipFile(path) as archive:
        names = set(archive.namelist())
        relationships = {}
        for name in names:
            if name.endswith(".rels"):
                rels = ET.fromstring(archive.read(name))
                if any(rel.get("TargetMode") == "External" for rel in rels):
                    warnings.add("含外部关系，请核对链接")
                if name == "word/_rels/document.xml.rels":
                    relationships = {rel.attrib["Id"]: rel for rel in rels}
            if name.startswith("word/comments"):
                warnings.add("含批注相关文件")
        if "docProps/core.xml" in names:
            properties = ET.fromstring(archive.read("docProps/core.xml"))
            if any(item.tag.endswith(("}creator", "}lastModifiedBy"))
                   and (item.text or "").strip() for item in properties):
                warnings.add("含作者或上次修改者信息")

        body = ET.fromstring(archive.read("word/document.xml")).find(W + "body")
        if body is None:
            raise ValueError("找不到 Word 正文")
        if any(item.tag in (W + "ins", W + "del") for item in body.iter()):
            warnings.add("含修订标记，请核对最终显示状态")
        sections, current, cache = [], [], {}
        for block in body:
            # Walk body paragraphs, including tables. A text box inside a paragraph
            # is traversed by paragraph_key and must not be counted a second time.
            for para in ([block] if block.tag == W + "p" else block.iter(W + "p")):
                key = paragraph_key(para, relationships, archive, cache)
                if key:
                    current.append(key)
                if para.find(W + "pPr/" + W + "sectPr") is not None:
                    sections.append(current)
                    current = []
        sections.append(current)
        for note in sorted(warnings):
            print(f"提示 {path.name} {note}")
        return sections


def compare_docx(folder):
    combined = read_docx(folder / "combined.docx")
    if len(combined) != len(BOOKS):
        return [f"combined.docx 有 {len(combined)} 节，预期为 5 节"]
    errors = []
    for index, (title, expected) in enumerate(zip(BOOKS, combined), 1):
        name = f"{index:02}.docx"
        sections = read_docx(folder / name)
        if len(sections) != 1:
            errors.append(f"{name} 应为单节，实际有 {len(sections)} 节")
            continue
        actual = sections[0]
        if not actual:
            errors.append(f"{name} 没有可核对的正文、公式或图片")
        for num, (a, b) in enumerate(zip_longest(expected, actual), 1):
            if a == b:
                continue
            detail = "段落数"
            if a and b:
                left, right = next((l, r) for l, r in zip_longest(a, b) if l != r)
                detail = next((t[0] for t in (left, right) if isinstance(t, tuple)), "文字")
            errors.append(f"{name} 与合订第 {index} 节首次差异在第 {num} 个非空段落（{detail}）")
            break
        print(f"{name} {title}，合订 {len(expected)} 段，分册 {len(actual)} 段")
    return errors


def page_data(doc, index):
    with closing(doc[index]) as page:
        with closing(page.get_textpage()) as text_page:
            text = "".join(text_page.get_text_range().split())
        with closing(page.render(scale=2, grayscale=True)) as bitmap:
            image = bitmap.to_pil().copy()
        return text, image


def compare_pdf(folder):
    try:
        import pypdfium2 as pdf
        from PIL import ImageChops
    except ImportError as exc:
        raise ValueError("PDF 核对需安装 pypdfium2 和 Pillow") from exc

    errors, offset = [], 0
    try:
        with closing(pdf.PdfDocument(str(folder / "combined.pdf"))) as combined:
            for index in range(1, len(BOOKS) + 1):
                name = f"{index:02}.pdf"
                with closing(pdf.PdfDocument(str(folder / name))) as part:
                    for j in range(len(part)):
                        if offset + j >= len(combined):
                            break
                        page = f"{name} 第 {j+1} 页与合订第 {offset+j+1} 页"
                        a, first = page_data(combined, offset + j)
                        b, second = page_data(part, j)
                        if a != b:
                            errors.append(page + "文字不同")
                        if first.size != second.size:
                            errors.append(page + "尺寸不同")
                        else:
                            delta = ImageChops.difference(first, second)
                            count = sum(delta.histogram()[25:])
                            if count > 16:
                                errors.append(page + f"渲染不同（{count} 个像素）")
                    offset += len(part)
            print(f"PDF 合订 {len(combined)} 页，分册共 {offset} 页")
            if offset != len(combined):
                errors.append("合订和分册 PDF 总页数不同")
    except pdf.PdfiumError as exc:
        raise ValueError("PDF 打开或渲染失败，请检查文件是否损坏或加密") from exc
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(description="离线比较合订稿和五书分册")
    parser.add_argument("folder", type=Path, help="含 combined.docx 及 01.docx 到 05.docx")
    parser.add_argument("--pdf", action="store_true", help="另核对同名的六份 PDF")
    args = parser.parse_args(argv)
    try:
        errors = compare_docx(args.folder)
        if args.pdf:
            errors.extend(compare_pdf(args.folder))
    except (OSError, BadZipFile, KeyError, ET.ParseError, ValueError) as exc:
        print(f"无法完成核对 {exc}", file=sys.stderr)
        return 2
    for error in errors:
        print("差异", error)
    if errors:
        return 1
    print("合订稿与分册在所检查的项目上一致。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
