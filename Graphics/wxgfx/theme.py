"""Drawing primitives in the Carolina Weather Group look:
blue header bar across the top, light gray body, white cards with blue accents, navy type.
Everything is drawn at 2x and downsampled for clean edges. Design coords are 1920x1080.
"""
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, S = 1920, 1080, 2
# output formats: wide = TV/OBS/YouTube, vertical = Stories/Reels/TikTok (9:16), post = FB/IG feed (4:5)
FORMATS = {"wide": (1920, 1080), "vertical": (1080, 1920), "post": (1080, 1350), "square": (1080, 1080)}
FMT = "wide"


def set_format(name):
    global FMT
    FMT = name if name in FORMATS else "wide"
ROOT = Path(__file__).resolve().parent.parent

# Carolina Weather Group look: full-width blue header bar, light gray body, white cards, navy type.
C = {
    "bg_top": (236, 239, 244), "bg_bot": (214, 220, 229), "glow": (248, 249, 251),
    "panel": (22, 86, 186, 255), "panel_hi": (40, 112, 214, 255),
    "text": (255, 255, 255), "muted": (200, 224, 252), "rule": (85, 153, 250),
    "ink": (16, 42, 92), "ink_muted": (78, 94, 122),  # text sitting straight on the gray background
    # Carolina Weather Group header band: full-width blue, white title, logo-blue accent stripe
    "band": (14, 64, 160), "band_text": (255, 255, 255), "band_sub": (190, 220, 255), "band_accent": (85, 153, 250),
    "bar": (30, 104, 214), "rain": (22, 120, 235), "sun": (255, 186, 20),
    "cloud": (250, 252, 255), "cloud_dark": (150, 162, 182), "bolt": (255, 196, 0),
    "shadow": (10, 26, 62),
    "band": (20, 84, 190), "band_dark": (12, 58, 148), "band_text": (255, 255, 255), "band_sub": (206, 228, 255),
    "band_accent": (85, 153, 250), "card_edge": (196, 207, 224), "chip": (14, 52, 128),
    # map palette (shared by every map module)
    "water": (176, 206, 244), "land": (246, 248, 251), "land_far": (232, 236, 242),
    "county": (168, 182, 204), "state_line": (16, 62, 150), "map_text": (255, 255, 255), "map_stroke": (10, 26, 62),
}
FONT_FILES = {"bold": "Poppins-Bold.ttf", "medium": "Poppins-Medium.ttf",
              "regular": "Poppins-Regular.ttf", "light": "Poppins-Light.ttf"}
_fonts = {}


def configure(cfg):
    from . import region
    region.configure(cfg)
    for k, v in (cfg.get("colors") or {}).items():
        C[k] = tuple(v)
    for k, v in (cfg.get("fonts") or {}).items():
        FONT_FILES[k] = v


def font(weight, size):
    key = (weight, size)
    if key not in _fonts:
        p = Path(FONT_FILES[weight])
        if not p.is_absolute():
            p = ROOT / "fonts" / p
        _fonts[key] = ImageFont.truetype(str(p), int(size * S))
    return _fonts[key]


def z(v):
    return int(round(v * S))


