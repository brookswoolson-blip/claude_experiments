"""
1986 Pontiac Fiero (base coupe) 3D wireframe viewer.

Red wireframe on a black background. Rotate the car freely about every axis
with the mouse. Uses only the Python standard library (tkinter, math).

Controls
    Left-drag ........ rotate (virtual trackball: works about all three axes;
                       drag outside the invisible ball to spin about the view axis)
    Right-drag ....... roll about the view axis (left/right)
    Mouse wheel ...... zoom
    R ................ reset the view
    Esc .............. quit

Model basis (from published 1986 Fiero specifications)
    Length 4.08 m (160.7 in), width 1.75 m (68.9 in), height 1.19 m (46.9 in),
    wheelbase 2.372 m (93.4 in), front track 1.468 m, rear track 1.491 m,
    14-inch wheels with ~185 mm tires. The body is a hand-built approximation of
    the notchback coupe silhouette (mid-engine wedge, closed pop-up headlights,
    sail panels, engine cover) rather than a scan, so proportions are close but
    fine details are simplified.

Run:  python fiero_wireframe.py
"""

import math
import tkinter as tk

# ---- Display settings -------------------------------------------------
LINE_COLOR = "#ff0000"       # red wireframe
HINT_COLOR = "#7a0000"
BG_COLOR = "#000000"        # black background
LINE_WIDTH = 1
WIN_W, WIN_H = 1100, 760
CAMERA_DISTANCE = 12.0       # meters from the car's center (perspective strength)
START_YAW_DEG, START_PITCH_DEG = 35.0, 18.0

# ---- Car dimensions (meters) -----------------------------------------
LENGTH = 4.082
HALF_WIDTH = 0.875           # 1.750 m wide
WHEELBASE = 2.372
FRONT_AXLE_S = 0.76          # distance of the front axle behind the nose
REAR_AXLE_S = FRONT_AXLE_S + WHEELBASE
FRONT_TRACK, REAR_TRACK = 1.468, 1.491
TIRE_RADIUS = 0.3165         # 185/75R14: 2 * 0.75 * 185 mm + 14 in = 633 mm tall
TIRE_WIDTH = 0.185
RIM_RADIUS = 0.1778          # 14-inch wheel
ARCH_RADIUS = TIRE_RADIUS + 0.025

# Body shape: piecewise-linear tables of (s, value), where s is the distance
# from the front bumper (m) and z is height above the ground (m).
ZTOP = [(0.00, 0.500), (0.10, 0.545), (0.35, 0.630), (0.76, 0.720), (1.10, 0.765),
        (1.40, 0.805), (1.70, 0.990), (2.00, 1.175), (2.30, 1.191), (2.55, 1.175),
        (2.78, 1.040), (2.95, 0.955), (3.13, 0.945), (3.50, 0.930), (3.85, 0.865),
        (4.082, 0.780)]                                   # centerline top
WTOP = [(0.00, 0.50), (0.10, 0.62), (0.35, 0.76), (0.76, 0.83), (1.10, 0.85),
        (1.40, 0.855), (1.70, 0.70), (2.00, 0.56), (2.30, 0.56), (2.55, 0.56),
        (2.78, 0.64), (2.95, 0.80), (3.13, 0.84), (3.50, 0.84), (3.85, 0.74),
        (4.082, 0.58)]                                    # half-width at the top edge
ZBELT = [(0.00, 0.460), (0.10, 0.510), (0.35, 0.595), (0.76, 0.690), (1.10, 0.735),
         (1.40, 0.775), (1.70, 0.795), (2.00, 0.825), (2.30, 0.845), (2.55, 0.865),
         (2.78, 0.895), (2.95, 0.915), (3.13, 0.910), (3.50, 0.900), (3.85, 0.830),
         (4.082, 0.750)]                                  # shoulder / beltline height
WBELT = [(0.00, 0.540), (0.10, 0.680), (0.35, 0.810), (0.76, 0.862), (1.10, 0.872),
         (1.40, 0.875), (2.95, 0.875), (3.13, 0.872), (3.50, 0.860), (3.85, 0.770),
         (4.082, 0.640)]                                  # half-width at the beltline
