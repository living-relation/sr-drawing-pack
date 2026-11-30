"""Draw the SR Drawing add-in button icons (SRDrawing/resources/<name>/). Needs Pillow and DejaVu Sans Bold.

Run from the repo root: python dev/draw_icons.py SRDrawing/resources
"""
import math, os, sys
from PIL import Image, ImageDraw, ImageFont
S = 512
INK = (45, 55, 72, 255); WHITE = (255, 255, 255, 255); PAPER = (250, 250, 247, 255)
BLUE = (30, 110, 200, 255); RED = (210, 50, 45, 255); GREEN = (40, 160, 70, 255)
ORANGE = (240, 150, 30, 255); GRAY = (120, 130, 145, 255); LGRAY = (200, 206, 214, 255)
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'

def font(px):
    return ImageFont.truetype(FONT, px)

def sheet(d, box, w=26):
    d.rounded_rectangle(box, radius=18, fill=PAPER, outline=INK, width=w)

def iso_cube(d, cx, cy, r, w=16, top=(120, 170, 225, 255), left=(60, 120, 190, 255), right=(35, 85, 150, 255)):
    c30 = math.cos(math.radians(30)) * r
    t = (cx, cy - r); tl = (cx - c30, cy - r / 2); tr = (cx + c30, cy - r / 2)
    m = (cx, cy); bl = (cx - c30, cy + r / 2); br = (cx + c30, cy + r / 2); b = (cx, cy + r)
    d.polygon([t, tr, m, tl], fill=top, outline=INK, width=w)
    d.polygon([tl, m, b, bl], fill=left, outline=INK, width=w)
    d.polygon([m, tr, br, b], fill=right, outline=INK, width=w)

def drawing():   # SR Drawing: a drawing sheet with views
    im = Image.new('RGBA', (S, S)); d = ImageDraw.Draw(im)
    sheet(d, (40, 24, 472, 488))
    # front / top / right views as simple rectangles, iso cube bottom-right
    d.rectangle((90, 70, 230, 170), outline=INK, width=16)       # top view
    d.rectangle((90, 200, 230, 330), outline=INK, width=16)      # front view
    d.rectangle((262, 200, 352, 330), outline=INK, width=16)     # right view
    iso_cube(d, 395, 120, 62, w=12)
    d.rounded_rectangle((70, 362, 442, 462), radius=14, fill=RED)
    d.text((256, 412), 'PDF', font=font(92), fill=WHITE, anchor='mm')
    return im

ICONS = {'drawing': drawing}   # ADR-072: the add-in has one button
SIZES = {'16x16.png': 16, '16x16@2x.png': 32, '32x32.png': 32, '32x32@2x.png': 64, '64x64.png': 64}

def write(root):
    for name, fn in ICONS.items():
        big = fn()
        folder = os.path.join(root, name); os.makedirs(folder, exist_ok=True)
        for fname, px in SIZES.items():
            big.resize((px, px), Image.LANCZOS).save(os.path.join(folder, fname))

if __name__ == '__main__':
    write(sys.argv[1])
