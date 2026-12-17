#!/usr/bin/env python3
"""Graphics Library: one database of every image the weather graphics make or use.

    python tools/build_library.py              scan output/latest_rickywx + the image assets
    python tools/build_library.py --all-runs   also list the dated run folders (output/YYYY-MM-DD_HHMM)

Writes
    library/graphics_library.json   the database (images + catalog of every graphic the scripts can make)
    library/graphics_library.js     the same data for "Graphics Library.html" (works by double-click, no server)

Reads library/catalog.json (what each graphic is, its data source, when it's made, which outputs are maps).
Standard library + Pillow only. Safe to run any time; it never touches the images.
"""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from wxgfx import folders  # noqa: E402

try:
    from PIL import Image
except ImportError:  # dimensions are optional
    Image = None

LIB = ROOT / "library"
SIZE_DIMS = {"wide": (1920, 1080), "vertical": (1080, 1920), "post": (1080, 1350), "square": (1080, 1080)}
VARIANTS = ((" Full Screen", "full"), (" Big Text", "big"), ("_full", "full"), ("_big", "big"))


def _rel(p):
    return p.relative_to(ROOT).as_posix()


def _dims(p):
    if Image is None:
        return None
    try:
        with Image.open(p) as im:
            return list(im.size)
    except Exception:
        return None


def _catalog():
    f = LIB / "catalog.json"
    data = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"graphics": []}
    by_title, by_raw = {}, {}
    for g in data["graphics"]:
        for o in g["outputs"]:
            o["title"] = folders.pretty(o["name"].split("/", 1)[-1])
            o["category"] = "Tropical" if o["name"].startswith("Tropical/") else folders.category(o["name"])
            by_title.setdefault((o["category"], o["title"].lower()), (g, o))
            by_raw[o["name"].split("/", 1)[-1].lower()] = (g, o)
        g["category"] = g["outputs"][0]["category"] if g["outputs"] else "More"
        g["title"] = folders.pretty(g["key"]) if g["key"] not in ("outlooks", "tropical_pack") else \
            {"outlooks": "SPC / WPC Outlooks", "tropical_pack": "Hurricane Threat Set"}[g["key"]]
    return data, by_title, by_raw


def _match(stem, category, by_title, by_raw):
    """File stem ('3 Day Rainfall Potential', 'alert_1', 'RRFS Future Radar') -> (graphic, output) from the catalog."""
    hit = by_title.get((category, stem.lower())) or by_raw.get(stem.lower())
    if hit:
        return hit
    m = re.match(r"(alert)_(\d+)", stem, re.I)  # latest folder: alert_1.png
    if m:
        return by_raw.get(f"{m.group(1).lower()}_{m.group(2)}", (None, None))
    for (cat, t), v in by_title.items():  # e.g. "Thanksgiving Forecast" -> <holiday>_forecast
        if t.startswith("<holiday>") and stem.lower().endswith("forecast") and cat == category:
            return v
    return None, None


def scan_folder(base, run_label, by_title, by_raw):
    items = []
    if not base.exists():
        return items
    for p in sorted(base.rglob("*.png")):
        parts = p.relative_to(base).parts
        size = "wide"
        cat = parts[0] if len(parts) > 1 else "(top)"
        if len(parts) >= 3 and parts[-2] in folders.SIZE_KEYS:
            size = folders.SIZE_KEYS[parts[-2]]
        elif len(parts) >= 2 and parts[-2].lower() in SIZE_DIMS:  # flat layout: vertical/ post/ square/
            size, cat = parts[-2].lower(), (parts[0] if len(parts) > 2 else "(top)")
        stem, variant = p.stem, "standard"
        for tag, v in VARIANTS:
            if stem.endswith(tag):
                stem, variant = stem[: -len(tag)], v
        g, o = _match(stem, cat, by_title, by_raw)
        st = p.stat()
        items.append({
            "path": _rel(p), "file": p.name, "title": stem + {"full": " (Full Screen)", "big": " (Big Text)"}.get(variant, ""),
            "category": cat, "size": size, "variant": variant, "run": run_label,
            "dims": _dims(p) or list(SIZE_DIMS.get(size, (0, 0))), "bytes": st.st_size,
            "modified": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="minutes"),
            "key": g["key"] if g else None, "output": o["name"] if o else None,
            "map": bool(o and o["map"]) or variant in ("full", "big"),
            "source": g["source"] if g else "", "description": g["description"] if g else "",
        })
    return items


