// ghost_engine.h - Ghostz DSP: a through-zero flanger with a two-half "ModuShape"-style wave, modelled on the
// Chase Bliss Spectre (analog TZ flanger), plus our own stereo spread and BBD-style damping.
//
// SPDX-License-Identifier: MIT
//
// Header-only and free of the plugin framework so tests/dsp_test.cpp can drive it directly. Knob values are the
// pedal's MIDI values (0..127 floats). All DSP is original.
//
// Signal path, per channel (the pedal is mono; the MPC hands us stereo, so both channels run the same circuit, the
// right one with its wave shifted by SPREAD):
//
//   in -> preamp (transparent below 0.7, then a soft, slightly lopsided knee: the "tube-like" clean side)
//      -> DAMP (ours: a 2-pole low-pass for the two lines' BBD filters; 18 kHz .. 2.5 kHz)
//      -> two delay lines:
//           REF   a fixed line, D0 = 2.2 ms (a whole number of samples)
//           SWEPT D0 + rel(t), rel(t) = ZERO + WIDTH x wave(t)   (ms; rel < 0 means the swept line runs AHEAD of
//                 the reference: the sweep has crossed the zero point). REGEN feeds the swept line back into itself.
//      -> REF + POLARITY x MIX x SWEPT, level-normalised   (MIX 0 = the reference alone: clean)
//      -> x LEVEL (ours) -> soft ceiling -> BYPASS (10 ms fade; bypass is the input bit for bit)
//
// ZERO sets the manual offset between the lines: 7 ms at fully counter-clockwise (a classic flange that never
// reaches zero), 0 at knob 90 (about 2 o'clock, "between 1 and 3 o'clock" on the pedal), -1.6 ms fully clockwise
// (past zero, so WIDTH sweeps through it). WIDTH is how far the wave pushes the swept line (0 .. 8 ms). With
// POLARITY Negative the two lines cancel where they meet: the through-zero "pinch" and, parked there, near silence.
//
// The wave ("ModuShape"): each cycle is two halves. The first half rises with SHAPE A (sine, triangle or square), the
// second falls with SHAPE B (square, triangle or sine: the second toggle's order is mirrored on the pedal). SHIFT moves
// the split between the halves: counter-clockwise rises fast and falls slowly, noon is symmetric, clockwise rises
// slowly and falls fast. RATE sets the speed (0.03 .. 12 Hz), unless tap tempo or the MPC's tempo sets the period.
// Square halves are slewed (about 3 ms), so they jump the delay without clicking.
//
// BENT page: circuit bends (CLOCK, THUMB, HOWL, DRIFT, WHINE, DAC, LFO CAP). They draw from their own random
// generator and every one of them is skipped while BEND is down (or its knob is at 0), so the stock output never
// changes (tests/dsp_test.cpp checks it bit for bit).

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>