ZBOT = [(0.00, 0.310), (0.10, 0.260), (0.35, 0.200), (0.76, 0.180), (3.13, 0.180),
        (3.50, 0.210), (3.85, 0.270), (4.082, 0.320)]     # underbody height

STATIONS = [0.0, 0.10, 0.35, 0.76, 1.10, 1.40, 1.70, 2.00, 2.30, 2.55, 2.78,
            2.95, 3.13, 3.50, 3.85, LENGTH]


# =======================================================================
#  Body geometry helpers  (car coordinates: s = back from nose, y = left, z = up)
# =======================================================================
def interp(table, s):
    if s <= table[0][0]:
        return table[0][1]
    for (s0, v0), (s1, v1) in zip(table, table[1:]):
        if s <= s1:
            t = (s - s0) / (s1 - s0) if s1 > s0 else 0.0
            return v0 + (v1 - v0) * t
    return table[-1][1]


def params(s):
    """Cross-section parameters at distance s from the nose."""
    ztop, wtop = interp(ZTOP, s), interp(WTOP, s)
    zbelt, wbelt = interp(ZBELT, s), interp(WBELT, s)
    zb = interp(ZBOT, s)
    return {
        "zb": zb, "wb": wbelt - 0.09,                    # underbody edge
        "zm": zb + 0.45 * (zbelt - zb), "wm": wbelt,      # widest part of the side
        "zbelt": zbelt, "wbelt": wbelt,                   # shoulder / beltline
        "z4": ztop - 0.025, "wtop": wtop,                 # top edge (hood / roof edge)
        "ztop": ztop,                                     # centerline
    }


def section_ring(s):
    """Closed cross-section outline at station s (10 vertices)."""
    p = params(s)
    right = [(p["wb"], p["zb"]), (p["wm"], p["zm"]),
             (p["wbelt"], p["zbelt"]), (p["wtop"], p["z4"])]
    ring = [(s, 0.0, p["zb"])]
    ring += [(s, w, z) for w, z in right]
    ring += [(s, 0.0, p["ztop"])]
    ring += [(s, -w, z) for w, z in reversed(right)]
    return ring


def side_y(s, z):
    """Half-width of the body surface at distance s and height z."""
    p = params(s)
    pts = [(p["zb"], p["wb"]), (p["zm"], p["wm"]),
           (p["zbelt"], p["wbelt"]), (p["z4"], p["wtop"])]
    if z <= pts[0][0]:
        return pts[0][1]
    for (z0, w0), (z1, w1) in zip(pts, pts[1:]):
        if z <= z1:
            t = (z - z0) / (z1 - z0) if z1 > z0 else 0.0
            return w0 + (w1 - w0) * t
    return pts[-1][1]


def side_pt(s, z, side):
    return (s, side * side_y(s, z), z)


def glass_pt(s, t, side):
    """Point on the slanted side-glass surface (t=0 at the beltline, 1 at the roof edge)."""
    p = params(s)
    return (s, side * (p["wbelt"] + t * (p["wtop"] - p["wbelt"])),
            p["zbelt"] + t * (p["z4"] - p["zbelt"]))


def top_pt(s, y):
    """Point on the top surface (hood, roof or engine cover) at lateral position y."""
    p = params(s)
    f = min(1.0, abs(y) / p["wtop"]) if p["wtop"] > 0 else 0.0
    return (s, y, p["ztop"] - (p["ztop"] - p["z4"]) * f)


def rear_face_pt(y, z):
    return (LENGTH, y, z)


def sample(a, b, n):
    return [tuple(a[k] + (b[k] - a[k]) * i / n for k in range(3)) for i in range(n + 1)]


# =======================================================================
#  Build the wireframe
# =======================================================================
def body_loft():
    rings = [section_ring(s) for s in STATIONS]
    lines = [r + [r[0]] for r in rings]                       # cross-sections
    for k in range(len(rings[0])):                            # longitudinal lines
        lines.append([r[k] for r in rings])
    return lines


def circle_xz(cs, cy, cz, radius, n=32):
    """Circle in the plane of a wheel (spanning s and z) at lateral position cy."""
    return [(cs + radius * math.cos(2 * math.pi * k / n), cy,
             cz + radius * math.sin(2 * math.pi * k / n)) for k in range(n + 1)]


