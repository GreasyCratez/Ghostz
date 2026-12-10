// ghost_params.h - Ghostz parameter list and its map onto the through-zero flanger pedal's MIDI CCs.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, the Q-Links and the MPC Sample Knob FX mapping
// depend on it). Only ever append.
//
// Every knob parameter holds the pedal's own value range (0..127). The pedal's manual has no MIDI chart (it talks to
// MIDI through an external box): the CC numbers below follow the family's charts (Warped Vinyl HiFi: the six face
// knobs on CC 14-19 top-left to bottom-right, ramp 20, clock division 21, MIDI clock 51, tap 93, expression 100,
// bypass 102). Marked "our reading" in docs/CC-MAP.md.

#pragma once

namespace ghp {

enum P
{
    // --- param 0: LEVEL (ours; the host nudges parameter 0 on every load: a level knob is harmless) --------------
    kLevel,
    // --- the pedal face, top to bottom, left to right (the knob rows of the real panel) ------------------------
    kMix, kZero, kRegen,                       // top row: MIX (RAMP), ZERO, REGEN
    kRate, kWidth, kShift,                     // second row: RATE, WIDTH, SHIFT
    kTapDiv, kShapeA, kShapeB,                 // toggles: 1 2 4 (3 6 8), the two wave halves
    kTap, kPreset, kEngage,                    // bottom: TAP footswitch, preset toggle, BYPASS footswitch
    // --- outside the box (ours) and the hidden functions ------------------------------------------------------------
    kRamp,                                     // MIX's other job: ramp / bounce time (CC 20)
    kSpread,                                   // stereo: the right channel's wave runs up to half a cycle behind
    kDamp,                                     // the lines' BBD-style low-pass
    kExpression, kExpActive,                   // the virtual expression pedal (CC 100); plugged in or not
    kMidiClock,                                // follow the MPC's tempo (CC 51)
    // --- dip switches: left bank (ramp / expression targets + modes), right bank (rise / fall + tap + sweep) --------
    kDipZero, kDipRegen, kDipRate, kDipWidth, kDipShift, kDipBounce, kDipPolarity, kDipMoToByp,
    kDirZero, kDirRegen, kDirRate, kDirWidth, kDirShift, kDipTapCtl, kDipTapDiv3, kDipSweep,
    // --- MIDI / misc --------------------------------------------------------------------------------------------
    kClockDiv, kMidiCh, kSaveL, kSaveR,
    // --- BENT page: circuit bends, all inert while Bend is down -----------------------------------------------------
    kBClock, kBThumb, kBHowl, kBDrift, kBWhine, kBDac, kBCap, kBend,
    kNumParams
};

// CC number per parameter (-1 = plugin only, no pedal CC). Our reading, see the header comment.
constexpr int kCC[kNumParams] = {
    -1,                 // Level (ours)
    14, 15, 16,         // Mix, Zero, Regen
    17, 18, 19,         // Rate, Width, Shift
    -1, -1, -1,
    93, -1, 102,
    20,
    -1, -1,
    100, -1,
    51,
    -1, -1, -1, -1, -1, -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1,
    21, -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1,
};

}  // namespace ghp