namespace ghz {

constexpr float kPi = 3.14159265358979f;
constexpr int kCtl = 16;                            // control-rate block (samples)
constexpr int kBuf = 8192;                          // delay buffer (power of two): 42 ms at 192 kHz
constexpr int kMask = kBuf - 1;
constexpr float kRefMs = 2.2f;                      // the reference line
constexpr float kZeroKnob = 90.0f;                  // ZERO knob value of the zero point

enum Shape { kSine = 0, kTri = 1, kSquare = 2 };

// ----------------------------------------------------------------------------------------------------------------
// Value maps (the manual gives no numbers; see docs/DESIGN.md "Ranges")
// ----------------------------------------------------------------------------------------------------------------
inline float clamp127(float v) { return std::clamp(v, 0.0f, 127.0f); }
inline float n127(float v) { return clamp127(v) / 127.0f; }
// RATE: 0.03 Hz .. 12 Hz, exponential (slow jet sweeps to fast vibrato).
inline float rateHz(float v) { return 0.03f * std::pow(12.0f / 0.03f, n127(v)); }
// ZERO: the offset of the swept line from the reference, in ms. 7 ms CCW, 0 at knob 90, -1.6 ms CW.
inline float zeroMs(float v)
{
    v = clamp127(v);
    if (v <= kZeroKnob) { const float t = (kZeroKnob - v) / kZeroKnob; return 7.0f * std::pow(t, 1.7f); }
    return -1.6f * (v - kZeroKnob) / (127.0f - kZeroKnob);
}
// WIDTH: how far the wave pushes the swept line, 0 .. 8 ms (fine at the bottom).
inline float widthMs(float v) { return 8.0f * std::pow(n127(v), 1.6f); }
// REGEN: feedback of the swept line, 0 .. 1.08 (self-oscillates near the top, held by the loop's saturation).
inline float regenFb(float v) { return 1.08f * std::pow(n127(v), 1.5f); }
// SHIFT: where the rise ends and the fall begins, 0.05 .. 0.95 of the cycle (noon = 0.5, a symmetric wave).
inline float shiftSplit(float v) { return 0.5f + 0.45f * (clamp127(v) - 64.0f) / (v < 64.0f ? 64.0f : 63.0f); }
// RAMP (MIX's other job): one ramp / bounce half-cycle from 20 s (0) down to 0.1 s (127), the family's way.
inline double rampSec(float v) { return 20.0 * std::pow(0.1 / 20.0, (double)n127(v)); }
// LEVEL (ours): square law, knob 100 = unity, 127 = +4.2 dB.
inline float levelGain(float v) { const float s = clamp127(v) / 100.0f; return s * s; }
// DAMP (ours): the lines' low-pass, 18 kHz .. 2.5 kHz.
inline float dampHz(float v) { return 18000.0f * std::pow(2500.0f / 18000.0f, n127(v)); }

// ----------------------------------------------------------------------------------------------------------------
// Small helpers
// ----------------------------------------------------------------------------------------------------------------
struct Rng
{
    uint32_t s = 0x9E3779B9u;
    explicit Rng(uint32_t seed = 0x9E3779B9u) : s(seed ? seed : 1u) {}
    float next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return (float)(s >> 8) * (1.0f / 8388608.0f) - 1.0f; }   // -1..1
    float uni() { return 0.5f * next() + 0.5f; }
};

// sin(pi/2 x) for x in 0..1 (polynomial, < 1e-5 error): no transcendental calls in the sample loop.
inline float sinQ(float x)
{
    const float x2 = x * x;
    return x * (1.5707963f - x2 * (0.6459640f - x2 * (0.0796926f - 0.0046817f * x2)));
}

// tanh-like saturation, rational: exact 0, slope 1 at 0, never above 1.
inline float satR(float x)
{
    x = std::clamp(x, -3.0f, 3.0f);
    return x * (27.0f + x * x) / (27.0f + 9.0f * x * x);
}

// Linear below 0.8, then rounds off to a ceiling of 1 (the output's safety; transparent at normal levels).
inline float ceilClip(float x)
{
    const float a = std::fabs(x);
    if (a <= 0.8f) return x;
    const float y = 0.8f + 0.2f * satR((a - 0.8f) * 5.0f);
    return x < 0.0f ? -y : y;
}

// The clean preamp's knee: linear up to 0.7 (positive) / 0.6 (negative), then a soft, slightly asymmetric round-off.
inline float preamp(float x)
{
    if (x >= 0.0f) return x <= 0.7f ? x : 0.7f + 0.3f * satR((x - 0.7f) * 3.3f);
    return x >= -0.6f ? x : -0.6f - 0.35f * satR((-x - 0.6f) * 2.9f);
}

struct BqC { float b0 = 1.0f, b1 = 0.0f, b2 = 0.0f, a1 = 0.0f, a2 = 0.0f; };
struct Bq
{
    float z1 = 0.0f, z2 = 0.0f;
    float run(float x, const BqC& c)
    {
        const float y = c.b0 * x + z1;
        z1 = c.b1 * x - c.a1 * y + z2;
        z2 = c.b2 * x - c.a2 * y;
        return y;
    }
};