def wheel(s_ax, y_center):
    lines = []
    out = 1 if y_center > 0 else -1
    y_out = y_center + out * TIRE_WIDTH / 2
    y_in = y_center - out * TIRE_WIDTH / 2
    y_rim = y_center + out * 0.07
    z_c = TIRE_RADIUS
    lines.append(circle_xz(s_ax, y_out, z_c, TIRE_RADIUS))
    lines.append(circle_xz(s_ax, y_in, z_c, TIRE_RADIUS))
    lines.append(circle_xz(s_ax, y_rim, z_c, RIM_RADIUS, 28))
    lines.append(circle_xz(s_ax, y_rim, z_c, 0.045, 16))
    for k in range(24):                                       # tread
        a = 2 * math.pi * k / 24
        c, s_ = math.cos(a), math.sin(a)
        lines.append([(s_ax + TIRE_RADIUS * c, y_in, z_c + TIRE_RADIUS * s_),
                      (s_ax + TIRE_RADIUS * c, y_out, z_c + TIRE_RADIUS * s_)])
    for k in range(5):                                        # spokes
        a = 2 * math.pi * k / 5 + math.pi / 10
        c, s_ = math.cos(a), math.sin(a)
        lines.append([(s_ax + 0.045 * c, y_rim, z_c + 0.045 * s_),
                      (s_ax + RIM_RADIUS * c, y_rim, z_c + RIM_RADIUS * s_)])
    return lines


def wheel_arch(s_ax, side):
    """Arch cut-out over a wheel: an arc around the axle, clipped to the body side."""
    pts = []
    n = 72
    for k in range(n + 1):
        a = -0.55 + (math.pi + 1.1) * k / n                   # a bit past horizontal
        s = s_ax + ARCH_RADIUS * math.cos(a)
        z = TIRE_RADIUS + ARCH_RADIUS * math.sin(a)
        if z < interp(ZBOT, s) + 0.005 or z > interp(ZBELT, s) - 0.005:
            continue
        pts.append(side_pt(s, z, side))
    return pts


def box(s0, s1, y0, y1, z0, z1):
    c = [(s, y, z) for s in (s0, s1) for y in (y0, y1) for z in (z0, z1)]
    idx = {(a, b, d): c[a * 4 + b * 2 + d] for a in (0, 1) for b in (0, 1) for d in (0, 1)}
    edges = []
    for a in (0, 1):
        for b in (0, 1):
            edges.append([idx[(a, b, 0)], idx[(a, b, 1)]])
    for a in (0, 1):
        for d in (0, 1):
            edges.append([idx[(a, 0, d)], idx[(a, 1, d)]])
    for b in (0, 1):
        for d in (0, 1):
            edges.append([idx[(0, b, d)], idx[(1, b, d)]])
    return edges


