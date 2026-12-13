// Ghostz.cpp - Ghostz: an analog-style through-zero flanger for standalone MPCs, modelled on the Chase Bliss Spectre,
// with every face knob on the pedal's own 0..127 values, plus our own stereo spread, damping and output level.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/ghost_engine.h, the parameter list and CC map in src/ghost_params.h (both shared with the
// tests). This file feeds the engine and runs what the pedal's microcontroller does: ramping / bounce on the knobs
// whose left-bank dips are on, expression (including direct control of the swept line), tap tempo with its
// divisions, MPC tempo sync, and the two preset slots of the preset toggle.
//
// Threads: built the MoodRing 0.1.3 / Wobblez way. Ghostz never calls the host (the exception: a short report after a preset pick, see gc_preset_report.h), never writes its own parameters and
// starts no threads:
//   * LEDs are drawn by the skin straight from the footswitch and preset parameters.
//   * TAP and SAVE L/R act on any change of their parameter (each touch flips it), so nothing has to reset them.
//   * The preset toggle works like the pedal's: recalling a slot changes the sound, not the knobs. Each stored value
//     plays until its control is moved, then the control takes over (updatePresetHold, audio thread only).
//   * prepare()/reset() can arrive on the UI thread while process() runs (host contract), so they only raise a flag
//     and the engine is reset at the start of the next block, on the audio thread.
//
// MIDI: the MPC gives effects no MIDI and drops plugin MIDI output (SDK host contract), so there is no MIDI code. The
// knob values are the pedal's 0..127 positions; docs/CC-MAP.md shows the CC numbers we use.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "ghost_engine.h"
#include "ghost_params.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <thread>   // std::this_thread::yield only: Ghostz starts no threads
#include <vector>

using namespace ghp;

namespace {
// CLOCK DIV: beats per sweep (a flanger sweeps slowly: from four bars down to a 16th)
const double kDivBeats[9] = { 16.0, 8.0, 4.0, 2.0, 1.0, 2.0 / 3.0, 0.5, 1.0 / 3.0, 0.25 };
}

