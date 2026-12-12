"""
Builds a Unity-ready 16-bit RAW terrain heightmap centered on the Blank Park
Zoo in Des Moines, Iowa (41.520989, -93.624488), extending 1.5 miles in each
direction (a 3 mi x 3 mi square, 4,828.03 m on a side).

Elevation data: "Terrain Tiles on AWS" (Terrarium PNG tiles). In the United
States this dataset is derived from the USGS 3D Elevation Program (about 10 m
source resolution). A few tiles are downloaded (typically 9-16), decoded and
resampled onto a square grid in meters, so this takes seconds, not hours.

Output files (written next to this script, or into --out-dir):
    blank_park_zoo_heightmap_513.raw           16-bit unsigned, little-endian
    blank_park_zoo_heightmap_513_info.txt      exact settings to type into Unity
    blank_park_zoo_heightmap_513_preview.png   grayscale preview (north is up)

Uses only the Python standard library. An internet connection is required.

Usage
    python blank_park_zoo_heightmap.py                  (513 x 513, ~9.4 m grid)
    python blank_park_zoo_heightmap.py --size 1025      (finer grid, ~4.7 m)
    python blank_park_zoo_heightmap.py --south-first    (write rows south -> north)

Data attribution: Terrain Tiles on AWS (https://aws.amazon.com/public-datasets/terrain/),
derived from USGS 3DEP and other open elevation sources.
"""

import argparse
import array
import math
import os
import struct
import sys
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen

# ---- Location / extent -----------------------------------------------
CENTER_LAT = 41.520989
CENTER_LON = -93.624488
HALF_EXTENT_MILES = 1.5
HALF_EXTENT_M = HALF_EXTENT_MILES * 1609.344          # 2,414.016 m

# ---- Heightmap settings ----------------------------------------------
# Unity heightmap resolutions are 2^n + 1.
VALID_SIZES = (33, 65, 129, 257, 513, 1025, 2049, 4097)
DEFAULT_SIZE = 513
DEFAULT_ZOOM = 14            # ~7 m/pixel here; the source data is ~10 m anyway
TILE_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
OUT_NAME = "blank_park_zoo_heightmap"


# =======================================================================
#  Geometry
# =======================================================================
def meters_per_degree(lat_deg):
    """Meters per degree of latitude and longitude at a given latitude."""
    p = math.radians(lat_deg)
    m_lat = 111132.92 - 559.82 * math.cos(2 * p) + 1.175 * math.cos(4 * p)
    m_lon = 111412.84 * math.cos(p) - 93.5 * math.cos(3 * p)
    return m_lat, m_lon


