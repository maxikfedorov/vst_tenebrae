// TENEBRAE - CLANK circuit (header only).
//
// Iteration 3C: the production engine runs CLANK strictly inside the single
// shared HIIR domain (see hiir_domain.h). processOs() therefore receives and
// returns oversampled buffers and owns only the non-linear core:
//
//   base-tone (pre-HPF -> tight dip -> mid bell at the OS rate) ->
//   biased LED-like clipper with ADAA1 (double) -> Anti-Fizz LPF ->
//   post-clip DC blocker -> drive compensation -> CORE_PUSH.
//
// The legacy process() wrapper (tone at base rate + private HIIR) is retained
// only for the offline component probes. The dry/wet SYS_MIX blend no longer
// lives here: the engine performs it once, inside the shared OS domain.
#pragma once

#include "Downsampler2xSse.h"
#include "PolyphaseIir2Designer.h"
#include "Upsampler2xSse.h"

#include "fast_math.h"
#include "parameter_registry.h"
#include "param_smoother.h"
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
constexpr int kClankHiirCoefs = 12;
constexpr double kClankHiirTransition = 0.10;

inline double clampAntiderivative(double u) noexcept
{
    if (u < -1.0)
        return -u - 0.5;
    if (u <= 1.0)
        return 0.5 * u * u;
    return u - 0.5;
}

inline double qFunction(double u, double knee) noexcept
{
    return (1.0 - knee) * std::clamp(u, -1.0, 1.0) + knee * fastTanh(u);
}

inline double qAntiderivative(double u, double knee) noexcept
{
    // log(cosh(u)) = logaddexp(u, -u) - log(2); zero at u = 0 and stable for
    // large |u| (no exp overflow).
    return (1.0 - knee) * clampAntiderivative(u) + knee * fastLogCosh(u);
}

inline double clipperRaw(double x, double gp, double gn, double knee) noexcept
{
    return x >= 0.0 ? qFunction(gp * x, knee) : qFunction(gn * x, knee);
}

inline double clipperAntiderivative(double x, double gp, double gn, double knee) noexcept
{
    return x >= 0.0 ? qAntiderivative(gp * x, knee) / gp : qAntiderivative(gn * x, knee) / gn;
}

inline double clipperBiased(double x, double bias, double gp, double gn, double knee) noexcept
{
    return clipperRaw(x + bias, gp, gn, knee) - clipperRaw(bias, gp, gn, knee);
}

inline double clipperBiasedAntiderivative(double x, double bias, double gp, double gn, double knee) noexcept
{
    return clipperAntiderivative(x + bias, gp, gn, knee) - x * clipperRaw(bias, gp, gn, knee);
}
} // namespace detail

class ClankStage
{
public:
    void prepare(double sampleRate, int maxBlockSize, int channels)
    {
        fs_ = sampleRate > 0.0 ? sampleRate : 48000.0;
        maxBlock_ = std::max(1, maxBlockSize);
        channels_ = std::clamp(channels, 1, 2);

        chain2_.init(false, channels_, maxBlock_);
        chain4_.init(true, channels_, maxBlock_);
        osIn_.assign(static_cast<std::size_t>(maxBlock_), 0.0f);
        osBuf_.assign(static_cast<std::size_t>(maxBlock_) * 4u, 0.0f);
        stageBuf_.assign(static_cast<std::size_t>(maxBlock_) * 4u, 0.0f);
        outBuf_.assign(static_cast<std::size_t>(maxBlock_), 0.0f);

        mix_.prepare(fs_, 15.0);
        push_.prepare(fs_, 15.0);
        mix_.reset(1.0);
        push_.reset(1.0);

        for (auto& ch : channelState_)
        {
            ch.preHpf.setOnePoleHighpass(320.0, fs_);
            ch.tightDip.setPeak(250.0, 1.0, 0.0, fs_);
            ch.midBell.setPeak(1700.0, 1.0, 0.0, fs_);
            ch.antiFizz.setLowpass(5500.0, 0.7071067811865476, fs_ * 4.0);
            ch.postDc.setHighpass(20.0, 0.7071067811865476, fs_ * 4.0);
        }
        reset();
    }

