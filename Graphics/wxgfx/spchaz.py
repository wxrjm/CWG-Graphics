"""SPC Day 1 / Day 2 tornado, damaging-wind and large-hail outlooks, as
   spc_<hazard>_day<N>   one graphic per hazard per day: NC + SC stencil map in SPC's probability colors,
                         hatching where significant severe is possible, highest risk in each state, plain-language meaning
   spc_3panel_day<N>     three side-by-side NC + SC statewide maps (Tornado / High Wind / Large Hail) with a LOW-ELEVATED-
                         MEDIUM-HIGH key, the risk level for North and South Carolina under each map and the date along the bottom.
Data comes from the SPC probability polygons already fetched with the outlooks (pkg["_outlooks"]["probs"]).
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from PIL import Image, ImageChops, ImageDraw

from . import region
from . import outlookmap, outlooks, spchazards, statemaps
from .alertmap import _paste_rounded
from .theme import C, Canvas, z

HAZ = {  # key -> (name on the single graphics, 3-panel title, single-graphic file key, probability colors)
    "torn": ("TORNADO", "TORNADO", "tornado"),
    "wind": ("DAMAGING WIND", "HIGH WIND", "wind"),
    "hail": ("LARGE HAIL", "LARGE HAIL", "hail"),
}
PROB_COLORS = {  # SPC's official probability colors
    "torn": [(2, (0, 139, 0)), (5, (139, 71, 38)), (10, (255, 200, 0)), (15, (255, 0, 0)), (30, (255, 0, 255)), (45, (145, 44, 238)), (60, (16, 78, 139))],
    "wind": [(5, (139, 71, 38)), (15, (255, 200, 0)), (30, (255, 0, 0)), (45, (255, 0, 255)), (60, (145, 44, 238))],
    "hail": [(5, (139, 71, 38)), (15, (255, 200, 0)), (30, (255, 0, 0)), (45, (255, 0, 255)), (60, (145, 44, 238))],
}
FOUR = [("LOW", (255, 214, 0)), ("ELEVATED", (255, 140, 0)), ("MEDIUM", (235, 40, 40)), ("HIGH", (255, 40, 255))]
RISK_TEXT = {  # hazard -> wording per level index (LOW, ELEVATED, MEDIUM, HIGH)
    "torn": ["An isolated tornado is possible.", "An isolated tornado is possible.",
             "There is a threat of tornadoes.", "There is a significant tornado risk."],
    "wind": ["Some storms may contain damaging winds.", "Some storms may contain damaging winds.",
             "Strong, damaging winds (60+ mph) are a potential threat.", "Strong, damaging winds (60+ mph) are a potential threat."],
    "hail": ["Some storms may contain large hail.", "Some storms may contain large hail.",
             "Large hail (1 inch or bigger) is a potential threat.", "Large hail (1 inch or bigger) is a potential threat."],
}
FOUR_AT = {"torn": [2, 5, 10, 15], "wind": [5, 15, 30, 45], "hail": [5, 15, 30, 45]}  # % that starts each of the four levels
HR_VIEW = region.STATE_VIEW  # statewide: North + South Carolina


def _color(key, p):
    col = None
    for t, c in PROB_COLORS[key]:
        if p >= t:
            col = c
    return col


def _lum(c):
    return 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2]


def _day_info(data, day, pkg, cfg):
    now = datetime.fromisoformat(pkg["issued"]).astimezone(timezone.utc)
    feats = (data.get("spc") or {}).get(day) or (data.get("spc") or {}).get(str(day)) or []
    t = feats[0].get("times") if feats else None
    dt = outlooks.outlook_day_date(day, now, t)
    today = now.astimezone(ZoneInfo(cfg["timezone"])).date()
    nm = "TODAY" if dt == today else "TOMORROW" if dt == today + timedelta(days=1) else dt.strftime("%A").upper()
    return dt, f"{nm}, {dt.strftime('%b').upper()} {dt.day}"


def _src(pkg):
    return "SAMPLE DATA" if "SAMPLE" in pkg.get("source", "") else "NOAA Storm Prediction Center"


def _probs(data, day):
    p = data.get("probs") or {}
    return p.get(day) or p.get(str(day)) or {}


# ------------------------------------------------------------------ one hazard, VA + NC
def _hatch(sig):
    def paint(d, proj):
        base = d._image
        W, H = base.size
        m = Image.new("L", (W, H), 0)
        md = ImageDraw.Draw(m)
        for polys in sig:
            for p in polys:
                md.polygon([proj(x, y) for x, y, *_ in p[0]], fill=255)
        hat = Image.new("L", (W, H), 0)
        hd = ImageDraw.Draw(hat)
        step = z(12)
        for k in range(-H, W, step):
            hd.line([(k, H), (k + H, 0)], fill=255, width=max(2, z(2.4)))
        mask = ImageChops.multiply(m, hat)
        layer = Image.new("RGBA", (W, H), (10, 16, 30, 255))
        layer.putalpha(mask.point(lambda v: int(v * 0.9)))
        base.alpha_composite(layer)
    return paint


def _hazard_graphic(key, day, data, pkg, cfg):
    name, _, _ = HAZ[key]
    d = _probs(data, day).get(key)
    if d is None:
        return None
    areas = sorted(d.get("areas") or [], key=lambda a: a["prob"])
    sig = d.get("sig") or []
    cs = statemaps._counties()
    best = {"NC": (0, 0), "SC": (0, 0)}
    tot = {"NC": 0, "SC": 0}
    for k in cs:
        tot[k["st"]] += 1
        ps = [a["prob"] for a in areas if outlooks.contains(a["polys"], k["lon"], k["lat"])]
        if ps:
            b = best[k["st"]]
            best[k["st"]] = (max(b[0], max(ps)), b[1] + 1)
    cards = []
    for st in ("NC", "SC"):
        p, n = best[st]
        if p:
            cards.append({"st": st, "value": f"{p}%  ·  {_level_word(key, p)}", "col": _color(key, p)})
        else:
            cards.append({"st": st, "value": "NO RISK", "col": None, "detail": "NOTHING IN THE OUTLOOK FOR " + st})
    top = max(best["NC"][0], best["SC"][0])
    word = spchazards.WORDING[key]
    meaning = next(t for m, _, t in reversed(word[1]) if top >= m)
    if sig:
        meaning += f" Hatching marks where significant severe weather is possible: {word[2][0].lower() + word[2][1:]}"
    dt, label = _day_info(data, day, pkg, cfg)
    cv = Canvas(cfg)
    cv.header(f"{name} OUTLOOK", f"NC & SC  ·  DAY {day}  ·  {label}  ·  STORM PREDICTION CENTER")
    (mx, my, mw, mh), pbox = cv.split()
    layers = [(_color(key, a["prob"]) or (120, 140, 170), a["polys"]) for a in areas if a["prob"] >= PROB_COLORS[key][0][0]]
    _paste_rounded(cv, statemaps.stencil_map(mw, mh, cfg, layers, painter=_hatch(sig) if sig else None), mx, my)
    cv.d.rounded_rectangle([z(mx), z(my), z(mx + mw), z(my + mh)], radius=z(18), outline=(255, 255, 255, 90), width=z(2))
    chips = [(c, f"{t}%") for t, c in PROB_COLORS[key]] + ([((60, 72, 96), "HATCH = SIG.")] if sig else [])
    statemaps._panel(cv, pbox, "HIGHEST CHANCE IN EACH STATE", cards, meaning,
                     lambda c, x, y, w: statemaps._legend_chips(c, x, y, w, chips))
    cv.footer(pkg, source=_src(pkg))
    return cv


def _level_word(key, p):
    return next(l for m, l, _ in reversed(spchazards.WORDING[key][1]) if p >= m)


# ------------------------------------------------------------------ three panels, NC + SC statewide
def _four_level(key, p):
    lv = -1
    for i, t in enumerate(FOUR_AT[key]):
        if p >= t:
            lv = i
    return lv


def _state_levels(key, areas):
    """-> {"NC": level 0-3 or -1, "SC": ...}: the highest of the four risk levels in any county of each state."""
    out = {"NC": -1, "SC": -1}
    for k in statemaps._counties():
        ps = [a["prob"] for a in areas if outlooks.contains(a["polys"], k["lon"], k["lat"])]
        if ps:
            out[k["st"]] = max(out[k["st"]], _four_level(key, max(ps)))
    return out


def _three_panel(day, data, pkg, cfg):
    probs = _probs(data, day)
    if not any(k in probs for k in HAZ):
        return None
    view = tuple(cfg.get("spc_hr_view") or HR_VIEW)
    dt, label = _day_info(data, day, pkg, cfg)
    cv = Canvas(cfg)
    cv.header("SEVERE WEATHER RISKS", f"NC & SC  ·  DAY {day}  ·  {label}")
    M, gap = cv.M, 22
    top, bot = cv.top, cv.bottom - 70
    if cv.tall:
        ph = (bot - top - 2 * gap) / 3
        boxes = [(M, top + i * (ph + gap), cv.W - 2 * M, ph) for i in range(3)]
    else:
        pw = (cv.W - 2 * M - 2 * gap) / 3
        boxes = [(M + i * (pw + gap), top, pw, bot - top) for i in range(3)]
    for (key, (_, title, _)), (px, py, pw_, ph_) in zip(HAZ.items(), boxes):
        d = probs.get(key) or {"areas": [], "sig": []}
        areas = d.get("areas") or []
        sl = _state_levels(key, areas)
        lvl = max(sl.values())
        cv.rect(px, py, pw_, ph_, C["panel"], r=16)
        if cv.tall:
            mw_, mh_ = pw_ * 0.5 - 12, ph_ - 20
            mx, my = px + 10, py + 10
            rx, rw = px + pw_ * 0.5 + 6, pw_ * 0.5 - 16
            ry, rh = py + 10, ph_ - 20
        else:
            mw_, mh_ = pw_ - 20, ph_ - 44 - 78 - 134 - 40
            mx, my = px + 10, py + 10
            rx, rw = px + 10, pw_ - 20
            ry, rh = my + mh_ + 10, ph_ - mh_ - 30
        by_level = [[] for _ in FOUR]
        for a in sorted(areas, key=lambda a: a["prob"]):
            li = _four_level(key, a["prob"])
            if li >= 0:
                by_level[li].append(a["polys"])
        layers = [(FOUR[i][1], [p for polys in by_level[i] for p in polys]) for i in range(4) if by_level[i]]
        mp = outlookmap.draw_map(layers, mw_, mh_, cfg, outline=True, view=view, water_alpha=0.3)
        _paste_rounded(cv, mp, mx, my)
        # key strip, title, call-out (stacked in the right column on tall graphics)
        sh = 40
        sy = ry if cv.tall else ry
        seg = rw / 4
        for i, (lab, col) in enumerate(FOUR):
            cv.rect(rx + i * seg, sy, seg - 2, sh, (*col, 255), r=6 if i in (0, 3) else 0)
            cv.text(rx + i * seg + seg / 2 - 1, sy + sh / 2, lab, 15 if not cv.tall else 13, "bold",
                    (13, 21, 38) if _lum(col) > 120 else (255, 255, 255), anchor="mm", maxw=seg - 8)
        ty = sy + sh + 8
        th = 74 if not cv.tall else 80
        cv.rect(rx, ty, rw, th, (10, 16, 30, 255), r=10)
        cv.text(rx + rw / 2, ty + th / 2, title, 42 if not cv.tall else 34, "bold", anchor="mm", maxw=rw - 24)
        by = ty + th + 8
        bh = (ry + rh) - by
        col = FOUR[lvl][1] if lvl >= 0 else None
        cv.rect(rx, by, rw, bh, (244, 247, 252, 255), r=10)
        if col:
            cv.rect(rx, by, 10, bh, (*col, 255), r=4)
        if lvl < 0:
            big, small = "NO RISK", "NOT IN THE OUTLOOK FOR NC OR SC"
        else:
            nm = FOUR[lvl][0]
            big = nm + " RISK"
            small = "  ·  ".join(f"{st}: {FOUR[sl[st]][0] if sl[st] >= 0 else 'NONE'}" for st in ("NC", "SC"))
            if d.get("sig"):
                small += "  ·  SIG. POSSIBLE"
        words = RISK_TEXT[key][lvl] if lvl >= 0 else ""
        cv.text(rx + rw / 2 + 4, by + bh * (0.2 if words else 0.4), big, 34 if not cv.tall else 30, "bold", (13, 21, 38), anchor="mm", maxw=rw - 40)
        if words:
            cv.paragraph(rx + rw / 2 + 4, by + bh * (0.36 if small else 0.34), words, 22 if not cv.tall else 20, "bold", rw - 60, max_lines=3,
                         fill=(30, 42, 66), anchor="ma", valign="middle", box_h=bh * (0.46 if small else 0.52), lh=1.2)
        if small:
          cv.text(rx + rw / 2 + 4, by + bh * (0.9 if words else 0.76), small, 19 if not cv.tall else 17, "bold", (70, 84, 110), anchor="mm", maxw=rw - 40)
    # date bar
    cv.rect(M, bot + 14, cv.W - 2 * M, 52, (255, 255, 255, 24), r=12)
    cv.text(cv.W / 2, bot + 40, f"{dt:%A}   ·   {dt:%B} {dt.day}, {dt.year}", 34, "bold", anchor="mm")
    cv.footer(pkg, source=_src(pkg))
    return cv


# ------------------------------------------------------------------ registry entries
def _days(data, cfg, key):
    return [int(d) for d in (cfg.get(key) or [1, 2]) if int(d) in (1, 2) and (_probs(data, int(d)))]


def hazard_graphics(pkg, cfg):
    data = pkg.get("_outlooks")
    if not data:
        return None
    out = []
    for day in _days(data, cfg, "spc_hazard_days"):
        for key, (_, _, fk) in HAZ.items():
            cv = _hazard_graphic(key, day, data, pkg, cfg)
            if cv:
                out.append((f"spc_{fk}_day{day}", cv))
    return out or None


def three_panel_graphics(pkg, cfg):
    data = pkg.get("_outlooks")
    if not data:
        return None
    out = []
    for day in _days(data, cfg, "spc_3panel_days"):
        cv = _three_panel(day, data, pkg, cfg)
        if cv:
            out.append((f"spc_3panel_day{day}", cv))
    return out or None
