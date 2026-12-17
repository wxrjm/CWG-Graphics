#!/usr/bin/env python3
"""Graphics Studio -- view the weather graphics, change their data and time, edit them, export on demand.

    python graphics_studio.py          (or double-click "Graphics Studio.bat")  ->  http://localhost:8772

* Data: a snapshot of everything run.py ingests (live NWS/NOAA/Open-Meteo data, or the built-in sample data), kept in
  studio/snapshot.pkl so the Studio opens instantly. "Refresh data" re-ingests (one graphic or everything).
* Time: "Forecast starts at" shifts the hourly series (48-hour gust bars, gust table, hourly, timelines...);
  RRFS Future Radar lets you pick which forecast hours fill the panels (e.g. 8 PM vs 11 PM);
  model maps let you pick the window start and length.
* Data table: edit any hourly value (gust, wind, temp, rain chance...) or drop an hour.
* EDIT mode: every bar, box, line, shape and piece of text the graphic draws is recorded as it's drawn, so on the
  preview you can click one and delete it, move it, or (text) change the words or size. Edits are kept per graphic
  and per size in studio/edits/<graphic>.json and re-applied on every render.
* Export: the shown size or all four sizes, to output/studio/<date>/ (and as a download).

Your scheduled run.py output is never touched: the drawing hooks are only switched on while the Studio renders.
Standard library + the graphics' own packages (Pillow, numpy).
"""
import base64
import contextlib
import copy
import http.server
import io
import json
import pickle
import socketserver
import sys
import threading
import time
import traceback
import urllib.parse
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import run  # noqa: E402
from wxgfx import folders, graphics, theme  # noqa: E402
from wxgfx.theme import C, Canvas, S, font, z  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

PORT = 8772
STUDIO = ROOT / "studio"
EDITS = STUDIO / "edits"
SNAP_FILE = STUDIO / "snapshot.pkl"
SCENES = STUDIO / "scenes"
PAGE = ROOT / "Graphics Studio.html"
FMTS = ["wide", "vertical", "post", "square"]
LOCK = threading.RLock()       # rendering uses module-level state (format, hooks): one render at a time

# graphics whose data is the hourly series -> they get the "Forecast starts at" control and the hourly data table
SERIES_GRAPHICS = {
    "gust_bars_48": "wind_hourly", "gust_bars_48_dir": "wind_hourly", "gust_table_48": "wind_hourly",
    "hourly": "hourly_ext", "precip_timeline": "hourly_ext", "today_vs_tomorrow": "hourly_ext", "what_to_expect": "hourly_ext",
    "rain_timing": "hourly_ext", "holiday_forecast": "hourly_ext",
}
SERIES_COLS = {"wind_hourly": ["gust", "wind", "dir"], "hourly_ext": ["temp", "pop", "qpf", "sky", "cond"]}


# =============================================================== snapshot (the ingested data)
class Snap:
    pkg = None
    cfg = None
    mode = None
    taken = None
    job = {"running": False, "log": "", "error": None, "done_at": None}


def _ingest(mode, only=None):
    """Run run.py's own ingest (everything it fetches before drawing) and capture the data package."""
    cap = {}
    saved = (run.render, run.update_latest, run.clean_old_runs, sys.argv)
    out_dir = ROOT / "output"
    before = {p.name for p in out_dir.iterdir()} if out_dir.exists() else set()
    run.render = lambda pkg, cfg, out, only=None: cap.update(pkg=pkg, cfg=cfg) or []
    run.update_latest = lambda *a, **k: None
    run.clean_old_runs = lambda *a, **k: 0
    sys.argv = ["run.py"] + (["--sample"] if mode == "sample" else []) + (["--only", ",".join(only)] if only else [])
    log = io.StringIO()
    try:
        with contextlib.redirect_stdout(log):
            run.main()
    finally:
        run.render, run.update_latest, run.clean_old_runs, sys.argv = saved
        if out_dir.exists():  # run.main makes an (empty) dated folder before drawing: remove it
            for p in out_dir.iterdir():
                if p.name not in before and p.is_dir() and not any(p.iterdir()):
                    p.rmdir()
    if "pkg" not in cap:
        raise RuntimeError("ingest finished without data:\n" + log.getvalue()[-1500:])
    pkg = cap["pkg"]
    if only and Snap.pkg is not None and Snap.mode == mode:  # refresh one graphic's data, keep the rest
        merged = dict(Snap.pkg)
        merged.update(pkg)
        pkg = merged
    Snap.pkg, Snap.cfg, Snap.mode, Snap.taken = pkg, cap["cfg"], mode, datetime.now()
    STUDIO.mkdir(exist_ok=True)
    try:
        with open(SNAP_FILE, "wb") as f:
            pickle.dump({"pkg": pkg, "cfg": Snap.cfg, "mode": mode, "taken": Snap.taken}, f, protocol=pickle.HIGHEST_PROTOCOL)
    except Exception as ex:  # keep working from memory
        print("  (snapshot not saved to disk:", ex, ")")
    return log.getvalue()


