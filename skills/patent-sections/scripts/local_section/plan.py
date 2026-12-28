"""Validate a section plan before loading the STEP model. Standard library only."""

import json
import math
from pathlib import Path


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Repeated JSON key {key!r}")
        result[key] = value
    return result


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=_unique)


def _number(x):
    return type(x) in (float, int) and math.isfinite(x)


def _vector(seq, sizes, what):
    if not isinstance(seq, list) or len(seq) not in sizes or not all(map(_number, seq)):
        raise ValueError(f"{what}: expected {sizes} finite coordinates")


def _check_parts(parts, modular):
    for key, label in parts.items():
        if not (key.isascii() and key.isdigit() and isinstance(label, str) and label.strip()):
            raise ValueError(f"Invalid reference or name for {key!r}")
        if not modular:
            continue
        if len(key) != 4 or key[0] == "0":
            raise ValueError(f"Expected a four-digit reference for {key}")
        if key.endswith("000"):
            continue
        if key[1] == "0":
            raise ValueError(f"Missing subassembly digit in {key}")
        parent = key[0] + "000" if key.endswith("00") else key[:2] + "00"
        if parent not in parts:
            raise ValueError(f"Missing parent {parent} for {key}")


def _check_geometry(fig, aliases):
    ids = fig["ids"]
    if not ids or len(ids) != len(set(ids)) or not set(ids) <= aliases.keys():
        raise ValueError(f"Empty, duplicate or unknown instance in {ids!r}")
    for field in ("cut_ids", "move", "hatch"):
        if not set(fig.get(field, [])) <= set(ids):
            raise ValueError(f"{field} contains an instance outside ids")
    if "cut_ids" in fig and "remove_box" not in fig:
        raise ValueError("cut_ids requires remove_box")
    for key in ("view", "right", "center", "size", "detail", "remove_box"):
        if key == "view" or key in fig:
            length = {"center": 2, "size": 2, "remove_box": 6}.get(key, 3)
            _vector(fig.get(key), (length,), key)
    for movement in fig.get("move", {}).values():
        _vector(movement, (3,), "move")
    for mark in fig.get("marks", []):
        _vector(mark, (3,), "mark")
        if mark[-1] <= 0:
            raise ValueError("Mark radius must be positive")
    if "detail" in fig and fig["detail"][-1] <= 0:
        raise ValueError("Detail radius must be positive")
    for dim in ["deflection", "pitch", "weight"]:
        if dim in fig and (not _number(fig[dim]) or fig[dim] <= 0):
            raise ValueError(f"{dim} must be positive")
    if min(fig.get("size", [1])) <= 0:
        raise ValueError("Both paper dimensions must be positive")
    if not all(map(_number, fig.get("hatch", {}).values())):
        raise ValueError("Expected finite hatch slopes")


def _check_leaders(fig, parts, audit):
    used = set()
    for item in fig.get("leaders", []):
        if len(item) < 4:
            raise ValueError("Expected [number, side, height, point, ...]")
        key, side, height, point = item[:4]
        key = str(key)
        if key in used or key not in parts:
            raise ValueError(f"Duplicate or unknown reference {key} in figure {fig['number']}")
        if side not in ("L", "R") or not _number(height) or not 0 <= height <= 1:
            raise ValueError(f"Invalid side or relative height for {key}")
        if audit and fig.get("expect", {}).get(key) not in fig["ids"]:
            raise ValueError(f"Expected a selected solid for {key}")
        _vector(point, (2, 3), "anchor")
        for elbow in item[4:]:
            _vector(elbow, (2,), "elbow")
        used.add(key)
    groups = fig.get("group_arrows", [])
    if not isinstance(groups, list) or any(type(g) not in (str, int) for g in groups):
        raise ValueError("group_arrows must be an array of reference numbers")
    if len(set(map(str, groups))) != len(groups) or not set(map(str, groups)) <= used:
        raise ValueError("group_arrows must contain distinct leaders of this view")
    if groups and not audit:
        raise ValueError("Enable audit_leaders for group_arrows")
    if set(fig.get("expect", {})) - used:
        raise ValueError(f"Unexpected reference in expect for figure {fig['number']}")
    return used


def validate(plan, aliases, only=None):
    parts = plan["parts"]
    if plan.get("reference_scheme") not in (None, "module4"):
        raise ValueError("Omit reference_scheme or use module4")
    modular = plan.get("reference_scheme") == "module4"
    audit = plan.get("audit_leaders", False)
    if type(audit) is not bool:
        raise ValueError("audit_leaders must be a boolean")
    _check_parts(parts, modular)
    figures = plan["figures"]
    used, pages = set(), []
    for i, fig in enumerate(figures, 1):
        if type(fig["number"]) is not int or fig["number"] != i:
            raise ValueError("Expected consecutive figure numbers from 1")
        if not isinstance(fig.get("caption"), str) or not fig["caption"].strip():
            raise ValueError(f"Missing caption for figure {i}")
        page = fig.get("page", i)
        if type(page) is not int or page <= 0 or (pages and page < pages[-1]):
            raise ValueError(f"Invalid page for figure {i}")
        pages.append(page)
        _check_geometry(fig, aliases)
        used.update(_check_leaders(fig, parts, audit))
    if not figures or (only and not set(only) <= set(range(1, len(figures) + 1))):
        raise ValueError("No figures or --only contains unknown figures")
    if modular and used != set(parts):
        raise ValueError(f"References absent from sheets: {sorted(set(parts) - used)}")


def check_index(info, count):
    index = info["index"]
    if type(index) is not int or not 1 <= index <= count:
        raise ValueError(f"Invalid 1-based catalog index {index!r}")
    _vector(info.get("bbox"), (6,), "bbox")
    return index - 1
