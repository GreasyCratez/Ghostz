// DSP tests for src/ghost_engine.h (no plugin framework). Build: python tools/run_tests.py (or tools/build_all.py).
#include "ghost_engine.h"
#include "ghost_params.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <functional>
#include <memory>
#include <vector>

using namespace ghz;
static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static const float FS = 48000.0f;
static const int B = 128;

struct Run
{
    std::unique_ptr<Engine> e{ new Engine() };
    std::vector<float> L, R;
    explicit Run(const Settings& s) { e->set(s); e->prepare(FS); }
    void feed(int n, const std::function<float(int)>& f, const Settings& s, const std::function<float(int)>& fr = nullptr)
    {
        L.assign((size_t)n, 0.0f); R.assign((size_t)n, 0.0f);
        std::vector<float> a(B), b(B), oa(B), ob(B);
        for (int i = 0; i < n; i += B)
        {
            const int m = std::min(B, n - i);
            for (int k = 0; k < m; ++k) { a[k] = f(i + k); b[k] = fr ? fr(i + k) : a[k]; }
            e->set(s);
            e->process(a.data(), b.data(), oa.data(), ob.data(), m);
            for (int k = 0; k < m; ++k) { L[i + k] = oa[k]; R[i + k] = ob[k]; }
        }
    }
    float rms(const std::vector<float>& x, int from, int to) const
    {
        double s = 0;
        for (int i = from; i < to; ++i) s += (double)x[i] * x[i];
        return (float)std::sqrt(s / std::max(1, to - from));
    }
    float rms(int from, int to) const { return std::sqrt(0.5f * (rms(L, from, to) * rms(L, from, to) + rms(R, from, to) * rms(R, from, to))); }
    bool finite(float lim = 1.0001f) const
    {
        for (size_t i = 0; i < L.size(); ++i)
            if (!std::isfinite(L[i]) || !std::isfinite(R[i]) || std::fabs(L[i]) > lim || std::fabs(R[i]) > lim) return false;
        return true;
    }
    // RMS envelope in windows of w samples
    std::vector<float> env(const std::vector<float>& x, int w) const
    {
        std::vector<float> o;
        for (size_t i = 0; i + (size_t)w <= x.size(); i += (size_t)w) o.push_back(rms(x, (int)i, (int)i + w));
        return o;
    }
};

static float db(float a, float b) { return 20.0f * std::log10(std::max(a, 1e-9f) / std::max(b, 1e-9f)); }
static std::function<float(int)> sine(float hz, float amp = 0.25f) { return [=](int i) { return amp * std::sin(2.0f * kPi * hz * (float)i / FS); }; }
static std::function<float(int)> noise(float amp = 0.25f)
{
    auto r = std::make_shared<Rng>(77u);
    return [=](int) { return amp * r->next(); };
}
// "Music": noise through a 1-pole low-pass at 1.5 kHz (most energy low, like a mix), RMS about 0.12
static std::function<float(int)> warmNoise()
{
    auto r = std::make_shared<Rng>(91u);
    auto lp = std::make_shared<float>(0.0f);
    const float a = 1.0f - std::exp(-2.0f * kPi * 1500.0f / FS);
    return [=](int) { *lp += (0.9f * r->next() - *lp) * a; return *lp; };
}
static float corr(const std::vector<float>& a, const std::vector<float>& b, size_t from = 0)
{
    double ma = 0, mb = 0; size_t n = std::min(a.size(), b.size());
    for (size_t i = from; i < n; ++i) { ma += a[i]; mb += b[i]; }
    ma /= (double)(n - from); mb /= (double)(n - from);
    double sab = 0, saa = 0, sbb = 0;
    for (size_t i = from; i < n; ++i) { sab += (a[i] - ma) * (b[i] - mb); saa += (a[i] - ma) * (a[i] - ma); sbb += (b[i] - mb) * (b[i] - mb); }
    return (float)(sab / std::sqrt(std::max(1e-20, saa * sbb)));
}