def start_ingest(mode, only=None):
    if Snap.job["running"]:
        return False

    def work():
        Snap.job.update(running=True, log=f"Getting {'sample' if mode == 'sample' else 'live'} data"
                        f"{' for ' + ', '.join(only) if only else ' for every graphic'}...\n", error=None)
        try:
            with LOCK:
                Snap.job["log"] += _ingest(mode, only)
        except Exception:
            Snap.job["error"] = traceback.format_exc()[-2000:]
        Snap.job.update(running=False, done_at=time.time())

    threading.Thread(target=work, daemon=True).start()
    return True


def load_snapshot():
    if SNAP_FILE.exists():
        try:
            with open(SNAP_FILE, "rb") as f:
                d = pickle.load(f)
            Snap.pkg, Snap.cfg, Snap.mode, Snap.taken = d["pkg"], d["cfg"], d["mode"], d["taken"]
            theme.configure(Snap.cfg)
            return True
        except Exception as ex:
            print("  (could not read studio/snapshot.pkl:", ex, ")")
    return False


# =============================================================== drawing hooks (EDIT mode)
class Rec:
    """Active while the Studio renders: numbers every Canvas and every primitive it draws, applies edits, records boxes."""
    cur = None

    def __init__(self, edits_by_serial):
        self.edits = edits_by_serial  # {canvas serial: {item key: {hide, dx, dy, text, scale}}}
        self.serial = 0
        self.canvases = []


_orig = {n: getattr(Canvas, n) for n in ("__init__", "rect", "line", "text", "paragraph", "spaced", "logo")}
_orig_poly, _orig_ell = ImageDraw.ImageDraw.polygon, ImageDraw.ImageDraw.ellipse


def _st(cv):
    return getattr(cv, "_st", None) if Rec.cur is not None else None


_HOOK_FILES = {__file__, Path(__file__).with_suffix(".pyc").as_posix()}


def _site():
    """The line of graphics code that asked for this drawing (skipping these hooks and PIL itself)."""
    f = sys._getframe(2)
    while f and (f.f_code.co_filename in _HOOK_FILES or "PIL" in f.f_code.co_filename.replace("\\", "/").split("/")):
        f = f.f_back
    return f"{Path(f.f_code.co_filename).stem}.{f.f_lineno}" if f else "?"


def _key(cv, prefix):
    """Stable id for one drawn item: which line of code drew it + which time that line ran (bar 0, bar 1...).
    Tied to the code, not to the data, so a moved title stays the title when the data or time changes."""
    st = cv._st
    if st["group"]:
        return st["group"]
    site = f"{prefix}:{_site()}"
    n = st["cnt"].get(site, 0)
    st["cnt"][site] = n + 1
    return f"{site}#{n}"


def _edit(cv, key):
    return (Rec.cur.edits.get(cv._ss) or {}).get(key) or {}


def _item(cv, key, kind, bbox, **info):
    st = cv._st
    it = st["items"].get(key)
    bbox = [float(v) for v in bbox]
    if it is None:
        st["items"][key] = dict(id=key, kind=kind, bbox=bbox, **info)
        st["order"].append(key)
    else:
        b = it["bbox"]
        it["bbox"] = [min(b[0], bbox[0]), min(b[1], bbox[1]), max(b[2], bbox[2]), max(b[3], bbox[3])]
        if "text" in info and "text" in it and kind == "text" and it.get("group"):
            it["text"] = (it["text"] + (" " if len(info["text"]) > 1 else "") + info["text"]).strip()


