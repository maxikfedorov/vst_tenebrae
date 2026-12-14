// TENEBRAE - Pole B "BOIL / SUB / FOLD" synth-fuzz (header only).
//
// Three heavy modes inside one 4x oversampled domain:
//   BOIL - two-stage pinch/flatten + starved voltage-sag rail + sputter gate;
//   SUB  - Schmitt + CD4013 flip-flop sub-octave, resonant LPF, harmonic weight
//          and a +1 oct rectifier, with a 4-pole ADV_SUB_HPF guard;
//   FOLD - bounded sine multi-folder (k = 1.2..4.2) with ADAA1 in double.
// The class also owns the LR4 CORE split and its phase-aligned linear branch.
#pragma once

#include "Downsampler2xSse.h"
#include "PolyphaseIir2Designer.h"
#include "Upsampler2xSse.h"

#include "fast_math.h"
#include "parameter_registry.h"
#include "register_brain.h"
#include "zdf_svf.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <memory>
#include <vector>

namespace tenebrae
{

namespace detail
{
class BoilHiirChain
{
public:
    static constexpr int kCoefs = 12;
    static constexpr double kTransition = 0.10;

    void init(bool fourX, int channels, int blockSize)
    {
        fourX_ = fourX;
        channels_ = channels;
        maxBlock_ = blockSize;
        double coefs[kCoefs];
        hiir::PolyphaseIir2Designer::compute_coefs_spec_order_tbw(coefs, kCoefs, kTransition);
        const int stages = fourX ? 2 : 1;
        ups_.clear();
        downs_.clear();
        for (int ch = 0; ch < channels; ++ch)
        {
            for (int s = 0; s < stages; ++s)
            {
                auto up = std::make_unique<hiir::Upsampler2xSse<kCoefs>>();
                up->set_coefs(coefs);
                up->clear_buffers();
                ups_.push_back(std::move(up));
                auto down = std::make_unique<hiir::Downsampler2xSse<kCoefs>>();
                down->set_coefs(coefs);
                down->clear_buffers();
                downs_.push_back(std::move(down));
            }
        }
        scratch_.assign(static_cast<std::size_t>(maxBlock_) * 4u, 0.0f);
    }

    void reset()
    {
        for (auto& up : ups_)
            up->clear_buffers();
        for (auto& down : downs_)
            down->clear_buffers();
        std::fill(scratch_.begin(), scratch_.end(), 0.0f);
    }

    void up(int ch, const float* in, int n, float* out) noexcept
    {
        const std::size_t base = static_cast<std::size_t>(ch) * (fourX_ ? 2u : 1u);
        if (!fourX_)
            ups_[base]->process_block(out, in, n);
        else
        {
            ups_[base]->process_block(scratch_.data(), in, n);
            ups_[base + 1]->process_block(out, scratch_.data(), n * 2);
        }
    }

    void down(int ch, const float* in, int n, float* out) noexcept
    {
        const std::size_t base = static_cast<std::size_t>(ch) * (fourX_ ? 2u : 1u);
        if (!fourX_)
            downs_[base]->process_block(out, in, n);
        else
        {
            downs_[base]->process_block(scratch_.data(), in, n * 2);
            downs_[base + 1]->process_block(out, scratch_.data(), n);
        }
    }

private:
    bool fourX_ = true;
    int channels_ = 1;
    int maxBlock_ = 512;
    std::vector<std::unique_ptr<hiir::Upsampler2xSse<kCoefs>>> ups_;
    std::vector<std::unique_ptr<hiir::Downsampler2xSse<kCoefs>>> downs_;
    std::vector<float> scratch_;
};
} // namespace detail

class BoilStage
{
public:
    void prepare(double sampleRate, int maxBlockSize, int numChannels)
    {
        fs_ = sampleRate > 0.0 ? sampleRate : 48000.0;
        maxBlock_ = std::max(1, maxBlockSize);
        channels_ = std::clamp(numChannels, 1, 2);
        chain2_.init(false, channels_, maxBlock_);
        chain4_.init(true, channels_, maxBlock_);
        baseU_.assign(static_cast<std::size_t>(maxBlock_), 0.0f);
        baseCore_.assign(static_cast<std::size_t>(maxBlock_), 0.0f);
        osBuf_.assign(static_cast<std::size_t>(maxBlock_) * 4u, 0.0f);
        stageBuf_.assign(static_cast<std::size_t>(maxBlock_) * 4u, 0.0f);
        outBuf_.assign(static_cast<std::size_t>(maxBlock_), 0.0f);
        for (auto& ch : state_)
        {
            ch.preHpf.setOnePoleHighpass(80.0, fs_);
            configureChannel(ch, fs_);
        }
        reset();
    }