def latlon_to_pixel(lat, lon, zoom):
    """Global Web-Mercator pixel coordinates (256 px tiles) of a lat/lon."""
    size = 256 * 2 ** zoom
    x = (lon + 180.0) / 360.0 * size
    s = math.sin(math.radians(lat))
    y = (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * size
    return x, y


def grid_point(j, i, n):
    """(lat, lon) of grid row j (0 = south) and column i (0 = west)."""
    step = 2 * HALF_EXTENT_M / (n - 1)
    m_lat, _ = meters_per_degree(CENTER_LAT)
    lat = CENTER_LAT + (-HALF_EXTENT_M + j * step) / m_lat
    _, m_lon = meters_per_degree(lat)          # true meters even at the edges
    lon = CENTER_LON + (-HALF_EXTENT_M + i * step) / m_lon
    return lat, lon


# =======================================================================
#  PNG decoding (no libraries): enough for 8-bit RGB / RGBA tiles
# =======================================================================
def decode_png(data):
    """Return (width, height, rows) where rows is a list of bytearrays of
    interleaved samples, plus the samples-per-pixel count."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG file")
    pos, idat = 8, []
    width = height = bit_depth = color_type = interlace = None
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            width, height, bit_depth, color_type, _, _, interlace = \
                struct.unpack(">IIBBBBB", chunk)
        elif kind == b"IDAT":
            idat.append(chunk)
        elif kind == b"IEND":
            break
    if bit_depth != 8 or color_type not in (2, 6) or interlace != 0:
        raise ValueError(f"unsupported PNG (depth {bit_depth}, color type "
                         f"{color_type}, interlace {interlace})")

    bpp = 3 if color_type == 2 else 4
    stride = width * bpp
    raw = zlib.decompress(b"".join(idat))
    rows = []
    prev = bytearray(stride)
    for y in range(height):
        base = y * (stride + 1)
        ftype = raw[base]
        line = bytearray(raw[base + 1:base + 1 + stride])
        if ftype == 1:                                   # Sub
            for k in range(bpp, stride):
                line[k] = (line[k] + line[k - bpp]) & 255
        elif ftype == 2:                                 # Up
            for k in range(stride):
                line[k] = (line[k] + prev[k]) & 255
        elif ftype == 3:                                 # Average
            for k in range(stride):
                left = line[k - bpp] if k >= bpp else 0
                line[k] = (line[k] + ((left + prev[k]) >> 1)) & 255
        elif ftype == 4:                                 # Paeth
            for k in range(stride):
                a = line[k - bpp] if k >= bpp else 0
                b = prev[k]
                c = prev[k - bpp] if k >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[k] = (line[k] + pred) & 255
        elif ftype != 0:
            raise ValueError(f"bad PNG filter type {ftype}")
        rows.append(line)
        prev = line
    return width, height, rows, bpp


def decode_terrarium_tile(png_bytes):
    """Terrarium PNG -> list of 256 rows of elevations in meters (array 'f')."""
    width, height, rows, bpp = decode_png(png_bytes)
    if width != 256 or height != 256:
        raise ValueError(f"unexpected tile size {width}x{height}")
    out = []
    for line in rows:
        r, g, b = line[0::bpp], line[1::bpp], line[2::bpp]
        out.append(array.array(
            "f", [(r[k] * 256 + g[k] + b[k] / 256.0) - 32768.0 for k in range(256)]))
    return out


# =======================================================================
#  Download + mosaic
# =======================================================================
def fetch_tile(z, x, y, retries=4):
    url = TILE_URL.format(z=z, x=x, y=y)
    req = Request(url, headers={"User-Agent": "blank-park-zoo-heightmap/1.0"})
    last = None
    for attempt in range(retries):
        try:
            with urlopen(req, timeout=30) as resp:
                return decode_terrarium_tile(resp.read())
        except Exception as exc:                 # network error, bad PNG, 404...
            last = exc
            time.sleep(0.75 * (attempt + 1))
    raise RuntimeError(f"Could not download tile {z}/{x}/{y}: {last}")


def tile_range(n, zoom):
    """Inclusive tile index range covering the whole grid (with a margin)."""
    xs, ys = [], []
    for j in (0, n - 1):
        for i in (0, n - 1):
            px, py = latlon_to_pixel(*grid_point(j, i, n), zoom)
            xs.append(px)
            ys.append(py)
    x0, x1 = int((min(xs) - 2) // 256), int((max(xs) + 2) // 256)
    y0, y1 = int((min(ys) - 2) // 256), int((max(ys) + 2) // 256)
    return x0, y0, x1, y1


def build_mosaic(zoom, x0, y0, x1, y1):
    tiles = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
    print(f"Downloading {len(tiles)} terrain tiles (zoom {zoom})...", flush=True)
    with ThreadPoolExecutor(max_workers=6) as pool:
        decoded = list(pool.map(lambda t: fetch_tile(zoom, t[0], t[1]), tiles))

    width, height = (x1 - x0 + 1) * 256, (y1 - y0 + 1) * 256
    mosaic = [array.array("f", [0.0]) * width for _ in range(height)]
    for (tx, ty), rows in zip(tiles, decoded):
        for r in range(256):
            row = mosaic[(ty - y0) * 256 + r]
            row[(tx - x0) * 256:(tx - x0 + 1) * 256] = rows[r]
    return mosaic


def sample_bilinear(mosaic, origin_x, origin_y, px, py):
    """Bilinear elevation at global pixel position (px, py)."""
    h, w = len(mosaic), len(mosaic[0])
    fx, fy = px - 0.5 - origin_x, py - 0.5 - origin_y     # pixel centers
    ix, iy = int(math.floor(fx)), int(math.floor(fy))
    tx, ty = fx - ix, fy - iy
    ix = max(0, min(w - 2, ix))
    iy = max(0, min(h - 2, iy))
    r0, r1 = mosaic[iy], mosaic[iy + 1]
    top = r0[ix] * (1 - tx) + r0[ix + 1] * tx
    bottom = r1[ix] * (1 - tx) + r1[ix + 1] * tx
    return top * (1 - ty) + bottom * ty


def build_heights(n, zoom):
    """n x n elevations in meters; row 0 is the south edge, column 0 the west edge."""
    x0, y0, x1, y1 = tile_range(n, zoom)
    mosaic = build_mosaic(zoom, x0, y0, x1, y1)
    ox, oy = x0 * 256, y0 * 256
    print(f"Resampling to a {n} x {n} grid...", flush=True)
    heights = []
    for j in range(n):
        row = []
        for i in range(n):
            px, py = latlon_to_pixel(*grid_point(j, i, n), zoom)
            row.append(sample_bilinear(mosaic, ox, oy, px, py))
        heights.append(row)
    return heights


# =======================================================================
#  Output files
# =======================================================================
def _png_chunk(kind, payload):
    body = kind + payload
    return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body))


def write_gray_png(path, width, height, rows):
    """8-bit grayscale PNG; `rows` is a list of bytes objects, top row first."""
    raw = b"".join(b"\x00" + bytes(r) for r in rows)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(_png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)))
        f.write(_png_chunk(b"IDAT", zlib.compress(raw, 9)))
        f.write(_png_chunk(b"IEND", b""))


def write_outputs(heights, n, out_dir, south_first):
    flat = [z for row in heights for z in row]
    zmin, zmax = min(flat), max(flat)
    rng = max(zmax - zmin, 0.01)                 # avoid divide-by-zero on flat ground

    def scale(z):
        return max(0, min(65535, int(round((z - zmin) / rng * 65535))))

    scaled = [[scale(z) for z in row] for row in heights]
    order = range(n) if south_first else range(n - 1, -1, -1)

    # ---- 16-bit RAW, little-endian ("Windows" byte order in Unity) ----
    out = array.array("H")
    assert out.itemsize == 2
    for j in order:
        out.extend(scaled[j])
    if sys.byteorder == "big":
        out.byteswap()
    raw_path = os.path.join(out_dir, f"{OUT_NAME}_{n}.raw")
    with open(raw_path, "wb") as f:
        out.tofile(f)

    # ---- grayscale preview, always north at the top ----
    preview_rows = [bytes(v >> 8 for v in scaled[j]) for j in range(n - 1, -1, -1)]
    png_path = os.path.join(out_dir, f"{OUT_NAME}_{n}_preview.png")
    write_gray_png(png_path, n, n, preview_rows)

    # ---- settings for Unity ----
    side = 2 * HALF_EXTENT_M
    ft = 3.28084
    center = heights[n // 2][n // 2]
    info = f"""Blank Park Zoo heightmap for Unity
=================================
Center : {CENTER_LAT}, {CENTER_LON}
Extent : {HALF_EXTENT_MILES:g} miles in each direction ({2 * HALF_EXTENT_MILES:g} x {2 * HALF_EXTENT_MILES:g} mi)
File   : {os.path.basename(raw_path)}  ({os.path.getsize(raw_path):,} bytes = {n} x {n} x 2)

Unity: select the Terrain > Terrain Settings (gear icon) > Import Raw...
    Depth ............ 16 bit
    Resolution ....... {n} x {n}
    Byte Order ....... Windows
    Flip Vertically .. {"OFF  (file is stored south-first)" if south_first else "ON   (file is stored north-first, like an image)"}
    Terrain Size ..... Width  {side:.3f}
                       Length {side:.3f}
                       Height {rng:.3f}

If the terrain looks mirrored north-south compared with
{os.path.basename(png_path)} (north is at the top of that image),
toggle Flip Vertically, or re-run this script with{"out" if south_first else ""} --south-first.

Elevations (meters above sea level)
    Lowest point (heightmap value 0) .. {zmin:.2f} m  ({zmin * ft:.1f} ft)
    Highest point (value 65535) ....... {zmax:.2f} m  ({zmax * ft:.1f} ft)
    Zoo center ........................ {center:.2f} m  ({center * ft:.1f} ft)
To place the terrain at true elevation, set the Terrain object's
Position Y to {zmin:.2f}.

Grid spacing ~ {side / (n - 1):.2f} m. Source data is ~10 m, so extra resolution
above that is interpolated rather than new detail.

Data: Terrain Tiles on AWS (https://aws.amazon.com/public-datasets/terrain/),
derived from USGS 3DEP and other open elevation sources.
"""
    info_path = os.path.join(out_dir, f"{OUT_NAME}_{n}_info.txt")
    with open(info_path, "w", encoding="utf-8") as f:
        f.write(info)
    return raw_path, png_path, info_path, info


# =======================================================================
def main():
    parser = argparse.ArgumentParser(description="Unity RAW heightmap for Blank Park Zoo")
    parser.add_argument("--size", type=int, default=DEFAULT_SIZE,
                        help=f"heightmap resolution, one of {VALID_SIZES} "
                             "(default %(default)s)")
    parser.add_argument("--zoom", type=int, default=DEFAULT_ZOOM,
                        help="terrain tile zoom level 12-15 (default %(default)s)")
    parser.add_argument("--south-first", action="store_true",
                        help="write rows south -> north instead of north -> south")
    parser.add_argument("--out-dir", default=os.path.dirname(os.path.abspath(__file__)),
                        help="where to write the files (default: next to this script)")
    args = parser.parse_args()

    if args.size not in VALID_SIZES:
        parser.error(f"--size must be one of {VALID_SIZES} (Unity needs 2^n + 1)")
    if not 12 <= args.zoom <= 15:
        parser.error("--zoom must be between 12 and 15")
    os.makedirs(args.out_dir, exist_ok=True)

    heights = build_heights(args.size, args.zoom)
    raw_path, png_path, info_path, info = write_outputs(
        heights, args.size, args.out_dir, args.south_first)

    print("\nDone. Files written:")
    for p in (raw_path, info_path, png_path):
        print("  ", p)
    print("\n" + info)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\nError: {exc}", file=sys.stderr)
        sys.exit(1)
