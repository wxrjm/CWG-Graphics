"""Carolina Weather Group coverage: one place for every map view, city list and local zoom.

  STATE_VIEW / STATE_CITIES   North + South Carolina statewide maps
  LOCAL_VIEW / LOCAL_CITIES   the home-market close-up (Charlotte Metro) used by the "local" versions of the maps
  WIDE_VIEW                   wide regional maps (Southeast / Mid-Atlantic)
  ZOOMS                       the local zoom regions: each gets its own zoom maps and a regional 7-day

Every view is (west, east, south, north); maps grow the box to fit the graphic's shape, so these are the
areas that are guaranteed to be in frame.  Config "zooms": ["charlotte_metro", ...] picks which zooms are made.
"""

STATE_VIEW = (-84.45, -75.3, 31.95, 36.7)
WIDE_VIEW = (-87.5, -73.5, 30.0, 38.6)

# neighbours drawn (dimmed) around the Carolinas on zoom maps so border areas aren't left blank
ZOOM_STATES = {"37": "NC", "45": "SC", "51": "VA", "47": "TN", "13": "GA"}

STATE_CITIES = [  # (name, lat, lon, tier)
    ("Charlotte", 35.23, -80.84, 1), ("Raleigh", 35.78, -78.64, 1), ("Greensboro", 36.07, -79.79, 1),
    ("Wilmington", 34.23, -77.94, 1), ("Asheville", 35.60, -82.55, 1), ("Columbia", 34.00, -81.03, 1),
    ("Charleston", 32.78, -79.93, 1), ("Greenville SC", 34.85, -82.40, 1), ("Myrtle Beach", 33.69, -78.89, 1),
    ("Nags Head", 35.96, -75.62, 1), ("Boone", 36.22, -81.67, 2), ("Fayetteville", 35.05, -78.88, 2),
    ("Greenville", 35.61, -77.37, 2), ("Hatteras", 35.22, -75.69, 2), ("Elizabeth City", 36.30, -76.22, 2),
    ("Hickory", 35.73, -81.34, 2), ("New Bern", 35.11, -77.04, 2), ("Winston-Salem", 36.10, -80.24, 2),
    ("Rocky Mount", 35.94, -77.79, 2), ("Florence", 34.20, -79.76, 2), ("Rock Hill", 34.92, -81.03, 2),
    ("Hilton Head", 32.22, -80.75, 2), ("Aiken", 33.56, -81.72, 2), ("Spartanburg", 34.95, -81.93, 2),
    ("Jacksonville", 34.75, -77.43, 2), ("Morehead City", 34.72, -76.73, 2), ("Durham", 35.99, -78.90, 2),
    ("Murphy", 35.09, -84.03, 2), ("Lumberton", 34.62, -79.01, 2), ("Sumter", 33.92, -80.34, 2),
    ("Orangeburg", 33.49, -80.86, 2), ("Georgetown", 33.38, -79.29, 2), ("Beaufort", 32.43, -80.67, 2),
    ("Anderson", 34.50, -82.65, 2), ("Goldsboro", 35.38, -77.99, 2), ("Southport", 33.92, -78.02, 2),
]

