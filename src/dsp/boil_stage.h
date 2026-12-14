// TENEBRAE - Pole B "BOIL / SUB / FOLD" synth-fuzz (header only).
//
// Iteration 3C: the whole stage runs inside the single shared HIIR domain
// (hiir_domain.h). processOs() receives and returns oversampled buffers, so
// every linear section is designed at the OS rate and there is no private
// up/down-sampler:
//   BOIL - ADAA1 pinch/flatten + starved voltage-sag rail + sputter gate;
//   SUB  - detector Pre-LPF, adaptive Schmitt + polyBLEP CD4013 divider,
//          resonant LPF, harmonic weight and +1 oct rectifier with a 4-pole
//          ADV_SUB_HPF guard;
//   FOLD - pre-fold 2.4 kHz conditioning LPF + bounded sine multi-folder
//          (k = 1.2..3.4) with ADAA1 in double, smoothed by a 5.2 kHz ceiling.
// The class also owns the LR4 CORE split and the tonal tone/dc smoothening.
#pragma once

#include "fast_math.h"
#include "parameter_registry.h"
#include "register_brain.h"
#include "zdf_svf.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <vector>

namespace tenebrae
{

namespace detail
{
inline double boilClampAntiderivative(double u) noexcept
{
    if (u < -1.0)
        return -u - 0.5;
    if (u <= 1.0)
        return 0.5 * u * u;
    return u - 0.5;
}

inline double polyBlep(double t, double dt) noexcept
{
    if (dt <= 0.0)
        return 0.0;
    if (t < dt)
    {
        const double u = t / dt;
        return u + u - u * u - 1.0;
    }
    if (t > 1.0 - dt)
    {
        const double u = (t - 1.0) / dt;
        return u * u + u + u + 1.0;
    }
    return 0.0;
}
} // namespace detail

class BoilStage
{
public:
    void prepare(double sampleRate, int maxBlockSize, int numChannels)
    {
        fs_ = sampleRate > 0.0 ? sampleRate : 48000.0;
        maxBlock_ = std::max(1, maxBlockSize);
        channels_ = std::clamp(numChannels, 1, 2);
        reset();
    }

    void reset()
    {
        for (auto& ch : state_)
            resetChannel(ch);
    }

    void setToneBypass(bool bypass) noexcept { toneBypass_ = bypass; }