    void reset()
    {
        chain2_.reset();
        chain4_.reset();
        std::fill(osBuf_.begin(), osBuf_.end(), 0.0f);
        std::fill(stageBuf_.begin(), stageBuf_.end(), 0.0f);
        for (auto& ch : state_)
            resetChannel(ch);
    }

    void configure(const ParameterSnapshot& snapshot, const RegisterControls& controls)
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
        gainLin_ = detail::exp10Db(gainDb_);
        guard_ = controls.guard;
        f0_ = controls.f0Hz;
        clipScale_ = controls.clipScale;
        starveScale_ = controls.starveScale;
        railBoost_ = controls.railBoost;

        factor_ = snapshot.choice(Param::ADV_OVERSAMPLING) == 0 ? 2 : 4;
        fsOs_ = fs_ * static_cast<double>(factor_);
        envAtt_ = 1.0 - std::exp(-1.0 / (0.0025 * fsOs_));
        envRel_ = 1.0 - std::exp(-1.0 / ((0.030 + 0.130 * (1.0 - b_)) * fsOs_));
        sagCoeff_ = 1.0 - std::exp(-1.0 / ((0.002 + 0.004 * (1.0 - b_)) * fsOs_));
        recCoeff_ = 1.0 - std::exp(-1.0 / ((0.030 + 0.130 * (1.0 - b_)) * fsOs_));
        gateAtt_ = 1.0 - std::exp(-1.0 / (0.002 * fsOs_));
        gateRel_ = 1.0 - std::exp(-1.0 / (0.020 * fsOs_));
        const double thrDb = -60.0 + 36.0 * sputter_ + 12.0 * w_;
        openThr_ = std::pow(10.0, (thrDb + 4.0 + 2.0 * sputter_) / 20.0);
        closeThr_ = std::pow(10.0, thrDb / 20.0);
        pinch_ = 0.35 * (w_ - 0.30) + 0.15 * foldSym_;
        pinchFp_ = detail::fastTanh(pinch_);
        subWLow_ = std::clamp(0.5 * (1.0 - std::tanh((std::clamp(f0_, 20.0, 1000.0) - 58.0) / 2.0)) + guard_,
                              0.0, 1.0);
        harmBias_ = 0.35;
        harmBiasTanh_ = detail::fastTanh(harmBias_);
        for (auto& ch : state_)
            configureChannel(ch, fs_);
        for (auto& ch : state_)
            configureSubChannel(ch, fsOs_);
        rebuildFoldTable();
    }

    void process(int channel, const float* in, float* out, int numSamples) noexcept
    {
        const int ch = std::clamp(channel, 0, channels_ - 1);
        auto& st = state_[static_cast<std::size_t>(ch)];
        const int osN = numSamples * factor_;

        const double preFc = (mode_ == 1) ? 28.0 : (55.0 + 30.0 * b_) * (1.0 + 0.5 * guard_);
        st.preHpf.setOnePoleHighpass(preFc, fs_);
        // All linear filtering (CORE split, core branch, tone, DC) lives at the
        // base rate; only the memoryless/asymmetric nonlinearity runs at 4x.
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
            baseU_[static_cast<std::size_t>(i)] = static_cast<float>(uB);
            baseCore_[static_cast<std::size_t>(i)] = static_cast<float>(c_ * core);
        }

        if (factor_ == 4)
            chain4_.up(ch, baseU_.data(), numSamples, osBuf_.data());
        else if (factor_ == 2)
            chain2_.up(ch, baseU_.data(), numSamples, osBuf_.data());
        else
            std::copy_n(baseU_.data(), numSamples, osBuf_.data());

        for (int i = 0; i < osN; ++i)
        {
            const double x = static_cast<double>(osBuf_[static_cast<std::size_t>(i)]);
            const double wet = nonlinear(st, x);
            stageBuf_[static_cast<std::size_t>(i)] = static_cast<float>(std::isfinite(wet) ? wet : 0.0);
        }