def scan_assets():
    """Images the graphics draw with: logo, storm/holiday icons, coastline raster."""
    items = []
    groups = [(ROOT / "logo.png", "Branding"), (ROOT / "wxgfx" / "data" / "storm_icons", "Storm Icons"),
              (ROOT / "wxgfx" / "data" / "holiday_icons", "Holiday Icons (Twemoji, CC-BY 4.0)"),
              (ROOT / "wxgfx" / "data", "Map Data")]
    seen = set()
    for src, label in groups:
        files = [src] if src.is_file() else sorted(src.glob("*.png")) if src.exists() else []
        for p in files:
            if p in seen:
                continue
            seen.add(p)
            st = p.stat()
            items.append({"path": _rel(p), "file": p.name, "title": p.stem, "category": label, "size": "asset",
                          "variant": "asset", "run": "assets", "dims": _dims(p) or [0, 0], "bytes": st.st_size,
                          "modified": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="minutes"),
                          "key": None, "output": None, "map": label == "Map Data", "source": "", "description": ""})
    return items


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all-runs", action="store_true", help="also index the dated run folders")
    args = ap.parse_args()
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    data, by_title, by_raw = _catalog()
    latest = ROOT / "output" / (cfg.get("latest_folder") or "latest_rickywx")
    images = scan_folder(latest, "latest", by_title, by_raw)
    runs = sorted((d for d in (ROOT / "output").glob("*") if re.fullmatch(r"\d{4}-\d{2}-\d{2}_\d{4}", d.name)), reverse=True) \
        if (ROOT / "output").exists() else []
    if args.all_runs:
        for d in runs:
            images += scan_folder(d, d.name, by_title, by_raw)
    images += scan_assets()
    # which catalog outputs exist right now (in latest)
    have = {(i["key"], i["output"]) for i in images if i["run"] == "latest"}
    enabled = set(cfg.get("graphics") or [])
    for g in data["graphics"]:
        g["enabled"] = g["key"] in enabled
        for o in g["outputs"]:
            o["available"] = (g["key"], o["name"]) in have
    for n, i in enumerate(images):
        i["id"] = n
    db = {"built": datetime.now().isoformat(timespec="seconds"), "root": str(ROOT), "latest_folder": _rel(latest),
          "runs": [d.name for d in runs], "counts": {
              "images": sum(1 for i in images if i["run"] != "assets"), "assets": sum(1 for i in images if i["run"] == "assets"),
              "graphic_types": len(data["graphics"]), "outputs_possible": sum(len(g["outputs"]) for g in data["graphics"]),
              "map_images": sum(1 for i in images if i["map"] and i["run"] != "assets")},
          "graphics": data["graphics"], "images": images}
    LIB.mkdir(exist_ok=True)
    (LIB / "graphics_library.json").write_text(json.dumps(db, indent=1), encoding="utf-8")
    (LIB / "graphics_library.js").write_text("window.WX_LIBRARY = " + json.dumps(db) + ";\n", encoding="utf-8")
    c = db["counts"]
    print(f"Graphics Library: {c['images']} images ({c['map_images']} map/earth), {c['assets']} assets, "
          f"{c['graphic_types']} graphic types / {c['outputs_possible']} possible outputs -> {_rel(LIB / 'graphics_library.json')}")


if __name__ == "__main__":
    main()