    void configure(const ParameterSnapshot& snapshot, const RegisterControls& controls, int factor,
                   bool unityTrim = true)
    {
        mode_ = std::clamp(snapshot.choice(Param::CORE_FUZZ_MODE), 0, 2);
        b_ = std::clamp(static_cast<double>(snapshot[Param::CORE_BOIL]) / 100.0, 0.0, 1.0);
        w_ = std::clamp(static_cast<double>(snapshot[Param::CORE_WEIGHT]) / 100.0, 0.0, 1.0);
        c_ = std::clamp(static_cast<double>(snapshot[Param::CORE_CORE]) / 100.0 + controls.coreBoost, 0.0, 1.0);
        vNom_ = std::max(0.25, static_cast<double>(snapshot[Param::ADV_STARVE_VOLT]) / 100.0);
        sputter_ = std::clamp(static_cast<double>(snapshot[Param::ADV_SPUTTER_GATE]) / 100.0, 0.0, 1.0);
        subHpf_ = std::clamp(static_cast<double>(snapshot[Param::ADV_SUB_HPF]), 36.0, 80.0);
        subOct_ = std::clamp(static_cast<double>(snapshot[Param::ADV_SUB_OCT_UP]) / 100.0, 0.0, 1.0);
        foldSym_ = std::clamp(static_cast<double>(snapshot[Param::ADV_FOLD_SYM]) / 100.0, -1.0, 1.0);
        xover_ = std::clamp(static_cast<double>(snapshot[Param::ADV_CORE_XOVER]), 250.0, 1400.0);
        toneHz_ = static_cast<double>(snapshot[Param::ADV_FUZZ_TONE]);
        gainDb_ = static_cast<double>(snapshot[Param::ADV_BOIL_GAIN]);
        // Static parametric output trim (unity compensation of Pole B): no
        // dynamic AGC/compressor. BOIL 0..-4.5 dB, SUB 0..-2.5 dB,
        // FOLD 0..-7.5 dB smoothly scaled by CORE_BOIL (b_ 0..1).
        // When the Top Bar trim toggle is OFF, the trim is bypassed and the
        // stage delivers its raw boost into the amp.
        const double poleBTrimDb = unityTrim
                                       ? ((mode_ == 0) ? 4.5 : (mode_ == 1) ? 2.5 : 7.5)
                                       : 0.0;
        gainLin_ = detail::exp10Db(gainDb_ - b_ * poleBTrimDb);
        guard_ = controls.guard;
        f0_ = controls.f0Hz;
        clipScale_ = controls.clipScale;
        starveScale_ = controls.starveScale;
        railBoost_ = controls.railBoost;

        factor_ = (factor == 2) ? 2 : 4;
        fsOs_ = fs_ * static_cast<double>(factor_);
        envAtt_ = 1.0 - std::exp(-1.0 / (0.0025 * fs_));
        envRel_ = 1.0 - std::exp(-1.0 / ((0.030 + 0.130 * (1.0 - b_)) * fs_));
        sagCoeff_ = 1.0 - std::exp(-1.0 / ((0.002 + 0.004 * (1.0 - b_)) * fs_));
        recCoeff_ = 1.0 - std::exp(-1.0 / ((0.030 + 0.130 * (1.0 - b_)) * fs_));
        gateAtt_ = 1.0 - std::exp(-1.0 / (0.002 * fs_));
        gateRel_ = 1.0 - std::exp(-1.0 / (0.020 * fs_));
        subAtt_ = 1.0 - std::exp(-1.0 / (0.0008 * fs_));
        subRel_ = 1.0 - std::exp(-1.0 / (0.030 * fs_));
        const double thrDb = -60.0 + 36.0 * sputter_ + 12.0 * w_;
        openThr_ = std::pow(10.0, (thrDb + 4.0 + 2.0 * sputter_) / 20.0);
        closeThr_ = std::pow(10.0, thrDb / 20.0);
        pinch_ = 0.35 * (w_ - 0.30) + 0.15 * foldSym_;
        pinchFp_ = detail::fastTanh(pinch_);
        pinchRaw_ = 0.70 * pinchFp_ + 0.30 * std::clamp(pinch_, -1.0, 1.0);
        subWLow_ = std::clamp(0.5 * (1.0 - std::tanh((std::clamp(f0_, 20.0, 1000.0) - 58.0) / 2.0)) + guard_,
                              0.0, 1.0);
        harmBias_ = 0.35;
        harmBiasTanh_ = detail::fastTanh(harmBias_);
        foldK_ = 1.2 + 2.2 * w_;
        foldPreHz_ = 2000.0;
        toneCut_ = (mode_ == 2) ? std::min(toneHz_, 4600.0) : toneHz_;
        const double toneQ = (mode_ == 0 && toneCut_ < 1200.0)
                                 ? (1.05 + 0.40 * w_)
                                 : (0.90 + 0.15 * w_);
        toneStages_ = (mode_ == 2 || (mode_ == 0 && toneCut_ < 1200.0)) ? 2 : 1;
        if (f0_ > 20.0)
            subIncDefault_ = 0.5 * std::clamp(f0_, 20.0, 800.0) / fsOs_;
        for (auto& ch : state_)
        {
            configureBaseChannel(ch, fs_);
            configureOsChannel(ch, fsOs_, toneQ);
        }
        rebuildFoldTable();
    }