    void reset()
    {
        chain2_.reset();
        chain4_.reset();
        std::fill(osBuf_.begin(), osBuf_.end(), 0.0f);
        std::fill(stageBuf_.begin(), stageBuf_.end(), 0.0f);
        primed_ = false;
        for (auto& ch : channelState_)
        {
            ch.preHpf.reset();
            ch.tightDip.reset();
            ch.midBell.reset();
            ch.antiFizz.reset();
            ch.postDc.reset();
            ch.xPrev = 0.0;
            ch.biasPrev = 0.0;
            ch.dryX1 = 0.0;
            ch.dryY1 = 0.0;
            ch.envAttack = 0.0;
            ch.envRelease = 0.0;
            ch.primed = false;
            ch.biasHold = 0;
            ch.biasCurrent = 0.0;
            ch.fbCurrent = 0.0;
        }
    }

    // Validation-only hooks. They do not affect the production parameter path.
    void setToneBypass(bool bypass) noexcept { toneBypass_ = bypass; }
    void setAntiFizzEnabled(bool enabled) noexcept { antiFizzEnabled_ = enabled; }
    void setAdaaEnabled(bool enabled) noexcept { adaaEnabled_ = enabled; }
    void setOversamplingOverride(int factor) noexcept { oversamplingOverride_ = factor; }

    int activeFactor(const ParameterSnapshot& snapshot) const noexcept
    {
        if (oversamplingOverride_ == 2 || oversamplingOverride_ == 4)
            return oversamplingOverride_;
        return snapshot.choice(Param::ADV_OVERSAMPLING) == 0 ? 2 : 4;
    }

    // Legacy configuration: tone section designed at the base rate.
    void configure(const ParameterSnapshot& snapshot)
    {
        factor_ = activeFactor(snapshot);
        fsOs_ = fs_ * static_cast<double>(factor_);
        configureCommon(snapshot, fs_);
    }

    // Production configuration: base-rate linear section + OS non-linear core.
    void configureBase(const ParameterSnapshot& snapshot, int factor)
    {
        factor_ = (factor == 2) ? 2 : 4;
        fsOs_ = fs_ * static_cast<double>(factor_);
        configureCommon(snapshot, fs_);
    }

    // Base-rate pre-filter (pre-HPF -> tight dip -> mid bell).
    void processBase(int channel, const float* in, float* out, int numSamples) noexcept
    {
        const int ch = std::clamp(channel, 0, channels_ - 1);
        auto& state = channelState_[static_cast<std::size_t>(ch)];
        for (int i = 0; i < numSamples; ++i)
        {
            double x = static_cast<double>(in[i]);
            if (!toneBypass_)
            {
                x = state.preHpf.process(x);
                x = state.tightDip.process(x);
                x = state.midBell.process(x);
            }
            out[i] = static_cast<float>(x);
        }
    }

    // Process one channel entirely inside the shared oversampled domain.
    void processOs(int channel, const float* in, float* out, int osSamples) noexcept
    {
        const int ch = std::clamp(channel, 0, channels_ - 1);
        auto& state = channelState_[static_cast<std::size_t>(ch)];
        const bool clipActive = c_ > 1e-9;
        for (int i = 0; i < osSamples; ++i)
        {
            const double x = static_cast<double>(in[i]);
            double wet = x;
            if (clipActive)
                wet = coreSample(state, x);
            else if (antiFizzEnabled_)
            {
                wet = state.antiFizz.process(wet);
                wet = state.postDc.process(wet);
            }
            out[i] = static_cast<float>(wet * driveComp_);
        }
    }