def h_init(self, cfg):
    _orig["__init__"](self, cfg)
    if Rec.cur is not None:
        Rec.cur.serial += 1
        self._ss = Rec.cur.serial
        self._st = {"items": {}, "order": [], "cnt": {}, "group": None}
        Rec.cur.canvases.append(self)


def h_text(self, x, y, s, size, weight="bold", fill=None, anchor="la", stroke=0, stroke_fill=None, maxw=None):
    if _st(self) is None:
        return _orig["text"](self, x, y, s, size, weight, fill, anchor, stroke, stroke_fill, maxw)
    grp = self._st["group"]
    key = _key(self, "t")
    e = {} if grp else _edit(self, key)  # inside a paragraph/spaced group the group's own edit was already applied
    s2 = s if grp else e.get("text", s)
    fs = size
    if self.social and not getattr(self, "_raw", False):
        fs = self._social_size(size)
        if fs is None:
            return 0
    fs = self.fit(s2, fs, weight, maxw) if maxw else fs
    used = fs
    fs = fs * float(e.get("scale", 1) or 1)
    dx, dy = float(e.get("dx", 0)), float(e.get("dy", 0))
    f = font(weight, fs)
    pos = (z(x + dx), z(y + dy))
    bb = self.d.textbbox(pos, s2, font=f, anchor=anchor, stroke_width=z(stroke))
    _item(self, key, "text", [v / S for v in bb], text=s2, orig=s if not grp else None, group=bool(grp),
          hidden=bool(e.get("hide")), size=round(fs, 1))
    if not e.get("hide"):
        self.d.text(pos, s2, font=f, fill=fill or C["text"], anchor=anchor, stroke_width=z(stroke),
                    stroke_fill=stroke_fill or C["shadow"])
    return used


def _grouped(name, text_arg):
    def h(self, *a, **k):
        if _st(self) is None or self._st["group"]:
            return _orig[name](self, *a, **k)
        site = f"g:{_site()}"
        n = self._st["cnt"].get(site, 0)
        self._st["cnt"][site] = n + 1
        key = f"{site}#{n}"
        e = _edit(self, key)
        a = list(a)
        if e.get("text") is not None and len(a) > text_arg:
            a[text_arg] = e["text"]
        if e.get("dx") or e.get("dy"):
            a[0] = a[0] + float(e.get("dx", 0))
            a[1] = a[1] + float(e.get("dy", 0))
        if e.get("hide"):  # still measure it (so it can be clicked and brought back), without drawing
            self._st["group"] = key
            saved_d = self.d
            self.d = ImageDraw.Draw(Image.new("RGBA", (8, 8)), "RGBA")
            self.d.textbbox = saved_d.textbbox
            try:
                return _orig[name](self, *a, **k)
            finally:
                self.d = saved_d
                self._st["group"] = None
                if key in self._st["items"]:
                    self._st["items"][key]["hidden"] = True
        self._st["group"] = key
        try:
            return _orig[name](self, *a, **k)
        finally:
            self._st["group"] = None
            if key in self._st["items"]:
                self._st["items"][key].update(paragraph=True, hidden=False, text=str(a[text_arg]) if len(a) > text_arg else "")
    return h


def h_rect(self, x, y, w, h, fill, r=0):
    if _st(self) is None:
        return _orig["rect"](self, x, y, w, h, fill, r)
    key = _key(self, "r")
    e = _edit(self, key)
    dx, dy = float(e.get("dx", 0)), float(e.get("dy", 0))
    _item(self, key, "box", [x + dx, y + dy, x + dx + w, y + dy + h], hidden=bool(e.get("hide")),
          fill=list(fill) if isinstance(fill, (tuple, list)) else fill)
    if not e.get("hide"):
        _orig["rect"](self, x + dx, y + dy, w, h, fill, r)