int main()
{
    const int N = (int)FS * 4;
    const int D0 = (int)std::lround(kRefMs * 0.001f * FS);

    // --- 1. Bypass: the input, bit for bit ------------------------------------------------------------------------
    {
        Settings s; s.engage = false; s.regen = 127; s.bend = true; s.bHowl = 127;
        std::vector<float> x((size_t)N); auto in = noise(0.5f); for (int i = 0; i < N; ++i) x[(size_t)i] = in(i);
        Run r(s); r.feed(N, [&](int i) { return x[(size_t)i]; }, s);
        bool same = true;
        for (int i = 0; i < N; ++i) if (r.L[i] != x[(size_t)i] || r.R[i] != x[(size_t)i]) { same = false; break; }
        CHECK(same, "bypass is not the input bit for bit");
    }

    // --- 2. Mix 0: the reference line alone (the preamp + damp, D0 samples late) -------------------------------------
    {
        Settings s; s.mix = 0; s.damp = 0; s.regen = 0;
        Run r(s); r.feed(4096, [](int i) { return i == 100 ? 0.5f : 0.0f; }, s);
        int pk = 0; for (int i = 0; i < 4096; ++i) if (std::fabs(r.L[i]) > std::fabs(r.L[pk])) pk = i;
        CHECK(std::abs(pk - (100 + D0)) <= 1, "mix 0: impulse peak at %d, expected %d", pk, 100 + D0);
        std::printf("reference line: %d samples (%.2f ms)\n", D0, (double)(D0 * 1000.0f / FS));
    }

    // --- 3. The zero point: negative polarity cancels, positive doubles --------------------------------------------
    {
        Settings s; s.mix = 127; s.zero = kZeroKnob; s.width = 0; s.regen = 0; s.positive = false; s.damp = 0;
        Run r(s); r.feed(N, noise(), s);
        const float in = 0.25f / std::sqrt(3.0f);
        const float g = db(r.rms(9600, N), in);
        std::printf("zero point, negative: %+.1f dB vs input\n", (double)g);
        CHECK(g < -60.0f, "negative polarity at the zero point does not cancel: %+.1f dB", (double)g);
        s.positive = true;
        Run q(s); q.feed(N, noise(), s);
        const float gp = db(q.rms(9600, N), in);
        s.mix = 0;
        Run m0(s); m0.feed(N, noise(), s);
        const float gm = db(q.rms(9600, N), m0.rms(9600, N));
        std::printf("zero point, positive: %+.2f dB vs mix 0 (expected +3.01)\n", (double)gm);
        CHECK(std::fabs(gm - 3.01f) < 0.1f, "positive polarity at the zero point: %+.2f dB vs mix 0", (double)gm);
        (void)gp;
    }

    // --- 4. ZERO and WIDTH, measured: the swept line's offset ---------------------------------------------------------
    {
        Settings s; s.width = 0; s.zero = 0;
        Run r(s); r.feed(9600, sine(200), s);
        CHECK(std::fabs(r.e->relDelayMs(0) - 7.0f) < 0.05f, "zero 0: %.3f ms, expected 7", (double)r.e->relDelayMs(0));
        s.zero = 127;
        Run q(s); q.feed(9600, sine(200), s);
        CHECK(std::fabs(q.e->relDelayMs(0) + 1.6f) < 0.05f, "zero 127: %.3f ms, expected -1.6", (double)q.e->relDelayMs(0));
        // fully clockwise with WIDTH up: the sweep crosses zero both ways
        s.zero = 127; s.width = 127; s.rate = 90;
        Run t(s);
        float lo = 1e9f, hi = -1e9f; int crossings = 0; float prev = 0.0f;
        std::vector<float> a(B, 0.0f), b(B, 0.0f), oa(B), ob(B);
        for (int i = 0; i < (int)FS * 4; i += B)
        {
            t.e->set(s); t.e->process(a.data(), b.data(), oa.data(), ob.data(), B);
            const float rel = t.e->relDelayMs(0);
            if (i > (int)FS / 2) { lo = std::min(lo, rel); hi = std::max(hi, rel); if ((rel > 0.0f) != (prev > 0.0f)) ++crossings; }
            prev = rel;
        }
        std::printf("zero 127, width 127: offset %.2f .. %.2f ms, %d zero crossings in 3.5 s at %.2f Hz\n", (double)lo, (double)hi,
                    crossings, (double)rateHz(90));
        CHECK(lo < -1.4f && hi > 5.5f && crossings >= 4, "the sweep does not pass through zero");
    }

    // --- 5. The comb, measured: 7 ms negative flange notches k / 7 ms, peaks between --------------------------------
    {
        Settings s; s.mix = 127; s.zero = 0; s.width = 0; s.regen = 0; s.damp = 0;
        const float T = (float)D0 / FS + 0.007f;   // not used: the comb depends on the lines' DIFFERENCE only
        (void)T;
        Run a(s); a.feed(N, sine(1000.0f / 7.0f), s);       // a notch (k = 1)
        Run b(s); b.feed(N, sine(1000.0f / 14.0f), s);      // a peak (k = 1/2)
        const float n1 = a.rms(9600, N), p1 = b.rms(9600, N);
        std::printf("negative comb at 7 ms: 142.9 Hz %.1f dB below 71.4 Hz\n", (double)db(p1, n1));
        CHECK(db(p1, n1) > 30.0f, "no comb notch at 1 / 7 ms");
        s.positive = true;                                   // positive: the notch moves to the half-way point
        Run c(s); c.feed(N, sine(1000.0f / 14.0f), s);
        Run d(s); d.feed(N, sine(1000.0f / 7.0f), s);
        CHECK(db(d.rms(9600, N), c.rms(9600, N)) > 30.0f, "positive comb: no notch at 1 / 14 ms");
    }

    // --- 6. RATE and the wave ---------------------------------------------------------------------------------------
    {
        Settings s; s.rate = 64;
        Run r(s); r.feed((int)FS, sine(300), s);
        const double cycles = r.e->phase();
        CHECK(std::fabs(r.e->rateHzNow() - rateHz(64)) < 1e-4f, "rate");
        CHECK(std::fabs(cycles - std::fmod((double)rateHz(64), 1.0)) < 0.01, "phase after 1 s: %.4f", cycles);
        CHECK(std::fabs(waveAt(0.5f, 0.5f, kSine, kSine) - 1.0f) < 1e-4f && std::fabs(waveAt(0.0f, 0.5f, kSine, kSine)) < 1e-4f, "wave ends");
        CHECK(std::fabs(waveAt(0.25f, 0.5f, kTri, kTri) - 0.5f) < 1e-4f, "triangle mid");
        CHECK(waveAt(0.01f, 0.5f, kSquare, kSquare) == 1.0f && waveAt(0.51f, 0.5f, kSquare, kSquare) == 0.0f, "square halves");
        CHECK(std::fabs(shiftSplit(0) - 0.05f) < 1e-4f && std::fabs(shiftSplit(64) - 0.5f) < 1e-4f && std::fabs(shiftSplit(127) - 0.95f) < 1e-4f, "shift");
        // SPREAD: the right channel's sweep runs half a cycle behind at full
        Settings w; w.spread = 127; w.zero = 20; w.width = 127; w.rate = 100;
        Run q(w); q.feed(N, noise(), w);
        CHECK(corr(q.L, q.R, 9600) < 0.9f, "spread 127: the sides are still the same (corr %.3f)", (double)corr(q.L, q.R, 9600));
        Settings m; m.spread = 0;
        Run z(m); z.feed(N, noise(), m);
        CHECK(corr(z.L, z.R, 9600) > 0.9999f, "spread 0: the sides differ");
    }

    // --- 7. REGEN: rings, self-oscillates near the top, never runs away ----------------------------------------------
    {
        for (float rg : { 0.0f, 60.0f, 100.0f, 127.0f })
            for (bool pos : { false, true })
            {
                Settings s; s.regen = rg; s.positive = pos; s.zero = 100; s.width = 30;
                Run r(s); r.feed((int)FS * 6, [](int i) { return i < 4800 ? 0.9f * std::sin(0.05f * (float)i) : 0.0f; }, s);
                const float tail = r.rms((int)FS * 5, (int)FS * 6);
                std::printf("regen %3.0f %s: tail after 5 s %.2e\n", (double)rg, pos ? "pos" : "neg", (double)tail);
                CHECK(r.finite(), "regen %.0f: not finite or over 1", (double)rg);
                if (rg <= 60.0f) CHECK(tail < 1e-4f, "regen %.0f: the tail does not die", (double)rg);
            }
    }

    // --- 8. Bend Off is the stock pedal, bit for bit ------------------------------------------------------------------
    for (int shape = 0; shape < 3; ++shape)
        for (bool pos : { false, true })
        {
            Settings a; a.shapeA = shape; a.shapeB = 2 - shape; a.positive = pos; a.regen = 100; a.zero = 110; a.width = 110; a.rate = 80;
            a.spread = 64;
            Settings b = a; b.bClock = 90; b.bThumb = 127; b.bHowl = 80; b.bDrift = 50; b.bWhine = 127; b.bDac = 99; b.bCap = 2;
            Run ra(a), rb(b);
            ra.feed(N, noise(), a); rb.feed(N, noise(), b);
            bool same = true;
            for (int i = 0; i < N; ++i) if (ra.L[i] != rb.L[i] || ra.R[i] != rb.R[i]) { same = false; break; }
            CHECK(same, "Bend Off is not the stock output (shape %d pol %d)", shape, (int)pos);
            // Bend On with every knob at 0 and the cap on Stock: also stock
            Settings c = a; c.bend = true;
            Run rc(c); rc.feed(N, noise(), c);
            bool same2 = true;
            for (int i = 0; i < N; ++i) if (ra.L[i] != rc.L[i] || ra.R[i] != rc.R[i]) { same2 = false; break; }
            CHECK(same2, "Bend On at zero is not the stock output");
        }

    // --- 9. Bends, each at full and all together: bounded, and they do something ---------------------------------------
    {
        Settings base; base.regen = 100; base.zero = 80; base.width = 90; base.rate = 70;
        Run ref(base); ref.feed(N, noise(0.5f), base);
        const char* names[7] = { "Clock", "Thumb", "Howl", "Drift", "Whine", "DAC", "Cap Audio" };
        for (int k = 0; k < 7; ++k)
        {
            Settings s = base; s.bend = true;
            float* knobs[6] = { &s.bClock, &s.bThumb, &s.bHowl, &s.bDrift, &s.bWhine, &s.bDac };
            if (k < 6) *knobs[k] = 127; else s.bCap = 2;
            Run r(s); r.feed(N, noise(0.5f), s);
            CHECK(r.finite(), "bend %s at full: not finite or over 1", names[k]);
            double diff = 0;
            for (int i = 9600; i < N; ++i) diff += std::fabs(r.L[i] - ref.L[i]);
            CHECK(diff / (N - 9600) > 1e-3, "bend %s does nothing", names[k]);
        }
        for (int cap = 0; cap < 3; ++cap)
        {
            Settings s = base; s.bend = true; s.regen = 127; s.bCap = cap;
            s.bClock = 127; s.bThumb = 127; s.bHowl = 127; s.bDrift = 127; s.bWhine = 127; s.bDac = 127; s.shapeA = kSquare;
            Run r(s); r.feed(N, noise(0.9f), s);
            CHECK(r.finite(), "bends at full, cap %d: not finite or over 1", cap);
        }
    }

    // --- 10. Ramper -----------------------------------------------------------------------------------------------------
    {
        Ramper rp; rp.trigger();
        float w = 0.0f;
        for (int i = 0; i < 100; ++i) w = rp.advance(0.01, 127.0f, false, true);   // 0.1 s ramp, 1 s run
        CHECK(std::fabs(w - 1.0f) < 1e-6f, "ramp and hold");
        CHECK(Ramper::apply(40, 0, true, true) == 40 && Ramper::apply(40, 1, true, true) == 127, "sweep top rise");
        CHECK(Ramper::apply(40, 0, false, false) == 40 && Ramper::apply(40, 1, false, false) == 0, "sweep bottom fall");
    }

    // --- 11. Fuzz: random settings every block, 20 s ----------------------------------------------------------------
    {
        Rng rr(4242u);
        Settings s; Run r(s);
        const int n = (int)FS * 20;
        std::vector<float> a(B), bb(B), oa(B), ob(B);
        bool ok = true;
        auto in = noise(0.8f);
        for (int i = 0; i < n; i += B)
        {
            auto u = [&] { return rr.uni() * 127.0f; };
            if (rr.uni() < 0.3f)
            {
                s.level = u(); s.mix = u(); s.zero = u(); s.regen = u(); s.rate = u(); s.width = u(); s.shift = u();
                s.spread = u(); s.damp = u(); s.positive = rr.uni() < 0.5f;
                s.shapeA = (int)(rr.uni() * 2.99f); s.shapeB = (int)(rr.uni() * 2.99f);
                s.engage = rr.uni() < 0.85f; s.bend = rr.uni() < 0.5f;
                s.bClock = u(); s.bThumb = u(); s.bHowl = u(); s.bDrift = u(); s.bWhine = u(); s.bDac = u(); s.bCap = (int)(rr.uni() * 2.99f);
                s.periodSec = rr.uni() < 0.3f ? 0.02 + rr.uni() : 0.0;
                s.lockCycles = rr.uni() < 0.2f ? rr.uni() * 1000.0 : -1.0;
                s.direct = rr.uni() < 0.1f; s.directPos = rr.uni();
            }
            for (int k = 0; k < B; ++k) { a[k] = in(i + k); bb[k] = in(i + k + 7); }
            r.e->set(s);
            r.e->process(a.data(), bb.data(), oa.data(), ob.data(), B);
            for (int k = 0; k < B; ++k) if (!std::isfinite(oa[k]) || !std::isfinite(ob[k]) || std::fabs(oa[k]) > 1.0001f || std::fabs(ob[k]) > 1.0001f) ok = false;
        }
        CHECK(ok, "fuzz: output not finite or over 1");
    }

    // --- 12. Level: the defaults against bypass (noise) ---------------------------------------------------------------
    {
        Settings s; s.engage = false;
        Run by(s); by.feed(N, warmNoise(), s);
        s.engage = true;
        Run r(s); r.feed(N, warmNoise(), s);
        const float g = db(r.rms(9600, N), by.rms(9600, N));
        std::printf("Init vs bypass (warm noise): %+.2f dB\n", (double)g);
        for (bool pos : { false, true })
            for (float z : { 0.0f, 60.0f, 89.0f, 127.0f })
            {
                Settings m; m.positive = pos; m.zero = z;
                Run q(m); q.feed(N, warmNoise(), m);
                std::printf("  %s zero %3.0f: %+.2f dB vs bypass\n", pos ? "pos" : "neg", (double)z, (double)db(q.rms(9600, N), by.rms(9600, N)));
            }
        CHECK(g > -2.0f && g < 2.5f, "Init level %+.2f dB", (double)g);
    }

    // --- 13. CPU ------------------------------------------------------------------------------------------------------
    {
        Settings s; s.spread = 64; s.regen = 90; s.bend = true; s.bDrift = 60; s.bWhine = 30;
        Run r(s);
        const int n = (int)FS * 30;
        std::vector<float> a(B, 0.1f), bb(B, 0.1f), oa(B), ob(B);
        const auto t0 = std::chrono::steady_clock::now();
        for (int i = 0; i < n; i += B) r.e->process(a.data(), bb.data(), oa.data(), ob.data(), B);
        const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::printf("CPU: %.2f %% of one core (spread, regen, two bends) on this computer\n", 100.0 * sec / 30.0);
    }

    std::printf(fails ? "\n%d FAILED\n" : "\nall DSP tests passed\n", fails);
    return fails ? 1 : 0;
}