    // Legacy block interface (component probes only).
    void process(int channel, const float* in, float* out, int numSamples) noexcept
    {
        const int ch = std::clamp(channel, 0, 1);
        auto& state = channelState_[static_cast<std::size_t>(ch)];
        const int factor = factor_;
        const int osSamples = numSamples * factor;

        // Base-rate tone section.
        for (int i = 0; i < numSamples; ++i)
        {
            double x = static_cast<double>(in[i]);
            if (!toneBypass_)
            {
                x = state.preHpf.process(x);
                x = state.tightDip.process(x);
                x = state.midBell.process(x);
            }
            osIn_[static_cast<std::size_t>(i)] = static_cast<float>(x);
        }

        if (factor == 4)
            chain4_.up(ch, osIn_.data(), numSamples, osBuf_.data());
        else if (factor == 2)
            chain2_.up(ch, osIn_.data(), numSamples, osBuf_.data());
        else
            std::copy_n(osIn_.data(), numSamples, osBuf_.data());

        const bool clipActive = c_ > 1e-9;
        for (int i = 0; i < osSamples; ++i)
        {
            const double x = static_cast<double>(osBuf_[static_cast<std::size_t>(i)]);
            double wet = x;
            if (clipActive)
                wet = coreSample(state, x);
            else if (antiFizzEnabled_)
            {
                wet = state.antiFizz.process(wet);
                wet = state.postDc.process(wet);
            }

            double dry = x;
            if (clipActive && adaaEnabled_)
            {
                // 2-tap half-sample FIR: for a small-signal input the ADAA1
                // result of the (locally linear) clipper is exactly this same
                // 0.5*(x[n]+x[n-1]), so dry and wet share one magnitude droop
                // and the 50/50 blend stays flat.
                dry = 0.5 * (x + state.dryX1);
                state.dryX1 = x;
            }

            const double mix = mix_.next();
            stageBuf_[static_cast<std::size_t>(i)] = static_cast<float>((1.0 - mix) * dry + mix * wet);
        }

        if (factor == 4)
            chain4_.down(ch, stageBuf_.data(), numSamples, outBuf_.data());
        else if (factor == 2)
            chain2_.down(ch, stageBuf_.data(), numSamples, outBuf_.data());
        else
            std::copy_n(stageBuf_.data(), numSamples, outBuf_.data());

        for (int i = 0; i < numSamples; ++i)
        {
            double y = static_cast<double>(outBuf_[static_cast<std::size_t>(i)]) * driveComp_ * push_.next();
            out[i] = static_cast<float>(std::isfinite(y) ? y : 0.0);
        }
    }

private:
    struct ChannelState
    {
        ZdfSvf preHpf;
        ZdfSvf tightDip;
        ZdfSvf midBell;
        ZdfSvf antiFizz;
        ZdfSvf postDc;
        double xPrev = 0.0;
        double biasPrev = 0.0;
        double dryX1 = 0.0;
        double dryY1 = 0.0;
        double envAttack = 0.0;
        double envRelease = 0.0;
        bool primed = false;
        int biasHold = 0;
        double biasCurrent = 0.0;
        double fbCurrent = 0.0;
    };