def h_line(self, pts, fill, width):
    if _st(self) is None:
        return _orig["line"](self, pts, fill, width)
    key = _key(self, "l")
    e = _edit(self, key)
    dx, dy = float(e.get("dx", 0)), float(e.get("dy", 0))
    pts = [(a + dx, b + dy) for a, b in pts]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    pad = max(2.0, width / 2 + 2)
    _item(self, key, "line", [min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad], hidden=bool(e.get("hide")))
    if not e.get("hide"):
        _orig["line"](self, pts, fill, width)


def h_logo(self, rule_y):
    if _st(self) is None:
        return _orig["logo"](self, rule_y)
    e = _edit(self, "logo")
    h = 112 if not self.tall else 100
    _item(self, "logo", "logo", [self.W - self.M - 330, rule_y - 8 - h, self.W - self.M, rule_y - 8], hidden=bool(e.get("hide")))
    if not e.get("hide"):
        self._st["group"] = "logo"
        try:
            _orig["logo"](self, rule_y)
        finally:
            self._st["group"] = None


def _canvas_of(draw):
    if Rec.cur is None:
        return None
    for cv in Rec.cur.canvases:
        if getattr(cv, "d", None) is draw and getattr(cv, "_st", None) is not None and not cv._st["group"]:
            return cv
    return None


def _pts(xy):
    xy = list(xy)
    if xy and not isinstance(xy[0], (tuple, list)):
        xy = [(xy[i], xy[i + 1]) for i in range(0, len(xy), 2)]
    return [(float(a), float(b)) for a, b in xy]


def h_polygon(self, xy, *a, **k):
    cv = _canvas_of(self)
    if cv is None:
        return _orig_poly(self, xy, *a, **k)
    key = _key(cv, "p")
    e = _edit(cv, key)
    ddx, ddy = z(float(e.get("dx", 0))), z(float(e.get("dy", 0)))
    pts = [(x + ddx, y + ddy) for x, y in _pts(xy)]
    xs, ys = [p[0] / S for p in pts], [p[1] / S for p in pts]
    _item(cv, key, "shape", [min(xs), min(ys), max(xs), max(ys)], hidden=bool(e.get("hide")))
    if not e.get("hide"):
        return _orig_poly(self, pts, *a, **k)


def h_ellipse(self, xy, *a, **k):
    cv = _canvas_of(self)
    if cv is None:
        return _orig_ell(self, xy, *a, **k)
    key = _key(cv, "e")
    e = _edit(cv, key)
    ddx, ddy = z(float(e.get("dx", 0))), z(float(e.get("dy", 0)))
    pts = [(x + ddx, y + ddy) for x, y in _pts(xy)]
    _item(cv, key, "shape", [pts[0][0] / S, pts[0][1] / S, pts[1][0] / S, pts[1][1] / S], hidden=bool(e.get("hide")))
    if not e.get("hide"):
        return _orig_ell(self, pts, *a, **k)


Canvas.__init__, Canvas.text, Canvas.rect, Canvas.line, Canvas.logo = h_init, h_text, h_rect, h_line, h_logo
Canvas.paragraph = _grouped("paragraph", 2)
Canvas.spaced = _grouped("spaced", 2)
ImageDraw.ImageDraw.polygon, ImageDraw.ImageDraw.ellipse = h_polygon, h_ellipse


# =============================================================== data + time edits
def _dt(s):
    return datetime.fromisoformat(s) if isinstance(s, str) else s


def _same_clock(value, avail):
    """A saved time that isn't in the current data (e.g. a scene saved yesterday, reopened on fresh data) ->
    the first available time at the same local clock time (8 PM stays 8 PM). None if nothing fits."""
    if not value:
        return None
    if value in avail or not avail:
        return value
    want = _dt(value)
    try:
        tz = run_tz()
        wl = want.astimezone(tz)
        for t in avail:
            tl = _dt(t).astimezone(tz)
            if (tl.hour, tl.minute) == (wl.hour, wl.minute) and _dt(t) >= _dt(avail[0]):
                return t
    except Exception:
        pass
    return None


