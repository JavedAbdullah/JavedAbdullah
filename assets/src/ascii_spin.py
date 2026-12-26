"""Render a cut-out portrait as monochrome ASCII on a card that flips 360 degrees, saved as a looping GIF.

Front: the photo as luminance-equalized glyphs. Back: the mirrored silhouette as a binary hologram.

Usage: python ascii_spin.py cutout.png out.gif --theme dark|light
"""
import argparse
import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ap = argparse.ArgumentParser()
ap.add_argument("src")
ap.add_argument("out")
ap.add_argument("--theme", choices=["dark", "light"], default="dark")
ap.add_argument("--cols", type=int, default=124)
ap.add_argument("--font-size", type=int, default=9)
args = ap.parse_args()

DARK = args.theme == "dark"
BG = (13, 17, 23) if DARK else (255, 255, 255)  # GitHub canvas colors
COLS = args.cols
FONT = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", args.font_size)
CW = FONT.getlength("M")
CH = int(args.font_size * 1.18)
RAMP = " .,:;i1tfLCG08@"
D = 3.2  # camera distance, in card half-widths

# ---------- texture ----------
img = Image.open(args.src).convert("RGBA").crop((115, 118, 445, 478))
alpha_ch = img.split()[3]
gray = img.convert("L").filter(ImageFilter.UnsharpMask(radius=2, percent=170, threshold=2))
gray = ImageEnhance.Contrast(gray).enhance(1.15)
w, h = img.size
ROWS = int(round(COLS * (h / w) * (CW / CH)))
lum = np.asarray(gray.resize((COLS * 4, ROWS * 2), Image.LANCZOS)).astype(np.float32) / 255
alpha = np.asarray(alpha_ch.resize((COLS * 4, ROWS * 2), Image.LANCZOS)).astype(np.float32) / 255
TH, TW = lum.shape
# equalize over the subject only, so dark hair and suit still get glyphs
vals = np.sort(lum[alpha > 0.5])
eq = np.clip(np.searchsorted(vals, lum) / len(vals), 0, 1)

rng = random.Random(7)
BIN = [[rng.choice("01") for _ in range(COLS)] for _ in range(ROWS)]


def ink(level):
    """Map 0..1 ink strength to a gray that reads on the theme background."""
    level = max(0.0, min(1.0, level))
    if DARK:
        v = int(40 + 215 * level)
    else:
        v = int(225 - 215 * level)
    return (v, v, v)


def sample(u, v):
    return min(TW - 1, max(0, int(u * TW))), min(TH - 1, max(0, int(v * TH)))


def frame_cells(theta):
    ct, st = math.cos(theta), math.sin(theta)
    front = ct >= 0
    rows = [[None] * COLS for _ in range(ROWS)]
    for c in range(COLS):
        sx = (c + 0.5) / COLS * 2 - 1
        den = D * ct - sx * st
        if abs(den) < 1e-4:
            continue
        x = sx * D / den
        if x < -1 or x > 1:
            continue
        scale = D / (D + x * st)
        u = (x + 1) / 2 if front else (1 - x) / 2
        facing = abs(ct)
        for r in range(ROWS):
            v = ((r + 0.5) / ROWS - 0.5) / scale + 0.5
            if v < 0 or v > 1:
                continue
            tx, ty = sample(u, v)
            if alpha[ty, tx] < 0.5:
                continue
            e = eq[ty, tx]
            if front:
                g = e if DARK else 1 - e  # dense glyphs where the ink is strong
                ch = RAMP[min(len(RAMP) - 1, int(g * (len(RAMP) - 1) + 0.5))]
                rows[r][c] = (ch if ch != " " else ".", ink((0.25 + 0.75 * g) * (0.6 + 0.4 * facing)))
            else:
                rows[r][c] = (BIN[r][c], ink((0.2 + 0.45 * e) * (0.5 + 0.5 * facing)))
    return rows


PAD = 8
W = int(COLS * CW) + PAD * 2
H = ROWS * CH + PAD * 2


def render(theta, glitch=None):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    for r, row in enumerate(frame_cells(theta)):
        off = glitch.get(r, 0) if glitch else 0
        for c, cell in enumerate(row):
            if cell:
                d.text((PAD + c * CW + off, PAD + r * CH), cell[0], font=FONT, fill=cell[1])
    return im


def ease(t):
    return 0.5 - 0.5 * math.cos(math.pi * t)


frames, durations = [render(0.0)], [2600]
g = {r: rng.choice([-8, -4, 4, 8]) for r in rng.sample(range(ROWS), 7)}
frames.append(render(0.0, g)); durations.append(70)
frames.append(render(0.0)); durations.append(90)
N = 46
for i in range(1, N + 1):
    frames.append(render(2 * math.pi * ease(i / N)))
    durations.append(55)
frames.append(render(0.0)); durations.append(600)

pal = Image.new("RGB", (W, H * 2))
pal.paste(frames[0], (0, 0)); pal.paste(frames[3 + N // 2], (0, H))
pal = pal.quantize(colors=64, method=Image.MEDIANCUT)
q = [f.quantize(palette=pal, dither=Image.NONE) for f in frames]
q[0].save(args.out, save_all=True, append_images=q[1:], duration=durations, loop=0, optimize=True, disposal=1)
for k, idx in enumerate([0, 3 + N // 4, 3 + N // 2]):
    frames[idx].save(args.out.replace(".gif", f".preview{k}.png"))
print(args.theme, "size", W, H, "rows", ROWS, "frames", len(frames))
