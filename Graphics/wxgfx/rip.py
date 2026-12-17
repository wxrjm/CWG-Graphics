"""Rip Current Risk: NC + SC coast map shaded by NWS Surf Zone Forecast risk (Low / Moderate / High)."""
from PIL import ImageDraw

from . import outlookmap, region, statemaps
from .alertmap import _paste_rounded
from .extras import BAD, GOOD, OK_, _ex, _ink, pill
from .theme import C, Canvas, z

RISK = {"Low": GOOD, "Moderate": OK_, "High": BAD}
RANK = {"Low": 1, "Moderate": 2, "High": 3}
VIEW = (-81.4, -74.6, 32.0, 36.75)


def _level(txt):
    t = (txt or "").lower()
    return "High" if "high" in t else "Moderate" if "moderate" in t else "Low" if "low" in t else None


def rip_current_risk(pkg, cfg):
    b = _ex(pkg).get("beach") or {}
    places = cfg.get("rip_places") or []
    rows = []
    for p in places:
        lv = _level((b.get("rip") or {}).get(p["name"], {}).get("rip"))
        if lv:
            rows.append((p, lv))
    if not rows:
        return None
    cv = Canvas(cfg)
    cv.header("RIP CURRENT RISK", "NC & SC BEACHES  ·  NWS SURF ZONE FORECAST")
    (mx, my, mw, mh), (px, py, pw, ph) = cv.split()
    by = {}
    for p, lv in rows:
        for f in p["fips"]:
            by[f] = lv
    layers = {}
    for k in statemaps._counties():
        lv = by.get(k["c"]["fips"])
        if lv:
            layers.setdefault(lv, []).extend(k["c"]["polys"])
    order = sorted(layers, key=RANK.get)
    lay = statemaps.stencil_map(mw, mh, cfg, [(RISK[l], layers[l]) for l in order], cities=[], tags=False,
                                alpha=0.97, view=VIEW)
    _paste_rounded(cv, lay, mx, my)
    cv.d.rounded_rectangle([z(mx), z(my), z(mx + mw), z(my + mh)], radius=z(18), outline=(255, 255, 255, 90), width=z(2))
    ws, es, ss, ns = outlookmap._view(mw, mh, VIEW)
    for i, (p, lv) in enumerate(rows, 1):  # numbered dots on the map match the list
        x = mx + (p["ll"][0] - ws) / (es - ws) * mw
        y = my + (ns - p["ll"][1]) / (ns - ss) * mh
        cv.d.ellipse([z(x - 17), z(y - 17), z(x + 17), z(y + 17)], fill=(*RISK[lv], 255), outline=(255, 255, 255, 255), width=z(3))
        cv.text(x, y, str(i), 22, "bold", _ink(RISK[lv]), anchor="mm")
    cv.rect(px, py, pw, ph, C["panel"], r=16)
    n = len(rows)
    rh = min(66, (ph - 28) / (n + 1))
    y = py + 16
    for i, (p, lv) in enumerate(rows, 1):
        cv.d.ellipse([z(px + 22), z(y + rh / 2 - 17), z(px + 56), z(y + rh / 2 + 17)], fill=(*RISK[lv], 255))
        cv.text(px + 39, y + rh / 2, str(i), 22, "bold", _ink(RISK[lv]), anchor="mm")
        cv.text(px + 76, y + rh / 2, p["name"].upper(), min(26, rh * 0.42), "bold", anchor="lm", maxw=pw * 0.55)
        pill(cv, px + pw - 22, y + rh / 2 - 17, lv.upper(), RISK[lv], 20, anchor="r")
        y += rh
    cv.footer(pkg, source="NWS Surf Zone Forecast")
    return cv


GRAPHICS = {"rip_current_risk": rip_current_risk}
