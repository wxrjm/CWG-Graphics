"""NC 12 Overwash Outlook graphic in the Meteorologist Ricky Matthews style.

Built on the wxgfx theme (navy card, Poppins, header rule + logo, side panel, legend chips),
using the USGS/NOAA Total Water Level & Coastal Change forecast evaluated along NC 12.

Input: a JSON file of evaluated dune sites (see nc12_overwash_watch / fetch step), e.g.
  {"fc": {...}, "t0": <ms>, "sites": [{id, lat, lon, loc, seg, crest, toe, path, mile, level, runs, ...}], "tides": {...}}
Usage:
  python nc12_overwash_gfx.py data.json --repo "D:/Python Stuff/Python Codes/Weather Graphics Script" --out out_dir
"""
import argparse
import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent

SEGS = ["Corolla", "Duck", "Southern Shores", "Kitty Hawk", "Kill Devil Hills", "Nags Head", "Bodie Island",
        "Pea Island", "Rodanthe–Mirlo", "Salvo–Waves", "Avon", "Buxton", "Frisco", "Hatteras Village", "Ocracoke"]
SHORT = {"Rodanthe–Mirlo": "Rodanthe–Mirlo", "Salvo–Waves": "Salvo–Waves", "Hatteras Village": "Hatteras Village",
         "Kill Devil Hills": "Kill Devil Hills", "Southern Shores": "Southern Shores"}
# level -> (label, color); colors follow the tidal-flood map's ramp (yellow / orange / red) plus a calm green
LEVELS = {
    3: ("OVERWASH LIKELY", (235, 45, 30)),
    2: ("OVERWASH POSSIBLE", (255, 140, 0)),
    1: ("WAVES AT DUNE BASE", (255, 220, 0)),
    0: ("CLEAR", (70, 180, 100)),
}
VIEW = (-76.05, -75.42, 34.99, 36.45)   # Corolla to Ocracoke, with room under Ocracoke for the legend
TOWNS = [  # map labels drawn on the sound side of NC 12 (name, lat, lon, tier)
    ("Corolla", 36.376, -75.826, 1), ("Duck", 36.172, -75.757, 1), ("Kitty Hawk", 36.075, -75.700, 2),
    ("Nags Head", 35.957, -75.625, 1), ("Manteo", 35.908, -75.672, 2), ("Oregon Inlet", 35.772, -75.540, 2),
    ("Rodanthe", 35.594, -75.468, 1), ("Avon", 35.352, -75.503, 1),
    ("Buxton", 35.267, -75.540, 1), ("Hatteras", 35.214, -75.690, 1), ("Ocracoke", 35.115, -75.982, 1),
]
TZ = ZoneInfo("America/New_York")


def dnum(t):
    return str(t.day)


def h12(t):
    return str(int(t.strftime("%I")))


def clock(t):
    """'4:54 PM' without a leading zero, on every OS (Windows has no %-I)."""
    return f"{h12(t)}:{t.strftime('%M %p')}"


def hr(t):
    return t.strftime("%I %p").lstrip("0").replace(":00", "")


def window_text(a_ms, b_ms, short=False):
    a = datetime.fromtimestamp(a_ms / 1000, TZ)
    b = datetime.fromtimestamp(b_ms / 1000 + 3600, TZ)   # end of the last flagged hour
    day = a.strftime("%a").upper()
    if short:
        f = lambda t: t.strftime("%I%p").lstrip("0").replace("AM", "A").replace("PM", "P")
        if (b - a) >= timedelta(hours=20):   # multi-day: name both days
            return f"{day} {f(a)}–{b.strftime('%a').upper()} {f(b)}"
        return f"{day} {f(a)}–{f(b)}"
    same = a.date() == b.date() or (b - a) < timedelta(hours=14)
    return f"{day} {hr(a)} – {hr(b)}" if same else f"{day} {hr(a)} – {b.strftime('%a').upper()} {hr(b)}"


