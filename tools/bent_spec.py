"""bent_spec.py - Ghostz's BENT page: the through-zero flanger's board after a circuit bender got to it (drawn by
tools/bent_board.py, the family's shared board; this file only says what is on Ghostz's board).

The board is a bucket-brigade flanger with a digital brain: two BBD 1024 chips (REF stays put, SWEPT is the one the
clock sweeps), the clock driver that feeds them, the LFO's timing cap, the brain (an 8-bit MCU) and the DAC that turns
its sweep into a voltage. The bends:
  CLOCK    a trimpot on the clock driver's timing resistor    -> clock starved: the BBDs alias, the top end folds
  THUMB    two brass body contacts on the clock cap           -> a thumb on the reel: the clock drags with your touch
  HOWL     a bodge wire from the SWEPT chip back to the input  -> the regen loop cooked: it howls and saturates
  DRIFT    a trimpot between the two chips' clocks            -> the twin clock wanders away from the reference
  WHINE    a lead from the clock straight to the output       -> clock bleed: the whine of the clock in the signal
  DAC      the DAC's low bits cut with a knife                -> a 3-bit sweep: the delay moves in steps
  LFO CAP  three timing caps taped above the switch           -> the LFO's cap: Stock, Slow (x 1/8), Audio (an LFO you hear)
  BEND     the toggle that switches all of it in (down = the stock pedal)
Aubergine solder mask (deep purple, the pedal's knobs), a sheet ghost in the copper, REV GC-58.

Q-Links in COLUMNS (the house direction): left column (bank 1) Clock, Thumb, Howl, Drift; right column (bank 2) Whine,
DAC, LFO Cap, BEND. The two-column layout is registered here at import (the Lost Hertz / Quackz way), so bent_board.py
stays identical to the master. The aubergine mask and the ghost are registered here too.
"""

import math

import bent_board as bb

# ---- Ghostz's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("aubergine", dict(sub=(26, 10, 36), pour=(74, 32, 92), hi=(92, 44, 112), hi2=(124, 70, 148),
                                      hatch=(118, 66, 142), panel=(18, 7, 26), line=(232, 220, 240),
                                      dim=(212, 194, 226), edge=(20, 6, 30), bevel=(110, 62, 134)))

_mascot_mask = bb.mascot_mask


def _ghost_mask(kind, x, y, s=1.0):
    """A sheet ghost: round head, a straight sheet, a scalloped hem, two eye holes and an O of a mouth."""
    if kind != "ghost":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    outline = []
    for k in range(0, 181, 6):                                        # the head: a half circle over the shoulders
        a = math.radians(180 + k)
        outline.append(T(100 + 72 * math.cos(a), 92 + 72 * math.sin(a)))
    outline.append(T(172, 214))
    for b in range(4):                                                # the scalloped hem, right to left
        cx = 172 - 36 * (b + 0.5)
        for k in range(0, 181, 12):
            a = math.radians(k)
            outline.append(T(cx + 18 * math.cos(a), 214 + 17 * math.sin(a)))
    outline.append(T(28, 92))
    d.polygon(bb.pts(outline), fill=255)
    for ex in (74, 126):                                              # eyes
        a = T(ex, 96)
        bb._ell(d, a[0], a[1], 11 * s, 17 * s, 0)
    a = T(100, 146)
    bb._ell(d, a[0], a[1], 9 * s, 14 * s, 0)                          # mouth
    extras.append((outline + [outline[0]], 3.0))                      # the gold outline
    dots.append((T(74, 96)[0] + 3 * s, T(74, 96)[1] - 4 * s, 3.5 * s))
    dots.append((T(126, 96)[0] + 3 * s, T(126, 96)[1] - 4 * s, 3.5 * s))
    return m, extras, dots


bb.mascot_mask = _ghost_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14
RPAD = -14


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
BBD1 = (500, 96)         # BBD 1024, the reference line
BBD2 = (500, 196)        # BBD 1024, the swept line
CLK = (700, 96)          # the clock driver
RT = (620, 150)          # the timing trimpot (CLOCK)
BC = (418, 330)          # THUMB: the body contacts by the clock cap
LFO = (620, 330)         # the LFO's timing cap
MCU = (700, 250)         # the brain
DAC = (700, 380)         # the DAC
DRIFTP = (580, 262)      # DRIFT: trimpot between the clocks
OUTP = (440, 500)        # the output pad