        if (factor_ == 4)
            chain4_.down(ch, stageBuf_.data(), numSamples, outBuf_.data());
        else if (factor_ == 2)
            chain2_.down(ch, stageBuf_.data(), numSamples, outBuf_.data());
        else
            std::copy_n(stageBuf_.data(), numSamples, outBuf_.data());

        for (int i = 0; i < numSamples; ++i)
        {
            double y = static_cast<double>(outBuf_[static_cast<std::size_t>(i)]);
            y = st.tone.process(y);
            y = st.dcB.process(st.dcA.process(y));
            y += static_cast<double>(baseCore_[static_cast<std::size_t>(i)]);
            y *= gainLin_;
            if (std::fabs(y) < 1.0e-7)
                y = 0.0;
            out[i] = static_cast<float>(y);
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
        ZdfSvf dcA;
        ZdfSvf dcB;
        ZdfSvf subLp;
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
        double subSign = 1.0;
        double subEnv = 0.0;
        bool schmittHigh = false;
        bool sputterOpen = false;
        double foldXPrev = 0.0;
        bool foldPrimed = false;
    };

    void configureChannel(ChannelState& ch, double fs)
    {
        ch.coreLp1.setLowpass(xover_, 0.7071067811865476, fs);
        ch.coreLp2.setLowpass(xover_, 0.7071067811865476, fs);
        ch.coreHp1.setHighpass(xover_, 0.7071067811865476, fs);
        ch.coreHp2.setHighpass(xover_, 0.7071067811865476, fs);
        ch.coreHpf.setHighpass(800.0, 0.7071067811865476, fs);
        ch.coreBell.setPeak(2200.0, 1.0, 3.0, fs);
        ch.coreLp.setLowpass(3000.0, 0.7071067811865476, fs);
        ch.tone.setLowpass(toneHz_, 0.85 + 0.30 * w_, fs);
        ch.dcA.setHighpass(20.0, 0.7071067811865476, fs);
        ch.dcB.setHighpass(20.0, 0.7071067811865476, fs);
        ch.subLp.setLowpass(200.0, 0.7071067811865476, fs);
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
        ch.dcA.reset();
        ch.dcB.reset();
        ch.subLp.reset();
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
        ch.subSign = 1.0;
        ch.subEnv = 0.0;
        ch.schmittHigh = false;
        ch.sputterOpen = false;
        ch.foldXPrev = 0.0;
        ch.foldPrimed = false;
    }

    void configureSubChannel(ChannelState& ch, double fs)
    {
        ch.subLp.setLowpass(200.0, 0.7071067811865476, fs);
        ch.subHpfA.setHighpass(subHpf_, 0.7071067811865476, fs);
        ch.subHpfB.setHighpass(subHpf_, 0.7071067811865476, fs);
        ch.subHpfOutA.setHighpass(subHpf_, 0.7071067811865476, fs);
        ch.subHpfOutB.setHighpass(subHpf_, 0.7071067811865476, fs);
        ch.subRes.setLowpass(170.0 + 90.0 * w_, 1.0 + 0.15 * w_, fs);
        ch.harmLp.setLowpass(220.0, 0.7071067811865476, fs);
        ch.subOutLp.setLowpass(240.0, 0.7071067811865476, fs);
        ch.subDc.setHighpass(20.0, 0.7071067811865476, fs);
        subAtt_ = 1.0 - std::exp(-1.0 / (0.0008 * fs));
        subRel_ = 1.0 - std::exp(-1.0 / (0.030 * fs));
    }