def merge_runs(sites, min_level):
    """Merge every site's flagged hours (>= min_level) into stretch-wide windows."""
    spans = sorted(((r[0], r[1], r[2], r[3], r[4], s) for s in sites for r in (s.get("runs") or []) if r[2] >= min_level), key=lambda x: (x[0], x[1]))
    out = []
    for a, b, lv, pk, fb, s in spans:
        if out and a - out[-1]["b"] <= 3600e3:
            w = out[-1]
            w["b"] = max(w["b"], b); w["lv"] = max(w["lv"], lv)
            if fb < w["fb"]:
                w.update(fb=fb, peak=pk, site=s)
        else:
            out.append({"a": a, "b": b, "lv": lv, "peak": pk, "fb": fb, "site": s})
    return out


def summarize(data):
    t_now = data["t0"]
    by = {n: [] for n in SEGS}
    for s in data["sites"]:
        if s.get("seg") in by:
            by[s["seg"]].append(s)
    segs = []
    for n in SEGS:
        ss = by[n]
        lv = max([s.get("level", 0) for s in ss if s.get("checked")] or [0])
        wins = merge_runs(ss, 2) or merge_runs(ss, 1)
        wins = [w for w in wins if w["b"] >= t_now]
        worst = min((s for s in ss if s.get("checked")), key=lambda s: s.get("minFb", 99), default=None)
        segs.append({"name": n, "level": lv, "wins": wins, "worst": worst, "sites": ss})
    return segs