ZOOMS = {
    "charlotte_metro": {
        "name": "Charlotte Metro", "view": (-81.75, -80.0, 34.55, 35.85),
        "point": ("KCLT", 35.2271, -80.8431), "fips": "37119",
        "cities": [
            ("Charlotte", 35.23, -80.84, 1), ("Concord", 35.41, -80.58, 1), ("Gastonia", 35.26, -81.19, 1),
            ("Rock Hill", 34.92, -81.03, 1), ("Monroe", 34.99, -80.55, 1), ("Mooresville", 35.58, -80.81, 1),
            ("Salisbury", 35.67, -80.47, 1), ("Shelby", 35.29, -81.54, 1), ("Huntersville", 35.41, -80.84, 2),
            ("Matthews", 35.12, -80.72, 2), ("Kannapolis", 35.49, -80.62, 2), ("Lincolnton", 35.47, -81.25, 2),
            ("Statesville", 35.78, -80.89, 2), ("Albemarle", 35.35, -80.20, 2), ("Lancaster", 34.72, -80.77, 2),
            ("Fort Mill", 35.01, -80.94, 2), ("Chester", 34.70, -81.21, 2), ("York", 34.99, -81.24, 2),
            ("Belmont", 35.24, -81.04, 2), ("Indian Trail", 35.08, -80.67, 2), ("Davidson", 35.50, -80.85, 2),
        ],
    },
    "greensboro": {
        "name": "Greensboro", "view": (-80.75, -79.0, 35.5, 36.6),
        "point": ("KGSO", 36.0726, -79.7920), "fips": "37081",
        "cities": [
            ("Greensboro", 36.07, -79.79, 1), ("Winston-Salem", 36.10, -80.24, 1), ("High Point", 35.96, -80.01, 1),
            ("Burlington", 36.10, -79.44, 1), ("Asheboro", 35.71, -79.81, 1), ("Lexington", 35.82, -80.25, 2),
            ("Thomasville", 35.88, -80.08, 2), ("Reidsville", 36.35, -79.66, 2), ("Eden", 36.49, -79.77, 2),
            ("Mount Airy", 36.50, -80.61, 2), ("Kernersville", 36.12, -80.07, 2), ("Clemmons", 36.02, -80.38, 2),
            ("Mocksville", 35.89, -80.56, 2), ("Siler City", 35.72, -79.46, 2), ("King", 36.28, -80.36, 2),
            ("Yadkinville", 36.13, -80.66, 2), ("Graham", 36.07, -79.40, 2), ("Madison", 36.39, -79.96, 2),
        ],
    },
    "raleigh": {
        "name": "Raleigh", "view": (-79.55, -77.75, 35.2, 36.35),
        "point": ("KRDU", 35.7796, -78.6382), "fips": "37183",
        "cities": [
            ("Raleigh", 35.78, -78.64, 1), ("Durham", 35.99, -78.90, 1), ("Chapel Hill", 35.91, -79.06, 1),
            ("Sanford", 35.48, -79.18, 1), ("Rocky Mount", 35.94, -77.79, 1), ("Wilson", 35.72, -77.92, 1),
            ("Cary", 35.79, -78.78, 2), ("Wake Forest", 35.98, -78.51, 2), ("Garner", 35.71, -78.61, 2),
            ("Clayton", 35.65, -78.46, 2), ("Smithfield", 35.51, -78.35, 2), ("Fuquay-Varina", 35.58, -78.80, 2),
            ("Apex", 35.73, -78.85, 2), ("Louisburg", 36.10, -78.30, 2), ("Oxford", 36.31, -78.59, 2),
            ("Henderson", 36.33, -78.40, 2), ("Hillsborough", 36.08, -79.10, 2), ("Pittsboro", 35.72, -79.18, 2),
            ("Zebulon", 35.82, -78.31, 2), ("Dunn", 35.31, -78.61, 2), ("Goldsboro", 35.38, -77.99, 2),
        ],
    },
    "wilmington": {
        "name": "Wilmington", "view": (-78.9, -77.3, 33.75, 34.85),
        "point": ("KILM", 34.2257, -77.9447), "fips": "37129",
        "cities": [
            ("Wilmington", 34.23, -77.94, 1), ("Southport", 33.92, -78.02, 1), ("Jacksonville", 34.75, -77.43, 1),
            ("Whiteville", 34.34, -78.70, 1), ("Wrightsville Beach", 34.21, -77.80, 2), ("Carolina Beach", 34.04, -77.89, 2),
            ("Oak Island", 33.92, -78.16, 2), ("Leland", 34.26, -78.04, 2), ("Burgaw", 34.55, -77.93, 2),
            ("Surf City", 34.43, -77.55, 2), ("Hampstead", 34.37, -77.71, 2), ("Shallotte", 33.97, -78.38, 2),
            ("Ocean Isle Beach", 33.89, -78.43, 2), ("Elizabethtown", 34.63, -78.61, 2), ("Sneads Ferry", 34.55, -77.40, 2),
            ("Wallace", 34.74, -77.99, 2), ("North Myrtle Beach", 33.82, -78.68, 2),
        ],
    },
    "asheville": {
        "name": "Asheville", "view": (-83.3, -81.85, 35.05, 36.0),
        "point": ("KAVL", 35.5951, -82.5515), "fips": "37021",
        "cities": [
            ("Asheville", 35.60, -82.55, 1), ("Hendersonville", 35.32, -82.46, 1), ("Waynesville", 35.49, -82.99, 1),
            ("Brevard", 35.23, -82.73, 1), ("Marion", 35.68, -82.01, 1), ("Black Mountain", 35.62, -82.32, 2),
            ("Weaverville", 35.70, -82.56, 2), ("Marshall", 35.80, -82.68, 2), ("Mars Hill", 35.83, -82.55, 2),
            ("Canton", 35.53, -82.84, 2), ("Maggie Valley", 35.52, -83.10, 2), ("Sylva", 35.37, -83.23, 2),
            ("Burnsville", 35.92, -82.30, 2), ("Old Fort", 35.63, -82.18, 2), ("Lake Lure", 35.43, -82.20, 2),
            ("Mount Mitchell", 35.77, -82.27, 2), ("Fletcher", 35.43, -82.50, 2), ("Hot Springs", 35.89, -82.83, 2),
            ("Rosman", 35.14, -82.82, 2), ("Saluda", 35.24, -82.35, 2),
        ],
    },
    "obx": {
        "name": "Outer Banks", "view": (-76.6, -75.3, 34.95, 36.6),
        "point": ("KFFA", 35.9574, -75.6241), "fips": "37055",
        "cities": [
            ("Corolla", 36.38, -75.83, 1), ("Kill Devil Hills", 36.03, -75.68, 1), ("Nags Head", 35.96, -75.62, 1),
            ("Rodanthe", 35.59, -75.47, 1), ("Hatteras", 35.22, -75.69, 1), ("Ocracoke", 35.11, -75.98, 1),
            ("Elizabeth City", 36.30, -76.22, 1), ("Duck", 36.17, -75.75, 2), ("Kitty Hawk", 36.06, -75.71, 2),
            ("Manteo", 35.91, -75.67, 2), ("Avon", 35.35, -75.51, 2), ("Buxton", 35.27, -75.54, 2),
            ("Currituck", 36.45, -76.02, 2), ("Columbia", 35.92, -76.25, 2), ("Engelhard", 35.51, -76.00, 2),
            ("Stumpy Point", 35.70, -75.77, 2), ("Swan Quarter", 35.41, -76.33, 2), ("Moyock", 36.52, -76.18, 2),
        ],
    },
    "nc_mountains": {
        "name": "NC Mountains", "view": (-84.35, -81.2, 34.95, 36.6),
        "point": ("KTNB", 36.2168, -81.6746), "fips": "37189",
        "cities": [
            ("Asheville", 35.60, -82.55, 1), ("Boone", 36.22, -81.67, 1), ("Murphy", 35.09, -84.03, 1),
            ("Franklin", 35.18, -83.38, 1), ("Bryson City", 35.43, -83.45, 1), ("Morganton", 35.75, -81.68, 1),
            ("Waynesville", 35.49, -82.99, 2), ("Hendersonville", 35.32, -82.46, 2), ("Brevard", 35.23, -82.73, 2),
            ("Sylva", 35.37, -83.23, 2), ("Cherokee", 35.47, -83.32, 2), ("Robbinsville", 35.32, -83.81, 2),
            ("Hayesville", 35.05, -83.82, 2), ("Highlands", 35.05, -83.20, 2), ("Burnsville", 35.92, -82.30, 2),
            ("Spruce Pine", 35.92, -82.07, 2), ("Banner Elk", 36.16, -81.87, 2), ("Blowing Rock", 36.13, -81.68, 2),
            ("West Jefferson", 36.40, -81.49, 2), ("Marion", 35.68, -82.01, 2), ("Lenoir", 35.91, -81.54, 2),
            ("Hickory", 35.73, -81.34, 2), ("Mount Mitchell", 35.77, -82.27, 2), ("Newland", 36.09, -81.93, 2),
        ],
    },
    # 7-day-only areas: just the regional 7-day forecast (no zoom maps)
    "greenville_nc": {"name": "Greenville NC", "only_7day": True, "view": (-78.2, -76.5, 35.1, 36.1),
                      "point": ("KPGV", 35.6352, -77.3853), "fips": "37147", "cities": [("Greenville", 35.61, -77.37, 1)]},
    "hatteras": {"name": "Hatteras", "only_7day": True, "view": (-76.2, -75.3, 34.9, 35.6),
                 "point": ("KHSE", 35.2328, -75.6178), "fips": "37055", "cities": [("Hatteras", 35.22, -75.69, 1)]},
    "columbia_sc": {"name": "Columbia SC", "only_7day": True, "view": (-82.0, -80.2, 33.2, 34.6),
                    "point": ("KCAE", 33.9388, -81.1195), "fips": "45079", "cities": [("Columbia", 34.00, -81.03, 1)]},
    "greenville_spartanburg": {"name": "Greenville-Spartanburg", "only_7day": True, "view": (-82.9, -81.5, 34.4, 35.4),
                               "point": ("KGSP", 34.8957, -82.2189), "fips": "45045",
                               "cities": [("Greenville SC", 34.85, -82.40, 1), ("Spartanburg", 34.95, -81.93, 1)]},
    "florence_sc": {"name": "Florence SC", "only_7day": True, "view": (-80.4, -79.1, 33.7, 34.7),
                    "point": ("KFLO", 34.1854, -79.7239), "fips": "45041", "cities": [("Florence", 34.20, -79.76, 1)]},
}

