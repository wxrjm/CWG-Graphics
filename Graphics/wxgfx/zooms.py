"""Local zoom maps for each CWG coverage area (Charlotte Metro, Greensboro, Raleigh, Wilmington, Asheville,
Outer Banks, NC Mountains): close-up map on the left, every labelled town ranked in a panel on the right.

  zoom__<area>__highs_dayN   NDFD high temperatures
  zoom__<area>__lows_dayN    NDFD low temperatures
  zoom__<area>__pop_dayN     NDFD chance of rain (12-hour max)
  zoom__<area>__gust_dayN    NDFD peak wind gusts
  zoom__<area>__qpf          WPC rainfall forecast (the longest period that's on, e.g. Days 1-3)
  zoom__<area>__spc_day1     SPC Day 1 severe outlook
  zoom__<area>__snow         NDFD snowfall forecast (only the areas in "zoom_snow_areas", default NC Mountains;
                             made only when snow is in the forecast, unless "snow_map_always" is on)

Config: "zooms" (which areas), "zoom_products" (which of the above), "zoom_days" (how many days of the NDFD ones).
Data comes from pkg["_fields"] (NDFD daily grids) and pkg["_outlooks"] (SPC / WPC), the same data the statewide maps use.
"""
import math
from datetime import timedelta

from . import ndfdmap, newgfx, outlooks, region, statemaps
from .theme import C, Canvas, z

PRODUCTS = ["highs", "lows", "pop", "gust", "qpf", "spc", "snow"]


def _layout(cv):
    """Wide: map left, town list right.  Tall / square: map across the top, list below if there's room."""
    if cv.W >= 1500:
        return (70, 214, 840, 790), (940, 214, cv.W - cv.M - 940, 690)
    mh = int((cv.W - 2 * cv.M) * (1.0 if cv.H > 1500 else 0.78))
    return (cv.M, 214, cv.W - 2 * cv.M, mh), None


def _panel(cv, box, title, rows):
    """rows: [(name, value text, color)] ranked already."""
    if not box:
        return
    px, py, pw_, ph_ = box
    cv.rect(px, py, pw_, ph_, C["panel"], r=18)
    cv.text(px + 26, py + 24, title, 21, "bold", C["muted"], anchor="lt")
    rows = rows[:16]
    if not rows:
        cv.text(px + pw_ / 2, py + ph_ / 2, "NOTHING TO SHOW", 26, "bold", C["muted"], anchor="mm")
        return
    half = (len(rows) + 1) // 2
    cw_ = (pw_ - 52 - 30) / 2
    rh = min(62, (ph_ - 80) / max(half, 1) - 8)
    for i, (n, txt, col) in enumerate(rows):
        c_, k = divmod(i, half)
        x = px + 26 + c_ * (cw_ + 30)
        y = py + 66 + k * (rh + 8)
        cv.rect(x, y, cw_, rh, C["panel_hi"], r=10)
        cv.rect(x, y, 8, rh, (*col, 255) if col else C["muted"], r=3)
        cv.text(x + 24, y + rh / 2, n.upper(), 19, "bold", anchor="lm", maxw=cw_ - 130)
        cv.text(x + cw_ - 16, y + rh / 2, txt, 27, "bold", anchor="rm")


def _bin_color(bins, v):
    col = None
    for t, c in bins:
        if v >= t:
            col = c
    return col


def _day_word(d, today):
    return "TODAY" if d == today else "TOMORROW" if d == today + timedelta(days=1) else d.strftime("%A").upper()