// RBJ cookbook
inline BqC bqLowpass(float f, float q, float fs)
{
    f = std::clamp(f, 10.0f, 0.45f * fs);
    const float w = 2.0f * kPi * f / fs, c = std::cos(w), al = std::sin(w) / (2.0f * q), a0 = 1.0f + al;
    BqC r; r.b0 = 0.5f * (1.0f - c) / a0; r.b1 = (1.0f - c) / a0; r.b2 = r.b0; r.a1 = -2.0f * c / a0; r.a2 = (1.0f - al) / a0;
    return r;
}

// Smooth random: smoothstep glides between random points at random intervals. -1..1
struct SmoothRnd
{
    float a = 0.0f, b = 0.0f, ph = 1.0f, inc = 0.0f;
    float step(Rng& r, float lenMin, float lenMax, float rate)
    {
        ph += inc;
        if (ph >= 1.0f)
        {
            ph = std::min(ph - 1.0f, 0.999f);
            a = b; b = r.next();
            inc = 1.0f / (std::max(0.001f, lenMin + (lenMax - lenMin) * r.uni()) * rate);
        }
        const float t = ph;
        return a + (b - a) * t * t * (3.0f - 2.0f * t);
    }
    void reset() { a = b = 0.0f; ph = 1.0f; inc = 0.0f; }
};

// Quadrature sine oscillator (no sin() per sample): the WHINE.
struct QuadOsc
{
    float c = 1.0f, s = 0.0f, k1 = 1.0f, k2 = 0.0f;
    void setHz(float hz, float fs) { const float w = 2.0f * kPi * hz / fs; k1 = std::cos(w); k2 = std::sin(w); }
    float run()
    {
        const float nc = c * k1 - s * k2, ns = c * k2 + s * k1;
        const float g = 1.5f - 0.5f * (nc * nc + ns * ns);   // keep the amplitude at 1
        c = nc * g; s = ns * g;
        return s;
    }
};

// One half of the wave: progress u 0..1 -> 0..1 with the given shape.
inline float halfShape(int shape, float u)
{
    if (shape == kSquare) return 1.0f;                       // straight to the far end (the slew rounds the edge)
    if (shape == kTri) return u;
    const float s = sinQ(u);                                 // sine: (1 - cos(pi u)) / 2 = sin^2(pi u / 2)
    return s * s;
}

// The wave at phase 0..1: 0 .. 1. Rises over [0, split) with shape A, falls over [split, 1) with B.
inline float waveAt(float ph, float split, int shapeA, int shapeB)
{
    if (ph < split) return halfShape(shapeA, ph / split);
    return 1.0f - halfShape(shapeB, (ph - split) / (1.0f - split));
}

// 4-point Hermite read of buf at (w - d), d >= 3 samples (never touches index w).
inline float hermite(const float* buf, int w, float d)
{
    const float p = (float)w - d;
    const float fl = std::floor(p);
    const int i = (int)fl;
    const float f = p - fl;
    const float xm = buf[(i - 1) & kMask], x0 = buf[i & kMask], x1 = buf[(i + 1) & kMask], x2 = buf[(i + 2) & kMask];
    const float c1 = 0.5f * (x1 - xm);
    const float c2 = xm - 2.5f * x0 + 2.0f * x1 - 0.5f * x2;
    const float c3 = 0.5f * (x2 - xm) + 1.5f * (x0 - x1);
    return ((c3 * f + c2) * f + c1) * f + x0;
}