class Ghostz : public mpc::Plugin
{
public:
    Ghostz() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, float def) { addParam(floatParam(id, name, 0.0f, 127.0f, def, "", 0)); };
        auto tri = [&](const char* id, const char* name, std::vector<std::string> c, int def) { addParam(choiceParam(id, name, std::move(c), def)); };
        // param 0: LEVEL (ours; the pedal has no level knob, and the host nudges parameter 0 on every load)
        knob("level", "Level", 100);        // output level, square law: 100 = unity, 127 = +4.2 dB
        // pedal face
        knob("mix", "Mix", 127);            // the swept line against the reference: 0 clean .. 127 full flange (CC 14); also RAMP on the pedal
        knob("zero", "Zero", 52);           // the manual offset: 7 ms CCW, the zero point at 90 (~2 o'clock), past zero CW (CC 15)
        knob("regen", "Regen", 56);         // feedback of the swept line, up to self-oscillation (CC 16)
        knob("rate", "Rate", 44);           // 0.03 .. 12 Hz (CC 17)
        knob("width", "Width", 88);         // how far the wave pushes the swept line, 0 .. 8 ms (CC 18)
        knob("shift", "Shift", 64);         // the wave's centre: CCW fast rise / slow fall, CW the reverse (CC 19)
        tri("tapdiv", "Tap Div", { "1 / 3", "2 / 6", "4 / 8" }, 0);    // tap divisions (3 6 8 with the TAP DIV dip)
        tri("shapea", "Shape A", { "Sine", "Tri", "Square" }, 0);      // first half of the wave (the rise)
        tri("shapeb", "Shape B", { "Square", "Tri", "Sine" }, 2);      // second half (the fall), mirrored like the pedal
        { Param p = boolParam("tap", "Tap", false); p.automatable = false; addParam(p); }   // TAP footswitch (CC 93)
        tri("preset", "Preset", { "Left", "Live", "Right" }, 1);
        addParam(boolParam("engage", "Engage", true));                 // BYPASS footswitch (CC 102)
        // outside the box (ours)
        knob("ramp", "Ramp", 64);           // ramp / bounce time: 20 s .. 0.1 s (MIX's other job on the pedal, CC 20)
        knob("spread", "Spread", 0);        // stereo: 0 = the same sweep both sides .. 127 = half a cycle apart
        knob("damp", "Damp", 24);           // the lines' low-pass: 18 kHz .. 2.5 kHz (the bucket brigades' filters)
        knob("expr", "Expression", 0);      // the virtual expression pedal (CC 100)
        addParam(boolParam("expactive", "Exp Active", false));         // an expression pedal is plugged in
        tri("midiclock", "MIDI Clock", { "Ignore", "Follow" }, 0);     // follow the MPC's tempo (CC 51)
        // dip switches: left bank (ramp / expression targets + modes), right bank (rise / fall, tap, sweep)
        addParam(boolParam("dip_zero", "Ramp Zero", false));
        addParam(boolParam("dip_regen", "Ramp Regen", false));
        addParam(boolParam("dip_rate", "Ramp Rate", false));
        addParam(boolParam("dip_width", "Ramp Width", false));
        addParam(boolParam("dip_shift", "Ramp Shift", false));
        addParam(boolParam("dip_bounce", "Bounce", false));
        addParam(boolParam("dip_polarity", "Polarity", false));        // off = negative (the pedal's default), on = positive
        addParam(boolParam("dip_motobyp", "MoToByp", false));
        tri("dir_zero", "Dir Zero", { "Rise", "Fall" }, 0);
        tri("dir_regen", "Dir Regen", { "Rise", "Fall" }, 0);
        tri("dir_rate", "Dir Rate", { "Rise", "Fall" }, 0);
        tri("dir_width", "Dir Width", { "Rise", "Fall" }, 0);
        tri("dir_shift", "Dir Shift", { "Rise", "Fall" }, 0);
        tri("dip_tapctl", "Tap Ctl", { "Rate", "Ramp" }, 0);
        tri("dip_tapdiv3", "Tap Div 3", { "1 2 4", "3 6 8" }, 0);
        tri("dip_sweep", "Sweep", { "Bottom", "Top" }, 0);
        // MIDI / misc
        tri("clockdiv", "Clock Div", { "4 Bars", "2 Bars", "1 Bar", "Half", "Quarter", "Q Trip", "Eighth", "8th Trip", "16th" }, 2);   // CC 21
        addParam(intParam("midich", "MIDI Ch", 1, 16, 2));
        { Param p = boolParam("savel", "Save Left", false); p.automatable = false; addParam(p); }
        { Param p = boolParam("saver", "Save Right", false); p.automatable = false; addParam(p); }
        // BENT page: circuit bends on the flanger board. Plugin-only (no pedal CC); every one is inert while Bend is
        // down (the stock pedal, bit for bit).
        knob("b_clock", "Clock", 0);        // the swept line's clock starved: it aliases and the line grows longer
        knob("b_thumb", "Thumb", 0);        // a thumb on the reel now and then: the delay sags and springs back
        knob("b_howl", "Howl", 0);          // the regen loop overdriven and lopsided: it howls
        knob("b_drift", "Drift", 0);        // the twin line's clock wanders: the zero point won't hold still
        knob("b_whine", "Whine", 0);        // clock bleed: a whine that climbs as the sweep closes in on zero
        knob("b_dac", "DAC", 0);            // the brain's sweep DAC cut down to a few bits: the sweep stair-steps
        tri("b_cap", "LFO Cap", { "Stock", "Slow", "Audio" }, 0);   // the LFO's timing cap: x 1/8, or audio rate (FM)
        addParam(boolParam("b_bend", "Bend", false));               // the master toggle: down = stock
        if (numParams() != kNumParams) mpc::log("Ghostz: parameter count mismatch");

        addPrograms();
        for (int i = 0; i < kNumParams; ++i) { eff_[i].store(getNormalised(i)); held_[i].store(false); }
        for (auto& sl : slots_) { sl.valid.store(false); for (auto& v : sl.v) v.store(0.0f); }
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { fs_ = newFs; engine_.prepare((float)fs_); resetPending_.store(true); }
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) audioReset();
        int ready = kStageReady;
        if (stage_.compare_exchange_strong(ready, kStageReading, std::memory_order_acq_rel))
        {
            applyStaged();
            stage_.store(kStageIdle, std::memory_order_release);
        }
        updatePresetHold();

        const int n = ctx.numFrames;
        const double dt = (double)n / fs_;
        sampleCount_ += n;
        ghz::Settings s;
        static const int kShapeBMap[3] = { ghz::kSquare, ghz::kTri, ghz::kSine };
        s.shapeA = std::clamp(effInt(kShapeA), 0, 2);
        s.shapeB = kShapeBMap[std::clamp(effInt(kShapeB), 0, 2)];
        s.engage = getBool(kEngage);
        s.positive = effBool(kDipPolarity);
        s.level = eff(kLevel);
        s.spread = eff(kSpread); s.damp = eff(kDamp);
        s.bend = effBool(kBend);
        s.bClock = eff(kBClock); s.bThumb = eff(kBThumb); s.bHowl = eff(kBHowl); s.bDrift = eff(kBDrift);
        s.bWhine = eff(kBWhine); s.bDac = eff(kBDac); s.bCap = effInt(kBCap);

        // --- TAP footswitch: every change of Tap is a stomp ---
        const float tapN = getNormalised(kTap);
        if (tapN != lastTapN_) { lastTapN_ = tapN; onTap(); }

        // --- ramping / expression on the knobs whose left-bank dips are on ---
        // With no dips on, MIX is the wet / dry knob; with any target on, the pedal's MIX knob is the ramp time,
        // which here is its own RAMP knob (ours), so MIX keeps mixing.
        float zero = eff(kZero), regen = eff(kRegen), rate = eff(kRate), width = eff(kWidth), shift = eff(kShift);
        const bool bounce = effBool(kDipBounce);
        if (s.engage && !prevEngage_) ramper_.trigger();               // engaging starts the ramp again
        if (!s.engage && prevEngage_) ramper_.reset();                 // bypass always resets ramping
        prevEngage_ = s.engage;
        const bool targets = effBool(kDipZero) || effBool(kDipRegen) || effBool(kDipRate) || effBool(kDipWidth) || effBool(kDipShift);
        const bool top = effInt(kDipSweep) == 1;
        // tap tempo: the RATE knob, or the ramp time with the TAP CTL dip on R; a knob move takes over again
        if (rateTapSec_ > 0.0 && eff(kRate) != rateAtTap_) rateTapSec_ = 0.0;
        if (rampTapSec_ > 0.0 && eff(kRamp) != rampAtTap_) rampTapSec_ = 0.0;
        if (effBool(kExpActive))
        {
            const float w = eff(kExpression) / 127.0f;
            if (targets) applyTargets(w, top, zero, regen, rate, width, shift);
            else { s.direct = true; s.directPos = w; }                 // no dips: the pedal moves the swept line, WIDTH sets how far
        }
        else if (targets)
        {
            const float rampKnob = rampTapSec_ > 0.0 ? rampKnobFor(rampTapSec_) : eff(kRamp);
            const float w = ramper_.advance(dt, rampKnob, bounce, s.engage);
            applyTargets(w, top, zero, regen, rate, width, shift);
        }
        s.mix = eff(kMix);
        s.zero = zero; s.regen = regen; s.rate = rate; s.width = width; s.shift = shift;

        // --- wave period: MPC tempo (MIDI Clock Follow), else tap tempo, else the RATE knob ---
        const mpc::Transport& tr = ctx.transport;
        if (effInt(kMidiClock) == 1 && tr.valid && tr.tempoValid && tr.bpm > 20.0 && tr.bpm < 1000.0)
        {
            const double beats = kDivBeats[std::clamp(effInt(kClockDiv), 0, 8)];
            s.periodSec = beats * 60.0 / tr.bpm;
            if (tr.playing && tr.ppqValid && tr.ppqPos >= 0.0) s.lockCycles = tr.ppqPos / beats;   // steps land on the grid
        }
        else if (rateTapSec_ > 0.0 && !(targets && effBool(kDipRate)))
            s.periodSec = rateTapSec_;

        engine_.set(s);
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[40];
        const int iv = (int)std::lround(v);
        auto pct = [&](float x) { std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(x / 127.0f * 100.0f)); return std::string(buf); };
        switch (index)
        {
            case kLevel:
            {
                const float g = ghz::levelGain(v);
                if (g <= 0.0f) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%+.1f dB", 20.0 * std::log10((double)g));
                out = buf; return true;
            }
            case kMix:
                if (iv <= 0) out = "Clean"; else if (iv >= 127) out = "Full"; else out = pct(v);
                return true;
            case kZero:
            {
                const float ms = ghz::zeroMs(v);
                if (std::fabs(ms) < 0.05f) { out = "ZERO"; return true; }
                std::snprintf(buf, sizeof buf, "%+.1f ms", (double)ms);
                out = buf; return true;
            }
            case kRegen: case kSpread: out = iv <= 0 ? "Off" : pct(v); return true;
            case kRate:
            {
                const float f = ghz::rateHz(v);
                if (f < 1.0f) std::snprintf(buf, sizeof buf, "%.1f s", 1.0 / (double)f);
                else std::snprintf(buf, sizeof buf, "%.1f Hz", (double)f);
                out = buf; return true;
            }
            case kWidth:
            {
                const float ms = ghz::widthMs(v);
                if (iv <= 0) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, ms < 1.0f ? "%.2f ms" : "%.1f ms", (double)ms);
                out = buf; return true;
            }
            case kShift:
            {
                const int r = (int)std::lround(ghz::shiftSplit(v) * 100.0f);
                if (r == 50) out = "Even";
                else { std::snprintf(buf, sizeof buf, "%d / %d", r, 100 - r); out = buf; }
                return true;
            }
            case kTapDiv:
            {
                static const char* const kDiv[2][3] = { { "1", "2", "4" }, { "3", "6", "8" } };
                std::snprintf(buf, sizeof buf, "Tap / %s", kDiv[effInt(kDipTapDiv3) == 1 ? 1 : 0][std::clamp(iv, 0, 2)]);
                out = buf; return true;
            }
            case kRamp:
            {
                const double sec = ghz::rampSec(v);
                std::snprintf(buf, sizeof buf, sec < 1.0 ? "%.2f s" : "%.1f s", sec);
                out = buf; return true;
            }
            case kDamp:
            {
                const double k = ghz::dampHz(v) / 1000.0;
                std::snprintf(buf, sizeof buf, "%.1f kHz", k);
                out = buf; return true;
            }
            case kDipPolarity: out = v >= 0.5f ? "Positive" : "Negative"; return true;
            case kBClock: case kBThumb: case kBHowl: case kBDrift: case kBWhine: case kBDac:
                out = iv <= 0 ? "Off" : pct(v); return true;
            case kTap: case kSaveL: case kSaveR: out = ""; return true;
            default: break;
        }
        if (index < kNumParams && param(index).kind == mpc::Param::Kind::Float)
        {
            std::snprintf(buf, sizeof buf, "%d", iv);
            out = buf; return true;
        }
        return false;
    }

    // ----- preset slots: saved with the project ---------------------------------------------------------------
    // "GHZ1" | u32 nParams | slot L {u8 valid, f32 x n} | slot R {...} | held {u8 x n} | held values {f32 x n}
    void saveExtraState(std::vector<uint8_t>& out) override
    {
        out.clear();
        auto put = [&](const void* p, size_t n) { const uint8_t* b = (const uint8_t*)p; out.insert(out.end(), b, b + n); };
        const uint32_t magic = kMagic, np = kNumParams;
        put(&magic, 4); put(&np, 4);
        for (const SlotA& sl : slots_)
        {
            const uint8_t valid = sl.valid.load() ? 1 : 0;
            put(&valid, 1);
            for (const auto& v : sl.v) { const float f = v.load(); put(&f, 4); }
        }
        for (const auto& h : held_) { const uint8_t b = h.load() ? 1 : 0; put(&b, 1); }
        for (const auto& e : eff_) { const float f = e.load(); put(&f, 4); }
    }

    void loadExtraState(const uint8_t* data, size_t size) override
    {
        uint32_t magic = 0, np = 0;
        if (data == nullptr || size < 8) return;
        std::memcpy(&magic, data, 4); std::memcpy(&np, data + 4, 4);
        // A state from an older version holds fewer parameters (they are only ever appended): the rest keep theirs.
        if (magic != kMagic || np == 0 || np > (uint32_t)kNumParams) return;
        const size_t slotBytes = 1 + sizeof(float) * np;
        if (size < 8 + 2 * slotBytes + np * (1 + sizeof(float))) return;
        // Take the staging buffer: wait (UI thread, microseconds) while the audio thread is reading a previous one.
        for (;;)
        {
            int st = stage_.load(std::memory_order_acquire);
            if (st != kStageReading && stage_.compare_exchange_weak(st, kStageWriting, std::memory_order_acq_rel)) break;
            std::this_thread::yield();
        }
        size_t pos = 8;
        for (int k = 0; k < 2; ++k)
        {
            staged_.valid[k] = data[pos] != 0; pos += 1;
            for (int i = (int)np; i < kNumParams; ++i) staged_.v[k][i] = getNormalised(i);
            std::memcpy(staged_.v[k], data + pos, sizeof(float) * np); pos += sizeof(float) * np;
        }
        for (int i = 0; i < kNumParams; ++i) staged_.held[i] = i < (int)np && data[pos + i] != 0;
        pos += np;
        for (int i = (int)np; i < kNumParams; ++i) staged_.heldV[i] = getNormalised(i);
        std::memcpy(staged_.heldV, data + pos, sizeof(float) * np);
        stage_.store(kStageReady, std::memory_order_release);   // taken over by the audio thread (applyStaged)
    }