    // Base-rate linear pre-filter: ADV pre-HPF, LR4 CORE split and the
    // linear CORE branch that is re-added after the shared down-sampler.
    void processBase(int channel, const float* in, float* out, float* coreOut, int numSamples) noexcept
    {
        const int ch = std::clamp(channel, 0, channels_ - 1);
        auto& st = state_[static_cast<std::size_t>(ch)];
        for (int i = 0; i < numSamples; ++i)
        {
            const double xb = st.preHpf.process(static_cast<double>(in[i]));
            double uB = xb;
            double core = 0.0;
            if (c_ > 1e-6)
            {
                const double lp = st.coreLp2.process(st.coreLp1.process(xb));
                const double hp = st.coreHp2.process(st.coreHp1.process(xb));
                uB = lp + (1.0 - c_) * hp;
                core = st.coreLp.process(st.coreBell.process(st.coreHpf.process(hp)));
                core = 0.5 * (core + st.corePrev);
                st.corePrev = core;
            }
            out[i] = static_cast<float>(uB);
            coreOut[i] = static_cast<float>(c_ * core);
        }
    }

    // Oversampled non-linear core: BOIL / SUB / FOLD plus the fuzz-sine tone
    // smoothing (the DC blocker and CORE re-add live at the base rate).
    void processOs(int channel, const float* in, float* out, int osSamples) noexcept
    {
        const int ch = std::clamp(channel, 0, channels_ - 1);
        auto& st = state_[static_cast<std::size_t>(ch)];
        const bool splitBoil = (mode_ == 0 && b_ >= 1e-6);
        for (int i = 0; i < osSamples; ++i)
        {
            double wet;
            if (splitBoil)
            {
                // Only the aliasing-critical ADAA1 pinch runs at 4x; the
                // feed-forward starve/rail stage is applied after downsampling.
                wet = boilAdaa(st, static_cast<double>(in[i]));
            }
            else
            {
                wet = nonlinear(st, static_cast<double>(in[i]));
                if (!toneBypass_)
                {
                    wet = st.tone.process(wet);
                    if (toneStages_ > 1)
                        wet = st.tone2.process(wet);
                }
                wet *= gainLin_;
            }
            out[i] = static_cast<float>(wet);
        }
    }

    // Base-rate BOIL starvation / sputter / soft-clip stage (feed-forward;
    // the aliasing-critical pinch already ran at 4x).
    void processPostBase(int channel, float* io, int numSamples) noexcept
    {
        if (!(mode_ == 0 && b_ >= 1e-6))
            return;
        const int ch = std::clamp(channel, 0, channels_ - 1);
        auto& st = state_[static_cast<std::size_t>(ch)];
        for (int i = 0; i < numSamples; ++i)
        {
            double wet = boilPost(st, static_cast<double>(io[i]));
            if (!toneBypass_)
            {
                wet = st.tone.process(wet);
                if (toneStages_ > 1)
                    wet = st.tone2.process(wet);
            }
            wet *= gainLin_;
            io[i] = static_cast<float>(wet);
        }
    }

private:
    struct ChannelState
    {
        ZdfSvf preHpf;
        ZdfSvf coreLp1;
        ZdfSvf coreLp2;
        ZdfSvf coreHp1;
        ZdfSvf coreHp2;
        ZdfSvf coreHpf;
        ZdfSvf coreBell;
        ZdfSvf coreLp;
        ZdfSvf tone;
        ZdfSvf tone2;
        ZdfSvf dcA;
        ZdfSvf dcB;
        ZdfSvf foldPreA;
        ZdfSvf foldPreB;
        ZdfSvf boilDc;
        ZdfSvf subLp;
        ZdfSvf subDetLp;
        ZdfSvf subHpfA;
        ZdfSvf subHpfB;
        ZdfSvf subHpfOutA;
        ZdfSvf subHpfOutB;
        ZdfSvf subRes;
        ZdfSvf harmLp;
        ZdfSvf subOutLp;
        ZdfSvf subDc;
        double corePrev = 0.0;
        double outX1 = 0.0;
        double rail = 1.0;
        double envA = 0.0;
        double envR = 0.0;
        double gateGain = 0.0;
        double subEnv = 0.0;
        double subPhase = 0.5;
        double subInc = 0.0;
        double subPeriod = 0.0;
        long subSinceEdge = 0;
        bool subEdgePrimed = false;
        bool schmittHigh = false;
        bool sputterOpen = false;
        double foldXPrev = 0.0;
        bool foldPrimed = false;
        double boilUPrev = 0.0;
        bool boilPrimed = false;
    };