def nearest_high(tides, seg, t_ms):
    st = "8654400" if seg in ("Rodanthe–Mirlo", "Salvo–Waves", "Avon", "Buxton", "Frisco", "Hatteras Village", "Ocracoke") else "8651370"
    best = None
    for t, v in tides.get(st, []):
        ms = datetime.strptime(t, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp() * 1000
        if best is None or abs(ms - t_ms) < abs(best[0] - t_ms):
            best = (ms, v)
    return best if best and abs(best[0] - t_ms) < 5 * 3600e3 else None


def next_highs(tides, after_ms, n=2):
    """The next n 'higher high' tides at Cape Hatteras Pier (the bigger of each day's two)."""
    hs = []
    for t, v in tides.get("8654400", []):
        ms = datetime.strptime(t, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp() * 1000
        if ms >= after_ms - 3600e3:
            hs.append((ms, v))
    daily = {}
    for ms, v in hs:
        k = datetime.fromtimestamp(ms / 1000, TZ).date()
        if k not in daily or v > daily[k][1]:
            daily[k] = (ms, v)
    return [daily[k] for k in sorted(daily)][:n]


def join_names(xs):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def mp_text(s):
    if not s or s.get("mile") is None:
        return ""
    if s.get("path") == "main" and s["mile"] < 1.5:
        return f"{1.5 - s['mile']:.0f} MI N OF US 158"
    return f"MP {s['mile']:.0f}"


# ---------------------------------------------------------------- live data
USGS = "https://coastal.er.usgs.gov/hurricanes/research/twlviewer/api"
CITY_SEG = {"Hatteras": "Hatteras Village", "Frisco": "Frisco", "Buxton": "Buxton", "Avon": "Avon", "Little Kinnakeet": "Avon",
            "Salvo": "Salvo–Waves", "Waves": "Salvo–Waves", "Rodanthe": "Rodanthe–Mirlo", "Uncle Jimmys Landing": "Pea Island",
            "Nags Head": "Nags Head", "Kill Devil Hills": "Kill Devil Hills", "Kitty Hawk": "Kitty Hawk",
            "Southern Shores": "Southern Shores", "Duck": "Duck", "Sanderling": "Duck", "Poplar Branch": "Corolla",
            "Corolla": "Corolla", "Ocean Hills": "Corolla"}


def _seg_of(city, lat, lon):
    if lon < -76.02:
        return None
    if city in ("Ocracoke", "Widgen Woods") or (city == "Hatteras" and lon < -75.755):
        return "Ocracoke"
    if city == "Wanchese":
        return "Pea Island" if lat < 35.77 else "Bodie Island"
    return CITY_SEG.get(city)


def _locate(mp, lat, lon):
    """Distance (m) from NC 12 and the milepost there."""
    best = (1e12, None, None)
    k, R = math.cos(math.radians(lat)), 111320
    for key in ("main", "ocr"):
        P = mp[key]
        for i in range(1, len(P)):
            a, b = P[i - 1], P[i]
            ax, ay = (a[1] - lon) * k * R, (a[0] - lat) * R
            bx, by = (b[1] - lon) * k * R, (b[0] - lat) * R
            dx, dy = bx - ax, by - ay
            L = dx * dx + dy * dy or 1
            t = max(0, min(1, -(ax * dx + ay * dy) / L))
            dd = math.hypot(ax + t * dx, ay + t * dy)
            if dd < best[0]:
                best = (dd, key, a[2] + t * (b[2] - a[2]))
    return best


def _get(url, ua, tries=4, timeout=90):
    import time
    import urllib.request
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": ua})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # network hiccup, 429 or 5xx: wait and retry
            last = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"Could not reach {url.split('?')[0]}: {last}")


def fetch_live(ua="NC12-Overwash-Graphic (rickymatthewswx@gmail.com)", log=print):
    """Pull the latest USGS Total Water Level run for NC 12 plus NOAA high tides, and evaluate each dune site hourly."""
    import time
    mp = json.loads((HERE / "milepath.json").read_text(encoding="utf-8"))
    pace = lambda: time.sleep(1.1)   # USGS allows 1 request per second without an API key
    fc = {}
    for rid, key in ((3, "MHX"), (6, "AKQ")):
        f = _get(f"{USGS}/regions/{rid}/forecasts?id=gte_115000&sortBy=id_desc&pageSize=1", ua)
        fc[key] = {"id": int(f[0]["id"]), "region": rid, "date": f[0]["date"], "time": f[0]["time"]}
        pace()
    log(f"USGS run: {fc['MHX']['date']} {fc['MHX']['time'][:2]}Z")
    sites = []
    for key in ("MHX", "AKQ"):
        for page in range(1, 8):
            b = _get(f"{USGS}/regions/{fc[key]['region']}/forecasts/{fc[key]['id']}/sites?stateOrTerritory=NC&pageSize=100&pageNumber={page}", ua)
            pace()
            for s in b:
                lat, lon = float(s["siteLatitude"]), float(s["siteLongitude"])
                if not (35.05 <= lat <= 36.45 and lon >= -76.1):
                    continue
                seg = _seg_of(s["city"], lat, lon)
                if not seg:
                    continue
                dist, path, mile = _locate(mp, lat, lon)
                if dist > 500:
                    continue
                sites.append({"id": int(s["id"]), "f": fc[key]["id"], "r": fc[key]["region"], "lat": lat, "lon": lon,
                              "loc": s["location"], "seg": seg, "toe": float(s["toeHeight"]), "crest": float(s["crestHeight"]),
                              "mi": int(s["maxPredictedImpactCode"]), "path": path, "mile": round(mile, 2)})
            if len(b) < 100:
                break
    by = {}
    for s in sites:
        by.setdefault(s["seg"], []).append(s)
    ids = {s["id"] for s in sites if s["mi"] >= 1}
    for ss in by.values():
        ids.update(s["id"] for s in sorted(ss, key=lambda s: s["crest"])[:3])
    t0 = int(datetime.now(timezone.utc).timestamp() // 3600 * 3600 * 1000)
    todo = [s for s in sites if s["id"] in ids]
    log(f"{len(sites)} dune sites along NC 12; checking hourly water levels at {len(todo)} (about {len(todo) * 1.3 / 60:.0f} min)")
    for n, s in enumerate(todo, 1):
        rows = _get(f"{USGS}/regions/{s['r']}/forecasts/{s['f']}/sites/{s['id']}/waterLevels?pageSize=200", ua)
        pace()
        rows.sort(key=lambda w: w["dateTime"])
        lv_max, min_fb, runs, run = 0, 99.0, [], None
        for w in rows:
            t = int(datetime.strptime(w["dateTime"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp() * 1000)
            if t < t0:
                continue
            twl, hi = float(w["twl"]), float(w["twl95"])
            lv = 3 if twl >= s["crest"] else 2 if hi >= s["crest"] else 1 if (twl >= s["toe"] or s["crest"] - hi < 0.3048) else 0
            lv_max = max(lv_max, lv)
            fb = s["crest"] - twl
            min_fb = min(min_fb, fb)
            if lv >= 1:
                if run and t - run[1] <= 3600e3:
                    run[1] = t; run[2] = max(run[2], lv)
                    if fb < run[4]:
                        run[3], run[4] = t, fb
                else:
                    if run:
                        runs.append(run)
                    run = [t, t, lv, t, fb]
        if run:
            runs.append(run)
        s.update(level=lv_max, minFb=round(min_fb, 2), runs=[[a, b, l, p, round(fb, 2)] for a, b, l, p, fb in runs], checked=1)
        if n % 10 == 0 or n == len(todo):
            log(f"  {n}/{len(todo)}")
    tides = {}
    begin = (datetime.now(timezone.utc) - timedelta(hours=12)).strftime("%Y%m%d")
    for st in ("8651370", "8654400"):
        try:
            j = _get(f"https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?station={st}&product=predictions&datum=MSL"
                     f"&interval=hilo&units=metric&time_zone=gmt&format=json&begin_date={begin}&range=192&application=nc12_overwash_graphic", ua)
            tides[st] = [[p["t"], float(p["v"])] for p in j.get("predictions", []) if p["type"] == "H"]
        except Exception as e:
            log(f"  (NOAA tides {st} unavailable: {e})")
    return {"t0": t0, "fc": fc, "sites": sites, "tides": tides}


def build(data, out_dir, repo, formats=("wide", "post", "vertical")):
    sys.path.insert(0, str(repo))
    from wxgfx import theme
    from wxgfx.theme import Canvas, C, z, font
    from wxgfx.alertmap import _paste_rounded
    from wxgfx.outlookmap import draw_map, _view, _legend_chips, _side

    cfg = json.loads((Path(repo) / "config.json").read_text(encoding="utf-8"))
    if cfg.get("logo_path") and not Path(cfg["logo_path"]).is_absolute():
        cfg["logo_path"] = str(Path(repo) / cfg["logo_path"])
    theme.configure(cfg)
    mp = json.loads((HERE / "milepath.json").read_text(encoding="utf-8"))
    segs = summarize(data)
    top = max(s["level"] for s in segs)
    flagged = [s for s in segs if s["level"] >= 1 and s["wins"]]
    # only "overwash likely" is plotted
    for s in segs:
        s["wins"] = merge_runs(s["sites"], 3) if s["level"] == 3 else []
    hot = [s for s in segs if s["level"] == 3 and s["wins"]]
    top = 3 if hot else 0
    run_lab = (lambda f: f"{datetime.strptime(f['date'] + ' ' + f['time'], '%Y-%m-%d %H:%M:%S').strftime('%HZ %a %b ').upper()}{dnum(datetime.strptime(f['date'], '%Y-%m-%d'))} RUN")(data["fc"]["MHX"])
    t_end = max((w["b"] for s in segs for w in s["wins"]), default=data["t0"])
    now_local = datetime.fromtimestamp(data["t0"] / 1000, TZ)

    # ---------------- headline text ----------------
    end_day = datetime.fromtimestamp(t_end / 1000 + 3600, TZ).strftime("%A").upper()
    likely = [s for s in segs if s["level"] == 3 and s["wins"]]
    possible = [s for s in segs if s["level"] == 2 and s["wins"]]
    if hot:
        first = min(hot, key=lambda s: s["wins"][0]["a"])
        start = datetime.fromtimestamp(first["wins"][0]["a"] / 1000, TZ)
        sub = f"Starting {start.strftime('%a')} {hr(start)} · {len(hot)} stretches · through {end_day}"
    else:
        sub = f"No overwash forecast through {end_day}"
    head_label, head_col = LEVELS[top][0], LEVELS[top][1]
    places = [SHORT.get(s["name"], s["name"]) for s in hot][:4]
    if hot:
        parts = [f"likely at {join_names(SHORT.get(s['name'], s['name']) for s in hot)}"]
        first_a = min(s["wins"][0]["a"] for s in hot)
        his = next_highs(data.get("tides", {}), first_a + 3600e3)   # high tides inside the overwash window, not before it
        tide_txt = ""
        if his:
            tide_txt = " Worst near the afternoon high tides (" + ", ".join((lambda t_: f"{t_.strftime('%a')} {clock(t_)}")(datetime.fromtimestamp(ms / 1000, TZ)) for ms, _ in his) + ")."
        meaning = f"Ocean overwash onto NC 12 is {'; '.join(parts)}.{tide_txt}"
    else:
        meaning = "No stretch of NC 12 is forecast to see likely overwash through the forecast period."
        head_label, head_col = "NO OVERWASH LIKELY", LEVELS[0][1]

    rows = []
    for s in hot:
        lab, col = LEVELS[s["level"]]
        val = window_text(s["wins"][0]["a"], s["wins"][0]["b"], short=True) if (s["level"] >= 1 and s["wins"]) else "CLEAR"
        rows.append((SHORT.get(s["name"], s["name"]), col, val))

    outs = []
    for fmt in formats:
        theme.set_format(fmt)
        cv = Canvas(cfg)
        cv.header("NC 12 Overwash Outlook", sub)
        if not cv.tall:  # wide: narrow tall map on the left (the Outer Banks run north-south), wide panel on the right
            mx, my, mw, mh = 70, cv.top, 760, cv.bottom - cv.top - 10
            px, py, pw_, ph_ = 860, cv.top, cv.W - 860 - 70, mh
        else:
            (mx, my, mw, mh), (px, py, pw_, ph_) = cv.split()
            pass
        cities = [(n.upper() if t == 1 else n, la, lo, t) for n, la, lo, t in TOWNS]
        lay = draw_map([], mw, mh, cfg, view=VIEW, cities=[("", 0, 0, 2)], county_lines=True)
        w, e, s_, n_ = _view(mw, mh, VIEW)
        W_, H_ = z(mw), z(mh)
        proj = lambda x, y: ((x - w) / (e - w) * W_, (n_ - y) / (n_ - s_) * H_)
        d = ImageDraw.Draw(lay, "RGBA")
        # barrier islands: the county outlines are too coarse to show them, so lay a land strip under NC 12
        for key in ("main", "ocr"):
            pts = [proj(b, a) for a, b, _ in mp[key] if a <= 36.43]
            d.line(pts, fill=(52, 72, 104, 255), width=z(18), joint="curve")
        # NC 12: dark casing + light line
        for key in ("main", "ocr"):
            pts = [proj(b, a) for a, b, _ in mp[key] if a <= 36.43]
            d.line(pts, fill=(13, 21, 38, 255), width=z(7), joint="curve")
            d.line(pts, fill=(214, 226, 244, 255), width=z(3.2), joint="curve")
        # flagged road: each flagged dune site paints about a mile of NC 12, worst on top
        def slice_pts(key, m0, m1):
            P = mp[key]; o = []
            for i in range(1, len(P)):
                a, b = P[i - 1], P[i]
                if b[2] < m0 or a[2] > m1:
                    continue
                o += [proj(a[1], a[0]), proj(b[1], b[0])]
            return o
        site_lv = sorted((x for x in data["sites"] if x.get("checked") and x.get("level", 0) == 3 and x.get("mile") is not None),
                         key=lambda x: x["level"])
        for x in site_lv:
            pts = slice_pts(x["path"], x["mile"] - 0.6, x["mile"] + 0.6)
            if len(pts) >= 2:
                d.line(pts, fill=(13, 21, 38, 255), width=z(13), joint="curve")
        for x in site_lv:
            pts = slice_pts(x["path"], x["mile"] - 0.6, x["mile"] + 0.6)
            if len(pts) >= 2:
                d.line(pts, fill=(*LEVELS[x["level"]][1], 255), width=z(8.5), joint="curve")
        town_boxes = []
        for name, la, lo, tier in TOWNS:
            x, y = proj(lo, la)
            f_ = font("bold", 16) if tier == 1 else font("medium", 13)
            tw_ = d.textlength(name.upper(), font=f_)
            town_boxes.append((x - z(14) - tw_ - z(6), y - z(12), x - z(8), y + z(12)))
            d.text((x - z(14), y), name.upper(), font=f_, fill=(255, 255, 255, 255) if tier == 1 else (214, 226, 244, 255),
                   anchor="rm", stroke_width=z(2.5), stroke_fill=(13, 21, 38, 255))
        # callouts for the overwash stretches, stacked down the ocean side
        tag_font, sub_font = font("bold", 19), font("medium", 15)
        tags = []
        th, gap = z(54), z(10)
        for s in sorted(hot, key=lambda s: -(s["worst"] or {}).get("lat", 0)):
            ws = s["worst"] or s["sites"][0]
            ax, ay = proj(ws["lon"], ws["lat"])
            t1 = SHORT.get(s["name"], s["name"]).upper()
            t2 = window_text(s["wins"][0]["a"], s["wins"][0]["b"], short=True) + "  ·  " + mp_text(ws)
            tw = max(d.textlength(t1, font=tag_font), d.textlength(t2, font=sub_font)) + z(34)
            tags.append([0, ay - th / 2, tw, th, ax, ay, t1, t2, LEVELS[s["level"]][1]])
        col_x = max(o[4] for o in tags) + z(40) if tags else 0   # one column just east of the easternmost callout point
        for o in tags:
            o[0] = min(W_ - o[2] - z(14), col_x)
        for i in range(1, len(tags)):  # push down to clear the tag above
            tags[i][1] = max(tags[i][1], tags[i - 1][1] + th + gap)
        bottom = H_ - z(74)
        if tags and tags[-1][1] + th > bottom:  # then pull the stack up if it runs off the bottom
            tags[-1][1] = bottom - th
            for i in range(len(tags) - 2, -1, -1):
                tags[i][1] = min(tags[i][1], tags[i + 1][1] - th - gap)
        tags = [tuple(o) for o in tags]
        for tx, ty, tw, th, ax, ay, t1, t2, col in tags:
            d.line([(ax, ay), (tx - z(12), ty + th / 2), (tx, ty + th / 2)], fill=(255, 255, 255, 220), width=z(2), joint="curve")
            d.ellipse([ax - z(5), ay - z(5), ax + z(5), ay + z(5)], fill=(255, 255, 255, 255))
            d.rounded_rectangle([tx, ty, tx + tw, ty + th], radius=z(10), fill=(13, 21, 38, 238), outline=(*col, 255), width=z(2.5))
            d.rounded_rectangle([tx, ty, tx + z(9), ty + th], radius=z(4), fill=(*col, 255))
            d.text((tx + z(20), ty + z(8)), t1, font=tag_font, fill=(255, 255, 255, 255), anchor="lt")
            d.text((tx + z(20), ty + z(33)), t2, font=sub_font, fill=(*C["muted"], 255), anchor="lt")
        # "Atlantic Ocean" / "Pamlico Sound" water labels
        wf = font("medium", 15)
        busy = [(o[0] - z(8), o[1] - z(8), o[0] + o[2] + z(8), o[1] + o[3] + z(8)) for o in tags] + town_boxes
        for name, la, lo in (("ATLANTIC OCEAN", 35.80, -75.30), ("ATLANTIC OCEAN", 35.45, -75.30), ("ATLANTIC OCEAN", 36.20, -75.55),
                             ("PAMLICO SOUND", 35.42, -76.00), ("PAMLICO SOUND", 35.30, -75.95)):
            if any(name == n for n in getattr(build, "_placed", [])):
                continue
            x, y = proj(lo, la)
            tw = d.textlength(name, font=wf)
            box = (x - tw / 2, y - z(10), x + tw / 2, y + z(10))
            if not (z(10) < box[0] and box[2] < W_ - z(10) and z(10) < box[1] and box[3] < H_ - z(70)):
                continue
            if any(box[0] < b[2] and box[2] > b[0] and box[1] < b[3] and box[3] > b[1] for b in busy):
                continue
            d.text((x, y), name, font=wf, fill=(150, 170, 200, 200), anchor="mm")
            busy.append(box)
            build._placed = getattr(build, "_placed", []) + [name]
        build._placed = []
        _paste_rounded(cv, lay, mx, my)
        cv.d.rounded_rectangle([z(mx), z(my), z(mx + mw), z(my + mh)], radius=z(18), outline=(255, 255, 255, 90), width=z(2))
        chips = [(LEVELS[k][1], LEVELS[k][0].replace("OVERWASH ", "")) for k in (3, 2, 1)]
        chips = [(LEVELS[3][1], "OVERWASH LIKELY")]
        # 4:5 post: the map is short, so the legend goes bottom-right (open ocean under the tags), off the Ocracoke end
        lg_w = sum(cv.width(tx_, 19, "bold") + 46 for _, tx_ in chips) + 8 * (len(chips) - 1) + 20
        _legend_chips(cv, (mx + mw - 14 - lg_w) if fmt == "post" else (mx + 14), my + mh - 58, chips, mw - 28)
        _side(cv, px, py, pw_, ph_, head_col, "NC 12 · WORST FORECAST", head_label, meaning, rows,
              "OVERWASH LIKELY  ·  WINDOW (ET)")
        cv.footer({"location": {}, "issued_label": f"{now_local.strftime('%a %b')} {dnum(now_local)} {clock(now_local)} ET"},
                  source=f"USGS Total Water Level forecast ({run_lab.lower().replace(' run', '')} run) · NOAA tides · Experimental")
        path = Path(out_dir) / f"nc12_overwash_{fmt}.png"
        cv.save(path)
        outs.append(path)
    return outs


def _default_repo():
    """Your Weather Graphics Script folder: this script's own folder when it sits there (config.json + wxgfx/)."""
    for cand in (HERE, HERE.parent, HERE.parent / "wxrjm" / "weather-graphics"):
        if (cand / "config.json").exists() and (cand / "wxgfx").is_dir():
            return cand
    return HERE


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="NC 12 Overwash Outlook graphics. Run with no arguments to use live USGS data.")
    ap.add_argument("data", nargs="?", help="optional saved data .json (default: fetch live from USGS + NOAA)")
    ap.add_argument("--repo", default=str(_default_repo()), help="Weather Graphics Script folder (theme, fonts, logo)")
    ap.add_argument("--out", default=None, help="output folder (default: <repo>/output/nc12_overwash)")
    ap.add_argument("--formats", default="wide,post,vertical")
    a = ap.parse_args()
    out = Path(a.out) if a.out else Path(a.repo) / "output" / "nc12_overwash"
    out.mkdir(parents=True, exist_ok=True)
    if a.data:
        data = json.loads(Path(a.data).read_text(encoding="utf-8"))
    else:
        ua = "NC12-Overwash-Graphic (rickymatthewswx@gmail.com)"
        try:
            ua = json.loads((Path(a.repo) / "config.json").read_text(encoding="utf-8")).get("user_agent") or ua
        except Exception:
            pass
        print("Fetching the latest USGS Total Water Level forecast for NC 12...")
        data = fetch_live(ua)
        (out / "nc12_overwash_data.json").write_text(json.dumps(data), encoding="utf-8")   # saved so you can re-render without re-fetching
    for p in build(data, out, a.repo, a.formats.split(",")):
        print("Saved", p)