    void configureCommon(const ParameterSnapshot& snapshot, double toneFs)
    {
        c_ = std::clamp(static_cast<double>(snapshot[Param::CORE_CLANK]) / 100.0, 0.0, 1.0);
        const double a = std::clamp(static_cast<double>(snapshot[Param::ADV_CLANK_ASYM]) / 100.0, 0.0, 1.0);
        const double k = std::clamp(static_cast<double>(snapshot[Param::ADV_CLANK_KNEE]) / 100.0, 0.0, 1.0);
        asym_ = a;
        knee_ = k;
        const double g = 1.0 + 9.0 * c_;
        gp_ = std::max(g * (1.0 + a), 1e-4);
        gn_ = std::max(g * (1.0 - a), 1e-4);
        driveComp_ = (c_ > 1e-9) ? 1.0 / (1.0 + 9.0 * c_) : 1.0;

        const bool link = snapshot.flag(Param::ADV_TIGHT_FREQ_LINK);
        const double tight = std::clamp(static_cast<double>(snapshot[Param::CORE_TIGHT]), 0.0, 100.0);
        const double tightNorm = tight / 100.0;
        const double hpf = link ? (50.0 + 500.0 * std::pow(tightNorm, 1.42))
                                : static_cast<double>(snapshot[Param::ADV_HPF_MANUAL]);
        // Extra lower-mid tightening only above 65% so A1 is untouched.
        const double dipDb = (tight > 65.0) ? (-2.0 * (tight - 65.0) / 35.0) : 0.0;
        const double midFreq = static_cast<double>(snapshot[Param::ADV_CLANK_FREQ]);
        for (auto& ch : channelState_)
        {
            ch.preHpf.setOnePoleHighpass(hpf, toneFs);
            ch.tightDip.setPeak(250.0, 1.0, dipDb, toneFs);
            ch.midBell.setPeak(midFreq, 1.0, 12.0 * c_, toneFs);
            ch.antiFizz.setLowpass(static_cast<double>(snapshot[Param::ADV_FIZZ_LPF]), 0.7071067811865476, fsOs_);
            ch.postDc.setHighpass(20.0, 0.7071067811865476, fsOs_);
        }

        const double sag = std::clamp(static_cast<double>(snapshot[Param::ADV_CLANK_SAG]) / 100.0, 0.0, 1.0);
        biasTauMs_ = 80.0 * (1.0 - sag) * (1.0 - sag) + 2.0;
        biasAttackCoeff_ = 1.0 - std::exp(-1.0 / (0.001 * fsOs_));
        biasReleaseCoeff_ = 1.0 - std::exp(-1.0 / (biasTauMs_ * 0.001 * fsOs_));
        biasB0_ = 0.25 * a;
        biasGateLow_ = std::pow(10.0, -75.0 / 20.0);
        biasGateHigh_ = std::pow(10.0, -60.0 / 20.0);

        const double mixTarget = std::clamp(static_cast<double>(snapshot[Param::SYS_MIX]) / 100.0, 0.0, 1.0);
        const double pushTarget = std::pow(10.0, static_cast<double>(snapshot[Param::CORE_PUSH]) / 20.0);
        if (!primed_)
        {
            mix_.reset(mixTarget);
            push_.reset(pushTarget);
            primed_ = true;
        }
        else
        {
            mix_.setTarget(mixTarget);
            push_.setTarget(pushTarget);
        }
    }

    double coreSample(ChannelState& state, double x) noexcept
    {
        // The dynamic bias is a slow envelope: refresh it every 8 OS samples
        // instead of paying a tanh + clamp per sample.
        if ((state.biasHold++ & 7) == 0)
        {
            const double mag = std::fabs(x);
            const double att = std::min(1.0, biasAttackCoeff_ * 8.0);
            const double rel = std::min(1.0, biasReleaseCoeff_ * 8.0);
            state.envAttack += att * (mag - state.envAttack);
            state.envRelease += rel * (mag - state.envRelease);
            const double env = std::max(state.envAttack, state.envRelease);
            const double level = std::clamp((env - biasGateLow_) / (biasGateHigh_ - biasGateLow_), 0.0, 1.0);
            const double r = detail::fastTanh(env / 0.08);
            state.biasCurrent = biasB0_ * (1.0 - r) * level;
            state.fbCurrent = detail::clipperRaw(state.biasCurrent, gp_, gn_, knee_);
        }
        const double bias = state.biasCurrent;

        double wet;
        if (adaaEnabled_)
        {
            if (!state.primed)
            {
                wet = detail::clipperBiased(x, bias, gp_, gn_, knee_);
                state.primed = true;
            }
            else
            {
                const double dx = x - state.xPrev;
                if (std::fabs(dx) > 1e-5)
                {
                    const double fb = state.fbCurrent;
                    const double f1 = detail::clipperAntiderivative(x + state.biasPrev, gp_, gn_, knee_) - x * fb;
                    const double f0 =
                        detail::clipperAntiderivative(state.xPrev + state.biasPrev, gp_, gn_, knee_) - state.xPrev * fb;
                    wet = (f1 - f0) / dx;
                }
                else
                {
                    const double mid = 0.5 * (x + state.xPrev);
                    wet = detail::clipperBiased(mid, state.biasPrev, gp_, gn_, knee_);
                }
            }
        }
        else
        {
            wet = detail::clipperBiased(x, bias, gp_, gn_, knee_);
        }
        state.xPrev = x;
        state.biasPrev = bias;
        wet = state.antiFizz.process(wet);
        return wet;
    }

