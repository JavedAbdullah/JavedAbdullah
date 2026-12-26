"""Render a cut-out portrait as colored ASCII mapped on a rotating cylinder, saved as a looping GIF.

Usage: python ascii_spin.py cutout.png out.gif [preview_dir]
"""
import math
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

SRC, OUT = sys.argv[1], sys.argv[2]
PREVIEW = sys.argv[3] if len(sys.argv) > 3 else None

COLS = 112
FONT_SIZE = 10
FONT = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", FONT_SIZE)
BOLD = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", FONT_SIZE, index=1)
CW = FONT.getlength("M")
CH = int(FONT_SIZE * 1.18)

BG = (13, 17, 23)          # GitHub dark canvas
BAR = (22, 27, 34)
BORDER = (48, 54, 61)
DIM = (125, 133, 144)
ACCENT = (88, 166, 255)
GREEN = (63, 185, 80)
HOLO = (57, 208, 216)

RAMP = " .:-=+*#%@"
RAMP = " .,:;i1tfLCG08@"

# ---------- texture ----------
img = Image.open(SRC).convert("RGBA")
# head + shoulders crop
img = img.crop((115, 118, 445, 478))
rgb_only = img.convert("RGB").filter(ImageFilter.UnsharpMask(radius=2, percent=160, threshold=2))
rgb_only = ImageEnhance.Color(rgb_only).enhance(1.25)
rgb_only.putalpha(img.split()[3])
img = rgb_only
w, h = img.size
ROWS = int(round(COLS * (h / w) * (CW / CH)))
tex = np.asarray(img.resize((COLS * 4, ROWS * 2), Image.LANCZOS)).astype(np.float32) / 255.0
TH, TW = tex.shape[:2]
rgb, alpha = tex[..., :3], tex[..., 3]
lum = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
# equalize luminance over the subject only, so the dark suit and hair still get glyphs
mask = alpha > 0.5
vals = np.sort(lum[mask])
eq = np.searchsorted(vals, lum) / len(vals)
eq = np.clip(eq, 0, 1)

rng = random.Random(7)
BIN = [[rng.choice("01") for _ in range(COLS)] for _ in range(ROWS)]


def sample(u, v):
    x = min(TW - 1, max(0, int(u * TW)))
    y = min(TH - 1, max(0, int(v * TH)))
    return x, y


D = 3.2  # camera distance, in half-widths


def frame_cells(theta):
    """Card flip around the vertical axis with perspective. Front: colored ASCII photo. Back: binary hologram."""
    ct, st = math.cos(theta), math.sin(theta)
    front = ct >= 0
    rows = [[(" ", BG)] * COLS for _ in range(ROWS)]
    for c in range(COLS):
        sx = (c + 0.5) / COLS * 2 - 1
        den = D * ct - sx * st
        if abs(den) < 1e-4:
            continue
        x = sx * D / den                      # point on the card, in [-1, 1]
        if x < -1 or x > 1:
            continue
        z = x * st
        scale = D / (D + z)                   # perspective scale for this column
        u = (x + 1) / 2
        if not front:
            u = 1 - u
        facing = abs(ct)
        for r in range(ROWS):
            sv = (r + 0.5) / ROWS
            v = (sv - 0.5) / scale + 0.5
            if v < 0 or v > 1:
                continue
            tx, ty = sample(u, v)
            if alpha[ty, tx] < 0.5:
                continue
            e = eq[ty, tx]
            if front:
                ch = RAMP[min(len(RAMP) - 1, int(e * (len(RAMP) - 1) + 0.5))]
                if ch == " ":
                    ch = "."
                col = rgb[ty, tx]
                lifted = 0.07 + 0.93 * np.power(col, 0.8)
                shade = 0.6 + 0.4 * facing
                rows[r][c] = (ch, tuple(int(255 * min(1, k * shade)) for k in lifted))
            else:
                shade = 0.45 + 0.55 * facing
                k = 0.45 + 0.55 * e
                rows[r][c] = (BIN[r][c], tuple(int(q * shade * k) for q in HOLO))
    return rows


