"""Original header images for the football dashboard (transparent PNG, 2x scale)."""
import math, sys, os
from PIL import Image, ImageDraw, ImageFont

OUT = sys.argv[1]
W, H = 1600, 144
INK = (30, 43, 38, 255)        # board colour, for the light page
DIM = (138, 148, 143, 255)
AMBER = (242, 169, 59, 255)
CYAN = (70, 198, 216, 255)
F_BOLD = "/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf"
F_MED = "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf"

def condensed_text(text, size, fill, squeeze=0.70, tracking=0):
    f = ImageFont.truetype(F_BOLD, size)
    w = int(f.getlength(text)) + 20
    im = Image.new("RGBA", (w, int(size * 1.3)), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((0, 0), text, font=f, fill=fill)
    im = im.crop(im.getbbox())
    return im.resize((int(im.width * squeeze), im.height), Image.LANCZOS)

def spaced(d, xy, text, size, fill, spacing):
    f = ImageFont.truetype(F_MED, size)
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill)
        x += f.getlength(ch) + spacing
    return x

def motif(d, x0, y0):
    # mini tactics pitch: outline, halfway line, centre circle (left icon, like the F1 checker)
    s = 2
    w, h = 80, 80
    d.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=6, outline=INK, width=4)
    d.line([x0 + w / 2, y0, x0 + w / 2, y0 + h], fill=INK, width=4)
    d.ellipse([x0 + w / 2 - 13, y0 + h / 2 - 13, x0 + w / 2 + 13, y0 + h / 2 + 13], outline=INK, width=4)
    d.rectangle([x0, y0 + 24, x0 + 14, y0 + h - 24], outline=INK, width=4)
    d.rectangle([x0 + w - 14, y0 + 24, x0 + w, y0 + h - 24], outline=INK, width=4)

def dashed_curve(d, pts, fill, width=4, dash=14, gap=10):
    seg, acc, on = [], 0.0, True
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        L = math.hypot(x2 - x1, y2 - y1)
        acc += L
        if on: d.line([x1, y1, x2, y2], fill=fill, width=width)
        if acc >= (dash if on else gap):
            acc, on = 0.0, not on

def bezier(p0, p1, p2, n=80):
    return [((1-t)**2*p0[0]+2*(1-t)*t*p1[0]+t*t*p2[0], (1-t)**2*p0[1]+2*(1-t)*t*p1[1]+t*t*p2[1]) for t in (i/n for i in range(n+1))]

def arrowhead(d, a, b, fill, size=16):
    ang = math.atan2(b[1]-a[1], b[0]-a[0])
    for s in (-1, 1):
        d.line([b, (b[0]-size*math.cos(ang+s*0.5), b[1]-size*math.sin(ang+s*0.5))], fill=fill, width=4)

def player_o(d, c, col, r=14):
    d.ellipse([c[0]-r, c[1]-r, c[0]+r, c[1]+r], outline=col, width=5)

def player_x(d, c, col, r=12):
    d.line([c[0]-r, c[1]-r, c[0]+r, c[1]+r], fill=col, width=5)
    d.line([c[0]-r, c[1]+r, c[0]+r, c[1]-r], fill=col, width=5)

def ball(d, c, r=12):
    d.ellipse([c[0]-r, c[1]-r, c[0]+r, c[1]+r], fill=(232, 230, 223, 255), outline=INK, width=3)
    d.regular_polygon((c[0], c[1], r*0.45), 5, fill=INK)

def header(title, sub, art, path):
    SS = 2
    im = Image.new("RGBA", (W*SS, H*SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    def S(v): return v*SS
    # draw at SSx scale by working in scaled coordinates
    motif_s = lambda x, y: None
    big = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(big)
    motif(bd, 8, 26)
    t = condensed_text(title.replace(" ", "  "), 92, INK, squeeze=0.74)
    big.alpha_composite(t, (118, 22))
    spaced(bd, (120, 100), sub, 20, DIM, 4.0)
    art(bd, big)
    big.save(path)
    print(path, big.size)

def art_match(d, im):
    x0 = 1150
    # chalk play: two passes and a shot
    o = [(x0, 95), (x0+110, 45), (x0+230, 92)]
    x = [(x0+60, 70), (x0+175, 110), (x0+300, 60)]
    for c in o: player_o(d, c, AMBER)
    for c in x: player_x(d, c, CYAN)
    p1 = bezier((o[0][0]+16, o[0][1]-10), (x0+40, 30), (o[1][0]-18, o[1][1]-4))
    dashed_curve(d, p1, INK); arrowhead(d, p1[-6], p1[-1], INK)
    p2 = bezier((o[1][0]+18, o[1][1]+6), (x0+190, 40), (o[2][0]-16, o[2][1]-8))
    dashed_curve(d, p2, INK); arrowhead(d, p2[-6], p2[-1], INK)
    shot = [(o[2][0]+18, o[2][1]-4), (x0+395, 70)]
    d.line(shot, fill=AMBER, width=5); arrowhead(d, shot[0], shot[1], AMBER, 18)
    # goal frame
    d.line([(x0+405, 40), (x0+405, 104)], fill=INK, width=5)
    d.line([(x0+405, 40), (x0+425, 48), (x0+425, 96), (x0+405, 104)], fill=INK, width=3)
    ball(d, (x0+386, 70))

def art_player(d, im):
    x0 = 1120
    # hexagon shot-density cluster getting brighter toward goal
    r = 20
    cols = [(138,148,143,255), (138,148,143,255), (242,169,59,140), (242,169,59,255), (242,169,59,255)]
    cells = [(0,0,0),(1,0,1),(1,1,2),(2,0,2),(2,1,3),(3,0,4),(3,1,3),(4,0,4),(2,-1,1),(3,-1,2)]
    for q, rr, k in cells:
        cx = x0 + q*r*1.75 + (rr % 2)*r*0.875
        cy = 72 + rr*r*1.5
        d.regular_polygon((cx, cy, r), 6, rotation=30, fill=cols[k], outline=(232,230,223,255))
    # finishing line: goals vs xG
    gx = x0 + 230
    d.line([(gx, 112), (gx+170, 112)], fill=INK, width=3)
    d.line([(gx, 112), (gx, 30)], fill=INK, width=3)
    dashed_curve(d, [(gx, 112), (gx+160, 36)], DIM)
    for px, py, c in ((gx+40, 92, DIM), (gx+75, 80, DIM), (gx+105, 55, AMBER), (gx+135, 70, DIM)):
        d.ellipse([px-8, py-8, px+8, py+8], fill=c)

os.makedirs(OUT, exist_ok=True)
header("MATCH LAB", "EURO 2024 & COPA AMÉRICA 2024 · ONE MATCH AT A TIME", art_match, os.path.join(OUT, "header_match.png"))
header("PLAYER LAB", "EURO 2024 & COPA AMÉRICA 2024 · ONE PLAYER AT A TIME", art_player, os.path.join(OUT, "header_player.png"))