    struct HiirChain
    {
        using Up = hiir::Upsampler2xSse<detail::kClankHiirCoefs>;
        using Down = hiir::Downsampler2xSse<detail::kClankHiirCoefs>;

        bool fourX = false;
        int channels = 0;
        int maxBlock = 0;
        std::vector<std::unique_ptr<Up>> ups;
        std::vector<std::unique_ptr<Down>> downs;
        std::vector<float> scratch;

        void init(bool isFourX, int numChannels, int blockSize)
        {
            fourX = isFourX;
            channels = numChannels;
            maxBlock = blockSize;
            double coefs[detail::kClankHiirCoefs];
            hiir::PolyphaseIir2Designer::compute_coefs_spec_order_tbw(coefs, detail::kClankHiirCoefs,
                                                                     detail::kClankHiirTransition);
            const int stages = fourX ? 2 : 1;
            ups.clear();
            downs.clear();
            ups.reserve(static_cast<std::size_t>(channels * stages));
            downs.reserve(static_cast<std::size_t>(channels * stages));
            for (int ch = 0; ch < channels; ++ch)
            {
                for (int s = 0; s < stages; ++s)
                {
                    auto up = std::make_unique<Up>();
                    up->set_coefs(coefs);
                    up->clear_buffers();
                    ups.push_back(std::move(up));
                    auto down = std::make_unique<Down>();
                    down->set_coefs(coefs);
                    down->clear_buffers();
                    downs.push_back(std::move(down));
                }
            }
            scratch.assign(static_cast<std::size_t>(maxBlock) * 4u, 0.0f);
        }

        void reset()
        {
            for (auto& up : ups)
                up->clear_buffers();
            for (auto& down : downs)
                down->clear_buffers();
            std::fill(scratch.begin(), scratch.end(), 0.0f);
        }

        void up(int ch, const float* in, int numSamples, float* out) noexcept
        {
            const std::size_t base = static_cast<std::size_t>(ch) * (fourX ? 2u : 1u);
            if (!fourX)
            {
                ups[base]->process_block(out, in, numSamples);
            }
            else
            {
                ups[base + 0]->process_block(scratch.data(), in, numSamples);
                ups[base + 1]->process_block(out, scratch.data(), numSamples * 2);
            }
        }

        void down(int ch, const float* in, int numSamples, float* out) noexcept
        {
            const std::size_t base = static_cast<std::size_t>(ch) * (fourX ? 2u : 1u);
            if (!fourX)
            {
                downs[base]->process_block(out, in, numSamples);
            }
            else
            {
                downs[base + 0]->process_block(scratch.data(), in, numSamples * 2);
                downs[base + 1]->process_block(out, scratch.data(), numSamples);
            }
        }
    };


    double fs_ = 48000.0;
    double fsOs_ = 192000.0;
    int maxBlock_ = 512;
    int channels_ = 2;
    int factor_ = 4;

    HiirChain chain2_;
    HiirChain chain4_;
    std::vector<float> osIn_;
    std::vector<float> osBuf_;
    std::vector<float> stageBuf_;
    std::vector<float> outBuf_;
    std::array<ChannelState, 2> channelState_ {};

    double c_ = 0.0;
    double asym_ = 0.0;
    double knee_ = 0.0;
    double gp_ = 1.0;
    double gn_ = 1.0;
    double driveComp_ = 1.0;
    double biasB0_ = 0.0;
    double biasGateLow_ = 1.7782794100389228e-4;
    double biasGateHigh_ = 1.0e-3;
    double biasTauMs_ = 80.0;
    double biasAttackCoeff_ = 0.0;
    double biasReleaseCoeff_ = 0.0;

    ParamSmoother mix_;
    ParamSmoother push_;

    bool primed_ = false;
    bool toneBypass_ = false;
    bool antiFizzEnabled_ = true;
    bool adaaEnabled_ = true;
    int oversamplingOverride_ = 0;
};

} // namespace tenebrae