def details():
    lines = []

    for side in (1, -1):
        # Wheel arches
        lines.append(wheel_arch(FRONT_AXLE_S, side))
        lines.append(wheel_arch(REAR_AXLE_S, side))

        # Door shut lines (front edge, sill, rear edge)
        s_f, s_r, z_sill = 1.52, 2.50, 0.28
        door = [side_pt(s_f, interp(ZBELT, s_f), side)]
        door.append(side_pt(s_f, z_sill, side))
        door += [side_pt(s_f + (s_r - s_f) * i / 10, z_sill, side) for i in range(1, 11)]
        door.append(side_pt(s_r, interp(ZBELT, s_r), side))
        lines.append(door)

        # Side window (glass outline) and the beltline under it
        window = [glass_pt(1.60, 0.0, side), glass_pt(1.97, 0.93, side),
                  glass_pt(2.38, 0.93, side), glass_pt(2.48, 0.0, side)]
        lines.append(window + [window[0]])
        lines.append([glass_pt(1.52 + (2.50 - 1.52) * i / 12, 0.0, side) for i in range(13)])

        # Door handle
        lines.append([side_pt(2.30, interp(ZBELT, 2.30) - 0.05, side),
                      side_pt(2.43, interp(ZBELT, 2.43) - 0.05, side)])

        # Side mirror (small box + stalk)
        y0, y1 = (0.89, 0.98) if side > 0 else (-0.98, -0.89)
        lines += box(1.52, 1.66, y0, y1, 0.84, 0.92)
        lines.append([(1.58, side * 0.87, 0.80), (1.58, side * 0.92, 0.85)])

        # Closed pop-up headlight door
        hl = [top_pt(0.28, side * 0.30), top_pt(0.28, side * 0.72),
              top_pt(0.55, side * 0.72), top_pt(0.55, side * 0.30)]
        lines.append(hl + [hl[0]])

        # Front turn-signal / marker slots on the nose
        lines.append([(0.0, side * 0.50, 0.34), (0.0, side * 0.64, 0.34),
                      (0.0, side * 0.64, 0.40), (0.0, side * 0.50, 0.40),
                      (0.0, side * 0.50, 0.34)])

        # Taillights
        y_in, y_out = side * 0.20, side * 0.64
        tl = [rear_face_pt(y_in, 0.52), rear_face_pt(y_out, 0.52),
              rear_face_pt(y_out, 0.68), rear_face_pt(y_in, 0.68),
              rear_face_pt(y_in, 0.52)]
        lines.append(tl)
        for f in (1 / 3, 2 / 3):
            y = y_in + (y_out - y_in) * f
            lines.append([rear_face_pt(y, 0.52), rear_face_pt(y, 0.68)])

    # Front license plate recess, rear plate recess
    lines.append([(0.0, -0.16, 0.33), (0.0, 0.16, 0.33), (0.0, 0.16, 0.43),
                  (0.0, -0.16, 0.43), (0.0, -0.16, 0.33)])
    lines.append([rear_face_pt(-0.16, 0.36), rear_face_pt(0.16, 0.36),
                  rear_face_pt(0.16, 0.46), rear_face_pt(-0.16, 0.46),
                  rear_face_pt(-0.16, 0.36)])

    # Engine cover shut line
    s0, s1, yy = 2.99, 3.95, 0.62
    cover = [top_pt(s0 + (s1 - s0) * i / 8, -yy) for i in range(9)]
    cover += [top_pt(s1, -yy + 2 * yy * i / 6) for i in range(1, 7)]
    cover += [top_pt(s1 - (s1 - s0) * i / 8, yy) for i in range(1, 9)]
    cover += [top_pt(s0, yy - 2 * yy * i / 6) for i in range(1, 7)]
    lines.append(cover)

    # Axles and a simple driveline hint
    for s_ax, track in ((FRONT_AXLE_S, FRONT_TRACK), (REAR_AXLE_S, REAR_TRACK)):
        lines.append([(s_ax, -track / 2 + TIRE_WIDTH / 2, TIRE_RADIUS),
                      (s_ax, track / 2 - TIRE_WIDTH / 2, TIRE_RADIUS)])
    return lines


def interior():
    lines = []
    for y_c in (0.36, -0.36):
        y0, y1 = y_c - 0.23, y_c + 0.23
        lines += box(2.05, 2.50, y0, y1, 0.30, 0.40)                 # seat cushion
        back = [(2.50, y0, 0.40), (2.50, y1, 0.40), (2.64, y1, 0.92), (2.64, y0, 0.92)]
        lines.append(back + [back[0]])                               # seat back
        lines.append([(2.55, y0, 0.40), (2.69, y0, 0.92)])
        lines.append([(2.55, y1, 0.40), (2.69, y1, 0.92)])
    # Steering wheel and column (driver side)
    a = math.radians(25)
    n = (math.cos(a), 0.0, math.sin(a))                              # faces the driver
    v = (-math.sin(a), 0.0, math.cos(a))
    c = (1.80, 0.36, 0.72)
    ring = []
    for k in range(25):
        t = 2 * math.pi * k / 24
        ring.append((c[0] + 0.17 * math.sin(t) * v[0], c[1] + 0.17 * math.cos(t),
                     c[2] + 0.17 * math.sin(t) * v[2]))
    lines.append(ring)
    lines.append([c, (c[0] - 0.30 * n[0], c[1], c[2] - 0.30 * n[2])])
    lines.append([(c[0], c[1] - 0.17, c[2]), (c[0], c[1] + 0.17, c[2])])
    # Dashboard edge
    lines.append([(1.50, -0.80, 0.74), (1.50, 0.80, 0.74)])
    return lines


