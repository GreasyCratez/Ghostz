# Ghostz

Ghostz is a through-zero flanger insert effect for standalone Akai MPCs, in the style of an analog TZ flanger pedal:
two delay lines, one of them swept, that can cross the "zero point" where they meet, plus our own stereo spread and
damping.

![Ghostz, PEDAL page](docs/skin-preview/Ghostz%20-%20PEDAL%20(clean).png)

The first screen is split in two. On the left stands the pedal, rendered in 3D on a butcher-block desk: six knobs,
three toggles, two footswitches and a preset toggle. The panel lying beside it is HIDDEN OPTIONS: POLARITY (the pedal's most important dip switch), the RAMP time, the
expression pedal, SAVE L / SAVE R for the two preset slots, and our own LEVEL, DAMP, SPREAD (stereo) and MPC SYNC.
The PEDAL and HIDDEN tabs show the same screen; the tab chooses which half the Q-Links play.
The other pages hold the 16 dip switches, MIDI and tempo settings, and a BENT page with seven circuit bends. Every
knob value is the 0 to 127 position of the original pedal's knob.

Not affiliated with or endorsed by the makers of the original hardware.

**Status:** 0.3.0 (2026-12-18): the first screen in 3D. Skin only: built and tested on the computer; tested on the MPC Key 61 (MPC OS 3.11.0.12), 2026-12-19. Not tried on an MPC Sample or a 64-bit MPC.

## Requirements

* An MPC with MPC OS 3.10.1 or later.
* On the MPC, set **Preferences > Enhancements (Beta) > Enable Enhancements** and **External Plugin Support**.

## Install

1. Copy the folder `GreasyCratez - VST - Ghostz` into the folder `VST2 Plugins` at the root of an MPC drive.
2. Restart the MPC.
3. Add Ghostz as an insert effect: **External VST Plugins > GreasyCratez > Ghostz**.

To remove Ghostz, delete the folder.

## MPC Sample (Knob FX)

Ghostz also runs on the MPC Sample as a Knob FX. You need firmware 1.4.0 or later. Set **MIDI Config > Dev
Enhancements (Beta) > Custom Plug-In Support**. Install Ghostz through the microSD card in SD Card Access mode. The
MPC Sample shows no plugin pages. The other controls keep the values of the loaded program.

| Knob | Without Shift | With Shift |
|---|---|---|
| 1 | Zero | Regen |
| 2 | Rate | Width |
| 3 | Mix | Shift |

## The controls

| Control | What it does |
|---|---|
| MIX (RAMP) | The swept line against the steady one: left = clean, right = full flange. |
| ZERO | Where the sweep sits: left = a classic flange (7 ms apart, never meets zero); the **zero point** is at about 2 o'clock (90); right = past zero, so WIDTH sweeps through it. |
| REGEN | Feedback: left = soft chorus tones, right = metallic, up to self-oscillation (whale calls) from about 118. |
| RATE | One sweep in 33 s up to 12 Hz. TAP sets it too. |
| WIDTH | How far the sweep goes, 0 to 8 ms. |
| SHIFT | Where the rise ends: left = fast rise, slow fall; noon = even; right = the reverse. |
| 1 2 4 (3 6 8) | Tap divisions (3 6 8 with the TAP DIV dip). |
| Shape toggles | The rise (sine, triangle, square) and the fall (square, triangle, sine). |
| TAP, BYPASS | The footswitches. The preset toggle recalls the L or R slot (SAVE L / SAVE R on the hidden half store the current settings). |
| POLARITY (dip) | NEG (default): hollow, cancels to near silence at the zero point. POS: fuller, deep low end. |
| LEVEL (ours) | Output level, 100 = unity. |
| SPREAD (ours) | The right side sweeps up to half a cycle behind the left: stereo. |
| DAMP (ours) | Darkens both delay lines, 18 kHz down to 2.5 kHz, like bucket-brigade chips. |
| RAMP (ours) | Ramp / bounce time, 20 s to 0.1 s (on the pedal the MIX knob doubles as this). |
| SYNC (ours) | MPC: the sweep locks to the song position at CLOCK DIV (4 bars to a 16th) while the MPC plays. |
| Dip switches | Ramp / expression targets, Bounce, Polarity, MoToByp; rise / fall per target, tap control, division, sweep. |

24 programs, from Init (a slow jet sweep) through through-zero pinches, chorus, warble, self-oscillation, square
and lopsided sweeps, stereo, synced and ramping programs to six Bent programs. Every program is level-matched to the
dry signal (-3.4 to +2.9 dB).

## Pages and Q-Links

Touch a control to put its Q-Link bank on the four Q-Link knobs. Each bank is one column of the screen, top to bottom.

| Page | Bank 1 | Bank 2 | Bank 3 | Bank 4 |
|---|---|---|---|---|
| PEDAL | Mix, Rate, 1 2 4 | Zero, Width, Shape A | Regen, Shift, Shape B | Tap, Preset, Bypass |
| HIDDEN | Level, Damp, Polarity | Ramp, Expression, Exp | Spread, Clock Div, Sync | |
| DIPS | the left bank, two columns of four | the right bank, two columns of four | | |
| BENT | Clock, Thumb, Howl, Drift | Whine, DAC, LFO Cap, Bend | | |

SAVE L / SAVE R and the MIDI page's controls are touch only.

| PEDAL | HIDDEN | BENT |
|---|---|---|
| ![PEDAL](docs/skin-preview/Ghostz%20-%20PEDAL.png) | ![HIDDEN](docs/skin-preview/Ghostz%20-%20HIDDEN.png) | ![BENT](docs/skin-preview/Ghostz%20-%20BENT.png) |

## What works, what does not

* Works (tested on the computer): the through-zero sweep (measured: the offset crosses zero twice a cycle with ZERO
  right and WIDTH up), both polarities (negative cancels to -163 dB at the zero point), regen up to bounded
  self-oscillation, both shape halves, shift, tap, ramping and bounce, expression (with no dips on it moves the sweep
  directly), preset slots, MPC tempo lock, spread, damp, every bend; bit-exact bypass.
* Parked exactly at the zero point with POLARITY on NEG and WIDTH at 0, the output is near silence. That is the
  effect (the pedal does the same), not a fault.
* MoToByp is stored but does nothing: a touch screen has no momentary footswitch hold. Holding TAP to reset a ramp
  is not possible either; bypassing resets it, as on the pedal.
* The CC map on the MIDI page is our reading: the pedal's manual has no MIDI chart ([docs/CC-MAP.md](docs/CC-MAP.md)).
  An MPC effect gets no MIDI, so the map is for copying settings to a real pedal.
* The pedal is analog; Ghostz is digital (two interpolated delay lines). The ranges are our reading of the manual
  ([docs/DESIGN.md](docs/DESIGN.md)).
* CPU: about 0.4 % of one desktop core per instance. Not measured on an MPC yet.

## Build from source

Put this folder in `plugins/Ghostz` of [Akai's MPC Plugin SDK](https://github.com/inmusic-software/mpc-plugin-builder-sdk).
Run `python tools/build_all.py` (Python with Pillow and numpy).

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez) and [mpcplug.com](https://mpcplug.com).
The plugins are free. [Leave a tip](https://ko-fi.com/greazy).

## Licence

MIT, see [LICENSE](LICENSE). All DSP is original. The skin uses SIL Open Font License fonts ([tools/fonts/](tools/fonts/)).
Engineering notes: [docs/DESIGN.md](docs/DESIGN.md).

## Changes

* **0.3.0** (2026-12-18): Skin only: the pedal is now a 3D render (matte black box, violet serrated knobs, chrome
  toggles and footswitches, the red dip banks over the back edge) standing on a butcher-block desk, with HIDDEN
  OPTIONS as a panel lying beside it. The Greasy.wtf mark replaces the crate icon. Larger value text and, on DIPS,
  MIDI and BENT, buttons at least 48 px. Sound, parameters, programs and Q-Links unchanged.
* **0.2.2** (2026-12-12): Picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
* **0.2.1** (2026-12-10): First public release. The status LEDs glow when on and stay dark when off. Skin only: sound, parameters and Q-Links unchanged.
* **0.2.0** (2026-12-09): New first screen, split 50 / 50 like MoodRing and DownBad: the pedal fills the left half
  (bigger knobs and toggles, a hand-drawn display wordmark, hex-nut footswitches), HIDDEN OPTIONS the right half
  (three columns: Level / Damp / Polarity, Ramp / Expression / Exp, Spread / Clock Div / Sync, plus SAVE L / SAVE R
  and the sweep picture). The MORE tab is now HIDDEN. Q-Link banks changed: the footswitch strip moved to PEDAL,
  Polarity got a Q-Link. Skin and Q-Links only; no change to the sound, the parameters or the programs.
* **0.1.0** (2026-12-09): First build: pedal face, through-zero sweep, both polarities, regen, two-half wave with
  shift, stereo spread, damp, MPC tempo lock, 16 dip switches, preset slots, tap, ramping, expression, BENT page,
  24 programs.
