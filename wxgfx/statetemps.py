"""NC-only and SC-only temperature maps, days 1-3: the state fills the graphic, dozens of town temperatures,
and a short caption with the main story for the mountains / Piedmont / coast (NC) or Upstate / Midlands / coast (SC).

  nc_highs_day1..3, nc_lows_day1..3, sc_highs_day1..3, sc_lows_day1..3
Config: state_single_temps (default true), state_temp_days (default 3).
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from PIL import ImageDraw

from . import regional_cities, statemaps
from .statemaps import _counties, _nearest, stencil_map, temp_color
from .theme import C, Canvas, z

STATE = {
    "NC": {"fips": "37", "name": "NORTH CAROLINA", "view": (-84.45, -75.3, 33.7, 36.75),
           "regions": [("Mountains", lambda lo, la: lo < -81.6), ("Piedmont", lambda lo, la: -81.6 <= lo < -78.4),
                       ("Coast", lambda lo, la: lo >= -78.4)]},
    "SC": {"fips": "45", "name": "SOUTH CAROLINA", "view": (-83.5, -78.3, 31.95, 35.35),
           "regions": [("Upstate", lambda lo, la: lo < -81.3),
                       ("Coast", lambda lo, la: (lo > -80.3 and la < 33.9) or (la < 33.1 and lo > -81.2)),
                       ("Midlands", lambda lo, la: True)]},  # first match wins, so Midlands is "everything else"
}
EXTRA = {
    "NC": [("Elkin", 36.24, -80.85), ("Banner Elk", 36.16, -81.87), ("Sylva", 35.37, -83.23), ("Murphy", 35.09, -84.03),
           ("Franklin", 35.18, -83.38), ("Cherokee", 35.48, -83.31), ("Highlands", 35.05, -83.20), ("Brevard", 35.23, -82.73),
           ("Marion", 35.68, -82.01), ("Asheboro", 35.71, -79.81), ("Pinehurst", 35.20, -79.47), ("Troy", 35.36, -79.89),
           ("Mooresville", 35.58, -80.81), ("Monroe", 34.99, -80.55), ("Laurinburg", 34.77, -79.46), ("Surf City", 34.43, -77.55),
           ("Emerald Isle", 34.68, -77.33), ("Bald Head", 33.86, -77.99), ("Ocean Isle", 33.89, -78.43), ("Calabash", 33.88, -78.57),
           ("Leland", 34.26, -78.05), ("Wallace", 34.74, -77.99), ("Clayton", 35.65, -78.46), ("Mebane", 36.10, -79.27),
           ("Danbury", 36.40, -80.21), ("Roxboro", 36.39, -78.98), ("Norlina", 36.45, -78.21), ("Windsor", 35.99, -76.95),
           ("Avon", 35.35, -75.51), ("Bath", 35.47, -76.81), ("Nags Head", 35.96, -75.62), ("Elizabeth City", 36.30, -76.22),
           ("Columbus", 35.25, -82.20), ("Hot Springs", 35.89, -82.83), ("Newland", 36.08, -81.93), ("Pittsboro", 35.72, -79.18),
           ("Fairfield", 35.58, -76.25), ("Todd", 36.38, -81.59), ("St. Pauls", 34.81, -78.97), ("Kinston", 35.26, -77.58)],
    "SC": [("Clemson", 34.68, -82.84), ("Hartsville", 34.37, -80.07), ("Dillon", 34.42, -79.37), ("Lake City", 33.87, -79.76),
           ("Summerville", 33.02, -80.18), ("Bamberg", 33.30, -81.03), ("Barnwell", 33.24, -81.36), ("Hampton", 32.87, -81.11),
           ("Pageland", 34.77, -80.39), ("Saluda", 34.00, -81.78), ("Edgefield", 33.79, -81.93), ("Abbeville", 34.18, -82.38),
           ("Laurens", 34.50, -82.01), ("Pickens", 34.88, -82.71), ("Bishopville", 34.22, -80.25), ("Manning", 33.70, -80.21),
           ("Mount Pleasant", 32.83, -79.83), ("Folly Beach", 32.66, -79.94), ("Edisto Beach", 32.49, -80.30),
           ("Murrells Inlet", 33.55, -79.04), ("North Myrtle Beach", 33.82, -78.68), ("Lake Wylie", 35.10, -81.03)],
}
TIER1 = {"Elizabeth City", "Charlotte", "Raleigh", "Greensboro", "Wilmington", "Asheville", "Columbia", "Charleston", "Greenville SC",
         "Myrtle Beach", "Durham", "Winston-Salem", "Fayetteville", "Spartanburg", "Hilton Head", "Florence", "Boone"}


def _towns(st):
    """[(name, lat, lon, tier)] for one state: the regional list, plus extra small towns."""
    base = regional_cities._NC if st == "NC" else regional_cities._SC
    out, seen = [], set()
    for c in list(base) + [(n, la, lo, 2) for n, la, lo in EXTRA[st]]:
        nm = c[0].replace(" NC", "").replace(" SC", "")
        if nm.lower() in seen:
            continue
        seen.add(nm.lower())
        out.append((nm, c[1], c[2], 1 if (c[0] in TIER1 or nm in TIER1) else 2))
    out.sort(key=lambda c: c[3])
    return out


def _region_of(st, lon, lat):
    for name, test in STATE[st]["regions"]:
        if test(lon, lat):
            return name
    return STATE[st]["regions"][-1][0]


def _range_words(lo, hi, rnd=round):
    lo, hi = rnd(lo), rnd(hi)
    return f"{lo}°" if lo == hi else f"{lo}–{hi}°"


def _decade(v):
    return f"{int(v // 10) * 10}s"


def caption(st, kind, vals_by_region):
    """vals_by_region: {region: [temps]} -> the short story under the map."""
    names = [r for r, _ in STATE[st]["regions"] if vals_by_region.get(r)]
    mins = {r: min(vals_by_region[r]) for r in names}
    maxs = {r: max(vals_by_region[r]) for r in names}
    means = {r: sum(vals_by_region[r]) / len(vals_by_region[r]) for r in names}
    allmin, allmax = min(mins.values()), max(maxs.values())
    warm, cool = max(means, key=means.get), min(means, key=means.get)
    low = lambda r: r.lower() if r != "Coast" else "coast"
    the = lambda r: ("the " + low(r)) if r in ("Mountains", "Piedmont", "Coast") else low(r)
    on = lambda r: "on the coast" if r == "Coast" else "in " + the(r)
    join = lambda rs: " and ".join(rs) if len(rs) < 3 else ", ".join(rs[:-1]) + " and " + rs[-1]
    if kind == "lows":
        frz = [r for r in names if mins[r] <= 32]
        frost = [r for r in names if 32 < mins[r] <= 36]
        if len(frz) == len(names):
            first = f"Freezing temperatures statewide, down to {round(allmin)}°."
        elif frz:
            first = f"Freezing in {join([the(r) for r in frz])}, down to {round(min(mins[r] for r in frz))}°."
        elif frost:
            first = f"Frost possible in {join([the(r) for r in frost])}."
        else:
            first = "No freeze expected. Lows stay in the " + _decade(allmin) + (f" to {_decade(allmax)}" if _decade(allmin) != _decade(allmax) else "") + "."
        second = f"Mildest {on(warm)}, near {round(maxs[warm])}°." if means[warm] - means[cool] >= 4 else "Lows are similar statewide."
    else:
        first = f"Warmest {on(warm)}, up to {round(allmax)}°." if means[warm] - means[cool] >= 4 else f"Highs near {round(allmax)}° statewide."
        second = (f"{'The coast' if cool == 'Coast' else the(cool).capitalize()} {'stays' if cool == 'Coast' else 'stay' if cool == 'Mountains' else 'stays'} coolest, {_range_words(mins[cool], maxs[cool])}."
                  if means[warm] - means[cool] >= 4 else "Very little difference from region to region.")
    return f"{first} {second}"


def _crop(td, grid, view):
    import numpy as np
    w, e, s, n = view
    m = (td["lon"] >= w - 3) & (td["lon"] <= e + 3) & (td["lat"] >= s - 3) & (td["lat"] <= n + 3)
    r, c = np.where(m)
    sl = (slice(r.min(), r.max() + 1), slice(c.min(), c.max() + 1))
    return td["lat"][sl], td["lon"][sl], grid[sl]


def _label(kind, date, today):
    if kind == "highs":
        nm = "TODAY" if date == today else "TOMORROW" if date == today + timedelta(days=1) else date.strftime("%A").upper()
        return "AFTERNOON HIGHS", nm
    night = date - timedelta(days=1)  # a low "for" the 15th is the night of the 14th
    nm = "TONIGHT" if night == today else night.strftime("%A").upper() + " NIGHT"
    return "OVERNIGHT LOWS", nm


def _graphic(st, td, kind, date, pkg, cfg):
    from .ndfdmap import _cell_painter
    import math
    info = STATE[st]
    view = tuple(cfg.get(f"{st.lower()}_temp_view") or info["view"])
    lat, lon, grid = _crop(td, td[kind][date], view)
    bins = [(t - 0.01 if t > 0 else -999, temp_color(t + 1)) for t in range(-10, 121, 2)]
    bins[0] = (-999, bins[0][1])
    paint = _cell_painter({"lat": lat, "lon": lon, "val": grid}, bins, alpha=255, smooth=1)
    states = {info["fips"]: st}
    cities = []
    for name, la, lo, tier in _towns(st):
        v = _nearest(lat, lon, grid, la, lo)
        if v is not None:
            cities.append((name, la, lo, tier, f"{round(v)}°"))
    by_region = {}
    for k in _counties(states):
        v = _nearest(lat, lon, grid, k["lat"], k["lon"])
        if v is not None:
            by_region.setdefault(_region_of(st, k["lon"], k["lat"]), []).append(v)
    allv = [v for vs in by_region.values() for v in vs]
    mn, mxv = round(min(allv)), round(max(allv))
    tz = ZoneInfo(cfg["timezone"])
    today = datetime.fromisoformat(pkg["issued"]).astimezone(tz).date()
    title, when = _label(kind, date, today)
    cv = Canvas(cfg)
    cv.header(title, f"{info['name']}  ·  {when}")
    mx, my, mw, mh = cv.M, 150, cv.W - 2 * cv.M, cv.H - 150 - 28
    statemaps.VALUE_BOOST = 1.2
    try:
        lay = stencil_map(mw, mh, cfg, painter=paint, cities=cities, alpha=0.96, bg=(0, 0, 0, 0), view=view, tags=False,
                          label_scale=1.18 if not cv.tall else 1.0, states=states)
    finally:
        statemaps.VALUE_BOOST = 1.0
    base = cv.img.convert("RGBA")
    base.alpha_composite(lay, (z(mx), z(my)))
    cv.img = base.convert("RGB")
    cv.d = ImageDraw.Draw(cv.img, "RGBA")
    text = caption(st, kind, by_region)
    size = 30 if not cv.tall else 26
    bw = 760 if not cv.tall else cv.W - 2 * cv.M
    lines = cv.wrap(text.upper(), size, "bold", bw - 56)
    bh = len(lines) * (size + 12) + 36
    bx, by = cv.M, cv.H - 76 - bh - (0 if not cv.tall else 112)
    cv.rect(bx, by, bw, bh, (255, 255, 255, 235), r=16)
    cv.rect(bx, by, 10, bh, C["band"] if "band" in C else (21, 88, 190, 255), r=5)
    ly = by - 110
    lo_, hi_ = 10 * math.floor((mn - 3) / 10), 10 * math.ceil((mxv + 3) / 10)
    lw = 420 if not cv.tall else min(cv.W - 2 * cv.M, 560)
    cv.rect(cv.M, ly, lw + 28, 96, (5, 34, 96, 215), r=12)
    statemaps._bar(cv, cv.M + 14, ly + 4, lw, temp_color, lo_, hi_, "°F", list(range(lo_, hi_ + 1, 10)))
    for i, ln in enumerate(lines):
        cv.text(bx + 34, by + 22 + i * (size + 12), ln, size, "bold", (14, 34, 74), anchor="lt")
    cv.footer(pkg, source=statemaps._src(pkg, "NWS NDFD"))
    return cv


def graphics(td, pkg, cfg):
    out = []
    n = cfg.get("state_temp_days", 3)
    for st in ("NC", "SC"):
        for kind in ("highs", "lows"):
            for i, d in enumerate(sorted(td[kind])[:n], 1):
                out.append((f"{st.lower()}_{kind}_day{i}", _graphic(st, td, kind, d, pkg, cfg)))
    return out
