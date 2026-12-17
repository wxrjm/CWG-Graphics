#!/usr/bin/env python3
"""NOAA RRFS model frames for Weather Map Studio's "+ Add data" layers.

Reuses the graphics scripts' own RRFS download code (wxgfx.models: newest cycle lookup, .idx byte-range downloads of just
the wanted fields, ecCodes decoding) and draws each forecast hour as a transparent PNG in the same color bins the
graphics use (radar = the RRFS Future Radar scale, gusts/wind = the gust scale, rain = the NWS precipitation scale).

    rrfs_frames(kind, box, hours)  -> {"model": "RRFS", "kind", "cycle", "frames": [{"valid", "png", "bounds"}], "note"}
        kind  = "refc" (simulated reflectivity) | "rain" (running total) | "gust" | "wind"
        box   = (west, east, south, north) degrees
        hours = how far ahead (reflectivity: up to 18, the others up to 60)

Command line test:  python tools/rrfs_frames.py refc -78.5 -74.5 35 38.5 12
Needs what the RRFS graphics already need: numpy, Pillow, eccodes.
"""
import base64
import io
import json
import math
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_CACHE = {}           # (kind, cycle, box, hours) -> result, so re-adding a layer or reloading a scene is instant
_LOCK = threading.Lock()
STEP = 3              # the RRFS conus 2dfld product is written every 3 hours
PROD = "2dfld"


def _bins(kind):
    from wxgfx import models, outlooks
    if kind == "refc":
        return models.RADAR_BINS
    if kind in ("gust", "wind"):
        return models.GUST_BINS
    return outlooks.QPF_COLORS