# ---------- window chrome ----------
PAD = 22
TOP = 40
PROMPT_H = CH * 2 + 10
W = int(COLS * CW) + PAD * 2
H = TOP + PROMPT_H + ROWS * CH + PAD + CH + 8


def chrome(draw, cursor_on, status):
    draw.rounded_rectangle((0, 0, W - 1, H - 1), radius=12, fill=BG, outline=BORDER)
    draw.rounded_rectangle((1, 1, W - 2, TOP), radius=11, fill=BAR)
    draw.rectangle((1, TOP - 12, W - 2, TOP), fill=BAR)
    draw.line((1, TOP, W - 2, TOP), fill=BORDER)
    for i, col in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        cx = 22 + i * 20
        draw.ellipse((cx - 6, TOP // 2 - 6, cx + 6, TOP // 2 + 6), fill=col)
    title = "abdullah@dev: ~/whoami"
    draw.text(((W - FONT.getlength(title)) / 2, TOP // 2 - FONT_SIZE // 2 - 1), title, font=FONT, fill=DIM)
    y = TOP + 12
    x = PAD
    for txt, col, f in [("➜ ", GREEN, BOLD), ("~ ", ACCENT, BOLD), ("./render --self --mode=ascii --spin=360", (230, 237, 243), FONT)]:
        draw.text((x, y), txt, font=f, fill=col)
        x += f.getlength(txt)
    if cursor_on:
        draw.rectangle((x + 2, y + 1, x + 2 + CW, y + FONT_SIZE + 2), fill=(230, 237, 243))
    # status line at bottom
    sy = H - PAD - CH + 4
    draw.text((PAD, sy), status, font=FONT, fill=DIM)


def render(theta, cursor_on, status, glitch_rows=()):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    chrome(d, cursor_on, status)
    cells = frame_cells(theta)
    y0 = TOP + PROMPT_H
    for r, row in enumerate(cells):
        off = glitch_rows[r] if r in glitch_rows else 0
        y = y0 + r * CH
        for c, (ch, col) in enumerate(row):
            if ch != " ":
                d.text((PAD + c * CW + off, y), ch, font=FONT, fill=col)
    return im


def ease(t):
    return 0.5 - 0.5 * math.cos(math.pi * t)


frames, durations = [], []

# 1) hold facing front, cursor blinking
for i in range(6):
    frames.append(render(0.0, i % 2 == 0, "● rendering 1 subject · 112 cols · ready"))
    durations.append(550)

# 2) small glitch before the spin
g = {r: rng.choice([-9, -5, 5, 9]) for r in rng.sample(range(ROWS), 6)}
frames.append(render(0.0, False, "● warping…", g)); durations.append(70)
frames.append(render(0.0, False, "● warping…")); durations.append(90)

# 3) full 360 spin with ease in/out
N = 44
for i in range(1, N + 1):
    t = ease(i / N)
    theta = 2 * math.pi * t
    deg = int(round(math.degrees(theta))) % 360
    frames.append(render(theta, False, f"● rotating · {deg:>3}°"))
    durations.append(55)

# 4) settle
frames.append(render(0.0, True, "● rendering 1 subject · 112 cols · ready")); durations.append(900)

# palette shared across frames keeps colors stable and the file small
pal_src = Image.new("RGB", (W, H * 3))
for k, idx in enumerate([0, N // 4 + 6, N // 2 + 6]):
    pal_src.paste(frames[idx], (0, H * k))
pal = pal_src.quantize(colors=128, method=Image.MEDIANCUT)
q = [f.quantize(palette=pal, dither=Image.NONE) for f in frames]
q[0].save(OUT, save_all=True, append_images=q[1:], duration=durations, loop=0, optimize=True, disposal=1)

if PREVIEW:
    for idx in [0, 6 + N // 4, 6 + N // 2, 6 + 3 * N // 4]:
        frames[idx].save(f"{PREVIEW}/frame_{idx:02d}.png")
print("size", W, H, "rows", ROWS, "frames", len(frames))
