import math
import time
import tkinter as tk
from tkinter import messagebox

# ---- Settings ---------------------------------------------------------
SIZE = 300                 # cube width / height / depth in pixels
RPM = 5                    # revolutions per minute
DEG_PER_SEC = RPM * 360 / 60   # = 30 degrees per second
DURATION_SEC = 30          # how long the cube stays visible
TILT_DEG = 25              # fixed tilt toward the viewer so the 3D shape is visible
CAMERA_DISTANCE = 1200     # perspective strength (bigger = flatter)
WIN_W, WIN_H = 800, 800
FPS = 60
BG = "#101418"
LINE_COLOR = "#4fd1ff"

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


def main():
    root = tk.Tk()
    root.title("Rotating Cube - 5 RPM")
    root.resizable(False, False)

    # Center the window on screen
    x = (root.winfo_screenwidth() - WIN_W) // 2
    y = (root.winfo_screenheight() - WIN_H) // 2
    root.geometry(f"{WIN_W}x{WIN_H}+{max(x, 0)}+{max(y, 0)}")

    # Bring the window to the front when launched by double-click
    root.lift()
    root.attributes("-topmost", True)
    root.after(500, lambda: root.attributes("-topmost", False))

    canvas = tk.Canvas(root, width=WIN_W, height=WIN_H, bg=BG, highlightthickness=0)
    canvas.pack()

    start = time.perf_counter()
    tilt = math.radians(TILT_DEG)

    def frame():
        elapsed = time.perf_counter() - start
        if elapsed >= DURATION_SEC:
            root.destroy()
            return

        angle = math.radians((elapsed * DEG_PER_SEC) % 360)
        pts = [transform(v, angle, tilt) for v in VERTICES]

        canvas.delete("all")
        for a, b in EDGES:
            canvas.create_line(*pts[a], *pts[b], fill=LINE_COLOR, width=2)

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
