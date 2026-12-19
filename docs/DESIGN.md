# Ghostz: design notes

Through-zero flanger modelled on the Chase Bliss Spectre (analog TZ flanger, 2016-era "Midibox" generation). Asked
for by the user on 2026-12-09 ("start working on a ... Spectre pedal recreation, follow handbook and make it blend
with our chase bliss collection"). Name **Ghostz** proposed by Claude (the pedal's name is a ghost; the family's z
plural), uid `Ghsz`, BENT REV GC-58. Built from Wobblez 0.1.0 (the Gravitas recreation): same shell (no threads, no
host calls, pedal-style preset hold, deferred reset), same dip / ramp / expression / tap / MPC-tempo machinery.

## Sources

- The maker's manual PDF (`briefs/Ghostz-ref/manual.pdf`, text `manual.txt`, pages rendered `page*.png`), reference
  only; nothing copied. Its face drawing (`photo_front.png`) is the face reference: no product photo was fetched.
- Not read: any MIDI chart. The manual's MIDI section points to an external MIDI box and holds no CC numbers, so the
  CC map (docs/CC-MAP.md) is **our reading**, by analogy with the family's charts (Warped Vinyl HiFi / Vinylz /
  Wobblez: the six face knobs on CC 14-19).
- All DSP is original. No code from anywhere else.

## What the manual says, and what we did with it