def build_pkg(key, data):
    """Snapshot -> a copy with this graphic's data/time edits applied (the snapshot itself is never changed)."""
    pkg, cfg = dict(Snap.pkg), copy.deepcopy(Snap.cfg)
    data = data or {}
    times = [h["time"] for h in (pkg.get("hourly_ext") or pkg.get("wind_hourly") or [])]
    start = _same_clock(data.get("start"), times)
    vals = data.get("values") or {}     # {series: {time iso: {field: value}}}
    dropped = data.get("dropped") or {}  # {series: [time iso, ...]}
    for series in ("wind_hourly", "hourly_ext"):
        lst = pkg.get(series)
        if not lst:
            continue
        out = []
        for h in lst:
            t = h.get("time")
            if t in (dropped.get(series) or []):
                continue
            if start and _dt(t) < _dt(start):
                continue
            h = dict(h)
            h.update((vals.get(series) or {}).get(t) or {})
            out.append(h)
        pkg[series] = out
    if (start or vals.get("hourly_ext") or dropped.get("hourly_ext")) and pkg.get("hourly_ext"):
        pkg["hourly"] = [{"time": h["time"], "label": _dt(h["time"]).strftime("%I%p").lstrip("0"), "temp": h.get("temp"),
                          "pop": h.get("pop"), "icon": h.get("icon")} for h in pkg["hourly_ext"][:24]]
    m = pkg.get("_models")
    if m and (data.get("radar_frames") or data.get("model_start")):
        m = dict(m)
        if data.get("radar_frames") and (m.get("rrfs") or {}).get("radar"):
            r = dict(m["rrfs"])
            avail = [fr[0].isoformat() for fr in r["radar"]]
            want = {_same_clock(v, avail) for v in data["radar_frames"]}
            pick = [fr for fr in r["radar"] if fr[0].isoformat() in want]
            if len(pick) >= 2:
                r["radar"] = pick
            m["rrfs"] = r
        if data.get("model_start"):
            om = next(iter((m.get("om") or {}).values()), None)
            ms = _same_clock(data["model_start"], [t.isoformat() for t in om["times"]] if om else [])
            if ms:
                m["now"] = _dt(ms)
        pkg["_models"] = m
    if data.get("model_hours"):
        h = int(data["model_hours"])
        cfg["model_rain_hours"] = cfg["model_compare_hours"] = cfg["model_gust_hours"] = h
    return pkg, cfg


def time_info(key):
    """What the Time and Data panels can offer for this graphic."""
    p = Snap.pkg or {}
    tz = run_tz()
    info = {"series": None, "starts": [], "radar": [], "model": None}
    series = SERIES_GRAPHICS.get(key)
    if series and p.get(series):
        lst = Snap.pkg[series]
        info["series"] = {"name": series, "cols": SERIES_COLS.get(series, []),
                          "rows": [{"time": h["time"], **{c: h.get(c) for c in SERIES_COLS.get(series, [])}} for h in lst]}
        info["starts"] = [{"value": h["time"], "label": _dt(h["time"]).astimezone(tz).strftime("%a %I %p").replace(" 0", " ")}
                          for h in lst[:72]]
    m = p.get("_models") or {}
    if key == "rrfs_maps" and (m.get("rrfs") or {}).get("radar"):
        info["radar"] = [{"value": fr[0].isoformat(), "label": fr[0].astimezone(tz).strftime("%a %I %p").replace(" 0", " ")}
                         for fr in m["rrfs"]["radar"]]
    if key == "model_maps" and m.get("om"):
        any_m = next(iter(m["om"].values()))
        now = m.get("now")
        info["model"] = {"starts": [{"value": t.isoformat(), "label": t.astimezone(tz).strftime("%a %I %p").replace(" 0", " ")}
                                    for t in any_m["times"] if (now is None or t >= now - timedelta(hours=1))][:72],
                         "hours": [6, 12, 18, 24, 36, 48, 72]}
    return info


def run_tz():
    from zoneinfo import ZoneInfo
    try:
        return ZoneInfo((Snap.cfg or {}).get("location", {}).get("tz") or (Snap.cfg or {}).get("timezone") or "America/New_York")
    except Exception:
        return ZoneInfo("America/New_York")


# =============================================================== render
MAPS = {}  # (key, fmt) -> {output name: canvas serial}  (which canvas is which output, learned from a render)


