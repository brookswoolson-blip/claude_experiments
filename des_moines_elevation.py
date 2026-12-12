"""
3D topographic map of the confluence of the Des Moines and Raccoon Rivers
in Des Moines, Iowa.

The map is centered on the confluence and extends a quarter mile
(402.3 m) in each direction, i.e. a 0.5 mi x 0.5 mi square.

Elevation data: USGS 3D Elevation Program (3DEP) bare-earth DEM, downloaded
at runtime from the USGS Elevation Point Query Service (EPQS). The first run
downloads the data (about 2,600 points) and saves it next to this script in
`confluence_elevation_cache.json`; later runs start instantly from the cache.

Uses only the Python standard library (tkinter, urllib, json, math, ...).
An internet connection is needed on the first run.

Controls
    Left-drag ........ rotate / tilt
    Mouse wheel ...... zoom
    + / - ............ more / less vertical exaggeration
    R ................ reset the view

Usage
    python des_moines_confluence_3d.py              (default 51 x 51 grid)
    python des_moines_confluence_3d.py --grid 81    (finer, slower download)
    python des_moines_confluence_3d.py --refresh    (ignore the cache)
"""

import argparse
import json
import math
import os
import threading
import time
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from tkinter import messagebox
from urllib.parse import urlencode
from urllib.request import Request, urlopen

# ---- Location ---------------------------------------------------------
# Mouth of the Raccoon River at the Des Moines River (41°34'46"N 93°36'44"W).
# Edit these two numbers if you'd like a different center point.
CENTER_LAT = 41.57944
CENTER_LON = -93.61222
HALF_EXTENT_M = 0.25 * 1609.344      # a quarter mile in meters (402.336)

# ---- Data / display settings -----------------------------------------
DEFAULT_GRID = 51                    # points per side (odd keeps the center exact)
WORKERS = 12                         # parallel download threads
EPQS_URL = "https://epqs.nationalmap.gov/v1/json"
CACHE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "confluence_elevation_cache.json")

WIN_W, WIN_H = 1000, 760
BG = "#0e1217"
FG = "#d8e1ea"
WATER_RGB = (47, 111, 181)
# Cells whose corners are all within this many meters of the lowest point are
# painted as water (river surfaces are flat in the lidar DEM). None disables.
WATER_TOLERANCE_M = 1.5

# Elevation color ramp: (fraction of relief, (r, g, b))
RAMP = [(0.00, (58, 122, 87)),
        (0.35, (143, 179, 90)),
        (0.70, (201, 178, 122)),
        (1.00, (240, 236, 226))]

LIGHT = (-0.5, 0.5, 0.7071)          # direction toward the sun (from the NW)
DEFAULT_AZ, DEFAULT_EL, DEFAULT_EXAG = 35.0, 38.0, 3.0


# =======================================================================
#  Geometry helpers
# =======================================================================
def meters_per_degree(lat_deg):
    """Meters per degree of latitude and longitude at a given latitude."""
    p = math.radians(lat_deg)
    m_lat = 111132.92 - 559.82 * math.cos(2 * p) + 1.175 * math.cos(4 * p)
    m_lon = 111412.84 * math.cos(p) - 93.5 * math.cos(3 * p)
    return m_lat, m_lon


def grid_step(n):
    """Spacing in meters between neighboring grid points."""
    return 2 * HALF_EXTENT_M / (n - 1)


def grid_coordinates(n):
    """(lat, lon) for every grid point, row-major from south-west to north-east."""
    m_lat, m_lon = meters_per_degree(CENTER_LAT)
    step = grid_step(n)
    coords = []
    for j in range(n):
        y = -HALF_EXTENT_M + j * step
        for i in range(n):
            x = -HALF_EXTENT_M + i * step
            coords.append((CENTER_LAT + y / m_lat, CENTER_LON + x / m_lon))
    return coords


# =======================================================================
#  Elevation download
# =======================================================================
def fetch_elevation(lat, lon, retries=4):
    """Elevation in meters at one point from USGS EPQS, or None on failure."""
    query = urlencode({"x": f"{lon:.6f}", "y": f"{lat:.6f}", "wkid": 4326,
                       "units": "Meters", "includeDate": "false"})
    req = Request(f"{EPQS_URL}?{query}",
                  headers={"User-Agent": "confluence-3d-map/1.0"})
    for attempt in range(retries):
        try:
            with urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (OSError, ValueError):          # network error / bad JSON: retry
            time.sleep(0.5 * (attempt + 1))
            continue
        try:
            value = float(data["value"])
        except (KeyError, TypeError, ValueError):
            return None                         # service says "no value here"
        return None if value < -9999 else value
    return None


