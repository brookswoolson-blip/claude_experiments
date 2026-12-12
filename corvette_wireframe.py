"""
2026 Chevrolet Corvette ZR1X 3D wireframe viewer.

Red wireframe on a black background. Rotate the car freely about every axis
with the mouse. Uses only the Python standard library (tkinter, math).

Controls
    Left-drag ........ rotate (virtual trackball: works about all three axes;
                       drag outside the invisible ball to spin about the view axis)
    Right-drag ....... roll about the view axis (left/right)
    Mouse wheel ...... zoom
    R ................ reset the view
    Esc .............. quit

Model basis
    Published 2026 Corvette ZR1 dimensions (the ZR1X shares the ZR1 body):
    length 4.742 m (186.7 in), width 2.024 m (79.7 in, without mirrors),
    height 1.234 m (48.6 in), wheelbase 2.723 m (107.2 in).
    Wheels: 21 x 13 in rear with 345/25 tires; the front is modeled as a
    20 x 10 in wheel with 285/30R20 tires (an assumption). Track widths are
    estimates. The body is a hand-built approximation of the mid-engine
    silhouette (long nose, flow-through hood vent, front splitter, side
    intakes, fastback glass engine cover, quad exhaust, optional high wing),
    not a scan, so proportions are close but fine details are simplified.

Run:  python corvette_zr1x_wireframe.py
"""

import math
import tkinter as tk

# ---- Display settings -------------------------------------------------
LINE_COLOR = "#ff0000"       # red wireframe
HINT_COLOR = "#7a0000"
BG_COLOR = "#000000"        # black background
LINE_WIDTH = 1
WIN_W, WIN_H = 1100, 760
CAMERA_DISTANCE = 15.0       # meters from the car's center (perspective strength)
START_YAW_DEG, START_PITCH_DEG = 35.0, 18.0
INCLUDE_HIGH_WING = True     # the available carbon-fiber high-wing spoiler

# ---- Car dimensions (meters) -----------------------------------------
LENGTH = 4.742
HALF_WIDTH = 1.012           # 2.024 m wide, mirrors not included
WHEELBASE = 2.723
FRONT_AXLE_S = 0.97          # distance of the front axle behind the nose
REAR_AXLE_S = FRONT_AXLE_S + WHEELBASE
FRONT_TRACK, REAR_TRACK = 1.64, 1.62                  # estimates

FRONT_TIRE_R, FRONT_TIRE_W, FRONT_RIM_R = 0.3395, 0.285, 0.2540   # 285/30R20
REAR_TIRE_R, REAR_TIRE_W, REAR_RIM_R = 0.3530, 0.345, 0.2667       # 345/25R21
ROTOR_R = 0.2096             # 16.5-inch carbon-ceramic rotors
ARCH_MARGIN = 0.03

# Body shape: piecewise-linear tables of (s, value), where s is the distance
# from the front bumper (m) and z is height above the ground (m).
ZTOP = [(0.00, 0.500), (0.12, 0.550), (0.40, 0.670), (0.97, 0.800), (1.40, 0.860),
        (1.75, 0.920), (2.05, 1.050), (2.35, 1.180), (2.65, 1.234), (2.95, 1.215),
        (3.25, 1.140), (3.55, 1.040), (3.85, 0.990), (4.15, 0.960), (4.45, 0.950),
        (4.742, 0.930)]                                   # centerline top
EDGE_DROP = [(0.00, 0.03), (0.97, 0.03), (1.75, 0.04), (2.05, 0.05), (2.35, 0.07),
             (2.95, 0.07), (3.25, 0.06), (3.55, 0.00), (3.85, -0.03), (4.15, -0.05),
             (4.45, -0.04), (4.742, -0.03)]               # centerline minus top-edge height
WTOP = [(0.00, 0.45), (0.12, 0.60), (0.40, 0.78), (0.97, 0.90), (1.40, 0.93),
        (1.75, 0.93), (2.05, 0.68), (2.35, 0.52), (2.65, 0.50), (2.95, 0.52),
        (3.25, 0.62), (3.55, 0.85), (3.85, 0.98), (4.15, 0.97), (4.45, 0.90),
        (4.742, 0.75)]                                    # half-width at the top edge
ZBELT = [(0.00, 0.36), (0.12, 0.42), (0.40, 0.55), (0.97, 0.74), (1.40, 0.78),
         (1.75, 0.80), (2.05, 0.84), (2.35, 0.88), (2.65, 0.90), (2.95, 0.92),
         (3.25, 0.95), (3.55, 0.98), (3.85, 0.98), (4.15, 0.97), (4.45, 0.95),
         (4.742, 0.88)]                                   # shoulder / beltline height