// ----------------------------------------------------------------------------------------------------------------
// Settings for one block (host rate). Knobs are 0..127 pedal values, after ramping / expression.
// ----------------------------------------------------------------------------------------------------------------
struct Settings
{
    float level = 100, mix = 127, zero = 40, regen = 50, rate = 50, width = 80, shift = 64;
    int shapeA = kSine, shapeB = kSine;                     // per half: kSine / kTri / kSquare
    bool positive = false;                                  // POLARITY dip: false = negative (the pedal's default)
    bool engage = true;
    float spread = 0, damp = 24;
    double periodSec = 0.0;                                 // > 0: tap tempo / MPC tempo sets the cycle length
    double lockCycles = -1.0;                               // >= 0: the MPC's song position, in cycles
    bool direct = false;                                    // expression moves the swept line directly
    float directPos = 0.0f;                                 // 0..1
    // BENT page
    bool bend = false;
    float bClock = 0, bThumb = 0, bHowl = 0, bDrift = 0, bWhine = 0, bDac = 0;
    int bCap = 0;                                           // 0 Stock, 1 Slow (x 1/8), 2 Audio
};

// ----------------------------------------------------------------------------------------------------------------
// Engine
// ----------------------------------------------------------------------------------------------------------------
class Engine
{
public:
    void prepare(float fs)
    {
        fs_ = fs > 1000.0f ? fs : 48000.0f;
        d0_ = std::max(4, (int)std::lround(kRefMs * 0.001f * fs_));
        dcA_ = 1.0f - std::exp(-2.0f * kPi * 8.0f / fs_);
        slewA_ = 1.0f - std::exp(-1.0f / (0.0015f * fs_));
        knobA_ = 1.0f - std::exp(-1.0f / (0.040f * fs_));
        dampKey_ = -1.0f;
        reset();
    }

    void reset()
    {
        phase_ = 0.0;
        for (Ch& c : ch_) { std::memset(c.in, 0, sizeof c.in); std::memset(c.sw, 0, sizeof c.sw); c.resetState(); }
        w_ = 0;
        lockPending_ = false;
        engageG_ = s_.engage ? 1.0f : 0.0f;
        zS_ = zT_ = zeroMs(s_.zero) * 0.001f * fs_;
        wS_ = wT_ = widthMs(s_.width) * 0.001f * fs_;
        gS_ = gT_ = n127(s_.mix);
        directSm_ = s_.directPos;
        // BENT state (own generator: the stock path never touches it)
        brng_ = Rng(0xB0BB1E5u);
        driftRnd_[0].reset(); driftRnd_[1].reset();
        whine_[0] = QuadOsc{}; whine_[1] = QuadOsc{};
        thumbLeft_ = 0; thumbLen_ = 1; thumbDepth_ = 0.0f; thumbWait_ = 0;
    }

    void set(const Settings& s)
    {
        s_ = s;
        lockPending_ = s.lockCycles >= 0.0;
    }

    // For tests and the skin
    double phase() const { return phase_; }
    float rateHzNow() const { return rate_; }
    float sweptDelayMs(int c) const { return ch_[c].dNow * 1000.0f / fs_; }
    float relDelayMs(int c) const { return (ch_[c].dNow - (float)d0_) * 1000.0f / fs_; }
    int refDelaySamples() const { return d0_; }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        int i = 0;
        while (i < n)
        {
            const int m = std::min(kCtl, n - i);
            control();
            for (int k = 0; k < m; ++k, ++i)
            {
                const float xl = inL[i], xr = inR[i];
                phase_ += phInc_;
                if (phase_ >= 1.0) phase_ -= std::floor(phase_);
                zS_ += (zT_ - zS_) * knobA_;
                wS_ += (wT_ - wS_) * knobA_;
                gS_ += (gT_ - gS_) * knobA_;
                if (s_.direct) directSm_ += (s_.directPos - directSm_) * 0.002f;
                const float yl = channel(0, xl, (float)phase_);
                const float yr = channel(1, xr, spreadOn_ ? (float)wrap1(phase_ + spreadPh_) : (float)phase_);
                w_ = (w_ + 1) & kMask;
                engageG_ += (engageT_ - engageG_) * engageCoef_;
                if (engageT_ == 0.0f && engageG_ < 1e-5f) engageG_ = 0.0f;   // bypass is the input, bit for bit
                if (engageT_ == 1.0f && engageG_ > 0.99999f) engageG_ = 1.0f;
                outL[i] = engageG_ == 0.0f ? xl : xl + engageG_ * (yl - xl);
                outR[i] = engageG_ == 0.0f ? xr : xr + engageG_ * (yr - xr);
            }
        }
    }

