"""Render local STEP sections and circular details from a JSON plan."""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

import OCP

from local_section import geometry as geom
from local_section.plan import check_index, load, validate


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def selected(step, ids, aliases, rows):
    shapes = geom.read_step(step)
    for key in ids:
        if key in rows:
            continue
        info = aliases[key]
        name, shape = shapes[check_index(info, len(shapes))]
        if (
            name != info["name"]
            or max(abs(x - y) for x, y in zip(geom.box(shape), info["bbox"])) > 0.001
        ):
            raise ValueError(
                f"STEP occurrence changed: {key}. Regenerate catalog and check anchors."
            )
        rows[key] = shape


def cached(cache, key, compute):
    if not cache:
        return compute()
    raw = json.dumps(key, sort_keys=True).encode("utf-8")
    dest = cache / (hashlib.sha256(raw).hexdigest() + ".json")
    if dest.is_file():
        return load(dest)
    result = compute()
    dest.write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")
    return result


def compute(plan, aliases, version, cache, only):
    # Reuse HLR when only layout or leader positions have changed.
    layout = {
        "number",
        "caption",
        "group_arrows",
        "leaders",
        "marks",
        "weight",
        "page",
        "center",
        "raise_caption",
        "shoulder_labels",
        "expect",
    }
    rows, data = {}, []
    for cfg in plan["figures"]:
        i = cfg["number"]
        if only and i not in only:
            continue
        print("Fig", i, flush=True)
        selected(plan["step"], cfg["ids"], aliases, rows)
        key = [version, {k: v for k, v in cfg.items() if k not in layout}]
        d = cached(cache, key, lambda: geom.generate(rows, cfg))
        print(
            "  lines",
            len(d["lines"]),
            "hatch",
            len(d["hatch"]),
            "scale",
            round(d["scale"], 3),
            flush=True,
        )
        if plan.get("audit_leaders") and cfg.get("leaders"):
            audit_key = [key, cfg["leaders"], cfg["expect"]]
            hits = cached(cache, audit_key, lambda: geom.audit_anchors(rows, cfg, d))
            d["hits"] = hits
            print("  endpoints", [(r["num"], r["body"]) for r in hits], flush=True)
        data.append((cfg, d))
    return data


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path, help="Plan JSON (or STEP for --catalog)")
    ap.add_argument("--catalog", type=Path, help="Write the occurrence catalog as JSON and stop")
    ap.add_argument(
        "--out",
        type=Path,
        default=Path("section-output"),
        help="Directory for the booklet, editable sheets and checks",
    )
    ap.add_argument("--cache", type=Path, help="Optional trusted local geometry cache")
    ap.add_argument("--only", nargs="+", type=int, help="Render only these figure numbers")
    ap.add_argument("--compute-only", action="store_true", help="Skip sheet layout and file output")
    ap.add_argument(
        "--book-images",
        action="store_true",
        help="Also export cropped PNGs without captions, one per figure",
    )
    ap.add_argument("--dpi", default=220, type=int, help="PNG resolution (default 220)")
    args = ap.parse_args()
    if args.dpi <= 0:
        ap.error("--dpi must be positive")
    if args.book_images and (args.compute_only or args.catalog):
        ap.error("--book-images needs a plan and sheet rendering")
    inp = args.input.resolve()
    out = args.out.resolve()
    cache = args.cache.resolve() if args.cache else None
    catalog = args.catalog.resolve() if args.catalog else None
    # Resolve the model, catalog and optional font relative to the plan.
    os.chdir(inp.parent)
    if catalog:
        if catalog.suffix.lower() != ".json" or catalog == inp:
            ap.error("Specify a separate JSON output for --catalog")
        save(catalog, geom.catalog(inp.name))
        return

    plan = load(inp)
    aliases = load(plan["catalog"])
    validate(plan, aliases, args.only)
    src_hash = digest(plan["step"])
    if plan.get("sha256", src_hash) != src_hash:
        raise ValueError("STEP changed, rebuild catalog and check anchors")
    cat_hash = digest(plan["catalog"])
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
    version = [src_hash, cat_hash, digest(geom.__file__), OCP.__version__]
    data = compute(plan, aliases, version, cache, args.only)
    if args.compute_only:
        if any(not hit["ok"] for _, d in data for hit in d.get("hits", [])):
            print("CHECK: leader audit failed", file=sys.stderr)
            return 2
        return 0

    from local_section.sheets import render

    out.mkdir(parents=True, exist_ok=True)
    report = render(out, plan, data, args.dpi, book_images=args.book_images)
    save(
        out / "checks.json",
        dict(
            source_sha256=src_hash,
            catalog_sha256=cat_hash,
            plan_sha256=digest(inp),
            ocp=OCP.__version__,
            partial=len(data) != len(plan["figures"]),
            audit_leaders=plan.get("audit_leaders", False),
            **report,
        ),
    )
    print("Rendered", len(data), "figures. Check leaders, contact modes and legibility visually.")
    if report["issues"]:
        print("CHECK", report["issues"], file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError) as exc:
        sys.exit(f"ERROR: {exc}")