def _field(cfg, pkg, zone, slug, key, d, today, idx):
    fd = pkg["_fields"]
    view = zone["view"]
    mk = lambda grid: {"lat": fd["lat"], "lon": fd["lon"], "val": grid}
    g = fd[key][d]
    import numpy as np
    date_txt = f"{_day_word(d, today)}, {d.strftime('%b').upper()} {d.day}"
    if key in ("highs", "lows"):
        word = "HIGH" if key == "highs" else "LOW"
        vals = newgfx._crop(mk(g), view, pad=0.3)["val"]
        lo_ = 5 * math.floor(float(np.nanpercentile(vals, 2)) / 5)
        hi_ = max(5 * math.ceil(float(np.nanpercentile(vals, 98)) / 5), lo_ + 10)
        bins = [(t, statemaps.temp_color(t + 1)) for t in range(lo_ - 10, hi_ + 11, 1)]
        bins[0] = (-999, bins[0][1])
        title, fmt = f"{word} TEMPERATURES", (lambda v: f"{round(v)}°")
        color = lambda v: statemaps.temp_color(v)
        legend = lambda cv, lo_=lo_, hi_=hi_, word=word: newgfx._temp_bar(cv, lo_, hi_, f"{word} TEMPERATURE (°F)")
        ptitle, min_label = f"{word}S BY TOWN", None
    elif key == "pop":
        g = np.round(g / 10.0) * 10.0
        bins, title = newgfx.POP_BINS, "CHANCE OF RAIN"
        fmt, color = (lambda v: f"{int(10 * round(v / 10))}%"), (lambda v: _bin_color(newgfx.POP_BINS, v))
        legend = lambda cv: newgfx._bar_legend(cv, newgfx.POP_BINS, "%", "CHANCE OF RAIN (%)  ·  UNDER 20% NOT SHADED")
        ptitle, min_label = "RAIN CHANCE BY TOWN", None
    else:  # gust
        bins, title = ndfdmap.WIND_BINS, "WIND GUSTS"
        fmt, color = (lambda v: f"{int(5 * round(v / 5))}"), (lambda v: _bin_color(ndfdmap.WIND_BINS, v))
        legend = lambda cv: newgfx._bar_legend(cv, ndfdmap.WIND_BINS, "MPH", "PEAK WIND GUST (MPH)")
        ptitle, min_label = "PEAK GUSTS BY TOWN (MPH)", None

    def after(cv, cities):
        rows = []
        for n, la, lo, tier, t in cities:
            if not t:
                continue
            v = newgfx._at(mk(g), lo, la)
            if v is not None:
                rows.append((n, t, color(v), v))
        rows.sort(key=lambda r: -r[3])
        _panel(cv, _layout(cv)[1], ptitle, [r[:3] for r in rows])

    return newgfx._field_graphic(
        cfg, pkg, title, f"{zone['name']}  ·  {date_txt}  ·  NWS NDFD", mk(g), bins, "", "", fmt, "NWS NDFD",
        view=view, tags=False, city_pool=zone["cities"], smooth=1, region=lambda cv: _layout(cv)[0], after=after,
        legend=legend, min_label=min_label, states=region.ZOOM_STATES, label_scale=1.25)


def _layers_graphic(cfg, pkg, zone, title, sub, layers, city_vals, ptitle, rows, legend):
    cv = Canvas(cfg)
    cv.header(title, sub)
    mx, my, mw, mh = _layout(cv)[0]
    lay = statemaps.stencil_map(mw, mh, cfg, layers=layers, cities=city_vals, tags=False, alpha=0.9,
                                view=zone["view"], states=region.ZOOM_STATES, label_scale=1.25)
    from .alertmap import _paste_rounded
    _paste_rounded(cv, lay, mx, my)
    _panel(cv, _layout(cv)[1], ptitle, rows)
    legend(cv)
    cv.footer(pkg)
    return cv


def _qpf(cfg, pkg, zone):
    maps = dict((pkg.get("_outlooks") or {}).get("qpf_maps") or {})
    if not maps:
        return None
    period = max(maps, key=lambda p: (p in ("1-3",), int(p.split("-")[-1]) if p.split("-")[-1].isdigit() else 0))
    feats = maps[period].get("features") or []
    if not feats:
        return None
    a, _, b = period.partition("-")
    span = f"DAYS {a}-{b} TOTAL" if b else f"DAY {a} TOTAL"
    vals = sorted({f["value"] for f in feats})
    cities, rows = [], []
    for n, la, lo, tier in zone["cities"]:
        inside = [f["value"] for f in feats if outlooks.contains(f["polys"], lo, la)]
        v = max(inside) if inside else 0.0
        txt = statemaps._qpf_range(v, vals) if v else '<0.1"'
        cities.append((n, la, lo, tier, txt))
        rows.append((n, txt, outlooks.qpf_color(v) if v else None, v))
    rows.sort(key=lambda r: -r[3])
    layers = [(outlooks.qpf_color(f["value"]), f["polys"]) for f in sorted(feats, key=lambda f: f["value"])]
    chips = [(tuple(c), f'{t:g}"') for t, c in outlooks.QPF_COLORS if t in (0.1, 0.25, 0.5, 1, 1.5, 2, 3, 4, 6)]
    legend = lambda cv: newgfx._chips(cv, cv.W - cv.M, cv.H - 130, chips, "RAINFALL (INCHES)")
    return _layers_graphic(cfg, pkg, zone, "RAINFALL FORECAST", f"{zone['name']}  ·  {span}  ·  WPC",
                           layers, cities, "RAINFALL BY TOWN", [r[:3] for r in rows], legend)


