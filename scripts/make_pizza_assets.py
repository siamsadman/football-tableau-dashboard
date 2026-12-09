"""Pizza chart helpers for Tableau: scaffold CSV (polygon vertices) + background PNG (rings, spokes, labels).
Coordinates: angle in degrees clockwise from 12 o'clock. X = r*SIN(angle), Y = r*COS(angle).
Inner hole radius 0.2; outer radius = 0.2 + 0.8 * percentile. Background spans -1.5..1.5 on both axes."""
import csv, math, os, sys
from PIL import Image, ImageDraw, ImageFont

OUT_CSV = sys.argv[1] if len(sys.argv) > 1 else "pizza_scaffold.csv"
OUT_PNG = sys.argv[2] if len(sys.argv) > 2 else "pizza_bg.png"
METRICS = [  # slice order = percentile bar order
    ("NP goals", "Attacking"), ("NP xG", "Attacking"), ("Shots", "Attacking"),
    ("On target %", "Attacking"), ("Box touches", "Attacking"),
    ("Key passes", "Possession"), ("Pass %", "Possession"), ("Prog carries", "Possession"),
    ("Dribbles", "Possession"),
    ("Pressures", "Defending"), ("Tackles + int", "Defending"), ("Recoveries", "Defending"),
]
N, GAP = 12, 1.2  # points per arc, degrees of gap each side of a slice
with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["slice", "metric", "metric_group", "ring", "pt", "angle", "is_label"])
    for i, (m, g) in enumerate(METRICS, start=1):
        a0, a1 = (i - 1) * 30 + GAP, i * 30 - GAP
        outer = [a0 + (a1 - a0) * k / (N - 1) for k in range(N)]
        pt = 0
        for a in outer:
            pt += 1; w.writerow([i, m, g, "outer", pt, round(a, 3), 0])
        for a in reversed(outer):
            pt += 1; w.writerow([i, m, g, "inner", pt, round(a, 3), 0])
        w.writerow([i, m, g, "label", pt + 1, (i - 1) * 30 + 15, 1])

S, R = 1200, 1.5
def px(x, y): return (S / 2 + x / R * S / 2, S / 2 - y / R * S / 2)
im = Image.new("RGBA", (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
chalk = (232, 230, 223)
for pct, alpha, wdt in [(0.25, 60, 2), (0.5, 120, 3), (0.75, 60, 2), (1.0, 90, 2)]:
    r = 0.2 + 0.8 * pct
    (x0, y0), (x1, y1) = px(-r, r), px(r, -r)
    d.ellipse([x0, y0, x1, y1], outline=chalk + (alpha,), width=wdt)
r = 0.2; (x0, y0), (x1, y1) = px(-r, r), px(r, -r)
d.ellipse([x0, y0, x1, y1], outline=chalk + (90,), width=2)
for i in range(12):
    a = math.radians(i * 30)
    d.line([px(0.2 * math.sin(a), 0.2 * math.cos(a)), px(1.0 * math.sin(a), 1.0 * math.cos(a))], fill=chalk + (50,), width=2)
font = ImageFont.truetype("/usr/share/fonts/opentype/inter/Inter-SemiBold.otf", 40)
for i, (m, g) in enumerate(METRICS):
    a = math.radians(i * 30 + 15)
    x, y = px(1.22 * math.sin(a), 1.22 * math.cos(a))
    d.text((x, y), m, font=font, fill=chalk + (235,), anchor="mm")
im.save(OUT_PNG)
print("ok", OUT_CSV, OUT_PNG)