def _png(la, lo, vals, bins, box, alpha=215):
    """Splat the (curvilinear) model grid onto a Web-Mercator image of `box`; values under the first bin are clear."""
    import numpy as np
    from PIL import Image, ImageFilter
    w, e, s, n = box
    W = int(min(1400, max(320, (e - w) / 0.02)))
    merc = lambda lat: np.log(np.tan(np.pi / 4 + np.radians(np.clip(lat, -85, 85)) / 2))
    ms, mn = float(merc(s)), float(merc(n))
    H = max(10, int(round(W * (mn - ms) / math.radians(e - w))))
    x = (lo - w) / (e - w) * W
    y = (mn - merc(la)) / (mn - ms) * H
    thr = np.array([b[0] for b in bins], float)
    cols = np.array([[*b[1], alpha] for b in bins], np.uint8)
    v = np.asarray(vals, float)
    ok = np.isfinite(v) & (v >= thr[0]) & (x >= -2) & (x < W + 2) & (y >= -2) & (y < H + 2)
    idx = np.clip(np.searchsorted(thr, v[ok], side="right") - 1, 0, len(bins) - 1)
    xs, ys, cs = x[ok], y[ok], cols[idx]
    img = np.zeros((H, W, 4), np.uint8)
    # source points are ~3 km apart; the image is ~2 km per pixel, so paint each point as a small block (no holes)
    rad = max(1, int(math.ceil(3.2 / (111.0 * (e - w) / W * math.cos(math.radians((s + n) / 2))) / 2)))
    for dy in range(-rad, rad + 1):
        for dx in range(-rad, rad + 1):
            xi = np.round(xs).astype(int) + dx
            yi = np.round(ys).astype(int) + dy
            m = (xi >= 0) & (xi < W) & (yi >= 0) & (yi < H)
            img[yi[m], xi[m]] = cs[m]
    im = Image.fromarray(img, "RGBA").filter(ImageFilter.ModeFilter(3))  # tidy the speckle at band edges
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def rrfs_frames(kind, box, hours, debug=False):
    import numpy as np
    from wxgfx import models
    if kind not in ("refc", "rain", "gust", "wind"):
        raise ValueError("kind must be refc, rain, gust or wind")
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    ua = cfg["user_agent"]
    bases = cfg.get("rrfs_bases") or models.RRFS_BASES
    cache = ROOT / "cache" / "rrfs"
    cache.mkdir(parents=True, exist_ok=True)
    w, e, s, n = box
    span = max(e - w, n - s)
    stride = 1 if span <= 8 else 2 if span <= 18 else 3 if span <= 30 else 4
    now = datetime.now(timezone.utc)
    if kind == "refc":  # hourly cycles reach 18 h
        hours = max(STEP, min(int(hours), 18))
        cycles = tuple(range(24))
    else:               # 00/06/12/18Z go out to 84 h
        hours = max(STEP, min(int(hours), 60))
        cycles = (0, 6, 12, 18)
    lead = lambda d: int(math.ceil(d.total_seconds() / 3600 / STEP) * STEP)
    base, cyc, fa, fb = models._find_cycle(now, bases, ua, PROD, cycles, lead, hours, debug=debug)
    key = (kind, cyc.isoformat(), tuple(round(v, 2) for v in box), hours)
    with _LOCK:
        if key in _CACHE:
            return _CACHE[key]
    bins = _bins(kind)
    frames, total, note = [], None, ""
    for f in range(fa, fb + 1, STEP):
        if kind == "refc":
            m = models._rrfs_msgs(base, cyc, PROD, f, [("v", "REFC", "entire atmosphere", None)], ua, cache, box, stride, debug)
            if "v" not in m:
                continue
            valid, la, lo, v = m["v"]
        elif kind == "gust":
            m = models._rrfs_msgs(base, cyc, PROD, f, [("v", "GUST", "surface", None)], ua, cache, box, stride, debug)
            if "v" not in m:
                continue
            valid, la, lo, v = m["v"]
            v = v * 2.23694
        elif kind == "wind":
            m = models._rrfs_msgs(base, cyc, PROD, f, [("u", "UGRD", "10 m above ground", None), ("v", "VGRD", "10 m above ground", None)],
                                  ua, cache, box, stride, debug)
            if "u" not in m or "v" not in m:
                continue
            valid, la, lo, _ = m["u"]
            v = np.hypot(m["u"][3], m["v"][3]) * 2.23694
        else:  # rain: running total from the first frame
            if f == fa:
                continue
            m = models._rrfs_msgs(base, cyc, PROD, f, [("v", "APCP", "surface", rf"^{f - STEP}-{f} hour acc fcst")], ua, cache, box, stride, debug)
            if "v" not in m:  # some files only carry 0-N hour totals
                m2 = models._rrfs_msgs(base, cyc, PROD, f, [("v", "APCP", "surface", rf"^0-{f} hour acc fcst")], ua, cache, box, stride, debug)
                m0 = models._rrfs_msgs(base, cyc, PROD, f - STEP, [("v", "APCP", "surface", rf"^0-{f - STEP} hour acc fcst")], ua, cache, box,
                                       stride, debug) if f - STEP > 0 else {}
                if "v" not in m2:
                    continue
                valid, la, lo, a = m2["v"]
                m = {"v": (valid, la, lo, a - (m0["v"][3] if "v" in m0 else 0))}
            valid, la, lo, bucket = m["v"]
            total = (0 if total is None else total) + np.clip(np.nan_to_num(bucket), 0, None) / 25.4
            v = total
        frames.append({"valid": valid.isoformat().replace("+00:00", "Z"), "png": _png(la, lo, v, bins, box),
                       "bounds": [[s, w], [n, e]]})
    if kind == "rain":
        note = "Running total since " + f"{cyc + timedelta(hours=fa):%Y-%m-%d %H:%MZ}"
    if not frames:
        raise RuntimeError(f"RRFS {kind} fields not found in the {cyc:%HZ} run")
    res = {"model": "RRFS", "kind": kind, "cycle": cyc.isoformat().replace("+00:00", "Z"), "step_hours": STEP, "frames": frames, "note": note}
    with _LOCK:
        if len(_CACHE) > 24:
            _CACHE.clear()
        _CACHE[key] = res
    return res


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 6:
        print(__doc__)
        sys.exit(1)
    t = time.time()
    r = rrfs_frames(a[0], tuple(map(float, a[1:5])), int(a[5]), debug=True)
    print(f"{r['model']} {r['kind']} cycle {r['cycle']}: {len(r['frames'])} frames in {time.time() - t:.1f}s")