    void rebuildFoldTable()
    {
        const double k = 1.2 + 3.0 * w_;
        if (std::fabs(k - foldK_) < 1e-4)
            return;
        foldK_ = k;
        const int n = static_cast<int>(foldTable_.size()) - 1;
        const double du = 24.0 / static_cast<double>(n);
        const double foldBias = 2.5 * foldSym_;
        foldFq_ = std::sin(k * detail::kPi * std::tanh(foldBias));
        double acc = 0.0;
        const int zero = n / 2;
        foldTable_[static_cast<std::size_t>(zero)] = 0.0;
        for (int i = zero + 1; i <= n; ++i)
        {
            const double u0 = -12.0 + du * static_cast<double>(i - 1);
            const double u1 = -12.0 + du * static_cast<double>(i);
            acc += 0.5 * (std::sin(k * detail::kPi * std::tanh(u0)) +
                          std::sin(k * detail::kPi * std::tanh(u1))) * du;
            foldTable_[static_cast<std::size_t>(i)] = acc;
        }
        acc = 0.0;
        for (int i = zero - 1; i >= 0; --i)
        {
            const double u0 = -12.0 + du * static_cast<double>(i + 1);
            const double u1 = -12.0 + du * static_cast<double>(i);
            acc += 0.5 * (std::sin(k * detail::kPi * std::tanh(u0)) +
                          std::sin(k * detail::kPi * std::tanh(u1))) * (-du);
            foldTable_[static_cast<std::size_t>(i)] = acc;
        }
        foldZero_ = 0.5 * (foldTable_[static_cast<std::size_t>(zero)] + foldTable_[static_cast<std::size_t>(zero)]) -
                    foldTable_[static_cast<std::size_t>(zero)];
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

    double nonlinear(ChannelState& st, double x) noexcept
    {
        if (b_ < 1e-6)
            return singleDc(st, x);
        if (mode_ == 1)
            return subMode(st, x);
        if (mode_ == 2)
            return foldMode(st, x);
        return boilMode(st, x);
    }

    double singleDc(ChannelState& st, double x) noexcept
    {
        return st.dcB.process(st.dcA.process(x));
    }

    double boilMode(ChannelState& st, double x) noexcept
    {
        const double gPre = (4.0 + 51.0 * b_) * clipScale_;
        double u = gPre * x + pinch_;
        double f = detail::fastTanh(u) - pinchFp_;
        f = 0.70 * f + 0.30 * (std::clamp(u, -1.0, 1.0) - std::clamp(pinch_, -1.0, 1.0));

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

        // Sputter gate: linear thresholds precomputed per block, no log10.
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
        double xHp = st.subHpfB.process(st.subHpfA.process(x));
        const double lp = st.harmLp.process(xHp);
        const double hyst = 0.015;
        if (lp > hyst && !st.schmittHigh)
        {
            st.schmittHigh = true;
            st.subSign = -st.subSign;
        }
        else if (lp < -hyst)
        {
            st.schmittHigh = false;
        }
        const double mag = std::fabs(xHp);
        st.subEnv = (mag > st.subEnv) ? st.subEnv + subAtt_ * (mag - st.subEnv)
                                      : st.subEnv + subRel_ * (mag - st.subEnv);
        const double square = st.subSign * st.subEnv;
        double sub = st.subRes.process(square);

        double harm = detail::fastTanh(3.0 * lp + harmBias_) - harmBiasTanh_;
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
        const double g = (1.5 + 10.5 * b_) * clipScale_;
        const double u = g * x + 2.5 * foldSym_;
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
    double gainDb_ = 0.0;
    double gainLin_ = 1.0;
    double guard_ = 0.0;
    double f0_ = 0.0;
    double clipScale_ = 1.0;
    double starveScale_ = 1.0;
    double railBoost_ = 0.0;
    double tol_ = 0.001;
    double foldK_ = 1.2;
    double foldFq_ = 0.0;
    double foldZero_ = 0.0;
    double envAtt_ = 0.01, envRel_ = 0.001, sagCoeff_ = 0.01, recCoeff_ = 0.001;
    double gateAtt_ = 0.01, gateRel_ = 0.001, openThr_ = 0.0, closeThr_ = 0.0;
    double pinch_ = 0.0, pinchFp_ = 0.0, subWLow_ = 0.0, harmBias_ = 0.35, harmBiasTanh_ = 0.34;
    double subAtt_ = 0.01, subRel_ = 0.001;
    std::array<double, 4097> foldTable_ {};

    detail::BoilHiirChain chain2_;
    detail::BoilHiirChain chain4_;
    std::vector<float> baseU_;
    std::vector<float> baseCore_;
    std::vector<float> osBuf_;
    std::vector<float> stageBuf_;
    std::vector<float> outBuf_;
    std::array<ChannelState, 2> state_ {};
};

} // namespace tenebrae