WBELT = [(0.00, 0.620), (0.12, 0.780), (0.40, 0.920), (0.97, 0.990), (1.40, 0.990),
         (1.75, 0.990), (2.05, 1.000), (2.35, 1.005), (2.65, 1.010), (2.95, 1.012),
         (3.25, 1.012), (3.55, 1.012), (3.85, 1.012), (4.15, 1.000), (4.45, 0.960),
         (4.742, 0.860)]                                  # half-width at the beltline
ZBOT = [(0.00, 0.14), (0.12, 0.12), (0.40, 0.11), (3.70, 0.11), (4.20, 0.15),
        (4.742, 0.22)]                                    # underbody height

STATIONS = [0.0, 0.12, 0.40, 0.97, 1.40, 1.75, 2.05, 2.35, 2.65, 2.95, 3.25,
            3.55, 3.85, 4.15, 4.45, LENGTH]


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
        "zb": zb, "wb": wbelt - 0.12,                    # underbody edge
        "zm": zb + 0.45 * (zbelt - zb), "wm": wbelt,      # widest part of the side
        "zbelt": zbelt, "wbelt": wbelt,                   # shoulder / beltline
        "z4": ztop - interp(EDGE_DROP, s), "wtop": wtop,  # top edge (hood / roof / haunch)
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


def closed(points):
    return list(points) + [points[0]]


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


def circle_yz(cs, cy, cz, radius, n=20):
    """Circle on a plane facing front/back (spanning y and z), e.g. an exhaust tip."""
    return [(cs, cy + radius * math.cos(2 * math.pi * k / n),
             cz + radius * math.sin(2 * math.pi * k / n)) for k in range(n + 1)]


def wheel(s_ax, y_center, tire_r, tire_w, rim_r):
    lines = []
    out = 1 if y_center > 0 else -1
    y_out = y_center + out * tire_w / 2
    y_in = y_center - out * tire_w / 2
    y_rim = y_center + out * tire_w * 0.30
    y_rotor = y_center - out * tire_w * 0.12
    z_c = tire_r
    lines.append(circle_xz(s_ax, y_out, z_c, tire_r, 40))
    lines.append(circle_xz(s_ax, y_in, z_c, tire_r, 40))
    lines.append(circle_xz(s_ax, y_rim, z_c, rim_r, 36))
    lines.append(circle_xz(s_ax, y_rim, z_c, rim_r - 0.025, 36))   # rim lip
    lines.append(circle_xz(s_ax, y_rim, z_c, 0.050, 16))           # hub
    lines.append(circle_xz(s_ax, y_rotor, z_c, ROTOR_R, 36))       # brake rotor
    for k in range(36):                                            # tread
        a = 2 * math.pi * k / 36
        c, s_ = math.cos(a), math.sin(a)
        lines.append([(s_ax + tire_r * c, y_in, z_c + tire_r * s_),
                      (s_ax + tire_r * c, y_out, z_c + tire_r * s_)])
    for k in range(10):                                            # multi-spoke wheel
        a = 2 * math.pi * k / 10 + math.pi / 20
        c, s_ = math.cos(a), math.sin(a)
        lines.append([(s_ax + 0.050 * c, y_rim, z_c + 0.050 * s_),
                      (s_ax + (rim_r - 0.025) * c, y_rim, z_c + (rim_r - 0.025) * s_)])
    return lines


