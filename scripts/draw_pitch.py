"""Draw original chalk-style pitch backgrounds on the StatsBomb 120 x 80 grid.
pitch_full.png: 1200 x 800 px, 10 px per unit. Tableau X field 0..120 (left..right), Y field 0..80 (bottom..top)
  with Chart Y = 80 - StatsBomb y.
pitch_half.png: 800 x 600 px, vertical attacking half, goal at top. Tableau X field = y 0..80, Y field = x 60..120.
"""
import math, sys, os
from PIL import Image, ImageDraw

SS = 4            # supersampling for smooth lines
PX = 10           # px per StatsBomb unit
CHALK = (232, 230, 223, 200)
LW = 2            # line width in final px

def make(w_units, h_units, to_px, path, min_x=0):
    W, H = int(w_units * PX * SS), int(h_units * PX * SS)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = LW * SS
    inset = lw / 2

    def P(x, y):
        u, v = to_px(x, y)
        u = min(max(u * PX * SS, inset), W - inset)
        v = min(max(v * PX * SS, inset), H - inset)
        return (u, v)

    def line(pts):
        d.line([P(*p) for p in pts], fill=CHALK, width=lw, joint="curve")

    def rect(x0, y0, x1, y1):
        line([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)])

    def arc(cx, cy, r, a0, a1, n=120):
        line([(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
               cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)])

    def spot(x, y, r=0.35):
        u, v = P(x, y); rr = r * PX * SS
        d.ellipse([u - rr, v - rr, u + rr, v + rr], fill=CHALK)

    rect(0, 0, 120, 80)
    line([(60, 0), (60, 80)])
    if min_x == 0: arc(60, 40, 10, 0, 360)
    elif min_x <= 60: arc(60, 40, 10, -90, 90)
    spot(60, 40)
    a = math.degrees(math.acos(6 / 10))           # penalty arc outside the box
    for side in ((0, 1) if min_x < 18 else (1,)):
        f = (lambda x: x) if side == 0 else (lambda x: 120 - x)
        rect(f(0), 18, f(18), 62)                 # penalty area
        rect(f(0), 30, f(6), 50)                  # six-yard box
        spot(f(12), 40)
        if side == 0: arc(12, 40, 10, -a, a)
        else: arc(108, 40, 10, 180 - a, 180 + a)
        # goal mouth: a heavier chalk mark on the goal line, y 36..44
        u0, v0 = P(f(0), 36); u1, v1 = P(f(0), 44)
        d.line([(u0, v0), (u1, v1)], fill=CHALK, width=lw * 3)
    for cx, cy, a0 in ((0, 0, 0), (120, 0, 90), (120, 80, 180), (0, 80, 270)):
        if cx < min_x: continue
        arc(cx, cy, 1, a0, a0 + 90, 20)
    im = im.resize((W // SS, H // SS), Image.LANCZOS)
    im.save(path)
    print(path, im.size)

out = sys.argv[1] if len(sys.argv) > 1 else "."
os.makedirs(out, exist_ok=True)
make(120, 80, lambda x, y: (x, y), os.path.join(out, "pitch_full.png"))
# half pitch: crop region x 60..120 drawn vertically; points outside the crop are clamped, so draw only x >= 60
def half(x, y):
    return (y, 120 - x)
make(80, 60, half, os.path.join(out, "pitch_half.png"), min_x=60)