private:
    static constexpr uint32_t kMagic = 0x315A4847;   // "GHZ1"
    struct SlotA { std::atomic<bool> valid; std::atomic<float> v[kNumParams]; };
    struct Staged { bool valid[2]; float v[2][kNumParams]; bool held[kNumParams]; float heldV[kNumParams]; };

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Ghostz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('G', 'h', 's', 'z');   // == "uid" in plugin.json
        i.version = 2020;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;   // the MPC drops plugin MIDI output and gives effects no MIDI (host contract)
        i.wantsMidi = false;
        i.tailSamples = 4800;   // the regen loop rings on after bypass is pressed (the fade is 10 ms)
        return i;
    }

    // RAMP knob value whose ramp time is sec (inverse of ghz::rampSec), for the tapped ramp time.
    static float rampKnobFor(double sec)
    {
        const double v = 127.0 * std::log(std::clamp(sec, 0.1, 20.0) / 20.0) / std::log(0.1 / 20.0);
        return (float)std::clamp(v, 0.0, 127.0);
    }

    // One stomp on TAP: the last two set the time. 1 / 2 / 4 (or 3 / 6 / 8 with the TAP DIV dip) sweeps per tap. The
    // ramp time (TAP CTL dip on R) runs at half that speed ("divisions are 2x slower for ramping").
    void onTap()
    {
        const double now = (double)sampleCount_ / fs_;
        const double gap = now - lastTapTime_;
        lastTapTime_ = now;
        if (gap < 0.05 || gap > 4.0) return;                          // the first tap of a new tempo
        static const int kN[2][3] = { { 1, 2, 4 }, { 3, 6, 8 } };
        const int n = kN[effInt(kDipTapDiv3) == 1 ? 1 : 0][std::clamp(effInt(kTapDiv), 0, 2)];
        if (effInt(kDipTapCtl) == 1) { rampTapSec_ = 2.0 * gap / n; rampAtTap_ = eff(kRamp); }
        else { rateTapSec_ = gap / n; rateAtTap_ = eff(kRate); }
    }

    void applyTargets(float w, bool top, float& zero, float& regen, float& rate, float& width, float& shift)
    {
        if (effBool(kDipZero)) zero = ghz::Ramper::apply(zero, w, top, effInt(kDirZero) == 0);
        if (effBool(kDipRegen)) regen = ghz::Ramper::apply(regen, w, top, effInt(kDirRegen) == 0);
        if (effBool(kDipRate)) rate = ghz::Ramper::apply(rate, w, top, effInt(kDirRate) == 0);
        if (effBool(kDipWidth)) width = ghz::Ramper::apply(width, w, top, effInt(kDirWidth) == 0);
        if (effBool(kDipShift)) shift = ghz::Ramper::apply(shift, w, top, effInt(kDirShift) == 0);
    }

    // Parameters that a preset slot stores: everything that shapes the sound, not the footswitches, the toggle itself,
    // the save buttons or the MIDI channel.
    static bool inPreset(int i)
    {
        return i != kTap && i != kEngage && i != kPreset && i != kMidiCh && i != kSaveL && i != kSaveR;
    }

    // ----- effective values: the parameters, except where a recalled preset slot still holds them -------------
    float eff(int i) const { return param(i).toPlain(eff_[i].load(std::memory_order_relaxed)); }
    int effInt(int i) const { return (int)std::lround(eff(i)); }
    bool effBool(int i) const { return eff(i) >= 0.5f; }

    // Audio thread only. The preset toggle, the pedal's way: moving it to L or R plays that slot's values without
    // moving any control; each held value is released as soon as its own control is touched. LIVE releases them all.
    void updatePresetHold()
    {
        for (int k = 0; k < 2; ++k)
        {
            const int p = k == 0 ? kSaveL : kSaveR;
            const float sv = getNormalised(p);
            if (sv == lastSave_[k]) continue;
            lastSave_[k] = sv;
            for (int i = 0; i < kNumParams; ++i) slots_[k].v[i].store(inPreset(i) ? eff_[i].load() : 0.0f);
            slots_[k].valid.store(true);
        }
        const int pr = getInt(kPreset);
        if (pr != lastPreset_)
        {
            lastPreset_ = pr;
            const bool recall = pr != 1 && slots_[pr == 0 ? 0 : 1].valid.load();
            for (int i = 0; i < kNumParams; ++i)
            {
                const bool hold = recall && inPreset(i);
                held_[i].store(hold);
                if (hold) { eff_[i].store(slots_[pr == 0 ? 0 : 1].v[i].load()); heldAt_[i] = getNormalised(i); }
            }
        }
        for (int i = 0; i < kNumParams; ++i)
        {
            const float cur = getNormalised(i);
            if (held_[i].load(std::memory_order_relaxed))
            {
                if (cur == heldAt_[i]) continue;          // control untouched: the slot keeps playing
                held_[i].store(false, std::memory_order_relaxed);
            }
            eff_[i].store(cur, std::memory_order_relaxed);
        }
    }

    void audioReset()
    {
        engine_.reset();
        ramper_.reset();
        prevEngage_ = getBool(kEngage);
        if (prevEngage_) ramper_.trigger();
        lastTapN_ = getNormalised(kTap);
        lastTapTime_ = -10.0;
        rateTapSec_ = rampTapSec_ = 0.0;
        lastSave_[0] = getNormalised(kSaveL); lastSave_[1] = getNormalised(kSaveR);
        lastPreset_ = getInt(kPreset);           // a loaded or restored toggle position recalls nothing by itself
        for (int i = 0; i < kNumParams; ++i) { held_[i].store(false); eff_[i].store(getNormalised(i)); }
    }

    void applyStaged()
    {
        for (int k = 0; k < 2; ++k)
        {
            for (int i = 0; i < kNumParams; ++i) slots_[k].v[i].store(staged_.v[k][i]);
            slots_[k].valid.store(staged_.valid[k]);
        }
        for (int i = 0; i < kNumParams; ++i)
        {
            const bool hold = staged_.held[i] && inPreset(i);
            held_[i].store(hold);
            if (hold) { eff_[i].store(staged_.heldV[i]); heldAt_[i] = getNormalised(i); }
        }
    }

    // ----- factory programs ------------------------------------------------------------------------------------
    // Shape B indices: 0 Square, 1 Tri, 2 Sine. Polarity dip: 0 negative (the pedal's default), 1 positive.
    // Zero: 90 is the zero point. Clock Div: 0 4 Bars, 1 2 Bars, 2 1 Bar, 3 Half, 4 Quarter ...
    void addPrograms()
    {
        std::vector<float> def((size_t)numParams());
        for (int i = 0; i < numParams(); ++i) def[(size_t)i] = param(i).def;
        struct KV { int p; float v; };
        auto prog = [&](const char* name, std::initializer_list<KV> kv) {
            std::vector<float> v = def;
            for (const KV& x : kv) v[(size_t)x.p] = x.v;
            addProgram(name, v);
        };
        prog("Init", {});                                                       // a slow negative jet sweep: plays with 6 knobs
        prog("Through The Zero", { { kZero, 84 }, { kWidth, 64 }, { kRate, 30 }, { kRegen, 40 } });
        prog("Jet Overhead", { { kZero, 18 }, { kWidth, 112 }, { kRegen, 98 }, { kRate, 24 }, { kDipPolarity, 1 } });
        prog("Positive Glow", { { kZero, 66 }, { kWidth, 74 }, { kRegen, 64 }, { kRate, 38 }, { kDipPolarity, 1 } });
        prog("Slow Tide", { { kZero, 88 }, { kWidth, 120 }, { kRegen, 30 }, { kRate, 10 }, { kShapeA, 1 }, { kShapeB, 1 } });
        prog("Haunted Chorus", { { kZero, 0 }, { kWidth, 52 }, { kRegen, 0 }, { kRate, 62 }, { kMix, 70 }, { kSpread, 127 },
                                 { kDipPolarity, 1 } });
        prog("Seasick Warble", { { kZero, 8 }, { kWidth, 46 }, { kRegen, 10 }, { kRate, 86 }, { kMix, 90 }, { kDipPolarity, 1 } });
        prog("Whale Call", { { kZero, 100 }, { kWidth, 54 }, { kRegen, 118 }, { kRate, 18 }, { kLevel, 78 } });
        prog("Metal Ghost", { { kZero, 92 }, { kWidth, 8 }, { kRegen, 108 }, { kRate, 30 }, { kDipPolarity, 1 }, { kLevel, 88 } });
        prog("Square Haunt", { { kZero, 72 }, { kWidth, 64 }, { kRegen, 70 }, { kRate, 58 }, { kShapeA, 2 }, { kShapeB, 0 } });
        prog("Lopsided Swoop", { { kZero, 60 }, { kWidth, 100 }, { kRegen, 60 }, { kRate, 46 }, { kShift, 120 }, { kShapeA, 1 },
                                 { kShapeB, 1 } });
        prog("Wide Jet", { { kZero, 20 }, { kWidth, 108 }, { kRegen, 90 }, { kRate, 28 }, { kSpread, 127 }, { kDipPolarity, 1 } });
        prog("Dark Tape Flange", { { kZero, 86 }, { kWidth, 58 }, { kRegen, 46 }, { kRate, 22 }, { kDamp, 80 } });
        prog("Bar Sweep (Sync)", { { kZero, 84 }, { kWidth, 70 }, { kRegen, 60 }, { kMidiClock, 1 }, { kClockDiv, 2 } });
        prog("Quarter Swirl (Sync)", { { kZero, 40 }, { kWidth, 60 }, { kRegen, 70 }, { kMidiClock, 1 }, { kClockDiv, 4 },
                                       { kDipPolarity, 1 }, { kSpread, 64 } });
        prog("Breathing Regen", { { kZero, 70 }, { kWidth, 80 }, { kRegen, 110 }, { kRate, 36 }, { kDipRegen, 1 }, { kDipBounce, 1 },
                                  { kDirRegen, 1 }, { kRamp, 50 }, { kLevel, 92 } });
        prog("Rising Ghost", { { kZero, 30 }, { kWidth, 40 }, { kRegen, 70 }, { kRate, 40 }, { kDipZero, 1 }, { kDipSweep, 1 },
                               { kRamp, 34 } });
        prog("Expression Sweep", { { kZero, 84 }, { kWidth, 127 }, { kRegen, 60 }, { kExpActive, 1 }, { kExpression, 64 } });
        // the BENT page
        prog("Bent: Starved Clock", { { kZero, 40 }, { kWidth, 80 }, { kRegen, 70 }, { kRate, 36 }, { kBend, 1 }, { kBClock, 74 } });
        prog("Bent: Thumb On The Reel", { { kZero, 80 }, { kWidth, 40 }, { kRegen, 50 }, { kRate, 20 }, { kBend, 1 }, { kBThumb, 84 } });
        prog("Bent: Howler", { { kZero, 92 }, { kWidth, 40 }, { kRegen, 96 }, { kRate, 26 }, { kBend, 1 }, { kBHowl, 70 }, { kLevel, 54 } });
        prog("Bent: Drunk Twin", { { kZero, 88 }, { kWidth, 30 }, { kRegen, 50 }, { kRate, 30 }, { kBend, 1 }, { kBDrift, 96 } });
        prog("Bent: Stair Sweep", { { kZero, 60 }, { kWidth, 110 }, { kRegen, 76 }, { kRate, 40 }, { kBend, 1 }, { kBDac, 92 },
                                    { kBWhine, 40 } });
        prog("Bent: Audio Cap", { { kZero, 50 }, { kWidth, 18 }, { kRegen, 40 }, { kRate, 30 }, { kBend, 1 }, { kBCap, 2 } });
    }

    ghz::Engine engine_;
    ghz::Ramper ramper_;
    double fs_ = 48000.0;
    bool prevEngage_ = true;
    // tap tempo
    int64_t sampleCount_ = 0;
    float lastTapN_ = 0.0f;
    double lastTapTime_ = -10.0, rateTapSec_ = 0.0, rampTapSec_ = 0.0;
    float rateAtTap_ = 0.0f, rampAtTap_ = 0.0f;
    // deferred prepare / reset (set from any thread, done on the audio thread)
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
    // preset slots: written by the audio thread, read by saveExtraState (UI thread)
    SlotA slots_[2];
    std::atomic<float> eff_[kNumParams];
    std::atomic<bool> held_[kNumParams];
    float heldAt_[kNumParams] = {};
    float lastSave_[2] = { 0.0f, 0.0f };
    int lastPreset_ = 1;
    // a loaded state, handed from loadExtraState (UI thread) to the audio thread
    enum { kStageIdle, kStageWriting, kStageReady, kStageReading };
    Staged staged_{};
    std::atomic<int> stage_{ kStageIdle };
};

GC_PLUGIN_ENTRY(Ghostz)