def build_model():
    """All wireframe polylines in model space: +x nose, +y left, +z up, centered."""
    lines = body_loft()
    for side in (1, -1):
        lines += wheel(FRONT_AXLE_S, side * FRONT_TRACK / 2)
        lines += wheel(REAR_AXLE_S, side * REAR_TRACK / 2)
    lines += details()
    lines += interior()

    pts = [p for line in lines for p in line]
    cs = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2
    cy = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2
    cz = (min(p[2] for p in pts) + max(p[2] for p in pts)) / 2
    model = [[(cs - s, y - cy, z - cz) for (s, y, z) in line] for line in lines]
    radius = max(math.sqrt(x * x + y * y + z * z) for line in model for (x, y, z) in line)
    return model, radius


# =======================================================================
#  Rotation math (3x3 matrices as tuples of rows)
# =======================================================================
IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def mat_mul(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3))
                 for i in range(3))


def rot_x(t):
    c, s = math.cos(t), math.sin(t)
    return ((1, 0, 0), (0, c, -s), (0, s, c))


def rot_y(t):
    c, s = math.cos(t), math.sin(t)
    return ((c, 0, s), (0, 1, 0), (-s, 0, c))


def rot_axis(axis, angle):
    x, y, z = axis
    c, s = math.cos(angle), math.sin(angle)
    t = 1 - c
    return ((t * x * x + c, t * x * y - s * z, t * x * z + s * y),
            (t * x * y + s * z, t * y * y + c, t * y * z - s * x),
            (t * x * z - s * y, t * y * z + s * x, t * z * z + c))


def orthonormalize(m):
    """Remove floating-point drift so the view stays a pure rotation."""
    r0 = m[0]
    n0 = math.sqrt(sum(v * v for v in r0))
    r0 = tuple(v / n0 for v in r0)
    d = sum(m[1][i] * r0[i] for i in range(3))
    r1 = tuple(m[1][i] - d * r0[i] for i in range(3))
    n1 = math.sqrt(sum(v * v for v in r1))
    r1 = tuple(v / n1 for v in r1)
    r2 = (r0[1] * r1[2] - r0[2] * r1[1],
          r0[2] * r1[0] - r0[0] * r1[2],
          r0[0] * r1[1] - r0[1] * r1[0])
    return (r0, r1, r2)


def ball_vector(x, y, cx, cy, radius):
    """Map a mouse position to a point on a virtual trackball (view space)."""
    nx, ny = (x - cx) / radius, (cy - y) / radius
    d2 = nx * nx + ny * ny
    if d2 <= 1.0:
        return (nx, ny, math.sqrt(1.0 - d2))
    d = math.sqrt(d2)
    return (nx / d, ny / d, 0.0)


def rotation_between(v0, v1, gain=1.5):
    ax = (v0[1] * v1[2] - v0[2] * v1[1],
          v0[2] * v1[0] - v0[0] * v1[2],
          v0[0] * v1[1] - v0[1] * v1[0])
    s = math.sqrt(sum(c * c for c in ax))
    if s < 1e-9:
        return IDENTITY
    c = sum(v0[i] * v1[i] for i in range(3))
    return rot_axis(tuple(a / s for a in ax), math.atan2(s, c) * gain)


def initial_rotation():
    """Model -> view matrix: car's left side facing us, nose to the left,
    then turned to show a front three-quarter view from slightly above."""
    base = ((-1.0, 0.0, 0.0),      # view x (right)  = -model x (nose points left)
            (0.0, 0.0, 1.0),       # view y (up)     =  model z (up)
            (0.0, 1.0, 0.0))       # view z (toward us) = model y (left side)
    yaw = rot_y(math.radians(START_YAW_DEG))
    pitch = rot_x(math.radians(START_PITCH_DEG))
    return mat_mul(pitch, mat_mul(yaw, base))