HOME = "charlotte_metro"
LOCAL_VIEW = ZOOMS[HOME]["view"]
LOCAL_CITIES = ZOOMS[HOME]["cities"]
LOCAL_POINTS = [(n, la, lo) for n, la, lo, _ in LOCAL_CITIES[:12]]  # side-panel lists on the local maps

# Charlotte DMA counties (FIPS) for the statewide maps' side panels and alert filtering
DMA_COUNTIES = ["37119", "37025", "37071", "37179", "37097", "37109", "37159", "37167", "37045", "37035",
                "37007", "37023", "37027", "37003", "37193", "45091", "45057", "45023", "45025", "45087"]


def zooms(cfg):
    """[(slug, zoom dict)] for the zooms switched on in config (all of them by default)."""
    want = cfg.get("zooms") or list(ZOOMS)
    return [(s, ZOOMS[s]) for s in want if s in ZOOMS]


def home_view(cfg):
    return tuple(cfg.get("local_view") or ZOOMS.get(cfg.get("home_zoom", HOME), ZOOMS[HOME])["view"])


def home_cities(cfg):
    return ZOOMS.get(cfg.get("home_zoom", HOME), ZOOMS[HOME])["cities"]


# names used in captions; set from config by configure() (theme.configure calls it)
AREA, SHORT, AIRPORT = "Charlotte Metro", "Charlotte", "Charlotte Douglas International Airport"


def configure(cfg):
    global AREA, SHORT, AIRPORT
    loc = cfg.get("location") or {}
    AREA = loc.get("area") or AREA
    SHORT = loc.get("short") or SHORT
    AIRPORT = cfg.get("airport_name") or loc.get("name") or AIRPORT
    from . import summarize
    if cfg.get("normals_fit"):  # [mean high, high swing, mean low, low swing] of the cosine fit, deg F
        summarize.NORMALS = tuple(cfg["normals_fit"])