private:
    struct Ch
    {
        float in[kBuf];                    // the preamp's output: the reference line reads it
        float sw[kBuf];                    // the swept line (input + regen)
        float m1 = 0.0f, m2 = 0.0f;        // the slewed wave (two one-poles)
        Bq damp;
        float fbLp = 0.0f, fbDc = 0.0f, fbPrev = 0.0f;
        float dNow = 0.0f;                 // the swept line's delay this sample (samples)
        float hold = 0.0f; int holdN = 0;  // BENT CLOCK: the starved clock's sample-and-hold
        void resetState() { m1 = m2 = 0.0f; damp = Bq{}; fbLp = fbDc = fbPrev = 0.0f; dNow = 0.0f; hold = 0.0f; holdN = 0; }
    };

    static double wrap1(double p) { return p - std::floor(p); }

    // ---- control rate: rate, phase lock, targets, filters, levels -----------------------------------------------
    void control()
    {
        const Settings& s = s_;
        const bool b = s.bend;
        double hz = s.periodSec > 0.0 ? 1.0 / s.periodSec : (double)rateHz(s.rate);
        if (b && s.bCap == 1) hz *= 0.125;
        if (b && s.bCap == 2) hz = std::min(1500.0, 30.0 + hz * 200.0);   // the LFO cap swapped: audio-rate FM
        rate_ = (float)hz;
        phInc_ = hz / (double)fs_;
        if (lockPending_)                                          // MPC song position, once per block
        {
            const double c = std::max(0.0, s.lockCycles);
            phase_ = c - std::floor(c);
            lockPending_ = false;
        }
        split_ = shiftSplit(s.shift);
        spreadOn_ = s.spread > 0.0f;
        spreadPh_ = 0.5 * (double)n127(s.spread);
        const float msToS = 0.001f * fs_;
        zT_ = zeroMs(s.zero) * msToS;
        wT_ = widthMs(s.width) * msToS;
        gT_ = n127(s.mix);
        pol_ = s.positive ? 1.0f : -1.0f;
        fb_ = regenFb(s.regen);
        // the swept line's slew: a square half jumps the delay in ~3 ms; at audio rate (CAP bend) it must follow
        slewNow_ = slewA_;
        if (b && s.bCap == 2) slewNow_ = std::max(slewA_, 1.0f - std::exp(-1.0f / (0.04f / rate_ * fs_)));
        engageT_ = s.engage ? 1.0f : 0.0f;
        engageCoef_ = 1.0f - std::exp(-1.0f / (0.010f * fs_));
        level_ = levelGain(s.level);
        // DAMP: the lines' low-pass and the regen loop's own darker one
        if (s.damp != dampKey_)
        {
            dampKey_ = s.damp;
            const float f = dampHz(s.damp);
            dampC_ = bqLowpass(f, 0.6f, fs_);
            fbA_ = 1.0f - std::exp(-2.0f * kPi * std::min(f, 9000.0f) / fs_);
        }
        // level: the sum of the two lines (power), and polarity's average loss (negative thins the low end out)
        norm_ = (s.positive ? 0.95f : 1.08f) / std::sqrt(1.0f + gT_ * gT_);
        // BENT
        clock_ = b && s.bClock > 0.0f ? n127(s.bClock) : 0.0f;
        howl_ = b && s.bHowl > 0.0f ? n127(s.bHowl) : 0.0f;
        drift_ = b && s.bDrift > 0.0f ? n127(s.bDrift) : 0.0f;
        whineAmt_ = b && s.bWhine > 0.0f ? n127(s.bWhine) : 0.0f;
        dac_ = b && s.bDac > 0.0f ? n127(s.bDac) : 0.0f;
        if (dac_ > 0.0f) dacLevels_ = std::exp2(std::round(8.0f - 6.0f * dac_));
        if (drift_ > 0.0f)
            for (int c = 0; c < 2; ++c) driftNow_[c] = driftRnd_[c].step(brng_, 0.4f, 2.5f, fs_ / (float)kCtl);
        thumb_ = 0.0f;
        if (b && s.bThumb > 0.0f) thumbStep(n127(s.bThumb));
        if (whineAmt_ > 0.0f)
            for (int c = 0; c < 2; ++c)
            {
                // the clock runs faster the shorter the line: the whine climbs as the sweep closes in on zero
                const float dms = std::max(0.05f, ch_[c].dNow / msToS);
                whine_[c].setHz(std::clamp(2600.0f * kRefMs / dms, 400.0f, 9000.0f), fs_);
            }
    }

    // BENT THUMB: a thumb on the swept line's "reel" now and then: the delay sags and comes back.
    void thumbStep(float x)
    {
        if (thumbLeft_ > 0)
        {
            const float u = 1.0f - (float)thumbLeft_ / (float)thumbLen_;
            const float sh = sinQ(2.0f * std::min(u, 1.0f - u));
            thumb_ = thumbDepth_ * sh * sh;
            --thumbLeft_;
            return;
        }
        if (thumbWait_ > 0) { --thumbWait_; return; }
        const float blocksPerSec = fs_ / (float)kCtl;
        thumbLen_ = std::max(1, (int)((0.15f + 0.6f * brng_.uni()) * blocksPerSec));
        thumbLeft_ = thumbLen_;
        thumbDepth_ = (1.0f + 7.0f * brng_.uni()) * x * 0.001f * fs_;
        thumbWait_ = (int)((0.2f + (3.5f - 3.2f * x) * brng_.uni()) * blocksPerSec);
    }

    // ---- one channel, one sample -----------------------------------------------------------------------------------
    float channel(int c, float x, float ph)
    {
        Ch& h = ch_[c];
        // the wave, slewed
        float t = s_.direct ? directSm_ : waveAt(ph, split_, s_.shapeA, s_.shapeB);
        if (dac_ > 0.0f) t = std::floor(t * dacLevels_ + 0.5f) / dacLevels_;      // BENT DAC
        h.m1 += (t - h.m1) * slewNow_;
        h.m2 += (h.m1 - h.m2) * slewNow_;
        // the clean preamp and the lines' low-pass
        const float pre = h.damp.run(preamp(x), dampC_);
        h.in[w_] = pre;
        // the reference line: a whole number of samples, so it meets the swept line exactly at the zero point
        float ref;
        if (drift_ > 0.0f)                                                          // BENT DRIFT: the twin clock wanders
            ref = hermite(h.in, w_, std::max(3.0f, (float)d0_ + drift_ * driftNow_[c] * 0.0015f * fs_));
        else
            ref = h.in[(w_ - d0_) & kMask];
        // the swept line
        float rel = zS_ + wS_ * h.m2;
        if (clock_ > 0.0f) rel *= 1.0f + 1.5f * clock_;                             // BENT CLOCK: slow clock, longer line
        rel += thumb_;
        const float d = std::clamp((float)d0_ + rel, 3.0f, (float)(kBuf - 8));
        h.dNow = d;
        float sw = hermite(h.sw, w_, d);
        if (clock_ > 0.0f)                                                          // BENT CLOCK: below spec, it aliases
        {
            if (--h.holdN <= 0) { h.hold = sw; h.holdN = 1 + (int)(14.0f * clock_); }
            sw = h.hold;
        }
        // REGEN: the swept line's output back into its input (darker, DC-free, held by a soft limit)
        float fbs;
        if (howl_ > 0.0f)                                                           // BENT HOWL: hot, lopsided loop
        {
            float s = satR(sw * (1.0f + 4.0f * howl_));
            s += 0.25f * howl_ * s * s;
            fbs = (fb_ + 0.5f * howl_) * s / (1.0f + howl_);
        }
        else
            fbs = fb_ * satR(sw);
        h.fbLp += (fbs - h.fbLp) * fbA_;
        h.fbDc += (h.fbLp - h.fbDc) * dcA_;
        h.sw[w_] = pre + pol_ * (h.fbLp - h.fbDc);
        // the two lines together
        float y = ref + pol_ * gS_ * sw;
        if (whineAmt_ > 0.0f) y += whineAmt_ * 0.03f * whine_[c].run();             // BENT WHINE: clock bleed
        return ceilClip(y * norm_ * level_);
    }

    float fs_ = 48000.0f;
    Settings s_;
    Ch ch_[2];
    int w_ = 0, d0_ = 106;
    double phase_ = 0.0, phInc_ = 0.0, spreadPh_ = 0.0;
    float rate_ = 1.0f, split_ = 0.5f;
    bool spreadOn_ = false, lockPending_ = false;
    float zS_ = 0.0f, zT_ = 0.0f, wS_ = 0.0f, wT_ = 0.0f, gS_ = 1.0f, gT_ = 1.0f, knobA_ = 0.001f;
    float pol_ = -1.0f, fb_ = 0.0f, fbA_ = 0.5f, dcA_ = 0.001f, slewA_ = 0.01f, slewNow_ = 0.01f;
    float engageG_ = 1.0f, engageT_ = 1.0f, engageCoef_ = 0.002f;
    float level_ = 1.0f, norm_ = 1.0f, dampKey_ = -1.0f;
    float directSm_ = 0.0f;
    BqC dampC_;
    // BENT
    Rng brng_{ 0xB0BB1E5u };
    SmoothRnd driftRnd_[2];
    float driftNow_[2] = { 0.0f, 0.0f };
    QuadOsc whine_[2];
    float clock_ = 0.0f, howl_ = 0.0f, drift_ = 0.0f, whineAmt_ = 0.0f, dac_ = 0.0f, dacLevels_ = 256.0f, thumb_ = 0.0f;
    int thumbLeft_ = 0, thumbLen_ = 1, thumbWait_ = 0;
    float thumbDepth_ = 0.0f;
};

