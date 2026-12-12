"""
3D wireframe cube, 300 x 300 x 300 pixels, rotating clockwise
(viewed from above) at 5 revolutions per minute.

Press W to make the cube jump 10 pixels upward. The jump is smooth:
0.5 seconds up to the peak, 0.5 seconds back down. Rotation never stops.

Uses only the Python standard library (tkinter, math, time).
Double-click to run on Windows (.pyw files open without a console window).
"""

import math
import time
import tkinter as tk
from tkinter import messagebox

# ---- Settings ---------------------------------------------------------
SIZE = 300                 # cube width / height / depth in pixels
RPM = 5                    # revolutions per minute
DEG_PER_SEC = RPM * 360 / 60   # = 30 degrees per second
TILT_DEG = 25              # fixed tilt toward the viewer so the 3D shape is visible
CAMERA_DISTANCE = 1200     # perspective strength (bigger = flatter)
JUMP_HEIGHT = 100          # pixels
JUMP_UP_SEC = 0.5          # time to reach the peak
JUMP_DOWN_SEC = 0.5        # time to return to the start
WIN_W, WIN_H = 800, 800
FPS = 180
BG = "#101418"
LINE_COLOR = "#1500ff"

# ---- Cube geometry ----------------------------------------------------
h = SIZE / 2
VERTICES = [(x, y, z) for x in (-h, h) for y in (-h, h) for z in (-h, h)]

# Connect every pair of vertices that differ in exactly one coordinate.
EDGES = []
for i in range(len(VERTICES)):
    for j in range(i + 1, len(VERTICES)):
        diff = sum(a != b for a, b in zip(VERTICES[i], VERTICES[j]))
        if diff == 1:
            EDGES.append((i, j))


def transform(point, angle, tilt):
    """Rotate about the vertical axis (clockwise from above), tilt, then project."""
    x, y, z = point

    # Clockwise rotation about the vertical (Y) axis, as seen from above
    ca, sa = math.cos(angle), math.sin(angle)
    x, z = x * ca - z * sa, x * sa + z * ca

    # Fixed tilt about the X axis
    ct, st = math.cos(tilt), math.sin(tilt)
    y, z = y * ct - z * st, y * st + z * ct

    # Perspective projection (z positive = toward the viewer)
    scale = CAMERA_DISTANCE / (CAMERA_DISTANCE - z)
    return WIN_W / 2 + x * scale, WIN_H / 2 - y * scale


def jump_offset(elapsed):
    """Smooth jump height in pixels, `elapsed` seconds after the jump began.

    Rises to JUMP_HEIGHT over JUMP_UP_SEC (ease-out), then falls back to 0
    over JUMP_DOWN_SEC (ease-in). Returns None once the jump is finished.
    """
    if elapsed < 0:
        return 0.0
    if elapsed < JUMP_UP_SEC:
        t = elapsed / JUMP_UP_SEC
        return JUMP_HEIGHT * math.sin(t * math.pi / 2)
    if elapsed < JUMP_UP_SEC + JUMP_DOWN_SEC:
        t = (elapsed - JUMP_UP_SEC) / JUMP_DOWN_SEC
        return JUMP_HEIGHT * math.cos(t * math.pi / 2)
    return None


def main():
    root = tk.Tk()
    root.title("Rotating Cube - 5 RPM  (press W to jump)")
    root.resizable(False, False)

    # Center the window on screen
    x = (root.winfo_screenwidth() - WIN_W) // 2
    y = (root.winfo_screenheight() - WIN_H) // 2
    root.geometry(f"{WIN_W}x{WIN_H}+{max(x, 0)}+{max(y, 0)}")

    # Bring the window to the front and give it keyboard focus
    root.lift()
    root.attributes("-topmost", True)
    root.after(500, lambda: root.attributes("-topmost", False))
    root.focus_force()

    canvas = tk.Canvas(root, width=WIN_W, height=WIN_H, bg=BG, highlightthickness=0)
    canvas.pack()

    start = time.perf_counter()
    tilt = math.radians(TILT_DEG)
    jump_start = [None]   # time the current jump began (None = not jumping)

    def start_jump(event=None):
        # Ignore presses while a jump is already in progress
        if jump_start[0] is None:
            jump_start[0] = time.perf_counter()

    # Bind lowercase and uppercase so Caps Lock / Shift don't matter
    root.bind("<KeyPress-w>", start_jump)
    root.bind("<KeyPress-W>", start_jump)

    def frame():
        now = time.perf_counter()
        angle = math.radians(((now - start) * DEG_PER_SEC) % 360)

        # Vertical jump offset (rotation keeps running regardless)
        lift = 0.0
        if jump_start[0] is not None:
            off = jump_offset(now - jump_start[0])
            if off is None:
                jump_start[0] = None
            else:
                lift = off

        pts = [transform(v, angle, tilt) for v in VERTICES]

        canvas.delete("all")
        for a, b in EDGES:
            x1, y1 = pts[a]
            x2, y2 = pts[b]
            canvas.create_line(x1, y1 - lift, x2, y2 - lift,
                               fill=LINE_COLOR, width=2)

        root.after(int(1000 / FPS), frame)

    frame()
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # .pyw has no console, so show errors in a dialog instead of failing silently
        try:
            err_root = tk.Tk()
            err_root.withdraw()
            messagebox.showerror("Rotating Cube", f"Something went wrong:\n\n{exc}")
        except Exception:
            pass