def fill_missing(grid):
    """Fill None cells with the average of their known neighbors."""
    n = len(grid)
    while any(v is None for row in grid for v in row):
        updates = {}
        for j in range(n):
            for i in range(n):
                if grid[j][i] is not None:
                    continue
                near = [grid[jj][ii]
                        for jj in range(max(0, j - 1), min(n, j + 2))
                        for ii in range(max(0, i - 1), min(n, i + 2))
                        if grid[jj][ii] is not None]
                if near:
                    updates[(j, i)] = sum(near) / len(near)
        if not updates:
            raise RuntimeError("No elevation data could be downloaded.")
        for (j, i), v in updates.items():
            grid[j][i] = v
    return grid


def read_cache(n):
    try:
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if (data.get("n") == n
                and abs(data.get("lat", 0) - CENTER_LAT) < 1e-9
                and abs(data.get("lon", 0) - CENTER_LON) < 1e-9
                and abs(data.get("half", 0) - HALF_EXTENT_M) < 1e-6):
            return data["values"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def write_cache(n, grid):
    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump({"n": n, "lat": CENTER_LAT, "lon": CENTER_LON,
                       "half": HALF_EXTENT_M, "values": grid}, f)
    except OSError:
        pass                                    # caching is optional


class Loader(threading.Thread):
    """Loads the elevation grid in the background so the window stays responsive."""

    def __init__(self, n, use_cache):
        super().__init__(daemon=True)
        self.n = n
        self.use_cache = use_cache
        self.total = n * n
        self.done = 0
        self.grid = None
        self.error = None
        self.from_cache = False
        self._lock = threading.Lock()

    def _tick(self):
        with self._lock:
            self.done += 1
            if self.done % 200 == 0:
                print(f"  downloaded {self.done}/{self.total} points", flush=True)

    def run(self):
        try:
            self.grid = self._load()
        except Exception as exc:                # shown to the user by the GUI
            self.error = exc

    def _load(self):
        n = self.n
        if self.use_cache:
            cached = read_cache(n)
            if cached:
                self.from_cache = True
                self.done = self.total
                return cached

        print(f"Downloading {self.total} elevation points from USGS 3DEP...",
              flush=True)
        coords = grid_coordinates(n)
        values = [None] * len(coords)

        def work(k):
            values[k] = fetch_elevation(*coords[k])
            self._tick()

        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            list(pool.map(work, range(len(coords))))

        missing = sum(v is None for v in values)
        if missing > 0.3 * len(values):
            raise RuntimeError(
                f"Only {len(values) - missing} of {len(values)} elevation points "
                "could be downloaded.\nCheck your internet connection and try again.")

        grid = [values[j * n:(j + 1) * n] for j in range(n)]
        complete = missing == 0
        grid = fill_missing(grid)
        if complete:
            write_cache(n, grid)
        return grid


# =======================================================================
#  Rendering
# =======================================================================
def ramp_color(t):
    t = min(1.0, max(0.0, t))
    for (t0, c0), (t1, c1) in zip(RAMP, RAMP[1:]):
        if t <= t1:
            f = (t - t0) / (t1 - t0) if t1 > t0 else 0.0
            return tuple(c0[k] + (c1[k] - c0[k]) * f for k in range(3))
    return RAMP[-1][1]


def hex_color(rgb, shade=1.0):
    r, g, b = (max(0, min(255, int(c * shade))) for c in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


class TerrainView:
    """Shaded 3D terrain mesh drawn with a painter's algorithm on a Canvas."""

    def __init__(self, canvas, grid):
        self.canvas = canvas
        self.grid = grid
        self.n = len(grid)
        self.step = grid_step(self.n)
        self.xs = [-HALF_EXTENT_M + k * self.step for k in range(self.n)]
        self.zmin = min(min(row) for row in grid)
        self.zmax = max(max(row) for row in grid)
        self.reset_view()

    # ---- view state ----------------------------------------------------
    def reset_view(self):
        self.az, self.el = DEFAULT_AZ, DEFAULT_EL
        self.zoom = 1.0
        self.exag = DEFAULT_EXAG
        self.build_cells()

    def build_cells(self):
        """Precompute scene heights and the shaded color of every grid cell."""
        n, g, step = self.n, self.grid, self.step
        zmid = (self.zmin + self.zmax) / 2
        relief = max(self.zmax - self.zmin, 1e-6)
        self.Z = [[(z - zmid) * self.exag for z in row] for row in g]

        lx, ly, lz = LIGHT
        self.colors = []
        for j in range(n - 1):
            row = []
            for i in range(n - 1):
                z00, z10 = g[j][i], g[j][i + 1]
                z01, z11 = g[j + 1][i], g[j + 1][i + 1]

                is_water = (WATER_TOLERANCE_M is not None and
                            max(z00, z10, z01, z11) <= self.zmin + WATER_TOLERANCE_M)
                if is_water:
                    row.append(hex_color(WATER_RGB))
                    continue

                # Surface normal of the (exaggerated) cell
                sx = self.exag * ((z10 + z11) - (z00 + z01)) / (2 * step)
                sy = self.exag * ((z01 + z11) - (z00 + z10)) / (2 * step)
                length = math.sqrt(sx * sx + sy * sy + 1.0)
                dot = (-sx * lx - sy * ly + lz) / length
                shade = 0.40 + 0.60 * max(0.0, dot)

                avg = (z00 + z10 + z01 + z11) / 4
                row.append(hex_color(ramp_color((avg - self.zmin) / relief), shade))
            self.colors.append(row)

    # ---- interaction ---------------------------------------------------
    def rotate(self, d_az, d_el):
        self.az = (self.az + d_az) % 360
        self.el = max(5.0, min(89.0, self.el + d_el))
        self.redraw()

    def zoom_by(self, factor):
        self.zoom = max(0.3, min(6.0, self.zoom * factor))
        self.redraw()

    def change_exaggeration(self, delta):
        self.exag = max(0.5, min(20.0, self.exag + delta))
        self.build_cells()
        self.redraw()

    def reset(self):
        self.reset_view()
        self.redraw()

    # ---- drawing -------------------------------------------------------
    def redraw(self):
        c = self.canvas
        w = max(c.winfo_width(), 300)
        h = max(c.winfo_height(), 300)
        cx, cy = w / 2, h / 2 + 20

        az, el = math.radians(self.az), math.radians(self.el)
        ca, sa, ce, se = math.cos(az), math.sin(az), math.cos(el), math.sin(el)
        scale = self.zoom * 0.8 * min(w, h) / (2 * HALF_EXTENT_M * math.sqrt(2))

        def project(x, y, z):
            x1 = x * ca + y * sa                # screen-right
            y1 = -x * sa + y * ca               # horizontal distance "into" the view
            up = z * ce + y1 * se
            depth = y1 * ce - z * se            # larger = farther from the camera
            return cx + x1 * scale, cy - up * scale, depth

        n = self.n
        P = [[project(self.xs[i], self.xs[j], self.Z[j][i]) for i in range(n)]
             for j in range(n)]

        cells = []
        for j in range(n - 1):
            for i in range(n - 1):
                d = (P[j][i][2] + P[j][i + 1][2] + P[j + 1][i][2] + P[j + 1][i + 1][2])
                cells.append((d, j, i))
        cells.sort(reverse=True)                # far cells first

        c.delete("all")
        for _, j, i in cells:
            a, b, cc, dd = P[j][i], P[j][i + 1], P[j + 1][i + 1], P[j + 1][i]
            color = self.colors[j][i]
            c.create_polygon(a[0], a[1], b[0], b[1], cc[0], cc[1], dd[0], dd[1],
                             fill=color, outline=color)

        self._draw_overlay(project, w, h, ca, sa, se)

    def _draw_overlay(self, project, w, h, ca, sa, se):
        c = self.canvas

        # Marker at the exact center of the map (the confluence)
        mid = self.n // 2
        z0 = self.Z[mid][mid]
        bx, by, _ = project(0, 0, z0)
        tx, ty, _ = project(0, 0, z0 + 60 * max(self.exag, 1) / 3 + 25)
        c.create_line(bx, by, tx, ty, fill="#ff4d4d", width=2)
        c.create_oval(tx - 4, ty - 4, tx + 4, ty + 4, fill="#ff4d4d", outline="")
        c.create_text(tx + 10, ty, text="Confluence", anchor="w",
                      fill="#ffb3b3", font=("Segoe UI", 11, "bold"))

        # North arrow
        ox, oy = w - 70, 85
        vx, vy = sa, ca * se                    # screen direction of "north"
        c.create_line(ox, oy, ox + 38 * vx, oy - 38 * vy, fill=FG, width=2,
                      arrow=tk.LAST)
        c.create_text(ox + 52 * vx, oy - 52 * vy, text="N", fill=FG,
                      font=("Segoe UI", 12, "bold"))

        # Title and info
        relief = self.zmax - self.zmin
        lines = [
            ("Confluence of the Des Moines & Raccoon Rivers", 15, True),
            ("Des Moines, Iowa  |  1/4 mile in each direction (0.5 x 0.5 mi)", 10, False),
            (f"Elevation {self.zmin:.1f} - {self.zmax:.1f} m "
             f"({self.zmin * 3.28084:.0f} - {self.zmax * 3.28084:.0f} ft), "
             f"relief {relief:.1f} m", 10, False),
            (f"{self.n} x {self.n} grid, ~{self.step:.1f} m spacing  |  "
             f"vertical exaggeration {self.exag:.1f}x", 10, False),
        ]
        y = 16
        for text, size, bold in lines:
            c.create_text(16, y, text=text, anchor="nw", fill=FG,
                          font=("Segoe UI", size, "bold" if bold else "normal"))
            y += size + 10

        c.create_text(16, h - 14, anchor="sw", fill="#8a99a8", font=("Segoe UI", 9),
                      text="Drag: rotate   Wheel: zoom   + / -: vertical exaggeration   "
                           "R: reset   (blue = water, approximate)")


# =======================================================================
#  Application
# =======================================================================
def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--grid", type=int, default=DEFAULT_GRID,
                        help="grid points per side (default %(default)s)")
    parser.add_argument("--refresh", action="store_true",
                        help="ignore the cached data and download again")
    args = parser.parse_args()

    n = max(11, min(201, args.grid))
    if n % 2 == 0:
        n += 1                                  # odd grid -> point exactly at center

    root = tk.Tk()
    root.title("Des Moines / Raccoon River Confluence - 3D Topographic Map")
    root.geometry(f"{WIN_W}x{WIN_H}")
    canvas = tk.Canvas(root, bg=BG, highlightthickness=0)
    canvas.pack(fill="both", expand=True)

    loader = Loader(n, use_cache=not args.refresh)
    loader.start()
    state = {"view": None, "last": None}

    def poll():
        if loader.is_alive():
            w, h = max(canvas.winfo_width(), 300), max(canvas.winfo_height(), 300)
            frac = loader.done / loader.total
            canvas.delete("all")
            canvas.create_text(w / 2, h / 2 - 30, fill=FG, font=("Segoe UI", 16),
                               text="Downloading USGS elevation data...")
            bar_w = 360
            canvas.create_rectangle(w / 2 - bar_w / 2, h / 2 + 5,
                                    w / 2 + bar_w / 2, h / 2 + 25,
                                    outline="#3a4654")
            canvas.create_rectangle(w / 2 - bar_w / 2, h / 2 + 5,
                                    w / 2 - bar_w / 2 + bar_w * frac, h / 2 + 25,
                                    fill="#4fd1ff", outline="")
            canvas.create_text(w / 2, h / 2 + 45, fill="#8a99a8", font=("Segoe UI", 10),
                               text=f"{loader.done} / {loader.total} points")
            root.after(150, poll)
            return

        if loader.error is not None:
            messagebox.showerror("Could not load elevation data", str(loader.error))
            root.destroy()
            return

        view = TerrainView(canvas, loader.grid)
        state["view"] = view

        def on_press(e):
            state["last"] = (e.x, e.y)

        def on_drag(e):
            if state["last"] is None:
                return
            dx, dy = e.x - state["last"][0], e.y - state["last"][1]
            state["last"] = (e.x, e.y)
            view.rotate(dx * 0.4, dy * 0.3)

        def on_wheel(e):
            if getattr(e, "num", None) == 4:
                step = 1
            elif getattr(e, "num", None) == 5:
                step = -1
            else:
                step = 1 if e.delta > 0 else -1
            view.zoom_by(1.1 ** step)

        canvas.bind("<ButtonPress-1>", on_press)
        canvas.bind("<B1-Motion>", on_drag)
        root.bind("<MouseWheel>", on_wheel)             # Windows / macOS
        root.bind("<Button-4>", on_wheel)               # Linux
        root.bind("<Button-5>", on_wheel)
        for key in ("<plus>", "<equal>", "<KP_Add>"):
            root.bind(key, lambda e: view.change_exaggeration(+0.5))
        for key in ("<minus>", "<KP_Subtract>"):
            root.bind(key, lambda e: view.change_exaggeration(-0.5))
        for key in ("<r>", "<R>"):
            root.bind(key, lambda e: view.reset())
        canvas.bind("<Configure>", lambda e: view.redraw())
        view.redraw()

    root.after(100, poll)
    root.mainloop()


if __name__ == "__main__":
    main()
