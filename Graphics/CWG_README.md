# Carolina Weather Group Graphics

This is a copy of the Weather Graphics Script, converted for Carolina Weather Group. The original folder was not changed.

## What changed from the original

- **Look:** a full-width blue header band with the CWG logo (`cwg_logo.png`), a light gray background and blue cards.
  The colors are in `wxgfx/theme.py` (`C = {...}`), or you can override them in `config.json` under `"colors"`.
- **Maps:** the statewide maps cover North and South Carolina. The "local" versions are centered on the Charlotte Metro
  (home market, `config.json` → `location`). Every map view and city list is in `wxgfx/region.py`.
- **Local zooms** (new): Charlotte Metro, Greensboro, Raleigh, Wilmington, Asheville, Outer Banks and NC Mountains.
  Each area gets highs, lows, rain chance, peak gusts, the WPC rainfall forecast and the SPC Day 1 outlook.
  They are saved in `<Area>/` (one folder per metro zone, e.g. `Charlotte Metro/`). `config.json` → `"zooms"`, `"zoom_products"` and `"zoom_days"` control them.
- **Regional 7-days** (new): a 7-day for each zoom area, built from that area's own NWS point forecast.
  They are saved in the same `<Area>/` folder. The forecast points are in `wxgfx/region.py` (`"point"`).
- **Removed:** the Virginia-only graphics (tide forecast check, tidal flood map, sound-side flooding) are deleted from the
  project. The tide graphics use Wilmington, Wrightsville Beach, Beaufort, Oregon Inlet, Myrtle Beach and Charleston.
- **SPC and rainfall outlooks:** these are now statewide. The map shows NC and SC, with the highest risk category and the
  tornado / wind / hail risk level for each state (no single city point).
- **Output:** the always-current folder is `output/latest_cwg`.

## Running

- `run_graphics.bat`: makes every graphic. Point Task Scheduler at it, as you do for the original.
- `python run.py --sample`: an offline test with made-up data.
- `install_cleanup_task.bat`: creates the cleanup task as **"CWG Graphics Cleanup"**, so it doesn't replace the
  original folder's task.

## Show Builder (OBS slideshow)

1. Double-click **`Show Builder.bat`**. It opens http://localhost:8774. Leave its window open while OBS plays.
2. Click graphics on the left to add them to the show, then drag to reorder. You can set seconds per slide, a default
   time and a transition (fade, slide or cut). Click **Save show**. You can keep several named shows, such as
   "Morning", "Severe" or "Coast".
3. Click **Copy OBS URL** and add it in OBS as a **Browser Source** at 1920 × 1080, for example
   `http://localhost:8774/play?show=Morning`.

The player always shows the newest copy of each graphic and checks again at the end of every loop. It skips graphics
that weren't made this run (for example, no snow map on a dry day). Show edits take effect without touching OBS.
URL options: `&loop=0` plays the show once, and `&transition=cut` overrides the show's transition. Shows are saved in
`shows.json`.

## Worth checking

- `normals_fit` in `config.json` is an approximate Charlotte 1991-2020 normals curve. It is used for the
  "above/below normal" wording.
- `river_gauges` is empty: add NC/SC river forecast points to turn on the river flood graphics.
- `srf_places` and `marine_zones` are set for the NWS Wilmington (ILM) beach and marine forecasts. Check the names
  against the first live run.


Removed: Hazardous Weather Outlook graphics (`hazout`) and River Flooding graphics (`river_flooding`, handled in a separate project).

## GitHub: CWG Graphics
Run `push_to_github.bat` once (needs Git + `gh auth login`). It creates `wxrjm/CWG-Graphics`, enables Pages and starts
the first render. After that the workflow in `.github/workflows/cwg-graphics.yml` re-renders on a schedule and
republishes the gallery at https://wxrjm.github.io/CWG-Graphics/. Update later with GitHub Desktop (Commit + Push).
Note: a public repo shows the contact email in `config.json` (`user_agent`) and `nc12_overwash_gfx.py`.