def _lum(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def _is_white(c, lo=228):
    return c[0] >= lo and c[1] >= lo and c[2] >= lo


def _is_navy(c):
    return c[0] < 60 and c[1] < 70 and c[2] < 120 and c[2] >= c[0]


def readable(fill, bg):
    """Keep type legible on the light CWG background: the original graphics were drawn light-on-navy, so any
    colour that would wash out against what's underneath is swapped (white/gray -> navy) or darkened (hues)."""
    a = fill[3:] if len(fill) > 3 else ()
    lb, lf = _lum(bg), _lum(fill)
    if abs(lb - lf) >= 95:
        return fill
    mx, mn = max(fill[:3]), min(fill[:3])
    sat = (mx - mn) / mx if mx else 0
    if lb > 150:  # light background
        if sat < 0.28:
            return (*(C["text"] if lf > 215 else C["muted"]), *a)
        f = fill[:3]
        for _ in range(8):
            if lb - _lum(f) >= 95:
                break
            f = tuple(int(v * 0.84) for v in f)
        return (*f, *a)
    if sat < 0.28 or lf < 110:
        return (255, 255, 255, *a)
    f = fill[:3]
    for _ in range(8):
        if _lum(f) - lb >= 95:
            break
        f = tuple(int(v + (255 - v) * 0.22) for v in f)
    return (*f, *a)


def _background(w, h):
    size = (w * S, h * S)
    mask = Image.linear_gradient("L").resize(size)
    return Image.composite(Image.new("RGB", size, C["bg_bot"]), Image.new("RGB", size, C["bg_top"]), mask)


def cfg_footer_short(cv):
    return cv.cfg.get("footer_minimal", True)


class Canvas:
    def __init__(self, cfg):
        self.cfg = cfg
        self.fmt = FMT
        self.W, self.H = FORMATS[FMT]
        self.tall = self.H >= self.W  # square uses the narrow layouts too
        self.square = self.H == self.W
        # social formats: fewer words, bigger type. Secondary text under social_min_text px is not drawn, the rest is enlarged.
        self.social = bool(self.tall and cfg.get("social_minimal", True))
        self.minimal = bool(cfg.get("text_minimal", True))  # drop explanatory prose and agency boilerplate
        self.M = 70 if not self.tall else 56  # side margin
        self.img = _background(self.W, self.H)  # RGB so RGBA fills blend
        self.d = ImageDraw.Draw(self.img, "RGBA")

    # ---- primitives (design coordinates) ----
    def under(self, x0, y0, x1, y1):
        """Average colour of the canvas inside a box (supersampled px)."""
        x0, y0 = max(0, int(x0)), max(0, int(y0))
        x1, y1 = min(self.img.width, int(x1)), min(self.img.height, int(y1))
        if x1 - x0 < 2 or y1 - y0 < 2:
            return C["bg_top"]
        return self.img.crop((x0, y0, x1, y1)).resize((1, 1), Image.BOX).getpixel((0, 0))[:3]

    def rect(self, x, y, w, h, fill, r=0, outline=None, ow=3):
        if fill is not None and len(fill) == 4 and (_is_white(fill) or _is_navy(fill)) and fill[3] < 250:
            bg = self.under(z(x), z(y), z(x + w), z(y + h))
            if _is_white(fill) and fill[3] <= 110 and _lum(bg) > 170:  # old translucent glass panel -> solid card
                fill = C["panel_hi"] if fill[3] > 20 and fill[3] != C["panel"][3] else C["panel"]
                if outline is None and w > 60 and h > 40:
                    outline, ow = C["card_edge"], 1.5
            elif _is_navy(fill):  # old navy chip -> CWG blue chip
                fill = (*C["chip"], max(fill[3], 225))
        elif fill is not None and len(fill) == 3 and _is_navy(fill):
            fill = C["chip"]
        if outline is not None and _is_white(outline, 215):
            if _lum(self.under(z(x), z(y), z(x + w), z(y + h))) > 170 and not (fill and _lum(fill) < 150 and (len(fill) < 4 or fill[3] > 200)):
                outline = C["card_edge"]
        self.d.rounded_rectangle([z(x), z(y), z(x + w), z(y + h)], radius=z(r), fill=fill,
                                 outline=outline, width=max(1, z(ow)) if outline else 0)

    def line(self, pts, fill, width):
        if fill is not None and _is_white(fill, 215) and pts:
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            if _lum(self.under(z(min(xs)) - 4, z(min(ys)) - 4, z(max(xs)) + 4, z(max(ys)) + 4)) > 170:
                fill = (*C["card_edge"], *fill[3:]) if width < 4 else (*C["rule"], *fill[3:])
        self.d.line([(z(a), z(b)) for a, b in pts], fill=fill, width=z(width), joint="curve")

    def _social_size(self, size):
        """-> enlarged size for social formats, or None for tiny secondary text that gets left out."""
        if size < self.cfg.get("social_min_text", 0):
            return None
        k = self.cfg.get("social_scale", 1.0)
        return size * k if size <= 34 else size * (1 + (k - 1) * 0.5) if size <= 48 else size

    def text(self, x, y, s, size, weight="bold", fill=None, anchor="la", stroke=0, stroke_fill=None, maxw=None):
        if self.social and not getattr(self, "_raw", False):
            size = self._social_size(size)
            if size is None:
                return 0
        size = self.fit(s, size, weight, maxw) if maxw else size
        fnt = font(weight, size)
        if stroke:  # outlined label (map style): white type, navy outline unless told otherwise
            fill = fill or C["map_text"]
        elif not getattr(self, "_keep", False):
            fill = fill or C["text"]
            try:
                bx = self.d.textbbox((z(x), z(y)), s, font=fnt, anchor=anchor)
                fill = readable(tuple(fill), self.under(*bx))
            except Exception:
                pass
        self.d.text((z(x), z(y)), s, font=fnt, fill=fill or C["text"], anchor=anchor,
                    stroke_width=z(stroke), stroke_fill=stroke_fill or C["shadow"])
        return size

    def width(self, s, size, weight="bold"):
        return self.d.textlength(s, font=font(weight, size)) / S

    def fit(self, s, size, weight, maxw, floor=14):
        while size > floor and self.width(s, size, weight) > maxw:
            size -= 1
        return size

    def wrap(self, s, size, weight, maxw):
        lines, cur = [], ""
        for word in s.split():
            t = f"{cur} {word}".strip()
            if self.width(t, size, weight) <= maxw or not cur:
                cur = t
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
        return lines

    def paragraph(self, x, y, s, size, weight, maxw, max_lines=4, lh=1.32, fill=None, anchor="la", valign=None, box_h=None):
        """Wrap text; shrink until it fits max_lines. valign='middle' centers in box_h."""
        if self.social and size < self.cfg.get("social_para_min", 0):
            return 0  # social formats: no small prose
        while True:
            lines = self.wrap(s, size, weight, maxw)
            if len(lines) <= max_lines or size <= 16:
                break
            size -= 1
        total = len(lines) * size * lh
        if valign == "middle" and box_h:
            y = y + (box_h - total) / 2
        for i, ln in enumerate(lines):
            ax = x
            self.text(ax, y + i * size * lh, ln, size, weight, fill, anchor=anchor)
        return total

    def layer(self, draw_fn):
        """Draw onto a transparent layer (allows erasing, e.g. moon crescents)."""
        lay = Image.new("RGBA", self.img.size, (0, 0, 0, 0))
        draw_fn(ImageDraw.Draw(lay))
        self.img = Image.alpha_composite(self.img.convert("RGBA"), lay).convert("RGB")
        self.d = ImageDraw.Draw(self.img, "RGBA")

    # ---- theme pieces ----
    @property
    def top(self):
        """First usable y below the header."""
        return 205

    @property
    def bottom(self):
        """Last usable y above the footer."""
        return self.H - 75

    def split(self):
        """(map_box, panel_box) for map + side-panel graphics: side by side when wide, stacked when tall."""
        top, M = self.top, self.M
        if not self.tall:
            return (70, top, 1020, 800), (1120, top, 730, 800)
        mw = self.W - 2 * M
        mh = int(mw * (1.0 if self.fmt == "vertical" else 0.42 if self.fmt == "square" else 0.52))
        py = top + mh + 22
        return (M, top, mw, mh), (M, py, mw, self.bottom - py)

    BAND_H = 186  # blue header bar height (design px)

    def header(self, title, subtitle=None, rule_color=None, subtitle_color=None):
        """CWG look: blue bar all the way across, white title, CWG logo at the right, accent stripe underneath
        (the stripe takes the alert colour when one is given)."""
        M, maxw = self.M, self.W - 2 * self.M - (250 if self.tall else 360)
        size = (z(self.W), z(self.BAND_H))
        band = Image.composite(Image.new("RGB", size, C["band_dark"]), Image.new("RGB", size, C["band"]),
                               Image.linear_gradient("L").rotate(90).resize(size))
        self.img.paste(band, (0, 0))
        self.d = ImageDraw.Draw(self.img, "RGBA")
        self.rect(0, self.BAND_H, self.W, 8, rule_color or C["band_accent"])
        if subtitle and self.minimal:  # keep what/when, drop who ("NWS NDFD", "STORM PREDICTION CENTER", ...)
            drop = ("NWS", "NATIONAL WEATHER SERVICE", "NWS NDFD", "STORM PREDICTION CENTER", "WEATHER PREDICTION CENTER",
                    "NOAA", "NOAA NHC", "NATIONAL HURRICANE CENTER", "CLIMATE PREDICTION CENTER", "OPEN-METEO")
            keep = [p for p in subtitle.split("·") if p.strip().upper() not in drop]
            subtitle = "·".join(keep).strip() if keep else subtitle
        self._keep = True
        self.text(M, 112 if subtitle else 128, title.upper(), 60 if not self.tall else 54, "bold", C["band_text"],
                  anchor="ls", maxw=maxw)
        rule_y = 134
        if subtitle:
            sc = readable(tuple(subtitle_color), C["band"]) if subtitle_color else C["band_sub"]
            self.text(M + 2, 158, subtitle.upper(), 27 if not self.tall else 24, "bold", sc,
                      anchor="ls", maxw=maxw + (0 if not self.tall else 20))
            rule_y = 178
        self._keep = False
        self.logo(178)
        return rule_y

    def logo(self, rule_y):
        path = self.cfg.get("logo_path")
        if path and Path(path).exists():
            lg = Image.open(path).convert("RGBA")
            h = z(158 if not self.tall else 132)
            lg = lg.resize((int(lg.width * h / lg.height), h), Image.LANCZOS)
            self.img.paste(lg, (z(self.W - self.M) - lg.width, z(self.BAND_H / 2) - h // 2), lg)
            self.d = ImageDraw.Draw(self.img, "RGBA")
            return
        x = self.W - self.M  # text wordmark if the logo file is missing
        self._raw = self._keep = True
        self.text(x, 98, "CAROLINA", 44 if not self.tall else 36, "bold", C["band_text"], anchor="rs")
        self.text(x, 136, "WEATHER GROUP", 27 if not self.tall else 22, "bold", C["band_sub"], anchor="rs")
        self._raw = self._keep = False

    def spaced(self, cx, y, s, size, weight, spacing):
        total = sum(self.width(ch, size, weight) for ch in s) + spacing * (len(s) - 1)
        x = cx - total / 2
        for ch in s:
            self.text(x, y, ch, size, weight, C["muted"], anchor="ls")
            x += self.width(ch, size, weight) + spacing

    def accent_row(self, x, y, w, h, bar=None):
        self.rect(x + 8, y, w - 8, h, C["panel"])
        self.rect(x, y, 8, h, bar or C["rule"])

    def footer(self, pkg, show_location=False, source=None, show_source=True):
        loc = pkg["location"]
        src = source or pkg.get("source", "NWS NDFD")
        parts = ([f"{loc['name'].upper()} ({loc['station']})"] if show_location else []) + \
                ([f"DATA: {src.upper()}"] if show_source else []) + [f"GRAPHIC CREATED: {pkg['issued_label'].upper()}"]
        if self.social or self.minimal and cfg_footer_short(self):  # short and legible: just when it was made
            self._raw = True
            self.text(self.M, self.H - 30, f"UPDATED {pkg['issued_label'].upper()}", 24, "medium", C["ink_muted"], anchor="ls",
                      maxw=self.W - 2 * self.M)
            self._raw = False
            return
        self.text(self.M, self.H - 34, "  ·  ".join(parts), 19 if not self.tall else 18, "medium", C["ink_muted"],
                  anchor="ls", maxw=self.W - 2 * self.M)

    def save(self, path):
        self.img.resize((self.W, self.H), Image.LANCZOS).save(path, optimize=True)


def group_rows(rows, cfg=None):
    """Merge (name, color, value) rows that share a value, so cities in the same risk zone read as one group.
    Order follows each group's first appearance. Off with group_rows: false."""
    if cfg is not None and not cfg.get("group_rows", True):
        return rows
    order, grp = [], {}
    for name, col, val in rows:
        k = (val, tuple(col) if col else None)
        if k not in grp:
            grp[k] = [name, col, val]
            order.append(k)
        else:
            grp[k][0] += ", " + name
    return [tuple(grp[k]) for k in order]
