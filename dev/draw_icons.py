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

def drawing():   # SR Drawing: four-view drawing exported to PDF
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

def sheet_editor():   # SR Sheet: build the sheet outside Fusion and open the editor
    im = Image.new('RGBA', (S, S)); d = ImageDraw.Draw(im)
    sheet(d, (40, 24, 430, 488))
    # title block bottom-right
    d.rectangle((210, 360, 410, 468), fill=LGRAY, outline=INK, width=12)
    d.line((210, 414, 410, 414), fill=INK, width=10); d.line((300, 360, 300, 468), fill=INK, width=10)
    # balloons / parts list style circles + leader
    d.ellipse((80, 70, 170, 160), outline=BLUE, width=16)
    d.text((125, 116), '1', font=font(64), fill=BLUE, anchor='mm')
    d.line((165, 150, 240, 230), fill=BLUE, width=12)
    d.rectangle((90, 210, 250, 320), outline=INK, width=16)
    # pencil across lower-right corner
    pen = [(300, 300), (460, 140), (500, 180), (340, 340)]
    d.polygon(pen, fill=ORANGE, outline=INK, width=12)
    d.polygon([(300, 300), (340, 340), (276, 364)], fill=(245, 215, 170, 255), outline=INK, width=12)
    d.polygon([(460, 140), (500, 180), (512, 168), (472, 128)], fill=(235, 120, 140, 255))
    return im

def part_numbers():   # Get part numbers: take vault part numbers into blank components
    im = Image.new('RGBA', (S, S)); d = ImageDraw.Draw(im)
    tag = [(60, 140), (170, 40), (470, 40), (470, 340), (170, 340)]
    tag = [(40, 256), (150, 120), (480, 120), (480, 392), (150, 392)]
    d.polygon(tag, fill=BLUE, outline=INK, width=20)
    d.ellipse((112, 228, 168, 284), fill=WHITE, outline=INK, width=10)
    d.text((330, 258), '#', font=font(260), fill=WHITE, anchor='mm')
    return im

def make_drawing():   # Make drawing: pre-flight check, export STEP + bom.json + hand-over record
    im = Image.new('RGBA', (S, S)); d = ImageDraw.Draw(im)
    # file pages behind
    d.rounded_rectangle((210, 40, 470, 360), radius=14, fill=PAPER, outline=INK, width=16)
    for y in (100, 150, 200, 250):
        d.line((250, y, 430, y), fill=GRAY, width=14)
    iso_cube(d, 175, 280, 140, w=16)
    d.ellipse((300, 300, 492, 492), fill=GREEN, outline=INK, width=16)
    d.line([(345, 400), (385, 440), (450, 352)], fill=WHITE, width=32, joint='curve')
    return im

def save_vault():   # Save to vault: build the package and upload it to the vault
    im = Image.new('RGBA', (S, S)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((50, 170, 462, 490), radius=30, fill=(90, 100, 115, 255), outline=INK, width=18)
    d.rounded_rectangle((90, 210, 422, 450), radius=16, fill=(140, 150, 165, 255), outline=INK, width=12)
    d.ellipse((196, 270, 316, 390), fill=LGRAY, outline=INK, width=14)
    for a in range(0, 360, 60):
        x = 256 + 44 * math.cos(math.radians(a)); y = 330 + 44 * math.sin(math.radians(a))
        d.line((256, 330, x, y), fill=INK, width=10)
    d.rectangle((22, 230, 50, 290), fill=INK); d.rectangle((22, 370, 50, 430), fill=INK)
    # green arrow down into the vault
    d.polygon([(206, 10), (306, 10), (306, 90), (366, 90), (256, 190), (146, 90), (206, 90)],
              fill=GREEN, outline=INK, width=14)
    return im

ICONS = {'drawing': drawing, 'sheet': sheet_editor, 'part_numbers': part_numbers,
         'make_drawing': make_drawing, 'save_vault': save_vault}
SIZES = {'16x16.png': 16, '16x16@2x.png': 32, '32x32.png': 32, '32x32@2x.png': 64, '64x64.png': 64}

def write(root):
    for name, fn in ICONS.items():
        big = fn()
        folder = os.path.join(root, name); os.makedirs(folder, exist_ok=True)
        for fname, px in SIZES.items():
            big.resize((px, px), Image.LANCZOS).save(os.path.join(folder, fname))

if __name__ == '__main__':
    write(sys.argv[1])