def parts(d, lyr):
    _ = lyr
    bb.dip(d, BBD1[0], BBD1[1], 8, 132, 44, ["BBD 1024", "REF"], print_size=14)
    bb.silk_text(d, (BBD1[0] - 90, BBD1[1] - 14), "U1", 14)
    bb.dip(d, BBD2[0], BBD2[1], 8, 132, 44, ["BBD 1024", "SWEPT"], print_size=14)
    bb.silk_text(d, (BBD2[0] - 90, BBD2[1] - 14), "U2", 14)
    bb.dip(d, CLK[0], CLK[1], 8, 120, 44, ["CLOCK", "DRIVER"], print_size=14)
    bb.silk_text(d, (CLK[0] + 70, CLK[1] - 14), "U3", 14)
    bb.trimpot(d, RT[0], RT[1], 26, 150)
    bb.silk_text(d, (RT[0] - 20, RT[1] + 22), "RT", 12)
    bb.trimpot(d, DRIFTP[0], DRIFTP[1], 24, 30)
    bb.silk_text(d, (DRIFTP[0] - 18, DRIFTP[1] + 20), "TWIN", 12)
    bb.film_box(d, LFO[0], LFO[1], 44, 22, "LFO 1u")
    bb.silk_text(d, (LFO[0] - 14, LFO[1] - 34), "C5", 13)
    bb.film_box(d, BC[0] + 40, BC[1] - 6, 36, 20, "CK")
    bb.body_contact(d, BC[0], BC[1] + 28)
    bb.body_contact(d, BC[0] + 50, BC[1] + 28)
    bb.dip(d, MCU[0], MCU[1], 20, 110, 40, ["MCU", "8-BIT"], print_size=13)
    bb.silk_text(d, (MCU[0] + 62, MCU[1] - 6), "U4", 14)
    bb.dip(d, DAC[0], DAC[1], 8, 96, 40, ["DAC", "3-BIT"], print_size=13)
    bb.silk_text(d, (DAC[0] + 54, DAC[1] - 6), "U5", 14)
    bb.solder_joint(d, OUTP[0], OUTP[1], 8)
    bb.silk_text(d, (OUTP[0] - 16, OUTP[1] + 14), "OUT", 12)
    bb.resistor(d, 380, 470, 420)
    bb.silk_text(d, (410, 436), "R4", 13)


def on_tape(d, lyr):
    _ = lyr
    # LFO CAP: three timing caps taped above the switch (Stock, Slow, Audio)
    for x, label, col in ((640, "1u", (196, 120, 40)), (724, "10u", (40, 60, 150)), (808, "1n", (200, 60, 50))):
        bb.film_box(d, x, 540, 46, 24, label, col)
        bb.leads(d, (x - 12, 552), (x - 16, 564), 2)
        bb.leads(d, (x + 12, 552), (x + 16, 564), 2)


PRODUCT = "Ghostz"
TABS = ["PEDAL", "HIDDEN", "DIPS", "MIDI", "BENT"]
ACTIVE = 4
DEMO = {"Clock": (0.4, "40 %"), "Thumb": (0.0, "Off"), "Howl": (0.25, "25 %"), "Drift": (0.35, "35 %"),
        "Whine": (0.5, "50 %"), "DAC": (0.15, "15 %"), "LFO Cap": (1, ""), "Bend": (1, "")}

