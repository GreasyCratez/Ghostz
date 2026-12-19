"""Ghostz face geometry, shared by the painter (face_paint.py), the 3D bake (render_pedal.py) and make_skin.py.
No dependencies.

Face units: 570 wide x 566 tall, origin top left: the 0.2.x 2D face (after the real flanger's drawing,
briefs/Ghostz-ref/photo_front.png, never shipped) tightened to the box the 3D camera can show with desk round it.
The camera is set so that one face unit is about one screen pixel on the pedal's top.
Model space (Blender): inches, x to the right, y to the back (top of the pedal), z up, origin under the box's centre.
"""
FW, FH = 570, 566
PED_W = 4.53                          # inches across
UNIT = PED_W / FW                     # inches per face unit
PED_L = FH * UNIT
PED_H = 1.00                          # box height

COLS = (104, 286, 468)
K1Y, K2Y = 44, 173                    # knob centres
KNOB_R = 36                           # the serrated violet ring
DOME_R = 26                           # the dark violet dome on it
NAME_Y = (91, 220)                    # printed knob names
VAL_Y = (114, 242)                    # centres of the engraved value windows
VAL_W, VAL_H = 108, 28
BOX = (197, 133, 540, 364)            # the sky-blue shape box
TITLE_Y = 271                         # "Ghost Shape"
TOG_Y = 303                           # the three mini toggles
LEGEND_Y = 335                        # their legends start here
LEG_BOT = 364
WORD_Y, CAP_H = 395, 50               # wordmark
SUB_Y = 434
LED_Y = 460
LED_R = 8.0                           # lens
BEZEL_R = 13.0
FS_LABEL_Y = 482
PRE_Y = 496                           # preset toggle
FS_Y = 529
FS_R = 33                             # footswitch washer
MARK_Y, MARK_W = 533, 92              # the Greasy.wtf mark, between the footswitches
LINE_Y = 558                          # the two lines that cross once (the through-zero pinch)
LINE_HALF = 98
JACK_V = (300, 408)                   # side jacks, face units from the top
DIPS_U = ((118, 278), (318, 478))     # the two red dip banks over the top edge

TOGGLES = {"Tap Div": (COLS[0], TOG_Y, 1.0), "Shape A": (COLS[1], TOG_Y, 1.0), "Shape B": (COLS[2], TOG_Y, 1.0),
           "Preset": (COLS[1], PRE_Y, 0.88)}
KNOBS = {"Mix": (COLS[0], K1Y), "Rate": (COLS[0], K2Y), "Zero": (COLS[1], K1Y), "Width": (COLS[1], K2Y),
         "Regen": (COLS[2], K1Y), "Shift": (COLS[2], K2Y)}
STOMPS = {"Tap": (COLS[0], FS_Y), "Engage": (COLS[2], FS_Y)}
LEDS = {"Tap": (COLS[0], LED_Y), "Preset": (COLS[1], LED_Y), "Engage": (COLS[2], LED_Y)}
# toggle live cells, face units (x0, y0, x1, y1): the lever and, under it, its printed legend
TOG_CELLS = {"Tap Div": (COLS[0] - 46, 279, COLS[0] + 46, 364), "Shape A": (COLS[1] - 50, 282, COLS[1] + 50, 362),
             "Shape B": (COLS[2] - 50, 282, COLS[2] + 50, 362), "Preset": (COLS[1] - 27, 473, COLS[1] + 27, 519)}


def model_xy(u, v):
    """Face units -> model x, y."""
    return (u - FW / 2.0) * UNIT, (FH / 2.0 - v) * UNIT