def _model_names():
    om = ((Snap.pkg or {}).get("_models") or {}).get("om") or {}
    names = [f"model_{kind}_{k}" for k in om for kind in ("rain", "gust", "wind")]
    return names + [f"model_compare_{kind}" for kind in ("rain", "gust", "wind")]


def _run(key, pkg, cfg, eds, output=None):
    """Draw one graphic with the hooks on. Model Maps (dozens of maps) only draws the map being looked at."""
    from wxgfx import models
    saved = (models._single, models._compare)
    if key == "model_maps" and output:
        if output.startswith("model_compare_"):
            kind = output.rsplit("_", 1)[1]
            models._single = lambda *a, **k: None
            models._compare = lambda k_, *a, **kw: saved[1](k_, *a, **kw) if k_ == kind else None
        else:
            mk = output.split("_", 2)[2]
            m = dict(pkg["_models"])
            m["om"] = {mk: m["om"][mk]} if mk in (m.get("om") or {}) else {}
            pkg = dict(pkg)
            pkg["_models"] = m
            models._compare = lambda *a, **k: None
    Rec.cur = Rec(eds)
    try:
        res = graphics.GRAPHICS[key](pkg, cfg)
    finally:
        rec, Rec.cur = Rec.cur, None
        models._single, models._compare = saved
    if res is None:
        return [], rec
    outs = res if isinstance(res, list) else [(key, res)]
    return [(n, c) for n, c in outs if c is not None], rec


def render(key, fmt, data, draw, output=None):
    """-> (list of (output name, canvas), every output name this graphic makes) at this size, with every edit applied."""
    if key not in graphics.GRAPHICS:
        raise KeyError(f"unknown graphic {key}")
    with LOCK:
        theme.configure(Snap.cfg)
        theme.set_format(fmt)
        pkg, cfg = build_pkg(key, data)
        names = None
        if key == "model_maps":
            names = _model_names()
            output = output if output in names else (names[0] if names else None)
        mkey = (key, fmt, output if key == "model_maps" else None)
        by_out = (draw or {}).get(fmt) or {}
        mp = MAPS.get(mkey) or {}
        eds = {mp[n]: e for n, e in by_out.items() if n in mp and e}
        outs, _ = _run(key, pkg, cfg, eds, output)
        got = {n: getattr(c, "_ss", None) for n, c in outs}
        MAPS[mkey] = got
        if any(by_out.values()) and any(got.get(n) != mp.get(n) for n in by_out if by_out[n] and n in got):
            eds = {got[n]: e for n, e in by_out.items() if n in got and e}  # first look at this graphic: render again with edits
            outs, _ = _run(key, pkg, cfg, eds, output)
        return outs, (names or [n for n, _ in outs])


def png_of(cv, scale=1):
    im = cv.img if scale == 2 else cv.img.resize((cv.W, cv.H), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "PNG", optimize=scale == 1)
    return b.getvalue()


def items_of(cv):
    st = getattr(cv, "_st", None) or {"order": [], "items": {}}
    out = []
    for k in st["order"]:
        it = dict(st["items"][k])
        x0, y0, x1, y1 = it["bbox"]
        if x1 - x0 < 1 or y1 - y0 < 1 or x1 < 0 or y1 < 0 or x0 > cv.W or y0 > cv.H:
            continue
        if it["kind"] == "box" and (x1 - x0) >= cv.W * 0.98 and (y1 - y0) >= cv.H * 0.98:
            continue  # full-canvas background
        out.append(it)
    return out


ACRONYMS = {"Rrfs": "RRFS", "Ffg": "FFG", "Ndfd": "NDFD", "Spc": "SPC", "Cpc": "CPC", "Wpc": "WPC", "Nhc": "NHC", "Uv": "UV", "Hr ": "HR "}


def nice(title):
    for a, b in ACRONYMS.items():
        title = title.replace(a, b)
    return title


def catalog():
    order = list((Snap.cfg or {}).get("graphics") or [])
    keys = order + [k for k in graphics.GRAPHICS if k not in order]
    out = []
    for k in keys:
        if k not in graphics.GRAPHICS:
            continue
        out.append({"key": k, "title": nice(folders.pretty(k)), "category": folders.category(k), "enabled": k in order,
                    "edited": (EDITS / f"{k}.json").exists()})
    return out