# =======================================================================
#  Projection
# =======================================================================
def project_model(model, rot, scale, cx, cy, cam=CAMERA_DISTANCE):
    """Return a list of 2D polylines (flat coordinate lists) for drawing."""
    f = scale * cam
    out = []
    (a, b, c), (d, e, g), (h, i, j) = rot
    for line in model:
        run = []
        for (x, y, z) in line:
            vx = a * x + b * y + c * z
            vy = d * x + e * y + g * z
            vz = h * x + i * y + j * z
            dist = cam - vz
            if dist < 0.3:                      # behind / too close to the camera
                if len(run) >= 4:
                    out.append(run)
                run = []
                continue
            k = f / dist
            run.extend((cx + vx * k, cy - vy * k))
        if len(run) >= 4:
            out.append(run)
    return out


# =======================================================================
#  Application
# =======================================================================
class FieroViewer:
    def __init__(self, root):
        self.root = root
        self.model, self.radius = build_model()
        self.canvas = tk.Canvas(root, bg=BG_COLOR, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        self.rot = initial_rotation()
        self.zoom = 1.0
        self.press = None

        c = self.canvas
        c.bind("<ButtonPress-1>", self.on_press_left)
        c.bind("<B1-Motion>", self.on_drag_left)
        for b in ("<ButtonPress-2>", "<ButtonPress-3>"):
            c.bind(b, self.on_press_right)
        for b in ("<B2-Motion>", "<B3-Motion>"):
            c.bind(b, self.on_drag_right)
        root.bind("<MouseWheel>", self.on_wheel)          # Windows / macOS
        root.bind("<Button-4>", self.on_wheel)            # Linux
        root.bind("<Button-5>", self.on_wheel)
        root.bind("<r>", lambda e: self.reset())
        root.bind("<R>", lambda e: self.reset())
        root.bind("<Escape>", lambda e: root.destroy())
        c.bind("<Configure>", lambda e: self.redraw())
        self.redraw()

    # ---- view helpers --------------------------------------------------
    def size(self):
        return max(self.canvas.winfo_width(), 200), max(self.canvas.winfo_height(), 200)

    def reset(self):
        self.rot = initial_rotation()
        self.zoom = 1.0
        self.redraw()

    # ---- mouse ---------------------------------------------------------
    def on_press_left(self, e):
        w, h = self.size()
        radius = 0.45 * min(w, h)
        self.press = {"rot": self.rot, "x": e.x, "y": e.y,
                      "v0": ball_vector(e.x, e.y, w / 2, h / 2, radius), "radius": radius}

    def on_drag_left(self, e):
        if not self.press:
            return
        w, h = self.size()
        v1 = ball_vector(e.x, e.y, w / 2, h / 2, self.press["radius"])
        delta = rotation_between(self.press["v0"], v1)
        self.rot = orthonormalize(mat_mul(delta, self.press["rot"]))
        self.redraw()

    def on_press_right(self, e):
        self.press = {"rot": self.rot, "x": e.x, "y": e.y}

    def on_drag_right(self, e):
        if not self.press:
            return
        angle = (e.x - self.press["x"]) * 0.01
        self.rot = orthonormalize(mat_mul(rot_axis((0.0, 0.0, 1.0), angle),
                                          self.press["rot"]))
        self.redraw()

    def on_wheel(self, e):
        num = getattr(e, "num", None)
        if num == 4:
            step = 1
        elif num == 5:
            step = -1
        else:
            step = 1 if e.delta > 0 else -1
        self.zoom = max(0.25, min(8.0, self.zoom * 1.1 ** step))
        self.redraw()

    # ---- drawing -------------------------------------------------------
    def redraw(self):
        c = self.canvas
        w, h = self.size()
        scale = self.zoom * 0.44 * min(w, h) / self.radius
        c.delete("all")
        for run in project_model(self.model, self.rot, scale, w / 2, h / 2):
            c.create_line(*run, fill=LINE_COLOR, width=LINE_WIDTH)
        c.create_text(14, h - 12, anchor="sw", fill=HINT_COLOR, font=("Segoe UI", 9),
                      text="1986 Pontiac Fiero   |   Left-drag: rotate   Right-drag: roll   "
                           "Wheel: zoom   R: reset")


def main():
    root = tk.Tk()
    root.title("1986 Pontiac Fiero - Wireframe")
    root.geometry(f"{WIN_W}x{WIN_H}")
    root.configure(bg=BG_COLOR)
    FieroViewer(root)
    root.mainloop()


if __name__ == "__main__":
    main()