SPEC = dict(
    mask="aubergine",
    title="GHOSTZ",
    rev="REV GC-58",
    mascot=("ghost", 800, 150, 0.72),
    seed=58,
    top=[
        dict(kind="knob", param="Clock", name="Clock", pad_dx=LPAD, to=(RT[0] - 16, RT[1] + 8),
             path=bb.route_hv(lpad(0), (RT[0] - 16, RT[1] + 8))),
        dict(kind="knob", param="Thumb", name="Thumb", pad_dx=LPAD, to=(BC[0] + 14, BC[1] + 40),
             path=bb.route_hv(lpad(1), (BC[0] + 14, BC[1] + 40))),
        dict(kind="knob", param="Howl", name="Howl", pad_dx=LPAD, to=(BBD2[0] - 66, BBD2[1] + 20),
             path=bb.route_hv(lpad(2), (BBD2[0] - 66, BBD2[1] + 20))),
        dict(kind="knob", param="Drift", name="Drift", pad_dx=LPAD, to=(DRIFTP[0] - 16, DRIFTP[1] + 6),
             path=bb.route_hv(lpad(3), (DRIFTP[0] - 16, DRIFTP[1] + 6))),
    ],
    bottom=[
        dict(kind="knob", param="Whine", name="Whine", pad_dx=RPAD, to=(CLK[0] + 66, CLK[1] + 10),
             path=bb.route_hv(rpad(0), (CLK[0] + 66, CLK[1] + 10))),
        dict(kind="knob", param="DAC", name="DAC", pad_dx=RPAD, to=(DAC[0] + 50, DAC[1] + 10),
             path=bb.route_hv(rpad(1), (DAC[0] + 50, DAC[1] + 10))),
        dict(kind="seg", param="LFO Cap", name="LFO Cap", options=["Stock", "Slow", "Audio"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(BBD1[0] + 68, BBD1[1]), (CLK[0] - 62, CLK[1])],                              # clock -> reference chip
        [(BBD2[0] + 68, BBD2[1]), (560, BBD2[1]), (560, CLK[1] + 14), (CLK[0] - 62, CLK[1] + 14)],         # clock -> swept chip
        [(LFO[0] + 24, LFO[1]), (MCU[0] - 58, MCU[1] + 14)],                           # LFO cap -> brain
        [(MCU[0], MCU[1] + 22), (DAC[0], DAC[1] - 22)],                                # brain -> DAC
        [(DAC[0] - 50, DAC[1] - 8), (630, DAC[1] - 8), (630, 140), (CLK[0] - 40, CLK[1] + 24)],   # DAC -> clock
        [(BBD1[0] - 68, BBD1[1] + 8), (420, BBD1[1] + 8), (420, BBD2[1] - 8), (BBD2[0] - 68, BBD2[1] - 8)],   # chain
    ],
    parts=parts,
    tape=[(724, 544, 262, 46, 0.8, 58), (BC[0] + 24, BC[1] + 28, 90, 26, -4.0, 17)],
    on_tape=on_tape,
    wires=[
        ((BBD2[0] + 40, BBD2[1] + 24), (560, 280), (400, 280), (BBD1[0] - 50, BBD1[1] + 22), (240, 200, 40)),   # HOWL: swept -> input
        ((CLK[0] + 40, CLK[1] + 24), (776, 150), (776, 470), (OUTP[0] + 8, OUTP[1] + 4), (226, 60, 60)),         # WHINE: clock -> out
        ((DAC[0] - 40, DAC[1] + 24), (640, 440), (560, 430), (LFO[0] + 20, LFO[1] + 12), (236, 236, 236)),      # DAC low bits
    ],
    leads=[],
    glue=[(DRIFTP[0], DRIFTP[1] + 2, 30, 24)],
    kapton=[(MCU[0] - 30, MCU[1] + 40, 56, 14, 6, 21)],
    notes=[
        (440, 22, "clock starved", 19, -2),
        (390, 372, "thumb on the reel", 19, -3),
        (346, 262, "regen loop cooked", 19, 3),
        (772, 336, "twin clock wanders", 19, -2),
        (790, 478, "clock bleed", 19, 3),
        (760, 408, "3-bit sweep", 19, -3),
        (640, 500, "slow / audio rate", 19, -3, bb.PAINT_RED),
        (1130, 548, "flip it", 20, -5),
    ],
    arrows=[[(900, 560), (920, 552), (944, 540)]],
    skulls=[(1150, 120, 10)],
    stars=[(350, 170), (944, 440)],
    tag=(560, 420),
    legend=(360, 570),
)