    void configureBaseChannel(ChannelState& ch, double fs)
    {
        ch.preHpf.setOnePoleHighpass((mode_ == 1) ? 28.0 : (55.0 + 30.0 * b_) * (1.0 + 0.5 * guard_), fs);
        ch.coreLp1.setLowpass(xover_, 0.7071067811865476, fs);
        ch.coreLp2.setLowpass(xover_, 0.7071067811865476, fs);
        ch.coreHp1.setHighpass(xover_, 0.7071067811865476, fs);
        ch.coreHp2.setHighpass(xover_, 0.7071067811865476, fs);
        ch.coreHpf.setHighpass(800.0, 0.7071067811865476, fs);
        ch.coreBell.setPeak(2200.0, 1.0, 3.0, fs);
        ch.coreLp.setLowpass(3000.0, 0.7071067811865476, fs);
    }

    void configureOsChannel(ChannelState& ch, double fs, double toneQ)
    {
        ch.tone.setLowpass(toneCut_, toneQ, fs);
        ch.tone2.setLowpass(toneCut_, toneQ * 0.95, fs);
        ch.dcA.setHighpass(20.0, 0.7071067811865476, fs);
        ch.dcB.setHighpass(20.0, 0.7071067811865476, fs);
        ch.foldPreA.setLowpass(foldPreHz_, 0.7071067811865476, fs);
        ch.foldPreB.setLowpass(foldPreHz_, 0.7071067811865476, fs);
        ch.boilDc.setHighpass(28.0, 0.7071067811865476, fs);
        ch.subLp.setLowpass(200.0, 0.7071067811865476, fs);
        ch.subDetLp.setOnePoleLowpass(370.0, fs);
        ch.subHpfA.setHighpass(subHpf_, 0.7071067811865476, fs);
        ch.subHpfB.setHighpass(subHpf_, 0.7071067811865476, fs);
        ch.subHpfOutA.setHighpass(subHpf_, 0.7071067811865476, fs);
        ch.subHpfOutB.setHighpass(subHpf_, 0.7071067811865476, fs);
        ch.subRes.setLowpass(170.0 + 90.0 * w_, 1.0 + 0.15 * w_, fs);
        ch.harmLp.setLowpass(220.0, 0.7071067811865476, fs);
        ch.subOutLp.setLowpass(240.0, 0.7071067811865476, fs);
        ch.subDc.setHighpass(20.0, 0.7071067811865476, fs);
    }

    static void resetChannel(ChannelState& ch) noexcept
    {
        ch.preHpf.reset();
        ch.coreLp1.reset();
        ch.coreLp2.reset();
        ch.coreHp1.reset();
        ch.coreHp2.reset();
        ch.coreHpf.reset();
        ch.coreBell.reset();
        ch.coreLp.reset();
        ch.tone.reset();
        ch.tone2.reset();
        ch.dcA.reset();
        ch.dcB.reset();
        ch.foldPreA.reset();
        ch.foldPreB.reset();
        ch.boilDc.reset();
        ch.subLp.reset();
        ch.subDetLp.reset();
        ch.subHpfA.reset();
        ch.subHpfB.reset();
        ch.subHpfOutA.reset();
        ch.subHpfOutB.reset();
        ch.subRes.reset();
        ch.harmLp.reset();
        ch.subOutLp.reset();
        ch.subDc.reset();
        ch.corePrev = 0.0;
        ch.outX1 = 0.0;
        ch.rail = 1.0;
        ch.envA = ch.envR = 0.0;
        ch.gateGain = 0.0;
        ch.subEnv = 0.0;
        ch.subPhase = 0.5;
        ch.subInc = 0.0;
        ch.subPeriod = 0.0;
        ch.subSinceEdge = 0;
        ch.subEdgePrimed = false;
        ch.schmittHigh = false;
        ch.sputterOpen = false;
        ch.foldXPrev = 0.0;
        ch.foldPrimed = false;
        ch.boilUPrev = 0.0;
        ch.boilPrimed = false;
    }