def wheel_arch(s_ax, side, tire_r):
    """Arch cut-out over a wheel: an arc around the axle, clipped to the body side."""
    radius = tire_r + ARCH_MARGIN
    pts = []
    n = 72
    for k in range(n + 1):
        a = -0.55 + (math.pi + 1.1) * k / n                   # a bit past horizontal
        s = s_ax + radius * math.cos(a)
        z = tire_r + radius * math.sin(a)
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
        lines.append(wheel_arch(FRONT_AXLE_S, side, FRONT_TIRE_R))
        lines.append(wheel_arch(REAR_AXLE_S, side, REAR_TIRE_R))

        # Door shut lines (front edge, sill, rear edge)
        s_f, s_r, z_sill = 1.80, 3.00, 0.16
        door = [side_pt(s_f, interp(ZBELT, s_f), side)]
        door.append(side_pt(s_f, z_sill, side))
        door += [side_pt(s_f + (s_r - s_f) * i / 12, z_sill, side) for i in range(1, 13)]
        door.append(side_pt(s_r, interp(ZBELT, s_r), side))
        lines.append(door)

        # Side window (glass outline) and the beltline under it
        window = [glass_pt(1.95, 0.0, side), glass_pt(2.40, 0.92, side),
                  glass_pt(3.05, 0.92, side), glass_pt(3.30, 0.0, side)]
        lines.append(closed(window))
        lines.append([glass_pt(1.80 + (3.30 - 1.80) * i / 14, 0.0, side) for i in range(15)])

        # Door handle
        lines.append([side_pt(2.62, interp(ZBELT, 2.62) - 0.06, side),
                      side_pt(2.80, interp(ZBELT, 2.80) - 0.06, side)])

        # Large side air intake just behind the door (feeds the rear brakes/engine bay)
        intake = [side_pt(3.06, 0.80, side), side_pt(3.28, 0.66, side),
                  side_pt(3.28, 0.34, side), side_pt(3.06, 0.30, side)]
        lines.append(closed(intake))
        for z0, z1 in ((0.72, 0.60), (0.64, 0.52), (0.56, 0.44)):         # slats
            lines.append([side_pt(3.06, z0 - 0.02, side), side_pt(3.28, z1 - 0.02, side)])

        # Side mirror (small box + stalk)
        y0, y1 = (0.99, 1.10) if side > 0 else (-1.10, -0.99)
        lines += box(1.94, 2.10, y0, y1, 0.88, 0.95)
        lines.append([(2.02, side * 0.93, 0.84), (2.02, side * 1.00, 0.90)])

        # Slim LED headlight
        hl = [top_pt(0.26, side * 0.30), top_pt(0.30, side * 0.68),
              top_pt(0.52, side * 0.74), top_pt(0.44, side * 0.34)]
        lines.append(closed(hl))
        lines.append([top_pt(0.30, side * 0.34), top_pt(0.46, side * 0.70)])

        # Front lower side intakes
        lines.append(closed([(0.0, side * 0.42, 0.18), (0.0, side * 0.50, 0.18),
                             (0.0, side * 0.50, 0.30), (0.0, side * 0.42, 0.30)]))

        # Taillights: two horizontal bars per side on the rear face
        y_in, y_out = side * 0.30, side * 0.80
        for z0, z1 in ((0.73, 0.80), (0.63, 0.70)):
            lines.append(closed([rear_face_pt(y_in, z0), rear_face_pt(y_out, z0),
                                 rear_face_pt(y_out, z1), rear_face_pt(y_in, z1)]))

        # Front splitter end plate / dive-plane blade
        lines.append([(0.06, side * 0.80, 0.12), (0.46, side * 0.82, 0.12),
                      (0.20, side * 0.84, 0.30), (0.06, side * 0.80, 0.12)])

    # Front fascia: big lower intake with slats
    intake = [(0.0, -0.36, 0.18), (0.0, 0.36, 0.18), (0.0, 0.40, 0.33), (0.0, -0.40, 0.33)]
    lines.append(closed(intake))
    for z in (0.23, 0.28):
        lines.append([(0.0, -0.38, z), (0.0, 0.38, z)])

    # Front splitter (flat plate under the nose) with its edge thickness
    plate = [(0.0, -0.62), (0.0, 0.62), (0.46, 0.82), (0.46, -0.82)]
    lines.append(closed([(s, y, 0.09) for s, y in plate]))
    lines.append(closed([(s, y, 0.12) for s, y in plate]))
    for s, y in plate:
        lines.append([(s, y, 0.09), (s, y, 0.12)])

    # Flow-through hood vent (cools the turbo intake air) with slats
    vent = [top_pt(0.85, -0.24), top_pt(0.85, 0.24), top_pt(1.38, 0.28), top_pt(1.38, -0.28)]
    lines.append(closed(vent))
    for s in (0.98, 1.10, 1.22):
        w = 0.24 + 0.04 * (s - 0.85) / 0.53
        lines.append([top_pt(s, -w), top_pt(s, w)])

    # Hood / front trunk shut line
    hood = [top_pt(0.45, -0.60), top_pt(1.70, -0.80), top_pt(1.70, 0.80), top_pt(0.45, 0.60)]
    lines.append(hood)

    # Glass engine cover with a center spine
    s0, s1, yy = 3.20, 4.30, 0.52
    cover = [top_pt(s0 + (s1 - s0) * i / 8, -yy) for i in range(9)]
    cover += [top_pt(s1, -yy + 2 * yy * i / 6) for i in range(1, 7)]
    cover += [top_pt(s1 - (s1 - s0) * i / 8, yy) for i in range(1, 9)]
    cover += [top_pt(s0, yy - 2 * yy * i / 6) for i in range(1, 7)]
    lines.append(cover)
    lines.append([top_pt(s0 + (s1 - s0) * i / 10, 0.0) for i in range(11)])

    # Quad exhaust tips and the rear plate recess
    for y in (-0.31, -0.13, 0.13, 0.31):
        lines.append(circle_yz(LENGTH, y, 0.35, 0.050))
    lines.append(closed([rear_face_pt(-0.17, 0.46), rear_face_pt(0.17, 0.46),
                         rear_face_pt(0.17, 0.58), rear_face_pt(-0.17, 0.58)]))

    # Rear diffuser fins
    for y in (-0.62, -0.38, 0.38, 0.62):
        lines.append([(LENGTH - 0.55, y, interp(ZBOT, LENGTH - 0.55)),
                      (LENGTH, y, interp(ZBOT, LENGTH))])

    # Axles
    for s_ax, track, tw, tr in ((FRONT_AXLE_S, FRONT_TRACK, FRONT_TIRE_W, FRONT_TIRE_R),
                                (REAR_AXLE_S, REAR_TRACK, REAR_TIRE_W, REAR_TIRE_R)):
        lines.append([(s_ax, -track / 2 + tw / 2, tr), (s_ax, track / 2 - tw / 2, tr)])

    # Optional high-wing spoiler: plank, end plates, uprights
    if INCLUDE_HIGH_WING:
        lines += box(4.42, 4.70, -0.82, 0.82, 1.20, 1.23)
        for side in (1, -1):
            y0, y1 = (0.82, 0.84) if side > 0 else (-0.84, -0.82)
            lines += box(4.40, 4.72, y0, y1, 1.08, 1.24)
            lines.append([top_pt(4.56, side * 0.50), (4.56, side * 0.50, 1.20)])
    return lines