| Pedal | Manual | Ghostz |
|---|---|---|
| MIX (RAMP) | wet/dry; CCW "clean" with a tube-like preamp; with ramp dips on, it is the ramp time | MIX mixes the swept line against the reference (0 = reference alone). The ramp time is its own RAMP knob (on the hidden half), so MIX keeps mixing while ramping |
| ZERO | manual delay; zero point between 1 and 3 o'clock; CW past zero, CCW more delay (no through-zero) | offset of the swept line from the reference: +7 ms (0) .. 0 (knob 90, about 2 o'clock) .. -1.6 ms (127) |
| REGEN | up to self-oscillation, "whale-like"; CCW subtle chorus | feedback of the swept line, 0 .. 1.08, soft-limited loop, darkened and DC-blocked; self-oscillates from about 118 |
| RATE | flange rate, tap overrides | 0.03 .. 12 Hz exponential (33 s sweeps to fast vibrato) |
| WIDTH | how wide the flange sweeps | 0 .. 8 ms added by the wave (fine at the bottom: x^1.6) |
| SHIFT | centre point: CCW fast rise / slow fall, noon symmetric, CW the reverse | where the rise ends: 5 % .. 95 % of the cycle (Wobblez's Sway law) |
| Left / right wave toggles | first half sine / tri / square; second half square / tri / sine | the same two-half wave; square halves slewed (~3 ms, two one-poles) so the delay jumps without clicks |
| 1 2 4 (3 6 8) toggle | tap divisions; 2x slower for ramping | the same; TAP DIV dip gives 3 6 8 |
| TAP | last two stomps; hold 1 s resets the ramp | last two touches set the period (hold cannot be read from a touch button; bypass resets the ramp, as on the pedal) |
| Lower toggle | presets L / live / R; save by holding stomps | Preset L / Live / R + SAVE L / SAVE R buttons (MoodRing's hold: a recalled slot plays until its control moves) |
| Left dips Zero..Shift | the parameter rides the ramp / expression | the same (ON/OFF bank) |
| Right dips Zero..Shift | rise or fall | the same (RISE/FALL bank) |
| Bounce | back and forth, else ramp and hold | the same (triangle; ramp-and-hold restarts on engage) |
| Polarity | negative (default, toward the knobs): hollow, cancels at zero; positive: musical, deep low end | `Polarity` dip, off = negative. REF + pol x MIX x SWEPT |
| MoToByp | momentary bypass | saved, does nothing: touch buttons latch (README says so) |
| Tap Control | R: tap sets the ramp; P: tap sets the rate | the same |
| Sweep | T: knob .. max; B: knob .. min | the same |
| EXP / CV | with no dips on, the pedal moves the flange delay directly, limited by WIDTH | Expression + Exp Active (on the hidden half); no dips = direct control of the swept line, WIDTH sets how far |
| Mono in, mono out | | stereo: both channels run the circuit; SPREAD (ours) puts the right sweep up to half a cycle behind |

## The engine (src/ghost_engine.h)

Two delay lines per channel, as the manual describes the pedal ("two delay lines (as opposed to just one)"):

- The input goes through the preamp knee (transparent below 0.7) and DAMP (ours, a 2-pole low-pass for the bucket
  brigades' filters, 18 .. 2.5 kHz, default 12.4 kHz), then into both lines, so the lines stay identical apart from
  their delay and cancel fully at the zero point.
- REF is a fixed delay of a whole number of samples (2.2 ms; 106 at 48 kHz), read without interpolation.
- SWEPT is REF + rel(t), rel(t) = ZERO + WIDTH x wave(t), read with 4-point Hermite interpolation (exact at whole
  samples, so at the zero point it is REF to the bit: negative polarity cancels to -163 dB in the test).
- REGEN feeds SWEPT's output back into SWEPT's input through `satR` (a soft limit at 1), a one-pole low-pass
  (DAMP, at most 9 kHz) and a DC blocker, with the polarity's sign.
- Out = (REF + pol x MIX x SWEPT) x norm x LEVEL, norm = trim / sqrt(1 + MIX^2), trim 1.08 negative / 0.95
  positive (negative thins the lows out, positive adds them), then the soft ceiling.
- Delay buffers are fixed arrays (8192 samples: 42 ms at 192 kHz, 170 ms at 48 kHz): nothing is allocated, prepare()
  only raises a flag (the reset runs on the audio thread).

Measured (tests/dsp_test.cpp): bypass bit-exact; mix 0 = REF (impulse at D0); zero point negative -163 dB, positive
+3.01 dB over mix 0; ZERO 0 = 7.00 ms, ZERO 127 = -1.60 ms; at ZERO 127 / WIDTH 127 the offset runs -1.60 .. 6.40 ms
and crosses zero twice a cycle; the 7 ms negative comb notches 142.9 Hz 86 dB under the 71.4 Hz peak; REGEN up to 100
dies away (tail < 1e-4 after 5 s), 127 self-oscillates bounded (RMS ~0.3); BEND off is bit-identical with any bend
knobs; 20 s fuzz finite and under 1; CPU about 0.4 % of one PC core with spread, regen and two bends.

## Ranges (our reading: the manual gives no numbers)

Zero point at knob 90 (the manual: "between 1 o'clock and 3 o'clock"; on a 300-degree knob that is 76 .. 102).
7 ms at the CCW end because flangers live under 10 ms and WIDTH adds up to 8 more for the chorus / vibrato tones the
manual mentions. Past zero only 1.6 ms: enough for the sweep to cross and come back. RATE 0.03 .. 12 Hz. RAMP 20 s ..
0.1 s (the family's).

## BENT (REV GC-58)

| Bend | The act on a TZ flanger board | Ghostz |
|---|---|---|
| Clock | the swept line's BBD clock starved below spec | the swept output sample-and-held for up to 15 samples (aliasing) and the line up to 2.5x longer |
| Thumb | a thumb on the reel (the old tape-flange trick) | now and then (rarer at low settings) the swept delay sags 1 .. 8 ms over 0.15 .. 0.75 s and springs back |
| Howl | the regen loop's diodes swapped / overdriven | the loop driven up to 5x into `satR`, an even-order lean, gain up to +0.5 |
| Drift | the reference line's clock left to wander | REF's delay wanders +-1.5 ms (smooth random, its own per side): the zero point won't hold still |
| Whine | clock bleed-through left unfiltered | a quiet tone (3 %) at a pitch that climbs as the swept line shortens, 400 .. 9000 Hz |
| DAC | the brain's sweep DAC cut down | the wave quantised to 2^(8 - 6x) levels: down to 4 steps, the sweep stair-steps |
| LFO Cap | the LFO's timing cap swapped | Stock / Slow (x 1/8) / Audio (30 .. 1500 Hz: the delay is frequency-modulated) |
| Bend | master: down = stock, bit for bit | |

Each bend reads its own random generator (Drift, Thumb), every one is skipped while BEND is down or its knob is at
0. Six "Bent: ..." programs.

## Programs

24: Init (a slow negative jet sweep; plays with the six Knob FX knobs alone) and 17 more built around different parts
of the pedal (through zero, positive / negative, chorus, warble, self-oscillation, square and lopsided waves, stereo,
damping, MPC sync, ramping, expression), plus six Bent programs. Level-checked (`briefs/level_check.exe`): every
program -3.4 .. +2.9 dB of bypass, peaks under 0.9; Whale Call and Bent: Howler (self-oscillating) were turned down
with LEVEL.

## Knob FX (MPC Sample)

Knobs Zero / Rate / Mix, SHIFT Regen / Width / Shift. Program 0 is an engaged, working flanger with those six.

## 3D face (0.3.0, 2026-12-18)

The same face, made 3D (skin only; `skins/Q-Links.json` is byte-identical to 0.2.2's). The pedal is path traced in
Blender and lies on the family's butcher-block desk; HIDDEN OPTIONS is a panel lying beside it, wood round both.
The notes under "Face (0.2.0)" still give the layout and the reasons; where they describe how a part is drawn or the
crate mark, this replaces them.

| File in `tools/` | What it is |
|---|---|
| `face_geom.py` | every position, in face units |
| `face_paint.py` | the print on the box (labels, shape box, wordmark and its ghost, Greasy.wtf mark via `gc_mark`) |
| `desk_wood.py` | the desk's wood textures (copy of the handbook's `shared/desk_wood.py`) |
| `render_pedal.py` | the Blender bake into `chassis/`: plate, toggle positions, `anchors.json`, desk, the panel's knob / toggle / key |
| `make_skin.py` | composes the pages from `chassis/`; never calls Blender, so `build_all.py` does not need it |

Re-bake after a face change: `python tools/face_paint.py`, `python tools/desk_wood.py --out build/desk`, then
`blender -b -P tools/render_pedal.py`, and again with `-- --deck` and `-- --desk` (`--cpu` when the GPU is busy;
`--draft`, `--dry` to try things).

Live parts over the plate: the white pointers only (the violet knobs are in the render), rendered toggle patches, LED
lenses over the chrome bezels, and clear buttons over the rendered footswitches. DIPS and MIDI keep their drawn look;
MIDI takes the new knob and the Greasy.wtf mark.

## Face (0.2.0: the 50 / 50 screen)

Source: the manual's straight-on face drawing (`briefs/Ghostz-ref/photo_front.png`) and the dip-bank page; no product
photo. The user asked on 2026-12-09 for the pedal and the hidden menu to fill the first screen 50 / 50, "similar to
how we have downbad or moodring", detailed and close to the original. The 0.1.0 screen (an upright pedal on the left
third, a wide OURS panel) is kept in `briefs/Ghostz-ref/backup-0.1.0/`. Skin and Q-Links only; built and previewed
offline, not installed, not seen on the MPC screen.

The real pedal is upright; ours is stretched to the left half of the screen as on MoodRing and DownBad, with the
real order of rows kept: knobs, knobs, toggles, wordmark, tag line, LEDs, footswitches.

| Part | Real pedal | Ours |
|---|---|---|
| Enclosure | matte black die-cast, rounded corners | the same: near-black powder coat with fine grain, edge light, jack nuts on the sides, the red dip banks (eight switches each, seen end-on) over the top edge |
| Knobs | six purple caps: lighter violet serrated ring with glints, dark violet dome shaded magenta to indigo, white bar pointer | the same build, drawn at 4x, 78 px; pointer stays exact over all 127 frames |
| Labels | small white grotesque caps, "MIX (RAMP)" | white Barlow Semi Condensed caps, 18 px, same words |
| Shape box | thin sky-blue rounded outline round WIDTH, SHIFT and the wave toggles, a one-word title across it | the same outline in the same blue; the title is ours, "Ghost Shape", one line across the box. The edge the two Q-Link frames share falls in the space between the two words |
| Toggles | three mini toggles: washer, hex nut with its points left and right, chrome bat; legends 1 2 4 / (3 6 8) and the wave icons | the same, 60 px; our legends travel inside the film strip so no Q-Link frame cuts them |
| Footswitches | round washer, hex nut, polished bezel, flat light cap | the same four layers (the nut was missing in 0.1.0) |
| LEDs | three red LEDs in chrome bezels, preset toggle under the middle one | the same |
| Wordmark | huge white display capitals, high contrast: one heavy stroke per letter, hairlines for the rest | "GHOSTZ" drawn stroke by stroke in that manner (`_glyph` in `tools/make_skin.py`): hairline G bowl with a heavy spur, heavy-stem H, hairline O ring, an S whose spine swells, heavy-stem T, heavy-diagonal Z. Every letter is our own construction; the maker's looped S is not copied |
| Tag line | spaced sky-blue caps | "THROUGH-ZERO FLANGER", spaced blue caps |
| Maker's mark | a tiny waveform-bar logo on a line with end dots, between the footswitches | our record crate on a line, "GREASYCRATEZ" under it |

**The spin (one idea): the second tape machine.** A flanger is two identical recordings a hair out of sync, and the
name is a ghost. GHOSTZ is printed twice: white, and a faint cyan copy 3 px down and right. The sweep picture on the
hidden half repeats it (the curve and its ghost), and the line under the crate is two thin lines that cross once, the
through-zero pinch.

**HIDDEN OPTIONS (the right half).** A graphite panel with a breath of the knobs' violet, the same knobs and toggles,
the same three rows as the face so the two halves line up. The pedal has no hidden knob layer: what it keeps out of
sight is the dip switches, the RAMP time (MIX's second job), the expression jack and preset saving (hold both
footswitches). The panel holds those plus what we added:

| Column | Knob | Knob | Toggle |
|---|---|---|---|
| D | LEVEL (ours) | DAMP (ours) | POLARITY NEG / POS (the dip, also on DIPS) |
| E | RAMP | EXPRESSION | EXP PEDAL off / on |
| F | SPREAD (ours) | CLOCK DIV (ours) | MPC SYNC free / MPC (ours) |

Small sky-blue words beside each knob name the two ends of its travel. Under a dotted rule: SAVE L and SAVE R (touch
only, also still on the MIDI page) and ONE SWEEP, a small scope picture (ZERO line, the swept curve that dips below
it, the two crossings ringed). A line at the bottom says which controls are ours. The spine between the halves reads
HIDDEN OPTIONS and lights up on the HIDDEN tab.

**Q-Links.** PEDAL: A Mix / Rate / 1 2 4, B Zero / Width / Shape A, C Regen / Shift / Shape B, then the footswitch
strip Tap / Preset / Bypass. HIDDEN: D, E, F as in the table. Changed from 0.1.0 (D was Level / Spread / Damp / Sync
on PEDAL; Polarity was touch only): allowed because nothing is released.

**What still differs, and why:** the face is landscape, so the wordmark takes about half the face's width where the
real one takes two thirds (its height is set by the rows above and below it). The real "S" is a looped glyph that is
the maker's own; ours is a plain high-contrast S. Hairlines are just under 2 px so they survive the MPC screen; the
real ones are finer. "MIX (RAMP)" is on one line (the real one breaks it in two). The real jacks are round chrome
rings on the face; ours are the toggles' nuts plus side-edge jack nuts. The dip page follows the manual's back-edge
picture; its Q-Link frames are two blocks of four per bank (as Wobblez), not one per bank.