    void rebuildFoldTable()
    {
        if (std::fabs(foldK_ - foldKCache_) < 1e-4)
            return;
        foldKCache_ = foldK_;
        const int n = static_cast<int>(foldTable_.size()) - 1;
        const double du = 24.0 / static_cast<double>(n);
        const double foldBias = 2.5 * foldSym_;
        foldFq_ = std::sin(foldK_ * detail::kPi * std::tanh(foldBias));
        double acc = 0.0;
        const int zero = n / 2;
        foldTable_[static_cast<std::size_t>(zero)] = 0.0;
        for (int i = zero + 1; i <= n; ++i)
        {
            const double u0 = -12.0 + du * static_cast<double>(i - 1);
            const double u1 = -12.0 + du * static_cast<double>(i);
            acc += 0.5 * (std::sin(foldK_ * detail::kPi * std::tanh(u0)) +
                          std::sin(foldK_ * detail::kPi * std::tanh(u1))) * du;
            foldTable_[static_cast<std::size_t>(i)] = acc;
        }
        acc = 0.0;
        for (int i = zero - 1; i >= 0; --i)
        {
            const double u0 = -12.0 + du * static_cast<double>(i + 1);
            const double u1 = -12.0 + du * static_cast<double>(i);
            acc += 0.5 * (std::sin(foldK_ * detail::kPi * std::tanh(u0)) +
                          std::sin(foldK_ * detail::kPi * std::tanh(u1))) * (-du);
            foldTable_[static_cast<std::size_t>(i)] = acc;
        }
    }

    double foldPrimitive(double u) const noexcept
    {
        const double a = std::clamp((u + 12.0) * (static_cast<double>(foldTable_.size() - 1) / 24.0), 0.0,
                                    static_cast<double>(foldTable_.size() - 1));
        const auto i = static_cast<std::size_t>(a);
        const double frac = a - static_cast<double>(i);
        const double lo = foldTable_[i];
        const double hi = foldTable_[std::min(i + 1, foldTable_.size() - 1)];
        return lo * (1.0 - frac) + hi * frac - u * foldFq_;
    }

    static double boilRaw(double u) noexcept
    {
        return 0.70 * detail::fastTanh(u) + 0.30 * std::clamp(u, -1.0, 1.0);
    }

    static double boilPrimitive(double u) noexcept
    {
        return 0.70 * detail::fastLogCosh(u) + 0.30 * detail::boilClampAntiderivative(u);
    }

    double nonlinear(ChannelState& st, double x) noexcept
    {
        if (b_ < 1e-6)
            return x;
        if (mode_ == 1)
            return subMode(st, x);
        if (mode_ == 2)
            return foldMode(st, x);
        return x;
    }

