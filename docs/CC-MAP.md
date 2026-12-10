# Ghostz CC map

**Our reading.** The pedal's own manual has no MIDI chart (its MIDI went through an external MIDI box), so these
numbers follow the family's charts (the six face knobs on CC 14-19, top-left to bottom-right, as on Vinylz and
Wobblez). Check them against the pedal's MIDI documentation before driving a real pedal from an MPC MIDI track.

Every Ghostz knob holds the pedal's 0..127 position, so the value you see is the value you would send.

| CC | Control | Ghostz parameter |
|---|---|---|
| 14 | MIX | Mix (1) |
| 15 | ZERO | Zero (2) |
| 16 | REGEN | Regen (3) |
| 17 | RATE | Rate (4) |
| 18 | WIDTH | Width (5) |
| 19 | SHIFT | Shift (6) |
| 20 | Ramp time | Ramp (13) |
| 21 | Clock division | Clock Div (35) |
| 51 | MIDI clock ignore / follow | MIDI Clock (18) |
| 93 | Tap | Tap (10) |
| 100 | Expression | Expression (16) |
| 102 | Bypass | Engage (12) |

Not on a CC (ours or toggles): Level, Spread, Damp, the three toggles, the dips, the preset slots, the BENT page.
The MPC gives effects no MIDI, so inside the MPC these are only labels: automate the parameters instead.