def interior():
    lines = []
    for y_c in (0.40, -0.40):
        y0, y1 = y_c - 0.23, y_c + 0.23
        lines += box(2.35, 2.85, y0, y1, 0.24, 0.34)                 # seat cushion
        back = [(2.85, y0, 0.34), (2.85, y1, 0.34), (3.00, y1, 0.90), (3.00, y0, 0.90)]
        lines.append(closed(back))                                   # seat back
        lines.append([(2.90, y0, 0.34), (3.05, y0, 0.90)])
        lines.append([(2.90, y1, 0.34), (3.05, y1, 0.90)])
    # Steering wheel and column (driver side)
    a = math.radians(25)
    n = (math.cos(a), 0.0, math.sin(a))                              # faces the driver
    v = (-math.sin(a), 0.0, math.cos(a))
    c = (2.00, 0.40, 0.70)
    ring = []
    for k in range(25):
        t = 2 * math.pi * k / 24
        ring.append((c[0] + 0.17 * math.sin(t) * v[0], c[1] + 0.17 * math.cos(t),
                     c[2] + 0.17 * math.sin(t) * v[2]))
    lines.append(ring)
    lines.append([c, (c[0] - 0.30 * n[0], c[1], c[2] - 0.30 * n[2])])
    lines.append([(c[0], c[1] - 0.17, c[2]), (c[0], c[1] + 0.17, c[2])])
    # Dashboard edge and the center console between the seats
    lines.append([(1.80, -0.85, 0.74), (1.80, 0.85, 0.74)])
    lines += box(2.10, 2.90, -0.10, 0.10, 0.20, 0.48)
    return lines


def powertrain():
    """Mid-mounted twin-turbo V8 under the glass cover (a simple block and plenum)."""
    lines = []
    lines += box(3.50, 4.15, -0.36, 0.36, 0.28, 0.56)       # engine block
    lines += box(3.62, 4.05, -0.26, 0.26, 0.56, 0.70)       # intake plenum
    return lines


def build_model():
    """All wireframe polylines in model space: +x nose, +y left, +z up, centered."""
    lines = body_loft()
    for side in (1, -1):
        lines += wheel(FRONT_AXLE_S, side * FRONT_TRACK / 2,
                       FRONT_TIRE_R, FRONT_TIRE_W, FRONT_RIM_R)
        lines += wheel(REAR_AXLE_S, side * REAR_TRACK / 2,
                       REAR_TIRE_R, REAR_TIRE_W, REAR_RIM_R)
    lines += details()
    lines += interior()
    lines += powertrain()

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
class CorvetteViewer:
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
                      text="2026 Chevrolet Corvette ZR1X   |   Left-drag: rotate   "
                           "Right-drag: roll   Wheel: zoom   R: reset")


def main():
    root = tk.Tk()
    root.title("2026 Chevrolet Corvette ZR1X - Wireframe")
    root.geometry(f"{WIN_W}x{WIN_H}")
    root.configure(bg=BG_COLOR)
    CorvetteViewer(root)
    root.mainloop()


if __name__ == "__main__":
    main()