    double boilAdaa(ChannelState& st, double x) noexcept
    {
        const double gPre = (4.0 + 51.0 * b_) * clipScale_;
        const double u = gPre * x + pinch_;
        double f;
        if (!st.boilPrimed)
        {
            f = boilRaw(u) - pinchRaw_;
            st.boilPrimed = true;
        }
        else
        {
            const double du = u - st.boilUPrev;
            if (std::fabs(du) > 1e-6)
            {
                // ADAA1 of the zero-point-corrected pinch transfer:
                // F(u) = 0.70*log(cosh u) + 0.30*clampAD(u) - u*raw(pinch).
                const double f1 = boilPrimitive(u) - u * pinchRaw_;
                const double f0 = boilPrimitive(st.boilUPrev) - st.boilUPrev * pinchRaw_;
                f = (f1 - f0) / du;
            }
            else
            {
                f = boilRaw(0.5 * (u + st.boilUPrev)) - pinchRaw_;
            }
        }
        st.boilUPrev = u;
        return f;
    }

    double boilPost(ChannelState& st, double f) noexcept
    {
        f = st.boilDc.process(f);
        const double mag = std::fabs(f);
        st.envA += envAtt_ * (mag - st.envA);
        st.envR += envRel_ * (mag - st.envR);
        const double env = std::max(st.envA, st.envR);

        const double vRest = std::max(0.06, vNom_ * (1.0 - 0.70 * b_)) * (1.0 + 0.6 * railBoost_);
        const double depth = b_ * (0.35 + 0.65 * w_) * starveScale_;
        const double envN = env / 0.20;
        const double envSat = envN / (1.0 + std::fabs(envN));
        const double vTgt = std::max(0.06, vRest * (1.0 - 0.80 * depth * envSat));
        const double coeff = vTgt < st.rail ? sagCoeff_ : recCoeff_;
        st.rail += coeff * (vTgt - st.rail);
        const double rail = std::max(0.06, st.rail);
        const double invRail = 1.0 / rail;
        const double beta = 0.25 * (1.0 - rail);
        const double g2 = 1.0 + 3.0 * w_;
        const double betaR = beta * invRail;
        const double stat = betaR / (1.0 + std::fabs(betaR));
        const double drive = (g2 * f + beta) * invRail;
        double y = rail * (drive / (1.0 + std::fabs(drive))) - rail * stat;

        if (env > openThr_)
            st.sputterOpen = true;
        else if (env < closeThr_)
            st.sputterOpen = false;
        const double gTarget = st.sputterOpen ? 1.0 : 0.0;
        st.gateGain += (gTarget > st.gateGain ? gateAtt_ : gateRel_) * (gTarget - st.gateGain);
        y *= st.gateGain;

        const double dz = 0.02 + 0.10 * sputter_ * w_;
        const double az = std::fabs(y) / dz;
        y *= az / (1.0 + az);
        return y;
    }

    double subMode(ChannelState& st, double x) noexcept
    {
        const double xHp = st.subHpfB.process(st.subHpfA.process(x));
        const double lp = st.harmLp.process(xHp);
        // Detector-only tracking Pre-LPF (audio path is untouched): keeps the
        // 1.5-4 kHz string clank from retriggering the flip-flop.
        const double det = st.subDetLp.process(lp);

        const double hyst = std::max(0.008, 0.25 * st.subEnv);
        bool risingEdge = false;
        if (det > hyst && !st.schmittHigh)
        {
            st.schmittHigh = true;
            risingEdge = true;
        }
        else if (det < -hyst)
        {
            st.schmittHigh = false;
        }

        const double mag = std::fabs(xHp);
        st.subEnv = (mag > st.subEnv) ? st.subEnv + subAtt_ * (mag - st.subEnv)
                                      : st.subEnv + subRel_ * (mag - st.subEnv);

        if (risingEdge)
        {
            if (st.subEdgePrimed)
            {
                const double period = std::max(2.0, static_cast<double>(st.subSinceEdge));
                st.subPeriod = period;
                st.subInc = 0.5 / period;
            }
            else
            {
                st.subEdgePrimed = true;
                st.subPhase = 0.5;
                st.subInc = subIncDefault_;
            }
            st.subSinceEdge = 0;
        }
        else
        {
            st.subSinceEdge += 1;
        }

        if (st.subInc > 0.0)
        {
            st.subPhase += st.subInc;
            if (st.subPhase >= 1.0)
                st.subPhase -= 1.0;
        }
        const double dt = st.subInc;
        double sq = (st.subPhase < 0.5) ? 1.0 : -1.0;
        sq += detail::polyBlep(st.subPhase, dt);
        double phase2 = st.subPhase + 0.5;
        if (phase2 >= 1.0)
            phase2 -= 1.0;
        sq -= detail::polyBlep(phase2, dt);

        const double square = sq * st.subEnv;
        const double sub = st.subRes.process(square);

        const double harm = detail::fastTanh(3.0 * lp + harmBias_) - harmBiasTanh_;
        double subMix = (1.0 - subWLow_) * sub + subWLow_ * harm;
        const double rect = st.subDc.process(std::fabs(xHp));
        subMix = (1.0 - subOct_) * subMix + subOct_ * rect;
        const double fuzz = detail::fastTanh((1.0 + 7.0 * b_) * xHp);
        double y = (1.0 - w_) * fuzz + w_ * subMix;
        y = st.subOutLp.process(y);
        y = st.subHpfOutB.process(st.subHpfOutA.process(y));
        return y;
    }

