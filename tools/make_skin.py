#!/usr/bin/env python3
"""Ghostz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

0.3.0: the first screen in 3D. tools/chassis/ holds path-traced plates (tools/render_pedal.py, Blender; this script
never calls it): the pedal (pedal.png, with its shadow), the butcher-block desk (desk.png), the pedal toggles in each
position and the hidden panel's knob, toggle and key. The pedal stands on the left of the desk with its HIDDEN OPTIONS
panel lying beside it. The face print is tools/face_paint.py, positions tools/face_geom.py.

Five tabs (function keys):
  PEDAL   the face. Q-Links in columns, one per strip of the pedal: A MIX / RATE / 1 2 4, B ZERO / WIDTH / SHAPE A,
          C REGEN / SHIFT / SHAPE B, then the footswitch strip TAP / PRESET / BYPASS.
  HIDDEN  the same screen; Q-Links D LEVEL / DAMP / POLARITY, E RAMP / EXPRESSION / EXP, F SPREAD / CLOCK DIV / SYNC.
  DIPS    the back edge as on the pedal: two red banks (ON / OFF and RISE / FALL), labels in white.
  MIDI    expression, clock division, MIDI channel, MPC tempo, preset save and our CC chart.
  BENT    the circuit-bent flanger board (tools/bent_board.py, shared by the family; tools/bent_spec.py).

One layout table drives both the TUI.json and the preview renders, so the previews show exactly the geometry the MPC
gets (text is approximate: the MPC draws value labels in Titillium Web).

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--marker-font <path, mock-ups only>]
"""
import argparse
import json
import math
import os
import random
import shutil
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
SDK = os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", "..")
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402  (registers Ghostz's aubergine mask and sheet-ghost mascot)

import face_geom as G  # noqa: E402
import gc_mark     # noqa: E402  the Greasy.wtf mark
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/ (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Level", "Mix", "Zero", "Regen", "Rate", "Width", "Shift", "Tap Div", "Shape A", "Shape B", "Tap", "Preset",
          "Engage", "Ramp", "Spread", "Damp", "Expression", "Exp Active", "MIDI Clock",
          "Ramp Zero", "Ramp Regen", "Ramp Rate", "Ramp Width", "Ramp Shift", "Bounce", "Polarity", "MoToByp",
          "Dir Zero", "Dir Regen", "Dir Rate", "Dir Width", "Dir Shift", "Tap Ctl", "Tap Div 3", "Sweep",
          "Clock Div", "MIDI Ch", "Save Left", "Save Right",
          "Clock", "Thumb", "Howl", "Drift", "Whine", "DAC", "LFO Cap", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
RF = ["Rise", "Fall"]
CHOICES = {"Tap Div": ["1 / 3", "2 / 6", "4 / 8"], "Shape A": ["Sine", "Tri", "Square"],
           "Shape B": ["Square", "Tri", "Sine"], "Preset": ["Left", "Live", "Right"],
           "MIDI Clock": ["Ignore", "Follow"], "Polarity": ["Negative", "Positive"],
           "Dir Zero": RF, "Dir Regen": RF, "Dir Rate": RF, "Dir Width": RF, "Dir Shift": RF,
           "Tap Ctl": ["Rate", "Ramp"], "Tap Div 3": ["1 2 4", "3 6 8"], "Sweep": ["Bottom", "Top"],
           "Clock Div": ["4 Bars", "2 Bars", "1 Bar", "Half", "Quarter", "Q Trip", "Eighth", "8th Trip", "16th"],
           "LFO Cap": ["Stock", "Slow", "Audio"]}
BOOLS = ["Tap", "Engage", "Exp Active", "Ramp Zero", "Ramp Regen", "Ramp Rate", "Ramp Width", "Ramp Shift", "Bounce",
         "MoToByp", "Save Left", "Save Right", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette, sampled from the reference drawing: near-black enclosure, white print, sky-blue for the shape box
# ------------------------------------------------------------------------------------------------------------------
BODY_HI = (30, 29, 31)
BODY_LO = (21, 20, 22)
INK = (238, 238, 240)          # the white labels
INK_SOFT = (190, 190, 196)
LIME = (110, 200, 230)         # the cyan accent (name kept from the Wobblez code): shape box, titles, subtitle, mark
WORD = (244, 246, 250)         # the wordmark (white)
DARK = (14, 14, 18)
OUT_TOP, OUT_BOT = (27, 26, 30), (16, 15, 18)     # the MIDI page's side panel: the same black, a shade deeper
HID_TOP, HID_BOT = (47, 44, 56), (30, 28, 38)     # the hidden-options panel: graphite with a breath of the knobs' violet
NOTE = (172, 214, 232)         # the small range words round the hidden knobs: the accent, quieter
BG_TOP, BG_BOT = (16, 16, 18), (6, 6, 8)
RED = (226, 38, 43)            # GreasyCratez red
DIP_RED = (198, 40, 46)
DIP_RED_HI = (222, 70, 72)
DIP_RED_LO = (138, 22, 28)
RED_LED = (255, 64, 56)
AMBER_LED = (255, 180, 60)

W, HT = 1280, 628
SS = 4
VALUE_H = 22            # live value text (the SDK's smallest readable size)


def font(path, size):
    return ImageFont.truetype(path, size)


def mont(size, weight="Medium"):
    f = ImageFont.truetype(FONT_MONT, size)
    f.set_variation_by_name(weight)
    return f


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def text_width(text, fnt, track):
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    return sum(tmp.textlength(ch, font=fnt) for ch in text) + track * (len(text) - 1)


def rotated_text(text, fnt, fill, track=1.5, pad=4, ccw=True):
    """Text rotated 90 degrees (ccw: reads bottom to top), as an RGBA image."""
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    widths = [tmp.textlength(ch, font=fnt) for ch in text]
    total = int(sum(widths) + track * (len(text) - 1)) + 2 * pad
    asc, desc = fnt.getmetrics()
    im = Image.new("RGBA", (total, asc + desc + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    tracked(d, (pad, pad), text, fnt, fill, track, anchor="lt")
    return im.rotate(90 if ccw else -90, expand=True, resample=Image.BICUBIC)


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def linear(w, h, c1, c2, angle_deg=90):
    """Linear gradient; angle 90 = top to bottom, 0 = left to right."""
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    p = xx * dx + yy * dy
    t = (p - p.min()) / max(1e-6, p.max() - p.min())
    c1, c2 = np.array(c1, np.float32), np.array(c2, np.float32)
    arr = c1[None, None, :] + (c2 - c1)[None, None, :] * t[..., None]
    return Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8), "RGB")


def circle_mask(size, r, cx=None, cy=None):
    m = Image.new("L", (size, size), 0)
    cx = size / 2 if cx is None else cx
    cy = size / 2 if cy is None else cy
    ImageDraw.Draw(m).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    return m


def glaze(im, shape, box_or_pts, fill, width=0):
    """Composite a translucent ellipse / line / polygon over an RGBA image; returns the new image."""
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    if shape == "ellipse":
        od.ellipse(box_or_pts, fill=fill)
    elif shape == "line":
        od.line(box_or_pts, fill=fill, width=width)
    else:
        od.polygon(box_or_pts, fill=fill)
    return Image.alpha_composite(im, ov)


def hex_points(cx, cy, r, rot=0.0):
    return [(cx + r * math.cos(math.radians(60 * k + rot)), cy + r * math.sin(math.radians(60 * k + rot))) for k in range(6)]

def pill_button(text, on, w, h, colour, text_on=DARK, sub=None):
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=min(h, 22) * SS / 2,
                        fill=rgba(colour) if on else (0, 0, 0, 80), outline=rgba(colour), width=int(SS * 1.6))
    tc = rgba(text_on) if on else rgba(colour)
    if sub:
        tracked(d, (w * SS / 2, h * SS * 0.40), text, mont(int(h * SS * 0.42), "Bold"), tc, track=SS)
        tracked(d, (w * SS / 2, h * SS * 0.76), sub, font(FONT_SEMI, 15 * SS), tc, track=SS * 1.2)
    else:
        tracked(d, (w * SS / 2, h * SS / 2), text, font(FONT_SEMI, int(min(h * 0.46, 19) * SS)), tc, track=SS * 1.2)
    return downsample(big, w, h)

def dip_switch(down, w, h):
    """One slot of a red dip bank, as on the back edge: a dark recess with a white slider (up or down)."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    bw, bh = w * SS, h * SS
    d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=SS * 4, fill=rgba(DIP_RED_LO))
    d.rounded_rectangle([SS * 2, SS * 2, bw - SS * 2, bh - SS * 2], radius=SS * 3, fill=(96, 14, 18, 255))
    sh = int(bh * 0.46)
    y0 = bh - SS * 3 - sh if down else SS * 3
    d.rounded_rectangle([SS * 4, y0 + SS * 2, bw - SS * 4, y0 + sh + SS * 2], radius=SS * 3, fill=(50, 6, 8, 160))
    d.rounded_rectangle([SS * 4, y0, bw - SS * 4, y0 + sh], radius=SS * 3, fill=(246, 244, 242, 255))
    for k in range(3):
        yy = y0 + sh * (0.35 + 0.15 * k)
        d.line([(SS * 8, yy), (bw - SS * 8, yy)], fill=(196, 192, 192, 255), width=SS)
    return downsample(big, w, h)


def enclosure(im, x0, y0, w, h, top, bot, radius=24, grain=True, seed=1):
    """Rounded die-cast box: soft drop shadow, matte powder coat (fine grain), a faint top-left edge light."""
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 4, y0 + 7, x0 + w + 4, y0 + h + 7], radius=radius, fill=(0, 0, 0, 170))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8)))
    body = np.array(linear(w, h, top, bot, 100), np.float32)
    if grain:
        rng = np.random.default_rng(seed)
        n = rng.normal(0, 2.2, (h, w)).astype(np.float32)
        body += n[..., None]
    body_im = Image.fromarray(np.clip(body + 0.5, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    im.paste(body_im, (x0, y0), m)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=radius, outline=(20, 19, 18, 230), width=2)
    hl = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(hl).rounded_rectangle([x0 + 2, y0 + 2, x0 + w - 3, y0 + h - 3], radius=radius - 2, outline=(255, 255, 255, 34), width=2)
    hm = Image.new("L", im.size, 0)
    ImageDraw.Draw(hm).polygon([(x0, y0), (x0 + w * 0.8, y0), (x0, y0 + h * 0.6)], fill=255)
    hl.putalpha(ImageChops.multiply(hl.getchannel("A"), hm.filter(ImageFilter.GaussianBlur(40))))
    im.alpha_composite(hl)
    return m


# ------------------------------------------------------------------------------------------------------------------
# The rendered parts (tools/render_pedal.py, checked in under tools/chassis/) and where they sit on the screen
# ------------------------------------------------------------------------------------------------------------------
CHASSIS = os.path.join(HERE, "chassis")
with open(os.path.join(CHASSIS, "anchors.json"), encoding="utf-8") as _f:
    ANCH = json.load(_f)


def _homography():
    """Face units -> screen pixels on the pedal's top (a plane, so four projected corners fix it)."""
    src = ((0, 0), (G.FW, 0), (G.FW, G.FH), (0, G.FH))
    a, b = [], []
    for (u, v), (x, y) in zip(src, ANCH["face_quad"]):
        a.append([u, v, 1, 0, 0, 0, -u * x, -v * x])
        a.append([0, 0, 0, u, v, 1, -u * y, -v * y])
        b += [x, y]
    return np.append(np.linalg.solve(np.array(a, float), np.array(b, float)), 1.0).reshape(3, 3)


HOMO = _homography()


def scr(u, v):
    p = HOMO @ (u, v, 1.0)
    return float(p[0] / p[2]), float(p[1] / p[2])


def _pedal_right():
    """The pedal's right-most solid pixel on the screen (its side jacks), read off the plate."""
    a = np.asarray(Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA"))[..., 3]
    return int(np.where((a > 200).any(axis=0))[0].max())


MARGIN = 26                     # wood showing round the hidden panel
GAP = 20                        # wood between the pedal and the panel
PX = _pedal_right() + GAP
PY = MARGIN
PW, PH = W - MARGIN - PX, HT - 2 * MARGIN
SPINE_X = PX + 20
_PITCH = (PW - 42) / 3.0
HCOLS = [int(round(PX + 36 + _PITCH * (i + 0.5))) for i in range(3)]
HHALF = min(92, int(_PITCH / 2) - 4)


def row(v):
    """The screen row of face height v, so the hidden panel's rows line up with the pedal's."""
    return int(round(scr(G.FW / 2, v)[1]))


KNOB_S = 92                     # pointer patch of a knob on the pedal
DECK_S = 96                     # the hidden panel's knob picture (96 face units across)
CELL_W = 112
VAL_W, VAL_H = G.VAL_W, G.VAL_H
LEDS = 32
FS = 72
SAVE = 92
DK_Y = (row(G.K1Y), row(G.K2Y))                   # hidden panel knob centres
DN_Y = (row(G.NAME_Y[0]), row(G.NAME_Y[1]))
DV_Y = (row(G.VAL_Y[0]), row(G.VAL_Y[1]))
TITLE_Y = row(G.TITLE_Y)
TOG_Y = row(G.TOG_Y)
DTOG_H = 90                                        # lever cell: the toggle and its legend
DTOG_TOP = TOG_Y - 27
DIV_Y = DTOG_TOP + DTOG_H + 16                     # the dotted rule over the bottom strip
SAVE_Y = DIV_Y + 101
SCOPE = (HCOLS[1] - 112, DIV_Y + 40, HCOLS[1] + 112, PY + PH - 42)


def open_part(name):
    return Image.open(os.path.join(CHASSIS, name)).convert("RGBA")


def clean_render(name):
    """A Blender part on a transparent film: its soft shadow fades out before the frame's edge, so no square shows."""
    im = np.asarray(open_part(name), dtype=np.float32)
    al = im[..., 3:4]
    h, w = al.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ramp = lambda d, k: np.clip(d / k, 0.0, 1.0)  # noqa: E731
    win = ramp(xx, w * 0.10) * ramp(yy, h * 0.10) * ramp(w - 1 - xx, w * 0.12) * ramp(h - 1 - yy, h * 0.14)
    win = (win * win * (3 - 2 * win))[..., None]
    solid = np.clip((al - 150.0) / 80.0, 0.0, 1.0)
    al = np.maximum(al - 6.0, 0.0) * (1.0 - (1.0 - win) * (1.0 - solid))
    return Image.fromarray(np.clip(np.concatenate([im[..., :3], al], axis=2), 0, 255).astype(np.uint8), "RGBA")


# ------------------------------------------------------------------------------------------------------------------
# Live parts
# ------------------------------------------------------------------------------------------------------------------
def pointer_strip(size, c, a, b, down, frames=127, sweep=300.0):
    """The white bar pointer alone, turning in the knob's own perspective. c = the dome's top inside the patch;
    a / b = one ring radius to the right / to the back as screen vectors; down = one ring radius downwards. The bar
    climbs down the dome, runs across the violet ring and over its serrated edge."""
    shape = ANCH["knob_shape"]
    dr = shape["dome_r"]

    def point(r, ang):
        if r <= dr:
            drop = shape["dome_drop"] * (r / dr) ** 2
        elif r <= 0.90:
            drop = shape["edge_drop"]
        else:
            drop = shape["edge_drop"] + (r - 0.90) * 1.3
        u, v = r * math.sin(ang), r * math.cos(ang)
        return ((c[0] + a[0] * u + b[0] * v + down[0] * drop) * SS, (c[1] + a[1] * u + b[1] * v + down[1] * drop) * SS)

    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        ang = math.radians(-sweep / 2 + sweep * fi / (frames - 1))
        im = Image.new("RGBA", (size * SS, size * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        pts = [point(0.12 + (0.97 - 0.12) * k / 24, ang) for k in range(25)]
        for width, col in ((8.2, (28, 8, 44, 235)), (5.2, (250, 250, 250, 255))):
            w_ = int(width * SS)
            d.line(pts, fill=col, width=w_, joint="curve")
            for x, y in (pts[0], pts[-1]):
                d.ellipse([x - w_ / 2, y - w_ / 2, x + w_ / 2, y + w_ / 2], fill=col)
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def face_knob_box(name):
    k = ANCH["knobs"][name]
    return int(round(k["c"][0])) - KNOB_S // 2, int(round(k["c"][1])) - KNOB_S // 2


def face_pointer_strip(name):
    k = ANCH["knobs"][name]
    x0, y0 = face_knob_box(name)
    c = (k["c"][0] - x0, k["c"][1] - y0)
    vec = lambda key: (k[key][0] - k["c"][0], k[key][1] - k["c"][1])  # noqa: E731
    return pointer_strip(KNOB_S, c, vec("ex"), vec("ey"), vec("ez"))


def deck_knob_strip(frames=127):
    """The hidden panel's knob: the rendered violet knob (orthographic, tilted 11 degrees) with the pointer on it."""
    tilt = math.radians(11)
    R = G.KNOB_R
    ztop = (0.215 + 0.050) / G.UNIT
    c = (DECK_S / 2, DECK_S / 2 - ztop * math.sin(tilt))
    body = downsample(clean_render("deck_knob.png"), DECK_S, DECK_S)
    pointers = pointer_strip(DECK_S, c, (R, 0.0), (0.0, -R * math.cos(tilt)), (0.0, R * math.sin(tilt)), frames=frames)
    strip = Image.new("RGBA", (DECK_S, DECK_S * frames), (0, 0, 0, 0))
    for fi in range(frames):
        im = body.copy()
        im.alpha_composite(pointers.crop((0, fi * DECK_S, DECK_S, (fi + 1) * DECK_S)))
        strip.paste(im, (0, fi * DECK_S))
    return strip


def toggle_patch_strip(name):
    """The three rendered positions of a pedal toggle (with its legend), feathered into the plate."""
    x, y, w, h = ANCH["toggles"][name]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    a = np.clip(np.minimum(np.minimum(xx, w - 1 - xx), np.minimum(yy, h - 1 - yy)) / 5.0, 0, 1)
    strip = Image.new("RGBA", (w, h * 3), (0, 0, 0, 0))
    for i in range(3):
        patch = np.asarray(open_part("tog_%s_%d.png" % (name.lower().replace(" ", ""), i)), np.float32).copy()
        if patch.shape[:2] != (h, w):
            sys.exit("make_skin: toggle patch %s is %s, expected %s: re-run tools/render_pedal.py" % (name, patch.shape[:2], (h, w)))
        patch[..., 3] *= a
        strip.paste(Image.fromarray(np.clip(patch + 0.5, 0, 255).astype(np.uint8), "RGBA"), (0, i * h))
    return strip


def deck_lever_strip(legend, w=CELL_W, h=DTOG_H):
    """A hidden-panel toggle cell (off / on = left / right): the rendered mini toggle, its legend under it."""
    words = {"sync": ("FREE", "MPC"), "pol": ("NEG", "POS"), "exp": ("OFF", "ON")}[legend]
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    for fx, word in zip((0.23, 0.77), words):
        tracked(d, (w * SS * fx, 72 * SS), word, font(FONT_SEMI, 17 * SS), rgba(INK), track=1.0 * SS)
    base = downsample(big, w, h)
    strip = Image.new("RGBA", (w, h * 2), (0, 0, 0, 0))
    for fi, src in enumerate((0, 2)):
        im = base.copy()
        tg = downsample(clean_render("deck_tog_%d.png" % src), 66, 66)
        im.alpha_composite(tg, (w // 2 - 33, 27 - 33 + 2))
        strip.paste(im, (0, fi * h))
    return strip


def clear_button(size):
    """The footswitches are in the render: the button over them draws nothing."""
    return Image.new("RGBA", (size, size), (0, 0, 0, 0))


def led_strip(size, colours):
    """The lens over the rendered chrome bezel, one frame per entry (None = dark)."""
    big = size * SS
    c = big / 2
    r = G.LED_R * SS
    strip = Image.new("RGBA", (size, size * len(colours)), (0, 0, 0, 0))
    for fi, col in enumerate(colours):
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        if col:
            glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse([c - r * 1.75, c - r * 1.75, c + r * 1.75, c + r * 1.75], fill=rgba(col, 165))
            im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(r * 0.42)))
        d = ImageDraw.Draw(im)
        d.ellipse([c - r, c - r, c + r, c + r], fill=rgba(col if col else (62, 40, 42)), outline=(24, 10, 12, 255), width=SS)
        if col:
            d.ellipse([c - r * 0.52, c - r * 0.52, c + r * 0.52, c + r * 0.52], fill=rgba(mix(col, (255, 255, 255), 0.55)))
        im = glaze(im, "ellipse", [c - r * 0.55, c - r * 0.68, c - r * 0.02, c - r * 0.26], (255, 255, 255, 165))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def save_button(label, on):
    """The hidden panel's round key (rendered), its word on the cap; lit in the accent while it is pressed."""
    im = downsample(clean_render("deck_key.png"), 100, 100).crop((4, 4, 96, 96))
    if on:
        glow = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([12, 12, 80, 80], outline=rgba(LIME, 255), width=7)
        im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(3)))
    big = Image.new("RGBA", (SAVE * SS, SAVE * SS), (0, 0, 0, 0))
    tracked(ImageDraw.Draw(big), (SAVE * SS / 2, (SAVE / 2 - 2) * SS), label, font(FONT_SEMI, 18 * SS),
            rgba(INK if on else LIME), track=SS * 0.8)
    im.alpha_composite(downsample(big, SAVE, SAVE))
    return im


# The small words round the hidden knobs: what the two ends of the travel do
HID_NAMES = (("LEVEL", "DAMP"), ("RAMP", "EXPRESSION"), ("SPREAD", "CLOCK DIV"))
HID_PARAMS = (("Level", "Damp"), ("Ramp", "Expression"), ("Spread", "Clock Div"))
HID_ENDS = {"LEVEL": ("OFF", "+4 dB"), "DAMP": ("OPEN", "DARK"), "RAMP": ("SLOW", "FAST"), "EXPRESSION": ("HEEL", "TOE"),
            "SPREAD": ("MONO", "WIDE"), "CLOCK DIV": ("4 BAR", "16TH")}
HID_TOGGLES = ("POLARITY", "EXP PEDAL", "MPC SYNC")


def value_window(im, cx, cy):
    """An engraved slot for a live value, lit lip at the bottom."""
    big = Image.new("RGBA", ((VAL_W + 4) * SS, (VAL_H + 4) * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([2 * SS, int(3.4 * SS), (VAL_W + 2) * SS, int((VAL_H + 3.4) * SS)], radius=9 * SS, fill=(255, 255, 255, 46))
    d.rounded_rectangle([2 * SS, 2 * SS, (VAL_W + 2) * SS, (VAL_H + 2) * SS], radius=9 * SS, fill=(9, 9, 12, 255))
    im.alpha_composite(downsample(big, VAL_W + 4, VAL_H + 4), (cx - VAL_W // 2 - 2, cy - VAL_H // 2 - 2))


def panel_sheet(w, h, seed=23):
    """The hidden panel: graphite with a breath of the knobs' violet, a fine grain, a light top-left edge and a shaded
    lip away from the key light (a sheet with some thickness lying on the desk)."""
    body = np.array(linear(w, h, HID_TOP, HID_BOT, 100), np.float32)
    rng = np.random.default_rng(seed)
    body += rng.normal(0, 2.2, (h, w)).astype(np.float32)[..., None]
    im = Image.fromarray(np.clip(body + 0.5, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=18, fill=255)
    lip = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(lip).rounded_rectangle([0, 0, w - 1, h - 1], radius=18, outline=(6, 5, 9, 255), width=3)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    la = np.asarray(lip, np.float32).copy()
    la[..., 3] *= np.clip(np.maximum((xx - (w - 60)) / 60.0, (yy - (h - 60)) / 60.0), 0.0, 1.0) * 0.8
    edge = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(edge)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=18, outline=(255, 255, 255, 62), width=2)
    d.rounded_rectangle([8, 8, w - 9, h - 9], radius=12, outline=rgba(INK, 90), width=1)
    im.alpha_composite(edge)
    im = Image.alpha_composite(im, Image.fromarray(la.astype(np.uint8), "RGBA").filter(ImageFilter.GaussianBlur(0.8)))
    im.putalpha(m)
    return im


def lay_panel(im, pan, x, y):
    """A tight contact shadow and a wider soft one, thrown right and down like the pedal's."""
    a = pan.getchannel("A")
    for dx, dy, blur, alpha in ((2, 3, 2.5, 150), (7, 10, 13, 115)):
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sh.paste((18, 10, 4, alpha), (x + dx, y + dy), a)
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    im.alpha_composite(pan, (x, y))


def hidden_panel(im, lit):
    """The right side: what the pedal keeps out of sight (its dip switch POLARITY, the RAMP time, the expression jack,
    preset saving) and what we added (LEVEL, DAMP, SPREAD, the MPC's clock). Same rows as the face."""
    lay_panel(im, panel_sheet(PW, PH), PX, PY)
    # the spine down the panel's left edge
    sp = rotated_text("HIDDEN OPTIONS", font(FONT_SEMI, 18), rgba(LIME if lit else INK_SOFT), track=4.0, pad=2)
    im.alpha_composite(sp, (int(SPINE_X - sp.width / 2), int(PY + 130 - sp.height / 2)))
    lab = font(FONT_SEMI, 18)
    note = font(FONT_SEMI, 15)
    for col, rows in enumerate(HID_NAMES):
        for r, name in enumerate(rows):
            value_window(im, HCOLS[col], DV_Y[r])
            d = ImageDraw.Draw(im, "RGBA")
            tracked(d, (HCOLS[col], DN_Y[r]), name, lab, rgba(INK), track=1.4 if len(name) > 8 else 1.8)
            lo, hi = HID_ENDS[name]
            # the two ends of the travel, beside the knob's lower corners
            for sgn, word, anc in ((-1, lo, "rm"), (1, hi, "lm")):
                tracked(d, (HCOLS[col] + sgn * (G.KNOB_R - 1), DK_Y[r] + 29), word, note, rgba(NOTE), track=0.6, anchor=anc)
    d = ImageDraw.Draw(im, "RGBA")
    for cx, t in zip(HCOLS, HID_TOGGLES):
        tracked(d, (cx, TITLE_Y), t, lab, rgba(INK), track=1.8)
    # dotted dividers between the columns, and one across, over the bottom strip
    dots = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(dots)
    for dx in ((HCOLS[0] + HCOLS[1]) // 2, (HCOLS[1] + HCOLS[2]) // 2):
        for yy in range(PY + 22, DIV_Y - 8, 9):
            d.ellipse([dx - 1, yy, dx + 1, yy + 2], fill=rgba(INK, 100))
    for xx in range(PX + 38, PX + PW - 18, 9):
        d.ellipse([xx, DIV_Y - 1, xx + 2, DIV_Y + 1], fill=rgba(INK, 100))
    im.alpha_composite(dots)
    d = ImageDraw.Draw(im, "RGBA")
    # the bottom strip: SAVE L and SAVE R (on the pedal: hold both footswitches), the sweep picture between them
    for cx, t in ((HCOLS[0], "LEFT SLOT"), (HCOLS[2], "RIGHT SLOT")):
        tracked(d, (cx, SAVE_Y - SAVE // 2 - 22), t, lab, rgba(INK), track=1.8)
    sx0, sy0, sx1, sy1 = SCOPE
    tracked(d, ((sx0 + sx1) / 2, sy0 - 17), "ONE SWEEP", mont(16, "ExtraBold"), rgba(LIME), track=2.6)
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.rounded_rectangle([sx0 - 4, sy0 - 4, sx1 + 4, sy1 + 4], radius=12, fill=(52, 49, 62, 255))
    sd.line([(sx0 + 6, sy1 + 3), (sx1 - 6, sy1 + 3)], fill=(255, 255, 255, 50), width=1)
    sd.rounded_rectangle([sx0, sy0, sx1, sy1], radius=9, fill=(11, 11, 15, 255), outline=(0, 0, 0, 255), width=2)
    im.alpha_composite(sh)
    grid = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(grid)
    d.rounded_rectangle([sx0 - 1, sy0 - 1, sx1 + 1, sy1 + 1], radius=10, outline=rgba(LIME, 120), width=1)
    for k in range(1, 6):                                             # a faint graticule
        gx = sx0 + (sx1 - sx0) * k / 6
        d.line([(gx, sy0 + 6), (gx, sy1 - 6)], fill=rgba(LIME, 34), width=1)
    for k in range(1, 4):
        gy = sy0 + (sy1 - sy0) * k / 4
        d.line([(sx0 + 6, gy), (sx1 - 6, gy)], fill=rgba(LIME, 34), width=1)
    im.alpha_composite(grid)
    d = ImageDraw.Draw(im, "RGBA")
    # ZERO is a line; the swept delay is ZERO + WIDTH x wave and dips below it: the two crossings are ringed
    zy = sy0 + (sy1 - sy0) * 0.66
    tiny = font(FONT_SEMI, 15)
    for xx in range(sx0 + 52, sx1 - 10, 9):
        d.line([(xx, zy), (xx + 4, zy)], fill=rgba(INK, 210), width=1)
    tracked(d, (sx0 + 10, zy), "ZERO", tiny, rgba(INK), track=1.2, anchor="lm")
    tracked(d, (sx0 + 10, sy0 + 15), "LATER", tiny, rgba(NOTE), track=1.0, anchor="lm")
    tracked(d, (sx0 + 10, sy1 - 15), "EARLIER", tiny, rgba(NOTE), track=1.0, anchor="lm")
    pts = []
    mid, amp = zy - 18, (sy1 - sy0) * 0.33
    gx0, gx1 = sx0 + 74, sx1 - 16
    for k in range(161):
        u = k / 160
        pts.append((gx0 + (gx1 - gx0) * u, mid - amp * math.sin(2 * math.pi * u + math.pi / 2)))
    ghost = Image.new("RGBA", im.size, (0, 0, 0, 0))                                         # the second machine
    ImageDraw.Draw(ghost).line([(x + 4, y + 3) for x, y in pts], fill=rgba(LIME, 150), width=3, joint="curve")
    im.alpha_composite(ghost)
    d = ImageDraw.Draw(im, "RGBA")
    d.line(pts, fill=rgba(WORD), width=3, joint="curve")
    for k in range(1, 161):
        (xa, ya), (xb, yb) = pts[k - 1], pts[k]
        if (ya - zy) * (yb - zy) < 0:
            xc = xa + (xb - xa) * (zy - ya) / (yb - ya)
            d.ellipse([xc - 6, zy - 6, xc + 6, zy + 6], outline=rgba(LIME), width=2)
    # which of these the pedal does not have
    tracked(d, (PX + PW / 2 + 12, PY + PH - 22), "LEVEL  DAMP  SPREAD  CLOCK DIV  MPC SYNC  are ours, not on the pedal",
            font(FONT_MED, 15), rgba(INK_SOFT), track=0.5)


def draw_pedal_tab(hidden_lit):
    """The desk, the hidden panel lying on it, then the pedal plate (so its shadow falls on both)."""
    im = open_part("desk.png")
    if im.size != (W, HT):
        sys.exit("make_skin: tools/chassis/desk.png must be %dx%d" % (W, HT))
    hidden_panel(im, hidden_lit)
    im.alpha_composite(open_part("pedal.png"))
    return im


# --- DIPS: the back edge, as in the photo ---------------------------------------------------------------------------
DIP_W, DIP_H, DIP_PITCH = 48, 96, 56
DIP_Y = 268
# (bank title, params left to right, labels). The left bank is ON / OFF (as on the pedal's back edge), the right RISE / FALL
DIP_BANKS = [
    ("ON / OFF", ["Ramp Zero", "Ramp Regen", "Ramp Rate", "Ramp Width", "Ramp Shift", "Bounce", "Polarity", "MoToByp"],
     ["Zero", "Regen", "Rate", "Width", "Shift", "Bounce", "Polarity", "MoToByp"]),
    ("RISE / FALL", ["Dir Zero", "Dir Regen", "Dir Rate", "Dir Width", "Dir Shift", "Tap Ctl", "Tap Div 3", "Sweep"],
     ["Zero", "Regen", "Rate", "Width", "Shift", "Control", "Division", "Sweep"]),
]
# The slider is UP for "on" / "rise" / R / 3 / T. The Dir switches are 0 = Rise, so their "on" (1 = Fall) image is DOWN.
UP_WHEN_ON = {p for _, ps, _ in DIP_BANKS for p in ps if not p.startswith("Dir ")}
BLOCK_W = 8 * DIP_PITCH + 18
BLOCK_X = [168, 168 + BLOCK_W + 60]


def dip_x(bank, k):
    return BLOCK_X[bank] + 9 + k * DIP_PITCH + (DIP_PITCH - DIP_W) // 2


DIP_NOTES = [
    ("ZERO ... SHIFT", "left bank: on = the knob ramps or follows expression.  Right bank: rise or fall"),
    ("BOUNCE", "On: ramps back and forth.  Off: one ramp, then holds"),
    ("POLARITY", "Up: positive, deep, musical.  Down: negative, hollow, cancels at zero"),
    ("MOTOBYP", "Momentary bypass on the pedal; the touch screen latches"),
    ("CONTROL", "Up (R): taps set the ramp time.  Down (P): taps set RATE"),
    ("DIVISION", "Up (3): 3 / 6 / 8 cycles per tap.  Down (1): 1 / 2 / 4"),
    ("SWEEP", "Up (T): knob .. full.  Down (B): 0 .. knob"),
]


def draw_dips_tab():
    im = Image.new("RGBA", (W, HT), (0, 0, 0, 255))
    im.alpha_composite(linear(W, HT, (24, 23, 26), (9, 9, 11), 90).convert("RGBA"))
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (W / 2, 24), "THE BACK EDGE", mont(18, "ExtraBold"), rgba(LIME), track=2)
    tracked(d, (W / 2, 46), "dip switches as on the pedal (seen from behind)  -  saved with each preset", font(FONT_MED, 15),
            rgba(INK_SOFT), track=0.6)
    lab = font(FONT_SEMI, 18)
    for b, (bank, _, legends) in enumerate(DIP_BANKS):
        bx = BLOCK_X[b]
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle([bx + 4, DIP_Y - 16 + 8, bx + BLOCK_W + 4, DIP_Y + DIP_H + 18 + 8], radius=6, fill=(0, 0, 0, 160))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
        body = linear(BLOCK_W, DIP_H + 34, DIP_RED_HI, DIP_RED, 90).convert("RGBA")
        m = Image.new("L", body.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, body.size[0] - 1, body.size[1] - 1], radius=6, fill=255)
        im.paste(body, (bx, DIP_Y - 16), m)
        d = ImageDraw.Draw(im, "RGBA")
        d.rounded_rectangle([bx, DIP_Y - 16, bx + BLOCK_W - 1, DIP_Y + DIP_H + 17], radius=6, outline=rgba(DIP_RED_LO), width=2)
        for k in range(8):
            x = dip_x(b, k)
            tracked(d, (x + DIP_W / 2, DIP_Y - 7), str(8 - k), font(FONT_SEMI, 13), (255, 220, 214, 220), track=0)
            t = rotated_text(legends[k], lab, rgba(INK), track=1.0)
            im.alpha_composite(t, (int(x + DIP_W / 2 - t.width / 2), DIP_Y - 36 - t.height))
        d = ImageDraw.Draw(im, "RGBA")
        # the bracket over the first five switches (the ones expression or ramp can move), as printed on the back
        p0 = dip_x(b, 0) + DIP_W / 2
        p1 = dip_x(b, 4) + DIP_W / 2
        ytop = DIP_Y - 36 - 76
        d.line([(p0 - 8, ytop), (p1 + 8, ytop)], fill=rgba(INK, 220), width=2)
        for k in range(0, 5):
            xx = dip_x(b, k) + DIP_W / 2
            d.line([(xx, ytop), (xx, ytop + 10)], fill=rgba(INK, 220), width=2)
        # the printed box over the bracket
        ey = ytop - 34
        xm = (p0 + p1) / 2
        d.rounded_rectangle([xm - 138, ey - 15, xm + 138, ey + 15], radius=6, outline=rgba(INK, 220), width=2)
        tracked(d, (xm, ey), "Expression or Ramp Parameters", font(FONT_SEMI, 17), rgba(INK), track=0.8)
        d.line([(xm, ey + 15), (xm, ytop)], fill=rgba(INK, 200), width=2)
        # side box: on / off (left bank, at its left) and rise / fall (right bank, at its right); the first word is the top
        if b == 0:
            sx = bx - 70
            words = ("on", "off")
        else:
            sx = bx + BLOCK_W + 14
            words = ("rise", "fall")
        d.rounded_rectangle([sx, DIP_Y + 2, sx + 56, DIP_Y + DIP_H - 2], radius=6, outline=rgba(INK, 220), width=2)
        tracked(d, (sx + 28, DIP_Y + 26), words[0], font(FONT_SEMI, 18), rgba(INK), track=1)
        tracked(d, (sx + 28, DIP_Y + DIP_H - 26), words[1], font(FONT_SEMI, 18), rgba(INK), track=1)
        tracked(d, (bx + BLOCK_W / 2, DIP_Y + DIP_H + 40), bank, mont(16, "ExtraBold"), rgba(LIME), track=2)
    # the tap legend under the right bank's last three switches: up / down
    for k, (a, b_) in zip((5, 6, 7), (("R", "P"), ("3", "1"), ("T", "B"))):
        xx = dip_x(1, k) + DIP_W / 2
        tracked(d, (xx, DIP_Y + DIP_H + 62), "%s / %s" % (a, b_), font(FONT_SEMI, 15), rgba(INK, 235), track=0.8)
    tracked(d, (dip_x(1, 5) - 38, DIP_Y + DIP_H + 62), "up / down", font(FONT_MED, 15), rgba(INK_SOFT), track=0.5, anchor="rm")
    nf, bf = font(FONT_MED, 15), font(FONT_SEMI, 15)
    y0 = DIP_Y + DIP_H + 92
    for i, (k, txt) in enumerate(DIP_NOTES):
        col, row = i // 4, i % 4
        x = 24 + col * 628
        y = y0 + row * 22
        d.text((x, y), k, font=bf, fill=rgba(LIME))
        d.text((x + 126, y), txt, font=nf, fill=rgba(INK, 235))
    return im


# --- MIDI -----------------------------------------------------------------------------------------------------------
MIDI_ROW_Y = 150
MIDI_X = [150, 380, 610]
MIDI_VAL_Y = MIDI_ROW_Y + 70


def draw_midi_tab():
    im = Image.new("RGBA", (W, HT), (0, 0, 0, 255))
    im.alpha_composite(linear(W, HT, BG_TOP, BG_BOT, 90).convert("RGBA"))
    enclosure(im, 10, 6, 740, HT - 12, BODY_HI, BODY_LO, radius=22, seed=5)
    enclosure(im, 768, 6, 502, HT - 12, OUT_TOP, OUT_BOT, radius=18, seed=6)
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (380, 32), "MIDI  &  TEMPO", mont(19, "ExtraBold"), rgba(LIME), track=2)
    lab = font(FONT_SEMI, 17)
    for x, n in zip(MIDI_X, ("EXPRESSION", "CLOCK DIV", "MIDI CH")):
        tracked(d, (x, MIDI_ROW_Y + 46), n, lab, rgba(INK), track=1.4)
    d.rounded_rectangle([40, 76, 720, 268], radius=10, outline=rgba(LIME, 200), width=2)
    cap = font(FONT_SEMI, 17)
    for (x, y, t) in ((150, 300, "MPC TEMPO (SYNC)"), (150, 400, "EXPRESSION PEDAL"), (520, 300, "SAVE PRESET SLOT")):
        tracked(d, (x, y), t, cap, rgba(INK), track=1.6)
    gc_mark.stamp(im, 590 - 62, 418, 124, rgba(LIME))          # the Greasy.wtf mark
    d = ImageDraw.Draw(im, "RGBA")
    tiny = font(FONT_MED, 15)
    notes = ["Follow: RATE locks to the MPC's tempo at CLOCK DIV while the song plays.",
             "Exp On: EXPRESSION moves the knobs whose left-bank dip is on;",
             "with none on, it moves the sweep itself (WIDTH sets how far).",
             "Save stores the current settings in the preset toggle's L or R slot (the toggle recalls them)."]
    for i, t in enumerate(notes):
        d.text((24, 518 + i * 22), t, font=tiny, fill=rgba(INK, 220))
    tracked(d, (1019, 30), "PEDAL CC MAP", mont(18, "ExtraBold"), rgba(LIME), track=2)
    tracked(d, (1019, 52), "our reading, by analogy with the family's charts", font(FONT_MED, 14), rgba(INK_SOFT), track=0.6)
    rows = [("14", "MIX"), ("15", "ZERO"), ("16", "REGEN"), ("17", "RATE"), ("18", "WIDTH"), ("19", "SHIFT"), ("20", "RAMP"),
            ("21", "CLOCK DIV 0-8"), ("51", "MIDI CLOCK 0 / 127"), ("93", "TAP (any value)"), ("100", "EXPRESSION"),
            ("102", "BYPASS 0 / 127"),
            ("--", "no CCs for the toggles"), ("--", "or the dip switches")]
    cf, nf = font(FONT_SEMI, 15), font(FONT_MED, 15)
    for i, (c, n) in enumerate(rows):
        col, row = i // 9, i % 9
        x = 786 + col * 244
        y = 78 + row * 56
        d.rounded_rectangle([x, y, x + 54, y + 26], radius=6, fill=rgba(LIME))
        tracked(d, (x + 27, y + 13), c, cf, rgba(DARK), track=0.5)
        d.text((x + 62, y + 4), n, font=nf, fill=rgba(INK, 230))
    d.text((786, 580), "Unverified: the pedal's manual has no MIDI chart.", font=nf, fill=rgba(INK, 230))
    return im


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
def knob_widget(param, strip, size, cx, cy, vcx, vcy):
    """A knob cell: the pointer patch / knob picture (size x size centred on cx, cy) and the value window under it."""
    x = vcx - CELL_W // 2
    y = cy - size // 2
    return dict(kind="knob", param=param, strip=strip, size=size, x=x, y=y, w=CELL_W, h=vcy + VAL_H // 2 - y,
                knob=(cx - size // 2 - x, 0), value=(vcx - VAL_W // 2 - x, vcy - VAL_H // 2 - y))


def face_widgets():
    """PEDAL / HIDDEN tabs (the same screen)."""
    wg = []
    # the pedal's toggles first: their rendered patches must lie under the knobs' cells
    for p, strip in (("Tap Div", "lev_div.png"), ("Shape A", "lev_shapea.png"), ("Shape B", "lev_shapeb.png"),
                     ("Preset", "lev_preset.png")):
        x, y, w, h = ANCH["toggles"][p]
        wg.append(dict(kind="lever", param=p, x=x, y=y, w=w, h=h, strip=strip, frames=3))
    for col, ps in enumerate((("Mix", "Rate"), ("Zero", "Width"), ("Regen", "Shift"))):
        for r, p in enumerate(ps):
            x0, y0 = face_knob_box(p)
            vx, vy = scr(G.COLS[col], G.VAL_Y[r])
            wg.append(knob_widget(p, "ptr_%s.png" % p.lower(), KNOB_S, x0 + KNOB_S // 2, y0 + KNOB_S // 2,
                                  int(round(vx)), int(round(vy))))
    # LEDs and footswitches (the skin draws the LEDs straight from the parameters)
    for p, strip, frames in (("Tap", "led_red.png", 2), ("Preset", "led_preset.png", 3), ("Engage", "led_red.png", 2)):
        cx, cy = (int(round(v)) for v in ANCH["leds"][p])
        wg.append(dict(kind="led", param=p, x=cx - LEDS // 2, y=cy - LEDS // 2, w=LEDS, h=LEDS, strip=strip, frames=frames))
    for p in ("Tap", "Engage"):
        cx, cy = (int(round(a)) for a in scr(*G.STOMPS[p]))
        wg.append(dict(kind="stomp", param=p, x=cx - FS // 2, y=cy - 3 - FS // 2, w=FS, h=FS))
    # hidden options: three columns of two knobs and a toggle
    for col, ps in enumerate(HID_PARAMS):
        for r, p in enumerate(ps):
            wg.append(knob_widget(p, "knob_face.png", DECK_S, HCOLS[col], DK_Y[r], HCOLS[col], DV_Y[r]))
    for col, (p, strip) in enumerate((("Polarity", "lev_pol.png"), ("Exp Active", "lev_exp.png"), ("MIDI Clock", "lev_sync.png"))):
        wg.append(dict(kind="lever", param=p, x=HCOLS[col] - CELL_W // 2, y=DTOG_TOP, w=CELL_W, h=DTOG_H, strip=strip, frames=2))
    for col, p, side in ((0, "Save Left", "l"), (2, "Save Right", "r")):
        wg.append(dict(kind="button", param=p, x=HCOLS[col] - SAVE // 2, y=SAVE_Y - SAVE // 2, w=SAVE, h=SAVE,
                       on="btn_save%s_on.png" % side, off="btn_save%s_off.png" % side))
    return wg


def dips_widgets():
    wg = []
    for b, (_, params, _) in enumerate(DIP_BANKS):
        for k, p in enumerate(params):
            wg.append(dict(kind="dip", param=p, x=dip_x(b, k), y=DIP_Y, w=DIP_W, h=DIP_H, up_on=p in UP_WHEN_ON))
    return wg


def midi_widgets():
    wg = []
    for x, p in zip(MIDI_X, ("Expression", "Clock Div", "MIDI Ch")):
        wg.append(knob_widget(p, "knob_face.png", DECK_S, x, MIDI_ROW_Y, x, MIDI_VAL_Y))
    for k, t in enumerate(("IGNORE", "FOLLOW")):
        wg.append(dict(kind="pill", param="MIDI Clock", idx=k, n=2, x=40 + k * 122, y=318, w=114, h=48, img="pill_mc_%d" % k, text=t))
    wg.append(dict(kind="pill", param="Exp Active", idx=1, n=1, x=96, y=418, w=104, h=48, img="pill_exp", text="EXP ON"))
    wg.append(dict(kind="pill", param="Save Left", idx=1, n=1, x=420, y=320, w=96, h=48, img="pill_savel", text="SAVE L"))
    wg.append(dict(kind="pill", param="Save Right", idx=1, n=1, x=526, y=320, w=96, h=48, img="pill_saver", text="SAVE R"))
    return wg


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a


def knob_def_name(wd):
    return "knob_%s_%d_%d_%d_%d_%d" % ((wd["strip"].split(".")[0], wd["h"]) + wd["knob"] + wd["value"])


def knob_cell_def(wd):
    """Knob + value readout (the printed name and the value window are in the background)."""
    w, h, s = wd["w"], wd["h"], wd["size"]
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "%d %d %d %d" % (wd["knob"] + (s, s)), "No", "Show",
                      "Always"),
                entry("value", "Label", label("Value", argb(INK), VALUE_H), "%d %d %d %d" % (wd["value"] + (VAL_W, VAL_H)),
                      "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def lever_def(strip, w, h, frames):
    children = [focus_child(w, h),
                entry("lever", "Knob", knob_filmstrip_data(strip, frames, drag="Horizontal"), "0 0 %d %d" % (w, h), "No", "Show", "Always")]
    return component_definition(acts("knob overlay", double_click=False), children, "00000000")


def widget_box(wd):
    return wd["x"], wd["y"], wd["w"], wd["h"]


def build_tui(widgets_by_tab, cell_defs):
    defs = list(cell_defs.items())
    bgc = "ff141312"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))

    def children_for(widgets):
        ch = []
        for wd in widgets:
            p = wd["param"]
            remap = [("Data", H(p))]
            k = wd["kind"]
            x, y, w, h = widget_box(wd)
            if k == "knob":
                ch.append(entry(p, knob_def_name(wd), obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (x, y, w, h), "Yes", "Hide", "Always", remap=remap))
            elif k == "lever":
                ch.append(entry(p + " lever", "lever_%s" % wd["strip"].split(".")[0], obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (x, y, w, h), "Yes", "Hide", "Always", remap=remap))
            elif k == "pill":
                bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
                ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                                "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
            elif k in ("stomp", "button"):
                on, off = (("stomp_on.png", "stomp_off.png") if k == "stomp" else (wd["on"], wd["off"]))
                ch.append(entry(p, "Button", button_data(on, off, 1, 1), "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
            elif k == "led":
                strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                            ("numFrames", wd["frames"]), ("handleName", "Data"))
                ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
            elif k == "dip":
                on, off = ("dip_up.png", "dip_down.png") if wd["up_on"] else ("dip_down.png", "dip_up.png")
                ch.append(entry(p, "Button", button_data(on, off, 1, 1), "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
        return ch

    tabs = []
    specs = [("PEDAL", 0, "bg_pedal.png", widgets_by_tab["face"], pedal_qrects()),
             ("HIDDEN", 1, "bg_hidden.png", widgets_by_tab["face"], hidden_qrects()),
             ("DIPS", 2, "bg_dips.png", widgets_by_tab["dips"], [dip_qrect(g) for g in range(4)]),
             ("MIDI", 3, "bg_midi.png", widgets_by_tab["midi"], [midi_qrect()])]
    for name, fk, bg, widgets, rects in specs:
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", 0),
                        ("componentDefinition", component_definition([], children_for(widgets), bgc, bg_image=bg)),
                        ("qlinkBoundsData", rects)))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 4), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, bgc, bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = []
    for n, ch in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(ch))))
    for n in BOOLS:
        replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


# Q-Link columns (one bank per column, Bank Direction "Column": each column read top to bottom)
FACE_COLS = [["Mix", "Rate", "Tap Div"], ["Zero", "Width", "Shape A"], ["Regen", "Shift", "Shape B"],
             ["Tap", "Preset", "Engage"]]
HID_COLS = [["Level", "Damp", "Polarity"], ["Ramp", "Expression", "Exp Active"], ["Spread", "Clock Div", "MIDI Clock"]]


def pedal_qrects():
    """One frame per strip of the pedal. B and C share the edge between them (the shape title is split round it); the
    jack labels stay outside A and C. The fourth frame is the footswitch strip."""
    wg = face_widgets()
    cols = [[widget_box(w) for w in wg if w["kind"] in ("knob", "lever") and w["param"] in c] for c in FACE_COLS[:3]]
    top = min(b[1] for c in cols for b in c) - 5
    bot = max(b[1] + b[3] for c in cols for b in c) + 5
    left = [min(b[0] for b in c) for c in cols]
    right = [max(b[0] + b[2] for b in c) for c in cols]
    mid = (right[1] + left[2]) // 2
    edges = ((left[0] - 21, right[0] + 21), (left[1] - 26, mid), (mid, right[2] + 22))
    rects = ["%d %d %d %d" % (l, top, r - l, bot - top) for l, r in edges]
    foot = [widget_box(w) for w in wg if w["kind"] in ("led", "stomp") or w["param"] == "Preset"]
    l, r = min(b[0] for b in foot) - 7, max(b[0] + b[2] for b in foot) + 7
    t, btm = min(b[1] for b in foot), max(b[1] + b[3] for b in foot) + 3
    return rects + ["%d %d %d %d" % (l, t, r - l, btm - t)]


def hidden_qrects():
    top = DK_Y[0] - DECK_S // 2 - 6
    bot = DTOG_TOP + DTOG_H + 6
    return ["%d %d %d %d" % (cx - HHALF, top, 2 * HHALF, bot - top) for cx in HCOLS]


def dip_qrect(g):
    b, k0 = g // 2, (g % 2) * 4
    x0 = dip_x(b, k0) - 5
    x1 = dip_x(b, k0 + 3) + DIP_W + 5
    return "%d %d %d %d" % (x0, DIP_Y - 6, x1 - x0, DIP_H + 12)


def midi_qrect():
    x0 = MIDI_X[0] - CELL_W // 2 - 6
    x1 = MIDI_X[2] + CELL_W // 2 + 6
    y0 = MIDI_ROW_Y - DECK_S // 2 - 6
    return "%d %d %d %d" % (x0, y0, x1 - x0, MIDI_VAL_Y + VAL_H // 2 + 6 - y0)


def build_qlinks():
    def qmap_rows(rows):
        m = {}
        for r, params in enumerate(rows):
            for c, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    def qmap_cols(cols):
        """Column c of the 4 x 4 grid, read top to bottom (Q-Links 13, 9, 5, 1 for the first)."""
        m = {}
        for c, params in enumerate(cols):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    dips = [DIP_BANKS[0][1][0:4], DIP_BANKS[0][1][4:8], DIP_BANKS[1][1][0:4], DIP_BANKS[1][1][4:8]]
    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(FACE_COLS))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(HID_COLS))),
               obj(("Tab", 3), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(dips))),
               obj(("Tab", 4), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap_cols([["Expression", "Clock Div", "MIDI Ch"]]))),
               obj(("Tab", 5), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap_cols(bent_spec.qlink_columns(bent_spec.SPEC))))]
    prog = qmap_cols([["Level", "Mix", "Zero", "Regen"], ["Rate", "Width", "Shift", "Spread"],
                      ["Damp", "Ramp", "Expression", "Clock Div"], ["Tap Div", "Shape A", "Shape B", "Engage"]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))



# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Level": 100, "Mix": 100, "Zero": 52, "Regen": 56, "Rate": 44, "Width": 88, "Shift": 64, "Tap Div": 0, "Shape A": 0,
        "Shape B": 1, "Tap": 0, "Preset": 1, "Engage": 1, "Ramp": 64, "Spread": 0, "Damp": 24, "Expression": 0, "Exp Active": 0,
        "MIDI Clock": 0, "Polarity": 0, "Ramp Width": 1, "Ramp Zero": 1, "Bounce": 1, "Dir Shift": 1, "Clock Div": 6, "MIDI Ch": 2}
KNOB_RANGE = {"MIDI Ch": (1, 16)}
DEMO_TEXT = {"Level": "+0.0 dB", "Mix": "79 %", "Zero": "+3.1 ms", "Regen": "44 %", "Rate": "2.4 s", "Width": "4.2 ms", "Shift": "Even",
             "Ramp": "1.4 s", "Spread": "Off", "Damp": "12.4 kHz", "Clock Div": "Eighth", "Expression": "0", "MIDI Ch": "2"}
PREVIEW_FONT = os.path.join(SDK, "tools", "fonts", "TitilliumWeb-SemiBold.ttf")      # what the MPC draws values in


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    if p in BOOLS:
        return float(v)
    lo, hi = KNOB_RANGE.get(p, (0, 127))
    return (v - lo) / (hi - lo)


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def render_preview(bg, widgets, assets, qrects=()):
    im = bg.convert("RGBA")
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(PREVIEW_FONT, VALUE_H - 4)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        x, y, w, h = widget_box(wd)
        if k == "knob":
            fi = int(round(norm_of(p) * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (x + wd["knob"][0], y + wd["knob"][1]))
            d.text((x + wd["value"][0] + VAL_W / 2, y + wd["value"][1] + VAL_H / 2), DEMO_TEXT.get(p, str(DEMO.get(p, ""))),
                   font=vf, fill=rgba(INK), anchor="mm")
        elif k == "lever":
            n = wd["frames"]
            fi = int(round(norm_of(p) * (n - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, n), (x, y))
        elif k == "pill":
            on = int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"] if wd["n"] > 1 else norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (x, y))
        elif k in ("stomp", "button"):
            on = norm_of(p) >= 0.5
            img = assets["stomp_on.png" if on else "stomp_off.png"] if k == "stomp" else assets[wd["on"] if on else wd["off"]]
            im.alpha_composite(img, (x, y))
        elif k == "led":
            n = wd["frames"]
            fi = int(round(norm_of(p) * (n - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, n), (x, y))
        elif k == "dip":
            on = DEMO.get(p, 0)
            up = (on and wd["up_on"]) or (not on and not wd["up_on"])
            im.alpha_composite(assets["dip_up.png" if up else "dip_down.png"], (x, y))
    for qr in qrects:
        x, y, w, h = map(int, qr.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        # Tap Div's label follows the MODE dip (S B H or tap divisions), so only the count must agree there
        n = p["name"]
        if n in CHOICES and p.get("choices"):
            if (p["choices"] != CHOICES[n]) if n != "Tap Div" else (len(p["choices"]) != len(CHOICES[n])):
                sys.exit("make_skin: choices of %s differ: %s" % (n, p["choices"]))


def touch_sized_segments():
    """The BENT board's LFO Cap segments are 40 px tall; the SDK wants touch targets of 48. Give each one 4 px of clear
    air above and below (the same picture, a taller tap area), leaving the shared bent_board.py as it is."""
    layout, seg = bent_board.control_layout, bent_board.seg_button

    def taller(ctl, r, c):
        out = layout(ctl, r, c)
        for wd in out:
            if wd["kind"] == "bseg":
                wd["y"], wd["h"] = wd["y"] - 4, 48
        return out

    def padded(text, on, w, h, panel):
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        im.alpha_composite(seg(text, on, w, h - 8, panel), (0, 4))
        return im

    bent_board.control_layout, bent_board.seg_button = taller, padded


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    touch_sized_segments()
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    for name in G.KNOBS:
        save("ptr_%s.png" % name.lower(), face_pointer_strip(name))
    save("knob_face.png", deck_knob_strip())
    for name, fname in (("Tap Div", "lev_div.png"), ("Shape A", "lev_shapea.png"), ("Shape B", "lev_shapeb.png"),
                        ("Preset", "lev_preset.png")):
        save(fname, toggle_patch_strip(name))
    for legend in ("sync", "pol", "exp"):
        save("lev_%s.png" % legend, deck_lever_strip(legend))
    save("stomp_off.png", clear_button(FS))
    save("stomp_on.png", clear_button(FS))
    save("led_red.png", led_strip(LEDS, [None, RED_LED]))
    save("led_preset.png", led_strip(LEDS, [RED_LED, None, RED_LED]))
    for wd in midi_widgets():
        if wd["kind"] == "pill":
            momentary = wd["param"] in ("Save Left", "Save Right")
            save(wd["img"] + "_on.png", pill_button(wd["text"], not momentary, wd["w"], wd["h"], LIME, sub=wd.get("sub")))
            save(wd["img"] + "_off.png", pill_button(wd["text"], False, wd["w"], wd["h"], LIME, sub=wd.get("sub")))
    for side in "LR":
        save("btn_save%s_on.png" % side.lower(), save_button("SAVE " + side, True))
        save("btn_save%s_off.png" % side.lower(), save_button("SAVE " + side, False))
    save("dip_down.png", dip_switch(True, DIP_W, DIP_H))
    save("dip_up.png", dip_switch(False, DIP_W, DIP_H))

    bg_pedal, bg_hidden = draw_pedal_tab(False), draw_pedal_tab(True)
    bg_dips, bg_midi = draw_dips_tab(), draw_midi_tab()
    # Value slots are printed into the backgrounds (an Image widget under the value label was not drawn on the MPC)
    for x in MIDI_X:
        value_window(bg_midi, x, MIDI_VAL_Y)
    for n, im in (("bg_pedal.png", bg_pedal), ("bg_hidden.png", bg_hidden), ("bg_dips.png", bg_dips), ("bg_midi.png", bg_midi)):
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)

    # BENT page: the circuit-bent board (tools/bent_board.py + tools/bent_spec.py)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for wd in face_widgets() + midi_widgets():
        if wd["kind"] == "knob":
            cell_defs.setdefault(knob_def_name(wd), knob_cell_def(wd))
        if wd["kind"] == "lever":
            name = "lever_%s" % wd["strip"].split(".")[0]
            cell_defs.setdefault(name, lever_def(wd["strip"], wd["w"], wd["h"], wd["frames"]))
    tui = build_tui({"face": face_widgets(), "dips": dips_widgets(), "midi": midi_widgets()}, cell_defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for name, bg, wg, qr in (("PEDAL", bg_pedal, face_widgets(), pedal_qrects()),
                                 ("HIDDEN", bg_hidden, face_widgets(), hidden_qrects()),
                                 ("DIPS", bg_dips, dips_widgets(), [dip_qrect(0)]),
                                 ("MIDI", bg_midi, midi_widgets(), [midi_qrect()])):
            render_preview(bg, wg, assets, qr).convert("RGB").save(os.path.join(a.preview, "Ghostz - %s.png" % name))
            render_preview(bg, wg, assets).convert("RGB").save(os.path.join(a.preview, "Ghostz - %s (clean).png" % name))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Ghostz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