def load_edits(key):
    f = EDITS / f"{key}.json"
    if f.exists():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"data": {}, "draw": {}}


def save_edits(key, data, draw):
    EDITS.mkdir(parents=True, exist_ok=True)
    f = EDITS / f"{key}.json"
    clean_draw = {fmt: {o: e for o, e in (outs or {}).items() if e} for fmt, outs in (draw or {}).items()}
    clean_draw = {fmt: v for fmt, v in clean_draw.items() if v}
    if not (data or {}) and not clean_draw:
        if f.exists():
            f.unlink()
        return
    f.write_text(json.dumps({"data": data or {}, "draw": clean_draw}, indent=1), encoding="utf-8")


def export(key, fmts, output, data, draw, hires=False):
    day = datetime.now().strftime("%Y-%m-%d")
    dest = ROOT / "output" / "studio" / day
    dest.mkdir(parents=True, exist_ok=True)
    files = []
    for fmt in fmts:
        outs, _ = render(key, fmt, data, draw, output)
        for n, cv in outs:
            if output and n != output:
                continue
            name = folders.pretty(n.split("/")[-1]) + ("" if fmt == "wide" else f" - {fmt.title()}") + (" @2x" if hires else "") + ".png"
            p = dest / name
            p.write_bytes(png_of(cv, 2 if hires else 1))
            files.append(str(p.relative_to(ROOT)).replace("\\", "/"))
    return files


# =============================================================== scenes (saved, named versions of a graphic)
def list_scenes():
    out = []
    for f in sorted(SCENES.glob("*.json")) if SCENES.exists() else []:
        try:
            sc = json.loads(f.read_text(encoding="utf-8"))
            sc["has_thumb"] = (SCENES / f"{sc['id']}.png").exists()
            out.append(sc)
        except Exception:
            pass
    return sorted(out, key=lambda x: x.get("updated", ""), reverse=True)


def save_scene(b):
    SCENES.mkdir(parents=True, exist_ok=True)
    sid = b.get("id") or datetime.now().strftime("s%Y%m%d%H%M%S%f")[:-3]
    f = SCENES / f"{sid}.json"
    old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    sc = {"id": sid, "name": (b.get("name") or "Untitled scene").strip()[:120], "key": b["key"],
          "title": nice(folders.pretty(b["key"])), "fmt": b.get("fmt") or "wide", "output": b.get("output"),
          "data": b.get("data") or {}, "draw": b.get("draw") or {}, "created": old.get("created") or datetime.now().isoformat(timespec="seconds"),
          "updated": datetime.now().isoformat(timespec="seconds")}
    f.write_text(json.dumps(sc, indent=1), encoding="utf-8")
    try:  # thumbnail of what it looks like right now
        outs, _ = render(sc["key"], sc["fmt"], sc["data"], sc["draw"], sc["output"])
        cv = dict(outs).get(sc["output"]) or (outs[0][1] if outs else None)
        if cv is not None:
            im = cv.img.copy()
            im.thumbnail((480, 480), Image.LANCZOS)
            im.save(SCENES / f"{sid}.png", optimize=True)
    except Exception as ex:
        print("  (scene thumbnail failed:", ex, ")")
    return sc