    double foldMode(ChannelState& st, double x) noexcept
    {
        const double xf = st.foldPreB.process(st.foldPreA.process(x));
        const double g = (1.5 + 10.5 * b_) * clipScale_;
        const double u = g * xf + 2.5 * foldSym_;
        const double f = std::sin(foldK_ * detail::kPi * std::tanh(u)) - foldFq_;
        if (!st.foldPrimed)
        {
            st.foldXPrev = u;
            st.foldPrimed = true;
            return f * 0.30;
        }
        const double du = u - st.foldXPrev;
        double y;
        if (std::fabs(du) > 1e-5)
            y = (foldPrimitive(u) - foldPrimitive(st.foldXPrev)) / du;
        else
            y = std::sin(foldK_ * detail::kPi * std::tanh(0.5 * (u + st.foldXPrev))) - foldFq_;
        st.foldXPrev = u;
        y *= 0.30;
        return y;
    }

    double fs_ = 48000.0;
    double fsOs_ = 192000.0;
    int maxBlock_ = 512;
    int channels_ = 2;
    int factor_ = 4;
    int mode_ = 0;
    int toneStages_ = 1;
    double b_ = 0.5;
    double w_ = 0.5;
    double c_ = 0.5;
    double vNom_ = 0.7;
    double sputter_ = 0.35;
    double subHpf_ = 38.0;
    double subOct_ = 0.35;
    double foldSym_ = 0.0;
    double xover_ = 650.0;
    double toneHz_ = 4500.0;
    double toneCut_ = 4500.0;
    double foldPreHz_ = 2000.0;
    double gainDb_ = 0.0;
    double gainLin_ = 1.0;
    double guard_ = 0.0;
    double f0_ = 0.0;
    double clipScale_ = 1.0;
    double starveScale_ = 1.0;
    double railBoost_ = 0.0;
    double tol_ = 0.001;
    double foldK_ = 1.2;
    double foldKCache_ = -1.0;
    double foldFq_ = 0.0;
    double envAtt_ = 0.01, envRel_ = 0.001, sagCoeff_ = 0.01, recCoeff_ = 0.001;
    double gateAtt_ = 0.01, gateRel_ = 0.001, openThr_ = 0.0, closeThr_ = 0.0;
    double pinch_ = 0.0, pinchFp_ = 0.0, pinchRaw_ = 0.0, subWLow_ = 0.0, harmBias_ = 0.35, harmBiasTanh_ = 0.34;
    double subAtt_ = 0.01, subRel_ = 0.001, subIncDefault_ = 0.0;
    std::array<double, 4097> foldTable_ {};
    bool toneBypass_ = false;
    std::array<ChannelState, 2> state_ {};
};

} // namespace tenebrae