// ----------------------------------------------------------------------------------------------------------------
// Ramping (BOUNCE) and expression: moves the knobs whose left-bank dip switches are on, in the direction their
// right-bank dip says, over the range SWEEP picks.
// ----------------------------------------------------------------------------------------------------------------
class Ramper
{
public:
    void trigger() { rampPos_ = 0.0; phase_ = 0.0; }     // the pedal was engaged: ramp again from the start
    void reset() { phase_ = 0.0; rampPos_ = 0.0; }

    // Advances by dt seconds and returns the modulation position 0..1. Bounce: back and forth (a second, slow LFO);
    // otherwise one ramp from 0 to 1 that then holds.
    float advance(double dt, float rampKnob, bool bounce, bool running)
    {
        const double half = rampSec(rampKnob);
        if (!bounce)
        {
            if (running && rampPos_ < 1.0) rampPos_ = std::min(1.0, rampPos_ + dt / half);
            return (float)rampPos_;
        }
        if (running)
        {
            phase_ += dt / (2.0 * half);
            phase_ -= std::floor(phase_);
        }
        const float ph = (float)phase_;
        return ph < 0.5f ? 2.0f * ph : 2.0f - 2.0f * ph;   // triangle
    }

    // Where a knob sits for position w. SWEEP T: the range is knob..127, SWEEP B: 0..knob. RISE moves clockwise
    // through it as w goes 0 -> 1, FALL counter-clockwise. The knob is where the ramp starts or stops.
    static float apply(float knob, float w, bool sweepTop, bool rise)
    {
        const float lo = sweepTop ? knob : 0.0f, hi = sweepTop ? 127.0f : knob;
        return rise ? lo + (hi - lo) * w : hi - (hi - lo) * w;
    }

private:
    double phase_ = 0.0, rampPos_ = 0.0;
};

}  // namespace ghz
