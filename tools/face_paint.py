"""The Ghostz face print (0.3.0): the flat artwork that is laid on the 3D box by tools/render_pedal.py.

    python tools/face_paint.py            writes tools/chassis/face.png (the colour) and face_ink.png (1 = printed)

After the real through-zero flanger's face drawing (briefs/Ghostz-ref, never shipped): matte black, white grotesque
labels, the thin sky-blue outline box round WIDTH / SHIFT and the two wave toggles, a high-contrast display wordmark,
spaced blue subtitle, jack labels up the sides. Ours: "Ghost Shape", GHOSTZ drawn stroke by stroke and printed twice
(the second tape machine, a hair behind), the two lines that cross once (the through-zero pinch) and the Greasy.wtf
mark where the maker's sits. No maker name, logo or product name. All drawn from code with fixed seeds.
MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402
import gc_mark  # noqa: E402

K = 4                                                # texture pixels per face unit
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")
OUT = os.path.join(HERE, "chassis")

BODY = (25, 24, 27)            # the powder coat: render_pedal.py uses the same colour on the walls
INK = (240, 240, 242)
BLUE = (110, 200, 230)         # shape box, title, subtitle, mark
WORD = (244, 246, 250)
WINDOW = (7, 7, 9)


def font(size, path=FONT_SEMI):
    return ImageFont.truetype(path, int(round(size * K)))


def mont(size, weight):
    f = font(size, FONT_MONT)
    f.set_variation_by_name(weight)
    return f


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Letter-spaced text; xy and track in face units."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * K * (len(text) - 1)
    x = xy[0] * K
    x = x - total / 2 if anchor[0] == "m" else (x - total if anchor[0] == "r" else x)
    asc, desc = fnt.getmetrics()
    y = xy[1] * K - (asc + desc) / 2 + desc * 0.35
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track * K
    return total / K


def sc(*v):
    return [a * K for a in v]


# ------------------------------------------------------------------------------------------------------------------
# The wordmark: display capitals in the real one's manner (one heavy stroke per letter, hairlines for the rest),
# drawn here stroke by stroke. Units are cap heights; every letter is our own construction.
# ------------------------------------------------------------------------------------------------------------------
WM_THICK = 0.112     # the heavy stroke
WM_HAIR = 0.042      # the hairline (about 2 px on screen, so it survives the render and the MPC screen)
WM_GAP = 0.17        # space between letters


def _hair(d, pts, w):
    d.line(pts, fill=255, width=max(1, int(round(w))), joint="curve")
    for x, y in (pts[0], pts[-1]):
        d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=255)


def _arc(cx, cy, r, a0, a1, n=96):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * k / n)))
            for k in range(n + 1)]


def _glyph(d, ch, x, y, h):
    """Draw one capital at (x, y) (top left), cap height h. Returns its advance width."""
    t, hr = WM_THICK * h, WM_HAIR * h
    if ch == "G":                      # a hairline bowl, a heavy spur with a hairline bar
        r = h / 2 - hr / 2
        cx, cy = x + h / 2, y + h / 2
        _hair(d, _arc(cx, cy, r, 38, 318), hr)
        sx = cx + r * math.cos(math.radians(38))
        d.rectangle([sx - t / 2, cy, sx + t / 2, cy + r * math.sin(math.radians(38)) + hr], fill=255)
        _hair(d, [(cx + h * 0.10, cy), (sx, cy)], hr)
        return sx + t / 2 - x
    if ch == "H":                      # heavy left stem, hairline right stem and bar
        w = 0.60 * h
        d.rectangle([x, y, x + t, y + h], fill=255)
        _hair(d, [(x + w - hr / 2, y + hr / 2), (x + w - hr / 2, y + h - hr / 2)], hr)
        _hair(d, [(x + t, y + h * 0.5), (x + w - hr / 2, y + h * 0.5)], hr)
        return w
    if ch == "O":                      # a hairline ring
        r = h / 2 - hr / 2
        _hair(d, _arc(x + h / 2, y + h / 2, r, 0, 360, 160), hr)
        return h
    if ch == "S":                      # two hairline bowls, the spine between them swells to the heavy stroke
        r = 0.235 * h
        cx = x + r + hr / 2
        cu, cl = (cx, y + r + hr / 2), (cx, y + h - r - hr / 2)
        dist = cl[1] - cu[1]
        ny = 2 * r / dist
        nx = math.sqrt(max(0.0, 1 - ny * ny))
        au = math.degrees(math.atan2(ny, -nx))                 # where the spine leaves the upper bowl
        pts = _arc(cu[0], cu[1], r, -28, au - 360, 120)
        pts += _arc(cl[0], cl[1], r, au - 180, 152, 120)
        seg = [math.hypot(pts[k + 1][0] - pts[k][0], pts[k + 1][1] - pts[k][1]) for k in range(len(pts) - 1)]
        total, run = sum(seg), 0.0
        for k in range(len(pts) - 1):
            n = max(1, int(seg[k] / 1.0))
            for j in range(n):
                u = (run + seg[k] * j / n) / total
                wd = hr + (t - hr) * math.exp(-((u - 0.5) / 0.115) ** 2)
                px = pts[k][0] + (pts[k + 1][0] - pts[k][0]) * j / n
                py = pts[k][1] + (pts[k + 1][1] - pts[k][1]) * j / n
                d.ellipse([px - wd / 2, py - wd / 2, px + wd / 2, py + wd / 2], fill=255)
            run += seg[k]
        return 2 * r + hr
    if ch == "T":                      # hairline bar, heavy stem
        w = 0.70 * h
        _hair(d, [(x + hr / 2, y + hr / 2), (x + w - hr / 2, y + hr / 2)], hr)
        d.rectangle([x + w / 2 - t / 2, y, x + w / 2 + t / 2, y + h], fill=255)
        return w
    if ch == "Z":                      # hairline bars, heavy diagonal
        w = 0.66 * h
        _hair(d, [(x + hr / 2, y + hr / 2), (x + w - hr / 2, y + hr / 2)], hr)
        _hair(d, [(x + hr / 2, y + h - hr / 2), (x + w - hr / 2, y + h - hr / 2)], hr)
        d.polygon([(x + w - t * 1.25, y), (x + w, y), (x + t * 1.25, y + h), (x, y + h)], fill=255)
        return w
    raise ValueError(ch)


def wordmark_mask(word, cap_px):
    """L mask of the word, cap height cap_px pixels."""
    h = cap_px
    pad = int(h * 0.1)
    m = Image.new("L", (int(h * (len(word) * 1.2 + 1)), int(h) + 2 * pad), 0)
    d = ImageDraw.Draw(m)
    x = pad
    for ch in word:
        x += _glyph(d, ch, x, pad, h) + WM_GAP * h
    return m.crop(m.getbbox())


def rotated(text, fnt, fill, track, ccw):
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    total = int(sum(tmp.textlength(c, font=fnt) for c in text) + track * K * (len(text) - 1)) + 4 * K
    asc, desc = fnt.getmetrics()
    im = Image.new("RGBA", (total, asc + desc + 4 * K), (0, 0, 0, 0))
    tracked(ImageDraw.Draw(im), (total / K / 2, (asc + desc + 4 * K) / K / 2), text, fnt, fill, track)
    return im.rotate(90 if ccw else -90, expand=True, resample=Image.BICUBIC)


def wave_icon(d, cx, cy, w, h, kind, rising, col, width):
    """Half a wave cycle: a sine S-curve, a ramp or a step, rising (shape A) or falling (shape B)."""
    pts = []
    for k in range(41):
        u = k / 40
        v = u if kind == "tri" else (1 - math.cos(math.pi * u)) / 2
        if not rising:
            v = 1 - v
        pts.append((cx - w / 2 + w * u, cy + h / 2 - h * v))
    if kind == "square":
        y0, y1 = (cy + h / 2, cy - h / 2) if rising else (cy - h / 2, cy + h / 2)
        pts = [(cx - w / 2, y0), (cx, y0), (cx, y1), (cx + w / 2, y1)]
    d.line([(x * K, y * K) for x, y in pts], fill=col, width=max(1, int(width * K)), joint="curve")


def paint():
    W_, H_ = G.FW * K, G.FH * K
    rng = np.random.default_rng(1911)
    base = np.zeros((H_, W_, 3), np.float32) + np.array(BODY, np.float32)
    base += rng.normal(0, 1.4, (H_, W_)).astype(np.float32)[..., None]
    im = Image.fromarray(np.clip(base + 0.5, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    ink = Image.new("RGBA", im.size, (0, 0, 0, 0))              # everything printed (its alpha lights the ink)
    d = ImageDraw.Draw(ink)

    lab = font(18)
    names = (("MIX (RAMP)", "RATE"), ("ZERO", "WIDTH"), ("REGEN", "SHIFT"))
    for cx, rows in zip(G.COLS, names):
        for name, y in zip(rows, G.NAME_Y):
            tracked(d, (cx, y), name, lab, INK + (255,), 1.6)

    # the shape box; its title is one line across it, split where the two Q-Link columns share their edge
    d.rounded_rectangle(sc(*G.BOX), radius=12 * K, outline=BLUE + (255,), width=int(2.2 * K))
    tf = mont(19, "ExtraBold")
    mid = (G.COLS[1] + G.COLS[2]) / 2
    tracked(d, (mid - 5, G.TITLE_Y), "Ghost", tf, BLUE + (255,), 0.4, "rm")
    tracked(d, (mid + 5, G.TITLE_Y), "Shape", tf, BLUE + (255,), 0.4, "lm")

    # toggle legends
    f1, f2 = font(17), font(15)
    tracked(d, (G.COLS[0], G.LEGEND_Y + 7), "1  2  4", f1, INK + (255,), 1.0)
    tracked(d, (G.COLS[0], G.LEGEND_Y + 23), "(3  6  8)", f2, INK + (255,), 1.0)
    for cx, rising in ((G.COLS[1], True), (G.COLS[2], False)):
        kinds = ("sine", "tri", "square") if rising else ("square", "tri", "sine")
        iy = G.LEGEND_Y + 14
        for k, kind in enumerate(kinds):
            x = cx + (k - 1) * 30
            wave_icon(d, x, iy, 14, 13, kind, rising, INK + (255,), 1.9)
            if k < 2:
                d.line(sc(x + 10, iy, x + 20, iy), fill=INK + (255,), width=int(1.7 * K))

    # jack labels up the sides
    jf = font(15)
    for txt, x, y, ccw in (("TAP/MIDI", 14, G.JACK_V[0], True), ("OUT", 14, G.JACK_V[1], True),
                           ("EXP/CV", G.FW - 14, G.JACK_V[0], False), ("IN", G.FW - 14, G.JACK_V[1], False)):
        t = rotated(txt, jf, INK + (255,), 1.0, ccw)
        ink.alpha_composite(t, (int(x * K - t.width / 2), int(y * K - t.height / 2)))
    d = ImageDraw.Draw(ink)

    # the wordmark, printed twice: the second tape machine is a hair behind (a fainter cyan ghost, down and right)
    wm = wordmark_mask("GHOSTZ", G.CAP_H * K)
    wx, wy = int(G.FW * K / 2 - wm.width / 2), int(G.WORD_Y * K - wm.height / 2)
    ghost = Image.new("RGBA", wm.size, BLUE + (0,))
    ghost.putalpha(wm.point(lambda v: v * 150 // 255))
    ink.alpha_composite(ghost, (wx + int(3.5 * K), wy + int(3.5 * K)))
    white = Image.new("RGBA", wm.size, WORD + (0,))
    white.putalpha(wm)
    ink.alpha_composite(white, (wx, wy))
    d = ImageDraw.Draw(ink)
    tracked(d, (G.FW / 2 + 2, G.SUB_Y), "THROUGH-ZERO FLANGER", mont(15, "SemiBold"), BLUE + (255,), 5.0)

    cf = font(17)
    tracked(d, (G.COLS[0], G.FS_LABEL_Y), "TAP", cf, INK + (255,), 2)
    tracked(d, (G.COLS[2], G.FS_LABEL_Y), "BYPASS", cf, INK + (255,), 2)

    # our mark where the maker's sits, over the line that shows the through-zero pinch (two thin lines that cross once)
    cx = G.COLS[1]
    for sgn in (1, -1):
        d.line(sc(cx - G.LINE_HALF, G.LINE_Y - sgn * 4.5, cx + G.LINE_HALF, G.LINE_Y + sgn * 4.5),
               fill=BLUE + (255,), width=int(1.6 * K))
        for sx in (-1, 1):
            ex, ey = cx + sx * G.LINE_HALF, G.LINE_Y + sgn * sx * 4.5
            d.ellipse(sc(ex - 3, ey - 3, ex + 3, ey + 3), fill=BLUE + (255,))
    mk = gc_mark.mask(G.MARK_W * K)
    stamp = Image.new("RGBA", mk.size, BLUE + (0,))
    stamp.putalpha(mk)
    ink.alpha_composite(stamp, (int(cx * K - mk.width / 2), int(G.MARK_Y * K - mk.height / 2)))

    # value windows: a small engraved slot under each knob, lit lip at the bottom
    d = ImageDraw.Draw(im)
    for cx in G.COLS:
        for y in G.VAL_Y:
            box = sc(cx - G.VAL_W / 2, y - G.VAL_H / 2, cx + G.VAL_W / 2, y + G.VAL_H / 2)
            d.rounded_rectangle([box[0], box[1] + 1.4 * K, box[2], box[3] + 1.4 * K], radius=9 * K, fill=(70, 68, 78, 255))
            d.rounded_rectangle(box, radius=9 * K, fill=WINDOW + (255,))
    di = ImageDraw.Draw(ink)                                   # a fine rim round each window
    for cx in G.COLS:
        for y in G.VAL_Y:
            di.rounded_rectangle(sc(cx - G.VAL_W / 2, y - G.VAL_H / 2, cx + G.VAL_W / 2, y + G.VAL_H / 2), radius=9 * K,
                                 outline=(120, 112, 140, 150), width=int(1.3 * K))
    im.alpha_composite(ink)
    return im.convert("RGB"), ink.getchannel("A")


def main():
    os.makedirs(OUT, exist_ok=True)
    face, mask = paint()
    face.save(os.path.join(OUT, "face.png"), optimize=True)
    mask.save(os.path.join(OUT, "face_ink.png"), optimize=True)
    print("face.png %dx%d" % face.size)


if __name__ == "__main__":
    main()