# =============================================================== HTTP
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *a):
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, default=str).encode("utf-8"), "application/json; charset=utf-8")

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        q = urllib.parse.parse_qs(u.query)
        try:
            if u.path in ("/", "/index.html"):
                return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            if u.path.startswith("/files/"):  # exported images (download links)
                p = (ROOT / urllib.parse.unquote(u.path[7:])).resolve()
                if ROOT / "output" in p.parents and p.is_file():
                    return self._send(200, p.read_bytes(), "image/png")
                return self._json(404, {"error": "not found"})
            if u.path == "/api/state":
                return self._json(200, {"has_data": Snap.pkg is not None, "mode": Snap.mode,
                                        "taken": Snap.taken.strftime("%a %b %d %I:%M %p").replace(" 0", " ") if Snap.taken else None,
                                        "issued": (Snap.pkg or {}).get("issued_label"), "job": Snap.job, "graphics": catalog()})
            if u.path == "/api/job":
                return self._json(200, Snap.job)
            if u.path == "/api/scenes":
                return self._json(200, {"scenes": list_scenes()})
            if u.path.startswith("/scene-thumb/"):
                p = SCENES / Path(urllib.parse.unquote(u.path[13:])).name
                if p.suffix == ".png" and p.is_file():
                    return self._send(200, p.read_bytes(), "image/png")
                return self._json(404, {"error": "not found"})
            if u.path == "/api/info":
                key = q["key"][0]
                if Snap.pkg is None:
                    return self._json(409, {"error": "no data yet"})
                return self._json(200, {"time": time_info(key), "edits": load_edits(key)})
        except Exception as ex:
            return self._json(500, {"error": str(ex), "trace": traceback.format_exc()[-1500:]})
        self._json(404, {"error": "not found"})

    def do_POST(self):
        u = urllib.parse.urlsplit(self.path)
        try:
            b = self._body()
            if u.path == "/api/ingest":
                ok = start_ingest(b.get("mode", "live"), b.get("only") or None)
                return self._json(200 if ok else 409, {"started": ok, "job": Snap.job})
            if u.path == "/api/scenes/delete":
                for ext in (".json", ".png"):
                    p = SCENES / (Path(str(b.get("id"))).name + ext)
                    if p.exists():
                        p.unlink()
                return self._json(200, {"ok": True})
            if Snap.pkg is None:
                return self._json(409, {"error": "No data yet -- click Refresh data (Live or Sample)."})
            if u.path == "/api/scenes/save":
                return self._json(200, {"scene": save_scene(b)})
            key = b["key"]
            if u.path == "/api/render":
                fmt = b.get("fmt") if b.get("fmt") in FMTS else "wide"
                t0 = time.time()
                outs, names = render(key, fmt, b.get("data"), b.get("draw"), b.get("output"))
                if b.get("save", True):
                    save_edits(key, b.get("data"), b.get("draw"))
                tabs = [{"name": n, "title": nice(folders.pretty(n.split("/")[-1]))} for n in names]
                if not outs:
                    return self._json(200, {"outputs": tabs, "output": b.get("output"), "note": "Not drawn with the current data "
                                            "(it only appears when the weather calls for it). Try another time, Live data, or Sample data."})
                made = dict(outs)
                pick = b.get("output") if b.get("output") in made else outs[0][0]
                cv = made[pick]
                return self._json(200, {"outputs": tabs,
                                        "output": pick, "w": cv.W, "h": cv.H, "items": items_of(cv),
                                        "png": "data:image/png;base64," + base64.b64encode(png_of(cv)).decode(),
                                        "ms": int((time.time() - t0) * 1000)})
            if u.path == "/api/export":
                fmts = [f for f in (b.get("fmts") or ["wide"]) if f in FMTS]
                files = export(key, fmts, b.get("output"), b.get("data"), b.get("draw"), bool(b.get("hires")))
                return self._json(200, {"files": files})
            if u.path == "/api/reset":
                save_edits(key, {}, {})
                return self._json(200, {"ok": True})
        except Exception as ex:
            return self._json(500, {"error": str(ex), "trace": traceback.format_exc()[-2000:]})
        self._json(404, {"error": "not found"})


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    print("=" * 60)
    print(" Graphics Studio  --  Meteorologist Ricky Matthews graphics")
    print("=" * 60)
    if load_snapshot():
        print(f" Data: {Snap.mode} snapshot from {Snap.taken:%a %b %d %I:%M %p}")
    else:
        print(" No saved data yet: loading the sample data (use 'Refresh data' for live data)...")
        start_ingest("sample")
    port = PORT
    for p in range(PORT, PORT + 20):
        try:
            httpd = Server(("127.0.0.1", p), Handler)
            port = p
            break
        except OSError:
            continue
    else:
        raise SystemExit("No free port near 8772.")
    url = f"http://localhost:{port}/"
    print(f" Open: {url}   (leave this window open; Ctrl+C to stop)")
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
