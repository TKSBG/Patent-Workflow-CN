"""Audit claim-feature evidence per disclosure group. Python 3, standard library."""
import argparse
import csv
from datetime import date
from pathlib import Path
import sys

HEADER = ["source", "version", "group", "scope", "published", "locator"]


def calendar_date(value):
    parsed = date.fromisoformat(value)
    if value != parsed.isoformat():
        raise ValueError("日期应为 YYYY-MM-DD")
    return parsed


def audit(path, before):
    seen, meta = set(), {}
    output = []
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        data = csv.reader(f, strict=True)
        cols = next(data, [])
        if cols[:6] != HEADER or len(cols) <= 6 or len(set(cols)) != len(cols) or not all(c.strip() == c and c for c in cols):
            raise ValueError("表头顺序、唯一性或必要特征列错误")
        for i, raw in enumerate(data, start=2):
            row = [v.strip() for v in raw]
            if len(row) != len(cols):
                raise ValueError(f"记录 {i} 列数不同")
            src, ver, group, scope, day, loc = row[:6]
            key = (src, ver, group)
            if not all(key) or not loc or key in seen:
                raise ValueError(f"记录 {i} 缺标识、定位或组重复")
            seen.add(key)
            if scope not in {"public", "filed", "internal", "unknown"} or (scope == "public") != bool(day):
                raise ValueError(f"记录 {i} 范围和公开日不匹配")
            if meta.setdefault((src, ver), (scope, day)) != (scope, day):
                raise ValueError(f"记录 {i} 同版本元数据冲突")
            gaps = []
            for col, cell in zip(cols[6:], row[6:]):
                parts = cell.split(maxsplit=1)
                if not parts or parts[0] not in {"D", "P", "I", "U", "X"} or (parts[0] == "D" and len(parts) < 2):
                    raise ValueError(f"记录 {i} {col} 标记错误或直接披露缺依据")
                if parts[0] != "D":
                    gaps.append(col + "=" + parts[0])
            if day:
                d = calendar_date(day)
                state = ("截点前公开" if d < before else "非截点前公开，另查申请日")
            else:
                state = {"filed": "申请线索，核抵触风险", "internal": "内部材料", "unknown": "日期或来源待核"}[scope]
            note = "尚缺直接依据 " + "、".join(gaps) if gaps else "该组全部标直接，人工复核整链"
            output.append(" / ".join(key) + "　" + state + "　" + note)
    if not output:
        raise ValueError("没有证据行")
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv")
    p.add_argument("--before", type=calendar_date, required=True)
    args = p.parse_args()
    try:
        lines = audit(args.csv, args.before)
    except (ValueError, OSError, csv.Error) as exc:
        p.error(str(exc))
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(*lines, sep="\n")
    print("仅按录入的单组证据检查，不合并文献，不作法律裁判。")