def _spc(cfg, pkg, zone):
    feats = ((pkg.get("_outlooks") or {}).get("spc") or {}).get(1) or ((pkg.get("_outlooks") or {}).get("spc") or {}).get("1")
    if feats is None:
        return None
    cats = outlooks.SPC_CATS
    shown = [f for f in feats if f["level"] > 0]
    cities, rows = [], []
    for n, la, lo, tier in zone["cities"]:
        lv = max([f["level"] for f in shown if outlooks.contains(f["polys"], lo, la)] or [0])
        c = next((c for c in cats if c[0] == lv), None) if lv else None
        txt = c[1].upper() if c else "NONE"
        cities.append((n, la, lo, tier, None))
        rows.append((n, txt, statemaps._rgb(c[3]) if c else None, lv))
    rows.sort(key=lambda r: -r[3])
    layers = [(statemaps._rgb(f["color"]), f["polys"]) for f in sorted(shown, key=lambda f: f["level"])]
    chips = [(statemaps._rgb(c[3]), f"{c[0]} {c[1]}") for c in cats if c[0]]
    legend = lambda cv: newgfx._chips(cv, cv.W - cv.M, cv.H - 130, chips, "SPC RISK LEVEL")
    return _layers_graphic(cfg, pkg, zone, "SEVERE WEATHER OUTLOOK", f"{zone['name']}  ·  DAY 1  ·  SPC",
                           layers, cities, "SEVERE RISK BY TOWN", [r[:3] for r in rows], legend)


def _snow(cfg, pkg, zone):
    """NDFD snowfall total for the next snow_hours, zoomed on one area (None when there's no snow to show)."""
    import numpy as np
    fd = pkg["_fields"]
    snow = fd.get("snow")
    if snow is None:
        return None
    mk = {"lat": fd["lat"], "lon": fd["lon"], "val": snow}
    crop = newgfx._crop(mk, zone["view"], pad=0.3)["val"]
    mx = float(np.nanmax(crop)) if crop.size else 0.0
    if mx < cfg.get("snow_map_min", 0.1) and not cfg.get("snow_map_always"):
        return None
    tz = pkg.get("tz") or None
    end = fd.get("snow_end")
    when = ""
    if end is not None:
        try:
            when = f"  ·  THROUGH {end.astimezone(tz).strftime('%a %b %-d').upper()}" if tz else f"  ·  THROUGH {end.strftime('%a %b %-d').upper()}"
        except Exception:
            when = ""
    bins = ndfdmap.SNOW_BINS
    fmt = lambda v: ndfdmap._snow_txt(v).replace("UNDER", "<") if v and v >= 0.1 else "0\""
    color = lambda v: _bin_color(bins, v)

    def after(cv, cities):
        rows = []
        for n, la, lo, tier, t in cities:
            v = newgfx._at(mk, lo, la)
            if v is not None and v >= 0.1:
                rows.append((n, t, color(v), v))
        rows.sort(key=lambda r: -r[3])
        _panel(cv, _layout(cv)[1], "SNOWFALL BY TOWN", [r[:3] for r in rows])

    legend = lambda cv: newgfx._bar_legend(cv, bins, "IN", "SNOWFALL (IN)")
    return newgfx._field_graphic(
        cfg, pkg, "SNOWFALL FORECAST", f"{zone['name']}{when}  ·  NWS NDFD", mk, bins, "", "", fmt, "NWS NDFD",
        view=zone["view"], tags=False, city_pool=zone["cities"], smooth=1, region=lambda cv: _layout(cv)[0], after=after,
        legend=legend, min_label=None, states=region.ZOOM_STATES, label_scale=1.25)


def zoom_graphics(pkg, cfg):
    fd = pkg.get("_fields") or {}
    want = cfg.get("zoom_products") or PRODUCTS
    ndays = cfg.get("zoom_days", 1)
    today = newgfx._today(pkg, cfg)
    out = []
    for slug, zone in region.zooms(cfg):
        if zone.get("only_7day"):
            continue
        if "lat" in fd:
            for key in ("highs", "lows", "pop", "gust"):
                if key not in want:
                    continue
                for i, d in enumerate(sorted(fd.get(key) or {})[:ndays], 1):
                    out.append((f"zoom__{slug}__{key}_day{i}", _field(cfg, pkg, zone, slug, key, d, today, i)))
        if "snow" in want and "lat" in fd and slug in (cfg.get("zoom_snow_areas") or ["nc_mountains"]):
            cv = _snow(cfg, pkg, zone)
            if cv:
                out.append((f"zoom__{slug}__snow", cv))
        if "qpf" in want:
            cv = _qpf(cfg, pkg, zone)
            if cv:
                out.append((f"zoom__{slug}__qpf", cv))
        if "spc" in want:
            cv = _spc(cfg, pkg, zone)
            if cv:
                out.append((f"zoom__{slug}__spc_day1", cv))
    return out or None


def regional_7day_graphics(pkg, cfg):
    """One 7-day per zoom area, from that area's own NWS point forecast (run.py builds pkg["_regional"])."""
    from . import graphics
    out = []
    for slug, zone in region.zooms(cfg):
        p = (pkg.get("_regional") or {}).get(slug)
        if p:
            out.append((f"7day__{slug}", graphics.seven_day(p, cfg)))
    return out or None
